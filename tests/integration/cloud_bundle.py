"""Test the actual isolated production bundle locally without provider credentials."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "infra/scripts"))
import cloud
from cloud_build import build

for team, org in [("pro", "free"), ("hobby", "launch"), ("enterprise", "scale")]:
    with (
        patch.object(
            cloud,
            "access",
            side_effect=[
                {"teams": [{"id": "test", "slug": "test", "billing": {"plan": team}}]},
                {"organizations": [{"id": "test", "plan": org}]},
            ],
        ),
        patch.object(cloud, "build") as attempted,
        patch.object(cloud, "STATE", root / ".cache/empty-test-state.mock"),
    ):
        try:
            cloud.run(False)
        except RuntimeError as exc:
            assert "No eligible" in str(exc)
        else:
            raise AssertionError("Paid plan accepted")
        attempted.assert_not_called()
print("Paid and mixed plans rejected.")

bundle = build()
assert {p.name for p in bundle.iterdir()} == {
    "app.py",
    "database.py",
    "vercel.json",
    "requirements.txt",
    "ui",
}
assert not any(
    p.suffix in {".db", ".key", ".pem", ".md", ".mp4"} or p.name.startswith(".")
    for p in bundle.rglob("*")
)
probe = """
from fastapi.testclient import TestClient
import app
assert app.CLOUD
with TestClient(app.app,base_url='https://creatoros-test.vercel.app') as c:
    for page in ('/','/login','/studio','/demo','/calendar'):
        r=c.get(page)
        assert r.status_code==200 and 'Cloud studio' in r.text
    assert c.get('/manifest.webmanifest').json()['name']=='CreatorOS Cloud Studio'
    assert c.get('/sw.js').status_code==200
    for path in ('/api/v1/overview','/api/v1/me'):
        r=c.get(path)
        assert r.status_code==401 and r.headers['cache-control']=='no-store'
    assert c.get('/api/v1/me',headers={'host':'other.vercel.app'}).status_code==400
    assert c.post('/api/v1/auth/login',json={},headers={'Origin':'https://other.vercel.app'}).status_code==403
    assert c.get('/app.py').status_code==404
    assert c.get('/local/creatoros-demo.db').status_code==404
    for p in (app.dist/'assets').iterdir():
        assert c.get('/assets/'+p.name).status_code==200
"""
env = {
    **os.environ,
    "PYTHONDONTWRITEBYTECODE": "1",
    "VERCEL_ENV": "production",
    "VERCEL_PROJECT_PRODUCTION_URL": "creatoros-test.vercel.app",
    "DATABASE_URL": "postgresql://example:placeholder@ep-fake-pooler.ap-southeast-1.aws.neon.tech/creatoros",
}
subprocess.run([sys.executable, "-c", probe], cwd=bundle, env=env, check=True)
for bad in [
    {"DATABASE_URL": "sqlite:///mistake.db"},
    {"VERCEL_ENV": "preview"},
    {"VERCEL_PROJECT_PRODUCTION_URL": ""},
]:
    attempt = subprocess.run(
        [sys.executable, "-c", "import app"],
        cwd=bundle,
        env={**env, **bad},
        capture_output=True,
        check=False,
    )
    assert attempt.returncode != 0
print(
    "Cloud origin, asset loading, private API and fail-closed configuration checks passed."
)
print(bundle)
