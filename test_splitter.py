"""Unit tests for Smart Expense Splitter."""

import unittest

from splitter import (
    build_upi_link,
    format_rupees,
    get_sample_trip,
    rupees_to_paise,
    settleDebts,
)

MEMBERS = [
    {"id": "a", "name": "Tushar"},
    {"id": "b", "name": "Udit"},
    {"id": "c", "name": "Sujal"},
    {"id": "d", "name": "Kamal"},
]


class TestSplitter(unittest.TestCase):
    def test_paise_conversion(self):
        self.assertEqual(rupees_to_paise("100"), 10000)
        self.assertEqual(rupees_to_paise("33.33"), 3333)
        self.assertEqual(rupees_to_paise("1,250.5"), 125050)
        for bad in ["", "0", "-10", "12.345", "abc"]:
            with self.assertRaises(ValueError):
                rupees_to_paise(bad)

    def test_format_rupees(self):
        self.assertEqual(format_rupees(0), "₹0.00")
        self.assertEqual(format_rupees(10050), "₹100.50")
        self.assertEqual(format_rupees(3334, signed=True), "+₹33.34")
        self.assertEqual(format_rupees(-3333, signed=True), "-₹33.33")

    def test_equal_split_rounding(self):
        expenses = [{"paidBy": "a", "amountPaise": 10000, "splitAmong": ["a", "b", "c"]}]
        balances, settlements = settleDebts(MEMBERS, expenses)

        self.assertEqual(balances, {"a": 6666, "b": -3333, "c": -3333, "d": 0})
        self.assertEqual(sum(balances.values()), 0)
        self.assertEqual(sum(s["amountPaise"] for s in settlements), 6666)

    def test_manual_split(self):
        expenses = [{"paidBy": "a", "amountPaise": 10000, "customSharesPaise": {"a": 2000, "b": 5000, "c": 3000}}]
        balances, settlements = settleDebts(MEMBERS, expenses)

        self.assertEqual(balances, {"a": 8000, "b": -5000, "c": -3000, "d": 0})
        self.assertEqual(sum(s["amountPaise"] for s in settlements), 8000)

    def test_sample_trip_settles_to_zero(self):
        trip = get_sample_trip()
        balances, settlements = settleDebts(trip["members"], trip["expenses"])

        self.assertEqual(sum(balances.values()), 0)
        self.assertLessEqual(len(settlements), len(trip["members"]) - 1)
        for s in settlements:
            balances[s["from"]] += s["amountPaise"]
            balances[s["to"]] -= s["amountPaise"]
        self.assertTrue(all(v == 0 for v in balances.values()))

    def test_upi_link(self):
        link = build_upi_link("Tushar", "tushar@okaxis", 3334, note="Chai")
        self.assertIn("pa=tushar@okaxis", link)
        self.assertIn("am=33.34", link)
        self.assertIn("cu=INR", link)


if __name__ == "__main__":
    unittest.main()
