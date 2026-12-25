#!/usr/bin/env python3
"""Tests for pricing_calc.py — stdlib unittest only.
Run: python3 -m unittest test_pricing_calc -v"""
import subprocess
import sys
import unittest

import pricing_calc as p


class TestNetExamples(unittest.TestCase):
    def test_regular_example(self):
        net = p.net_per_sale(39, 0.10, 0.50)
        self.assertAlmostEqual(net, 34.60, places=2)
        self.assertAlmostEqual(p.expected_net(net, 0.05), 32.87, places=2)

    def test_tax_included_base(self):
        # 39 incl. 15% tax -> base 33.91 before fees
        net = p.net_per_sale(39, 0.0, 0.0, tax_rate=0.15, tax_included=True)
        self.assertAlmostEqual(net, 33.91, places=2)

    def test_small_price_fee_share(self):
        # $3.85 at 10% + $0.50: fixed fee is 13%, total fees 23% (not a third)
        self.assertAlmostEqual(0.50 / 3.85, 0.13, places=2)
        net = p.net_per_sale(3.85, 0.10, 0.50)
        self.assertAlmostEqual((3.85 - net) / 3.85, 0.23, places=2)

    def test_break_even(self):
        self.assertEqual(p.break_even_units(500, 32.87), 16)
        self.assertIsNone(p.break_even_units(500, 0))
        self.assertIsNone(p.break_even_units(500, -1))


class TestPriceNeeded(unittest.TestCase):
    def test_inverse_exact(self):
        price = p.price_needed(500, 16, 0.10, 0.50, 0.05)
        self.assertAlmostEqual(price, 37.10526, places=5)
        exp = p.expected_net(p.net_per_sale(price, 0.10, 0.50), 0.05)
        self.assertAlmostEqual(exp * 16, 500.00, places=9)

    def test_inverse_with_refund_fee_and_tax(self):
        price = p.price_needed(500, 16, 0.10, 0.50, 0.05,
                               refund_fee=0.30, tax_rate=0.15, tax_included=True)
        exp = p.expected_net(
            p.net_per_sale(price, 0.10, 0.50, tax_rate=0.15, tax_included=True),
            0.05, refund_fee=0.30)
        self.assertAlmostEqual(exp * 16, 500.00, places=9)

    def test_units_zero(self):
        with self.assertRaises(ValueError):
            p.price_needed(500, 0, 0.10, 0.50, 0.05)


class TestCountryPrice(unittest.TestCase):
    def test_float_case_stays(self):
        # 19.9 * 0.1 == 1.99 in Python; must not jump to 2.99
        self.assertEqual(p.country_price(19.9, 0.1, 1.0, 0.99), 1.99)

    def test_endings(self):
        self.assertEqual(p.country_price(39, 0.92, 1.0, 0.99), 35.99)
        self.assertEqual(p.country_price(39, 0.92, 1.0, 0.95), 35.95)
        self.assertEqual(p.country_price(39, 55, 0.6, 0), 1287.0)
        self.assertEqual(p.country_price(39, 55, 0.6, 0.99), 1287.99)
        self.assertEqual(p.country_price(10, 1.02, 1.0, 0), 11.0)

    def test_validation(self):
        for args in [(39, 0), (39, -0.92), (39, 0.92, 0), (39, 0.92, -1),
                     (0, 0.92), (-39, 0.92)]:
            with self.assertRaises(ValueError, msg=str(args)):
                p.country_price(*args)
        with self.assertRaises(ValueError):
            p.country_price(39, 0.92, 1.0, 1.0)
        with self.assertRaises(ValueError):
            p.country_price(39, 0.92, 1.0, -0.01)


class TestBundle(unittest.TestCase):
    def test_discount(self):
        self.assertAlmostEqual(p.bundle_discount(39, [19, 19, 19]), 0.3158, places=4)

    def test_empty_and_zero(self):
        with self.assertRaises(ValueError):
            p.bundle_discount(39, [])
        with self.assertRaises(ValueError):
            p.bundle_discount(39, [0, 0])


class TestDecision(unittest.TestCase):
    def test_publish(self):
        self.assertEqual(p.price_decision(True, True, 10, 10, 0.05), "PUBLISH")

    def test_wait_missing_proof(self):
        d, reason = p.decision_with_reason(True, True, 0, 10, 0.05)
        self.assertEqual(d, "WAIT")
        self.assertIn("proof_sales 0 < 10", reason)

    def test_proof_waived_publishes(self):
        self.assertEqual(
            p.price_decision(True, True, 0, 10, 0.05, proof_waived=True), "PUBLISH")

    def test_live_dead_net_rolls_back(self):
        self.assertEqual(
            p.price_decision(False, True, 20, 10, 0.05, is_live=True), "ROLLBACK")
        # same numbers before publishing: WAIT, not ROLLBACK
        self.assertEqual(
            p.price_decision(False, True, 20, 10, 0.05, is_live=False), "WAIT")

    def test_refunds_and_support_roll_back(self):
        self.assertEqual(p.price_decision(True, True, 20, 10, 0.20), "ROLLBACK")
        self.assertEqual(
            p.price_decision(True, True, 20, 10, 0.05, support_ok=False), "ROLLBACK")

    def test_negative_proof_rejected(self):
        with self.assertRaises(ValueError):
            p.price_decision(True, True, -5, 10, 0.05)


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "pricing_calc.py", *args],
                              capture_output=True, text=True)

    def test_fx_zero_is_error_not_silence(self):
        r = self.run_cli("--price", "39", "--fx", "0")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--fx must be > 0", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_fx_negative_is_error(self):
        r = self.run_cli("--price", "39", "--fx", "-0.92")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)

    def test_fee_percent_guard(self):
        r = self.run_cli("--price", "39", "--fee-pct", "10")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("fraction", r.stderr)

    def test_full_run(self):
        r = self.run_cli("--price", "39", "--fee-pct", "0.10", "--fixed-fee", "0.50",
                         "--fx", "0.92", "--fx-date", "2026-12-25",
                         "--bundle-price", "39", "--singles", "19", "19", "19",
                         "--competitors-checked", "--proof-sales", "10")
        self.assertEqual(r.returncode, 0, r.stderr)
        for needle in ("34.60", "32.87", "16 sales", "35.99",
                       "Decision: PUBLISH", "31.6% off", "Cannibalisation"):
            self.assertIn(needle, r.stdout)


if __name__ == "__main__":
    unittest.main()
