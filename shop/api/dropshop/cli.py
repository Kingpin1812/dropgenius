"""DropShop command line. Run from shop/api:

.\\.venv\\Scripts\\python.exe -m dropshop.cli create-db
.\\.venv\\Scripts\\python.exe -m dropshop.cli create-admin --email you@example.com
"""

import argparse
import getpass
import sys
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql
from sqlalchemy.orm import Session

from dropshop.config import Settings, get_settings
from dropshop.db import make_engine, make_session_factory
from dropshop.services.auth import MIN_PASSWORD, AdminExists, create_admin


def create_db(settings: Settings) -> int:
    """Create the shop database if it does not exist yet (safe to run again)."""
    url = settings.database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    maintenance = urlunsplit(urlsplit(url)._replace(path="/postgres"))
    with psycopg.connect(maintenance, autocommit=True, connect_timeout=5) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (settings.db_name,)
        ).fetchone()
        if not exists:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(settings.db_name)))
    print(f"Database {settings.db_name} ready")
    return 0


def run_create_admin(db: Session, email: str, password: str, confirm: str) -> int:
    """Exit code 0 when created, 1 otherwise (the reason is printed, never the password)."""
    if password != confirm:
        print("The passwords do not match")
        return 1
    try:
        admin = create_admin(db, email, password)
    except ValueError:
        print(f"Use at least {MIN_PASSWORD} characters")
        return 1
    except AdminExists:
        print(f"Admin {email.strip().lower()} already exists")
        return 1
    db.commit()
    print(f"Admin {admin.email} created")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dropshop.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create-db", help="create the shop database if missing")
    create = sub.add_parser("create-admin", help="create a shop admin (asks for the password)")
    create.add_argument("--email", required=True)
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.command == "create-db":
        return create_db(settings)
    password = getpass.getpass("Password (at least 12 characters): ")
    confirm = getpass.getpass("Same password again: ")
    with make_session_factory(make_engine(settings.database_url))() as db:
        return run_create_admin(db, args.email, password, confirm)


if __name__ == "__main__":
    sys.exit(main())
