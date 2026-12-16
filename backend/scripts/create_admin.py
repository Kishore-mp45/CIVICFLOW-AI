"""Create the first Admin account.

Run from the backend folder:   uv run python scripts/create_admin.py you@example.com

The password is asked for on the screen and is never shown or stored in a file.
"""

import argparse
import getpass
import sys

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_engine
from app.services.bootstrap import create_first_admin


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the first Admin account.")
    parser.add_argument("email", help="Email address the Admin will sign in with")
    parser.add_argument(
        "--allow-additional",
        action="store_true",
        help="Create the account even if an active Admin already exists",
    )
    args = parser.parse_args()

    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Type the password again: "):
        print("The two passwords do not match. Nothing was created.", file=sys.stderr)
        return 1

    try:
        with Session(get_engine()) as session:
            user = create_first_admin(
                session,
                email=args.email,
                password=password,
                allow_additional=args.allow_additional,
            )
            # Read these now: once the session closes, the object can no longer be read.
            created_email, created_id = user.email, user.id
    except AppError as error:
        print(f"Nothing was created: {error.message}", file=sys.stderr)
        return 1

    print(f"Admin created: {created_email} (id {created_id}). You can now sign in.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
