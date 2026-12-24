"""Start the actual launcher twice with a disposable owner and check persistence."""

import http.cookiejar
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[2]
api = root / "apps/api"
origin = "http://localhost:8090"
client = urllib.request.build_opener(
    urllib.request.ProxyHandler({}),
    urllib.request.HTTPCookieProcessor(
        http.cookiejar.CookieJar(
            http.cookiejar.DefaultCookiePolicy(secure_protocols=("http", "https"))
        )
    ),
)


def request(path, body=None, csrf=""):
    req = urllib.request.Request(
        "http://127.0.0.1:8090" + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Host": "localhost:8090",
            "Origin": origin,
            "X-CSRF-Token": csrf,
            "Content-Type": "application/json",
        },
    )
    with client.open(req, timeout=3) as r:
        return r.read()


with tempfile.TemporaryDirectory() as temp:
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{Path(temp) / 'scratch.db'}",
        "PRIVATE_BASE_URL": origin,
        "LOCAL_TLS_CERT": "",
        "LOCAL_TLS_KEY": "",
        "TEMP_PASS": secrets.token_urlsafe(18),
    }
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from manage import migrate,bootstrap; import os; migrate(); bootstrap('smoke@example.test',os.environ['TEMP_PASS'])",
        ],
        env=env,
        cwd=api,
        check=True,
    )
    for n in range(2):
        program = "import runpy,webbrowser; webbrowser.open=lambda url:print('Ready',flush=True); runpy.run_path('launch.py',run_name='__main__')"
        process = subprocess.Popen(
            [sys.executable, "-u", "-c", program],
            cwd=api,
            env=env,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            assert any(line.strip() == "Ready" for line in process.stdout)
            assert b"CreatorOS" in request("/login")
            assert (
                json.loads(request("/manifest.webmanifest"))["display"] == "standalone"
            )
            request(
                "/api/v1/auth/login",
                {"email": "smoke@example.test", "password": env["TEMP_PASS"]},
            )
            csrf = json.loads(request("/api/v1/me"))["csrf"]
            if not n:
                request(
                    "/api/v1/content",
                    {"title": "Restart check", "platform": "Both", "script": "local"},
                    csrf,
                )
            else:
                assert (
                    json.loads(request("/api/v1/overview"))["drafts"][0]["title"]
                    == "Restart check"
                )
            request("/api/v1/auth/logout", {}, csrf)
        finally:
            process.terminate()
            process.wait(timeout=5)
            time.sleep(0.2)
    print("Launcher and draft persistence across two starts passed.")
