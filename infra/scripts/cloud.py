"""CreatorOS Windows deployment assistant. Provider credentials stay with their CLIs."""

import argparse
import getpass
import json
import os
import re
import secrets
import subprocess
import sys
from urllib.parse import urlsplit

import certifi
import httpx
import sqlalchemy as sa
from cloud_build import API, CACHE, ROOT, build

LOCAL = ROOT / "local"
STATE = LOCAL / "cloud-project.json"
BIN = CACHE / "cloud/node_modules"
VC = ["node", str(BIN / "vercel/dist/vc.js")]
NEON = ["node", str(BIN / "neonctl/bin/cli.js")]


def execute(tool, *args, stdin=None, interactive=False, cwd=ROOT):
    vc = tool is VC
    config = (
        ["--global-config", str(CACHE / "vercel-config")]
        if vc
        else ["--config-dir", str(CACHE / "neon-config")]
    )
    env = {**os.environ, "VERCEL_TELEMETRY_DISABLED": "1", "NO_COLOR": "1"}
    for k in (
        "DATABASE_URL",
        "VERCEL_TOKEN",
        "NEON_API_KEY",
        "NEON_PROFILE",
        "VERCEL_ORG_ID",
        "VERCEL_PROJECT_ID",
        "NEON_PROJECT_ID",
    ):
        env.pop(k, None)
    p = subprocess.run(
        [*tool, *args, *config],
        check=False,
        cwd=cwd,
        input=stdin,
        text=True,
        encoding="utf8",
        errors="replace",
        capture_output=not interactive,
        env=env,
    )
    if p.returncode:
        # Never put CLI output containing connection data in the deployment log.
        reason = "Vercel" if vc else "Neon"
        if args[0] == "deploy":
            print("Inspect the build in your Vercel dashboard.")
        raise RuntimeError(
            f"{reason} {args[0]} failed. Check account access, plan and network connectivity."
        )
    return p.stdout.strip() if not interactive else ""


def api(tool, route, body=None, scope=None):
    opts = ["api", route]
    if tool is VC:
        opts += ["--raw"]
        if scope:
            opts += ["--scope", scope]
    if body is not None:
        opts += ["-X", "POST", "--input" if tool is VC else "--data", "-"]
    return json.loads(
        execute(tool, *opts, stdin=json.dumps(body) if body is not None else None)
    )


def save(state):
    LOCAL.mkdir(exist_ok=True)
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2), encoding="utf8")
    temp.replace(STATE)


def choose(items, label, expected, interactive):
    if expected:
        items = [item for item in items if item["id"] == expected]
    if not items:
        raise RuntimeError(f"No eligible {label} found. No paid plan will be used.")
    if len(items) == 1:
        return items[0]
    if not interactive:
        raise RuntimeError(
            f"Multiple {label} options. Run the setup interactively to choose."
        )
    for i, item in enumerate(items, 1):
        print(i, item.get("name") or item["id"])
    n = int(input("Select " + label + " by number: "))
    if n < 1 or n > len(items):
        raise RuntimeError("Invalid selection.")
    return items[n - 1]


def access(tool, endpoint, interactive):
    if not (
        CACHE
        / ("vercel-config/auth.json" if tool is VC else "neon-config/profiles.json")
    ).exists():
        if not interactive:
            provider = "Vercel" if tool is VC else "Neon"
            raise RuntimeError(
                f"{provider} sign-in is required. Run Set up CreatorOS Cloud.cmd."
            )
        execute(tool, "login", interactive=True)
    try:
        return api(tool, endpoint)
    except RuntimeError:
        if not interactive:
            raise
        execute(tool, "login", interactive=True)
        return api(tool, endpoint)


def connect(project):
    opts = [
        "connection-string",
        "--project-id",
        project,
        "--database-name",
        "creatoros",
        "--role-name",
        "creatoros_owner",
        "--ssl",
        "verify-full",
    ]
    direct = execute(NEON, *opts)
    pool = execute(NEON, *opts, "--pooled")
    raw = sa.engine.make_url(direct)
    if (
        raw.database != "creatoros"
        or not (raw.host or "").endswith(".neon.tech")
        or raw.username != "creatoros_owner"
    ):
        raise RuntimeError("Unexpected Neon database identity.")
    os.environ["DATABASE_URL"] = raw.set(
        drivername="postgresql+psycopg",
        query={
            "sslmode": "verify-full",
            "sslrootcert": certifi.where(),
            "connect_timeout": "15",
        },
    ).render_as_string(hide_password=False)
    os.environ.pop("CREATOROS_CLOUD", None)
    sys.path.insert(0, str(API))
    from database import engine, neon_url
    from manage import migrate

    os.environ.pop("DATABASE_URL", None)
    pooled = neon_url(pool, True)
    if (
        pooled.host.replace("-pooler.", ".") != engine.url.host
        or pooled.database != engine.url.database
    ):
        raise RuntimeError("Mismatched Neon connection endpoints.")
    migrate()
    return pooled


