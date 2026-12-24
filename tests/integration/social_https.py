"""Exercise the local TLS launcher with a disposable certificate and database."""

import os
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

api = Path(__file__).resolve().parents[2] / "apps/api"
with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(minutes=10))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), False)
        .sign(key, hashes.SHA256())
    )
    local_cert, local_key = folder / "test.pem", folder / "test.key"
    local_cert.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    local_key.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{folder / 'test.db'}",
        "LOCAL_TLS_CERT": str(local_cert),
        "LOCAL_TLS_KEY": str(local_key),
    }
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from manage import migrate,bootstrap; migrate(); bootstrap('example@example.test','temporary test')",
        ],
        check=True,
        cwd=api,
        env=env,
    )
    process = subprocess.Popen(
        [sys.executable, "launch.py", "--no-browser"], cwd=api, env=env
    )
    try:
        context = ssl.create_default_context(cafile=str(local_cert))
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=context),
        )
        for _ in range(30):
            if process.poll() is not None:
                raise RuntimeError("TLS launcher exited")
            try:
                with opener.open(
                    "https://localhost:8090/api/v1/social/instagram/callback", timeout=3
                ) as response:
                    assert response.headers["Referrer-Policy"] == "no-referrer"
                    assert b"CreatorOS" in response.read()
                    break
            except urllib.error.URLError as exc:
                if not isinstance(exc.reason, ConnectionRefusedError):
                    raise
                time.sleep(0.2)
        else:
            raise RuntimeError("TLS launcher did not start")
        print("Local HTTPS callback and certificate validation passed.")
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=5)
