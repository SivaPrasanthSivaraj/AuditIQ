"""Regression tests for extractor bugs found by reading DEV errors (see docs/evaluation.md)."""

from decimal import Decimal

from claimguard.contracts import Category
from claimguard.extraction.text import extract_text_bill

HOTEL_PROSE = (
    "Cedar Residency 043\nFolio (reference HO392-D98481): Avi Manda stayed from 2026-07-15 until 2026-07-16. Booking HT-605481. "
    "Billed to Avi Manda, issued July 15, 2026. Room charge including tax: INR 4,000.00.\n"
    "Amount charged: INR 4,000.00 (base INR 3,809.52, GST INR 190.48). Settled by UPI.\n"
)


def test_tax_label_ignores_room_including_tax_and_before_tax() -> None:
    bill = extract_text_bill(HOTEL_PROSE, Category.HOTEL)
    assert bill.tax_amount == Decimal("190.48") and bill.subtotal == Decimal("3809.52") and "ARITHMETIC_MISMATCH" not in bill.warnings
    cab = extract_text_bill("RIDE RECEIPT\nInvoice: CA226-D22185\nDate/time: 2026-04-26 19:56\nFare before tax INR 406.66\nTax INR 20.33\nPaid Amount INR 426.99\n", Category.CAB)
    assert cab.tax_amount == Decimal("20.33") and cab.subtotal == Decimal("406.66")
    pos = extract_text_bill("URBAN LODGE 040\nROOM+TAX 18,305.55\nBASE 17,433.86\nTAX 871.69\nTOTAL DUE 18,305.55 INR\n", Category.HOTEL)
    assert pos.tax_amount == Decimal("871.69")


def test_prose_hotel_guest_and_stay_dates_and_customer_stop_at_punctuation() -> None:
    bill = extract_text_bill(HOTEL_PROSE, Category.HOTEL)
    assert bill.customer_name == "Avi Manda"
    assert bill.category_details.guest_names == ["Avi Manda"]
    assert str(bill.category_details.check_in) == "2026-07-15" and str(bill.category_details.check_out) == "2026-07-16"


def test_prose_train_passenger_and_route() -> None:
    text = (
        "Urban Travel Desk 020\nTicket (reference TR469-D96050) (booking TR-659736): Reyansh Doctor travelling Chennai to Coimbatore on 2026-11-20 in class CC. "
        "Booking status: CONFIRMED.\nAmount charged: INR 884.40 (base INR 842.29, GST INR 42.11). Settled by CARD.\n"
    )
    bill = extract_text_bill(text, Category.TRAIN)
    assert bill.customer_name == "Reyansh Doctor"
    assert bill.category_details.passenger_names == ["Reyansh Doctor"]
    assert (bill.category_details.origin, bill.category_details.destination) == ("Chennai", "Coimbatore")


def test_anonymous_prose_food_bill_has_no_customer() -> None:
    text = "Cedar Bistro 063\nBill (reference FO062-D41506): the customer dined with us on September 27, 2026 at 21:12 in Bengaluru. Meal: DINNER.\nAmount charged: INR 322.78 (base INR 307.41, GST INR 15.37). Settled by CARD.\n"
    assert extract_text_bill(text, Category.FOOD).customer_name is None


def test_cab_prose_rider_and_drop_stop_at_sentence_end() -> None:
    text = "Trip (ref RID-136923): ride in Bengaluru on 2026-05-02. Rider Edhitha Dhar. Ride id RID-136923. FROM Airport TO Hotel. Operator type: APP.\nAmount charged: INR 250.00 (base INR 238.10, GST INR 11.90).\n"
    bill = extract_text_bill(text, Category.CAB)
    assert bill.category_details.rider_name == "Edhitha Dhar" and bill.category_details.drop == "Hotel"
