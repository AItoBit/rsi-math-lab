import unittest
from textwrap import indent

import lean_bridge
from maths import EXAMPLES, STRATEGIES, parse, search


class ParserTests(unittest.TestCase):
    def test_normalization_and_binders(self):
        p = parse(" (b <= a) -> (a − b) + b == a ")
        self.assertEqual(p.variables, ["b", "a"])
        self.assertEqual(p.statement, "∀ (b a : Nat), b ≤ a → a - b + b = a")
        self.assertIn("hypothesis", p.features)
        q = parse("((x + y)² = x ** 2 + 2 × x · y + y^2)")
        self.assertEqual(q.normalized, "(x + y)^2 = x^2 + 2 * x * y + y^2")
        self.assertIn("nonlinear", q.features)

    def test_precedence_and_associativity(self):
        for expression in ("1 + 2 * 3^2 = 19", "12 % 5 * 2 = 4", "2 * (3 % 5) = 6",
                           "1 - 2 + 3 = 3", "7 - (6 - 4) = 5", "(2^3)^2 = 64",
                           "0^0 = 1", "3 != 4", "4 >= 4", "1 < 3 => 2 > 1"):
            with self.subTest(expression=expression):
                p = parse(expression)
                self.assertEqual(p.statement, parse(p.normalized).statement)
                self.assertIsNone(search(p, 0)["witness"])

    def test_reject_invalid_or_unsafe_syntax(self):
        for text in (None, 42, "", " ", "(", "(a = a", "a) = (a", "a + = a", "a a = b",
                     "a = -1", "a = b = c", "a < b →", "n = n\n#eval 1", "x = x --",
                     "by decide", "m = m; import Lean", "__import__('os')", "n = ²", "٣=3",
                     "(x = y → y = z) → x = z", "n^2^3 = n", "n = 3 / 2", "2x = 0"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)

    def test_limits(self):
        for text in ("a + b = c + x", "n^n = 1", "n^7 = 0", "n % m = 1", "n % 0 = 3",
                     "n % 1001 = 1", "10001 = 0", "((10000^6)^6)^6 = 1",
                     "1=2→" * 4 + "x=x", "x+" * 41 + "x=x", " " * 201 + "x=x"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)
        for bad in (-1, 101, 2.5, None, "3", True):
            with self.subTest(bound=bad), self.assertRaises(ValueError):
                search(parse("x = x"), bad)


class SearchTests(unittest.TestCase):
    def test_closed_false_statement_has_empty_assignment(self):
        self.assertEqual(search(parse("0 = 1"), 100),
                         {"witness": {}, "checked": 1, "lhs": 0, "rhs": 1})

    def test_subtraction_and_implication(self):
        self.assertEqual(search(parse("a - b + b = a"), 10),
                         {"witness": {"a": 0, "b": 1}, "checked": 2, "lhs": 1, "rhs": 0})
        self.assertIsNone(search(parse("a ≥ b → a - b + b = a"), 10)["witness"])
        self.assertEqual(search(parse("x > 1 → x ≠ 2 → x < 3"), 4)["witness"], {"x": 3})

    def test_finite_box_includes_endpoints(self):
        p = parse("n^2 ≤ 4 * n + 5")
        self.assertEqual(search(p, 5), {"witness": None, "checked": 6, "lhs": None, "rhs": None})
        self.assertEqual(search(p, 6), {"witness": {"n": 6}, "checked": 7, "lhs": 36, "rhs": 29})
        self.assertEqual(search(parse("a ≤ b → b ≤ c → a ≤ c"), 10)["checked"], 11**3)

    def test_catalogue(self):
        for i, example in enumerate(EXAMPLES):
            with self.subTest(example=example):
                result = search(parse(example["expression"]), 12)
                self.assertEqual(result["witness"] is not None, i in {5, 6})

    def test_positive_examples_in_lean(self):
        if not lean_bridge.detect()["available"]:
            self.skipTest("Lean 4 is unavailable")
        tactics = ["ring", "ac", "omega", "parity", "parity", None, None,
                   "induction", "induction", "omega", "decide"]
        self.assertEqual(len(tactics), len(EXAMPLES))
        lines = ["set_option linter.unusedSimpArgs false"]
        for i, tactic in enumerate(tactics):
            if tactic:
                p = parse(EXAMPLES[i]["expression"])
                lines.extend([f"theorem claim{i} : {p.statement} := by",
                              indent(STRATEGIES[tactic]["tactic"], "  "), f"#print axioms claim{i}"])
        result = lean_bridge.verify("\n".join(lines))
        self.assertTrue(result["ok"], result["output"])


if __name__ == "__main__":
    unittest.main()
