"""Unit tests for Smart Expense Splitter integer-paise math and debt simplification."""

import copy
import unittest

from splitter import (
    build_upi_link,
    format_rupees,
    get_sample_trip,
    rupees_to_paise,
    settleDebts,
)


class TestSplitterEngine(unittest.TestCase):
    def test_rupees_to_paise_exact(self) -> None:
        self.assertEqual(rupees_to_paise("100"), 10000)
        self.assertEqual(rupees_to_paise("33.33"), 3333)
        self.assertEqual(rupees_to_paise("0.01"), 1)
        self.assertEqual(rupees_to_paise("1,250.5"), 125050)

    def test_rupees_to_paise_validation(self) -> None:
        for bad in ["", "0", "-10", "12.345", "abc"]:
            with self.assertRaises(ValueError):
                rupees_to_paise(bad)

    def test_format_rupees(self) -> None:
        self.assertEqual(format_rupees(0), "₹0.00")
        self.assertEqual(format_rupees(0, signed=True), "₹0.00")
        self.assertEqual(format_rupees(10050), "₹100.50")
        self.assertEqual(format_rupees(3334, signed=True), "+₹33.34")
        self.assertEqual(format_rupees(-3333, signed=True), "-₹33.33")

    def test_uneven_split_conservation_and_purity(self) -> None:
        members = [
            {"id": "a", "name": "Aarav", "upiId": "a@okaxis"},
            {"id": "b", "name": "Diya", "upiId": "b@okaxis"},
            {"id": "c", "name": "Kabir", "upiId": "c@okaxis"},
        ]
        expenses = [
            {
                "id": "e1",
                "description": "Chai",
                "amountPaise": 10000,  # ₹100.00 split 3 ways
                "paidBy": "a",
                "splitAmong": ["a", "b", "c"],
            }
        ]
        members_copy = copy.deepcopy(members)
        expenses_copy = copy.deepcopy(expenses)

        balances, settlements = settleDebts(members, expenses)

        # Inputs must not be mutated.
        self.assertEqual(members, members_copy)
        self.assertEqual(expenses, expenses_copy)

        # Total net balance must always be zero.
        self.assertEqual(sum(balances.values()), 0)
        # Aarav paid 10000 and owes 3334 -> +6666; Diya owes 3333; Kabir owes 3333.
        self.assertEqual(balances["a"], 6666)
        self.assertEqual(balances["b"], -3333)
        self.assertEqual(balances["c"], -3333)
        self.assertEqual(sum(s["amountPaise"] for s in settlements), 6666)

    def test_greedy_min_cash_flow_sample_trip(self) -> None:
        trip = get_sample_trip()
        balances, settlements = settleDebts(trip["members"], trip["expenses"])

        self.assertEqual(sum(balances.values()), 0)
        self.assertLessEqual(len(settlements), len(trip["members"]) - 1)

        # Applying all settlements should zero out every member's balance.
        settled = dict(balances)
        for s in settlements:
            settled[s["from"]] += s["amountPaise"]
            settled[s["to"]] -= s["amountPaise"]
        self.assertTrue(all(v == 0 for v in settled.values()))

    def test_manual_unequal_split(self) -> None:
        members = [
            {"id": "a", "name": "Aarav", "upiId": "a@okaxis"},
            {"id": "b", "name": "Diya", "upiId": "b@okaxis"},
            {"id": "c", "name": "Kabir", "upiId": "c@okaxis"},
        ]
        expenses = [
            {
                "id": "e1",
                "description": "Custom Dinner",
                "amountPaise": 10000,  # ₹100.00
                "paidBy": "a",
                "splitAmong": ["a", "b", "c"],
                "customSharesPaise": {"a": 2000, "b": 5000, "c": 3000},
            }
        ]
        balances, settlements = settleDebts(members, expenses)
        self.assertEqual(sum(balances.values()), 0)
        self.assertEqual(balances["a"], 8000)
        self.assertEqual(balances["b"], -5000)
        self.assertEqual(balances["c"], -3000)
        self.assertEqual(sum(s["amountPaise"] for s in settlements), 8000)

    def test_build_upi_link(self) -> None:
        link = build_upi_link("Aarav", "aarav@okaxis", 3334, note="Chai split")
        self.assertTrue(link.startswith("upi://pay?"))
        self.assertIn("pa=aarav@okaxis", link)
        self.assertIn("am=33.34", link)
        self.assertIn("cu=INR", link)


if __name__ == "__main__":
    unittest.main()
