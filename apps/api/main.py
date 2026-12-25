import hashlib
import os
import re
import secrets
import time
from datetime import UTC, timedelta
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

import sqlalchemy as sa
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from database import (
    CLOUD,
    ROOT,
    Audit,
    Draft,
    Login,
    LoginBudget,
    Owner,
    Session,
    now,
    uid,
)

for key, default in {
    "DEMO_MODE": "true",
    "PUBLISHING_PAUSED": "true",
    "SOCIAL_PUBLISH_ENABLED": "false",
    "PAID_AI_ENABLED": "false",
    "LIVE_PAYMENTS_ENABLED": "false",
    "MONTHLY_AI_BUDGET_INR": "0",
}.items():
    if os.getenv(key, default).lower() != default:
        raise RuntimeError(f"{key} must remain {default} in this build.")


def cloud_origin():
    host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL", "")
    if os.environ.get("VERCEL_ENV") != "production" or not re.fullmatch(
        r"[a-z0-9][a-z0-9-]*\.vercel\.app", host
    ):
        raise RuntimeError("The cloud app requires its production Vercel hostname.")
    return "https://" + host


origin = (
    cloud_origin()
    if CLOUD
    else os.getenv("PRIVATE_BASE_URL", "http://localhost:8090").rstrip("/")
)
address = urlsplit(origin)
if not CLOUD and (
    address.scheme not in ("http", "https")
    or address.hostname
    not in (
        "127.0.0.1",
        "localhost",
    )
):
    raise RuntimeError("This build is for loopback use only.")
dist = (
    Path(__file__).resolve().parent / "ui"
    if CLOUD
    else ROOT / "apps/control-center/dist"
)
app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
api = "/api/v1"
preview = not CLOUD and os.getenv("PREVIEW_ONLY") == "1"
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe())
attempts = []
lock = Lock()
cookie = "__Host-creatoros"


@app.middleware("http")
async def protect(request: Request, call_next):
    scheme = (
        request.headers.get("x-forwarded-proto", request.url.scheme)
        if CLOUD
        else request.url.scheme
    )
    if request.headers.get("host") != address.netloc or scheme != address.scheme:
        return JSONResponse({"detail": "Unexpected application address."}, 400)
    if CLOUD and request.method not in ("GET", "HEAD"):
        length = request.headers.get("content-length", "0")
        if not length.isdecimal() or len(length) > 8 or int(length) > 100000:
            return JSONResponse({"detail": "Request too large."}, 413)
    if preview and request.url.path.startswith("/api/"):
        message = (
            "Sign in to your local workspace."
            if request.url.path == "/api/v1/me"
            else "Use Start CreatorOS.cmd to sign in to the private app."
        )
        return JSONResponse(
            {"detail": message}, 401, headers={"Cache-Control": "no-store"}
        )
    if request.method not in ("HEAD", "GET") and (
        request.headers.get("origin") != origin
        or request.headers.get("content-type", "").split(";")[0] != "application/json"
    ):
        return JSONResponse({"detail": "Origin or content type rejected."}, 403)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            "X-Request-ID": uid(),
        }
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Check the fields and try again."}, 422)


