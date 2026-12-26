"""Tests for numerical self-editing, data separation and local persistence."""
from copy import deepcopy
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import lab
import maths
import tinyproof as tp


class WeightTests(unittest.TestCase):
    def test_edit_changes_both_heads_and_rollback_is_exact(self):
        net = tp.initial()
        original = deepcopy(net["weights"])
        event = tp.train(net)
        self.assertTrue(event["accepted"])
        self.assertNotEqual(original[:tp.N], net["weights"][:tp.N])
        self.assertNotEqual(original[tp.N:], net["weights"][tp.N:])
        norm = sqrt(sum((x-y)**2 for row, updated in zip(original, net["weights"])
                        for x, y in zip(row, updated)))
        self.assertAlmostEqual(norm, event["delta"])
        self.assertLessEqual(norm, tp.MAX_NORM + 1e-10)
        self.assertLess(event["after"], event["before"])
        self.assertLess(event["meta_after"], min(event["meta_before"], event["before"]))
        self.assertGreaterEqual(event["hits_after"], event["hits_before"])
        tp.undo(net)
        self.assertEqual(net["weights"], original)
        self.assertEqual((net["version"], net["accepted"], net["trials"]), (0, 1, 1))
        with self.assertRaises(ValueError):
            tp.undo(net)

    def test_solver_alone_cannot_win(self):
        before = {"hits": 6, "loss": .2}
        after = {"hits": 7, "loss": .17}
        self.assertFalse(tp._eligible(before, after, .18, .18))
        self.assertFalse(tp._eligible(before, after, .25, .21))
        self.assertFalse(tp._eligible(before, dict(after, hits=5), .18, .15))
        self.assertFalse(tp._eligible(before, dict(after, loss=.21), .18, .15))
        self.assertTrue(tp._eligible(before, after, .18, .15))

    def test_rejection_does_not_change_checkpoint(self):
        net = tp.initial()
        tp.train(net)
        previous = deepcopy(net)
        with patch.object(tp, "_eligible", return_value=False):
            self.assertFalse(tp.train(net)["accepted"])
        for key in ["weights", "version", "accepted", "previous"]:
            self.assertEqual(net[key], previous[key])

    def test_model_controls_its_next_update_and_ignores_missing_labels(self):
        net = tp.initial()
        sample = tp.case(maths.parse("x = x"), {"omega": True})
        parent = net["weights"]
        direction = tp._direction(parent, parent, sample, 1)
        self.assertEqual(sum(x != 0 for x in direction), 2)
        alternate = deepcopy(parent)
        alternate[tp.N + tp.KEYS.index("omega")][-1] += 3
        self.assertNotEqual(direction[:tp.N], tp._direction(parent, alternate, sample, 1)[:tp.N])
        self.assertEqual(tp._scores(parent, sample), tp._scores(alternate, sample))

    def test_test_labels_never_select_a_checkpoint(self):
        dataset, reserved = tp.panels()
        a, b = tp.initial(), tp.initial()
        for _ in dataset["train"]:
            tp.train(a)
        with patch.object(tp, "panels", return_value=(dict(dataset, test=None), reserved)):
            for _ in dataset["train"]:
                tp.train(b)
        self.assertEqual(a, b)
        self.assertGreater(a["version"], 0)
        self.assertLess(a["version"], len(dataset["train"]))

    def test_exclude_reserved_formulas_even_after_variable_renaming(self):
        net = tp.initial()
        for expr in ["a ≤ b → a + 2 ≤ b + 2", "x < y → y < z → x + 2 ≤ z"]:
            self.assertIsNone(tp.learn(net, maths.parse(expr), [{"id": "omega", "ok": True}]))
        self.assertEqual(net, tp.initial())


class IntegrationTests(unittest.TestCase):
    def test_live_only_uses_observed_proof_attempts(self):
        net = tp.initial()
        p = maths.parse("x = x")
        model = lab.strategy.initial()
        verdict = {"ok": True, "output": "", "elapsed": 0.1}
        with patch.object(lab.lean_bridge, "detect", return_value={"available": True, "version": "test"}), \
                patch.object(lab.lean_bridge, "verify", return_value=verdict):
            result = lab.investigate(p, 3, 1, model, lambda _: None, Event(), net)
            self.assertEqual(result["policy"], "neural")
            self.assertEqual(result["neural_version"], 0)
            self.assertEqual(result["neural_edit"]["source"], "notebook")
            self.assertEqual(result["next_order"], tp.rank(net, p))
            lab.investigate(p, 3, 0, model, lambda _: None, Event(), net)
            lab.investigate(maths.parse("1 = 2"), 3, 1, model, lambda _: None, Event(), net)
            self.assertEqual(net["trials"], 1)
            net["enabled"] = False
            fallback = lab.investigate(p, 3, 1, model, lambda _: None, Event(), net)
            self.assertNotEqual(fallback["policy"], "neural")
            self.assertEqual(net["trials"], 1)

    def test_persistence_pause_and_busy_guard(self):
        with TemporaryDirectory() as tmp:
            lab1 = lab.Lab(Path(tmp))
            info = lab1.neural_action("epoch")
            self.assertNotIn("weights", info)
            self.assertEqual(info["trials"], info["train_size"])
            lab2 = lab.Lab(Path(tmp))
            self.assertEqual(lab2.state()["neural"], info)
            self.assertEqual(lab2.state()["total"], 0)
            self.assertFalse(lab2.neural_action("toggle")["enabled"])
            for action in ("train", "epoch", "invalid"):
                with self.assertRaises(ValueError):
                    lab2.neural_action(action)
            lab2.job["busy"] = True
            with self.assertRaises(ValueError):
                lab2.neural_action("toggle")
            lab2.job["busy"] = False
            self.assertLess(lab2.neural_action("undo")["version"], info["version"])


if __name__ == "__main__":
    unittest.main()
