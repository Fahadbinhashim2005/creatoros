"""Read cached reports, selecting one observation per metric and interval."""

from datetime import timedelta

import sqlalchemy as sa

from database import now
from social_models import Media, Metric
from social_providers import PACIFIC
from social_worker import utc


def latest(db, *filters):
    rank = (
        sa.func.row_number()
        .over(
            partition_by=(Metric.media, Metric.key, Metric.start, Metric.end),
            order_by=(Metric.observed.desc(), Metric.id.desc()),
        )
        .label("rank")
    )
    ranked = sa.select(Metric.id, rank).where(*filters).subquery()
    return db.scalars(
        sa.select(Metric)
        .join(ranked, Metric.id == ranked.c.id)
        .where(ranked.c.rank == 1)
    )


def overview(db, a, days):
    youtube = a.provider == "youtube"
    today = now().astimezone(PACIFIC) if youtube else now()
    end = today.replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    current = {}
    daily = {}
    previous = None
    traffic = {}
    # Keep yesterday's last computed Meta period available until the next sync.
    windows = {}
    for m in latest(
        db,
        Metric.account == a.id,
        Metric.media.is_(None),
        sa.or_(
            Metric.start.is_(None),
            Metric.start >= utc(start) - timedelta(days=days + 3),
        ),
    ):
        if not m.start:
            current[m.key] = m.value
        elif m.key.startswith("traffic_"):
            if days == 90 and utc(m.end) == utc(end):
                traffic[m.key[8:]] = m.value
        elif youtube and utc(start - timedelta(days=days)) <= utc(m.start) < utc(end):
            date = utc(m.start).astimezone(PACIFIC).date().isoformat()
            daily.setdefault(date, {})[m.key] = m.value
        elif not youtube and m.end - m.start == timedelta(days=min(days, 30)):
            windows.setdefault(utc(m.end), {})[m.key] = m.value
    if youtube:
        series = [
            {"date": date, **daily.get(date, {})}
            for date in (
                (start + timedelta(days=i)).date().isoformat() for i in range(days)
            )
        ]
        coverage = sum(point.get("views") is not None for point in series)
        prior = [
            daily.get((start - timedelta(days=i)).date().isoformat(), {}).get("views")
            for i in range(1, days + 1)
        ]
        if coverage == days and None not in prior:
            previous = sum(prior)
        totals = {}
        for key in (
            "views",
            "engagedViews",
            "estimatedMinutesWatched",
            "subscribersGained",
            "subscribersLost",
            "likes",
            "comments",
            "shares",
        ):
            values = [
                point[key]
                for point in series
                if point.get("views") is not None and point.get(key) is not None
            ]
            if len(values) == coverage and coverage:
                totals[key] = sum(values)
        if all(k in totals for k in ("likes", "comments", "shares")):
            totals["total_interactions"] = sum(
                totals[k] for k in ("likes", "comments", "shares")
            )
    else:
        if days == 90:
            # Only disjoint windows can be combined. Reach counts unique people
            # and cannot be added even when the reporting dates do not overlap.
            combined = {}
            for d in windows:
                parts = [windows.get(d - timedelta(days=i), {}) for i in (0, 30, 60)]
                combined[d] = {
                    k: sum(part[k] for part in parts)
                    for k in ("views", "total_interactions")
                    if all(part.get(k) is not None for part in parts)
                }
            windows = combined
        if windows:
            end = max(windows)
            start = end - timedelta(days=days)
        totals = windows.get(end, {})
        coverage = days if totals.get("views") is not None else 0
        if coverage:
            previous = windows.get(start, {}).get("views")
        series = [
            dict(date=d.date().isoformat(), **windows[d])
            for d in sorted(windows)
            if start < d <= end
        ]
    return dict(
        provider=a.provider,
        current=current,
        totals=totals,
        coverage=coverage,
        previous_views=previous,
        traffic=traffic,
        series=series,
        start=utc(start),
        end=utc(end),
        zone="America/Los_Angeles" if youtube else "UTC",
    )


def media_page(db, account, offset, limit):
    rows = list(
        db.scalars(
            sa.select(Media)
            .where(Media.account == account)
            .order_by(Media.published.desc().nullslast(), Media.id)
            .offset(offset)
            .limit(limit + 1)
        )
    )
    metrics = {}
    for m in latest(
        db, Metric.account == account, Metric.media.in_([row.id for row in rows])
    ):
        metrics.setdefault(m.media, {})[m.key] = m.value
    return dict(
        more=len(rows) > limit,
        items=[
            dict(
                id=m.id,
                title=m.title,
                url=m.url,
                kind=m.kind,
                status=m.status,
                published=utc(m.published),
                metrics=metrics.get(m.id, {}),
            )
            for m in rows[:limit]
        ],
    )
