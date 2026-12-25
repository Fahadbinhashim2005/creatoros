"""Online SQLite snapshots for the local launcher. Never replace a live database."""

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from database import LOCAL, engine


def validate(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Broken foreign key")
    tables = {
        row[0]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not {"owners", "drafts", "sessions", "alembic_version"} <= tables:
        raise ValueError("Expected a CreatorOS database")
    return tables


def copy_verified(source, destination, *, recovery=False):
    # Reserve the destination exclusively, even on a second restore attempt.
    with destination.open("xb"):
        pass
    try:
        uri = source.resolve().as_uri() + "?mode=ro"
        with (
            closing(sqlite3.connect(uri, uri=True)) as src,
            closing(sqlite3.connect(destination)) as dst,
        ):
            src.backup(dst, pages=256)
            tables = validate(dst)
            if recovery:
                with dst:
                    dst.execute("DELETE FROM sessions")
                    if "social_consent" in tables:
                        dst.execute("DELETE FROM social_consent")
                validate(dst)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return destination


def snapshot(source, *, automatic=False):
    directory = source.parent / "backups"
    directory.mkdir(exist_ok=True)
    prefix = f"{source.stem}-daily-" if automatic else f"{source.stem}-manual-"
    stamp = datetime.now().strftime("%Y%m%d" if automatic else "%Y%m%d-%H%M%S-%f")
    target = directory / f"{prefix}{stamp}.db"
    if automatic and target.is_file():
        return target
    with TemporaryDirectory(dir=directory) as tmp:
        staged = copy_verified(source, Path(tmp) / "snapshot.db")
        staged.rename(target)
    if automatic:
        copies = sorted(
            p for p in directory.glob(f"{prefix}" + "[0-9]" * 8 + ".db") if p < target
        )
        for old in copies[:-13]:
            old.unlink()
    return target


def daily_backup():
    source = LOCAL / "creatoros-demo.db"
    if (
        engine.dialect.name == "sqlite"
        and engine.url.database
        and Path(engine.url.database).resolve() == source.resolve()
    ):
        if source.is_file() and source.stat().st_size:
            return snapshot(source, automatic=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("backup")
    restore = commands.add_parser("restore")
    restore.add_argument("source", type=Path)
    restore.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "backup":
        if engine.dialect.name != "sqlite" or not engine.url.database:
            parser.error("Only file-backed SQLite databases are supported.")
        print(snapshot(Path(engine.url.database).resolve()))
    else:
        args.directory.mkdir(parents=True, exist_ok=False)
        print(
            copy_verified(args.source, args.directory / "recovered.db", recovery=True)
        )
