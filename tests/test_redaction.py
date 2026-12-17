import pytest

from backend.pii_guard import find_pii_leaks
from backend.services.redaction import redact
from conftest import PII


def red(text):
    out, counts = redact(text, PII)
    return out, counts


def test_all_contact_forms_removed_and_header_collapses():
    out, counts = red("ASHA VERMA\nasha.verma@example.com | +91 98765 43210\nlinkedin.com/in/asha-verma-dev | github.com/ashaverma42\nSKILLS\nPython")
    assert out == "SKILLS\nPython"
    assert find_pii_leaks({"t": out}, PII, name_parts=True) == []
    assert all(isinstance(v, int) for v in counts.values())  # counts only, never values


@pytest.mark.parametrize("variant", ["9876543210", "+91-98765-43210", "(+91) 98765 43210", "098765 43210", "+91 9876 543 210"])
def test_phone_variants(variant):
    out, _ = red(f"Skills section\ncall me {variant} anytime")
    assert "98765" not in out and "43210" not in out


def test_name_split_across_lines_reversed_and_tokens():
    assert "verma" not in red("Asha\nVerma\nSKILLS python")[0].lower()
    assert "asha" not in red("Verma, Asha\nSKILLS python")[0].lower()
    assert "verma" not in red("Reference: Dr. Verma (manager)\nSKILLS python")[0].lower()


def test_all_urls_stripped_including_unknown_hosts_and_other_peoples_contacts():
    out, _ = red("Demo at https://my-portfolio.example.org/work and www.foo.dev/x; ref: boss@corp.com, 080 1234 5678 91")
    assert "http" not in out and "www" not in out and "@" not in out and "1234" not in out


def test_profile_handle_removed_even_without_domain():
    assert "ashaverma42" not in red("follow @ashaverma42 for more")[0]


@pytest.mark.parametrize("keep", ["ASP.NET", "Node.js", "Socket.io", "Vue.js", "2023 - 2027", "10,000 records", "F1 0.91", "Next.js 14"])
def test_legit_text_survives(keep):
    assert keep in red(f"Built apps with {keep} for users")[0]


def test_invisible_characters_cannot_hide_pii():
    out, _ = red("asha\u200b.verma@exam\u200bple.com and 98\u200b765 43210")
    assert "example" not in out and "43210" not in out


def test_redaction_is_idempotent():
    once, _ = red("Asha Verma asha.verma@example.com 9876543210\nSKILLS python")
    assert red(once)[0] == once
