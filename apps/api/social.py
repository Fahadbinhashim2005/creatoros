"""Authenticated local-only social endpoints, installed before the SPA fallback."""

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, BaseModel, Field, SecretStr
from sqlalchemy.exc import IntegrityError

from database import Audit, Draft, now
from social_models import Account, Consent, Job, Media, Metric, Review, Run, Workspace
from social_providers import (
    PROVIDERS,
    ProviderError,
    UnifiedInstagram,
    adapter,
    is_unified,
    vault,
)
from social_reports import media_page, overview
from social_worker import latest_review, save_profile, seal, status, unseal, utc

ProviderName = Literal["youtube", "instagram"]


class InstagramImport(BaseModel):
    token: SecretStr = Field(min_length=10, max_length=8192)
    username: str = Field(pattern=r"^@?[a-zA-Z0-9_.]{1,30}$")


class Callback(BaseModel):
    state: str = Field(min_length=40, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    code: str | None = Field(default=None, max_length=4096)


class Preference(BaseModel):
    minutes: Literal[30, 60]


class Decision(BaseModel):
    version: int = Field(ge=1)
    targets: list[UUID] = Field(default_factory=list, max_length=2)
    notes: str = Field(default="", max_length=1000)
    disclosure: Literal["synthetic", "original", "unspecified"] = "unspecified"
    rights: bool = Field(default=False, strict=True)
    verified: bool = Field(default=False, strict=True)


class Schedule(BaseModel):
    review: UUID
    at: AwareDatetime


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def owned(db, owner, key, workspace="main"):
    account = db.scalar(
        sa.select(Account).where(
            Account.id == str(key),
            Account.owner == owner,
            Account.workspace == workspace,
        )
    )
    if not account:
        raise HTTPException(404, "Account unavailable.")
    return account


def cancel(db, draft):
    db.execute(
        sa.update(Job)
        .where(Job.draft == str(draft), Job.state == "scheduled")
        .values(state="cancelled")
    )


def lock_draft(db, owner, key, workspace):
    # A no-op write also serializes approval changes on SQLite, where FOR UPDATE is ignored.
    if not db.execute(
        sa.update(Draft)
        .where(Draft.id == str(key), Draft.owner == owner, Draft.workspace == workspace)
        .values(version=Draft.version)
    ).rowcount:
        raise HTTPException(404, "Draft unavailable.")
    return db.get(Draft, str(key))


def run_info(run):
    return dict(
        id=run.id,
        account=run.account,
        state=run.state,
        started=utc(run.started),
        finished=utc(run.finished),
        retry=utc(run.retry),
        error=run.error,
        requests=run.requests,
    )


def summary(a, p, pending):
    result = dict(
        provider=p.name,
        setup=p.setup(),
        unified=bool(a and is_unified(a)),
        callback=p.expected,
        status="authorizing" if pending else "disconnected",
    )
    if a:
        state = a.status
        if utc(a.expires) <= now() and a.provider == "instagram":
            state = "reauth_required"
        result.update(
            id=a.id,
            name=a.name,
            username=a.username,
            external_id=a.external_id,
            status="authorizing" if pending else state,
            scopes=a.scopes,
            expires=None if is_unified(a) else utc(a.expires),
            last_sync=utc(a.last_sync),
            last_detail=utc(a.last_detail),
            error=a.error,
            interval=a.interval,
            due=utc(a.due),
            sync="running"
            if a.active_run
            else "queued"
            if a.due and utc(a.due) <= now()
            else "idle",
        )
    return result


class WorkspaceInput(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


def router(current, database, origin, dist):
    routes = APIRouter(prefix="/api/v1/social")

    @routes.get("/workspaces")
    def workspaces(login=Depends(current), db=Depends(database)):
        rows = db.scalars(
            sa.select(Workspace)
            .where(Workspace.owner == login.owner)
            .order_by(Workspace.name)
        )
        return [
            {"id": "main", "name": "Main workspace"},
            *[{"id": w.id, "name": w.name} for w in rows],
        ]

    @routes.post("/workspaces", status_code=201)
    def create_workspace(
        data: WorkspaceInput, login=Depends(current), db=Depends(database)
    ):
        name = data.name.strip()
        if any(w["name"].casefold() == name.casefold() for w in workspaces(login, db)):
            raise HTTPException(409, "Choose a different workspace name.")
        w = Workspace(owner=login.owner, name=name)
        db.add(w)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Choose a different workspace name.") from None
        return {"id": w.id, "name": w.name}

    @routes.get("/connections")
    def connections(login=Depends(current), db=Depends(database)):
        rows = {
            a.provider: a
            for a in db.scalars(
                sa.select(Account).where(
                    Account.owner == login.owner, Account.workspace == login.workspace
                )
            )
        }
        pending = set(
            db.scalars(
                sa.select(Consent.provider).where(
                    Consent.session == login.digest,
                    Consent.workspace == login.workspace,
                    Consent.expires > now(),
                )
            )
        )
        return [
            summary(
                rows.get(k),
                adapter(rows[k], origin) if k in rows else provider(origin),
                k in pending,
            )
            for k, provider in PROVIDERS.items()
        ]

    @routes.post("/{provider}/connect")
    def connect(provider: ProviderName, login=Depends(current), db=Depends(database)):
        p = PROVIDERS[provider](origin)
        if p.setup():
            raise HTTPException(409, "Finish provider setup and restart the local app.")
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        db.execute(
            sa.delete(Consent).where(
                sa.or_(
                    Consent.expires <= now(),
                    sa.and_(
                        Consent.owner == login.owner,
                        Consent.workspace == login.workspace,
                        Consent.provider == provider,
                    ),
                )
            )
        )
        db.add(
            Consent(
                digest=digest(state),
                session=login.digest,
                workspace=login.workspace,
                owner=login.owner,
                provider=provider,
                verifier=vault().encrypt(verifier.encode()),
                expires=now() + timedelta(minutes=10),
            )
        )
        db.add(
            Audit(
                owner=login.owner,
                workspace=login.workspace,
                action="Started authorization " + provider,
            )
        )
        db.commit()
        return {"url": p.authorize(state, verifier)}

    @routes.get("/{provider}/callback")
    def landing(provider: ProviderName):
        # No data or side effects here. The external navigation omits Strict cookies.
        # The SPA removes the query and completes OAuth using same-origin POST.
        return FileResponse(dist / "index.html")

    @routes.post("/{provider}/callback")
    def callback(
        provider: ProviderName,
        data: Callback,
        login=Depends(current),
        db=Depends(database),
    ):
        p = PROVIDERS[provider](origin)
        if p.setup():
            raise HTTPException(409, "Check provider configuration.")
        marker = digest(secrets.token_urlsafe(32))
        verifier = db.scalar(
            sa.update(Consent)
            .where(
                Consent.digest == digest(data.state),
                Consent.session == login.digest,
                Consent.workspace == login.workspace,
                Consent.owner == login.owner,
                Consent.provider == provider,
                Consent.expires > now(),
            )
            .values(digest=marker)
            .returning(Consent.verifier)
        )
        if not verifier:
            raise HTTPException(
                400,
                "Authorization expired or already used. Connect again in the same browser.",
            )
        db.commit()
        failure = None
        profile = tokens = expires = scopes = None
        try:
            if not data.code:
                raise ProviderError("cancelled")
            tokens, expires, scopes = p.exchange(
                data.code, vault().decrypt(verifier).decode()
            )
            profile = p.account(tokens["access"])
        except ProviderError as exc:
            failure = exc.code
        except Exception:
            failure = "invalid_response"
        # A new consent, logout or disconnect while exchanging invalidates this attempt.
        if not db.execute(
            sa.delete(Consent).where(Consent.digest == marker, Consent.expires > now())
        ).rowcount:
            raise HTTPException(409, "Authorization expired or superseded.")
        return save_connection(
            db, login, provider, failure, profile, tokens, expires, scopes
        )

    @routes.post("/instagram/import")
    def import_instagram(
        data: InstagramImport, login=Depends(current), db=Depends(database)
    ):
        p = UnifiedInstagram(origin)
        if p.setup():
            raise HTTPException(409, "Configure the local encryption key first.")
        token = data.token.get_secret_value().strip()
        if not token.isascii() or not token.isprintable() or " " in token or not token:
            raise HTTPException(422, "Paste only the Meta access token.")
        try:
            profile = p.verify(token, data.username.lstrip("@").lower())
        except ProviderError as exc:
            messages = {
                "account_not_assigned": "This token does not list that Instagram username. Check the tester account.",
                "reauth_required": "Meta rejected the token. Generate a new token for that account.",
                "limited_permissions": "Check instagram_basic and instagram_manage_insights in the Meta configuration.",
                "rate_limited": "Meta is rate limiting requests. Try again later.",
                "network_error": "Could not reach Meta. Check your connection.",
            }
            raise HTTPException(
                400,
                messages.get(
                    exc.code,
                    "Meta could not verify the Unified Login token and insights access.",
                ),
            ) from None
        except Exception:
            raise HTTPException(400, "Unable to validate the Meta response.") from None
        db.execute(
            sa.delete(Consent).where(
                Consent.owner == login.owner,
                Consent.workspace == login.workspace,
                Consent.provider == "instagram",
            )
        )
        # Dashboard grants have no supplied expiry. Meta reports revocation on sync.
        return save_connection(
            db,
            login,
            "instagram",
            None,
            profile,
            {"access": token},
            datetime(9999, 1, 1, tzinfo=UTC),
            list(p.scopes),
        )

    def save_connection(db, login, provider, failure, profile, tokens, expires, scopes):
        a = db.scalar(
            sa.select(Account)
            .where(
                Account.provider == provider,
                Account.owner == login.owner,
                Account.workspace == login.workspace,
            )
            .with_for_update()
        )
        if not failure and a and a.external_id != profile["external_id"]:
            failure = "different_account"
        if failure:
            db.add(
                Audit(
                    owner=login.owner,
                    workspace=login.workspace,
                    action="Authorization failed " + provider + " " + failure,
                )
            )
            db.commit()
            raise HTTPException(
                400,
                "Connection unsuccessful · "
                + failure.replace("_", " ")
                + ". Try connecting again.",
            )
        if not a:
            if db.scalar(
                sa.select(Account.id).where(
                    Account.owner == login.owner,
                    Account.provider == provider,
                    Account.external_id == profile["external_id"],
                )
            ):
                db.commit()
                raise HTTPException(
                    409, "This channel is already linked in another workspace."
                )
            a = Account(
                owner=login.owner,
                workspace=login.workspace,
                provider=provider,
                external_id=profile["external_id"],
            )
            db.add(a)
        elif a.active_run:
            db.execute(
                sa.update(Run)
                .where(Run.id == a.active_run)
                .values(state="cancelled", finished=now())
            )
        save_profile(a, profile)
        a.credentials, a.expires, a.scopes = seal(tokens), expires, scopes
        a.status, a.due, a.active_run, a.failures, a.error = (
            status(a),
            now(),
            None,
            0,
            None,
        )
        a.last_detail = None
        a.cursor = None
        db.add(
            Audit(
                owner=login.owner,
                workspace=login.workspace,
                action="Authorized " + provider,
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                409, "Channel already linked. Check your workspaces."
            ) from None
        return {"ok": True}

    @routes.delete("/connections/{key}")
    def disconnect(key: UUID, login=Depends(current), db=Depends(database)):
        a = owned(db, login.owner, key, login.workspace)
        p = adapter(a, origin)
        db.execute(
            sa.delete(Consent).where(
                Consent.owner == login.owner,
                Consent.workspace == login.workspace,
                Consent.provider == a.provider,
            )
        )
        db.add(
            Audit(
                owner=login.owner,
                workspace=login.workspace,
                action="Disconnected " + a.provider,
            )
        )
        other_channel = db.scalar(
            sa.select(Account.id)
            .where(
                Account.owner == login.owner,
                Account.provider == a.provider,
                Account.id != a.id,
            )
            .limit(1)
        )
        db.delete(a)
        db.commit()
        if other_channel and a.provider == "youtube":
            return {
                "message": "Disconnected locally. Google access was retained to protect other channels that may share this grant."
            }
        try:
            p.revoke(unseal(a))
            return {"message": "Disconnected and revoked provider access."}
        except ProviderError:
            return {
                "message": "Local credentials and cached data removed. Remove app access in provider settings to finish revocation."
            }

    @routes.post("/connections/{key}/sync")
    def queue(key: UUID, login=Depends(current), db=Depends(database)):
        a = owned(db, login.owner, key, login.workspace)
        if a.status == "reauth_required" or adapter(a, origin).setup():
            raise HTTPException(409, "Check setup and reconnect first.")
        recent = (
            sa.select(Run.id)
            .where(Run.account == a.id, Run.started > now() - timedelta(minutes=2))
            .exists()
        )
        blocked = (
            sa.select(Run.id).where(Run.account == a.id, Run.retry > now()).exists()
        )
        if not db.execute(
            sa.update(Account)
            .where(
                Account.id == a.id,
                Account.owner == login.owner,
                Account.active_run.is_(None),
                sa.or_(Account.due.is_(None), Account.due > now()),
                ~recent,
                ~blocked,
            )
            .values(due=now(), manual=now(), failures=0)
            .execution_options(synchronize_session=False)
        ).rowcount:
            raise HTTPException(
                429,
                "Sync is queued, running or cooling down. Wait for the retry time or at least two minutes.",
            )
        db.add(
            Audit(
                owner=login.owner,
                workspace=login.workspace,
                action="Queued sync " + a.provider,
            )
        )
        db.commit()
        return {"ok": True}

    @routes.put("/connections/{key}/preferences")
    def preference(
        key: UUID, data: Preference, login=Depends(current), db=Depends(database)
    ):
        a = owned(db, login.owner, key, login.workspace)
        a.interval = data.minutes
        db.commit()
        return {"ok": True}

    @routes.get("/connections/{key}/sync-status")
    def runs(key: UUID, login=Depends(current), db=Depends(database)):
        a = owned(db, login.owner, key, login.workspace)
        return [
            run_info(r)
            for r in db.scalars(
                sa.select(Run)
                .where(Run.account == a.id)
                .order_by(Run.started.desc())
                .limit(20)
            )
        ]

    @routes.get("/overview")
    def reports(days: int = 30, login=Depends(current), db=Depends(database)):
        if days not in (7, 30, 90):
            raise HTTPException(422, "Choose 7, 30 or 90 days.")
        return [
            overview(db, a, days)
            for a in db.scalars(
                sa.select(Account).where(
                    Account.owner == login.owner, Account.workspace == login.workspace
                )
            )
        ]

    @routes.get("/media")
    def media(
        account: UUID,
        offset: int = Query(0, ge=0),
        limit: int = Query(20, ge=1, le=50),
        login=Depends(current),
        db=Depends(database),
    ):
        return media_page(
            db, owned(db, login.owner, account, login.workspace).id, offset, limit
        )

    @routes.get("/media/{key}/metrics")
    def history(key: UUID, login=Depends(current), db=Depends(database)):
        m = db.get(Media, str(key))
        if not m:
            raise HTTPException(404, "Media unavailable.")
        owned(db, login.owner, m.account, login.workspace)
        return [
            dict(
                id=s.id,
                key=s.key,
                value=s.value,
                unit=s.unit,
                observed=utc(s.observed),
                reason=s.reason,
                source=s.source,
            )
            for s in db.scalars(
                sa.select(Metric)
                .where(Metric.media == m.id, Metric.account == m.account)
                .order_by(Metric.observed.desc())
                .limit(100)
            )
        ]

    @routes.post("/drafts/{key}/schedule")
    def schedule(
        key: UUID, data: Schedule, login=Depends(current), db=Depends(database)
    ):
        draft = lock_draft(db, login.owner, key, login.workspace)
        review = latest_review(db, draft)
        if (
            not review
            or review.id != str(data.review)
            or review.decision != "approved"
            or not review.checked
        ):
            raise HTTPException(409, "Approve this version first.")
        at = utc(data.at)
        for target in review.targets:
            a = owned(db, login.owner, target, login.workspace)
            idem = digest(review.id + target)
            job = db.scalar(sa.select(Job).where(Job.key == idem))
            if job and utc(job.scheduled) != at:
                raise HTTPException(409, "Reapprove to change the rehearsal time.")
            if not job:
                if at <= now():
                    raise HTTPException(422, "Select a future time.")
                db.add(
                    Job(
                        owner=login.owner,
                        draft=draft.id,
                        account=a.id,
                        review=review.id,
                        revision=review.revision,
                        key=idem,
                        state="scheduled",
                        scheduled=at,
                    )
                )
        db.add(
            Audit(
                owner=login.owner,
                workspace=login.workspace,
                action="Scheduled dry run " + review.revision[:12],
            )
        )
        db.commit()
        return {"ok": True}

    @routes.post("/drafts/{key}/{action}")
    def decide(
        key: UUID,
        action: Literal["approve", "reject"],
        data: Decision,
        login=Depends(current),
        db=Depends(database),
    ):
        draft = lock_draft(db, login.owner, key, login.workspace)
        if draft.version != data.version:
            raise HTTPException(409, "Draft changed. Review the latest version.")
        targets = sorted({str(t) for t in data.targets})
        accounts = [owned(db, login.owner, t, login.workspace) for t in targets]
        approved = action == "approve"
        checked = data.verified and data.rights and data.disclosure != "unspecified"
        if approved and (
            not targets
            or not checked
            or any(
                draft.platform
                not in ("Both", "YouTube" if a.provider == "youtube" else "Instagram")
                for a in accounts
            )
        ):
            raise HTTPException(
                422, "Verify rights, claims, disclosure and matching targets."
            )
        if not approved and not data.notes.strip():
            raise HTTPException(422, "Add feedback before rejecting.")
        revision = digest(
            json.dumps(
                [
                    draft.id,
                    draft.version,
                    draft.title,
                    draft.script,
                    draft.platform,
                    targets,
                    data.disclosure,
                ]
            )
        )
        cancel(db, draft.id)
        review = Review(
            owner=login.owner,
            draft=draft.id,
            version=draft.version,
            revision=revision,
            checked=checked,
            targets=targets,
            decision="approved" if approved else "rejected",
            notes=data.notes,
            disclosure=data.disclosure,
        )
        db.add_all(
            [
                review,
                Audit(
                    owner=login.owner,
                    workspace=login.workspace,
                    action="Draft " + review.decision + " " + revision[:12],
                ),
            ]
        )
        db.commit()
        return {"id": review.id}

    @routes.get("/publish-jobs")
    def jobs(login=Depends(current), db=Depends(database)):
        reviews = {}
        for r in db.scalars(
            sa.select(Review)
            .join(Draft, Review.draft == Draft.id)
            .where(
                Review.owner == login.owner,
                Draft.owner == login.owner,
                Draft.workspace == login.workspace,
                Draft.version == Review.version,
            )
            .order_by(Review.created.desc(), Review.id.desc())
        ):
            reviews.setdefault(
                r.draft,
                dict(
                    id=r.id,
                    decision=r.decision,
                    notes=r.notes,
                    targets=r.targets,
                    version=r.version,
                    disclosure=r.disclosure,
                ),
            )
        return dict(
            reviews=reviews,
            jobs=[
                dict(
                    id=j.id,
                    draft=j.draft,
                    account=j.account,
                    review=j.review,
                    state=j.state,
                    at=utc(j.scheduled),
                    error=j.error,
                )
                for j in db.scalars(
                    sa.select(Job)
                    .join(Draft, Job.draft == Draft.id)
                    .where(Job.owner == login.owner, Draft.workspace == login.workspace)
                    .order_by(Job.created.desc())
                    .limit(100)
                )
            ],
        )

    return routes
