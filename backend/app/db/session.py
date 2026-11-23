"""Engine and session factory.

Sync SQLAlchemy + psycopg: psycopg's async mode does not work with Windows'
default ProactorEventLoop, and FastAPI runs plain `def` routes in a thread pool.
"""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(database_url: str) -> Engine:
    """Create the engine. No connection is opened until first use."""
    # hide_parameters: SQL errors must not carry bound values (emails, names) into logs.
    return create_engine(database_url, pool_pre_ping=True, hide_parameters=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)
