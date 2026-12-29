"""Tests run against a real PostgreSQL database with the app's restricted role, so row-level security is exercised."""
import os
import tempfile

from cryptography.fernet import Fernet

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql://jh_app:app@localhost/jobhunt_test")
os.environ["MIGRATION_DATABASE_URL"] = os.environ.get("TEST_MIGRATION_DATABASE_URL", "postgresql://jh_owner:owner@localhost/jobhunt_test")
os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["STORAGE_DIR"] = tempfile.mkdtemp()
os.environ["COOKIE_SECURE"] = "false"

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.db import Base, engine, system_session  # noqa: E402
from app.main import app  # noqa: E402
from app.services import discovery  # noqa: E402

PASSWORD = "correct-horse-9"


@pytest.fixture(scope="session", autouse=True)
def schema():
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def clean(schema):
    with system_session() as s:
        for t in reversed(Base.metadata.sorted_tables):
            s.execute(text(f"DELETE FROM {t.name}"))
        s.commit()
    discovery.seed_sources()


def new_client() -> TestClient:
    return TestClient(app, headers={"X-Requested-With": "jobhunt"})


@pytest.fixture
def make_user():
    def make(email="ravi@example.com"):
        c = new_client()
        r = c.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Ravi Kumar"})
        assert r.status_code == 201, r.text
        c.uid = r.json()["id"]
        return c
    return make


@pytest.fixture
def ravi(make_user):  # the first account, so also the administrator
    return make_user()


@pytest.fixture
def meena(ravi, make_user):
    return make_user("meena@example.com")
