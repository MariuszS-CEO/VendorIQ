"""Test fixtures. Runs on SQLite by default; set VIQ_TEST_DATABASE_URL to run on PostgreSQL."""

import json
import os
import tempfile
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="viq-tests-"))
os.environ["VIQ_DATABASE_URL"] = os.environ.get("VIQ_TEST_DATABASE_URL", f"sqlite:///{_tmp / 'test.db'}")
os.environ["VIQ_ENVIRONMENT"] = "test"
os.environ["VIQ_BCRYPT_ROUNDS"] = "4"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from vendoriq.api.db import Base, get_engine, get_sessionmaker  # noqa: E402
from vendoriq.api.main import create_app  # noqa: E402
from vendoriq.api.models import Tenant, User  # noqa: E402
from vendoriq.api.security import hash_password  # noqa: E402
from vendoriq.api.services.seed import load_sample  # noqa: E402
from vendoriq.engine.types import VendorProfile  # noqa: E402
from vendoriq.sample import sample_document  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIXED = date(2026, 12, 1)
PASSWORD = sample_document()["sample_password"]


@pytest.fixture
def example_profile() -> VendorProfile:
    return VendorProfile.model_validate(json.loads((ROOT / "examples" / "vendor-profile.json").read_text()))


@pytest.fixture
def schema() -> Iterator[None]:
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def db(schema: None) -> Iterator[Session]:
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def sample(db: Session) -> Tenant:
    return load_sample(db)


@pytest.fixture
def client(schema: None) -> TestClient:
    return TestClient(create_app())


def login(client: TestClient, email: str, tenant: str = "brightpath", password: str = PASSWORD) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"tenant": tenant, "email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
def other_tenant(db: Session) -> Tenant:
    tenant = Tenant(slug="otherco", name="Other Co (test)", created_at=datetime.now(UTC))
    db.add(tenant)
    db.flush()
    db.add(
        User(
            tenant_id=tenant.id,
            email="admin@otherco.example",
            display_name="Other admin",
            role="admin",
            password_hash=hash_password(PASSWORD),
        )
    )
    db.commit()
    return tenant
