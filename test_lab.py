"""Exercise the local worker and online ranking without launching Lean."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
import unittest
from unittest.mock import patch

import lab
import maths
import strategy


def verdict(ok):
    return {"ok": ok, "output": "verified" if ok else "unsolved goals", "elapsed": 0.1}


class StrategyTests(unittest.TestCase):
    def test_shortlists(self):
        for expr, key in [("1 = 1", "decide"), ("a < b → a ≤ b", "omega"),
                          ("n^2 % 2 = n % 2", "parity"), ("a * b = b * a", "ring")]:
            with self.subTest(expr=expr):
                p = maths.parse(expr)
                order = strategy.rank(strategy.initial(), p)
                self.assertEqual(order[0], key)
                self.assertEqual(len(set(order)), len(order))
                self.assertLessEqual(set(order), set(maths.STRATEGIES))

    def test_unobserved_actions_do_not_train(self):
        model = strategy.initial()
        p = maths.parse("x = x")
        for labels in [[], [{"id": "refutation", "ok": True}]]:
            strategy.learn(model, p, labels)
            self.assertEqual(model, strategy.initial())

    def test_losses_use_predictions_from_before_each_update(self):
        p = maths.parse("a + 0 = a")
        model = strategy.initial()
        first, second, untouched = strategy.rank(model, p)[:3]
        labels = [{"id": first, "ok": False}, {"id": second, "ok": True}]
        initial = strategy.predictions(model, p)
        expected = dict.fromkeys(strategy.POLICIES, 0.0)
        for _ in range(3):
            scores = strategy.predictions(model, p)
            for name, row in scores.items():
                expected[name] += row[first]**2 + (1 - row[second])**2
            strategy.learn(model, p, labels)
            for name, loss in expected.items():
                self.assertAlmostEqual(model["loss"][name], loss)
        updated = strategy.predictions(model, p)
        self.assertEqual(updated["base"], initial["base"])
        for name in strategy.RATES:
            self.assertLess(updated[name][first], initial[name][first])
            self.assertGreater(updated[name][second], initial[name][second])
            self.assertEqual(updated[name][untouched], initial[name][untouched])
        self.assertEqual(model["leader"], min(expected, key=expected.get))
        self.assertEqual(strategy.rank(model, maths.parse("x + 0 = x"))[0], second)
        self.assertEqual(model["samples"], 6)
        self.assertEqual(model["generation"], 3)
        self.assertEqual(model["stats"][untouched], {"tried": 0, "won": 0})


class LabTests(unittest.TestCase):
    def setUp(self):
        detector = patch.object(lab.lean_bridge, "detect")
        verifier = patch.object(lab.lean_bridge, "verify")
        self.detect = detector.start()
        self.addCleanup(detector.stop)
        self.verify = verifier.start()
        self.addCleanup(verifier.stop)
        self.detect.return_value = {"available": True, "version": "test"}
        self.model = strategy.initial()
        self.stop = Event()

    def investigate(self, expression, limit=3, bound=5):
        return lab.investigate(maths.parse(expression), bound, limit, self.model,
                               lambda phase: None, self.stop)

    def test_no_lean_and_empty_domain(self):
        self.detect.return_value = {"available": False, "version": ""}
        for expr in ["n > 5 → n < 3", "n < n → n = 0", "n ≤ 5"]:
            with self.subTest(expr=expr):
                result = self.investigate(expr)
                self.assertEqual(result["status"], "open")
                self.assertIsNone(result["evidence"]["witness"])
                self.assertEqual(result["attempts"], [])
                self.assertFalse(result["source"])
        false = self.investigate("n < 5")
        self.assertEqual(false["status"], "refuted")
        self.assertEqual(false["evidence"]["witness"], {"n": 5})
        self.verify.assert_not_called()
        self.assertEqual(self.model, strategy.initial())

    def test_closed_refutation_does_not_train_the_prover(self):
        self.verify.return_value = verdict(True)
        result = self.investigate("1 = 2")
        self.assertEqual(result["status"], "refuted")
        self.assertEqual(result["evidence"]["witness"], {})
        self.assertIn("¬ (1 = 2)", result["source"])
        self.assertEqual(result["attempts"][0]["id"], "refutation")
        self.assertEqual(self.model, strategy.initial())

    def test_budget_and_early_success(self):
        self.assertEqual(self.investigate("n = n", limit=0)["status"], "open")
        self.assertEqual(self.investigate("n < 5", limit=0)["status"], "refuted")
        self.verify.assert_not_called()
        self.verify.side_effect = [verdict(False), verdict(False), verdict(True)]
        failed = self.investigate("n = n", limit=2)
        self.assertEqual(failed["status"], "open")
        self.assertEqual([a["id"] for a in failed["attempts"]], failed["order"][:2])
        self.assertFalse(failed["source"])
        success = self.investigate("n = n", limit=8)
        self.assertEqual(success["status"], "proved")
        self.assertEqual(len(success["attempts"]), 1)
        self.verify.assert_called_with(success["source"])
        self.assertEqual(self.model["samples"], 3)

    def test_stop_between_attempts(self):
        def finish_one(source):
            self.stop.set()
            return verdict(False)
        self.verify.side_effect = finish_one
        result = self.investigate("n = n")
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(self.verify.call_count, 1)
        self.assertEqual(self.model["samples"], 1)

    def test_worker_validates_whole_batch_before_starting(self):
        with TemporaryDirectory() as directory:
            worker = lab.Lab(Path(directory))
            for args in [([],), (["a=a", "?"],), (["n=n"] * 17,), (["x=x"], -1),
                         (["x=x"], 0, 9), (["x=x"], 0, True)]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    worker.start(*args)
            self.assertFalse(worker.status()["busy"])
            self.assertEqual(worker.state()["total"], 0)
            self.verify.assert_not_called()

    def run_batch(self, worker, expressions):
        worker.start(expressions)
        deadline = monotonic() + 10
        while worker.status()["busy"] and monotonic() < deadline:
            sleep(0.01)
        self.assertFalse(worker.status()["busy"])
        self.assertFalse(worker.status()["error"], worker.status()["error"])
        return worker.state()

    def test_sqlite_reopen_preserves_history_weights_and_order(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            self.verify.side_effect = [verdict(False), verdict(True), verdict(True)]
            worker = lab.Lab(path)
            first = self.run_batch(worker, ["a + 0 = a"])
            run = first["history"][0]
            self.assertEqual(run["status"], "proved")
            self.assertEqual(first["model"]["samples"], 2)
            with worker.db() as db:
                trained = worker.model(db)
            self.assertTrue(trained["weights"]["steady"])
            reopened = lab.Lab(path)
            with reopened.db() as db:
                self.assertEqual(reopened.model(db), trained)
            self.assertEqual(reopened.state()["history"], [run])
            second = self.run_batch(reopened, ["x + 0 = x"])
            self.assertEqual(second["total"], 2)
            newest, old = second["history"]
            self.assertEqual(old, run)
            self.assertEqual(newest["order"], run["next_order"])
            self.assertEqual(newest["generation"], 2)
            self.assertEqual(second["model"]["samples"], 3)
            self.assertEqual(reopened.status()["last"], newest["id"])


if __name__ == "__main__":
    unittest.main()
