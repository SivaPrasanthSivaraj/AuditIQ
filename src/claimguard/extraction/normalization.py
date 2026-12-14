"""Strict parsing helpers shared by extraction and policy handlers."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def parse_money(value: str) -> Decimal | None:
    cleaned = re.sub(r"(?i)\b(?:INR|Rs\.?|Rupees?)\b", "", value).replace("₹", "").replace(",", "").strip()
    match = re.search(r"-?\d+(?:\.\d{1,2})?", cleaned)
    if not match:
        return None
    try:
        return Decimal(match.group()).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def parse_date(value: str) -> date | None:
    candidate = value.strip().replace(",", "")
    candidate = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", candidate, flags=re.IGNORECASE).replace(".", "/") if re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{2,4}", candidate) else candidate
    for pattern in (
        "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d/%m/%y", "%d-%m-%y", "%B %d %Y", "%b %d %Y", "%d %b. %Y", "%b. %d %Y",
    ):
        try:
            return datetime.strptime(candidate, pattern).date()
        except ValueError:
            continue
    return None


def valid_gstin(value: str) -> bool:
    return bool(GSTIN_PATTERN.fullmatch(value.strip().upper()))


def normalized_token(value: str | None) -> str:
    if value is None:
        return ""
    return re.sub(r"[^A-Z0-9]", "", value.upper())

