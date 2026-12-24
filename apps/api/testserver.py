"""Disposable, loopback-only browser test fixture."""

import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(temp) / 'test.db'}"
        os.environ["PRIVATE_BASE_URL"] = "http://localhost:18092"
        for name in ("GOOGLE_CLIENT_SECRET", "META_APP_SECRET", "TOKEN_ENCRYPTION_KEY"):
            os.environ.pop(name, None)
        from main import app
        from manage import bootstrap, migrate

        migrate()
        bootstrap("e2e@example.test", "test fixture only")
        from database import engine

        server = uvicorn.Server(
            uvicorn.Config(
                app, host="127.0.0.1", port=18092, proxy_headers=False, access_log=False
            )
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            while not server.started:
                if not thread.is_alive():
                    raise RuntimeError("Test origin unavailable")
                time.sleep(0.05)
            result = subprocess.run(
                [
                    "node",
                    "node_modules/@playwright/test/cli.js",
                    "test",
                    "--reporter=line",
                ],
                check=False,
            )
            raise SystemExit(result.returncode)
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            engine.dispose()
