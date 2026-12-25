import os
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import certifi
import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, mapped_column, sessionmaker

ROOT = Path(__file__).resolve().parent.parent.parent
LOCAL = ROOT / "local"
CLOUD = os.environ.get("CREATOROS_CLOUD") == "1"


def neon_url(raw: str, pooled: bool):
    parsed = sa.engine.make_url(raw)
    host = parsed.host or ""
    if (
        parsed.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}
        or not host.endswith(".neon.tech")
        or host.split(".")[0].endswith("-pooler") != pooled
        or not parsed.username
        or not parsed.password
        or not parsed.database
    ):
        raise RuntimeError("Expected a dedicated Neon PostgreSQL connection.")
    return parsed.set(
        drivername="postgresql+psycopg",
        query={
            "sslmode": "verify-full",
            "sslrootcert": certifi.where(),
            "connect_timeout": "10",
        },
    )


if CLOUD:
    engine = sa.create_engine(
        neon_url(os.environ["DATABASE_URL"], True),
        poolclass=sa.pool.NullPool,
        connect_args={"prepare_threshold": None},
    )
else:
    url = os.getenv("DATABASE_URL")
    if not url:
        LOCAL.mkdir(exist_ok=True)
        url = f"sqlite:///{LOCAL / 'creatoros-demo.db'}"
    engine = sa.create_engine(url, pool_pre_ping=True)
if engine.dialect.name == "sqlite":

    @sa.event.listens_for(engine, "connect")
    def sqlite_keys(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")


Session = sessionmaker(engine, expire_on_commit=False)


@contextmanager
def transaction():
    with Session.begin() as db:
        yield db


def now():
    return datetime.now(UTC)


def uid():
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class LoginBudget(Base):
    __tablename__ = "login_budget"
    id = mapped_column(sa.Integer, primary_key=True, autoincrement=False)
    minute = mapped_column(sa.BigInteger, nullable=False)
    attempts = mapped_column(sa.Integer, nullable=False)


class Owner(Base):
    __tablename__ = "owners"
    id = mapped_column(sa.String(36), primary_key=True, default=uid)
    singleton = mapped_column(sa.Integer, unique=True, nullable=False, default=1)
    email = mapped_column(sa.String(254), nullable=False)
    password = mapped_column(sa.Text, nullable=False)
    version = mapped_column(sa.Integer, nullable=False, default=1)
    youtube = mapped_column(sa.Boolean, nullable=False, default=True)
    instagram = mapped_column(sa.Boolean, nullable=False, default=True)
    __table_args__ = (sa.CheckConstraint("singleton = 1"),)


class Login(Base):
    __tablename__ = "sessions"
    digest = mapped_column(sa.String(64), primary_key=True)
    owner = mapped_column(sa.ForeignKey("owners.id"), nullable=False)
    csrf = mapped_column(sa.String(64), nullable=False)
    expires = mapped_column(sa.DateTime(timezone=True), nullable=False)


class Draft(Base):
    __tablename__ = "drafts"
    if not CLOUD:
        workspace = mapped_column(
            sa.String(36), nullable=False, server_default="main", index=True
        )
    id = mapped_column(sa.String(36), primary_key=True, default=uid)
    owner = mapped_column(sa.ForeignKey("owners.id"), nullable=False)
    title = mapped_column(sa.String(120), nullable=False)
    script = mapped_column(sa.Text, nullable=False)
    platform = mapped_column(sa.String(20), nullable=False)
    version = mapped_column(sa.Integer, nullable=False, default=1)
    updated = mapped_column(sa.DateTime(timezone=True), nullable=False, default=now)


class Audit(Base):
    __tablename__ = "audit_logs"
    if not CLOUD:
        workspace = mapped_column(
            sa.String(36), nullable=False, server_default="main", index=True
        )
    id = mapped_column(sa.String(36), primary_key=True, default=uid)
    owner = mapped_column(sa.ForeignKey("owners.id"), nullable=False)
    action = mapped_column(sa.String(80), nullable=False)
    created = mapped_column(sa.DateTime(timezone=True), nullable=False, default=now)