def database():
    with Session() as db:
        yield db


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def as_utc(value):
    # SQLite drops timezone information. PostgreSQL may return local offsets.
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def current(request: Request, db=Depends(database)):
    token = request.cookies.get(cookie, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise HTTPException(401, "Sign in to your workspace.")
    login = db.get(Login, digest(token))
    if not login or as_utc(login.expires) <= now():
        raise HTTPException(401, "Sign in to your workspace.")
    if request.method != "GET" and not secrets.compare_digest(
        request.headers.get("x-csrf-token", "").encode(), login.csrf.encode()
    ):
        raise HTTPException(403, "Refresh the page and try again.")
    login.workspace = "main"
    if not CLOUD and not preview:
        key = request.headers.get("x-workspace-id", "main")
        if key != "main":
            workspace = db.get(social.Workspace, key)
            if not workspace or workspace.owner != login.owner:
                raise HTTPException(404, "Workspace unavailable.")
        login.workspace = key
    return login


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


def limit_login(db):
    if CLOUD:
        # One owner, one shared budget across concurrent serverless instances.
        minute = int(time.time() // 60)
        count = db.scalar(
            sa.update(LoginBudget)
            .where(LoginBudget.id == 1)
            .values(
                minute=minute,
                attempts=sa.case(
                    (LoginBudget.minute == minute, LoginBudget.attempts + 1), else_=1
                ),
            )
            .returning(LoginBudget.attempts)
        )
        db.commit()
        if count is None or count > 6:
            raise HTTPException(429, "Too many attempts. Wait one minute.")
        return
    with lock:
        t = time.monotonic()
        attempts[:] = [a for a in attempts if a > t - 60]
        if len(attempts) >= 6:
            raise HTTPException(429, "Too many attempts. Wait one minute.")
        attempts.append(t)


@app.post(api + "/auth/login")
def sign_in(
    data: Credentials, request: Request, response: Response, db=Depends(database)
):
    limit_login(db)
    user = db.scalar(sa.select(Owner).where(Owner.email == data.email.strip().lower()))
    try:
        hasher.verify(user.password if user else dummy, data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Incorrect email or password.") from None
    if not user:
        raise HTTPException(401, "Incorrect email or password.")
    token = secrets.token_urlsafe(32)
    old = digest(request.cookies.get(cookie, ""))
    db.execute(sa.delete(Login).where((Login.digest == old) | (Login.expires <= now())))
    db.add(
        Login(
            owner=user.id,
            digest=digest(token),
            csrf=secrets.token_urlsafe(32),
            expires=now() + timedelta(hours=12),
        )
    )
    db.add(Audit(owner=user.id, action="Signed in"))
    db.commit()
    response.set_cookie(
        cookie,
        token,
        max_age=43200,
        secure=True,
        httponly=True,
        samesite="strict",
        path="/",
    )
    return {"ok": True}


@app.post(api + "/auth/logout")
def logout(response: Response, login=Depends(current), db=Depends(database)):
    db.add(Audit(owner=login.owner, action="Signed out"))
    db.delete(login)
    db.commit()
    response.delete_cookie(cookie, secure=True, httponly=True, samesite="strict")
    return {"ok": True}


@app.get(api + "/me")
def profile(login=Depends(current), db=Depends(database)):
    return {
        "email": db.get(Owner, login.owner).email,
        "csrf": login.csrf,
        "mode": "demo",
        "publishing_paused": True,
        "paid_ai": False,
        "live_payments": False,
    }


@app.get(api + "/overview")
def overview(login=Depends(current), db=Depends(database)):
    owner = db.get(Owner, login.owner)
    drafts = db.scalars(
        sa.select(Draft)
        .where(
            Draft.owner == owner.id,
            True if CLOUD else Draft.workspace == login.workspace,
        )
        .order_by(Draft.updated.desc())
    )
    return {
        "youtube": owner.youtube,
        "instagram": owner.instagram,
        "version": owner.version,
        "drafts": [
            {
                "id": d.id,
                "title": d.title,
                "script": d.script,
                "platform": d.platform,
                "version": d.version,
                "updated": as_utc(d.updated),
            }
            for d in drafts
        ],
        "audit": [
            {"action": a.action, "created": as_utc(a.created)}
            for a in db.scalars(
                sa.select(Audit)
                .where(
                    Audit.owner == owner.id,
                    True if CLOUD else Audit.workspace == login.workspace,
                )
                .order_by(Audit.created.desc())
                .limit(10)
            )
        ],
    }


class Connection(BaseModel):
    connected: bool = Field(strict=True)
    version: int = Field(ge=1)


@app.post(api + "/connections/{provider}")
def toggle(
    provider: Literal["youtube", "instagram"],
    data: Connection,
    login=Depends(current),
    db=Depends(database),
):
    result = db.execute(
        sa.update(Owner)
        .where(Owner.id == login.owner, Owner.version == data.version)
        .values({provider: data.connected, "version": Owner.version + 1})
    )
    if not result.rowcount:
        raise HTTPException(409, "Connection changed. Refresh and try again.")
    db.add(
        Audit(
            owner=login.owner,
            action=("Connected" if data.connected else "Disconnected")
            + f" demo {provider}",
        )
    )
    db.commit()
    return {"ok": True}


class Idea(BaseModel):
    title: str = Field(min_length=1, max_length=120, pattern=r"\S")
    script: str = Field(max_length=12000)
    platform: Literal["YouTube", "Instagram", "Both"]


class Edit(Idea):
    version: int = Field(ge=1)


@app.post(api + "/content", status_code=201)
def create(data: Idea, login=Depends(current), db=Depends(database)):
    item = Draft(owner=login.owner, **data.model_dump())
    if not CLOUD:
        item.workspace = login.workspace
    db.add_all(
        [
            item,
            Audit(
                owner=login.owner,
                action="Created draft",
                **({} if CLOUD else {"workspace": login.workspace}),
            ),
        ]
    )
    db.commit()
    return {"id": item.id}


@app.put(api + "/content/{draft_id}")
def edit(draft_id: UUID, data: Edit, login=Depends(current), db=Depends(database)):
    result = db.execute(
        sa.update(Draft)
        .where(
            Draft.id == str(draft_id),
            Draft.owner == login.owner,
            True if CLOUD else Draft.workspace == login.workspace,
            Draft.version == data.version,
        )
        .values(
            **data.model_dump(exclude={"version"}),
            version=Draft.version + 1,
            updated=now(),
        )
    )
    if not result.rowcount:
        raise HTTPException(
            409, "A newer draft exists. Copy your edits and reopen the draft."
        )
    if not CLOUD and not preview:
        social.cancel(db, draft_id)
    db.add(
        Audit(
            owner=login.owner,
            action="Updated draft",
            **({} if CLOUD else {"workspace": login.workspace}),
        )
    )
    db.commit()
    return {"id": draft_id}


if not CLOUD and not preview:
    import social

    app.include_router(social.router(current, database, origin, dist))


app.mount(
    "/assets", StaticFiles(directory=dist / "assets", check_dir=False), name="assets"
)


@app.get("/{path:path}")
def frontend(path: str):
    if path in (
        "manifest.webmanifest",
        "icon-192.png",
        "icon-512.png",
        "icon-maskable.png",
        "sw.js",
    ):
        return FileResponse(dist / path)
    if path in (
        "",
        "overview",
        "demo",
        "login",
        "studio",
        "accounts",
        "analytics",
        "calendar",
        "approvals",
        "system",
        "settings",
        "inbox",
        "trends",
        "revenue",
    ):
        return FileResponse(dist / "index.html")
    raise HTTPException(404, "Unknown route.")
