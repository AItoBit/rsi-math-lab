import subprocess
import unittest
from unittest.mock import patch

import lean_bridge


class LeanBridgeTests(unittest.TestCase):
    def test_audit(self):
        for output in (
            "'t' does not depend on any axioms",
            "'t' depends on axioms: [propext, Classical.choice, Quot.sound]",
        ):
            self.assertTrue(lean_bridge._audited("t", output))
        for output in (
            "", "'other' does not depend on any axioms",
            "'t' depends on axioms: [propext, sorryAx]",
            "'t' depends on axioms: [custom]",
        ):
            self.assertFalse(lean_bridge._audited("t", output))

    @patch("lean_bridge._executable", return_value="lean")
    @patch("lean_bridge._run")
    def test_incomplete_proofs(self, run, executable):
        for source in (
            "", "import Std", "theorem t : False := by sorry",
            "theorem t : False := by admit", "axiom foo : False\ntheorem t : False := foo",
        ):
            self.assertFalse(lean_bridge.verify(source)["ok"])
        run.assert_not_called()

    @patch("lean_bridge._executable", return_value=None)
    def test_unavailable(self, executable):
        self.assertFalse(lean_bridge.detect()["available"])
        self.assertFalse(lean_bridge.verify("theorem t : True := by trivial")["ok"])

    @patch("lean_bridge._executable", return_value="lean")
    @patch("lean_bridge._run", side_effect=subprocess.TimeoutExpired("lean", 1))
    def test_timeout(self, run, executable):
        result = lean_bridge.verify("theorem t : True := by trivial", 1)
        self.assertFalse(result["ok"])
        self.assertIn("time limit", result["output"])

    def test_real_lean(self):
        if not lean_bridge.detect()["available"]:
            self.skipTest("Install Lean 4 to run this integration test.")
        source = (
            "set_option linter.unusedSimpArgs false\n"
            "theorem lab_result : ∀ (n : Nat), n < n + 1 := by\n  intros\n  omega\n"
            "theorem reflexive : 2 = 2 := by rfl\n"
        )
        result = lean_bridge.verify(source)
        self.assertTrue(result["ok"], result["output"])
        self.assertIn("'lab_result'", result["output"])
        self.assertIn("'reflexive'", result["output"])
        incorrect = lean_bridge.verify("theorem lab_result : 2 = 3 := by rfl")
        self.assertFalse(incorrect["ok"])
        self.assertIn("error", incorrect["output"])


if __name__ == "__main__":
    unittest.main()
