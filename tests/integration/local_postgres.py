"""Run the API suite with an isolated, temporary local PostgreSQL binary."""

import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psycopg

root = Path(__file__).resolve().parents[2]
binary = root / ".cache/pg/node_modules/@embedded-postgres/windows-x64/native/bin"
with tempfile.TemporaryDirectory(dir=root / ".cache") as name:
    folder = Path(name)
    password = secrets.token_urlsafe(32)
    secret = folder / "password"
    secret.write_text(password, encoding="ascii")
    cluster = folder / "data"
    subprocess.run(
        [
            binary / "initdb.exe",
            "-D",
            cluster,
            "-U",
            "tester",
            "--auth=scram-sha-256",
            "--pwfile",
            secret,
            "--locale=C",
            "--encoding=UTF8",
        ],
        check=True,
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    db = f"postgresql://tester:{password}@127.0.0.1:{port}/postgres"
    with (folder / "postgres.log").open("w") as log:
        process = subprocess.Popen(
            [
                binary / "postgres.exe",
                "-D",
                cluster,
                "-h",
                "127.0.0.1",
                "-p",
                str(port),
            ],
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(60):
                try:
                    with psycopg.connect(db, connect_timeout=2):
                        break
                except psycopg.OperationalError:
                    time.sleep(0.25)
            else:
                raise RuntimeError("Local test cluster did not start")
            subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "--tb=short"],
                cwd=root / "apps/api",
                env={
                    **os.environ,
                    "CREATOROS_TEST_DB": db.replace(
                        "postgresql:", "postgresql+psycopg:"
                    ),
                },
                check=True,
            )
        finally:
            if process.poll() is None:
                subprocess.run(
                    [binary / "pg_ctl.exe", "-D", cluster, "stop", "-m", "fast", "-w"],
                    check=True,
                )
                process.wait(timeout=10)
