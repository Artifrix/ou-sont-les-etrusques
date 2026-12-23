# -*- coding: utf-8 -*-
"""Extract catalogue text from PDF text layers or OCR scanned pages."""
from pathlib import Path

import pymupdf as fitz


_MIN_TEXT_CHARS = 20


def _cache_path(pdf_path, engine, cache_dir):
    Path(cache_dir).mkdir(parents=True, exist_ok=True)
    return Path(cache_dir) / f"{Path(pdf_path).stem}.{engine}.txt"


def _has_usable_text(text, min_chars=_MIN_TEXT_CHARS):
    return sum(character.isalnum() for character in text) >= min_chars


def _page_text(page):
    """Return text blocks in visual reading order, keeping their line breaks."""
    blocks = page.get_text("blocks", sort=True)
    return "\n".join(
        block[4].strip()
        for block in blocks
        if block[6] == 0 and block[4].strip()
    )


def has_text_layer(pdf_path, min_chars=_MIN_TEXT_CHARS):
    """Return whether the PDF contains a meaningful, extractable text layer."""
    doc = fitz.open(pdf_path)
    try:
        return any(
            _has_usable_text(_page_text(page), min_chars)
            for page in doc
        )
    finally:
        doc.close()


def ocr_pymupdf(pdf_path):
    """Extract text blocks ordered by page position; do not OCR image-only pages."""
    doc = fitz.open(pdf_path)
    try:
        return "\n\n".join(_page_text(page) for page in doc)
    finally:
        doc.close()


def _new_rapidocr():
    from rapidocr import RapidOCR
    return RapidOCR()


def _ocr_page(page, engine):
    pixmap = page.get_pixmap(dpi=200, alpha=False)
    result = engine(pixmap.tobytes("png"))
    if not result.txts or result.boxes is None:
        return ""

    detected = []
    for box, text in zip(result.boxes, result.txts):
        x = min(point[0] for point in box)
        y = min(point[1] for point in box)
        if text.strip():
            detected.append((y, x, text.strip()))
    detected.sort(key=lambda item: (item[0], item[1]))
    return "\n".join(text for _, _, text in detected)


def ocr_rapidocr(pdf_path):
    """OCR every page locally with RapidOCR."""
    doc = fitz.open(pdf_path)
    try:
        engine = _new_rapidocr()
        return "\n\n".join(_ocr_page(page, engine) for page in doc)
    finally:
        doc.close()


def _extract_auto(pdf_path):
    doc = fitz.open(pdf_path)
    try:
        pages = [_page_text(page) for page in doc]
    finally:
        doc.close()

    if any(_has_usable_text(text) for text in pages):
        return "\n\n".join(pages)
    return ocr_rapidocr(pdf_path)


def ocr_pdf(pdf_path, engine="auto",
            cache_dir="output/ocr", force=False):
    """Extract text with caching; auto mode uses RapidOCR for pages without text."""
    cache = _cache_path(pdf_path, engine, cache_dir)
    if cache.exists() and not force:
        return cache.read_text(encoding="utf-8")

    if engine == "auto":
        text = _extract_auto(pdf_path)
    elif engine == "pymupdf":
        text = ocr_pymupdf(pdf_path)
    elif engine == "rapidocr":
        text = ocr_rapidocr(pdf_path)
    else:
        raise ValueError(f"Moteur OCR inconnu : {engine!r}")

    cache.write_text(text, encoding="utf-8")
    return text
