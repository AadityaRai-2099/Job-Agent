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
CREDS = {"username": "asha", "password": "correct-horse-battery", "date_of_birth": "01/01/2000"}


class FakeLLM:
    """Records every (system, user) payload; replies from a queue, or a default grounded AI/ML answer."""

    def __init__(self, replies=None):
        self.calls: list[tuple[str, str]] = []
        self.replies = list(replies) if replies is not None else None

    def generate_json(self, system, user):
        self.calls.append((system, user))
        if self.replies is None:
            import json
            from resume_text import GOOD_AI_ML_REPLY
            return json.dumps(GOOD_AI_ML_REPLY)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else __import__("json").dumps(reply)


def make_settings(tmp_path, **kw):
    base = dict(pii_encryption_key=Fernet.generate_key().decode(), db_path=tmp_path / "agent.db",
                storage_dir=tmp_path, allowed_origins=("http://localhost:5173",),
                gemini_api_key="test-key", gemini_model="test-model", gemini_max_retries=2,
                scrape_cooldown_seconds=0, scrape_site_delay_seconds=0)
    base.update(kw)
    return Settings(**base)


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path)


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def app(settings, llm):
    return create_app(settings, llm=llm)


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
