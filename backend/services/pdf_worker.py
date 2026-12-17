"""Standalone PDF text extractor, run in a SEPARATE PROCESS by resume_parser.extract_text.

Why: PyMuPDF parses untrusted bytes in C. A hostile or broken PDF should only ever be able to kill this
short-lived worker (timeout / memory cap), never the API. Only page text is read: link annotations, form
fields, embedded files and document metadata are deliberately never touched.

Usage: python pdf_worker.py <max_pages>   (PDF bytes on stdin, one JSON object on stdout)
"""
import json
import sys

MAX_CHARS = 60_000


def _emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj))
    sys.stdout.flush()


def main() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))  # 2 GiB address-space cap (POSIX only)
    except Exception:  # noqa: BLE001  (Windows has no `resource`)
        pass

    max_pages = int(sys.argv[1])
    data = sys.stdin.buffer.read()
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        fitz.TOOLS.mupdf_display_errors(False)
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:  # noqa: BLE001
        return _emit({"ok": False, "error": "malformed"})

    if doc.needs_pass or doc.is_encrypted:
        return _emit({"ok": False, "error": "encrypted"})
    if doc.page_count < 1:
        return _emit({"ok": False, "error": "malformed"})
    if doc.page_count > max_pages:
        return _emit({"ok": False, "error": "too_many_pages"})
    try:
        text = "\n".join(page.get_text("text", sort=True) for page in doc)
    except Exception:  # noqa: BLE001
        return _emit({"ok": False, "error": "malformed"})
    if len(text) > MAX_CHARS:
        return _emit({"ok": False, "error": "too_long"})
    _emit({"ok": True, "pages": doc.page_count, "text": text})


if __name__ == "__main__":
    main()
