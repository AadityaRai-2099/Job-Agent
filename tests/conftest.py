import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app

PII = {
    "full_name": "Asha Verma",
    "email": "asha.verma@example.com",
    "phone": "+91 98765 43210",
    "linkedin_url": "https://www.linkedin.com/in/asha-verma-dev",
    "github_url": "https://github.com/ashaverma42",
}
CREDS = {"username": "asha", "password": "correct-horse-battery"}


def make_settings(tmp_path, **kw):
    base = dict(pii_encryption_key=Fernet.generate_key().decode(), db_path=tmp_path / "agent.db",
                storage_dir=tmp_path, allowed_origins=("http://localhost:5173",))
    base.update(kw)
    return Settings(**base)


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path)


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    """Registered + logged-in client (no PII vault yet)."""
    c = TestClient(app)
    assert c.post("/auth/register", json=CREDS).status_code == 201
    return c


@pytest.fixture
def client_pii(client):
    assert client.put("/profile/pii", json=PII).status_code == 200
    return client