def owner():
    from database import Owner, transaction
    from manage import bootstrap

    with transaction() as db:
        if db.scalar(sa.select(Owner.id)):
            print("Cloud owner is already set up.")
            return
    print(
        "Choose a separate CreatorOS login. Only the email and password hash are stored on Neon."
    )
    while True:
        email = input("Cloud login email: ").strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
            print("Enter a valid email.")
            continue
        password = getpass.getpass("CreatorOS password (12-256 characters): ")
        if not 12 <= len(password) <= 256 or password != getpass.getpass(
            "Confirm password: "
        ):
            print("Check the length and confirm the same password twice.")
            continue
        bootstrap(email, password)
        print("Private cloud login created.")
        return


def check(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".vercel.app"):
        raise RuntimeError("Vercel production URL unavailable.")
    with httpx.Client(timeout=45, follow_redirects=False) as client:
        home = client.get(url + "/login")
        locked = client.get(url + "/api/v1/overview")
        if (
            home.status_code != 200
            or "CreatorOS" not in home.text
            or locked.status_code != 401
            or locked.headers.get("cache-control") != "no-store"
        ):
            raise RuntimeError(
                "Cloud check failed. Inspect the Vercel deployment and production domain."
            )
        if not locked.json().get("detail", "").startswith("Sign in"):
            raise RuntimeError("Account protection was not verified.")
    print("Checked login page and anonymous API rejection at", url)


def run(interactive):
    state = json.loads(STATE.read_text(encoding="utf8")) if STATE.exists() else {}
    print("Checking Vercel Hobby and Neon Free accounts...")
    teams = access(VC, "/v2/teams", interactive)["teams"]
    team = choose(
        [t for t in teams if (t.get("billing") or {}).get("plan") == "hobby"],
        "Vercel Hobby team",
        state.get("team"),
        interactive,
    )
    orgs = access(NEON, "/users/me/organizations", interactive)["organizations"]
    org = choose(
        [o for o in orgs if o.get("plan") == "free"],
        "Neon Free organization",
        state.get("org"),
        interactive,
    )
    scope = team["slug"]
    if not state:
        state = {
            "team": team["id"],
            "org": org["id"],
            "name": "creatoros-" + secrets.token_hex(5),
        }
        save(state)
    name = state["name"]
    print("Personal testing only. Target:", name, "in", scope, "and", org["name"])
    bundle = build()
    if "project" not in state:
        project = api(
            VC, "/v11/projects", {"name": name, "framework": "fastapi"}, scope
        )
        if project["name"] != name or project.get("accountId") != state["team"]:
            raise RuntimeError("Vercel project scope mismatch.")
        state["project"] = project["id"]
        save(state)
    project = api(VC, "/v9/projects/" + state["project"], scope=scope)
    if project["name"] != name or project["accountId"] != state["team"]:
        raise RuntimeError("Vercel project mismatch.")
    if "neon" not in state:
        print("Creating an isolated Singapore Neon project...")
        result = api(
            NEON,
            "/projects",
            {
                "project": {
                    "name": name,
                    "org_id": org["id"],
                    "pg_version": 17,
                    "region_id": "aws-ap-southeast-1",
                    "branch": {
                        "database_name": "creatoros",
                        "role_name": "creatoros_owner",
                    },
                }
            },
        )
        state["neon"] = result["project"]["id"]
        save(state)
    neon = api(NEON, "/projects/" + state["neon"])["project"]
    if neon["org_id"] != org["id"] or neon["name"] != name:
        raise RuntimeError("Neon project mismatch.")
    print("Applying migrations to the dedicated cloud database...")
    pooled = connect(state["neon"])
    if not state.get("secret"):
        from cloud_setup import configure_role

        password = secrets.token_urlsafe(36)
        runtime = pooled.set(
            username="creatoros_app",
            password=password,
            drivername="postgresql",
            query={"sslmode": "verify-full"},
        )

        def save_secret():
            execute(
                VC,
                "env",
                "add",
                "DATABASE_URL",
                "--environment",
                "production",
                "--sensitive",
                "--project",
                state["project"],
                "--scope",
                scope,
                "--yes",
                stdin=runtime.render_as_string(hide_password=False),
                cwd=bundle,
            )

        configure_role(password, save_secret)
        state["secret"] = True
        save(state)
    if interactive:
        owner()
    print("Deploying the isolated CreatorOS application bundle...")
    execute(
        VC,
        "deploy",
        "--project",
        state["project"],
        "--scope",
        scope,
        "--prod",
        "--yes",
        cwd=bundle,
    )
    domains = api(VC, "/v9/projects/" + state["project"] + "/domains", scope=scope)[
        "domains"
    ]
    names = [
        item["name"]
        for item in domains
        if item["name"].endswith(".vercel.app")
        and not item.get("gitBranch")
        and not item.get("redirect")
    ]
    if not names:
        raise RuntimeError("Check the production URL in Vercel.")
    state["url"] = "https://" + names[0]
    save(state)
    check(state["url"])
    print("Use this same HTTPS link on your laptop and phone:", state["url"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--provision",
        action="store_true",
        help="Use existing CLI sessions. Leave password setup to the owner.",
    )
    args = parser.parse_args()
    try:
        run(not args.provision)
    except (KeyboardInterrupt, EOFError):
        sys.exit("Setup stopped. Run it again to resume.")
    except RuntimeError as error:
        sys.exit(str(error))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        sa.exc.SQLAlchemyError,
        subprocess.SubprocessError,
        httpx.HTTPError,
    ) as error:
        sys.exit(
            "Setup stopped ("
            + type(error).__name__
            + "). Check the last step before retrying. Sensitive details omitted."
        )
