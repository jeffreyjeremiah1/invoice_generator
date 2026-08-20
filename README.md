# invoice_generator
A desktop invoice generator built with Python and Tkinter — add line items, auto-calculate subtotal/tax/total, and export a formatted PDF invoice via ReportLab.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Edit `config.json` with your company name, address, tax rate, payment details, and drop a `logo.png` next to `main.py` if you want it on the invoice.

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
