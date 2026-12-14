from backend.pii_guard import find_pii_leaks
from conftest import PII


def leaks(text):
    return find_pii_leaks({"bullets": [text]}, PII)


def test_clean_text_passes():
    assert leaks("Trained a classifier on 98765 records and shipped it") == []


def test_email_case_insensitive():
    assert leaks("Contact ASHA.VERMA@Example.com") == ["email"]


def test_phone_any_format():
    for variant in ("9876543210", "+91-98765-43210", "(91) 98765 43210", "098765 43210"):
        assert leaks(f"call {variant}") == ["phone"], variant


def test_name_ignores_case_and_spacing():
    assert leaks("Built by  asha   VERMA") == ["full_name"]


def test_urls_and_handles():
    assert leaks("see linkedin.com/in/asha-verma-dev") == ["linkedin_url"]
    assert leaks("https://www.github.com/ashaverma42/repo") == ["github_url"]
    assert leaks("handle: ashaverma42") == ["github_url"]


def test_finds_leak_in_nested_keys_and_values():
    assert find_pii_leaks({"a": [{"b": {"c": "asha.verma@example.com"}}]}, PII) == ["email"]


def test_returns_names_never_values():
    out = leaks("asha.verma@example.com 9876543210")
    assert out == ["email", "phone"] and all("@" not in x for x in out)
