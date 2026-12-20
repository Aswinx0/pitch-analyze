from __future__ import annotations

import pypdfium2 as pdfium

MAX_PAGES = 60


class PdfError(ValueError):
    """Bad upload (not a PDF, encrypted, too long)."""


class NoTextLayerError(PdfError):
    """PDF is image-only; needs OCR."""


def extract_pages(data: bytes) -> list[str]:
    """Return text per PDF page (index 0 = page 1)."""
    if not data.startswith(b"%PDF"):
        raise PdfError("File does not look like a PDF.")
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        raise PdfError(f"Could not open PDF (corrupt or password-protected): {e}") from e
    try:
        if len(pdf) > MAX_PAGES:
            raise PdfError(f"Deck has {len(pdf)} pages; limit is {MAX_PAGES}.")
        pages = [pdf[i].get_textpage().get_text_range().strip() for i in range(len(pdf))]
    finally:
        pdf.close()
    if not any(pages):
        raise NoTextLayerError(
            "This PDF has no text layer (image-only slides). Run OCR first, e.g. "
            "`ocrmypdf --force-ocr in.pdf out.pdf`, then upload the result."
        )
    return pages


def format_for_llm(pages: list[str]) -> str:
    return "\n\n".join(f"=== PDF PAGE {i} ===\n{t}" for i, t in enumerate(pages, 1) if t)
