import sys
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db


SAMPLE = {
    "number": 1000, "customer": "Acme", "date": "01/01/2026",
    "due_date": "31/01/2026", "status": "unpaid",
    "subtotal": "10.00", "discount_amount": "0", "tax": "1.00",
    "total": "11.00", "filename": "x.pdf",
}


class DbTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "invoices.db"

    def tearDown(self):
        self._tmp_dir.cleanup()


class LoadInvoiceHistoryTests(DbTestCase):
    def test_missing_db_file_returns_empty_list(self):
        self.assertEqual(db.load_invoice_history(self.db_path), [])

    def test_orders_by_invoice_number(self):
        db.add_invoice({**SAMPLE, "number": 1002}, self.db_path)
        db.add_invoice({**SAMPLE, "number": 1000}, self.db_path)
        db.add_invoice({**SAMPLE, "number": 1001}, self.db_path)
        numbers = [r["number"] for r in db.load_invoice_history(self.db_path)]
        self.assertEqual(numbers, [1000, 1001, 1002])


class AddInvoiceTests(DbTestCase):
    def test_inserted_record_round_trips_exactly(self):
        db.add_invoice(SAMPLE, self.db_path)
        history = db.load_invoice_history(self.db_path)
        self.assertEqual(history, [SAMPLE])

    def test_missing_optional_fields_get_defaults(self):
        partial = {
            "number": 1000, "customer": "Acme", "date": "01/01/2026",
            "subtotal": "10.00", "tax": "1.00", "total": "11.00", "filename": "x.pdf",
        }
        db.add_invoice(partial, self.db_path)
        record = db.load_invoice_history(self.db_path)[0]
        self.assertEqual(record["due_date"], "")
        self.assertEqual(record["status"], "unpaid")
        self.assertEqual(record["discount_amount"], "0")


class UpdateInvoiceStatusTests(DbTestCase):
    def test_updates_only_the_targeted_invoice(self):
        db.add_invoice({**SAMPLE, "number": 1000}, self.db_path)
        db.add_invoice({**SAMPLE, "number": 1001}, self.db_path)

        db.update_invoice_status(1000, "paid", self.db_path)

        history = {r["number"]: r["status"] for r in db.load_invoice_history(self.db_path)}
        self.assertEqual(history[1000], "paid")
        self.assertEqual(history[1001], "unpaid")


class SaveInvoiceHistoryTests(DbTestCase):
    def test_replaces_full_table_atomically(self):
        db.add_invoice({**SAMPLE, "number": 1000}, self.db_path)

        new_history = [{**SAMPLE, "number": 2000}, {**SAMPLE, "number": 2001}]
        db.save_invoice_history(new_history, self.db_path)

        numbers = [r["number"] for r in db.load_invoice_history(self.db_path)]
        self.assertEqual(numbers, [2000, 2001])


class SchemaMigrationTests(DbTestCase):
    def test_fresh_db_gets_current_schema_version(self):
        db.get_connection(self.db_path).close()

        conn = sqlite3.connect(self.db_path)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        conn.close()

        self.assertEqual(version, db.SCHEMA_VERSION)

    def test_future_migration_runs_and_bumps_version(self):
        original_version = db.SCHEMA_VERSION
        original_migrations = db.MIGRATIONS
        try:
            db.get_connection(self.db_path).close()  # create at current version

            db.SCHEMA_VERSION = original_version + 1
            ran = []
            db.MIGRATIONS = {**original_migrations, db.SCHEMA_VERSION: lambda conn: ran.append(True)}

            db.get_connection(self.db_path).close()  # should trigger the migration

            self.assertEqual(ran, [True])

            conn = sqlite3.connect(self.db_path)
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            conn.close()
            self.assertEqual(version, original_version + 1)
        finally:
            db.SCHEMA_VERSION = original_version
            db.MIGRATIONS = original_migrations

    def test_already_current_db_does_not_rerun_migration(self):
        db.get_connection(self.db_path).close()  # baseline at current version

        original_migrations = db.MIGRATIONS
        try:
            ran = []
            db.MIGRATIONS = {**original_migrations, db.SCHEMA_VERSION: lambda conn: ran.append(True)}
            db.get_connection(self.db_path).close()
            self.assertEqual(ran, [])
        finally:
            db.MIGRATIONS = original_migrations


if __name__ == "__main__":
    unittest.main()
