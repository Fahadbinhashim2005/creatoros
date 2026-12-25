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


def test_local_recovery(client, tmp_path):
    import sqlite3
    from contextlib import closing

    from snapshots import copy_verified, snapshot

    if engine.dialect.name != "sqlite":
        pytest.skip("SQLite backup only")
    login(client)
    item = client.post("/api/v1/content", json=idea).json()
    source = Path(engine.url.database)
    saved = snapshot(source)
    recovered = tmp_path / "recovered.db"
    copy_verified(saved, recovered, recovery=True)
    with closing(sqlite3.connect(recovered)) as db:
        assert db.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
        assert db.execute(
            "SELECT title,script FROM drafts WHERE id=?", (item["id"],)
        ).fetchone() == (idea["title"], idea["script"])
    assert client.get("/api/v1/me").is_success
    with pytest.raises(FileExistsError):
        copy_verified(saved, recovered, recovery=True)
    with pytest.raises(ValueError):
        empty = tmp_path / "empty.db"
        empty.touch()
        copy_verified(empty, tmp_path / "invalid.db")
    assert not (tmp_path / "invalid.db").exists()
    for day in range(1, 16):
        (saved.parent / f"test-daily-200001{day:02d}.db").touch()
    daily = snapshot(source, automatic=True)
    assert snapshot(source, automatic=True) == daily
    assert len(list(saved.parent.glob("test-daily-*.db"))) == 14
    assert saved.exists()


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


social = "/api/v1/social/"


@pytest.fixture
def providers(client, monkeypatch):
    import httpx
    from cryptography.fernet import Fernet

    from social_models import Account, Consent
    from social_providers import ANALYTICS, BASIC, INSIGHTS, PACIFIC, YT

    calls = []
    config = {
        "GOOGLE_CLIENT_ID": "test",
        "GOOGLE_CLIENT_SECRET": "server-only",
        "META_APP_ID": "test",
        "META_APP_SECRET": "server-only",
        "TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "GOOGLE_REDIRECT_URI": origin + social + "youtube/callback",
        "META_REDIRECT_URI": origin + social + "instagram/callback",
    }
    for k, v in config.items():
        monkeypatch.setenv(k, v)

    def request(method, url, headers, params=None, data=None, **kwargs):
        calls.append(url)
        assert "private-value" not in url
        if url.endswith("/token"):
            assert data["client_secret"] == "server-only"
            if "code" in data:
                assert len(data["code_verifier"]) >= 43
            body = {
                "access_token": "private-value",
                "refresh_token": "offline",
                "scope": YT + " " + ANALYTICS,
            }
        elif url.endswith("/access_token"):
            body = {
                "data": [
                    {
                        "access_token": "private-value",
                        "permissions": BASIC + "," + INSIGHTS,
                    }
                ]
            }
        elif url.endswith("/revoke"):
            body = {}
        else:
            assert headers["Authorization"] == "Bearer private-value"
            if url.endswith("/channels"):
                body = {
                    "items": [
                        {
                            "id": "channel",
                            "snippet": {"title": "Studio"},
                            "statistics": {
                                "hiddenSubscriberCount": True,
                                "subscriberCount": 42,
                                "viewCount": "0",
                            },
                            "contentDetails": {
                                "relatedPlaylists": {"uploads": "uploads"}
                            },
                        }
                    ]
                }
            elif url.endswith("/playlistItems"):
                body = {
                    "items": [
                        {"contentDetails": {"videoId": params.get("pageToken", "a")}}
                    ]
                }
                if "pageToken" not in params:
                    body["nextPageToken"] = "b"
            elif url.endswith("/videos"):
                body = {
                    "items": [
                        {
                            "id": params["id"],
                            "snippet": {"channelId": "channel", "title": "വീഡിയോ"},
                            "statistics": {"viewCount": "0"},
                        }
                    ]
                }
            elif url.endswith("/reports"):
                date = (
                    (now().astimezone(PACIFIC) - timedelta(days=2)).date().isoformat()
                )
                body = (
                    {
                        "columnHeaders": [{"name": "day"}, {"name": "views"}],
                        "rows": [[date, 9]],
                    }
                    if params["dimensions"] == "day"
                    else {"rows": [["SHORTS", 3]]}
                )
            elif url.endswith("/me"):
                body = {
                    "user_id": "410",
                    "account_type": "BUSINESS",
                    "username": "studio",
                    "followers_count": 0,
                }
            elif url.endswith("/media"):
                body = {
                    "data": [
                        {
                            "id": "42",
                            "caption": "Demo",
                            "media_type": "VIDEO",
                            "like_count": 5,
                        }
                    ]
                }
            elif url.endswith("/42/insights"):
                body = {"data": [{"name": "saved", "values": [{"value": 0}]}]}
            elif url.endswith("/410/insights"):
                body = {"data": [{"name": "views", "total_value": {"value": 13}}]}
            else:
                raise AssertionError("Unexpected provider request")
        return httpx.Response(200, json=body)

    monkeypatch.setattr(httpx, "request", request)
    login(client)
    yield calls
    with Session.begin() as db:
        db.execute(sa.delete(Account))
        db.execute(sa.delete(Consent))


