import sqlite3
from contextlib import closing
from pathlib import Path

DB_PATH = Path(__file__).with_name("invoices.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    number INTEGER PRIMARY KEY,
    customer TEXT NOT NULL,
    date TEXT NOT NULL,
    due_date TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'unpaid',
    subtotal TEXT NOT NULL,
    discount_amount TEXT NOT NULL DEFAULT '0',
    tax TEXT NOT NULL,
    total TEXT NOT NULL,
    filename TEXT NOT NULL
)
"""

COLUMNS = (
    "number", "customer", "date", "due_date", "status",
    "subtotal", "discount_amount", "tax", "total", "filename",
)

# Must mirror the SCHEMA's SQL-level DEFAULTs — used as the Python-side
# fallback for records (e.g. from old JSON data) missing these keys.
COLUMN_DEFAULTS = {"due_date": "", "status": "unpaid", "discount_amount": "0"}

# Bump this and add an entry to MIGRATIONS whenever the schema changes —
# every existing invoices.db then self-upgrades the next time it's opened,
# instead of needing another one-off script like migrate_json_to_db.py.
SCHEMA_VERSION = 1

MIGRATIONS = {
    # 2: lambda conn: conn.execute(
    #     "ALTER TABLE invoices ADD COLUMN notes TEXT NOT NULL DEFAULT ''"
    # ),
}


def _row_values(record):
    return tuple(record.get(col, COLUMN_DEFAULTS.get(col, "")) for col in COLUMNS)


def _migrate(conn):
    current = conn.execute("PRAGMA user_version").fetchone()[0]

    if current == 0:
        # A brand-new DB (table just created) already matches SCHEMA_VERSION
        # since there's nothing to migrate below it yet.
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        return

    for version in range(current + 1, SCHEMA_VERSION + 1):
        migration = MIGRATIONS.get(version)
        if migration:
            migration(conn)
        conn.execute(f"PRAGMA user_version = {version}")


def get_connection(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    _migrate(conn)
    conn.commit()
    return conn


def load_invoice_history(db_path=None):
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute("SELECT * FROM invoices ORDER BY number").fetchall()
        return [dict(row) for row in rows]


def add_invoice(record, db_path=None):
    """Insert a single new invoice — the common case, no full-table rewrite."""
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute(
            f"INSERT INTO invoices ({', '.join(COLUMNS)}) "
            f"VALUES ({', '.join('?' for _ in COLUMNS)})",
            _row_values(record),
        )


def update_invoice_status(number, status, db_path=None):
    """Update a single invoice's paid status — no full-table rewrite."""
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute("UPDATE invoices SET status = ? WHERE number = ?", (status, number))


def save_invoice_history(history, db_path=None):
    """Atomically replaces the full invoice table in one transaction — a
    crash mid-write rolls back instead of corrupting the data, unlike a
    flat JSON file. Used for bulk operations (e.g. importing old data);
    add_invoice/update_invoice_status are preferred for single-row changes."""
    with closing(get_connection(db_path)) as conn, conn:
        conn.execute("DELETE FROM invoices")
        conn.executemany(
            f"INSERT INTO invoices ({', '.join(COLUMNS)}) "
            f"VALUES ({', '.join('?' for _ in COLUMNS)})",
            [_row_values(record) for record in history],
        )
