"""FastAPI web server for Smart Expense Splitter."""

import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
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

app = FastAPI(title="Smart Expense Splitter")
FRONTEND_DIR = Path(__file__).parent / "frontend"
app.mount("/frontend", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")
templates = Jinja2Templates(directory=str(FRONTEND_DIR))


def go_home(error: str = None) -> RedirectResponse:
    url = f"/?error={quote(error)}" if error else "/"
    return RedirectResponse(url=url, status_code=303)


@app.get("/", response_class=HTMLResponse)
def index(request: Request, error: str = None):
    state = load_state()
    members = state["members"]
    expenses = state["expenses"]
    by_id = {m["id"]: m for m in members}

    balances_paise, raw_settlements = settleDebts(members, expenses)

    # Format net balance pills
    balances = []
    for m in members:
        bal = balances_paise.get(m["id"], 0)
        tone = "positive" if bal > 0 else ("negative" if bal < 0 else "neutral")
        balances.append({
            "member": m,
            "netPaise": bal,
            "formatted": format_rupees(bal, signed=True),
            "tone": tone,
        })

    # Build settlement cards with UPI links and QR codes
    settlements = []
    for s in raw_settlements:
        debtor = by_id[s["from"]]
        creditor = by_id[s["to"]]
        amount = s["amountPaise"]
        upi_id = creditor.get("upiId", "").strip()
        upi_link = build_upi_link(creditor["name"], upi_id, amount, f"{debtor['name']} to {creditor['name']}") if upi_id else None
        settlements.append({
            "fromMember": debtor,
            "toMember": creditor,
            "amountPaise": amount,
            "formatted": format_rupees(amount),
            "upiLink": upi_link,
            "qrDataUri": generate_qr_data_uri(upi_link) if upi_link else None,
        })

    # Format expense log & doughnut chart data
    expense_rows = []
    total_spend = 0
    chart_labels = []
    chart_values = []
    for exp in reversed(expenses):
        amt = int(exp.get("amountPaise", 0))
        if not exp.get("isSettlement"):
            total_spend += amt
            chart_labels.append(exp["description"])
            chart_values.append(amt)

        custom = exp.get("customSharesPaise")
        breakdown = []
        if isinstance(custom, dict):
            breakdown = [f"{by_id[pid]['name']}: {format_rupees(int(sh))}" for pid, sh in custom.items() if pid in by_id and int(sh) > 0]

        expense_rows.append({
            "id": exp["id"],
            "description": exp["description"],
            "formatted": format_rupees(amt),
            "paidByName": by_id.get(exp["paidBy"], {}).get("name", "Unknown"),
            "splitNames": [by_id[pid]["name"] for pid in exp.get("splitAmong", []) if pid in by_id],
            "isSettlement": exp.get("isSettlement", False),
            "isManual": bool(breakdown),
            "manualBreakdown": breakdown,
        })

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "members": members,
            "expenses": expense_rows,
            "balances": balances,
            "settlements": settlements,
            "totalSpendFormatted": format_rupees(total_spend),
            "expenseCount": len(chart_labels),
            "chartLabels": chart_labels,
            "chartValuesPaise": chart_values,
            "error": error,
        },
    )


@app.post("/members")
def add_member(name: str = Form(...), upi_id: str = Form("")):
    clean = name.strip()
    if not clean:
        return go_home("Member name cannot be empty.")

    state = load_state()
    if any(m["name"].lower() == clean.lower() for m in state["members"]):
        return go_home(f"Member '{clean}' already exists.")

    state["members"].append({"id": uuid.uuid4().hex[:8], "name": clean, "upiId": upi_id.strip()})
    save_state(state)
    return go_home()


@app.post("/members/{member_id}/delete")
def delete_member(member_id: str):
    state = load_state()
    state["members"] = [m for m in state["members"] if m["id"] != member_id]

    kept_expenses = []
    for exp in state["expenses"]:
        if exp["paidBy"] == member_id or member_id in exp.get("customSharesPaise", {}):
            continue
        exp["splitAmong"] = [pid for pid in exp.get("splitAmong", []) if pid != member_id]
        if exp["splitAmong"]:
            kept_expenses.append(exp)

    state["expenses"] = kept_expenses
    save_state(state)
    return go_home()


@app.post("/expenses")
async def add_expense(request: Request):
    form = await request.form()
    desc = str(form.get("description", "")).strip()
    if not desc:
        return go_home("Expense description is required.")

    try:
        amount = rupees_to_paise(str(form.get("amount", "")))
    except ValueError as exc:
        return go_home(str(exc))

    state = load_state()
    valid_ids = {m["id"] for m in state["members"]}
    paid_by = str(form.get("paid_by", ""))
    if paid_by not in valid_ids:
        return go_home("Select a valid payer.")

    mode = str(form.get("split_mode", "equal"))
    if mode == "manual":
        shares = {}
        for m in state["members"]:
            try:
                share = rupees_to_paise(str(form.get(f"custom_share_{m['id']}", "")), allow_zero=True)
            except ValueError as exc:
                return go_home(f"{m['name']}: {exc}")
            if share > 0:
                shares[m["id"]] = share

        if not shares:
            return go_home("Enter at least one share.")
        if sum(shares.values()) != amount:
            return go_home(f"Manual split ({format_rupees(sum(shares.values()))}) must equal {format_rupees(amount)}.")

        state["expenses"].append({
            "id": uuid.uuid4().hex[:8],
            "description": desc,
            "amountPaise": amount,
            "paidBy": paid_by,
            "splitAmong": list(shares.keys()),
            "customSharesPaise": shares,
            "isSettlement": False,
        })
    else:
        people = [str(x) for x in form.getlist("split_among") if str(x) in valid_ids]
        if not people:
            return go_home("Select at least one member to split with.")

        state["expenses"].append({
            "id": uuid.uuid4().hex[:8],
            "description": desc,
            "amountPaise": amount,
            "paidBy": paid_by,
            "splitAmong": people,
            "isSettlement": False,
        })

    save_state(state)
    return go_home()


@app.post("/expenses/{expense_id}/delete")
def delete_expense(expense_id: str):
    state = load_state()
    state["expenses"] = [e for e in state["expenses"] if e["id"] != expense_id]
    save_state(state)
    return go_home()


@app.post("/settle")
def mark_settled(from_id: str = Form(...), to_id: str = Form(...), amount_paise: int = Form(...)):
    if amount_paise <= 0 or from_id == to_id:
        return go_home("Invalid settlement.")

    state = load_state()
    by_id = {m["id"]: m for m in state["members"]}
    if from_id not in by_id or to_id not in by_id:
        return go_home("Member not found.")

    state["expenses"].append({
        "id": uuid.uuid4().hex[:8],
        "description": f"Settled: {by_id[from_id]['name']} → {by_id[to_id]['name']}",
        "amountPaise": int(amount_paise),
        "paidBy": from_id,
        "splitAmong": [to_id],
        "isSettlement": True,
    })
    save_state(state)
    return go_home()


@app.post("/sample")
def load_sample():
    save_state(get_sample_trip())
    return go_home()


@app.post("/reset")
def reset_all():
    save_state({"members": [], "expenses": []})
    return go_home()
