"""Check the static library against the current templates without requiring Lean."""

import json
import unittest
from unittest.mock import patch

import benchmark
import lab
import lean_bridge
import maths
import repairs
import tinyproof
from tools import browser_certificates as certs


class BrowserCertificateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(certs.LIBRARY.read_text(encoding="utf-8"))
        cls.entries = {(r["id"], r["source"]): r["output"] for r in cls.data["entries"]}

    def test_exact_sources_and_audit_names(self):
        self.assertEqual(self.data["version"], benchmark.VERSION)
        self.assertEqual(len(self.entries), len(self.data["entries"]))
        candidates = [pair for group in certs.candidates().values() for pair in group]
        for pair, output in self.entries.items():
            with self.subTest(id=pair[0], source=pair[1]):
                self.assertIn(pair, candidates)
                self.assertNotRegex(pair[1], certs.FORBIDDEN)
                name = f"BrowserCert{candidates.index(pair)}.lab_result"
                self.assertTrue(lean_bridge._audited(name, output))
                self.assertEqual(len(output.splitlines()), 1)

    def test_every_example_has_a_first_choice_certificate(self):
        net = tinyproof.initial()
        for example in maths.EXAMPLES:
            p = maths.parse(example["expression"])
            with self.subTest(expression=p.normalized):
                witness = maths.search(p, 20)["witness"]
                if witness is not None:
                    self.assertIn(("refutation", repairs.refutation(p, witness)), self.entries)
                    for key in maths.STRATEGIES:
                        self.assertNotIn((key, lab.proof(p, key)), self.entries)
                else:
                    key = tinyproof.rank(net, p)[0]
                    self.assertIn((key, lab.proof(p, key)), self.entries)

    def test_benchmark_only_contains_successful_tactics(self):
        for row in json.loads(benchmark.DATASET.read_text(encoding="utf-8")):
            p = maths.parse(row["expression"])
            for key, expected in row["labels"].items():
                with self.subTest(expression=p.normalized, key=key):
                    self.assertEqual((key, lab.proof(p, key)) in self.entries, expected)

    def test_forbidden_candidates_never_reach_lean(self):
        with patch.object(lean_bridge, "_run") as run:
            for word in ("sorry", "sorryAx", "admit", "axiom", "unsafe", "native_decide"):
                with self.subTest(word=word), self.assertRaises(ValueError):
                    source = f"theorem lab_result : 1 = 1 := by {word}\n"
                    list(certs.batch([("decide", source)], 0))
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
