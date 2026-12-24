import os
import secrets
import tempfile
from datetime import timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

folder = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = os.environ.get(
    "CREATOROS_TEST_DB", f"sqlite:///{Path(folder.name) / 'test.db'}"
)
os.environ["PRIVATE_BASE_URL"] = "https://localhost:8091"
import main
from database import Login, LoginBudget, Session, engine, neon_url, now
from manage import bootstrap, migrate

origin = main.origin
credentials = {"email": "owner@example.test", "password": secrets.token_urlsafe(20)}
idea = {"title": "A new idea", "script": "Start here", "platform": "Both"}


@pytest.fixture(scope="module", autouse=True)
def schema():
    assert not sa.inspect(engine).get_table_names()
    migrate()
    migrate()
    bootstrap(**credentials)
    yield
    engine.dispose()
    folder.cleanup()


@pytest.fixture
def client():
    main.attempts.clear()
    with TestClient(main.app, base_url=origin, headers={"Origin": origin}) as c:
        yield c


def login(c):
    r = c.post("/api/v1/auth/login", json=credentials)
    assert r.status_code == 200
    assert all(
        x in r.headers["set-cookie"] for x in ("HttpOnly", "Secure", "SameSite=strict")
    )
    profile = c.get("/api/v1/me").json()
    assert (
        profile["publishing_paused"]
        and not profile["paid_ai"]
        and not profile["live_payments"]
    )
    c.headers["X-CSRF-Token"] = profile["csrf"]


def test_closed(client):
    with pytest.raises(ValueError):
        bootstrap(**credentials)
    for url in ("/api/v1/overview", "/api/v1/me"):
        assert client.get(url).status_code == 401
    for url in (
        "/docs",
        "/openapi.json",
        "/api/v1/publishing/resume",
        "/api/v1/approvals",
    ):
        assert client.get(url).status_code == 404
    assert client.post("/api/v1/content", json=idea).status_code == 401
    assert client.get("/api/v1/me", headers={"Host": "invalid.test"}).status_code == 400


def test_csrf_logout(client):
    assert (
        client.post(
            "/api/v1/auth/login",
            headers={"Origin": "https://other.test"},
            json=credentials,
        ).status_code
        == 403
    )
    login(client)
    key = client.cookies.get(main.cookie)
    assert (
        client.post(
            "/api/v1/content", json=idea, headers={"X-CSRF-Token": "wrong"}
        ).status_code
        == 403
    )
    assert client.post("/api/v1/auth/logout", json={}).is_success
    client.cookies.set(main.cookie, key)
    assert client.get("/api/v1/me").status_code == 401


def test_draft_conflict(client):
    login(client)
    assert (
        client.post("/api/v1/content", json={**idea, "title": " "}).status_code == 422
    )
    item = client.post("/api/v1/content", json=idea).json()
    path = "/api/v1/content/" + item["id"]
    update = {**idea, "title": "Update", "version": 1}
    assert client.put(path, json=update).is_success
    assert client.put(path, json=update).status_code == 409
    data = client.get("/api/v1/overview")
    assert data.json()["drafts"][0]["version"] == 2
    assert data.headers["cache-control"] == "no-store"


def test_two_sessions(client):
    login(client)
    with TestClient(main.app, base_url=origin, headers={"Origin": origin}) as other:
        login(other)
        change = {"connected": False, "version": 1}
        assert client.post("/api/v1/connections/youtube", json=change).is_success
        assert other.post("/api/v1/connections/youtube", json=change).status_code == 409
        assert other.get("/api/v1/overview").json()["youtube"] is False


def test_expired(client):
    login(client)
    with Session.begin() as db:
        db.execute(sa.update(Login).values(expires=now() - timedelta(seconds=1)))
    assert client.get("/api/v1/me").status_code == 401


def test_throttle(client):
    for attempt in range(7):
        result = client.post(
            "/api/v1/auth/login", json={**credentials, "password": "bad"}
        )
        assert result.status_code == (429 if attempt == 6 else 401)


def test_cloud_config(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "creatoros-test.vercel.app")
    assert main.cloud_origin() == "https://creatoros-test.vercel.app"
    monkeypatch.setenv("VERCEL_ENV", "preview")
    with pytest.raises(RuntimeError):
        main.cloud_origin()
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "invalid.example")
    with pytest.raises(RuntimeError):
        main.cloud_origin()
    sample = "postgresql://test:example@ep-example-pooler.ap-southeast-1.aws.neon.tech/creatoros"
    parsed = neon_url(sample + "?sslmode=disable", True)
    assert parsed.query["sslmode"] == "verify-full"
    assert parsed.drivername == "postgresql+psycopg"
    for bad in [
        "sqlite:///local.db",
        sample.replace("-pooler", ""),
        sample.replace("neon.tech", "example.test"),
    ]:
        with pytest.raises(RuntimeError):
            neon_url(bad, True)


def test_shared_cloud_throttle(client, monkeypatch):
    monkeypatch.setattr(main, "CLOUD", True)
    with Session.begin() as db:
        db.execute(sa.update(LoginBudget).values(minute=0, attempts=0))
    for n in range(7):
        main.attempts.clear()
        response = client.post(
            "/api/v1/auth/login", json={**credentials, "password": "invalid"}
        )
        assert response.status_code == (429 if n == 6 else 401)
    with Session.begin() as db:
        db.execute(sa.update(LoginBudget).values(minute=0))
    login(client)


@pytest.mark.skipif(
    engine.dialect.name != "postgresql", reason="Requires disposable PostgreSQL"
)
def test_cloud_role(monkeypatch, client):
    from cloud_setup import configure_role

    password = secrets.token_urlsafe(28)
    configure_role(password)
    limited = sa.create_engine(
        engine.url.set(username="creatoros_app", password=password)
    )
    try:
        monkeypatch.setattr(
            main, "Session", sa.orm.sessionmaker(limited, expire_on_commit=False)
        )
        monkeypatch.setattr(main, "CLOUD", True)
        login(client)
        assert client.post("/api/v1/content", json=idea).status_code == 201
        data = client.get("/api/v1/overview").json()
        assert client.post(
            "/api/v1/connections/instagram",
            json={"version": data["version"], "connected": False},
        ).is_success
        assert client.post("/api/v1/auth/logout", json={}).is_success
        with limited.connect() as connection:
            for table, privilege in [
                ("owners", "INSERT"),
                ("audit_logs", "DELETE"),
                ("drafts", "DELETE"),
            ]:
                assert not connection.scalar(
                    sa.text("SELECT has_table_privilege(:t,:p)"),
                    dict(t=table, p=privilege),
                )
            assert not connection.scalar(
                sa.text("SELECT has_column_privilege('owners','password','UPDATE')")
            )
    finally:
        limited.dispose()
