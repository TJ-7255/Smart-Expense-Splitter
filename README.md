# Smart Expense Splitter (Python + FastAPI)

A lightweight web app for college trips and hostel sharing that logs expenses in `₹`, calculates net balances in **integer paise**, simplifies messy debts into the fewest payments, and generates `upi://pay` links and scannable QR codes.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser (or `/docs` for FastAPI's interactive API docs).

## Run Unit Tests

```bash
python3 -m unittest test_splitter.py -v
```

## Viva Talking Points
1. **Why integer paise (`amountPaise`) instead of `float`?**  
   Binary floating-point numbers cannot represent decimals like `0.1` or `33.33` exactly, causing 1-paise drift over multiple splits. Storing `₹100.00` as `10000` paise guarantees exact arithmetic; we divide by `100` only when formatting `₹` for display.
2. **How are uneven splits like `₹100 / 3` handled?**  
   Using `divmod(10000, 3)` → `3333` base paise with remainder `1`. The remainder `1` paise is distributed to the first participant (`3334 + 3333 + 3333 = 10000`), preserving the zero-sum invariant.
3. **How does `settleDebts(members, expenses)` minimize payments?**  
   It computes each person's net balance (`paid - owed`), then uses max-heaps to greedily match the largest debtor with the largest creditor for `min(debt, credit)` until all balances reach `0` (at most `N - 1` transactions for `N` people).
4. **How do UPI deep links and QR codes work?**  
   Each settlement builds `upi://pay?pa=<upi_id>&pn=<name>&am=<rupees.paise>&cu=INR&tn=<note>` and encodes it into a PNG QR code using `qrcode[pil]`.