def authorize(client, provider="youtube"):
    from urllib.parse import parse_qs, urlsplit

    r = client.post(social + provider + "/connect", json={})
    assert r.is_success and "server-only" not in r.text
    params = parse_qs(urlsplit(r.json()["url"]).query)
    if provider == "youtube":
        assert params["access_type"] == ["offline"] and params[
            "code_challenge_method"
        ] == ["S256"]
    if provider == "instagram":
        assert params["force_reauth"] == ["true"]
    assert "upload" not in r.text and "content_publish" not in r.text
    return {"state": params["state"][0], "code": "grant"}


def link(client, provider="youtube"):
    payload = authorize(client, provider)
    path = social + provider + "/callback"
    response = client.post(path, json=payload)
    assert response.is_success, response.text
    assert client.post(path, json=payload).status_code == 400
    rows = client.get(social + "connections")
    assert "private-value" not in rows.text
    return next(a for a in rows.json() if a["provider"] == provider)["id"]


def test_social_consent(client, providers):
    from social_models import Consent

    data = authorize(client)
    assert client.post(social + "instagram/callback", json=data).status_code == 400
    with TestClient(main.app, base_url=origin, headers={"Origin": origin}) as other:
        assert other.get(social + "connections").status_code == 401
        login(other)
        assert other.post(social + "youtube/callback", json=data).status_code == 400
    with Session.begin() as db:
        db.execute(sa.update(Consent).values(expires=now() - timedelta(seconds=1)))
    assert client.post(social + "youtube/callback", json=data).status_code == 400
    assert not providers


def test_social_data(client, providers, monkeypatch):
    from cryptography.fernet import Fernet

    from social import owned
    from social_models import Account, Metric
    from social_worker import claim, sync, tick, unseal

    key = link(client)
    with Session.begin() as db:
        a = db.get(Account, key)
        assert b"private-value" not in a.credentials
        assert unseal(a)["access"] == "private-value"
        with pytest.raises(main.HTTPException) as exc:
            owned(db, "different-owner", key)
        assert exc.value.status_code == 404
        a.expires = now()
    old = os.environ["TOKEN_ENCRYPTION_KEY"]
    new = Fernet.generate_key().decode()
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", new + "," + old)
    work = claim()
    assert work and not claim()
    sync(*work, origin)
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", new)
    with Session.begin() as db:
        a = db.get(Account, key)
        assert unseal(a)["refresh"] == "offline"
        assert a.last_sync, a.error
        a.due = now()
    tick()
    assert sum(u.endswith("/token") for u in providers) == 2
    assert (
        client.post(social + "connections/" + key + "/sync", json={}).status_code == 429
    )
    page = client.get(social + "media?account=" + key + "&limit=1").json()
    assert page["more"] and page["items"][0]["metrics"] == {
        "views": 0,
        "comments": None,
        "likes": None,
    }
    assert (
        len(client.get(social + "media/" + page["items"][0]["id"] + "/metrics").json())
        == 6
    )
    report = client.get(social + "overview?days=7").json()[0]
    assert report["totals"]["views"] == 9 and report["current"]["subscribers"] is None
    assert report["current"]["views"] == 0 and report["coverage"] == 1
    assert link(client) == key
    assert client.request("DELETE", social + "connections/" + key, json={}).is_success
    assert providers[-1].endswith("/revoke") and not claim()
    with Session() as db:
        assert not db.get(Account, key) and not db.scalar(sa.select(Metric))


