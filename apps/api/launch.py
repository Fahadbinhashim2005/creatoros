import argparse
import os
import socket
import threading
import time
import webbrowser

import uvicorn
from sqlalchemy import select

from database import Owner, transaction
from manage import migrate


def load_local_social_settings():
    from pathlib import Path

    allowed = {
        "TOKEN_ENCRYPTION_KEY",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_REDIRECT_URI",
        "META_APP_ID",
        "META_APP_SECRET",
        "META_REDIRECT_URI",
        "LOCAL_TLS_CERT",
        "LOCAL_TLS_KEY",
    }
    path = Path(__file__).with_name(".env")
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.partition("=")
        if separator and name in allowed and value.strip():
            os.environ.setdefault(name, value.strip())


if __name__ == "__main__":
    import subprocess
    import sys

    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not args.preview:
        load_local_social_settings()
    cert = None if args.preview else os.getenv("LOCAL_TLS_CERT") or None
    key = None if args.preview else os.getenv("LOCAL_TLS_KEY") or None
    if bool(cert) != bool(key):
        parser.error("Set both LOCAL_TLS_CERT and LOCAL_TLS_KEY to use HTTPS.")
    port = 4173 if args.preview else 8090
    url = "http://127.0.0.1:4173" if args.preview else "http://localhost:8090"
    if cert:
        url = "https://localhost:8090"
    os.environ["PRIVATE_BASE_URL"] = url
    os.environ["PREVIEW_ONLY"] = "1" if args.preview else "0"
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            print(
                f"Port {port} is busy. If CreatorOS is running, open "
                + url
                + " in Chrome or Edge."
            )
            sys.exit(1)
        if not args.preview:
            from snapshots import daily_backup

            migrate()
            with transaction() as db:
                owner = db.scalar(select(Owner.id))
            if not owner:
                subprocess.run([sys.executable, "manage.py", "owner"], check=True)
        target = url + ("/demo" if args.preview else "/login")
        print(
            "CreatorOS is running locally. Keep this window open. Press Ctrl+C to stop."
        )
        print(target)
        import main

        class LocalServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                if self.started and not args.no_browser:
                    webbrowser.open(target)

        server = LocalServer(
            uvicorn.Config(
                main.app,
                host="127.0.0.1",
                port=port,
                proxy_headers=False,
                access_log=False,
                ssl_certfile=cert,
                ssl_keyfile=key,
            )
        )
        stop = threading.Event()

        def worker():
            from social_worker import tick

            next_backup = 0
            while not stop.is_set():
                if time.monotonic() >= next_backup:
                    try:
                        daily_backup()
                        next_backup = time.monotonic() + 900
                    except Exception:
                        print(
                            "CreatorOS backup failed. Check local disk space and permissions."
                        )
                        next_backup = time.monotonic() + 300
                try:
                    tick()
                except Exception:
                    print(
                        "Social worker unavailable. Check the database and migrations."
                    )
                stop.wait(30)

        if not args.preview:
            threading.Thread(target=worker, daemon=True).start()
        try:
            server.run(sockets=[sock])
        finally:
            stop.set()
