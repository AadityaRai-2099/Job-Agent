"""Build fixture PDFs with PyMuPDF itself."""
try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz

from resume_text import AI_ML_LINES


def make_pdf(lines=None, pages=1, author="Asha Verma", link_uri="https://github.com/ashaverma42", password=None) -> bytes:
    doc = fitz.open()
    for _ in range(pages):
        page = doc.new_page()
        y = 60
        for line in (lines if lines is not None else AI_ML_LINES):
            page.insert_text((50, y), line, fontsize=10)
            y += 14
        if link_uri:
            page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(50, 50, 150, 64), "uri": link_uri})
    if author:
        doc.set_metadata({"author": author, "title": f"{author} - Resume"})
    if password:
        return doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password + "x")
    return doc.tobytes()


def image_only_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 120, 120), False)
    pix.set_rect(pix.irect, (200, 200, 200))
    page.insert_image(fitz.Rect(50, 50, 250, 250), pixmap=pix)
    return doc.tobytes()
