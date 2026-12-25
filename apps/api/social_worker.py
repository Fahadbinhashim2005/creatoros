"""Durable single-account leases shared by local worker processes."""

import argparse
import json
import os
import random
import time
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from cryptography.fernet import InvalidToken

from database import CLOUD, Audit, Draft, Session, now, uid
from social_models import Account, Job, Media, Metric, Review, Run
from social_providers import ProviderError, adapter, vault


def utc(value):
    if value is None:
        return None
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def seal(tokens):
    return vault().encrypt(json.dumps(tokens).encode())


def unseal(account):
    try:
        return json.loads(vault().decrypt(account.credentials))
    except (InvalidToken, ValueError, TypeError):
        raise ProviderError("encryption_key") from None


def status(account, warning=None):
    if warning == "limited_permissions" or not set(adapter(account, "").scopes) <= set(
        account.scopes
    ):
        return "limited_permissions"
    return "connected"


def record(db, account, source, values, media=None, start=None, end=None):
    units = {"estimatedMinutesWatched": "minutes", "averageViewDuration": "seconds"}
    for key, value in values.items():
        db.add(
            Metric(
                account=account,
                media=media,
                key=key,
                value=float(value) if value is not None else None,
                unit=units.get(key, "count"),
                start=utc(start),
                end=utc(end),
                source=source,
                reason="hidden_or_unavailable" if value is None else None,
            )
        )


def save_profile(account, profile):
    for key in ("name", "username", "avatar"):
        setattr(account, key, profile[key])


def save_result(db, a, profile, items, reports):
    save_profile(a, profile)
    record(db, a.id, a.provider, profile["metrics"])
    existing = {
        m.external_id: m
        for m in db.scalars(
            sa.select(Media).where(
                Media.account == a.id, Media.external_id.in_(items.keys())
            )
        )
    }
    for key, fields in items.items():
        m = existing.get(key) or Media(id=uid(), account=a.id, external_id=key)
        m.title, m.kind, m.url, m.status = (
            fields["title"],
            fields["kind"],
            fields["url"],
            fields["status"],
        )
        m.published = (
            utc(datetime.fromisoformat(fields["published"]))
            if fields["published"]
            else None
        )
        db.add(m)
        db.flush()
        record(db, a.id, a.provider, fields["metrics"], media=m.id)
    for start, end, values in reports:
        record(db, a.id, a.provider + "_insights", values, start=start, end=end)


def claim():
    with Session.begin() as db:
        cutoff = now() - timedelta(minutes=15)
        stuck = sa.select(Run.id).where(Run.state == "running", Run.started < cutoff)
        db.execute(
            sa.update(Account)
            .where(Account.active_run.in_(stuck))
            .values(active_run=None, due=now())
        )
        db.execute(
            sa.update(Run)
            .where(Run.state == "running", Run.started < cutoff)
            .values(state="failed", error="interrupted", finished=now())
        )
        ready = sa.and_(Account.active_run.is_(None), Account.due <= now())
        key = db.scalar(
            sa.select(Account.id).where(ready).order_by(Account.due).limit(1)
        )
        if not key:
            return
        run = Run(id=uid(), account=key, state="running")
        if db.execute(
            sa.update(Account)
            .where(Account.id == key, ready)
            .values(active_run=run.id, due=None)
        ).rowcount:
            db.add(run)
            return db.get(Account, key), run.id


def guard(db, a, run, **values):
    return db.execute(
        sa.update(Account)
        .where(Account.id == a.id, Account.active_run == run)
        .values(**values)
    ).rowcount


