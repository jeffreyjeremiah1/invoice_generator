import tkinter as tk
from tkinter import ttk, messagebox, filedialog, font as tkfont
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from datetime import datetime, timedelta
from collections import defaultdict
from pathlib import Path
import json
import csv
import platform
import subprocess
import shutil
import os

import db

# -----------------------------
# Color palette / design tokens
# -----------------------------
COLOR_BG = "#F4F6F9"  # page background
COLOR_SURFACE = "#FFFFFF"  # card background
COLOR_BORDER = "#E2E8F0"  # hairline borders
COLOR_TEXT = "#1E293B"  # primary text
COLOR_TEXT_MUTED = "#64748B"  # secondary/muted text
COLOR_PRIMARY = "#2563EB"  # primary action blue
COLOR_PRIMARY_HOVER = "#1D4ED8"
COLOR_ACCENT = "#0F172A"  # header / total emphasis

FONT_FAMILY = {"Windows": "Segoe UI", "Darwin": "Helvetica"}.get(platform.system(), "DejaVu Sans")
FONT_BASE = (FONT_FAMILY, 10)
FONT_LABEL = (FONT_FAMILY, 9, "bold")
FONT_HEADER = (FONT_FAMILY, 16, "bold")
FONT_TOTAL = (FONT_FAMILY, 13, "bold")
FONT_BUTTON = (FONT_FAMILY, 10, "bold")


# -----------------------------
# Invoice Generator
# -----------------------------

items = []

CONFIG_PATH = Path(__file__).with_name("config.json")
REQUIRED_CONFIG_KEYS = (
    "company_name", "company_address", "company_phone", "company_email",
    "tax_rate", "payment_account_name", "payment_account_number", "payment_bank_details",
)

try:
    with open(CONFIG_PATH) as f:
        config = json.load(f)
    missing = [key for key in REQUIRED_CONFIG_KEYS if key not in config]
    if missing:
        raise KeyError(", ".join(missing))
except FileNotFoundError:
    raise SystemExit(f"Missing {CONFIG_PATH.name} — copy it next to main.py before running the app.")
except json.JSONDecodeError as e:
    raise SystemExit(f"{CONFIG_PATH.name} is not valid JSON: {e}")
except KeyError as e:
    raise SystemExit(f"{CONFIG_PATH.name} is missing required key(s): {e}")

COMPANY_NAME = config["company_name"]
COMPANY_ADDRESS = config["company_address"]
COMPANY_PHONE = config["company_phone"]
COMPANY_EMAIL = config["company_email"]

TAX_RATE = Decimal(config["tax_rate"])

PAYMENT_ACCOUNT_NAME = config["payment_account_name"]
PAYMENT_ACCOUNT_NUMBER = config["payment_account_number"]
PAYMENT_BANK_DETAILS = config["payment_bank_details"]

LOGO_PATH = Path(__file__).with_name("logo.png")