def test_instagram(client, providers):
    from social_worker import tick

    key = link(client, "instagram")
    tick()
    data = client.get(social + "overview").json()[0]
    assert data["current"]["followers"] == 0 and data["totals"]["views"] == 13
    assert (
        client.get(social + "media?account=" + key).json()["items"][0]["metrics"][
            "saved"
        ]
        == 0
    )
    assert client.get(social + "overview?days=90").json()[0]["totals"] == {"views": 39}


def test_rate_and_scopes(client, providers, monkeypatch):
    import httpx

    from social_models import Account
    from social_providers import YT
    from social_worker import tick

    key = link(client)
    with Session.begin() as db:
        db.get(Account, key).scopes = [YT]
    tick()
    assert (
        client.get(social + "connections").json()[0]["status"] == "limited_permissions"
    )
    assert not any(u.endswith("/reports") for u in providers)
    with Session.begin() as db:
        db.get(Account, key).due = now()
    monkeypatch.setattr(
        httpx,
        "request",
        lambda *a, **k: httpx.Response(429, headers={"Retry-After": "333"}),
    )
    tick()
    with Session() as db:
        a = db.get(Account, key)
        assert a.status == "rate_limited" and main.as_utc(a.due) > now() + timedelta(
            seconds=320
        )


def test_approval(client, providers):
    from social_models import Job
    from social_worker import simulate

    key = link(client)
    draft = client.post("/api/v1/content", json=idea).json()["id"]
    path = social + "drafts/" + draft + "/"
    when = (now() + timedelta(minutes=10)).isoformat()
    assert (
        client.post(path + "schedule", json={"review": draft, "at": when}).status_code
        == 409
    )
    body = dict(
        version=1, targets=[key], rights=True, verified=True, disclosure="synthetic"
    )
    assert (
        client.post(path + "approve", json={**body, "verified": False}).status_code
        == 422
    )
    review = client.post(path + "approve", json=body).json()["id"]
    for _ in range(2):
        assert client.post(
            path + "schedule", json={"review": review, "at": when}
        ).is_success
    assert len(client.get(social + "publish-jobs").json()["jobs"]) == 1
    with Session.begin() as db:
        db.execute(sa.update(Job).values(scheduled=now()))
    simulate()
    assert (
        client.get(social + "publish-jobs").json()["jobs"][0]["state"]
        == "dry_run_complete"
    )
    review = client.post(path + "approve", json=body).json()["id"]
    assert client.post(
        path + "schedule", json={"review": review, "at": when}
    ).is_success
    assert client.put(
        "/api/v1/content/" + draft, json={**idea, "version": 1, "script": "മലയാളം"}
    ).is_success
    assert (
        client.post(path + "schedule", json={"review": review, "at": when}).status_code
        == 409
    )
    assert client.get(social + "publish-jobs").json()["jobs"][0]["state"] == "cancelled"
    assert len(providers) == 2


def test_provider_denial_and_recovery(client, providers, monkeypatch):
    import httpx

    from social_models import Account
    from social_providers import ANALYTICS
    from social_worker import tick

    denied = authorize(client)
    denied["code"] = None
    path = social + "youtube/callback"
    assert client.post(path, json=denied).status_code == 400
    assert not providers
    with monkeypatch.context() as m:
        m.setattr(
            httpx,
            "request",
            lambda *a, **k: httpx.Response(
                200, json={"access_token": "secret", "scope": ANALYTICS}
            ),
        )
        assert client.post(path, json=authorize(client)).status_code == 400
    key = link(client)
    with monkeypatch.context() as m:
        m.setattr(
            httpx,
            "request",
            lambda *a, **k: httpx.Response(503, json={"error": "private-value"}),
        )
        tick()
        data = client.get(social + "connections/" + key + "/sync-status")
        assert "private-value" not in data.text
        assert data.json()[0]["retry"]
    with Session.begin() as db:
        a = db.get(Account, key)
        assert a.failures == 1
        a.due = now()
    tick()
    with Session.begin() as db:
        a = db.get(Account, key)
        assert a.status == "connected" and a.failures == 0
        a.due = now()
    with monkeypatch.context() as m:
        m.setattr(
            httpx,
            "request",
            lambda *a, **k: httpx.Response(401, json={"error": "invalid_grant"}),
        )
        tick()
    assert client.get(social + "connections").json()[0]["status"] == "reauth_required"
    assert link(client) == key


