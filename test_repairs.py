import unittest

import lean_bridge
from maths import parse, search
from repairs import refutation, suggest


class RepairTests(unittest.TestCase):
    def variants(self, expr, bound=30):
        p = parse(expr)
        witness = search(p, bound)["witness"]
        rows = suggest(p, witness, bound)
        self.assertLessEqual(len(rows), 3)
        for row in rows:
            self.assertTrue(row["reason"])
            self.assertIsNone(search(parse(row["expression"]), min(bound, 12))["witness"])
        return [r["expression"] for r in rows]

    def test_subtraction_and_swapped_variable_order(self):
        expr = "a - b + b = a"
        self.assertEqual(self.variants(expr)[0], "b ≤ a → " + expr)
        src = refutation(parse(expr), {"b": 1, "a": 0})
        self.assertIn("contra (h 0 1)", src)

    def test_domain_and_parity(self):
        self.assertIn("n ≤ 5 → n^2 ≤ 4 * n + 5", self.variants("n^2 ≤ 4 * n + 5"))
        self.assertEqual(self.variants("n^2 % 2 = 0"), ["n % 2 = 0 → n^2 % 2 = 0"])
        self.assertEqual(self.variants("n % 2 = 0"), [])
        self.assertEqual(self.variants("1 = 2"), [])

    def test_empty_domain_and_counterexample_outside_sample(self):
        self.assertEqual(self.variants("n > 15 → n^2 < 19 * n + 21"), [])
        self.assertNotIn("n^2 ≤ 19 * n + 21", self.variants("n^2 < 19 * n + 21"))

    def test_bad_witnesses(self):
        p = parse("0 < n → n = 2")
        for witness in [{}, {"n": 0}, {"n": 2}, {"n": -1}, {"n": True}, {"n": "1\n#eval 0"}]:
            with self.assertRaises(ValueError):
                refutation(p, witness)

    def test_lean_refutations(self):
        if not lean_bridge.detect()["available"]:
            self.skipTest("Lean 4 is unavailable.")
        for expr in ["a - b + b = a", "a < b → b ≤ c → c ≤ a", "1 + 1 = 3"]:
            with self.subTest(expr=expr):
                p = parse(expr)
                source = refutation(p, search(p, 12)["witness"])
                result = lean_bridge.verify(source)
                self.assertTrue(result["ok"], result["output"])


if __name__ == "__main__":
    unittest.main()
