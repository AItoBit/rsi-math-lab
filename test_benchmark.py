"""Fixture invariants and fail-closed handling of Lean batch diagnostics."""
from collections import Counter
import json
from types import SimpleNamespace
import unittest

import benchmark
import maths
import strategy


class FixtureTests(unittest.TestCase):
    def test_splits_and_labels(self):
        rows = json.loads(benchmark.DATASET.read_text(encoding="utf-8"))
        self.assertEqual(Counter(r["split"] for r in rows),
                         {"train": 20, "validation": 10, "test": 10})
        seen = set()
        for r, (split, p) in zip(rows, benchmark.problems(), strict=True):
            with self.subTest(expression=p.normalized):
                self.assertEqual((r["split"], r["expression"]), (split, p.normalized))
                canonical = p.normalized.translate(str.maketrans("".join(p.variables),
                                                               "abc"[:len(p.variables)]))
                self.assertNotIn(canonical, seen)
                seen.add(canonical)
                self.assertEqual(list(r["labels"]), strategy.shortlist(p))
                self.assertTrue(all(type(v) is bool for v in r["labels"].values()))
                self.assertTrue(any(r["labels"].values()))
                self.assertIsNone(maths.search(p, 8)["witness"])

    def test_reference_first_choice(self):
        rows = json.loads(benchmark.DATASET.read_text(encoding="utf-8"))
        hits = Counter(r["split"] for r in rows if next(iter(r["labels"].values())))
        self.assertEqual(hits, {"train": 12, "validation": 6, "test": 6})


def report(line, data, severity="information"):
    return json.dumps(dict(pos={"line": line}, data=data, severity=severity))


class DiagnosticTests(unittest.TestCase):
    spans = {"probe_0": (1, 4), "probe_1": (5, 9)}
    accepted = report(4, "'probe_0' depends on axioms: [propext]")
    failed = report(9, "'probe_1' depends on axioms: [sorryAx]")
    error = report(7, "unsolved goals", "error")

    def read(self, messages, code=1):
        result = SimpleNamespace(returncode=code, stdout="\n".join(messages))
        return benchmark._read(result, self.spans)

    def test_errors_are_local_and_message_order_is_irrelevant(self):
        self.assertEqual(self.read([self.failed, self.accepted, self.error]), [True, False])
        recovery = report(9, "'probe_1' depends on axioms: [probe_1]")
        self.assertEqual(self.read([self.error, self.accepted, recovery]), [True, False])

    def test_incomplete_or_unexpected_output_aborts(self):
        normal = [self.accepted, self.failed, self.error]
        for messages, code in [
                (normal, 2), (normal, 0), (normal[:1], 0), (normal[:2], 0),
                (normal + [self.accepted], 1),
                (normal + [report(10, "unknown", "error")], 1),
                ([self.accepted, report(9, "'probe_1' depends on axioms: [bad]")], 0),
                ([self.accepted, report(9, "'probe_0' depends on axioms: [propext]")], 0)]:
            with self.subTest(messages=messages, code=code), self.assertRaises(RuntimeError):
                self.read(messages, code)


if __name__ == "__main__":
    unittest.main()
