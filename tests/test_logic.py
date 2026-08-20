import sys
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main


class DueDateTests(unittest.TestCase):
    def test_default_due_date_is_net_30(self):
        invoice_date = date(2026, 8, 15)
        self.assertEqual(main.default_due_date(invoice_date), date(2026, 9, 14))

    def test_blank_input_defaults_to_net_30(self):
        ok, result = main.parse_due_date("  ", date(2026, 8, 15))
        self.assertTrue(ok)
        self.assertEqual(result, "14/09/2026")

    def test_valid_explicit_date_passes_through(self):
        ok, result = main.parse_due_date("01/09/2026", date(2026, 8, 15))
        self.assertTrue(ok)
        self.assertEqual(result, "01/09/2026")

    def test_malformed_date_rejected(self):
        ok, error = main.parse_due_date("2026-09-01", date(2026, 8, 15))
        self.assertFalse(ok)
        self.assertIn("dd/mm/yyyy", error)


class InvoiceDisplayStatusTests(unittest.TestCase):
    def test_paid_overrides_everything(self):
        status = main.invoice_display_status("paid", "01/01/2020", date(2026, 8, 15))
        self.assertEqual(status, "Paid")

    def test_unpaid_past_due_date_is_overdue(self):
        status = main.invoice_display_status("unpaid", "01/08/2026", date(2026, 8, 15))
        self.assertEqual(status, "Overdue")

    def test_unpaid_future_due_date_is_unpaid(self):
        status = main.invoice_display_status("unpaid", "01/09/2026", date(2026, 8, 15))
        self.assertEqual(status, "Unpaid")

    def test_no_due_date_never_overdue(self):
        status = main.invoice_display_status("unpaid", "", date(2026, 8, 15))
        self.assertEqual(status, "Unpaid")


class InvoiceHasTimeTests(unittest.TestCase):
    def test_legacy_date_only_record_has_no_time(self):
        self.assertFalse(main.invoice_has_time({"date": "15/08/2026"}))

    def test_record_with_time_is_detected(self):
        self.assertTrue(main.invoice_has_time({"date": "15/08/2026 03:49"}))


class CentsTests(unittest.TestCase):
    def test_rounds_half_up(self):
        self.assertEqual(main.cents(Decimal("1.005")), Decimal("1.01"))

    def test_exact_value_unchanged(self):
        self.assertEqual(main.cents(Decimal("19.90")), Decimal("19.90"))


class ComputeLineTotalTests(unittest.TestCase):
    def test_multiplies_and_rounds(self):
        total = main.compute_line_total(Decimal("2.5"), Decimal("19.99"))
        self.assertEqual(total, Decimal("49.98"))


class ComputeTotalsTests(unittest.TestCase):
    def test_empty_items(self):
        subtotal, tax, total = main.compute_totals([], Decimal("0.10"))
        self.assertEqual((subtotal, tax, total), (Decimal("0"), Decimal("0.00"), Decimal("0.00")))

    def test_sums_and_applies_tax(self):
        items = [
            ["A", Decimal("1"), Decimal("100.00"), Decimal("100.00")],
            ["B", Decimal("2"), Decimal("25.00"), Decimal("50.00")],
        ]
        subtotal, tax, total = main.compute_totals(items, Decimal("0.10"))
        self.assertEqual(subtotal, Decimal("150.00"))
        self.assertEqual(tax, Decimal("15.00"))
        self.assertEqual(total, Decimal("165.00"))


class ParseDiscountTests(unittest.TestCase):
    def test_blank_means_no_discount(self):
        ok, value = main.parse_discount("  ")
        self.assertTrue(ok)
        self.assertEqual(value, Decimal("0"))

    def test_valid_number(self):
        ok, value = main.parse_discount("15")
        self.assertTrue(ok)
        self.assertEqual(value, Decimal("15"))

    def test_negative_rejected(self):
        ok, error = main.parse_discount("-5")
        self.assertFalse(ok)
        self.assertIn("negative", error)

    def test_non_numeric_rejected(self):
        ok, error = main.parse_discount("abc")
        self.assertFalse(ok)
        self.assertIn("number", error)


