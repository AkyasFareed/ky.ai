"""Create the first reviewer accounts (bootstrap) from the command line.

Usage (from backend/, with DATABASE_URL set):
    .venv/bin/python -m app.scripts.create_reviewer \
        --email admin@contoh.id --name "Nama Admin" --role admin

The password is read interactively (never passed as an argument, so it does not
end up in shell history) or from the KYAI_REVIEWER_PASSWORD environment variable.
"""

import argparse
import getpass
import os
import sys

from app.core.passwords import MIN_PASSWORD_LENGTH
from app.db.session import get_session_factory
from app.schemas.reviewer import ReviewerCreate
from app.services.reviewer_service import ReviewerService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Daftarkan akun reviewer Ky.ai.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True, help="Nama tampilan, mis. 'Ahmad Fulan'")
    parser.add_argument(
        "--role", required=True, choices=["admin", "curator", "scholar_reviewer"]
    )
    parser.add_argument("--honorific", default=None, help="Mis. 'KH.', 'Ustadz', 'Nyai'")
    parser.add_argument("--institution", default=None, help="Pesantren / lembaga")
    args = parser.parse_args(argv)

    password = os.environ.get("KYAI_REVIEWER_PASSWORD")
    if not password:
        password = getpass.getpass(f"Kata sandi (min. {MIN_PASSWORD_LENGTH} karakter): ")
        if password != getpass.getpass("Ulangi kata sandi: "):
            print("Kata sandi tidak sama.", file=sys.stderr)
            return 1

    payload = ReviewerCreate(
        email=args.email,
        display_name=args.name,
        role=args.role,
        honorific=args.honorific,
        institution=args.institution,
        password=password,
    )
    with get_session_factory()() as session:
        reviewer = ReviewerService(session).create(payload, actor=None)
    print(f"Akun dibuat: {reviewer.display_name} <{reviewer.email}> peran={reviewer.role}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
