import os

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

# Tests that need PostgreSQL run only when TEST_DATABASE_URL points to a server.
# A separate database is created for them, so development data is never touched.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture
def database_url(monkeypatch):
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    url = make_url(TEST_DATABASE_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    from app.config import get_settings
    from app.db import get_engine

    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield TEST_DATABASE_URL
    get_engine.cache_clear()
    get_settings.cache_clear()


@pytest.fixture
def alembic_config():
    return Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