class ComputeDiscountAmountTests(unittest.TestCase):
    def test_percent_discount(self):
        amount = main.compute_discount_amount(Decimal("200.00"), Decimal("10"), "%")
        self.assertEqual(amount, Decimal("20.00"))

    def test_fixed_discount(self):
        amount = main.compute_discount_amount(Decimal("200.00"), Decimal("30"), "$")
        self.assertEqual(amount, Decimal("30.00"))

    def test_zero_discount(self):
        amount = main.compute_discount_amount(Decimal("200.00"), Decimal("0"), "%")
        self.assertEqual(amount, Decimal("0.00"))

    def test_fixed_discount_clamped_to_subtotal(self):
        amount = main.compute_discount_amount(Decimal("50.00"), Decimal("500"), "$")
        self.assertEqual(amount, Decimal("50.00"))

    def test_percent_over_100_clamped_to_subtotal(self):
        amount = main.compute_discount_amount(Decimal("50.00"), Decimal("150"), "%")
        self.assertEqual(amount, Decimal("50.00"))


class ComputeTotalsWithDiscountTests(unittest.TestCase):
    def test_no_discount_matches_compute_totals(self):
        items = [["A", Decimal("1"), Decimal("100.00"), Decimal("100.00")]]
        subtotal, discount_amount, discounted_subtotal, tax, total = main.compute_totals_with_discount(
            items, Decimal("0.10"), Decimal("0"), "%"
        )
        self.assertEqual(subtotal, Decimal("100.00"))
        self.assertEqual(discount_amount, Decimal("0.00"))
        self.assertEqual(discounted_subtotal, Decimal("100.00"))
        self.assertEqual(tax, Decimal("10.00"))
        self.assertEqual(total, Decimal("110.00"))

    def test_percent_discount_applied_before_tax(self):
        items = [["A", Decimal("1"), Decimal("200.00"), Decimal("200.00")]]
        subtotal, discount_amount, discounted_subtotal, tax, total = main.compute_totals_with_discount(
            items, Decimal("0.10"), Decimal("10"), "%"
        )
        self.assertEqual(subtotal, Decimal("200.00"))
        self.assertEqual(discount_amount, Decimal("20.00"))
        self.assertEqual(discounted_subtotal, Decimal("180.00"))
        self.assertEqual(tax, Decimal("18.00"))
        self.assertEqual(total, Decimal("198.00"))

    def test_fixed_discount_applied_before_tax(self):
        items = [["A", Decimal("1"), Decimal("200.00"), Decimal("200.00")]]
        subtotal, discount_amount, discounted_subtotal, tax, total = main.compute_totals_with_discount(
            items, Decimal("0.10"), Decimal("50"), "$"
        )
        self.assertEqual(discounted_subtotal, Decimal("150.00"))
        self.assertEqual(tax, Decimal("15.00"))
        self.assertEqual(total, Decimal("165.00"))


class ValidateLineItemTests(unittest.TestCase):
    def test_valid_input(self):
        ok, result = main.validate_line_item("  Widget  ", "3", "9.99")
        self.assertTrue(ok)
        description, qty, price = result
        self.assertEqual(description, "Widget")
        self.assertEqual(qty, Decimal("3"))
        self.assertEqual(price, Decimal("9.99"))

    def test_empty_description(self):
        ok, error = main.validate_line_item("   ", "1", "9.99")
        self.assertFalse(ok)
        self.assertIn("Description", error)

    def test_non_numeric_quantity(self):
        ok, error = main.validate_line_item("Widget", "abc", "9.99")
        self.assertFalse(ok)
        self.assertIn("numbers", error)

    def test_zero_quantity_rejected(self):
        ok, error = main.validate_line_item("Widget", "0", "9.99")
        self.assertFalse(ok)
        self.assertIn("Quantity", error)

    def test_negative_price_rejected(self):
        ok, error = main.validate_line_item("Widget", "1", "-5")
        self.assertFalse(ok)
        self.assertIn("Price", error)


