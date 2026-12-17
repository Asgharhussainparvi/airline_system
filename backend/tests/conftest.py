from collections.abc import Generator
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from app.accounts import LoginSession, User, UserRole
from app.db import engine, get_db
from app.main import app
from app.models import AgentConversation
from app.security import digest, now, random_token


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    connection = engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(
        bind=connection,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def anonymous_client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def client(db_session: Session, anonymous_client: TestClient) -> Generator[TestClient, None, None]:
    admin = User(email=f"admin-{uuid4()}@example.com", active=True, verified_at=now())
    db_session.add(admin)
    db_session.flush()
    token = random_token()
    db_session.add_all([
        UserRole(user_id=admin.id, role="admin"),
        LoginSession(
            user_id=admin.id,
            access_hash=digest(token),
            refresh_hash=digest(random_token()),
            access_expires_at=now() + timedelta(minutes=15),
            expires_at=now() + timedelta(days=1),
        ),
    ])
    db_session.commit()

    def own_legacy_conversation_fixtures(session, *_):
        for row in session.new:
            if isinstance(row, AgentConversation) and row.owner_id is None:
                row.owner_id = admin.id

    event.listen(db_session, "before_flush", own_legacy_conversation_fixtures)
    anonymous_client.headers["Authorization"] = f"Bearer {token}"
    try:
        yield anonymous_client
    finally:
        event.remove(db_session, "before_flush", own_legacy_conversation_fixtures)
