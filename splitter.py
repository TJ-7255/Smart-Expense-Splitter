"""Core logic for Smart Expense Splitter (integer-paise math, debt settlement, UPI QR)."""

import base64
import io
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import quote

try:
    import qrcode
except ImportError:
    qrcode = None


DATA_FILE = Path(__file__).parent / "data.json"


def rupees_to_paise(amount_str: str, allow_zero: bool = False) -> int:
    """Convert a rupee string like '125.50' into integer paise (12550)."""
    text = amount_str.strip().replace(",", "")
    if not text:
        if allow_zero:
            return 0
        raise ValueError("Amount is required.")

    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError("Enter a valid number.")

    if not value.is_finite() or value < 0 or (value == 0 and not allow_zero):
        raise ValueError("Amount must be greater than ₹0." if not allow_zero else "Amount cannot be negative.")

    paise = value * 100
    if paise != int(paise):
        raise ValueError("Use at most 2 decimal places.")
    return int(paise)


def format_rupees(paise: int, signed: bool = False) -> str:
    """Format integer paise as ₹. Division by 100 happens only here."""
    sign = ""
    if paise < 0:
        sign = "-"
        paise = -paise
    elif signed and paise > 0:
        sign = "+"

    rupees = paise // 100
    rem = paise % 100
    return f"{sign}₹{rupees}.{rem:02d}"


def settleDebts(members: list, expenses: list) -> tuple[dict, list]:
    """
    Pure function:
    1. Calculate each member's net balance (paid - owed) in integer paise.
    2. Match the largest debtor with the largest creditor until everyone is settled.
    """
    balances = {m["id"]: 0 for m in members}

    for exp in expenses:
        payer = exp.get("paidBy")
        amount = int(exp.get("amountPaise", 0))
        if payer not in balances or amount <= 0:
            continue

        # Manual (unequal) split
        custom = exp.get("customSharesPaise")
        if isinstance(custom, dict):
            shares = {pid: int(s) for pid, s in custom.items() if pid in balances and int(s) > 0}
            if shares and sum(shares.values()) == amount:
                balances[payer] += amount
                for pid, s in shares.items():
                    balances[pid] -= s
            continue

        # Equal split with fair 1-paise remainder distribution
        people = [pid for pid in exp.get("splitAmong", []) if pid in balances]
        if not people:
            continue

        balances[payer] += amount
        base = amount // len(people)
        extra = amount % len(people)
        for i, pid in enumerate(people):
            balances[pid] -= base + (1 if i < extra else 0)

    # Separate into people who owe (debtors) and people owed money (creditors)
    debtors = [[mid, -bal] for mid, bal in balances.items() if bal < 0]
    creditors = [[mid, bal] for mid, bal in balances.items() if bal > 0]

    settlements = []
    while debtors and creditors:
        debtors.sort(key=lambda x: x[1], reverse=True)
        creditors.sort(key=lambda x: x[1], reverse=True)

        debtor_id, debt = debtors[0]
        creditor_id, credit = creditors[0]
        pay = min(debt, credit)

        settlements.append({"from": debtor_id, "to": creditor_id, "amountPaise": pay})

        debtors[0][1] -= pay
        creditors[0][1] -= pay
        if debtors[0][1] == 0:
            debtors.pop(0)
        if creditors[0][1] == 0:
            creditors.pop(0)

    return balances, settlements


def build_upi_link(name: str, upi_id: str, amount_paise: int, note: str = "Expense Split") -> str:
    """Create a upi://pay link using exact rupees.paise from integer paise."""
    amount_str = f"{amount_paise // 100}.{amount_paise % 100:02d}"
    pa = quote(upi_id.strip(), safe="@._-")
    pn = quote(name.strip(), safe="")
    tn = quote(note.strip(), safe="")
    return f"upi://pay?pa={pa}&pn={pn}&am={amount_str}&cu=INR&tn={tn}"


def generate_qr_data_uri(text: str):
    """Generate a base64 PNG QR code for a UPI link."""
    if qrcode is None:
        return None
    img = qrcode.make(text)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def get_sample_trip() -> dict:
    """Sample trip preset with 4 friends and 4 expenses."""
    return {
        "members": [
            {"id": "m1", "name": "Tushar", "upiId": "tushar7255@ibl"},
            {"id": "m2", "name": "Udit", "upiId": "bishtudit19-1@okaxis"},
            {"id": "m3", "name": "Sujal", "upiId": "sujaleither@oksbi"},
            {"id": "m4", "name": "Kamal", "upiId": "kamaljoshi13524-1@okicici"},
        ],
        "expenses": [
            {"id": "e1", "description": "Canteen Chai & Samosa", "amountPaise": 10000, "paidBy": "m1", "splitAmong": ["m1", "m2", "m3"], "isSettlement": False},
            {"id": "e2", "description": "Bus Tickets", "amountPaise": 180000, "paidBy": "m1", "splitAmong": ["m1", "m2", "m3", "m4"], "isSettlement": False},
            {"id": "e3", "description": "Dhaba Dinner", "amountPaise": 124500, "paidBy": "m2", "splitAmong": ["m1", "m2", "m3", "m4"], "isSettlement": False},
            {"id": "e4", "description": "Scooter & Fuel", "amountPaise": 75000, "paidBy": "m3", "splitAmong": ["m2", "m3", "m4"], "isSettlement": False},
        ],
    }


def load_state() -> dict:
    """Read saved members and expenses from data.json."""
    if not DATA_FILE.exists():
        return {"members": [], "expenses": []}
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if "members" in data and "expenses" in data:
            return data
    except (json.JSONDecodeError, OSError):
        pass
    return {"members": [], "expenses": []}


def save_state(state: dict) -> None:
    """Save members and expenses to data.json."""
    DATA_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
