import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from datetime import datetime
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

# Company Information
COMPANY_NAME = "Your Company Name"
COMPANY_ADDRESS = "123 Business Street"
COMPANY_PHONE = "+1 234 567 890"
COMPANY_EMAIL = "info@company.com"

TAX_RATE = Decimal("0.10")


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

    y = height - 50

    pdf.setFont("Helvetica-Bold", 20)
    pdf.drawString(50, y, COMPANY_NAME)

    y -= 20

    pdf.setFont("Helvetica", 10)
    pdf.drawString(50, y, COMPANY_ADDRESS)

    y -= 15
    pdf.drawString(50, y, COMPANY_PHONE)

    y -= 15
    pdf.drawString(50, y, COMPANY_EMAIL)

    y -= 40

    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(50, y, "INVOICE")

    y -= 20

    pdf.setFont("Helvetica", 10)

    pdf.drawString(
        50,
        y,
        f"Invoice #: {invoice_number}"
    )

    pdf.drawRightString(
        550,
        y,
        datetime.now().strftime("%d/%m/%Y")
    )

    y -= 25

    pdf.drawString(
        50,
        y,
        f"Bill To: {customer}"
    )

    y -= 40

    pdf.setFont("Helvetica-Bold", 10)

    pdf.drawString(50, y, "Description")
    pdf.drawString(250, y, "Qty")
    pdf.drawString(330, y, "Price")
    pdf.drawString(430, y, "Total")

    y -= 15

    pdf.line(50, y, 550, y)

    y -= 20

    pdf.setFont("Helvetica", 10)

    subtotal = Decimal("0")

    for item in items:

        pdf.drawString(50, y, item[0])
        pdf.drawString(250, y, str(item[1]))
        pdf.drawString(330, y, f"${item[2]:.2f}")
        pdf.drawString(430, y, f"${item[3]:.2f}")

        subtotal += item[3]

        y -= 20

    tax = cents(subtotal * TAX_RATE)
    total = subtotal + tax

    y -= 20

    pdf.line(300, y, 550, y)

    y -= 20

    pdf.drawString(350, y, f"Subtotal: ${subtotal:.2f}")

    y -= 20
    pdf.drawString(350, y, f"Tax (10%): ${tax:.2f}")

    y -= 20
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(350, y, f"TOTAL: ${total:.2f}")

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