def sync(a, run, origin):
    p = adapter(a, origin)
    try:
        if p.setup():
            raise ProviderError(p.setup())
        tokens = unseal(a)
        if utc(a.expires) <= now() + timedelta(minutes=2):
            tokens, expires = p.refresh(tokens)
            with Session.begin() as db:
                if not guard(db, a, run, credentials=seal(tokens), expires=expires):
                    return
        token = tokens["access"]
        profile = p.account(token)
        if profile["external_id"] != a.external_id:
            raise ProviderError("reauth_required")
        detail = p.scopes[1] in a.scopes and (
            not a.last_detail
            or utc(a.last_detail) < now() - timedelta(hours=12)
            or a.manual is not None
        )
        items, cursor = p.pages(token, profile, a.cursor, detail)
        reports = list(p.fetch_metrics(token, profile)) if detail else []
        with Session.begin() as db:
            if not guard(
                db,
                a,
                run,
                active_run=None,
                credentials=seal(tokens),
                failures=0,
                manual=None,
                due=now() + timedelta(minutes=a.interval),
                status=status(a, p.warning if detail else a.error),
                error=p.warning
                if detail
                or a.error not in ("limited_permissions", "unsupported_request")
                else a.error,
                last_sync=now(),
                last_detail=now() if detail else a.last_detail,
                cursor=cursor,
            ):
                return
            save_result(db, db.get(Account, a.id), profile, items, reports)
            db.execute(
                sa.update(Run)
                .where(Run.id == run)
                .values(
                    state="partial" if p.warning else "complete",
                    requests=p.requests,
                    finished=now(),
                    error=p.warning,
                )
            )
        return
    except ProviderError as exc:
        error, retry = exc.code, exc.retry
    except Exception:
        # Never log responses, request headers, token values or database parameters.
        error, retry = "invalid_response", 0
    with Session.begin() as db:
        due = None
        if (
            error
            in ("provider_error", "network_error", "rate_limited", "invalid_response")
            and a.failures < 4
        ):
            due = now() + timedelta(
                seconds=max(retry, 60 * 2**a.failures) + random.randrange(30)
            )
        state = (
            error
            if error in ("rate_limited", "reauth_required", "limited_permissions")
            else "error"
        )
        if guard(
            db,
            a,
            run,
            active_run=None,
            status=state,
            error=error,
            due=due,
            failures=a.failures + 1,
        ):
            db.execute(
                sa.update(Run)
                .where(Run.id == run)
                .values(
                    state="failed",
                    error=error,
                    finished=now(),
                    requests=p.requests,
                    retry=due,
                )
            )


def latest_review(db, draft):
    return db.scalar(
        sa.select(Review)
        .where(
            Review.draft == draft.id,
            Review.owner == draft.owner,
            Review.version == draft.version,
        )
        .order_by(Review.created.desc(), Review.id.desc())
        .limit(1)
    )


def simulate():
    with Session.begin() as db:
        for job in db.scalars(
            sa.select(Job)
            .where(Job.state == "scheduled", Job.scheduled <= now())
            .limit(20)
        ):
            # A conditional write serializes this final check with draft edits and rejection.
            if not db.execute(
                sa.update(Job)
                .where(Job.id == job.id, Job.state == "scheduled")
                .values(attempts=Job.attempts + 1)
            ).rowcount:
                continue
            draft = db.get(Draft, job.draft)
            review = latest_review(db, draft)
            account = db.get(Account, job.account)
            valid = (
                review
                and review.id == job.review
                and review.decision == "approved"
                and review.checked
                and job.revision == review.revision
                and job.account in review.targets
                and account
                and account.workspace == draft.workspace
                and account.owner == draft.owner == job.owner
            )
            job.state = "dry_run_complete" if valid else "cancelled"
            db.add(
                Audit(
                    owner=job.owner,
                    workspace=draft.workspace,
                    action="Social rehearsal " + job.state,
                )
            )


def tick():
    if CLOUD or os.getenv("PREVIEW_ONLY") == "1":
        raise RuntimeError("Only the local workspace can run social jobs.")
    simulate()
    for _ in range(2):
        work = claim()
        if not work:
            break
        sync(*work, os.getenv("PRIVATE_BASE_URL", "http://localhost:8090").rstrip("/"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        tick()
        if args.once:
            break
        time.sleep(30)
