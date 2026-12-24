import argparse
import getpass
import re
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher

from database import Login, Owner, transaction


def migrate():
    command.upgrade(Config(str(Path(__file__).with_name("alembic.ini"))), "head")


def bootstrap(email, password):
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
        raise ValueError("Enter a valid email address.")
    if not 12 <= len(password) <= 256:
        raise ValueError("Use 12 to 256 characters.")
    with transaction() as db:
        if db.scalar(sa.select(Owner)):
            raise ValueError("Owner already exists.")
        db.add(Owner(email=email.lower(), password=PasswordHasher().hash(password)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["migrate", "owner", "revoke", "setup"])
    action = parser.parse_args().action
    if action in ("migrate", "setup"):
        migrate()
        print("Local schema ready.")
    if action == "revoke":
        with transaction() as db:
            db.execute(sa.delete(Login))
        print("All sessions revoked.")
    if action in ("owner", "setup"):
        with transaction() as db:
            exists = db.scalar(sa.select(Owner)) is not None
        if not exists:
            print(
                "Create your private CreatorOS owner login. Details stay on this laptop."
            )
            while True:
                try:
                    email = input("Email: ").strip()
                    password = getpass.getpass("Password (12+ characters): ")
                    if password != getpass.getpass("Confirm password: "):
                        raise ValueError("Passwords do not match.")
                    bootstrap(email, password)
                    print("Owner created.")
                    break
                except ValueError as error:
                    print(error)
        else:
            print("Owner already configured.")
