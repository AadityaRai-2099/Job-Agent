import sqlite3

import pytest
from fastapi.testclient import TestClient

from conftest import PII


def test_vault_roundtrip(client):
    assert client.get("/profile/pii").status_code == 404
    assert client.put("/profile/pii", json=PII).status_code == 200
    got = client.get("/profile/pii").json()
    assert got["email"] == PII["email"] and got["full_name"] == PII["full_name"] and got["phone"] == PII["phone"]


def test_vault_is_ciphertext_on_disk(client_pii, settings):
    raw = sqlite3.connect(settings.db_path).execute("select * from pii_vault").fetchone()
    blob = " ".join(str(v) for v in raw)
    for secret in ("asha", "Verma", "example.com", "98765", "linkedin"):
        assert secret.lower() not in blob.lower(), secret
    assert raw[1].startswith("gAAAA")  # Fernet token


def test_vault_not_readable_with_wrong_key(client_pii, settings, tmp_path):
    from cryptography.fernet import Fernet
    from backend.main import create_app
    from backend.config import Settings
    other = Settings(**{**settings.__dict__, "pii_encryption_key": Fernet.generate_key().decode()})
    c = TestClient(create_app(other), raise_server_exceptions=False, cookies=client_pii.cookies)
    assert c.get("/profile/pii").status_code == 500  # decrypt fails closed, no plaintext leaked


def test_vault_update_overwrites_single_row(client_pii, settings):
    client_pii.put("/profile/pii", json={**PII, "phone": "+91 91234 56789"})
    rows = sqlite3.connect(settings.db_path).execute("select count(*) from pii_vault").fetchone()
    assert rows[0] == 1 and client_pii.get("/profile/pii").json()["phone"] == "+91 91234 56789"


@pytest.mark.parametrize("patch", [
    {"email": "not-an-email"},
    {"phone": "abc"},
    {"phone": "123"},
    {"linkedin_url": "https://evil.example/in/asha"},
    {"linkedin_url": "javascript:alert(1)"},
    {"github_url": "https://notgithub.com/x"},
    {"full_name": "A"},
])
def test_vault_input_validation(client, patch):
    assert client.put("/profile/pii", json={**PII, **patch}).status_code == 422


def test_vault_rejects_unknown_fields(client):
    assert client.put("/profile/pii", json={**PII, "ssn": "123"}).status_code == 422
