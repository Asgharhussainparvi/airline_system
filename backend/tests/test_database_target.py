import pytest

from app.db import get_database_url


@pytest.fixture
def test_target(monkeypatch):
    monkeypatch.setenv("EXPECTED_DATABASE_HOST", "ep-test.neon.tech")
    monkeypatch.setenv("EXPECTED_DATABASE_NAME", "isolated")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://test@ep-test-pooler.neon.tech/isolated")
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "postgresql+psycopg://test@ep-test.neon.tech/isolated")


def test_expected_target_accepts_matching_app_and_migration_urls(test_target):
    assert get_database_url().host == "ep-test-pooler.neon.tech"
    assert get_database_url(migration=True).host == "ep-test.neon.tech"


@pytest.mark.parametrize(("setting", "location"), [
    ("DATABASE_URL", "ep-production.neon.tech/isolated"),
    ("MIGRATION_DATABASE_URL", "ep-production.neon.tech/isolated"),
    ("MIGRATION_DATABASE_URL", "ep-test.neon.tech/neondb"),
    ("MIGRATION_DATABASE_URL", "ep-test-pooler.neon.tech/isolated"),
    ("MIGRATION_DATABASE_URL", "ep-test.neon.tech/isolated?host=ep-production.neon.tech"),
])
def test_expected_target_rejects_wrong_database(test_target, monkeypatch, setting, location):
    monkeypatch.setenv(setting, f"postgresql+psycopg://test@{location}")
    with pytest.raises(RuntimeError, match="expected database target"):
        get_database_url(migration=setting == "MIGRATION_DATABASE_URL")


def test_expected_target_requires_a_separate_migration_url(test_target, monkeypatch):
    monkeypatch.delenv("MIGRATION_DATABASE_URL")
    with pytest.raises(RuntimeError, match="direct database connection"):
        get_database_url(migration=True)