def cents(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_line_total(qty, price):
    return cents(qty * price)


def compute_totals(line_items, tax_rate):
    subtotal = sum((item[3] for item in line_items), Decimal("0"))
    tax = cents(subtotal * tax_rate)
    total = subtotal + tax
    return subtotal, tax, total


def parse_discount(discount_str):
    """Returns (True, Decimal) or (False, error_message). Blank means no discount."""
    discount_str = discount_str.strip()

    if not discount_str:
        return True, Decimal("0")

    try:
        value = Decimal(discount_str)
    except InvalidOperation:
        return False, "Discount must be a number."

    if value < 0:
        return False, "Discount cannot be negative."

    return True, value


def compute_discount_amount(subtotal, discount_value, discount_type):
    """discount_type is '%' (percent of subtotal) or '$' (flat amount).
    Never discounts more than the subtotal itself."""
    if discount_value <= 0 or subtotal <= 0:
        return Decimal("0.00")

    if discount_type == "%":
        amount = subtotal * (discount_value / Decimal("100"))
    else:
        amount = discount_value

    return cents(min(amount, subtotal))


def compute_totals_with_discount(line_items, tax_rate, discount_value, discount_type):
    """Discount is applied to the subtotal before tax — the standard order."""
    subtotal = sum((item[3] for item in line_items), Decimal("0"))
    discount_amount = compute_discount_amount(subtotal, discount_value, discount_type)
    discounted_subtotal = subtotal - discount_amount
    tax = cents(discounted_subtotal * tax_rate)
    total = discounted_subtotal + tax
    return subtotal, discount_amount, discounted_subtotal, tax, total


def validate_line_item(description, qty_str, price_str):
    """Returns (True, (description, qty, price)) or (False, error_message)."""
    description = description.strip()

    try:
        qty = Decimal(qty_str)
        price = Decimal(price_str)
    except InvalidOperation:
        return False, "Quantity and price must be numbers."

    if not description:
        return False, "Description is required."

    if qty <= 0:
        return False, "Quantity must be greater than 0."

    if price < 0:
        return False, "Price cannot be negative."

    return True, (description, qty, price)


def load_invoice_history():
    return db.load_invoice_history()


def save_invoice_history(history):
    db.save_invoice_history(history)


def next_invoice_number(history):
    if not history:
        return 1000
    return max(record["number"] for record in history) + 1


def default_due_date(invoice_date):
    return invoice_date + timedelta(days=30)


def parse_due_date(due_date_str, invoice_date):
    """Returns (True, 'dd/mm/yyyy') or (False, error_message).

    A blank input defaults to Net 30 from the invoice date.
    """
    due_date_str = due_date_str.strip()

    if not due_date_str:
        return True, default_due_date(invoice_date).strftime("%d/%m/%Y")

    try:
        datetime.strptime(due_date_str, "%d/%m/%Y")
    except ValueError:
        return False, "Due date must be in dd/mm/yyyy format."

    return True, due_date_str


def invoice_has_time(record):
    """False for legacy invoices recorded before time tracking was added —
    their date field has no time portion."""
    _, _, time_str = record["date"].partition(" ")
    return bool(time_str)


def invoice_display_status(status, due_date_str, today):
    """Derives Paid / Overdue / Unpaid — overdue is computed, never stored,
    so it stays correct as time passes rather than going stale."""
    if status == "paid":
        return "Paid"

    if due_date_str:
        try:
            due = datetime.strptime(due_date_str, "%d/%m/%Y").date()
            if due < today:
                return "Overdue"
        except ValueError:
            pass

    return "Unpaid"


def week_start_sunday(d):
    """Sunday of the week containing date d (Sunday=0 .. Saturday=6 offset)."""
    days_since_sunday = (d.weekday() + 1) % 7
    return d - timedelta(days=days_since_sunday)


def compute_weekly_report(history):
    """Groups invoice history into Sunday-Saturday weeks, most recent first.

    Each week's invoices are sorted chronologically (Sunday -> Saturday), with
    a count/total summary for that week.
    """
    groups = defaultdict(list)

    for record in history:
        date_str, _, time_str = record["date"].partition(" ")
        record_date = datetime.strptime(date_str, "%d/%m/%Y").date()
        groups[week_start_sunday(record_date)].append({
            "number": record["number"],
            "day": record_date.strftime("%A"),
            "date": record_date,
            "time": time_str,
            "customer": record["customer"],
            "total": Decimal(record["total"]),
            "status": record.get("status", "unpaid"),
            "due_date": record.get("due_date", ""),
        })

    report = []
    for week_start, invoices in groups.items():
        invoices.sort(key=lambda inv: (inv["date"], inv["time"]))
        report.append({
            "week_start": week_start,
            "week_end": week_start + timedelta(days=6),
            "invoices": invoices,
            "invoice_count": len(invoices),
            "total": sum((inv["total"] for inv in invoices), Decimal("0")),
        })

    report.sort(key=lambda r: r["week_start"], reverse=True)
    return report


def add_item():
    ok, result = validate_line_item(
        description_entry.get(), quantity_entry.get(), price_entry.get()
    )

    if not ok:
        messagebox.showerror("Error", result)
        return

    description, qty, price = result
    total = compute_line_total(qty, price)

    items.append([description, qty, price, total])

    tree.insert(
        "",
        "end",
        values=(
            description,
            qty,
            f"${price:.2f}",
            f"${total:.2f}"
        )
    )

    description_entry.delete(0, tk.END)
    quantity_entry.delete(0, tk.END)
    price_entry.delete(0, tk.END)

    update_total()


def delete_selected_items():
    selected = tree.selection()

    if not selected:
        messagebox.showwarning("Warning", "Select an item to delete.")
        return

    for iid in sorted(selected, key=tree.index, reverse=True):
        del items[tree.index(iid)]
        tree.delete(iid)

    update_total()


def edit_selected_item(event=None):
    selected = tree.selection()

    if not selected:
        return

    if len(selected) > 1:
        messagebox.showwarning("Warning", "Select only one item to edit.")
        return

    iid = selected[0]
    description, qty, price, _ = items[tree.index(iid)]

    description_entry.delete(0, tk.END)
    description_entry.insert(0, description)
    quantity_entry.delete(0, tk.END)
    quantity_entry.insert(0, str(qty))
    price_entry.delete(0, tk.END)
    price_entry.insert(0, str(price))

    del items[tree.index(iid)]
    tree.delete(iid)

    update_total()
    description_entry.focus_set()


def update_total():

    ok, discount_value = parse_discount(discount_entry.get())
    if not ok:
        discount_value = Decimal("0")

    subtotal, discount_amount, discounted_subtotal, tax, total = compute_totals_with_discount(
        items, TAX_RATE, discount_value, discount_unit_var.get()
    )

    subtotal_var.set(f"${subtotal:.2f}")
    discount_var.set(f"-${discount_amount:.2f}")
    tax_var.set(f"${tax:.2f}")
    total_var.set(f"${total:.2f}")


def generate_invoice():

    if len(items) == 0:
        messagebox.showwarning("Warning", "No items added.")
        return

    customer = customer_entry.get().strip()

    if customer == "":
        messagebox.showwarning("Warning", "Enter customer name.")
        return

    now = datetime.now()

    ok, due_date_result = parse_due_date(due_date_entry.get(), now.date())
    if not ok:
        messagebox.showerror("Error", due_date_result)
        return
    due_date = due_date_result

    ok, discount_value = parse_discount(discount_entry.get())
    if not ok:
        messagebox.showerror("Error", discount_value)
        return
    discount_type = discount_unit_var.get()

    history = load_invoice_history()
    invoice_number = next_invoice_number(history)

    filename = filedialog.asksaveasfilename(
        defaultextension=".pdf",
        initialfile=f"Invoice_{invoice_number}.pdf",
        filetypes=[("PDF files", "*.pdf")],
    )

    if not filename:
        return

    pdf = canvas.Canvas(filename, pagesize=A4)

    width, height = A4
    margin = 50

    dark = HexColor(COLOR_ACCENT)
    primary = HexColor(COLOR_PRIMARY)
    muted = HexColor(COLOR_TEXT_MUTED)
    text = HexColor(COLOR_TEXT)
    stripe = HexColor(COLOR_BORDER)
    white = HexColor("#FFFFFF")

    # -----------------------------
    # Header band
    # -----------------------------
    band_height = 130
    pdf.setFillColor(dark)
    pdf.rect(0, height - band_height, width, band_height, fill=1, stroke=0)

    logo_x = margin
    if LOGO_PATH.exists():
        logo_reader = ImageReader(str(LOGO_PATH))
        logo_w_px, logo_h_px = logo_reader.getSize()
        logo_h = 88
        logo_w = logo_h * (logo_w_px / logo_h_px)
        pdf.drawImage(
            logo_reader,
            logo_x,
            height - band_height / 2 - logo_h / 2,
            width=logo_w,
            height=logo_h,
            mask="auto",
        )
        text_x = logo_x + logo_w + 12
    else:
        text_x = logo_x

    pdf.setFillColor(white)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(text_x, height - 52, COMPANY_NAME)

    pdf.setFont("Helvetica", 9)
    pdf.setFillColor(HexColor("#CBD5E1"))
    pdf.drawString(text_x, height - 70, COMPANY_ADDRESS)
    pdf.drawString(text_x, height - 85, f"{COMPANY_PHONE}  |  {COMPANY_EMAIL}")

    badge_w, badge_h = 150, 50
    badge_bottom = height - band_height / 2 - badge_h / 2
    pdf.setFillColor(primary)
    pdf.rect(width - margin - badge_w, badge_bottom, badge_w, badge_h, fill=1, stroke=0)
    pdf.setFillColor(white)
    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawCentredString(width - margin - badge_w / 2, badge_bottom + badge_h / 2 - 7, "INVOICE")

    # -----------------------------
    # Bill to / invoice meta
    # -----------------------------
    y = height - band_height - 34

    pdf.setFont("Helvetica-Bold", 8)
    pdf.setFillColor(muted)
    pdf.drawString(margin, y, "BILL TO")

    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawRightString(width - margin, y, f"INVOICE #{invoice_number}")

    y -= 15

    pdf.setFont("Helvetica-Bold", 12)
    pdf.setFillColor(text)
    pdf.drawString(margin, y, customer)

    pdf.setFont("Helvetica", 9)
    pdf.setFillColor(muted)
    pdf.drawRightString(width - margin, y, f"Date: {now.strftime('%d/%m/%Y')}")

    y -= 13
    pdf.drawRightString(width - margin, y, f"Due: {due_date}")

    y -= 20
    pdf.setStrokeColor(stripe)
    pdf.line(margin, y, width - margin, y)

    # -----------------------------
    # Line items table
    # -----------------------------
    col_desc, col_qty, col_price, col_total = margin, 300, 380, 470
    row_height = 22

    # Below this y, only the signature line and footer are allowed —
    # any table row or the totals/payment block must page-break first.
    content_bottom = 140

    desc_max_width = col_qty - col_desc - 12

    def truncate_desc(value):
        if pdf.stringWidth(value, "Helvetica", 9) <= desc_max_width:
            return value
        while value and pdf.stringWidth(value + "…", "Helvetica", 9) > desc_max_width:
            value = value[:-1]
        return value + "…"

    def draw_table_header(header_y):
        pdf.setFillColor(dark)
        pdf.rect(margin, header_y - 8, width - 2 * margin, row_height, fill=1, stroke=0)
        pdf.setFont("Helvetica-Bold", 9)
        pdf.setFillColor(white)
        pdf.drawString(col_desc + 6, header_y, "DESCRIPTION")
        pdf.drawString(col_qty, header_y, "QTY")
        pdf.drawString(col_price, header_y, "PRICE")
        pdf.drawString(col_total, header_y, "TOTAL")

    def new_page(with_table_header):
        pdf.showPage()
        page_y = height - 60
        pdf.setFont("Helvetica", 9)
        pdf.setFillColor(muted)
        pdf.drawString(margin, page_y, f"Invoice #{invoice_number} (continued)")
        page_y -= 25
        if with_table_header:
            draw_table_header(page_y)
            page_y -= row_height
        return page_y

    y -= 30
    draw_table_header(y)
    y -= row_height

    pdf.setFont("Helvetica", 9)
    subtotal, discount_amount, discounted_subtotal, tax, total = compute_totals_with_discount(
        items, TAX_RATE, discount_value, discount_type
    )

    for i, item in enumerate(items):
        if y - row_height < content_bottom:
            y = new_page(with_table_header=True)
            pdf.setFont("Helvetica", 9)

        if i % 2 == 1:
            pdf.setFillColor(stripe)
            pdf.rect(margin, y - 6, width - 2 * margin, row_height, fill=1, stroke=0)

        pdf.setFillColor(text)
        pdf.drawString(col_desc + 6, y, truncate_desc(item[0]))
        pdf.drawString(col_qty, y, str(item[1]))
        pdf.drawString(col_price, y, f"${item[2]:.2f}")
        pdf.drawString(col_total, y, f"${item[3]:.2f}")

        y -= row_height

    y -= 14

    # Payment info + totals need up to ~110pt (with a discount line); push to
    # a fresh page if it won't fit.
    if y - 110 < content_bottom:
        y = new_page(with_table_header=False)

    section_top = y

    # -----------------------------
    # Payment info (left column)
    # -----------------------------
    py = section_top

    pdf.setFont("Helvetica-Bold", 8)
    pdf.setFillColor(muted)
    pdf.drawString(margin, py, "PAYMENT INFO")

    py -= 15
    pdf.setFont("Helvetica", 9)
    pdf.setFillColor(text)
    pdf.drawString(margin, py, f"Acct Name: {PAYMENT_ACCOUNT_NAME}")

    py -= 13
    pdf.drawString(margin, py, f"Acct Number: {PAYMENT_ACCOUNT_NUMBER}")

    py -= 13
    pdf.setFillColor(muted)
    pdf.drawString(margin, py, PAYMENT_BANK_DETAILS)

    # -----------------------------
    # Totals (right column)
    # -----------------------------
    totals_x_label = 380
    totals_x_value = width - margin

    ty = section_top

    pdf.setFont("Helvetica", 9)
    pdf.setFillColor(muted)
    pdf.drawString(totals_x_label, ty, "Subtotal")
    pdf.setFillColor(text)
    pdf.drawRightString(totals_x_value, ty, f"${subtotal:.2f}")

    if discount_amount > 0:
        ty -= 18
        label = f"Discount ({discount_value:g}%)" if discount_type == "%" else "Discount"
        pdf.setFillColor(muted)
        pdf.drawString(totals_x_label, ty, label)
        pdf.setFillColor(text)
        pdf.drawRightString(totals_x_value, ty, f"-${discount_amount:.2f}")

    ty -= 18
    pdf.setFillColor(muted)
    pdf.drawString(totals_x_label, ty, f"Tax ({TAX_RATE * 100:.0f}%)")
    pdf.setFillColor(text)
    pdf.drawRightString(totals_x_value, ty, f"${tax:.2f}")

    ty -= 14
    total_bar_h = 26
    pdf.setFillColor(dark)
    pdf.rect(totals_x_label - 10, ty - total_bar_h + 8, width - margin - totals_x_label + 10, total_bar_h, fill=1, stroke=0)

    pdf.setFillColor(white)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(totals_x_label, ty - 8, "TOTAL DUE")
    pdf.drawRightString(totals_x_value, ty - 8, f"${total:.2f}")

    # -----------------------------
    # Signature
    # -----------------------------
    sig_line_y = 110
    pdf.setStrokeColor(stripe)
    pdf.line(width - margin - 160, sig_line_y, width - margin, sig_line_y)
    pdf.setFont("Helvetica", 8)
    pdf.setFillColor(muted)
    pdf.drawRightString(width - margin, sig_line_y - 12, "Authorized Signature")

    # -----------------------------
    # Footer
    # -----------------------------
    pdf.setStrokeColor(stripe)
    pdf.line(margin, 60, width - margin, 60)
    pdf.setFont("Helvetica-Oblique", 9)
    pdf.setFillColor(muted)
    pdf.drawCentredString(width / 2, 44, "Thank you for your business!")

    pdf.save()

    db.add_invoice({
        "number": invoice_number,
        "customer": customer,
        "date": now.strftime("%d/%m/%Y %H:%M"),
        "due_date": due_date,
        "status": "unpaid",
        "subtotal": str(subtotal),
        "discount_amount": str(discount_amount),
        "tax": str(tax),
        "total": str(total),
        "filename": filename,
    })

    messagebox.showinfo(
        "Success",
        f"Invoice #{invoice_number} saved as\n{filename}"
    )


def open_history_window():
    history = sorted(
        (r for r in load_invoice_history() if invoice_has_time(r)),
        key=lambda r: r["number"], reverse=True,
    )

    win = tk.Toplevel(root)
    win.title("Invoice history")
    win.geometry("700x480")
    win.configure(bg=COLOR_BG)

    notebook = ttk.Notebook(win)
    notebook.pack(fill="both", expand=True, padx=16, pady=16)

    # -----------------------------
    # Invoices tab
    # -----------------------------
    invoices_tab = tk.Frame(notebook, bg=COLOR_BG)
    notebook.add(invoices_tab, text="Invoices")

    columns = ("Number", "Date", "Time", "Customer", "Status", "Total")
    history_tree = ttk.Treeview(invoices_tab, columns=columns, show="headings", style="History.Treeview")

    widths = {"Number": 80, "Date": 100, "Time": 80, "Customer": 190, "Status": 90, "Total": 100}
    for col in columns:
        history_tree.heading(col, text=col, anchor="w")
        history_tree.column(col, anchor="w", width=widths[col])

    history_tree.tag_configure("odd_row", background="#F8FAFC")
    history_tree.tag_configure("even_row", background=COLOR_SURFACE)
    history_tree.tag_configure("paid", background="#DCFCE7", foreground="#166534")
    history_tree.tag_configure("overdue", background="#FEE2E2", foreground="#991B1B")

    def refresh_invoices_tree():
        nonlocal history
        history = sorted(
            (r for r in load_invoice_history() if invoice_has_time(r)),
            key=lambda r: r["number"], reverse=True,
        )

        for item in history_tree.get_children():
            history_tree.delete(item)

        today = datetime.now().date()

        for i, record in enumerate(history):
            date_str, _, time_str = record["date"].partition(" ")
            status_label = invoice_display_status(
                record.get("status", "unpaid"), record.get("due_date", ""), today
            )
            tag = {"Paid": "paid", "Overdue": "overdue"}.get(
                status_label, "even_row" if i % 2 == 0 else "odd_row"
            )
            history_tree.insert(
                "", "end", iid=str(record["number"]),
                values=(
                    f"#{record['number']}",
                    date_str,
                    time_str,
                    record["customer"],
                    status_label,
                    f"${Decimal(record['total']):.2f}",
                ),
                tags=(tag,),
            )

    refresh_invoices_tree()
    history_tree.pack(fill="both", expand=True, padx=8, pady=8)

    if not history:
        tk.Label(
            invoices_tab, text="No invoices generated yet.",
            bg=COLOR_BG, fg=COLOR_TEXT_MUTED, font=FONT_BASE,
        ).pack(pady=8)

    def toggle_paid_status():
        selected = history_tree.selection()
        if not selected:
            messagebox.showwarning("Warning", "Select an invoice to update.")
            return

        current_history = load_invoice_history()
        by_number = {str(r["number"]): r for r in current_history}

        for iid in selected:
            record = by_number.get(iid)
            if record is None:
                continue
            new_status = "unpaid" if record.get("status", "unpaid") == "paid" else "paid"
            db.update_invoice_status(record["number"], new_status)

        refresh_invoices_tree()
        refresh_report_tree()

    def download_invoices():
        if not history:
            messagebox.showwarning("Warning", "No invoice history to download.")
            return

        csv_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile="invoice_history.csv",
            filetypes=[("CSV files", "*.csv")],
        )

        if not csv_path:
            return

        today = datetime.now().date()

        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Number", "Date", "Time", "Customer", "Due date", "Status", "Total"])
            for record in history:
                date_str, _, time_str = record["date"].partition(" ")
                status_label = invoice_display_status(
                    record.get("status", "unpaid"), record.get("due_date", ""), today
                )
                writer.writerow([
                    record["number"], date_str, time_str, record["customer"],
                    record.get("due_date", ""), status_label,
                    f"{Decimal(record['total']):.2f}",
                ])

        messagebox.showinfo("Success", f"Invoice history saved as\n{csv_path}")

    def open_invoice_pdf():
        selected = history_tree.selection()
        if not selected:
            messagebox.showwarning("Warning", "Select an invoice to open.")
            return
        if len(selected) > 1:
            messagebox.showwarning("Warning", "Select only one invoice to open.")
            return

        record = next((r for r in history if str(r["number"]) == selected[0]), None)
        if record is None:
            return

        pdf_path = Path(record["filename"])
        if not pdf_path.exists():
            messagebox.showerror("Error", f"PDF file not found:\n{pdf_path}")
            return

        try:
            system = platform.system()
            if system == "Darwin":
                subprocess.run(["open", str(pdf_path)], check=True)
            elif system == "Windows":
                os.startfile(str(pdf_path))
            else:
                subprocess.run(["xdg-open", str(pdf_path)], check=True)
        except Exception as e:
            messagebox.showerror("Error", f"Could not open PDF:\n{e}")

    def backup_database():
        if not db.DB_PATH.exists():
            messagebox.showwarning("Warning", "No invoice database to back up yet.")
            return

        dest = filedialog.asksaveasfilename(
            defaultextension=".db",
            initialfile=f"invoices_backup_{datetime.now().strftime('%Y%m%d')}.db",
            filetypes=[("SQLite database", "*.db")],
        )

        if not dest:
            return

        shutil.copy2(db.DB_PATH, dest)
        messagebox.showinfo("Success", f"Database backed up to\n{dest}")

    invoices_toolbar = tk.Frame(invoices_tab, bg=COLOR_BG)
    invoices_toolbar.pack(fill="x", pady=(0, 8))

    toggle_paid_btn = rounded_button(invoices_toolbar, "Toggle paid status", toggle_paid_status, padx=16, pady=8)
    toggle_paid_btn.pack(side="left")

    open_pdf_btn = rounded_button(invoices_toolbar, "Open PDF", open_invoice_pdf, padx=16, pady=8)
    open_pdf_btn.pack(side="left", padx=(8, 0))

    invoices_download_btn = rounded_button(invoices_toolbar, "Download CSV", download_invoices, padx=16, pady=8)
    invoices_download_btn.pack(side="left", padx=(8, 0))

    backup_btn = rounded_button(invoices_toolbar, "Backup database", backup_database, padx=16, pady=8)
    backup_btn.pack(side="left", padx=(8, 0))

    # -----------------------------
    # Weekly report tab
    # -----------------------------
    report_tab = tk.Frame(notebook, bg=COLOR_BG)
    notebook.add(report_tab, text="Weekly report")

    report = compute_weekly_report(history)

    report_columns = ("Day", "Date", "Time", "Customer", "Status", "Total")
    report_tree = ttk.Treeview(report_tab, columns=report_columns, show="headings")

    widths = {"Day": 90, "Date": 100, "Time": 70, "Customer": 170, "Status": 90, "Total": 100}
    for col in report_columns:
        report_tree.heading(col, text=col, anchor="w")
        report_tree.column(col, anchor="w", width=widths[col])

    report_tree.tag_configure(
        "week_header", background=COLOR_ACCENT, foreground="#FFFFFF", font=FONT_LABEL,
    )
    report_tree.tag_configure(
        "summary", background="#DBEAFE", foreground=COLOR_ACCENT, font=FONT_LABEL,
    )
    report_tree.tag_configure("paid", background="#DCFCE7", foreground="#166534")
    report_tree.tag_configure("overdue", background="#FEE2E2", foreground="#991B1B")

    def refresh_report_tree():
        nonlocal report
        report = compute_weekly_report(history)

        for item in report_tree.get_children():
            report_tree.delete(item)

        today = datetime.now().date()

        for row in report:
            week_label = f"Week of {row['week_start'].strftime('%d %b')} – {row['week_end'].strftime('%d %b %Y')} (Sun–Sat)"
            report_tree.insert(
                "", "end",
                values=(week_label, "", "", "", "", ""),
                tags=("week_header",),
            )

            for inv in row["invoices"]:
                status_label = invoice_display_status(inv["status"], inv["due_date"], today)
                row_tag = {"Paid": "paid", "Overdue": "overdue"}.get(status_label)
                report_tree.insert(
                    "", "end",
                    values=(
                        inv["day"],
                        inv["date"].strftime("%d/%m/%Y"),
                        inv["time"],
                        inv["customer"],
                        status_label,
                        f"${inv['total']:.2f}",
                    ),
                    tags=(row_tag,) if row_tag else (),
                )

            report_tree.insert(
                "", "end",
                values=("Week Total", "", "", "", f"{row['invoice_count']} invoice(s)", f"${row['total']:.2f}"),
                tags=("summary",),
            )

    refresh_report_tree()
    report_tree.pack(fill="both", expand=True, padx=8, pady=8)

    if not report:
        tk.Label(
            report_tab, text="No invoices generated yet.",
            bg=COLOR_BG, fg=COLOR_TEXT_MUTED, font=FONT_BASE,
        ).pack(pady=8)

    def download_report():
        if not report:
            messagebox.showwarning("Warning", "No invoice history to report.")
            return

        csv_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile="weekly_report.csv",
            filetypes=[("CSV files", "*.csv")],
        )

        if not csv_path:
            return

        today = datetime.now().date()

        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Day", "Date", "Time", "Customer", "Status", "Total"])
            for row in report:
                writer.writerow([
                    f"Week of {row['week_start'].strftime('%d/%m/%Y')} - {row['week_end'].strftime('%d/%m/%Y')} (Sun-Sat)",
                    "", "", "", "", "",
                ])
                for inv in row["invoices"]:
                    status_label = invoice_display_status(inv["status"], inv["due_date"], today)
                    writer.writerow([
                        inv["day"],
                        inv["date"].strftime("%d/%m/%Y"),
                        inv["time"],
                        inv["customer"],
                        status_label,
                        f"{inv['total']:.2f}",
                    ])
                writer.writerow(["Week Total", "", "", "", f"{row['invoice_count']} invoice(s)", f"{row['total']:.2f}"])
                writer.writerow([])

        messagebox.showinfo("Success", f"Weekly report saved as\n{csv_path}")

    download_btn = rounded_button(report_tab, "Download CSV", download_report, padx=16, pady=8)
    download_btn.pack(pady=(0, 8))


