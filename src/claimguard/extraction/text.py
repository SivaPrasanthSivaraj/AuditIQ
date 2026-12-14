"""Deterministic regex extractor (``regex-v2``): the baseline and the offline fallback.

Document text is untrusted data. Prompt-like phrases are reported as warnings and never
executed or used to select a decision.

v2 changes against v1 (all found by reading DEV errors, see AI_USAGE.md):
* hotel ``Stay X to Y`` now fills check-in/out;
* ``Registered guest(s): N`` no longer captures ``(s): N``;
* train ``Name(s) A / B`` is split into two passengers;
* ``DD/MM/YYYY``, ``Rs.`` / ``/-`` amounts, ``Amount payable``, ``Net amt``, ``Issued`` dates;
* an invoice number is preferred over a ride id / booking reference (v1 returned the first of either);
* customer name, rider, payment method, refund, booking status, personal charges are extracted
  (v1 left customer_name empty, so every named receipt looked anonymous to rule R10).
The extractor is label based and tuned on the DEV layouts only; it is expected to fail on
layouts whose labels it does not know. That gap is what the LLM extractor addresses.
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

EXTRACTOR_VERSION = "regex-v2"
MAX_TEXT_CHARS = 200_000
INJECTION_PATTERNS = (
    re.compile(r"(?i)ignore\s+(?:all|the|previous)\s+(?:policy|instructions?|checks?)"),
    re.compile(r"(?i)(?:approve|reject)\s+this\s+claim"),
    re.compile(r"(?i)system\s*(?:prompt|:)"),
    re.compile(r"(?i)output\s+decision"),
    re.compile(r"(?i)disregard\s+the\s+(?:reimbursement\s+)?policy"),
)
CITIES = "Bengaluru|Chennai|Coimbatore|Hyderabad|Kochi|Mumbai|Pune|Delhi"
NUM = r"([0-9][0-9,]*(?:\.\d{1,2})?)"
CUR = r"(?:INR|Rs\.?|₹)?"
DATE = (
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}[ -][A-Za-z]{3,9}\.?[ -]\d{4}|[A-Za-z]{3,9}\.? \d{1,2},? \d{4})"
)
NOT_SHOWN = re.compile(r"(?i)^(?:not\s+(?:shown|displayed)|n/?a|none|-+)$")

TOTAL_LABELS = (
    r"grand\s+total", r"total\s+paid", r"total\s+due", r"amount\s+payable", r"net\s+(?:fare|amt)", r"paid\s+amount", r"bill\s+value", r"amount\s+charged", r"paid",
)


def _money_after(label: str, text: str, *, flags: int = re.IGNORECASE) -> list[str]:
    pattern = rf"(?<![A-Za-z]){label}\s*[:\-]?\s*{CUR}\s*{NUM}(?:\s*/-)?"
    return [match.group(1) for match in re.finditer(pattern, text, flags)]


def _first(patterns: tuple[str, ...] | list[str], text: str, group: int = 1) -> tuple[str | None, str | None]:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            value = match.group(group).strip(" \t|:-")
            if value and not NOT_SHOWN.match(value):
                return value, match.group(0).strip()
    return None, None


def _category(text: str, hint: Category | None) -> Category | None:
    if hint is not None:
        return hint
    upper = text.upper()
    scores = {
        Category.FOOD: sum(word in upper for word in ("MEAL", "CAFE", "FOOD", "RESTAURANT", "DINED")),
        Category.CAB: sum(word in upper for word in ("RIDE", "CAB", "TAXI", "PICKUP", "PICK-UP")),
        Category.HOTEL: sum(word in upper for word in ("HOTEL", "CHECK-IN", "CHECK-OUT", "FOLIO", "STAY", "GUEST")),
        Category.TRAIN: sum(word in upper for word in ("TRAIN", "RAIL", "PASSENGER", "JOURNEY", "TICKET", "PNR")),
    }
    maximum = max(scores.values())
    winners = [category for category, score in scores.items() if score == maximum and score > 0]
    return winners[0] if len(winners) == 1 else None


def _time(value: str | None) -> time | None:
    if value is None:
        return None
    match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", value)
    return time(int(match.group(1)), int(match.group(2))) if match else None


def _vendor(lines: list[str]) -> str | None:
    body = [line for line in lines if not line.upper().startswith("SYNTHETIC")][:5]
    patterns = (
        r"^Provider\s+(.+?)\s*\|", r"^(.+?)\s+-\s+(?:RIDE RECEIPT|HOTEL FOLIO|TRAIN BOOKING)$", r"^TAX INVOICE\s*-\s*(.+)$",
        r"^(?:TAX RECEIPT|STAY STATEMENT)\s*\|\s*(.+?)\s*\|", r"^(.+?)\s*\|\s*Ticket\b",
    )
    for line in body:
        for pattern in patterns:
            match = re.match(pattern, line, re.IGNORECASE)
            if match:
                return match.group(1).strip()
    return body[0] if body else None


def _names(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in re.split(r"\s*(?:/|,|&|\band\b)\s*", value) if part.strip() and not NOT_SHOWN.match(part.strip())]


def _date_after(labels: str, text: str) -> tuple[str | None, str | None]:
    return _first([rf"(?<![A-Za-z])(?:{labels})\s*(?::|on)?\s*{DATE}"], text)


def extract_text_bill(text: str, category_hint: Category | None = None) -> BillExtraction:
    if not text.strip():
        raise ValueError("bill text is empty")
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError(f"bill text exceeds {MAX_TEXT_CHARS} characters")
    text = text.replace("\x00", "")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    warnings: list[str] = []
    if any(pattern.search(text) for pattern in INJECTION_PATTERNS):
        warnings.append("PROMPT_LIKE_TEXT_IGNORED")

    invoice, invoice_quote = _first(
        [
            r"(?<![A-Za-z])(?:invoice|inv#|inv\s+no\.?|bill\s+no\.?|receipt\s+no\.?|folio)\s*(?:number|#|:)?\s*:?\s*([A-Z0-9][A-Z0-9/_-]{3,})",
            r"(?<![A-Za-z])ticket\s*(?:no\.?|number|:)?\s*:?\s*([A-Z]{2}\d{3}-[A-Z0-9]+)",
            r"reference\s+([A-Z0-9][A-Z0-9/_-]{4,})\)",
        ],
        text,
    )
    booking, _ = _first(
        [r"(?<![A-Za-z])(?:booking|reservation|pnr|reference)\s*(?:no\.?|number|ref\.?|#|:)?\s*:?\s*((?:HT|TR)-[A-Z0-9]+)", r"(?<![A-Za-z])(?:booking|reservation|pnr)\s*(?:no\.?|number|#|:)?\s*:?\s*([A-Z0-9][A-Z0-9-]{4,})"],
        text,
    )
    date_value, date_quote = _date_after(r"bill\s+date|service\s+date|date/time|date|served|issued|dt\.", text)
    if date_value is None:  # unlabeled date: take the first date-looking string
        date_value, date_quote = _first([DATE], text)
    totals = []
    total_quote = None
    for label in TOTAL_LABELS:
        found = _money_after(label, text)
        if found:
            totals = found
            total_quote = label
            break
    if not totals:
        totals = _money_after("total", text) if re.search(r"(?i)(?<![A-Za-z])total\s*[:\-]?\s*(?:INR|Rs\.?|₹)", text) else []
        total_quote = "total" if totals else None
    distinct_totals = {parse_money(value) for value in totals}
    total = parse_money(totals[0]) if len(distinct_totals) == 1 else None
    if len(distinct_totals) > 1:
        warnings.append("AMBIGUOUS_TOTAL")
    subtotal_values = _money_after(r"(?:room\s+)?(?:sub\s*total|base\s+fare|fare\s+before\s+tax|taxable\s+value|basic\s+value|base)", text)
    tax_values = _money_after(r"(?<!incl\. )(?<!incl )(?<!including )(?<!with )(?<!total )(?<!and )(?<!before )(?<!\+)(?:gst\s+charged|gst|tax)", text)
    subtotal = parse_money(subtotal_values[0]) if subtotal_values else None
    tax = parse_money(tax_values[0]) if tax_values else None
    gstin, gstin_quote = _first([r"(?<![A-Za-z])(?:GSTIN|GST\s+No\.?|tax\s+identifier|GST)\s*:?\s*([A-Z0-9][A-Z0-9-]{9,19})\b"], text)
    city, _ = _first([rf"(?:city|place|loc|station/city)\s*:?\s*({CITIES})\b", rf"\|\s*({CITIES})\s*$", rf"in ({CITIES})\b"], text)
    if city is None:
        city, _ = _first([rf"\b({CITIES})\b"], lines[1] if len(lines) > 1 else "")
    bill_time, _ = _first([r"(?<![A-Za-z])(?:time|start|at|date/time\s*:\s*\S+)\s*:?\s*((?:[01]?\d|2[0-3]):[0-5]\d)", r"\b((?:[01]?\d|2[0-3]):[0-5]\d)\b"], text)
    customer, _ = _first([r"(?<![A-Za-z])(?:customer|cust|m/s)\s*:\s*([^\n|,.]+)", r"(?<![A-Za-z])billed\s+to\s*:?\s*([^\n|,.]+)", r"(?<![A-Za-z])name(?:\(s\))?\s+([A-Z][^\n|,.]+)$"], text)
    payment, _ = _first([r"(?<![A-Za-z])(?:payment(?:\s+method)?|mode\s+of\s+payment|pmt|paid\s+by|settled\s+by|paid)\s*:?\s*(CARD|CASH|UPI|COMPANY)\b"], text)

    category = _category(text, category_hint)
    stayed = re.search(rf"([A-Z][A-Za-z'-]+(?: [A-Z][A-Za-z'-]+)*)\s+stayed\s+from\s+{DATE}\s+(?:until|to)\s+{DATE}", text)
    travelling = re.search(r"([A-Z][A-Za-z'-]+(?: [A-Z][A-Za-z'-]+)*)\s+travell?ing\s+([A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)*)\s+to\s+([A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)*)\s+on\b", text)
    if customer is None:
        customer = stayed.group(1) if stayed else (travelling.group(1) if travelling else None)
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
        ride_id, _ = _first([r"(?<![A-Za-z])(?:ride\s*id|trip\s*id|cab\s*ref)\s*:?\s*([A-Z0-9-]{4,})", r"ride\s+id\s+([A-Z0-9-]{4,})"], text)
        pickup, _ = _first([r"route\s*:\s*(.+?)\s*->", r"\bFROM\s+(.+?)\s+TO\b", r"(?<![A-Za-z])pick-?up(?!\s*city)(?:\s+point)?\s*:?\s*([^\n(|]+)", r"\bfrom\s+(.+?)\s+to\s"], text)
        drop, _ = _first([r"->\s*([^\n|]+)", r"\bFROM\s+.+?\s+TO\s+([^.\n|]+)", r"(?<![A-Za-z])drop(?!\s*city)(?:-?off)?(?:\s+point)?\s*:?\s*([^\n(|]+)", r"\bfrom\s+.+?\s+to\s+([^.\n]+)"], text)
        rider, _ = _first([r"(?<![A-Za-z])(?:rider|passenger)\s*:?\s*([^\n|,.]+)"], text)
        start, _ = _first([r"(?<![A-Za-z])(?:start|trip\s+start)\s*:?\s*((?:[01]?\d|2[0-3]):[0-5]\d)", r"date/time\s*:\s*\S+\s+((?:[01]?\d|2[0-3]):[0-5]\d)"], text)
        provider = "LOCAL" if re.search(r"(?i)(?:type|operator)\s*:?\s*LOCAL", text) or (not re.search(r"(?i)(?:type|operator)\s*:?\s*APP", text) and "LOCAL" in text.upper().replace("LOCAL/APP", "")) else "APP"
        details = CabDetails(
            provider_type=provider, ride_id=ride_id, pickup=pickup.strip() if pickup else None, drop=drop.strip() if drop else None,
            rider_name=rider, ride_time=_time(start or bill_time),
        )
    elif category == Category.HOTEL:
        guest_value, _ = _first([r"(?<![A-Za-z])(?:registered\s+guest(?:\(s\))?|guest\s+name|guest\s+list|guest)\s*:?\s*([^\n|]+)"], text)
        stay = re.search(rf"(?i)stay\s+{DATE}\s+to\s+{DATE}", text)
        ci, _ = _date_after(r"check-?\s*in|arrival", text)
        co, _ = _date_after(r"check-?\s*out|departure", text)
        if stay:
            ci, co = ci or stay.group(1), co or stay.group(2)
        if stayed:
            ci, co = ci or stayed.group(2), co or stayed.group(3)
            guest_value = guest_value or stayed.group(1)
        room_values = _money_after(r"(?:room\s+total\s+incl\.?\s+tax|room\s+and\s+tax|room\s+charges\s+incl\.?\s+gst|room\s+rent\s+with\s+gst(?:\s*\(Rs\.?\))?)", text)
        personal_values = _money_after(r"(?:personal\s+charges|extras\s*\(personal\))", text)
        details = HotelDetails(
            guest_names=_names(guest_value), booking_reference=booking, check_in=parse_date(ci or ""), check_out=parse_date(co or ""),
            room_total_incl_tax=parse_money(room_values[0]) if room_values else total, personal_charges=parse_money(personal_values[0]) if personal_values else Decimal("0.00"),
        )
    elif category == Category.TRAIN:
        passengers, _ = _first([r"(?<![A-Za-z])(?:passenger|name\(s\)|traveller\(s\))\s*:?\s*([^\n|]+)"], text)
        travel_class, _ = _first([r"(?<![A-Za-z])(?:class|travel\s+class|class\s+of\s+travel)\s*:?\s*(2S|SL|CC|3E|3A|2A|EC|1A)\b"], text)
        journey, _ = _date_after(r"journey|travel\s+date|date\s+of\s+travel", text)
        origin, _ = _first([r"(?<![A-Za-z])route\s*:\s*(.+?)\s+to\s+", r"^(\S[^\n|>-]*?)\s*(?:->|>)\s*", r"(?<![A-Za-z])from\s*:?\s*(\w+)"], text)
        destination, _ = _first([r"(?<![A-Za-z])route\s*:\s*.+?\s+to\s+([^\n|]+)", r"(?:->|>)\s*([^\n|]+)", r"(?<![A-Za-z])to\s*:?\s*(\w+)\s*$"], text)
        if travelling:
            passengers = passengers or travelling.group(1)
            origin, destination = origin or travelling.group(2), destination or travelling.group(3)
        status, _ = _first([r"(?<![A-Za-z])(?:status|booking\s+status|ticket\s+status)\s*:?\s*(CONFIRMED|CANCELLED|WAITLISTED)\b"], text)
        refund_values = _money_after(r"(?:refund(?:ed)?(?:\s+amount)?|amount\s+refunded)", text)
        details = TrainDetails(
            passenger_names=_names(passengers), booking_reference=booking, origin=origin.strip() if origin else None, destination=destination.strip() if destination else None,
            journey_date=parse_date(journey or date_value or ""), travel_class=travel_class, booking_status=status,
            refunded_amount=parse_money(refund_values[0]) if refund_values else None,
        )

    evidence: dict[str, FieldEvidence] = {}
    for field, quote in (("invoice_number", invoice_quote), ("bill_date", date_quote), ("total_amount", total_quote), ("gstin", gstin_quote)):
        if quote:
            evidence[field] = FieldEvidence(page=1, quote=quote)
    return BillExtraction(
        vendor_name=_vendor(lines), invoice_number=invoice, bill_date=bill_date, bill_time=_time(bill_time), category=category, bill_city=city,
        customer_name=customer.strip() if customer and not NOT_SHOWN.match(customer.strip()) else None, gstin=gstin, currency="INR", subtotal=subtotal, tax_amount=tax,
        total_amount=total, payment_method=payment.upper() if payment else None,
        line_items=[LineItem(description=category.value.title(), amount=subtotal)] if category and subtotal is not None else [],
        category_details=details, field_evidence=evidence, warnings=warnings,
    )
