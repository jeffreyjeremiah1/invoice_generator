# Invoice Generator

![Tests](https://github.com/jeffreyjeremiah1/invoice_generator/actions/workflows/tests.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![License](https://img.shields.io/badge/license-MIT-blue.svg)

A desktop invoice generator for freelancers and small businesses. Add line items, apply a discount, track who's paid, and export a branded, paginated PDF invoice — backed by a real SQLite database instead of a flat file. Built with Python, Tkinter, and ReportLab.

## Screenshots

*Add your own screenshots to `docs/screenshots/` using the filenames below and they'll render here.*


![Main window](docs/screenshots/main-window.png)
![Generated invoice PDF](docs/screenshots/invoice-pdf.png)
![Invoice history & weekly report](docs/screenshots/history-window.png)


## Features

- **Validated line items** — no empty descriptions, non-numeric or negative values
- **Decimal-safe currency math** — no float rounding errors; every total is unit-tested
- **Invoice-level discount** (percent or flat amount), applied before tax
- **Branded, paginated PDF export** — logo, company info, payment details, signature line; long invoices split across pages cleanly instead of clipping
- **Sequential invoice numbering** with persistent history (SQLite)
- **Payment status tracking** — paid / unpaid / overdue, with a due date (defaults to Net 30). "Overdue" is derived live from the due date rather than stored, so it can't go stale
- **Invoice history viewer** — every past invoice, with inline paid/unpaid toggling, "Open PDF," one-click database backup, and CSV export
- **Weekly reporting** — Sunday–Saturday grouped totals with per-week summaries, downloadable as CSV
- **Config-driven branding** — company info, tax rate, and payment details live in `config.json`; no code changes needed to rebrand
- **Modern, consistent UI** — rounded, shadowed, blue/white buttons throughout
- **49 automated tests** covering all business logic and the persistence layer, run on every push via GitHub Actions

## Why these choices

A few decisions worth calling out, since they're the difference between "it works" and "it's built right":

- **`Decimal`, not `float`, for every currency calculation.** Floats accumulate rounding error over repeated arithmetic — a classic invoicing bug. Every money value here is computed with `Decimal` and rounded once, consistently, with `ROUND_HALF_UP`.
- **SQLite instead of a flat JSON file.** The original version stored invoices in `invoices.json`, which meant every single change — adding an invoice, toggling paid status — rewrote the *entire* file, with no partial-write protection. Migrating to SQLite (`db.py`) means single-row inserts and updates, and a crash mid-write rolls back instead of corrupting the data.
- **Schema versioning from the start.** `db.py` tracks a schema version via SQLite's `PRAGMA user_version` and runs any pending migrations automatically on connect. The next time a column needs adding, every existing user's database self-upgrades instead of needing another one-off migration script.
- **Status is derived, not stored.** "Overdue" is computed by comparing the stored due date to *today* at render time, rather than being written to the database — so it's always accurate even if the app hasn't been opened in weeks.
- **GUI construction is guarded behind `if __name__ == "__main__":`.** This is what makes the test suite possible at all: the business logic (validation, totals math, weekly grouping, status derivation) is fully importable and testable without ever popping up a window.

## Project structure

| Path | Purpose |
|---|---|
| `main.py` | GUI and PDF generation |
| `db.py` | SQLite persistence layer — schema, CRUD, migrations |
| `config.json` | Company info, tax rate, payment details (edit to rebrand) |
| `migrate_json_to_db.py` | One-time importer for pre-SQLite `invoices.json` data |
| `tests/` | Unit tests for all business logic and the persistence layer |
| `.github/workflows/tests.yml` | CI — runs the test suite on every push/PR |

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Edit `config.json` with your company name, address, tax rate, and payment details, and drop a `logo.png` next to `main.py` if you want it on the invoice.

## Run

```bash
source venv/bin/activate
python main.py
```

## Test

```bash
source venv/bin/activate
python -m unittest discover -s tests
```

## Data

Invoice history is stored in `invoices.db` (SQLite), created automatically on first run. If you have an older `invoices.json` from before this, run `python migrate_json_to_db.py` once to import it — safe to re-run, and the JSON file is left untouched.

## License

MIT — see [LICENSE](LICENSE).
