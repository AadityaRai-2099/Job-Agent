import pytest

from backend.services.resume_parser import ParseError, extract_text, validate_pdf_bytes
from pdfs import image_only_pdf, make_pdf


def test_text_extracted_but_links_and_metadata_never_read():
    pdf = make_pdf(link_uri="https://hidden-link.example.net/secret999", author="Zed Hiddenauthor")
    assert b"secret999" in pdf and b"Hiddenauthor" in pdf  # really embedded in the file...
    text, pages = extract_text(pdf, 5, 20)
    assert pages == 1 and "PyTorch" in text
    assert "secret999" not in text and "hidden-link" not in text  # ...but link annotations are never read
    assert "Hiddenauthor" not in text  # ...and neither is document metadata


@pytest.mark.parametrize("data,code", [
    (b"not a pdf at all", "not_pdf"),
    (b"MZ\x90\x00 pretend exe", "not_pdf"),
])
def test_magic_bytes_enforced(data, code):
    with pytest.raises(ParseError) as exc:
        validate_pdf_bytes(data, 1_000_000)
    assert exc.value.code == code and exc.value.status == 415


def test_size_limit():
    with pytest.raises(ParseError) as exc:
        validate_pdf_bytes(b"%PDF-" + b"0" * 2000, 1000)
    assert exc.value.code == "too_large" and exc.value.status == 413


def test_malformed_pdf_rejected():
    with pytest.raises(ParseError) as exc:
        extract_text(b"%PDF-1.4\n garbage garbage", 5, 20)
    assert exc.value.code == "malformed"


def test_encrypted_pdf_rejected():
    with pytest.raises(ParseError) as exc:
        extract_text(make_pdf(password="secret"), 5, 20)
    assert exc.value.code == "encrypted"


def test_too_many_pages_rejected():
    with pytest.raises(ParseError) as exc:
        extract_text(make_pdf(pages=6), 5, 20)
    assert exc.value.code == "too_many_pages"


def test_worker_timeout_is_enforced():
    with pytest.raises(ParseError) as exc:
        extract_text(make_pdf(), 5, 0.001)
    assert exc.value.code == "timeout"


def test_image_only_pdf_yields_no_text():
    text, _ = extract_text(image_only_pdf(), 5, 20)
    assert len(text.strip()) < 100
