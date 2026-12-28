"""Create the first administrator account (or reset an admin's password).

Run from the backend folder:
    python scripts/create_admin.py --username admin --full-name "System Administrator"
You will be asked for the password (it is not shown while typing and is never stored in plain text).
"""
import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import models  # noqa: E402,F401
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--username", default="admin")
    parser.add_argument("--full-name", default="System Administrator")
    parser.add_argument("--role", choices=["admin", "faculty"], default="admin")
    args = parser.parse_args()

    password = os.environ.get("NEW_USER_PASSWORD")  # for automated setups only
    if not password:
        password = getpass.getpass(f"Password for {args.username}: ")
        if password != getpass.getpass("Repeat password: "):
            sys.exit("Passwords do not match.")
    if len(password) < 8 or password.isdigit() or password.isalpha():
        sys.exit("Password must be at least 8 characters and contain letters and numbers.")

    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == args.username).first()
        if user:
            if user.role == "student":
                sys.exit("That username belongs to a student account.")
            user.password_hash = hash_password(password)
            user.is_active = True
            print(f"Password updated for existing {user.role} '{user.username}'.")
        else:
            db.add(User(username=args.username, full_name=args.full_name, role=args.role,
                        password_hash=hash_password(password)))
            print(f"Created {args.role} '{args.username}'.")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
