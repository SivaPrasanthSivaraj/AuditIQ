"""Stable accepted-bill identity keys."""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal

from claimguard.extraction.normalization import normalized_token


def canonical_bill_key(vendor_name: str | None, invoice_number: str | None, bill_date: date | None, amount: Decimal | None) -> str | None:
    if not vendor_name or not invoice_number or bill_date is None or amount is None:
        return None
    material = "|".join((normalized_token(vendor_name), normalized_token(invoice_number), bill_date.isoformat(), f"{amount:.2f}"))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()

