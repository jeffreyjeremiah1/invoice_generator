import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from datetime import datetime
from pathlib import Path
import json
import random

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

FONT_FAMILY = "Segoe UI"
FONT_BASE = (FONT_FAMILY, 10)
FONT_LABEL = (FONT_FAMILY, 9, "bold")
FONT_HEADER = (FONT_FAMILY, 16, "bold")
FONT_TOTAL = (FONT_FAMILY, 13, "bold")
FONT_BUTTON = (FONT_FAMILY, 10, "bold")


# -----------------------------
# Invoice Generator
# -----------------------------

items = []

with open(Path(__file__).with_name("config.json")) as f:
    config = json.load(f)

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


def add_item():
    description = description_entry.get().strip()

    try:
        qty = Decimal(quantity_entry.get())
        price = Decimal(price_entry.get())
    except InvalidOperation:
        messagebox.showerror("Error", "Quantity and price must be numbers.")
        return

    if not description:
        messagebox.showerror("Error", "Description is required.")
        return

    if qty <= 0:
        messagebox.showerror("Error", "Quantity must be greater than 0.")
        return

    if price < 0:
        messagebox.showerror("Error", "Price cannot be negative.")
        return

    total = cents(qty * price)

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


def update_total():

    subtotal = sum((item[3] for item in items), Decimal("0"))
    tax = cents(subtotal * TAX_RATE)
    total = subtotal + tax

    subtotal_var.set(f"${subtotal:.2f}")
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

    invoice_number = random.randint(10000, 99999)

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
    pdf.drawRightString(width - margin, y, f"Date: {datetime.now().strftime('%d/%m/%Y')}")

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
    subtotal = Decimal("0")

    for i, item in enumerate(items):
        if y - row_height < content_bottom:
            y = new_page(with_table_header=True)
            pdf.setFont("Helvetica", 9)

        if i % 2 == 1:
            pdf.setFillColor(stripe)
            pdf.rect(margin, y - 6, width - 2 * margin, row_height, fill=1, stroke=0)

        pdf.setFillColor(text)
        pdf.drawString(col_desc + 6, y, item[0])
        pdf.drawString(col_qty, y, str(item[1]))
        pdf.drawString(col_price, y, f"${item[2]:.2f}")
        pdf.drawString(col_total, y, f"${item[3]:.2f}")

        subtotal += item[3]

        y -= row_height

    tax = cents(subtotal * TAX_RATE)
    total = subtotal + tax

    y -= 14

    # Payment info + totals need ~90pt; push to a fresh page if it won't fit.
    if y - 90 < content_bottom:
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

    messagebox.showinfo(
        "Success",
        f"Invoice saved as\n{filename}"
    )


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


# -----------------------------
# Customer card
# -----------------------------
customer_card = card(content, fill="x", pady=(0, 16))

tk.Label(
    customer_card, text="Customer name", bg=COLOR_SURFACE,
    fg=COLOR_TEXT_MUTED, font=FONT_LABEL, anchor="w",
).pack(fill="x")

customer_entry = tk.Entry(
    customer_card, width=50, font=FONT_BASE, relief="flat",
    bg="#F8FAFC", fg=COLOR_TEXT, highlightthickness=1,
    highlightbackground=COLOR_BORDER, highlightcolor=COLOR_PRIMARY,
    insertbackground=COLOR_TEXT,
)
customer_entry.pack(fill="x", ipady=6, pady=(6, 0))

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


def on_enter(e):
    add_btn.config(bg=COLOR_PRIMARY_HOVER)


def on_leave(e):
    add_btn.config(bg=COLOR_PRIMARY)


add_btn = tk.Button(
    item_card, text="+ Add item", command=add_item,
    bg=COLOR_PRIMARY, fg="#FFFFFF", font=FONT_BUTTON,
    activebackground=COLOR_PRIMARY_HOVER, activeforeground="#FFFFFF",
    relief="flat", bd=0, padx=16, pady=7, cursor="hand2",
)
add_btn.grid(row=2, column=3, padx=(12, 0))
add_btn.bind("<Enter>", on_enter)
add_btn.bind("<Leave>", on_leave)

item_card.grid_columnconfigure(0, weight=1)

# -----------------------------
# Items table card
# -----------------------------
table_card = card(content, fill="both", expand=True, pady=(0, 16))

table_toolbar = tk.Frame(table_card, bg=COLOR_SURFACE)
table_toolbar.pack(fill="x", pady=(0, 8))

delete_btn = tk.Button(
    table_toolbar, text="Delete selected", command=delete_selected_items,
    bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=FONT_LABEL,
    activebackground=COLOR_SURFACE, activeforeground=COLOR_TEXT,
    relief="flat", bd=0, cursor="hand2",
)
delete_btn.pack(side="right")

columns = ("Description", "Qty", "Price", "Total")
tree = ttk.Treeview(table_card, columns=columns, show="headings", height=10)

for col in columns:
    tree.heading(col, text=col)
    anchor = "w" if col == "Description" else "center"
    tree.column(col, anchor=anchor, width=140 if col == "Description" else 100)

tree.pack(fill="both", expand=True)
tree.bind("<Delete>", lambda e: delete_selected_items())

# -----------------------------
# Totals card
# -----------------------------
totals_card = card(content, fill="x")
totals_inner = tk.Frame(totals_card, bg=COLOR_SURFACE)
totals_inner.pack(anchor="e")

subtotal_var = tk.StringVar(value="$0.00")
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
totals_row("Tax", tax_var, 1)
tk.Frame(totals_inner, bg=COLOR_BORDER, height=1).grid(
    row=2, column=0, columnspan=2, sticky="ew", pady=8
)
totals_row("Grand total", total_var, 3, emphasize=True)

# -----------------------------
# Generate button (footer)
# -----------------------------
footer = tk.Frame(root, bg=COLOR_BG)
footer.pack(fill="x", padx=24, pady=(0, 20))

generate_btn = tk.Button(
    footer, text="Generate PDF invoice", command=generate_invoice,
    bg=COLOR_ACCENT, fg="#FFFFFF", font=FONT_BUTTON,
    activebackground="#1E293B", activeforeground="#FFFFFF",
    relief="flat", bd=0, padx=24, pady=12, cursor="hand2",
)
generate_btn.pack(side="right")

root.mainloop()