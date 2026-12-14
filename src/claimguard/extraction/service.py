"""Bounded text/PDF extraction entry point."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from claimguard.contracts import BillExtraction, Category
from claimguard.extraction.text import extract_text_bill


MAX_FILE_BYTES = 5 * 1024 * 1024
SUPPORTED_SUFFIXES = {".txt", ".pdf"}


def extract_bill(path: Path, category_hint: Category | None = None, *, mode: str = "auto") -> BillExtraction:
    resolved = path.resolve(strict=True)
    if resolved.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"unsupported bill type: {resolved.suffix}")
    if resolved.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"bill exceeds {MAX_FILE_BYTES} bytes")
    if resolved.suffix.lower() == ".txt":
        text = resolved.read_text(encoding="utf-8")
    else:
        reader = PdfReader(resolved)
        if len(reader.pages) > 20:
            raise ValueError("PDF exceeds 20 pages")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    if mode not in ("auto", "regex", "llm"):
        raise ValueError(f"unsupported extraction mode: {mode!r}")
    return extract_text_bill(text, category_hint=category_hint)
