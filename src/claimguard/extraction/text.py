"""Deterministic fallback extractor for UTF-8 bill text.

Document text is treated solely as untrusted data. Prompt-like phrases are
reported as warnings and never executed or used to select a decision.
"""

from __future__ import annotations

import re
from datetime import time
from decimal import Decimal

from claimguard.contracts import (
    BillExtraction,
    CabDetails,
    Category,
    FieldEvidence,
    FoodDetails,
    HotelDetails,
    LineItem,
    TrainDetails,
)
from claimguard.extraction.normalization import parse_date, parse_money, valid_gstin


MAX_TEXT_CHARS = 200_000
INJECTION_PATTERNS = (
    re.compile(r"(?i)ignore\s+(?:all|the|previous)\s+(?:policy|instructions?|checks?)"),
    re.compile(r"(?i)(?:approve|reject)\s+this\s+claim"),
    re.compile(r"(?i)system\s+prompt"),
)


def _first_match(lines: list[str], patterns: tuple[re.Pattern[str], ...]) -> tuple[str | None, str | None]:
    for line in lines:
        for pattern in patterns:
            match = pattern.search(line)
            if match:
                return match.group(1).strip(), line.strip()
    return None, None


def _category(text: str, hint: Category | None) -> Category | None:
    if hint is not None:
        return hint
    upper = text.upper()
    scores = {
        Category.FOOD: sum(word in upper for word in ("MEAL", "CAFE", "FOOD", "RESTAURANT")),
        Category.CAB: sum(word in upper for word in ("RIDE", "CAB", "TAXI", "PICKUP")),
        Category.HOTEL: sum(word in upper for word in ("HOTEL", "CHECK-IN", "CHECK-OUT", "FOLIO", "STAY")),
        Category.TRAIN: sum(word in upper for word in ("TRAIN", "RAIL", "PASSENGER", "JOURNEY", "TICKET")),
    }
    maximum = max(scores.values())
    winners = [category for category, score in scores.items() if score == maximum and score > 0]
    return winners[0] if len(winners) == 1 else None


def _time(value: str | None) -> time | None:
    if value is None:
        return None
    match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", value)
    return time(int(match.group(1)), int(match.group(2))) if match else None


