"""DropShop command line. Run from shop/api:

.\\.venv\\Scripts\\python.exe -m dropshop.cli create-db
"""

import argparse
import sys
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

from dropshop.config import Settings, get_settings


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dropshop.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create-db", help="create the shop database if missing")
    args = parser.parse_args(argv)
    if args.command == "create-db":
        return create_db(get_settings())
    return 2  # pragma: no cover - argparse rejects unknown commands


if __name__ == "__main__":
    sys.exit(main())
