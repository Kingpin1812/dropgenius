"""Command-line admin tasks.

Create the first admin account (run from the backend folder, after `alembic upgrade head`):

    .\\.venv\\Scripts\\python.exe -m app.cli create-admin --email you@example.com

The password is asked for twice and never echoed or passed on the command line.
"""

import argparse
import getpass
import sys

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import make_engine, make_session_factory
from app.schemas.users import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, UserCreate
from app.services.users import EmailAlreadyExists, create_user

EXIT_OK, EXIT_EXISTS, EXIT_INVALID = 0, 1, 2


def run_create_admin(db: Session, email: str, password: str, confirm: str) -> int:
    """Validate input and create an admin. Returns a process exit code."""
    if password != confirm:
        print("Passwords do not match.")
        return EXIT_INVALID
    try:
        data = UserCreate(email=email, password=password, role="admin")
    except ValidationError:
        print(
            "Invalid input: use a valid email and a password of "
            f"{PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters."
        )
        return EXIT_INVALID
    try:
        user = create_user(
            db,
            email=data.email,
            password=data.password,
            role="admin",
            actor_user_id=None,
            request_id="cli",
        )
    except EmailAlreadyExists:
        print("A user with this email already exists.")
        return EXIT_EXISTS
    db.commit()
    print(f"Admin created: {user.email}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="DropGenius admin tasks")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin", help="Create an admin user")
    create.add_argument("--email", required=True)
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        password = getpass.getpass("Password: ")
        confirm = getpass.getpass("Confirm password: ")
        engine = make_engine(get_settings().database_url.get_secret_value())
        try:
            with make_session_factory(engine)() as db:
                return run_create_admin(db, args.email, password, confirm)
        finally:
            engine.dispose()
    return EXIT_INVALID  # pragma: no cover - argparse enforces a known command


if __name__ == "__main__":
    sys.exit(main())
