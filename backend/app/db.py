
import os
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from dotenv import load_dotenv

load_dotenv()


class Base(DeclarativeBase):
    """Base class for application database models."""


def get_database_url(*, migration: bool = False) -> URL:
    """Read the PostgreSQL connection URL from the environment."""
    database_url = (os.getenv("MIGRATION_DATABASE_URL") if migration else None) or os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. "
            "Set it in the environment before connecting."
        )

    url = make_url(database_url)

    if url.get_backend_name() != "postgresql":
        raise RuntimeError("DATABASE_URL must use PostgreSQL.")

    expected_host = os.getenv("EXPECTED_DATABASE_HOST")
    expected_name = os.getenv("EXPECTED_DATABASE_NAME")
    if expected_host or expected_name:
        if not expected_host or not expected_name:
            raise RuntimeError("Set both EXPECTED_DATABASE_HOST and EXPECTED_DATABASE_NAME.")
        if migration and not os.getenv("MIGRATION_DATABASE_URL"):
            raise RuntimeError("Set MIGRATION_DATABASE_URL to the direct database connection.")
        pooled_host = expected_host.replace(".", "-pooler.", 1)
        allowed_hosts = {expected_host} if migration else {expected_host, pooled_host}
        connection_overrides = {"host", "hostaddr", "dbname", "service"}
        if url.host not in allowed_hosts or url.database != expected_name or connection_overrides.intersection(url.query):
            raise RuntimeError("PostgreSQL connection does not match the expected database target.")

    return url


engine = create_engine(
    get_database_url(),
    pool_pre_ping=True,
    pool_size=4,
    max_overflow=2,
    pool_timeout=8,
    pool_recycle=300,
    connect_args={"connect_timeout": 5, "prepare_threshold": None},
)

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Provide a database session and always close it."""
    with SessionLocal() as session:
        yield session


def check_database_connection() -> bool:
    """Verify connectivity without changing database data."""
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1"))
            return result.scalar_one() == 1
    except Exception:
        return False
