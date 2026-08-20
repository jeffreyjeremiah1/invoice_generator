"""One-time migration: import invoices.json (the old flat-file store) into
invoices.db (SQLite). Safe to re-run — it fully replaces the DB's contents
with what's in the JSON file. The JSON file itself is left untouched."""

import json
from pathlib import Path

import db

JSON_PATH = Path(__file__).with_name("invoices.json")

DEFAULTS = {"due_date": "", "status": "unpaid", "discount_amount": "0"}


def main():
    if not JSON_PATH.exists():
        print(f"No {JSON_PATH.name} found — nothing to migrate.")
        return

    with open(JSON_PATH) as f:
        records = json.load(f)

    normalized = [{**DEFAULTS, **record} for record in records]

    db.save_invoice_history(normalized)

    print(f"Migrated {len(normalized)} invoice(s) from {JSON_PATH.name} to {db.DB_PATH.name}.")


if __name__ == "__main__":
    main()
