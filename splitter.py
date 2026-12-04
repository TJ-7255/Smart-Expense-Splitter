"""Core logic for Smart Expense Splitter: integer-paise math, debt simplification, and UPI QR generation."""

from __future__ import annotations

import base64
import heapq
import io
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import quote

try:
    import qrcode
except ImportError:  # Allows pure-logic unit tests to run even before pip install
    qrcode = None  # type: ignore[assignment]


DATA_FILE = Path(__file__).parent / "data.json"


def rupees_to_paise(amount_str: str) -> int:
    """Parse a rupee string (e.g. '125.50') into exact integer paise."""
    cleaned = amount_str.strip().replace(",", "")
    if not cleaned:
        raise ValueError("Amount is required.")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("Enter a valid numeric amount.") from exc

    if not dec.is_finite() or dec <= 0:
        raise ValueError("Amount must be greater than ₹0.")

    scaled = dec * 100
    if scaled != scaled.to_integral_value():
        raise ValueError("Amount can have at most 2 decimal places (paise).")

    return int(scaled)


def format_rupees(paise: int, signed: bool = False) -> str:
    """Format integer paise as a ₹ string. Division by 100 happens only here."""
    sign = ""
    if paise < 0:
        sign = "-"
        paise = -paise
    elif signed and paise > 0:
        sign = "+"

    rupees, rem_paise = divmod(paise, 100)
    return f"{sign}₹{rupees}.{rem_paise:02d}"


def settleDebts(
    members: list[dict[str, Any]],
    expenses: list[dict[str, Any]],
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    """Pure function: compute net balances (paid - owed) in paise and greedy min-cash-flow settlements."""
    balances: dict[str, int] = {m["id"]: 0 for m in members}

    for exp in expenses:
        payer = exp.get("paidBy")
        amount_paise = int(exp.get("amountPaise", 0))
        participants = [pid for pid in exp.get("splitAmong", []) if pid in balances]

        if payer not in balances or not participants or amount_paise <= 0:
            continue

        balances[payer] += amount_paise

        # Distribute uneven paise fairly so debits always sum to amountPaise.
        n = len(participants)
        base, rem = divmod(amount_paise, n)
        for idx, pid in enumerate(participants):
            share = base + (1 if idx < rem else 0)
            balances[pid] -= share

    # Max-heaps (negated amounts) to greedily match largest debtor with largest creditor.
    creditors: list[tuple[int, str]] = [
        (-bal, mid) for mid, bal in balances.items() if bal > 0
    ]
    debtors: list[tuple[int, str]] = [
        (bal, mid) for mid, bal in balances.items() if bal < 0
    ]
    heapq.heapify(creditors)
    heapq.heapify(debtors)

    settlements: list[dict[str, Any]] = []
    while debtors and creditors:
        neg_debt, debtor_id = heapq.heappop(debtors)
        neg_credit, creditor_id = heapq.heappop(creditors)

        debt = -neg_debt
        credit = -neg_credit
        transfer = min(debt, credit)

        settlements.append(
            {
                "from": debtor_id,
                "to": creditor_id,
                "amountPaise": transfer,
            }
        )

        if debt > transfer:
            heapq.heappush(debtors, (-(debt - transfer), debtor_id))
        if credit > transfer:
            heapq.heappush(creditors, (-(credit - transfer), creditor_id))

    return balances, settlements


def build_upi_link(
    creditor_name: str,
    creditor_upi: str,
    amount_paise: int,
    note: str = "Smart Expense Splitter",
) -> str:
    """Build a standard upi://pay deep link using integer paise formatted as rupees.paise."""
    rupees, rem_paise = divmod(amount_paise, 100)
    amount_str = f"{rupees}.{rem_paise:02d}"
    pa = quote(creditor_upi.strip(), safe="@._-")
    pn = quote(creditor_name.strip(), safe="")
    tn = quote(note.strip(), safe="")
    return f"upi://pay?pa={pa}&pn={pn}&am={amount_str}&cu=INR&tn={tn}"


def generate_qr_data_uri(payload: str) -> str | None:
    """Generate a base64 PNG data URI for the given UPI payload."""
    if qrcode is None:
        return None
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def get_sample_trip() -> dict[str, Any]:
    """Return a realistic college trip preset demonstrating debt simplification and odd-paise splits."""
    return {
        "members": [
            {"id": "m1", "name": "Aarav", "upiId": "aarav@okaxis"},
            {"id": "m2", "name": "Diya", "upiId": "diya@okicici"},
            {"id": "m3", "name": "Kabir", "upiId": "kabir@ybl"},
            {"id": "m4", "name": "Meera", "upiId": "meera@paytm"},
        ],
        "expenses": [
            {
                "id": "e1",
                "description": "Hostel Canteen Chai & Samosa",
                "amountPaise": 10000,  # ₹100.00 split 3 ways -> ₹33.34 + ₹33.33 + ₹33.33
                "paidBy": "m1",
                "splitAmong": ["m1", "m2", "m3"],
                "isSettlement": False,
            },
            {
                "id": "e2",
                "description": "Bus Tickets to Lonavala",
                "amountPaise": 180000,  # ₹1800.00 split 4 ways
                "paidBy": "m1",
                "splitAmong": ["m1", "m2", "m3", "m4"],
                "isSettlement": False,
            },
            {
                "id": "e3",
                "description": "Dhaba Dinner",
                "amountPaise": 124500,  # ₹1245.00 split 4 ways
                "paidBy": "m2",
                "splitAmong": ["m1", "m2", "m3", "m4"],
                "isSettlement": False,
            },
            {
                "id": "e4",
                "description": "Scooter Rental & Fuel",
                "amountPaise": 75000,  # ₹750.00 split 3 ways
                "paidBy": "m3",
                "splitAmong": ["m2", "m3", "m4"],
                "isSettlement": False,
            },
        ],
    }


def load_state(data_file: Path = DATA_FILE) -> dict[str, Any]:
    """Load persisted members and expenses from JSON, or return empty state."""
    if not data_file.exists():
        return {"members": [], "expenses": []}
    try:
        data = json.loads(data_file.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "members" in data and "expenses" in data:
            return data
    except (json.JSONDecodeError, OSError):
        pass
    return {"members": [], "expenses": []}


def save_state(state: dict[str, Any], data_file: Path = DATA_FILE) -> None:
    """Persist members and expenses to JSON."""
    data_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
