"""Authenticated local-only social endpoints, installed before the SPA fallback."""

import hashlib
import json
import secrets
from datetime import timedelta
from typing import Literal
from uuid import UUID

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, BaseModel, Field

from database import Audit, Draft, now
from social_models import Account, Consent, Job, Media, Metric, Review, Run
from social_providers import PROVIDERS, ProviderError, vault
from social_reports import media_page, overview
from social_worker import latest_review, save_profile, seal, status, unseal, utc

ProviderName = Literal["youtube", "instagram"]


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


def owned(db, owner, key):
    account = db.scalar(
        sa.select(Account).where(Account.id == str(key), Account.owner == owner)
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


def lock_draft(db, owner, key):
    # A no-op write also serializes approval changes on SQLite, where FOR UPDATE is ignored.
    if not db.execute(
        sa.update(Draft)
        .where(Draft.id == str(key), Draft.owner == owner)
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
            expires=utc(a.expires),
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


def router(current, database, origin, dist):
    routes = APIRouter(prefix="/api/v1/social")

    @routes.get("/connections")
    def connections(login=Depends(current), db=Depends(database)):
        rows = {
            a.provider: a
            for a in db.scalars(sa.select(Account).where(Account.owner == login.owner))
        }
        pending = set(
            db.scalars(
                sa.select(Consent.provider).where(
                    Consent.session == login.digest, Consent.expires > now()
                )
            )
        )
        return [
            summary(rows.get(k), provider(origin), k in pending)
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
                    sa.and_(Consent.owner == login.owner, Consent.provider == provider),
                )
            )
        )
        db.add(
            Consent(
                digest=digest(state),
                session=login.digest,
                owner=login.owner,
                provider=provider,
                verifier=vault().encrypt(verifier.encode()),
                expires=now() + timedelta(minutes=10),
            )
        )
        db.add(Audit(owner=login.owner, action="Started authorization " + provider))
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
        a = db.scalar(
            sa.select(Account)
            .where(Account.provider == provider, Account.owner == login.owner)
            .with_for_update()
        )
        if not failure and a and a.external_id != profile["external_id"]:
            failure = "different_account"
        if failure:
            db.add(
                Audit(
                    owner=login.owner,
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
            a = Account(
                owner=login.owner, provider=provider, external_id=profile["external_id"]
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
        db.add(Audit(owner=login.owner, action="Authorized " + provider))
        db.commit()
        return {"ok": True}

    @routes.delete("/connections/{key}")
    def disconnect(key: UUID, login=Depends(current), db=Depends(database)):
        a = owned(db, login.owner, key)
        p = PROVIDERS[a.provider](origin)
        db.execute(
            sa.delete(Consent).where(
                Consent.owner == login.owner, Consent.provider == a.provider
            )
        )
        db.add(Audit(owner=login.owner, action="Disconnected " + a.provider))
        db.delete(a)
        db.commit()
        try:
            p.revoke(unseal(a))
            return {"message": "Disconnected and revoked provider access."}
        except ProviderError:
            return {
                "message": "Local credentials and cached data removed. Remove app access in provider settings to finish revocation."
            }

    @routes.post("/connections/{key}/sync")
    def queue(key: UUID, login=Depends(current), db=Depends(database)):
        a = owned(db, login.owner, key)
        if a.status == "reauth_required" or PROVIDERS[a.provider](origin).setup():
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
        db.add(Audit(owner=login.owner, action="Queued sync " + a.provider))
        db.commit()
        return {"ok": True}

    @routes.put("/connections/{key}/preferences")
    def preference(
        key: UUID, data: Preference, login=Depends(current), db=Depends(database)
    ):
        a = owned(db, login.owner, key)
        a.interval = data.minutes
        db.commit()
        return {"ok": True}

    @routes.get("/connections/{key}/sync-status")
    def runs(key: UUID, login=Depends(current), db=Depends(database)):
        a = owned(db, login.owner, key)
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
            for a in db.scalars(sa.select(Account).where(Account.owner == login.owner))
        ]

    @routes.get("/media")
    def media(
        account: UUID,
        offset: int = Query(0, ge=0),
        limit: int = Query(20, ge=1, le=50),
        login=Depends(current),
        db=Depends(database),
    ):
        return media_page(db, owned(db, login.owner, account).id, offset, limit)

    @routes.get("/media/{key}/metrics")
    def history(key: UUID, login=Depends(current), db=Depends(database)):
        m = db.get(Media, str(key))
        if not m:
            raise HTTPException(404, "Media unavailable.")
        owned(db, login.owner, m.account)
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
        draft = lock_draft(db, login.owner, key)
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
            a = owned(db, login.owner, target)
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
            Audit(owner=login.owner, action="Scheduled dry run " + review.revision[:12])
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
        draft = lock_draft(db, login.owner, key)
        if draft.version != data.version:
            raise HTTPException(409, "Draft changed. Review the latest version.")
        targets = sorted({str(t) for t in data.targets})
        accounts = [owned(db, login.owner, t) for t in targets]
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
                    .where(Job.owner == login.owner)
                    .order_by(Job.created.desc())
                    .limit(100)
                )
            ],
        )

    return routes
