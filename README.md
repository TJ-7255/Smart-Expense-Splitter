# Smart Expense Splitter

A lightweight FastAPI web application for splitting group expenses in `₹`, calculating exact net balances in integer paise, minimizing settlement transfers, and generating `upi://pay` links and scannable QR codes.

## Features

- **Exact Integer-Paise Accounting**: Converts all `₹` amounts to integer paise (`amountPaise`) using `Decimal` to avoid floating-point rounding drift.
- **Equal & Manual Splits**: Supports equal splitting with fair 1-paise remainder distribution (e.g., `₹100.00 / 3` → `₹33.34 + ₹33.33 + ₹33.33`) as well as manual/unequal `₹` splits.
- **Debt Simplification**: Uses a greedy min-cash-flow algorithm (`settleDebts`) to match the largest debtor with the largest creditor, reducing settlements to at most $N - 1$ payments.
- **UPI Deep Links & QR Codes**: Generates `upi://pay` links and PNG QR codes for every settlement when the recipient has a UPI ID.
- **Spending Breakdown Chart**: Interactive Chart.js doughnut chart showing each expense's share of total trip spend.
- **Sample Trip & Reset**: One-click preset data for quick testing, plus JSON persistence (`data.json`).

## Tech Stack

- **Backend**: Python, FastAPI, Uvicorn, Jinja2
- **QR Generation**: `qrcode[pil]`
- **Frontend**: HTML, Tailwind CSS, Chart.js, vanilla JavaScript

## Getting Started

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser (API docs are available at `/docs`).

## Running Tests

```bash
python3 -m unittest test_splitter.py -v
```

## How It Works

1. **Money Representation**: Inputs are parsed with `decimal.Decimal` and stored as integer paise (`₹125.50` → `12550`). Division by `100` is performed only when formatting `₹` strings for display.
2. **Net Balances & Settlement**: `settleDebts(members, expenses)` computes each member's net balance (`paid - owed`), separates debtors and creditors into sorted lists, and repeatedly settles `min(debt, credit)` between the largest debtor and largest creditor.
3. **UPI Integration**: Each settlement card builds a `upi://pay?pa=<upi_id>&pn=<name>&am=<amount>&cu=INR&tn=<note>` URI and encodes it as a base64 PNG QR code.

## Project Structure

```text
├── main.py             # FastAPI routes and form handlers
├── splitter.py         # Paise math, settleDebts(), UPI/QR helpers, JSON storage
├── frontend/
│   ├── index.html      # Single-page UI
│   ├── styles.css      # Custom styles
│   └── app.js          # Client-side interactions and chart
├── test_splitter.py    # Unit tests
└── requirements.txt    # Python dependencies
```
