"""FastAPI application for Smart Expense Splitter."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from splitter import (
    build_upi_link,
    format_rupees,
    generate_qr_data_uri,
    get_sample_trip,
    load_state,
    rupees_to_paise,
    save_state,
    settleDebts,
)

app = FastAPI(title="Smart Expense Splitter", version="1.0.0")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def _redirect_home(error: str | None = None) -> RedirectResponse:
    url = f"/?error={quote(error)}" if error else "/"
    return RedirectResponse(url=url, status_code=303)


def _build_view_context(state: dict[str, Any]) -> dict[str, Any]:
    members = state["members"]
    expenses = state["expenses"]
    member_map = {m["id"]: m for m in members}

    balances_paise, raw_settlements = settleDebts(members, expenses)

    balance_pills = []
    for m in members:
        bal = balances_paise.get(m["id"], 0)
        tone = "positive" if bal > 0 else ("negative" if bal < 0 else "neutral")
        balance_pills.append(
            {
                "member": m,
                "netPaise": bal,
                "formatted": format_rupees(bal, signed=True),
                "tone": tone,
            }
        )

    settlement_cards = []
    for s in raw_settlements:
        debtor = member_map[s["from"]]
        creditor = member_map[s["to"]]
        amount_paise = s["amountPaise"]
        creditor_upi = creditor.get("upiId", "").strip()
        upi_link = (
            build_upi_link(
                creditor_name=creditor["name"],
                creditor_upi=creditor_upi,
                amount_paise=amount_paise,
                note=f"Settle up: {debtor['name']} to {creditor['name']}",
            )
            if creditor_upi
            else None
        )
        qr_uri = generate_qr_data_uri(upi_link) if upi_link else None
        settlement_cards.append(
            {
                "fromMember": debtor,
                "toMember": creditor,
                "amountPaise": amount_paise,
                "formatted": format_rupees(amount_paise),
                "upiLink": upi_link,
                "qrDataUri": qr_uri,
            }
        )

    expense_rows = []
    total_spend_paise = 0
    for exp in reversed(expenses):
        if not exp.get("isSettlement", False):
            total_spend_paise += int(exp.get("amountPaise", 0))
        payer_name = member_map.get(exp["paidBy"], {}).get("name", "Unknown")
        split_names = [
            member_map[pid]["name"] for pid in exp.get("splitAmong", []) if pid in member_map
        ]
        expense_rows.append(
            {
                "id": exp["id"],
                "description": exp["description"],
                "formatted": format_rupees(int(exp["amountPaise"])),
                "paidByName": payer_name,
                "splitNames": split_names,
                "isSettlement": exp.get("isSettlement", False),
            }
        )

    return {
        "members": members,
        "expenses": expense_rows,
        "balances": balance_pills,
        "settlements": settlement_cards,
        "totalSpendFormatted": format_rupees(total_spend_paise),
        "expenseCount": sum(1 for e in expenses if not e.get("isSettlement", False)),
    }


@app.get("/", response_class=HTMLResponse)
def index(request: Request, error: str | None = None) -> HTMLResponse:
    state = load_state()
    ctx = _build_view_context(state)
    ctx["error"] = error
    return templates.TemplateResponse(request=request, name="index.html", context=ctx)


@app.get("/api/summary")
def api_summary() -> dict[str, Any]:
    """JSON summary of members, net balances (in paise), and simplified settlements."""
    state = load_state()
    balances, settlements = settleDebts(state["members"], state["expenses"])
    return {
        "members": state["members"],
        "balancesPaise": balances,
        "settlements": settlements,
    }


@app.post("/members")
def add_member(name: str = Form(...), upi_id: str = Form("")) -> RedirectResponse:
    clean_name = name.strip()
    if not clean_name:
        return _redirect_home("Member name cannot be empty.")

    state = load_state()
    if any(m["name"].lower() == clean_name.lower() for m in state["members"]):
        return _redirect_home(f"Member '{clean_name}' already exists.")

    state["members"].append(
        {
            "id": uuid.uuid4().hex[:8],
            "name": clean_name,
            "upiId": upi_id.strip(),
        }
    )
    save_state(state)
    return _redirect_home()


@app.post("/members/{member_id}/delete")
def delete_member(member_id: str) -> RedirectResponse:
    state = load_state()
    state["members"] = [m for m in state["members"] if m["id"] != member_id]
    cleaned_expenses = []
    for exp in state["expenses"]:
        if exp["paidBy"] == member_id:
            continue
        remaining_split = [pid for pid in exp.get("splitAmong", []) if pid != member_id]
        if remaining_split:
            exp["splitAmong"] = remaining_split
            cleaned_expenses.append(exp)
    state["expenses"] = cleaned_expenses
    save_state(state)
    return _redirect_home()


@app.post("/expenses")
def add_expense(
    description: str = Form(...),
    amount: str = Form(...),
    paid_by: str = Form(...),
    split_among: list[str] = Form(default=[]),
) -> RedirectResponse:
    clean_desc = description.strip()
    if not clean_desc:
        return _redirect_home("Expense description is required.")

    try:
        amount_paise = rupees_to_paise(amount)
    except ValueError as exc:
        return _redirect_home(str(exc))

    state = load_state()
    valid_ids = {m["id"] for m in state["members"]}
    if paid_by not in valid_ids:
        return _redirect_home("Select a valid payer.")

    participants = [pid for pid in split_among if pid in valid_ids]
    if not participants:
        return _redirect_home("Select at least one member to split the expense.")

    state["expenses"].append(
        {
            "id": uuid.uuid4().hex[:8],
            "description": clean_desc,
            "amountPaise": amount_paise,
            "paidBy": paid_by,
            "splitAmong": participants,
            "isSettlement": False,
        }
    )
    save_state(state)
    return _redirect_home()


@app.post("/expenses/{expense_id}/delete")
def delete_expense(expense_id: str) -> RedirectResponse:
    state = load_state()
    state["expenses"] = [e for e in state["expenses"] if e["id"] != expense_id]
    save_state(state)
    return _redirect_home()


@app.post("/settle")
def mark_settled(
    from_id: str = Form(...),
    to_id: str = Form(...),
    amount_paise: int = Form(...),
) -> RedirectResponse:
    if amount_paise <= 0 or from_id == to_id:
        return _redirect_home("Invalid settlement.")

    state = load_state()
    member_map = {m["id"]: m for m in state["members"]}
    if from_id not in member_map or to_id not in member_map:
        return _redirect_home("Member not found for settlement.")

    from_name = member_map[from_id]["name"]
    to_name = member_map[to_id]["name"]
    state["expenses"].append(
        {
            "id": uuid.uuid4().hex[:8],
            "description": f"Settled: {from_name} → {to_name}",
            "amountPaise": int(amount_paise),
            "paidBy": from_id,
            "splitAmong": [to_id],
            "isSettlement": True,
        }
    )
    save_state(state)
    return _redirect_home()


@app.post("/sample")
def load_sample() -> RedirectResponse:
    save_state(get_sample_trip())
    return _redirect_home()


@app.post("/reset")
def reset_all() -> RedirectResponse:
    save_state({"members": [], "expenses": []})
    return _redirect_home()
