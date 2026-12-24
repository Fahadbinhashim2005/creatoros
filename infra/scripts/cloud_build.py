"""Build an allowlisted Vercel source bundle in a new, empty directory."""

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache"
API = ROOT / "apps/api"
WEB = ROOT / "apps/control-center"


def build():
    CACHE.mkdir(exist_ok=True)
    bundle = Path(tempfile.mkdtemp(prefix="creatoros-release-", dir=CACHE))
    env = {**os.environ, "VITE_CREATOROS_CLOUD": "1"}
    subprocess.run(
        ["node", "node_modules/typescript/bin/tsc", "--noEmit"],
        check=True,
        cwd=WEB,
        env=env,
    )
    with tempfile.TemporaryDirectory(dir=CACHE) as dist:
        subprocess.run(
            [
                "node",
                "node_modules/vite/bin/vite.js",
                "build",
                "--outDir",
                dist,
                "--emptyOutDir",
            ],
            check=True,
            cwd=WEB,
            env=env,
        )
        for item in Path(dist).rglob("*"):
            if item.is_dir():
                continue
            path = item.relative_to(dist)
            if not re.fullmatch(
                r"index\.html|manifest\.webmanifest|sw\.js|icon-(192|512|maskable)\.png|assets/[a-zA-Z0-9_-]+\.(js|css|woff2)",
                path.as_posix(),
            ):
                raise RuntimeError(f"Unexpected frontend file: {path}")
            target = bundle / "ui" / path
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(item, target)
    for file in ("index.html", "manifest.webmanifest"):
        p = bundle / "ui" / file
        p.write_text(
            p.read_text(encoding="utf8")
            .replace("Local studio", "Cloud studio")
            .replace("Local Studio", "Cloud Studio"),
            encoding="utf8",
        )
    sw = bundle / "ui/sw.js"
    sw.write_text(
        sw.read_text(encoding="utf8").replace(
            "The local studio is offline. Start CreatorOS on this laptop and reload.",
            "The cloud studio is offline. Check your internet connection and reload.",
        ),
        encoding="utf8",
    )
    for source, name in [("main.py", "app.py"), ("database.py", "database.py")]:
        shutil.copyfile(API / source, bundle / name)
    # Enable cloud mode in the entry point itself. The local fallback is never selected.
    entry = bundle / "app.py"
    entry.write_text(
        'import os\nos.environ["CREATOROS_CLOUD"]="1"\n'
        + entry.read_text(encoding="utf8"),
        encoding="utf8",
    )
    runtime = {
        "fastapi",
        "sqlalchemy",
        "psycopg",
        "psycopg-binary",
        "pydantic",
        "pydantic_core",
        "argon2-cffi",
        "argon2-cffi-bindings",
        "certifi",
        "starlette",
        "anyio",
    }
    requirements = [
        line
        for line in (API / "requirements.txt").read_text().splitlines()
        if line.split("==")[0].lower() in runtime
    ]
    if len(requirements) != len(runtime):
        raise RuntimeError("Missing runtime dependency")
    (bundle / "requirements.txt").write_text(
        "\n".join(requirements) + "\n", encoding="ascii"
    )
    (bundle / "vercel.json").write_text(
        json.dumps({"framework": "fastapi", "regions": ["sin1"]}), encoding="ascii"
    )
    return bundle


if __name__ == "__main__":
    print(build())
