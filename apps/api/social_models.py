"""Local social data. Credentials never share a field with profile or API data."""

import sqlalchemy as sa
from sqlalchemy.orm import mapped_column as col

from database import Base, now, uid


def pk():
    return col(sa.String(36), primary_key=True, default=uid)


def ref(table):
    return col(
        sa.ForeignKey(table + ".id", ondelete="CASCADE"), nullable=False, index=True
    )


def stamp(**kwargs):
    return col(sa.DateTime(timezone=True), **kwargs)


class Workspace(Base):
    __tablename__ = "workspaces"
    id = pk()
    owner = ref("owners")
    name = col(sa.String(80), nullable=False)
    __table_args__ = (sa.UniqueConstraint("owner", "name"),)


class Consent(Base):
    __tablename__ = "social_consent"
    digest = col(sa.String(64), primary_key=True)
    session = col(sa.ForeignKey("sessions.digest", ondelete="CASCADE"), nullable=False)
    owner = ref("owners")
    workspace = col(sa.String(36), nullable=False, server_default="main")
    provider = col(sa.String(16), nullable=False)
    verifier = col(sa.LargeBinary, nullable=False)
    expires = stamp(nullable=False)
    __table_args__ = (
        sa.UniqueConstraint(
            "owner", "workspace", "provider", name="uq_workspace_" + __tablename__
        ),
    )


class Account(Base):
    __tablename__ = "social_connections"
    id = pk()
    owner = ref("owners")
    workspace = col(sa.String(36), nullable=False, server_default="main")
    provider = col(sa.String(16), nullable=False)
    external_id = col(sa.String(128), nullable=False)
    username = col(sa.Text)
    name = col(sa.Text, nullable=False)
    avatar = col(sa.Text)
    status = col(sa.String(32), nullable=False)
    scopes = col(sa.JSON, nullable=False)
    credentials = col(sa.LargeBinary, nullable=False)
    expires = stamp(nullable=False)
    created = stamp(default=now, nullable=False)
    updated = stamp(default=now, onupdate=now, nullable=False)
    last_sync = stamp()
    last_detail = stamp()
    manual = stamp()
    due = stamp(index=True)
    active_run = col(sa.String(36))
    failures = col(sa.Integer, default=0, nullable=False)
    error = col(sa.String(48))
    cursor = col(sa.Text)
    interval = col(sa.Integer, default=60, nullable=False)
    __table_args__ = (
        sa.UniqueConstraint(
            "owner", "workspace", "provider", name="uq_workspace_social_connections"
        ),
        sa.UniqueConstraint(
            "owner", "provider", "external_id", name="uq_social_identity"
        ),
    )


class Run(Base):
    __tablename__ = "sync_runs"
    id = pk()
    account = ref("social_connections")
    state = col(sa.String(24), nullable=False)
    started = stamp(default=now, nullable=False, index=True)
    finished = stamp()
    retry = stamp()
    requests = col(sa.Integer, default=0, nullable=False)
    error = col(sa.String(48))


class Media(Base):
    __tablename__ = "social_media_items"
    id = pk()
    account = ref("social_connections")
    external_id = col(sa.String(128), nullable=False)
    title = col(sa.Text, nullable=False)
    url = col(sa.Text)
    kind = col(sa.String(32), nullable=False)
    published = stamp(index=True)
    status = col(sa.String(32), nullable=False)
    __table_args__ = (sa.UniqueConstraint("account", "external_id"),)


class Metric(Base):
    __tablename__ = "metric_snapshots"
    id = pk()
    account = ref("social_connections")
    media = col(sa.ForeignKey("social_media_items.id", ondelete="CASCADE"))
    key = col(sa.String(100), nullable=False)
    value = col(sa.Float)
    unit = col(sa.String(20), nullable=False)
    start = stamp()
    end = stamp()
    observed = stamp(default=now, nullable=False)
    source = col(sa.String(32), nullable=False)
    reason = col(sa.String(40))
    __table_args__ = (
        sa.Index("ix_metric_history", "account", "media", "key", "observed"),
        sa.Index("ix_metric_window", "account", "start"),
    )


class Review(Base):
    __tablename__ = "social_reviews"
    id = pk()
    owner = ref("owners")
    draft = ref("drafts")
    version = col(sa.Integer, nullable=False)
    revision = col(sa.String(64), nullable=False)
    targets = col(sa.JSON, nullable=False)
    decision = col(sa.String(24), nullable=False)
    notes = col(sa.Text, nullable=False)
    disclosure = col(sa.String(32), nullable=False)
    checked = col(sa.Boolean, nullable=False)
    created = stamp(default=now, nullable=False)


class Job(Base):
    __tablename__ = "publish_jobs"
    id = pk()
    owner = ref("owners")
    draft = ref("drafts")
    account = ref("social_connections")
    review = ref("social_reviews")
    revision = col(sa.String(64), nullable=False)
    key = col(sa.String(64), nullable=False, unique=True)
    state = col(sa.String(24), nullable=False)
    scheduled = stamp(nullable=False, index=True)
    created = stamp(default=now, nullable=False)
    updated = stamp(default=now, onupdate=now, nullable=False)
    attempts = col(sa.Integer, default=0, nullable=False)
    error = col(sa.String(48))
    provider_id = col(sa.String(128))
