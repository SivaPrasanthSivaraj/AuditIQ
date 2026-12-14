"""Bounded text/PDF extraction entry point.

``extract_bill(path, category_hint=None, *, mode="auto")``:

* ``regex``: the deterministic regex-v2 extractor only.
* ``llm``: LLM extraction with grounding; fails explicitly when no provider is configured and the
  response is not in the committed cache.
* ``auto``: the LLM path when a provider is configured or this bill's response is cached,
  otherwise regex. If the LLM path fails at run time the regex result is returned with an
  ``LLM_FALLBACK_REGEX`` warning; a failure is never turned into an approval.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from pypdf import PdfReader

from claimguard.contracts import BillExtraction, Category
from claimguard.extraction import llm
from claimguard.extraction.llm_extract import PROMPT_VERSION, extract_with_llm, prompt_text
from claimguard.extraction.text import extract_text_bill

MAX_FILE_BYTES = 5 * 1024 * 1024
SUPPORTED_SUFFIXES = {".txt", ".pdf"}
MODES = ("auto", "regex", "llm")
log = logging.getLogger(__name__)


def read_bill_text(path: Path) -> str:
    resolved = path.resolve(strict=True)
    if resolved.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"unsupported bill type: {resolved.suffix}")
    if resolved.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"bill exceeds {MAX_FILE_BYTES} bytes")
    if resolved.suffix.lower() == ".txt":
        return resolved.read_text(encoding="utf-8")
    reader = PdfReader(resolved)
    if len(reader.pages) > 20:
        raise ValueError("PDF exceeds 20 pages")
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def extract_text(text: str, category_hint: Category | None = None, *, mode: str = "auto") -> BillExtraction:
    if mode not in MODES:
        raise ValueError(f"unsupported extraction mode: {mode!r}")
    if mode == "regex":
        return extract_text_bill(text, category_hint=category_hint)
    provider = (os.getenv("LLM_PROVIDER") or "none").strip().lower()
    cached = llm.is_cached(llm.configured_model(), PROMPT_VERSION, prompt_text(text, category_hint))
    if mode == "auto" and provider == "none" and not cached:
        return extract_text_bill(text, category_hint=category_hint)
    try:
        bill, _ = extract_with_llm(text, category_hint, llm.client_from_env())
        return bill
    except Exception as exc:
        if mode == "llm":
            raise
        log.warning("LLM extraction failed (%s); falling back to regex-v2", exc)
        fallback = extract_text_bill(text, category_hint=category_hint)
        return fallback.model_copy(update={"warnings": [*fallback.warnings, "LLM_FALLBACK_REGEX"]})


def extract_bill(path: Path, category_hint: Category | None = None, *, mode: str = "auto") -> BillExtraction:
    return extract_text(read_bill_text(path), category_hint, mode=mode)