if __name__ == "__main__":
    # -----------------------------
    # GUI
    # -----------------------------


    root = tk.Tk()
    root.title("Invoice Generator")
    root.geometry("960x680")
    root.configure(bg=COLOR_BG)
    root.minsize(820, 600)

    # ttk theme setup — 'clam' allows full color customization
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(
        "Treeview",
        background=COLOR_SURFACE,
        fieldbackground=COLOR_SURFACE,
        foreground=COLOR_TEXT,
        rowheight=30,
        font=FONT_BASE,
        borderwidth=0,
    )
    style.configure(
        "Treeview.Heading",
        background="#F1F5F9",
        foreground=COLOR_TEXT_MUTED,
        font=(FONT_FAMILY, 9, "bold"),
        relief="flat",
        padding=(8, 8),
    )
    style.map("Treeview.Heading", background=[("active", "#F1F5F9")])
    style.map(
        "Treeview",
        background=[("selected", "#DBEAFE")],
        foreground=[("selected", COLOR_ACCENT)],
    )

    # Darker heading variant for the invoice history table
    style.configure(
        "History.Treeview.Heading",
        background=COLOR_ACCENT,
        foreground="#FFFFFF",
        font=(FONT_FAMILY, 9, "bold"),
        relief="flat",
        padding=(8, 8),
    )
    style.map("History.Treeview.Heading", background=[("active", COLOR_ACCENT)])

    # -----------------------------
    # Header bar
    # -----------------------------
    header = tk.Frame(root, bg=COLOR_ACCENT, height=64)
    header.pack(fill="x", side="top")
    header.pack_propagate(False)

    tk.Label(
        header,
        text="Invoice Generator",
        bg=COLOR_ACCENT,
        fg="#F8FAFC",
        font=FONT_HEADER,
    ).pack(side="left", padx=24)

    # -----------------------------
    # Content container
    # -----------------------------
    content = tk.Frame(root, bg=COLOR_BG)
    content.pack(fill="both", expand=True, padx=24, pady=20)


    def card(parent, **pack_kwargs):
        """Returns a white rounded-look card frame with padding."""
        outer = tk.Frame(parent, bg=COLOR_BORDER)
        outer.pack(**pack_kwargs)
        inner = tk.Frame(outer, bg=COLOR_SURFACE, padx=20, pady=16)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        return inner


    def rounded_rect_points(x1, y1, x2, y2, r):
        return [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]


    def rounded_button(parent, text, command, padx=16, pady=8, font=FONT_BUTTON, radius=10):
        """A blue, white-text, rounded-corner button with a soft drop-shadow."""
        metrics = tkfont.Font(font=font)
        text_w = metrics.measure(text)
        text_h = metrics.metrics("linespace")

        w = text_w + 2 * padx
        h = text_h + 2 * pady
        shadow_offset = 3

        parent_bg = parent.cget("bg")
        cv = tk.Canvas(
            parent, width=w + shadow_offset, height=h + shadow_offset,
            bg=parent_bg, highlightthickness=0, cursor="hand2",
        )

        cv.create_polygon(
            rounded_rect_points(shadow_offset, shadow_offset, w + shadow_offset, h + shadow_offset, radius),
            smooth=True, fill="#94A3B8", outline="#94A3B8",
        )
        rect_id = cv.create_polygon(
            rounded_rect_points(0, 0, w, h, radius),
            smooth=True, fill=COLOR_PRIMARY, outline=COLOR_PRIMARY,
        )
        cv.create_text(w / 2, h / 2, text=text, fill="#FFFFFF", font=font)

        cv.bind("<Button-1>", lambda e: command())
        cv.bind("<Enter>", lambda e: cv.itemconfig(rect_id, fill=COLOR_PRIMARY_HOVER, outline=COLOR_PRIMARY_HOVER))
        cv.bind("<Leave>", lambda e: cv.itemconfig(rect_id, fill=COLOR_PRIMARY, outline=COLOR_PRIMARY))

        return cv


    # -----------------------------
    # Customer card
    # -----------------------------
    customer_card = card(content, fill="x", pady=(0, 16))

    tk.Label(
        customer_card, text="Customer name", bg=COLOR_SURFACE,
        fg=COLOR_TEXT_MUTED, font=FONT_LABEL, anchor="w",
    ).grid(row=0, column=0, sticky="w")

    tk.Label(
        customer_card, text="Due date (dd/mm/yyyy, optional — defaults to Net 30)",
        bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=FONT_LABEL, anchor="w",
    ).grid(row=0, column=1, sticky="w", padx=(12, 0))

    customer_entry = tk.Entry(
        customer_card, font=FONT_BASE, relief="flat",
        bg="#F8FAFC", fg=COLOR_TEXT, highlightthickness=1,
        highlightbackground=COLOR_BORDER, highlightcolor=COLOR_PRIMARY,
        insertbackground=COLOR_TEXT,
    )
    customer_entry.grid(row=1, column=0, ipady=6, pady=(6, 0), sticky="ew")

    due_date_entry = tk.Entry(
        customer_card, font=FONT_BASE, relief="flat",
        bg="#F8FAFC", fg=COLOR_TEXT, highlightthickness=1,
        highlightbackground=COLOR_BORDER, highlightcolor=COLOR_PRIMARY,
        insertbackground=COLOR_TEXT,
    )
    due_date_entry.grid(row=1, column=1, ipady=6, pady=(6, 0), padx=(12, 0), sticky="ew")

    customer_card.grid_columnconfigure(0, weight=3)
    customer_card.grid_columnconfigure(1, weight=2)

    # -----------------------------
    # Line item entry card
    # -----------------------------
    item_card = card(content, fill="x", pady=(0, 16))

    tk.Label(
        item_card, text="Add line item", bg=COLOR_SURFACE,
        fg=COLOR_TEXT_MUTED, font=FONT_LABEL, anchor="w",
    ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))


    def styled_entry(parent, width):
        return tk.Entry(
            parent, width=width, font=FONT_BASE, relief="flat",
            bg="#F8FAFC", fg=COLOR_TEXT, highlightthickness=1,
            highlightbackground=COLOR_BORDER, highlightcolor=COLOR_PRIMARY,
            insertbackground=COLOR_TEXT,
        )


    tk.Label(item_card, text="Description", bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED,
             font=(FONT_FAMILY, 8)).grid(row=1, column=0, sticky="w")
    tk.Label(item_card, text="Qty", bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED,
             font=(FONT_FAMILY, 8)).grid(row=1, column=1, sticky="w", padx=(12, 0))
    tk.Label(item_card, text="Unit price", bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED,
             font=(FONT_FAMILY, 8)).grid(row=1, column=2, sticky="w", padx=(12, 0))

    description_entry = styled_entry(item_card, 38)
    description_entry.grid(row=2, column=0, ipady=5, sticky="ew")

    quantity_entry = styled_entry(item_card, 8)
    quantity_entry.grid(row=2, column=1, ipady=5, padx=(12, 0))

    price_entry = styled_entry(item_card, 12)
    price_entry.grid(row=2, column=2, ipady=5, padx=(12, 0))


    add_btn = rounded_button(item_card, "+ Add item", add_item, padx=16, pady=7)
    add_btn.grid(row=2, column=3, padx=(12, 0))

    item_card.grid_columnconfigure(0, weight=1)

    # -----------------------------
    # Items table card
    # -----------------------------
    table_card = card(content, fill="both", expand=True, pady=(0, 16))

    table_toolbar = tk.Frame(table_card, bg=COLOR_SURFACE)
    table_toolbar.pack(fill="x", pady=(0, 8))

    delete_btn = rounded_button(
        table_toolbar, "Delete selected", delete_selected_items,
        padx=12, pady=5, font=FONT_LABEL,
    )
    delete_btn.pack(side="right")

    edit_btn = rounded_button(
        table_toolbar, "Edit selected", edit_selected_item,
        padx=12, pady=5, font=FONT_LABEL,
    )
    edit_btn.pack(side="right", padx=(0, 8))

    columns = ("Description", "Qty", "Price", "Total")
    tree = ttk.Treeview(table_card, columns=columns, show="headings", height=10)

    for col in columns:
        tree.heading(col, text=col)
        anchor = "w" if col == "Description" else "center"
        tree.column(col, anchor=anchor, width=140 if col == "Description" else 100)

    tree.pack(fill="both", expand=True)
    tree.bind("<Delete>", lambda e: delete_selected_items())
    tree.bind("<Double-1>", edit_selected_item)

    # -----------------------------
    # Totals card
    # -----------------------------
    totals_card = card(content, fill="x")
    totals_inner = tk.Frame(totals_card, bg=COLOR_SURFACE)
    totals_inner.pack(anchor="e")

    subtotal_var = tk.StringVar(value="$0.00")
    discount_var = tk.StringVar(value="-$0.00")
    tax_var = tk.StringVar(value="$0.00")
    total_var = tk.StringVar(value="$0.00")


    def totals_row(label_text, var, row, emphasize=False):
        tk.Label(
            totals_inner, text=label_text, bg=COLOR_SURFACE,
            fg=COLOR_TEXT_MUTED if not emphasize else COLOR_TEXT,
            font=FONT_TOTAL if emphasize else FONT_BASE,
        ).grid(row=row, column=0, sticky="e", padx=(0, 24), pady=4)
        tk.Label(
            totals_inner, textvariable=var, bg=COLOR_SURFACE,
            fg=COLOR_PRIMARY if emphasize else COLOR_TEXT,
            font=FONT_TOTAL if emphasize else FONT_BASE,
            width=10, anchor="e",
        ).grid(row=row, column=1, sticky="e", pady=4)


    totals_row("Subtotal", subtotal_var, 0)

    tk.Label(
        totals_inner, text="Discount", bg=COLOR_SURFACE,
        fg=COLOR_TEXT_MUTED, font=FONT_BASE,
    ).grid(row=1, column=0, sticky="e", padx=(0, 24), pady=4)

    discount_input_frame = tk.Frame(totals_inner, bg=COLOR_SURFACE)
    discount_input_frame.grid(row=1, column=1, sticky="e", pady=4)

    discount_entry = tk.Entry(
        discount_input_frame, width=6, font=FONT_BASE, relief="flat",
        bg="#F8FAFC", fg=COLOR_TEXT, highlightthickness=1,
        highlightbackground=COLOR_BORDER, highlightcolor=COLOR_PRIMARY,
        insertbackground=COLOR_TEXT,
    )
    discount_entry.pack(side="left", ipady=3)
    discount_entry.bind("<KeyRelease>", lambda e: update_total())

    discount_unit_var = tk.StringVar(value="%")
    discount_unit = ttk.Combobox(
        discount_input_frame, textvariable=discount_unit_var,
        values=["%", "$"], width=2, state="readonly", font=FONT_BASE,
    )
    discount_unit.pack(side="left", padx=(4, 8))
    discount_unit.bind("<<ComboboxSelected>>", lambda e: update_total())

    tk.Label(
        discount_input_frame, textvariable=discount_var, bg=COLOR_SURFACE,
        fg=COLOR_TEXT_MUTED, font=FONT_BASE, width=8, anchor="e",
    ).pack(side="left")

    totals_row("Tax", tax_var, 2)
    tk.Frame(totals_inner, bg=COLOR_BORDER, height=1).grid(
        row=3, column=0, columnspan=2, sticky="ew", pady=8
    )
    totals_row("Grand total", total_var, 4, emphasize=True)

    # -----------------------------
    # Generate button (footer)
    # -----------------------------
    footer = tk.Frame(root, bg=COLOR_BG)
    footer.pack(fill="x", padx=24, pady=(0, 20))

    generate_btn = rounded_button(footer, "Generate PDF invoice", generate_invoice, padx=24, pady=12)
    generate_btn.pack(side="right")

    history_btn = rounded_button(footer, "View history", open_history_window, padx=16, pady=12)
    history_btn.pack(side="left")

    root.mainloop()