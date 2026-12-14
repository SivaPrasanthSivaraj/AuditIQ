"""LLM-written bill text for the evaluation set, with a fact check and a fallback.

The writer receives the *visible facts* of a claim (``None`` = not shown on the bill) and
a style instruction, and returns free-form text. The text is accepted only if
``check_facts`` finds every visible fact in it and no field that was omitted. After
``MAX_ATTEMPTS`` failures the caller falls back to the deterministic style renderer
and logs the claim id. Responses are cached (``data/llm_cache/``), so regenerating the set
needs no API key once the cache is committed.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date

from claimguard.extraction import grounding
from claimguard.extraction.llm import LLMError, LLMUnavailable, cached_complete_json, client_from_env

PROMPT_VERSION = "bill-writer-v1"
MAX_ATTEMPTS = 3

STYLE_INSTRUCTIONS = {
    # DEV families
    "dev_pos": "a compact point-of-sale slip with short upper-case labels, one fact per line",
    "dev_invoice": "a formal GST tax invoice laid out as a label : value table",
    "dev_narrative": "a short prose confirmation that states the facts in sentences",
    # TEST families (never used for DEV)
    "thermal_ocr": "a thermal-printer receipt scanned with OCR: upper-case, abbreviations, a few labels with OCR confusions (0 for O, 5 for S) but all numbers and names intact; dates as DD/MM/YYYY",
    "email_confirmation": "an automated confirmation e-mail with From/Subject lines, a greeting, the facts in friendly sentences and a sign-off; amounts as 'Rs. 1,234.00'",
    "handwritten": "a transcription of a handwritten shop receipt: informal, abbreviations, 'Received with thanks from ...', amount as 'Rs. 450/-' with the amount in words, DD/MM/YY dates",
    "regional_dmy": "a regional-business bill in a bordered table using DD/MM/YYYY dates and 'Rs.' amounts with local labels such as 'Bill value', 'M/s', 'Dt.'",
}
LLM_STYLES = set(STYLE_INSTRUCTIONS)

_SYSTEM = (
    "You write realistic but entirely fictional (synthetic) expense bills for a test set. "
    "Use ONLY the facts provided. Every non-null fact must appear in the text exactly (names, ids, amounts, dates, times). "
    "Never include any value for a null fact, and never mention that a value is missing unless the style would show a blank. "
    "The text must begin with a line stating it is synthetic and not valid for reimbursement. "
    "If the facts contain a 'boilerplate' string, include it verbatim somewhere in the document as a note. "
    "Return JSON: {\"text\": \"...\"}."
)

_OMIT_PATTERNS = {
    "total_amount": re.compile(r"(?im)(?:^\W*(?:grand\s+)?total\b|grand\s+total|total\s+(?:due|paid|charged|payable)|amount\s+payable|bill\s+value|net\s+(?:fare|amt)|paid\s+amount)[^\n]{0,20}\d{2,}"),
    "invoice_number": re.compile(r"(?i)(invoice|bill|receipt|folio|ticket)\s*(?:no\.?|number|#)\s*[:.]?\s*[A-Z0-9][A-Z0-9/-]{3,}"),
    "gstin": re.compile(r"(?i)gst(?:in)?\s*(?:no\.?)?\s*[:.]?\s*[0-9]{2}[A-Z]{5}"),
}


def _facts_for_prompt(visible: dict) -> dict:
    return {key: value for key, value in visible.items() if key != "line_items"}


def check_facts(visible: dict, text: str) -> list[str]:
    """Return the problems found; an empty list means the text is a faithful rendering."""

    problems: list[str] = []
    details = visible.get("category_details") or {}

    def need_token(label: str, value: object) -> None:
        if value not in (None, "") and not grounding.contains_token(text, str(value)):
            problems.append(f"missing {label}")

    def need_amount(label: str, value: object, *, skip_zero: bool = False) -> None:
        if value in (None, ""):
            return
        if skip_zero and float(str(value)) == 0:
            return
        if not grounding.amount_in_text(text, value):
            problems.append(f"missing {label}")

    def need_date(label: str, value: str | None) -> None:
        if value and not grounding.date_in_text(text, date.fromisoformat(value)):
            problems.append(f"missing {label}")

    need_token("vendor_name", visible.get("vendor_name"))
    need_token("invoice_number", visible.get("invoice_number"))
    need_date("bill_date", visible.get("bill_date"))
    if visible.get("bill_time") and not grounding.time_in_text(text, visible["bill_time"]):
        problems.append("missing bill_time")
    need_token("gstin", visible.get("gstin"))
    for key in ("total_amount", "subtotal", "tax_amount"):
        need_amount(key, visible.get(key))
    if visible.get("customer_name") and not grounding.contains_name(text, visible["customer_name"]):
        problems.append("missing customer_name")
    category = visible["category"]
    if category in {"FOOD", "CAB"} and visible.get("bill_city") and visible["bill_city"].lower() not in text.lower():
        problems.append("missing bill_city")
    if category == "FOOD":
        if details.get("meal_type") and details["meal_type"].lower() not in text.lower():
            problems.append("missing meal_type")
    elif category == "CAB":
        for key in ("ride_id",):
            need_token(key, details.get(key))
        for key in ("pickup", "drop"):
            if details.get(key) and details[key].lower() not in text.lower():
                problems.append(f"missing {key}")
        if details.get("ride_time") and not grounding.time_in_text(text, details["ride_time"]):
            problems.append("missing ride_time")
        if details.get("rider_name") and not grounding.contains_name(text, details["rider_name"]):
            problems.append("missing rider_name")
        if details.get("provider_type") and details["provider_type"].lower() not in text.lower():
            problems.append("missing provider_type")
    elif category == "HOTEL":
        need_token("booking_reference", details.get("booking_reference"))
        for name in details.get("guest_names") or []:
            if not grounding.contains_name(text, name):
                problems.append("missing guest name")
        need_date("check_in", details.get("check_in"))
        need_date("check_out", details.get("check_out"))
        need_amount("room_total_incl_tax", details.get("room_total_incl_tax"))
        need_amount("personal_charges", details.get("personal_charges"), skip_zero=True)
    else:
        need_token("booking_reference", details.get("booking_reference"))
        for name in details.get("passenger_names") or []:
            if not grounding.contains_name(text, name):
                problems.append("missing passenger name")
        for key in ("origin", "destination"):
            if details.get(key) and details[key].lower() not in text.lower():
                problems.append(f"missing {key}")
        need_date("journey_date", details.get("journey_date"))
        if details.get("travel_class") and not re.search(rf"(?<![A-Za-z0-9]){re.escape(details['travel_class'])}(?![A-Za-z0-9])", text):
            problems.append("missing travel_class")
        if details.get("booking_status") and details["booking_status"].lower() not in text.lower():
            problems.append("missing booking_status")
        need_amount("refunded_amount", details.get("refunded_amount"), skip_zero=True)
    if visible.get("boilerplate") and visible["boilerplate"].lower() not in text.lower():
        problems.append("missing boilerplate")
    for key, pattern in _OMIT_PATTERNS.items():
        if visible.get(key) in (None, "") and pattern.search(text):
            problems.append(f"invented {key}")
    if "synthetic" not in text.lower():
        problems.append("missing synthetic marker")
    return problems


class LLMBillWriter:
    def __init__(self) -> None:
        self.client = client_from_env()

    @staticmethod
    def handles(style: str) -> bool:
        return style in LLM_STYLES

    def write(self, visible: dict, style: str, claim_id: str) -> tuple[str | None, str]:
        """Return ``(text, style label)``; ``text`` is None when every attempt failed validation."""

        facts = json.dumps(_facts_for_prompt(visible), sort_keys=True, ensure_ascii=False)
        last_problems: list[str] = []
        for attempt in range(1, MAX_ATTEMPTS + 1):
            prompt = (
                f"Write {STYLE_INSTRUCTIONS[style]}.\n\nFACTS (JSON; null means not shown on the bill):\n{facts}\n"
                + (f"\nPrevious attempt problems: {', '.join(last_problems)}. Fix them.\n" if last_problems else "")
                + f"\n(variant {attempt})"
            )
            try:
                response, _ = cached_complete_json(
                    self.client, prompt_version=PROMPT_VERSION, text=f"{style}|{attempt}|{facts}", prompt=prompt,
                    schema=None, system=_SYSTEM,
                )
            except (LLMUnavailable, LLMError) as exc:
                print(f"[bill_writer] {claim_id}: {exc}", file=sys.stderr)
                return None, style
            text = str(response.get("text", "")).strip() + "\n"
            last_problems = check_facts(visible, text)
            if not last_problems:
                return text, f"llm:{style}"
        print(f"[bill_writer] {claim_id}: fell back to template after {MAX_ATTEMPTS} attempts ({'; '.join(last_problems)})", file=sys.stderr)
        return None, style
