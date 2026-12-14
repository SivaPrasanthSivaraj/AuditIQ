"""Check that a value an LLM returned is really present in the bill text.

Used in two places: the LLM extractor (a field the model reports but the text does not
contain is set to null with an ``UNGROUNDED_<FIELD>`` warning) and the LLM bill writer
(every visible fact must appear in the generated text). Matching is deliberately
format-tolerant: amounts with or without separators and ``Rs.``/``INR``/``/-``, dates in
ISO, ``DD/MM/YYYY``, ``DD-MM-YY``, ``13 Oct 2026``, ``October 13, 2026`` and so on.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

MONTH_FULL = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
MONTH_ABBR = tuple(name[:3] for name in MONTH_FULL)
TITLES = {"mr", "mrs", "ms", "mx", "dr", "miss", "shri", "smt"}
_ORDINAL = re.compile(r"(?<=\d)(?:st|nd|rd|th)\b", re.IGNORECASE)
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")
_SPACES = re.compile(r"\s+")


def alnum(value: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def prepare(text: str) -> str:
    """Lower-case text with ordinals and thousands separators removed and spaces collapsed."""

    cleaned = _THOUSANDS.sub("", _ORDINAL.sub("", text.lower()))
    return _SPACES.sub(" ", cleaned)


def contains_token(text: str, value: str | None) -> bool:
    """True when the alphanumeric content of ``value`` occurs in ``text`` (case/punctuation blind)."""

    needle = alnum(value)
    return bool(needle) and needle in alnum(text)


def contains_name(text: str, value: str | None) -> bool:
    """Names may lose titles (``Dr.``) or reorder punctuation, but every word must appear in order."""

    words = [w for w in re.split(r"[^A-Za-z0-9]+", value or "") if w and w.lower() not in TITLES]
    if not words:
        return False
    return all(word.lower() in text.lower() for word in words)


def _to_decimal(value: object) -> Decimal | None:
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def amount_forms(value: object) -> set[str]:
    number = _to_decimal(value)
    if number is None:
        return set()
    forms = {f"{number:.2f}"}
    if number == number.to_integral_value():
        forms.add(str(int(number)))
    stripped = f"{number:.2f}".rstrip("0")
    forms.add(stripped.rstrip(".") if stripped.endswith(".") else stripped)
    return {form for form in forms if form}


def amount_in_text(text: str, value: object) -> bool:
    haystack = prepare(text)
    for form in amount_forms(value):
        if re.search(rf"(?<![\d.]){re.escape(form)}(?!\d|\.\d)", haystack):
            return True
    return False


def date_forms(day: date) -> set[str]:
    months = {str(day.month), f"{day.month:02d}"}
    days = {str(day.day), f"{day.day:02d}"}
    years = {str(day.year), f"{day.year % 100:02d}"}
    named = {MONTH_FULL[day.month - 1], MONTH_ABBR[day.month - 1], MONTH_ABBR[day.month - 1] + "."}
    forms = {day.isoformat()}
    for d in days:
        for y in years:
            for sep in ("/", "-", "."):
                for m in months:
                    forms.add(f"{d}{sep}{m}{sep}{y}")
            for m in named:
                for sep in (" ", "-", ", ", " of "):
                    forms.add(f"{d}{sep}{m}{sep}{y}")
                    forms.add(f"{d}{sep}{m},{sep}{y}")
                    forms.add(f"{m} {d}, {y}")
                    forms.add(f"{m} {d} {y}")
    return {form.lower() for form in forms}


def date_in_text(text: str, day: date) -> bool:
    haystack = prepare(text)
    return any(re.search(rf"(?<![\d]){re.escape(form)}(?![\d])", haystack) for form in date_forms(day))


def time_in_text(text: str, value: str | None) -> bool:
    if not value:
        return False
    hours, minutes = value.split(":")[:2]
    return bool(re.search(rf"(?<!\d)0?{int(hours)}[:.]{minutes}(?!\d)", text))