def test_rejection_and_account_binding(client, providers):
    key = link(client)
    other = link(client, "instagram")
    draft = client.post("/api/v1/content", json={**idea, "platform": "YouTube"}).json()[
        "id"
    ]
    path = social + "drafts/" + draft + "/"
    body = dict(
        version=1, targets=[other], rights=True, verified=True, disclosure="original"
    )
    assert client.post(path + "approve", json=body).status_code == 422
    review = client.post(path + "approve", json={**body, "targets": [key]}).json()["id"]
    assert client.post(
        path + "reject", json={"version": 1, "notes": "Recheck sources"}
    ).is_success
    when = (now() + timedelta(minutes=10)).isoformat()
    assert (
        client.post(path + "schedule", json={"review": review, "at": when}).status_code
        == 409
    )
    assert (
        client.get(social + "publish-jobs").json()["reviews"][draft]["decision"]
        == "rejected"
    )


def test_workspace_isolation(client, providers, monkeypatch):
    from social_providers import YouTube
    from social_worker import tick

    channel = link(client)
    tick()
    draft = client.post("/api/v1/content", json=idea).json()["id"]
    other = client.post(social + "workspaces", json={"name": "Second channel"}).json()[
        "id"
    ]
    data = authorize(client)
    client.headers["X-Workspace-Id"] = other
    path = social + "youtube/callback"
    assert client.post(path, json=data).status_code == 400
    assert client.get("/api/v1/overview").json()["drafts"] == []
    assert (
        client.put("/api/v1/content/" + draft, json={**idea, "version": 1}).status_code
        == 409
    )
    assert client.get(social + "overview").json() == []
    assert client.get(social + "media?account=" + channel).status_code == 404
    assert (
        client.request("DELETE", social + "connections/" + channel, json={}).status_code
        == 404
    )
    assert client.post(path, json=authorize(client)).status_code == 409
    original = YouTube.account
    monkeypatch.setattr(
        YouTube,
        "account",
        lambda self, token: dict(original(self, token), external_id="second"),
    )
    second = link(client)
    assert second != channel
    assert client.get(social + "connections").json()[0]["external_id"] == "second"
    del client.headers["X-Workspace-Id"]
    assert client.get(social + "connections").json()[0]["id"] == channel
    assert (
        client.get(social + "connections/" + second + "/sync-status").status_code == 404
    )
    assert client.get(social + "overview").json()[0]["totals"]["views"] == 9


def test_unified_import(client, providers, monkeypatch):
    import httpx

    from social_models import Account
    from social_worker import tick, unseal

    monkeypatch.delenv("META_APP_SECRET")
    token = secrets.token_urlsafe(40)

    def request(method, url, headers, params, **kw):
        assert headers["Authorization"] == "Bearer " + token
        assert url.startswith("https://graph.facebook.com/") and token not in url
        item = dict(id="9876", username="studio", followers_count=0, media_count=1)
        if url.endswith("/assigned_instagram_accounts"):
            result = {"data": [item]}
        elif url.endswith("/9876"):
            result = item
        elif url.endswith("/media"):
            result = {"data": []}
        else:
            result = {"data": [{"name": "views", "total_value": {"value": 10}}]}
        return httpx.Response(200, json=result)

    monkeypatch.setattr(httpx, "request", request)
    path = social + "instagram/import"
    assert (
        client.post(path, json=dict(token=token, username="wrong")).status_code == 400
    )
    assert client.post(path, json=dict(token=token, username="@Studio")).is_success
    tick()
    rows = client.get(social + "connections")
    assert token not in rows.text
    a = rows.json()[1]
    assert a["unified"] and not a["setup"] and a["last_sync"]
    assert client.get(social + "overview").json()[0]["totals"]["views"] == 10
    with Session() as db:
        account = db.get(Account, a["id"])
        assert (
            token.encode() not in account.credentials
            and unseal(account)["access"] == token
        )
