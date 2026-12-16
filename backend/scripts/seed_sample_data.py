"""Load fictional sample data for development. Refuses to run in production.

Run from the backend folder:   uv run python scripts/seed_sample_data.py

By default the sample users have no password and the script prints a one-time code for each,
which they use on the "Set a new password" page. For quick local testing you can instead give
them all one password:   --dev-password "something-long-enough"
"""

import argparse
import sys

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.services.sample_data import SampleDataRefusedError, seed


def main() -> int:
    parser = argparse.ArgumentParser(description="Load fictional sample data.")
    parser.add_argument(
        "--dev-password", help="Give every sample user this password (development only)"
    )
    args = parser.parse_args()
    if args.dev_password is not None and len(args.dev_password) < 8:
        print("The password must be at least 8 characters.", file=sys.stderr)
        return 1

    settings = get_settings()
    try:
        with Session(get_engine()) as session:
            report = seed(session, settings, dev_password=args.dev_password)
    except SampleDataRefusedError as error:
        print(f"Nothing was loaded: {error}", file=sys.stderr)
        return 1

    added = ", ".join(f"{count} {name}" for name, count in report.created.items()) or "nothing new"
    print(f"Sample data loaded: {added}.")
    for email, (code, expires) in report.reset_codes.items():
        print(f"  {email}: code {code} (valid until {expires:%Y-%m-%d %H:%M} UTC)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
