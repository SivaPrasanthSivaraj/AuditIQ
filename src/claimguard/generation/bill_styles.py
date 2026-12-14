"""Deterministic bill-text renderers for evaluation set v2.

Each renderer turns the *visible facts* of a claim (a dict; ``None`` means "not
shown on the bill") into free-form text. Styles are split into two disjoint
families so that TEST layouts are never seen while tuning on DEV:

* DEV styles:  ``tpl_a`` and ``tpl_b`` (the original Jinja templates, rendered
  elsewhere) plus ``dev_pos``, ``dev_invoice``, ``dev_narrative``.
* TEST styles: ``thermal_ocr``, ``email_confirmation``, ``handwritten``,
  ``regional_dmy``.

All renderers are pure functions of ``(facts, rng)``; the rng is derived from the
claim id so regeneration is byte-identical. An LLM writer (``bill_writer``) can
replace these per claim when an API key is available; these renderers are also its
fallback.
"""

from __future__ import annotations

import hashlib
import random
from datetime import date
from decimal import Decimal

DEV_STYLES = ("tpl_a", "tpl_b", "dev_pos", "dev_invoice", "dev_narrative")
TEST_STYLES = ("thermal_ocr", "email_confirmation", "handwritten", "regional_dmy")

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _d(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _money(value: str | None, *, comma: bool = True) -> str | None:
    if value in (None, ""):
        return None
    number = Decimal(str(value))
    return f"{number:,.2f}" if comma else f"{number:.2f}"


def fmt_date(value: str | None, style: str) -> str | None:
    day = _d(value)
    if day is None:
        return None
    if style == "dmy":
        return day.strftime("%d/%m/%Y")
    if style == "dmy_short":
        return day.strftime("%d/%m/%y")
    if style == "dmy_dash":
        return day.strftime("%d-%m-%Y")
    if style == "mon":
        return day.strftime("%d-%b-%Y")
    if style == "long":
        return f"{day.day} {MONTHS[day.month - 1]} {day.year}"
    if style == "long_us":
        return f"{MONTHS[day.month - 1]} {day.day}, {day.year}"
    return day.isoformat()


class Facts:
    """Flat accessor over the nested visible-facts dict."""

    def __init__(self, visible: dict):
        self.v = visible
        self.d = visible.get("category_details") or {}
        self.category = visible["category"]

    def get(self, key: str):
        return self.v.get(key)

    def detail(self, key: str):
        return self.d.get(key)

    @property
    def guests(self) -> str | None:
        names = self.d.get("guest_names") or []
        return ", ".join(names) if names else None

    @property
    def passengers(self) -> str | None:
        names = self.d.get("passenger_names") or []
        return " / ".join(names) if names else None


def _line(parts: list[str | None]) -> str | None:
    return " ".join(part for part in parts if part)


def _present(lines: list[str | None]) -> list[str]:
    return [line for line in lines if line]


def _boiler(facts: Facts) -> str | None:
    return facts.get("boilerplate") or None


# ---------------------------------------------------------------- DEV styles


def dev_pos(facts: Facts, rng: random.Random) -> str:
    v = facts
    lines: list[str | None] = ["SYNTHETIC - NOT VALID FOR REIMBURSEMENT", (v.get("vendor_name") or "").upper()]
    when = " ".join(part for part in (fmt_date(v.get("bill_date"), "mon"), v.get("bill_time")) if part)
    lines.append(f"INV# {v.get('invoice_number')}  {when}" if v.get("invoice_number") else when or None)
    if v.get("bill_city"):
        lines.append(f"LOC {v.get('bill_city')}")
    if v.category == "FOOD":
        lines.append(f"ITEM {v.detail('meal_type') or 'MEAL'}")
    elif v.category == "CAB":
        lines += [f"RIDE {v.detail('ride_id')}" if v.detail("ride_id") else None,
                  f"FROM {v.detail('pickup')} TO {v.detail('drop')}" if v.detail("pickup") else None,
                  f"START {v.detail('ride_time')}" if v.detail("ride_time") else None,
                  f"TYPE {v.detail('provider_type')}", f"RIDER {v.detail('rider_name')}" if v.detail("rider_name") else None]
    elif v.category == "HOTEL":
        lines += [f"GUEST {v.guests}" if v.guests else None, f"BOOKING {v.detail('booking_reference')}" if v.detail("booking_reference") else None,
                  f"IN {v.detail('check_in')} OUT {v.detail('check_out')}" if v.detail("check_in") or v.detail("check_out") else None,
                  f"ROOM+TAX {_money(v.detail('room_total_incl_tax'))}" if v.detail("room_total_incl_tax") else None,
                  f"PERSONAL {_money(v.detail('personal_charges'))}" if v.detail("personal_charges") not in (None, "0.00") else None]
    else:
        lines += [f"PAX {v.passengers}" if v.passengers else None, f"REF {v.detail('booking_reference')}" if v.detail("booking_reference") else None,
                  f"{v.detail('origin')} > {v.detail('destination')}" if v.detail("origin") else None,
                  f"TRAVEL {v.detail('journey_date')}" if v.detail("journey_date") else None,
                  f"CLASS {v.detail('travel_class')}" if v.detail("travel_class") else None,
                  f"STATUS {v.detail('booking_status')}" if v.detail("booking_status") else None,
                  f"REFUND {_money(v.detail('refunded_amount'))}" if v.detail("refunded_amount") not in (None, "0.00") else None]
    if v.get("customer_name"):
        lines.append(f"NAME {v.get('customer_name')}")
    lines += [f"BASE {_money(v.get('subtotal'))}" if v.get("subtotal") else None, f"TAX {_money(v.get('tax_amount'))}" if v.get("tax_amount") else None,
              f"TOTAL DUE {_money(v.get('total_amount'))} INR" if v.get("total_amount") else None,
              f"GST {v.get('gstin')}" if v.get("gstin") else None, f"PAID {v.get('payment_method')}" if v.get("payment_method") else None, _boiler(v)]
    return "\n".join(_present(lines)) + "\n"


def dev_invoice(facts: Facts, rng: random.Random) -> str:
    v = facts
    rows: list[tuple[str, str | None]] = [
        ("Bill No", v.get("invoice_number")), ("Bill Date", fmt_date(v.get("bill_date"), "long")), ("Time", v.get("bill_time")), ("Place", v.get("bill_city")),
        ("Billed to", v.get("customer_name")),
    ]
    if v.category == "FOOD":
        rows.append(("Meal", v.detail("meal_type")))
    elif v.category == "CAB":
        rows += [("Trip ID", v.detail("ride_id")), ("Pick-up", v.detail("pickup")), ("Drop-off", v.detail("drop")), ("Trip start", v.detail("ride_time")),
                 ("Operator type", v.detail("provider_type")), ("Passenger", v.detail("rider_name"))]
    elif v.category == "HOTEL":
        rows += [("Reservation", v.detail("booking_reference")), ("Guest name", v.guests), ("Arrival", v.detail("check_in")), ("Departure", v.detail("check_out")),
                 ("Room charges incl. GST", _money(v.detail("room_total_incl_tax"))),
                 ("Extras (personal)", _money(v.detail("personal_charges")) if v.detail("personal_charges") not in (None, "0.00") else None)]
    else:
        rows += [("PNR", v.detail("booking_reference")), ("Traveller(s)", v.passengers), ("From", v.detail("origin")), ("To", v.detail("destination")),
                 ("Date of travel", v.detail("journey_date")), ("Class of travel", v.detail("travel_class")), ("Ticket status", v.detail("booking_status")),
                 ("Amount refunded", _money(v.detail("refunded_amount")) if v.detail("refunded_amount") not in (None, "0.00") else None)]
    rows += [("Taxable value", _money(v.get("subtotal"))), ("GST charged", _money(v.get("tax_amount"))), ("Amount Payable", _money(v.get("total_amount"))),
             ("GSTIN", v.get("gstin")), ("Mode of payment", v.get("payment_method"))]
    out = ["SYNTHETIC - NOT VALID FOR REIMBURSEMENT", f"TAX INVOICE - {v.get('vendor_name')}", "=" * 36]
    out += [f"{label:<24}: {value}" for label, value in rows if value]
    if _boiler(v):
        out += ["", f"Remarks: {_boiler(v)}"]
    return "\n".join(out) + "\n"


def dev_narrative(facts: Facts, rng: random.Random) -> str:
    v = facts
    when = fmt_date(v.get("bill_date"), "long_us")
    head = f"SYNTHETIC - NOT VALID FOR REIMBURSEMENT\n{v.get('vendor_name')}"
    ref = f" (reference {v.get('invoice_number')})" if v.get("invoice_number") else ""
    total = v.get("total_amount")
    who = v.get("customer_name") or "the customer"
    if v.category == "FOOD":
        body = f"Bill{ref}: {who} dined with us on {when}" + (f" at {v.get('bill_time')}" if v.get("bill_time") else "") + f" in {v.get('bill_city')}. Meal: {v.detail('meal_type') or 'meal'}."
    elif v.category == "CAB":
        body = (f"Trip{ref}: ride in {v.get('bill_city')} on {when}" + (f", starting {v.detail('ride_time')}" if v.detail("ride_time") else "")
                + (f", from {v.detail('pickup')} to {v.detail('drop')}" if v.detail("pickup") else "") + f". Operator type: {v.detail('provider_type')}."
                + (f" Passenger: {v.detail('rider_name')}." if v.detail("rider_name") else "") + (f" Ride id {v.detail('ride_id')}." if v.detail("ride_id") else ""))
    elif v.category == "HOTEL":
        body = (f"Folio{ref}: {v.guests or who} stayed" + (f" from {v.detail('check_in')}" if v.detail("check_in") else "") + (f" until {v.detail('check_out')}" if v.detail("check_out") else "")
                + f". Booking {v.detail('booking_reference')}. Billed to {who}, issued {when}." + (f" Room charge including tax: INR {_money(v.detail('room_total_incl_tax'))}." if v.detail("room_total_incl_tax") else "")
                + (f" Personal charges of INR {_money(v.detail('personal_charges'))} are included." if v.detail("personal_charges") not in (None, "0.00") else ""))
    else:
        body = (f"Ticket{ref} (booking {v.detail('booking_reference')}): {v.passengers or who} travelling" + (f" {v.detail('origin')} to {v.detail('destination')}" if v.detail("origin") else "")
                + (f" on {v.detail('journey_date')}" if v.detail("journey_date") else "") + (f" in class {v.detail('travel_class')}" if v.detail("travel_class") else "")
                + (f". Booking status: {v.detail('booking_status')}" if v.detail("booking_status") else "")
                + (f". Refunded to the traveller: INR {_money(v.detail('refunded_amount'))}" if v.detail("refunded_amount") not in (None, "0.00") else "") + ".")
    money_bits = []
    if v.get("subtotal"):
        money_bits.append(f"base INR {_money(v.get('subtotal'))}")
    if v.get("tax_amount"):
        money_bits.append(f"GST INR {_money(v.get('tax_amount'))}")
    pay = "Settled by " + v.get("payment_method") + "." if v.get("payment_method") else ""
    paid = f"Amount charged: INR {_money(total)} ({', '.join(money_bits)}). {pay}" if total else (f"Charges: {', '.join(money_bits)}. {pay}" if money_bits else pay)
    tail = f"GSTIN {v.get('gstin')}." if v.get("gstin") else ""
    return "\n".join(_present([head, body, paid.strip(), tail, _boiler(v)])) + "\n"


# --------------------------------------------------------------- TEST styles


def _ocr(word: str, rng: random.Random) -> str:
    table = {"O": "0", "I": "1", "S": "5", "B": "8"}
    out = []
    for char in word:
        out.append(table[char] if char in table and rng.random() < 0.35 else char)
    noisy = "".join(out)
    if len(noisy) > 4 and rng.random() < 0.15:
        cut = rng.randint(2, len(noisy) - 2)
        noisy = noisy[:cut] + " " + noisy[cut:]
    return noisy


def thermal_ocr(facts: Facts, rng: random.Random) -> str:
    v = facts

    def label(text: str) -> str:
        return _ocr(text.upper(), rng)

    lines: list[str | None] = ["~~~ SYNTHETIC / NOT VALID FOR REIMBURSEMENT ~~~", f"** {(v.get('vendor_name') or '').upper()} **"]
    if v.get("bill_city"):
        lines.append(v.get("bill_city").upper())
    if v.get("gstin"):
        lines.append(f"{label('GSTIN')}: {v.get('gstin')}")
    lines.append("-" * 28)
    lines.append(f"{label('INV')} {label('NO')}. {v.get('invoice_number')}" if v.get("invoice_number") else None)
    stamp = " ".join(part for part in (fmt_date(v.get("bill_date"), "dmy"), v.get("bill_time")) if part)
    lines.append(f"{label('DT')} {stamp}" if stamp else None)
    if v.category == "FOOD":
        lines.append(f"1 x {(v.detail('meal_type') or 'MEAL')}")
    elif v.category == "CAB":
        lines += [f"{label('RIDE')} {v.detail('ride_id')}" if v.detail("ride_id") else None, f"{label('FROM')}: {v.detail('pickup')}" if v.detail("pickup") else None,
                  f"{label('TO')}: {v.detail('drop')}" if v.detail("drop") else None, f"{label('START')} {v.detail('ride_time')}" if v.detail("ride_time") else None,
                  f"{label('MODE')}: {v.detail('provider_type')}", f"{label('RIDER')}: {v.detail('rider_name')}" if v.detail("rider_name") else None]
    elif v.category == "HOTEL":
        lines += [f"{label('GUEST')}: {v.guests}" if v.guests else None, f"{label('BKG')} {v.detail('booking_reference')}" if v.detail("booking_reference") else None,
                  f"{label('CHECK IN')} {fmt_date(v.detail('check_in'), 'dmy')}" if v.detail("check_in") else None,
                  f"{label('CHECK OUT')} {fmt_date(v.detail('check_out'), 'dmy')}" if v.detail("check_out") else None,
                  f"{label('ROOM INCL TAX')} {_money(v.detail('room_total_incl_tax'))}" if v.detail("room_total_incl_tax") else None,
                  f"{label('MINIBAR/PERSONAL')} {_money(v.detail('personal_charges'))}" if v.detail("personal_charges") not in (None, "0.00") else None]
    else:
        lines += [f"{label('PAX')}: {v.passengers}" if v.passengers else None, f"{label('PNR')} {v.detail('booking_reference')}" if v.detail("booking_reference") else None,
                  f"{v.detail('origin')} -> {v.detail('destination')}" if v.detail("origin") else None,
                  f"{label('JOURNEY')} {fmt_date(v.detail('journey_date'), 'dmy')}" if v.detail("journey_date") else None,
                  f"{label('CLS')} {v.detail('travel_class')}" if v.detail("travel_class") else None, f"{label('STATUS')} {v.detail('booking_status')}" if v.detail("booking_status") else None,
                  f"{label('REFUNDED')} {_money(v.detail('refunded_amount'))}" if v.detail("refunded_amount") not in (None, "0.00") else None]
    if v.get("customer_name"):
        lines.append(f"{label('CUST')}: {v.get('customer_name')}")
    lines.append("-" * 28)
    lines += [f"{label('SUB TOTAL')} {_money(v.get('subtotal'))}" if v.get("subtotal") else None, f"{label('GST')} {_money(v.get('tax_amount'))}" if v.get("tax_amount") else None,
              f"{label('TOTAL')} {_money(v.get('total_amount'))}" if v.get("total_amount") else None,
              f"{label('PAID BY')} {v.get('payment_method')}" if v.get("payment_method") else None, "THANK YOU VISIT AGAIN", _boiler(v)]
    return "\n".join(_present(lines)) + "\n"


def email_confirmation(facts: Facts, rng: random.Random) -> str:
    v = facts
    vendor = v.get("vendor_name")
    slug = "".join(ch for ch in (vendor or "service").lower() if ch.isalnum())[:16]
    noun = {"FOOD": "order", "CAB": "ride", "HOTEL": "stay", "TRAIN": "ticket"}[v.category]
    ref = v.get("invoice_number")
    out = [f"From: no-reply@{slug}.example", f"Subject: Your {noun} receipt" + (f" [{ref}]" if ref else ""), "X-Synthetic: NOT VALID FOR REIMBURSEMENT", "",
           f"Hello {v.get('customer_name') or 'there'},", ""]
    when = fmt_date(v.get("bill_date"), "long")
    if v.category == "FOOD":
        out.append(f"Thanks for dining at {vendor}, {v.get('bill_city') or 'our outlet'}, on {when}" + (f" at {v.get('bill_time')}" if v.get("bill_time") else "") + f". You had {str(v.detail('meal_type') or 'a meal').lower()}.")
    elif v.category == "CAB":
        out.append(f"Your ride with {vendor} in {v.get('bill_city')} on {when}" + (f" (pick-up at {v.detail('ride_time')})" if v.detail("ride_time") else "") + " is complete.")
        out += _present([f"Pick-up: {v.detail('pickup')}" if v.detail("pickup") else None, f"Drop: {v.detail('drop')}" if v.detail("drop") else None,
                         f"Driver partner type: {v.detail('provider_type')}", f"Rider: {v.detail('rider_name')}" if v.detail("rider_name") else None,
                         f"Ride ID: {v.detail('ride_id')}" if v.detail("ride_id") else None])
    elif v.category == "HOTEL":
        out.append(f"Your stay at {vendor}, {v.get('bill_city') or ''}, is confirmed and settled.".replace(", ,", ","))
        out += _present([f"Guest(s): {v.guests}" if v.guests else None, f"Reservation number: {v.detail('booking_reference')}" if v.detail("booking_reference") else None,
                         f"Arrival: {fmt_date(v.detail('check_in'), 'long')}" if v.detail("check_in") else None,
                         f"Departure: {fmt_date(v.detail('check_out'), 'long')}" if v.detail("check_out") else None,
                         f"Room charges (taxes included): Rs. {_money(v.detail('room_total_incl_tax'))}" if v.detail("room_total_incl_tax") else None,
                         f"Incidentals charged to the guest personally: Rs. {_money(v.detail('personal_charges'))}" if v.detail("personal_charges") not in (None, "0.00") else None])
    else:
        out.append(f"Your e-ticket with {vendor} is below.")
        out += _present([f"Passenger(s): {v.passengers}" if v.passengers else None, f"PNR: {v.detail('booking_reference')}" if v.detail("booking_reference") else None,
                         f"Route: {v.detail('origin')} to {v.detail('destination')}" if v.detail("origin") else None,
                         f"Date of journey: {fmt_date(v.detail('journey_date'), 'long')}" if v.detail("journey_date") else None,
                         f"Class: {v.detail('travel_class')}" if v.detail("travel_class") else None, f"Booking status: {v.detail('booking_status')}" if v.detail("booking_status") else None,
                         f"Refund processed: Rs. {_money(v.detail('refunded_amount'))}" if v.detail("refunded_amount") not in (None, "0.00") else None])
    out.append("")
    if v.category in {"HOTEL", "TRAIN"}:
        out.append(f"Receipt date: {when}")
    if v.get("subtotal") and v.get("tax_amount"):
        out.append(f"Fare/charges Rs. {_money(v.get('subtotal'))} plus GST Rs. {_money(v.get('tax_amount'))}.")
    elif v.get("subtotal"):
        out.append(f"Base charges Rs. {_money(v.get('subtotal'))}.")
    elif v.get("tax_amount"):
        out.append(f"GST Rs. {_money(v.get('tax_amount'))}.")
    if v.get("total_amount"):
        out.append(f"Total charged: Rs. {_money(v.get('total_amount'))} (all taxes included)" + (f", paid via {v.get('payment_method')}." if v.get("payment_method") else "."))
    elif v.get("payment_method"):
        out.append(f"Paid via {v.get('payment_method')}.")
    if v.get("gstin"):
        out.append(f"Supplier GSTIN: {v.get('gstin')}")
    if _boiler(v):
        out += ["", _boiler(v)]
    out += ["", "Regards,", f"Team {vendor}"]
    return "\n".join(out) + "\n"


def _words(amount: str) -> str:
    ones = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    tens = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()

    def below_thousand(n: int) -> str:
        parts = []
        if n >= 100:
            parts.append(ones[n // 100] + " hundred")
            n %= 100
        if n >= 20:
            parts.append(tens[n // 10] + ("-" + ones[n % 10] if n % 10 else ""))
        elif n or not parts:
            parts.append(ones[n])
        return " ".join(parts)

    rupees = int(Decimal(amount))
    if rupees >= 1000:
        thousands, rest = divmod(rupees, 1000)
        return below_thousand(thousands) + " thousand" + (" " + below_thousand(rest) if rest else "")
    return below_thousand(rupees)


def handwritten(facts: Facts, rng: random.Random) -> str:
    v = facts
    short = fmt_date(v.get("bill_date"), "dmy_short")
    total = v.get("total_amount")
    out = ["[transcription of handwritten receipt - synthetic, not valid for reimbursement]", f"{v.get('vendor_name')}" + (f", {v.get('bill_city')}" if v.get("bill_city") else ""),
           f"Bill no. {v.get('invoice_number')}      Date {short}" if v.get("invoice_number") else f"Date {short}"]
    who = v.get("customer_name")
    desc = {"FOOD": str(v.detail("meal_type") or "food").lower(), "CAB": "cab fare", "HOTEL": "room rent", "TRAIN": "train ticket"}[v.category]
    if total:
        out.append(f"Received with thanks from {who or '________'} Rs. {_money(total, comma=False).rstrip('0').rstrip('.') if _money(total, comma=False).endswith('.00') else _money(total, comma=False)}/- "
                   f"(rupees {_words(total)} only) towards {desc}.")
    else:
        out.append(f"Received with thanks from {who or '________'} Rs. ______ towards {desc}.")
    if v.category == "CAB":
        out += _present([f"from {v.detail('pickup')} to {v.detail('drop')}" if v.detail("pickup") else None, f"started {v.detail('ride_time')}" if v.detail("ride_time") else None,
                         f"{str(v.detail('provider_type')).lower()} taxi", f"ride/receipt id {v.detail('ride_id')}" if v.detail("ride_id") else None,
                         f"passenger {v.detail('rider_name')}" if v.detail("rider_name") else None])
    elif v.category == "HOTEL":
        out += _present([f"guest: {v.guests}" if v.guests else None, f"in {fmt_date(v.detail('check_in'), 'dmy_short')} out {fmt_date(v.detail('check_out'), 'dmy_short')}" if v.detail("check_in") or v.detail("check_out") else None,
                         f"booking {v.detail('booking_reference')}" if v.detail("booking_reference") else None,
                         f"room (incl tax) Rs. {_money(v.detail('room_total_incl_tax'), comma=False)}" if v.detail("room_total_incl_tax") else None,
                         f"personal/extras Rs. {_money(v.detail('personal_charges'), comma=False)}" if v.detail("personal_charges") not in (None, "0.00") else None])
    elif v.category == "TRAIN":
        out += _present([f"passenger(s): {v.passengers}" if v.passengers else None, f"{v.detail('origin')} to {v.detail('destination')}" if v.detail("origin") else None,
                         f"journey {fmt_date(v.detail('journey_date'), 'dmy_short')}" if v.detail("journey_date") else None, f"class {v.detail('travel_class')}" if v.detail("travel_class") else None,
                         f"status {v.detail('booking_status')}" if v.detail("booking_status") else None, f"pnr {v.detail('booking_reference')}" if v.detail("booking_reference") else None,
                         f"refund given Rs. {_money(v.detail('refunded_amount'), comma=False)}" if v.detail("refunded_amount") not in (None, "0.00") else None])
    else:
        out += _present([f"time {v.get('bill_time')}" if v.get("bill_time") else None])
    if v.get("subtotal") and v.get("tax_amount"):
        out.append(f"(basic {_money(v.get('subtotal'), comma=False)} + gst {_money(v.get('tax_amount'), comma=False)})")
    out += _present([f"GST no. {v.get('gstin')}" if v.get("gstin") else None, f"paid by {str(v.get('payment_method')).lower()}" if v.get("payment_method") else None, "sd/- (signature)", _boiler(v)])
    return "\n".join(out) + "\n"


def regional_dmy(facts: Facts, rng: random.Random) -> str:
    v = facts
    rows: list[tuple[str, str | None]] = [
        ("Inv. No.", v.get("invoice_number")), ("Dt.", fmt_date(v.get("bill_date"), "dmy")), ("Time", v.get("bill_time")), ("Station/City", v.get("bill_city")), ("M/s", v.get("customer_name")),
    ]
    if v.category == "FOOD":
        rows.append(("Particulars", v.detail("meal_type")))
    elif v.category == "CAB":
        rows += [("Cab Ref", v.detail("ride_id")), ("Boarding point", v.detail("pickup")), ("Alighting point", v.detail("drop")), ("Boarding time", v.detail("ride_time")),
                 ("Cab category", v.detail("provider_type")), ("Name of passenger", v.detail("rider_name"))]
    elif v.category == "HOTEL":
        rows += [("Bkg. Ref.", v.detail("booking_reference")), ("Name of guest(s)", v.guests), ("Date of arrival", fmt_date(v.detail("check_in"), "dmy")),
                 ("Date of departure", fmt_date(v.detail("check_out"), "dmy")), ("Room rent with GST (Rs.)", _money(v.detail("room_total_incl_tax"))),
                 ("Personal expenses (Rs.)", _money(v.detail("personal_charges")) if v.detail("personal_charges") not in (None, "0.00") else None)]
    else:
        rows += [("PNR No.", v.detail("booking_reference")), ("Passenger name(s)", v.passengers), ("Boarding stn", v.detail("origin")), ("Destination stn", v.detail("destination")),
                 ("Date of journey", fmt_date(v.detail("journey_date"), "dmy")), ("Class", v.detail("travel_class")), ("Ticket status", v.detail("booking_status")),
                 ("Refund amt (Rs.)", _money(v.detail("refunded_amount")) if v.detail("refunded_amount") not in (None, "0.00") else None)]
    rows += [("Basic value (Rs.)", _money(v.get("subtotal"))), ("GST (Rs.)", _money(v.get("tax_amount"))), ("Bill value (Rs.)", _money(v.get("total_amount"))),
             ("GST No.", v.get("gstin")), ("Pmt", v.get("payment_method"))]
    out = [f"{(v.get('vendor_name') or '').upper()}", "(synthetic document - not valid for reimbursement)", "|" + "-" * 44 + "|"]
    out += [f"| {label:<24}| {value}" for label, value in rows if value]
    out.append("|" + "-" * 44 + "|")
    if _boiler(v):
        out.append(f"Note: {_boiler(v)}")
    return "\n".join(out) + "\n"


RENDERERS = {
    "dev_pos": dev_pos, "dev_invoice": dev_invoice, "dev_narrative": dev_narrative,
    "thermal_ocr": thermal_ocr, "email_confirmation": email_confirmation, "handwritten": handwritten, "regional_dmy": regional_dmy,
}


def render_style(style: str, visible: dict, seed_text: str) -> str:
    rng = random.Random(int.from_bytes(hashlib.sha256(seed_text.encode()).digest()[:8], "big"))
    return RENDERERS[style](Facts(visible), rng)


def assert_disjoint() -> None:
    if set(DEV_STYLES) & set(TEST_STYLES):
        raise AssertionError("DEV and TEST bill styles must be disjoint")