class InvoiceNumberingTests(unittest.TestCase):
    def test_starts_at_1000_when_empty(self):
        self.assertEqual(main.next_invoice_number([]), 1000)

    def test_increments_from_max(self):
        history = [{"number": 1000}, {"number": 1005}, {"number": 1002}]
        self.assertEqual(main.next_invoice_number(history), 1006)


class InvoiceHistoryPersistenceTests(unittest.TestCase):
    """Covers main.py's load_invoice_history/save_invoice_history wrappers,
    which just delegate to db.py — see tests/test_db.py for the storage
    layer itself."""

    def setUp(self):
        self._tmp_dir = TemporaryDirectory()
        self._original_db_path = main.db.DB_PATH
        main.db.DB_PATH = Path(self._tmp_dir.name) / "invoices.db"

    def tearDown(self):
        main.db.DB_PATH = self._original_db_path
        self._tmp_dir.cleanup()

    def test_missing_db_returns_empty_list(self):
        self.assertEqual(main.load_invoice_history(), [])

    def test_save_then_load_round_trips(self):
        history = [{
            "number": 1000, "customer": "Acme", "date": "01/01/2026",
            "due_date": "31/01/2026", "status": "unpaid",
            "subtotal": "10.00", "discount_amount": "0", "tax": "1.00",
            "total": "11.00", "filename": "x.pdf",
        }]
        main.save_invoice_history(history)
        self.assertEqual(main.load_invoice_history(), history)


class WeekStartSundayTests(unittest.TestCase):
    def test_sunday_maps_to_itself(self):
        # 9 Aug 2026 is a Sunday
        sunday = date(2026, 8, 9)
        self.assertEqual(main.week_start_sunday(sunday), sunday)

    def test_saturday_maps_back_to_preceding_sunday(self):
        sunday = date(2026, 8, 9)
        saturday = sunday + timedelta(days=6)
        self.assertEqual(main.week_start_sunday(saturday), sunday)


class ComputeWeeklyReportTests(unittest.TestCase):
    def _record(self, number, d, time_str, customer, total):
        return {
            "number": number,
            "date": f"{d.strftime('%d/%m/%Y')} {time_str}",
            "customer": customer,
            "total": total,
        }

    def test_empty_history(self):
        self.assertEqual(main.compute_weekly_report([]), [])

    def test_groups_by_sunday_saturday_week_and_sums_totals(self):
        sunday = date(2026, 8, 9)
        wednesday = sunday + timedelta(days=3)
        saturday = sunday + timedelta(days=6)
        next_week_sunday = sunday + timedelta(days=7)

        history = [
            self._record(1000, sunday, "09:00", "Acme", "10.00"),
            self._record(1001, wednesday, "14:30", "Beta", "5.00"),
            self._record(1002, saturday, "08:00", "Gamma", "7.00"),
            self._record(1003, next_week_sunday, "10:00", "Delta", "20.00"),
        ]

        report = main.compute_weekly_report(history)

        self.assertEqual(len(report), 2)

        # most recent week first
        self.assertEqual(report[0]["week_start"], next_week_sunday)
        self.assertEqual(report[0]["week_end"], next_week_sunday + timedelta(days=6))
        self.assertEqual(report[0]["invoice_count"], 1)
        self.assertEqual(report[0]["total"], Decimal("20.00"))

        week2 = report[1]
        self.assertEqual(week2["week_start"], sunday)
        self.assertEqual(week2["week_end"], saturday)
        self.assertEqual(week2["invoice_count"], 3)
        self.assertEqual(week2["total"], Decimal("22.00"))

        # invoices within a week are sorted chronologically, Sunday -> Saturday
        days = [inv["day"] for inv in week2["invoices"]]
        self.assertEqual(days, ["Sunday", "Wednesday", "Saturday"])

        first_invoice = week2["invoices"][0]
        self.assertEqual(first_invoice["time"], "09:00")
        self.assertEqual(first_invoice["customer"], "Acme")
        self.assertEqual(first_invoice["total"], Decimal("10.00"))


if __name__ == "__main__":
    unittest.main()
