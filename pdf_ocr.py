#!/usr/bin/env python3
"""OCR fallback for PDF pages that have no extractable text layer."""

from __future__ import annotations

from pathlib import Path


class OcrUnavailable(Exception):
    """Raised when OCR can't run because a dependency is missing."""


def ocr_page(pdf_path: Path, page_number: int, lang: str, dpi: int) -> str:
    """OCR a single 0-based page of pdf_path and return the recognized text."""
    try:
        import pytesseract
        from pdf2image import convert_from_path
    except ModuleNotFoundError as error:
        raise OcrUnavailable(
            "OCR needs pytesseract and pdf2image: "
            "pip install pytesseract pdf2image (also install the tesseract-ocr "
            "and poppler-utils system packages)"
        ) from error

    images = convert_from_path(
        str(pdf_path),
        dpi=dpi,
        first_page=page_number + 1,
        last_page=page_number + 1,
    )
    if not images:
        return ""

    try:
        return pytesseract.image_to_string(images[0], lang=lang)
    except pytesseract.TesseractNotFoundError as error:
        raise OcrUnavailable(
            "tesseract binary not found. Install it: sudo apt install tesseract-ocr"
        ) from error
    except pytesseract.TesseractError as error:
        if "Failed loading language" in str(error):
            raise OcrUnavailable(
                f"Tesseract language pack '{lang}' not found. "
                f"Install it, e.g.: sudo apt install tesseract-ocr-{lang}"
            ) from error
        raise