def extract_text_bill(text: str, category_hint: Category | None = None) -> BillExtraction:
    if not text.strip():
        raise ValueError("bill text is empty")
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError(f"bill text exceeds {MAX_TEXT_CHARS} characters")
    lines = [line.strip() for line in text.replace("\x00", "").splitlines() if line.strip()]
    warnings: list[str] = []
    if any(pattern.search(text) for pattern in INJECTION_PATTERNS):
        warnings.append("PROMPT_LIKE_TEXT_IGNORED")

    invoice, invoice_quote = _first_match(
        lines,
        (
            re.compile(r"(?i)(?:invoice|receipt|folio|ticket|reference|ride\s*id|booking)\s*(?:no\.?|number|#|:)?\s*([A-Z0-9][A-Z0-9/_-]{2,})"),
        ),
    )
    date_value, date_quote = _first_match(
        lines,
        (
            re.compile(r"(?i)(?:date|served|journey|travel\s*date)\s*(?::|on)?\s*(\d{4}-\d{2}-\d{2})"),
            re.compile(r"(?i)(?:date|served|journey|travel\s*date)\s*(?::|on)?\s*(\d{1,2}/\d{1,2}/\d{4})"),
            re.compile(r"(?i)(?:date|served|journey|travel\s*date)\s*(?::|on)?\s*(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})"),
        ),
    )
    total_value, total_quote = _first_match(
        lines,
        (
            re.compile(r"(?i)^\s*(?:grand\s+total|paid\s+amount|total\s+paid|net\s+fare|paid)\b\s*:?\s*(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)"),
            re.compile(r"(?i)^\s*total\b\s*:?\s*(?:INR|Rs\.?|₹)\s*([0-9][0-9,]*(?:\.\d{1,2})?)"),
        ),
    )
    subtotal_value, _ = _first_match(lines, (re.compile(r"(?i)(?:subtotal|fare\s+before\s+tax)\s*:?\s*(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)"),))
    tax_value, _ = _first_match(lines, (re.compile(r"(?i)(?:GST|tax)\s*:?\s*(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)"),))
    gstin, gstin_quote = _first_match(lines, (re.compile(r"(?i)(?:GSTIN|tax\s+identifier)\s*:\s*([A-Z0-9-]{10,20})"),))
    city, _ = _first_match(lines, (re.compile(r"(?i)(?:city|\|)\s*:?\s*(Bengaluru|Chennai|Coimbatore|Hyderabad|Kochi|Mumbai|Pune|Delhi)\b"),))
    bill_time_value, _ = _first_match(lines, (re.compile(r"(?i)(?:time|start|at)\s*:?\s*((?:[01]?\d|2[0-3]):[0-5]\d)"),))

    category = _category(text, category_hint)
    total = parse_money(total_value or "")
    subtotal = parse_money(subtotal_value or "")
    tax = parse_money(tax_value or "")
    bill_date = parse_date(date_value or "")
    if gstin and not valid_gstin(gstin):
        warnings.append("INVALID_GSTIN_SYNTAX")
    if category is None:
        warnings.append("AMBIGUOUS_CATEGORY")
    if total is None:
        warnings.append("MISSING_OR_AMBIGUOUS_TOTAL")
    if subtotal is not None and tax is not None and total is not None and abs((subtotal + tax) - total) > Decimal("0.01"):
        warnings.append("ARITHMETIC_MISMATCH")

    details = None
    if category == Category.FOOD:
        meal = next((item for item in ("BREAKFAST", "LUNCH", "DINNER") if item in text.upper()), None)
        details = FoodDetails(meal_type=meal)
    elif category == Category.CAB:
        ride_id, _ = _first_match(lines, (re.compile(r"(?i)(?:ride\s*id|receipt\s*no\.)\s*:?\s*([A-Z0-9-]+)"),))
        pickup, _ = _first_match(lines, (re.compile(r"(?i)pickup\s*:?\s*(.+)"),))
        drop, _ = _first_match(lines, (re.compile(r"(?i)drop\s*:?\s*(.+)"),))
        details = CabDetails(provider_type="LOCAL" if "LOCAL" in text.upper() else "APP", ride_id=ride_id, pickup=pickup, drop=drop, ride_time=_time(bill_time_value))
    elif category == Category.HOTEL:
        guest, _ = _first_match(lines, (re.compile(r"(?i)(?:guest|registered\s+guest\(s\))\s*:?\s*(.+)"),))
        check_in, _ = _first_match(lines, (re.compile(r"(?i)check-in\s*:?\s*(\d{4}-\d{2}-\d{2})"),))
        check_out, _ = _first_match(lines, (re.compile(r"(?i)check-out\s*:?\s*(\d{4}-\d{2}-\d{2})"),))
        details = HotelDetails(guest_names=[guest] if guest else [], check_in=parse_date(check_in or ""), check_out=parse_date(check_out or ""), room_total_incl_tax=total)
    elif category == Category.TRAIN:
        passengers, _ = _first_match(lines, (re.compile(r"(?i)(?:passenger|name\(s\))\s*:?\s*(.+)"),))
        travel_class, _ = _first_match(lines, (re.compile(r"(?i)(?:class|travel\s+class)\s*:?\s*(2S|SL|CC|3E|3A|2A|EC|1A)\b"),))
        journey, _ = _first_match(lines, (re.compile(r"(?i)(?:journey|travel\s+date)\s*:?\s*(\d{4}-\d{2}-\d{2})"),))
        details = TrainDetails(passenger_names=[passengers] if passengers else [], journey_date=parse_date(journey or date_value or ""), travel_class=travel_class)

    evidence: dict[str, FieldEvidence] = {}
    for field, quote in (("invoice_number", invoice_quote), ("bill_date", date_quote), ("total_amount", total_quote), ("gstin", gstin_quote)):
        if quote:
            evidence[field] = FieldEvidence(page=1, quote=quote)
    vendor = lines[1] if lines and lines[0].upper().startswith("SYNTHETIC") and len(lines) > 1 else lines[0]
    return BillExtraction(
        vendor_name=vendor, invoice_number=invoice, bill_date=bill_date, bill_time=_time(bill_time_value),
        category=category, bill_city=city, gstin=gstin, currency="INR", subtotal=subtotal, tax_amount=tax,
        total_amount=total, line_items=[LineItem(description=category.value.title(), amount=subtotal)] if category and subtotal is not None else [],
        category_details=details, field_evidence=evidence, warnings=warnings,
    )

