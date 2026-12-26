"""Rebuild benchmark.json with Lean 4.37.1 and the lab's own proof templates.

Run python benchmark.py --check to reproduce the checked-in labels. Run with
--write to replace the fixture after all audits succeed. No notebook is read.
"""
import argparse
import json
from pathlib import Path
from textwrap import indent
import time

import lean_bridge
import maths
import strategy

DATASET = Path(__file__).with_name("benchmark.json")
VERSION = "4.37.1"

# Handwritten natural-number claims. Splits share problem families by design.
# In each row the first two are for fitting, the third for selection, and the
# last for reporting. Do not select weight patches using the last column.
FAMILIES = [
    ("x + 1 > x", "a + b = c → a ≤ c",
     "m ≤ n → m + 2 ≤ n + 2", "a < b → b < c → a + 2 ≤ c"),
    ("n - n = 0", "x ≤ y → x - y = 0",
     "n + m - n = m", "m ≤ n → n - (n - m) = m"),
    ("n % 5 < 5", "2 * n % 2 = 0",
     "(n + 4) % 4 = n % 4", "(3 * n + 1) % 3 = 1"),
    ("12 * 8 = 96", "3^4 = 81",
     "144 % 12 = 0", "9 * 7 + 4 = 67"),
    ("x * x = x^2", "(x + y) * z = x * z + y * z",
     "a * (b + c) = a * b + a * c", "(a * b)^2 = a^2 * b^2"),
    ("n^2 % 2 = n % 2", "(n^2 + n) % 2 = 0",
     "(n^2 + 1) % 2 = (n + 1) % 2", "(n * (n + 3)) % 2 = 0"),
    ("a * b = b * a", "(a * b) * c = a * (b * c)",
     "a * b + c = c + b * a", "(x * y) * z = z * (y * x)"),
    ("m * n + m = m + m * n", "a * b + b * c = c * b + b * a",
     "x * y * x = y * (x * x)", "a * b + a * c = c * a + a * b"),
    ("n * (n - n) = 0", "x * y - x * y = 0",
     "(m - m) * n = 0", "(x - x) * (y + 1) = 0"),
    ("n^3 = n * n * n", "a * (b * 0) = 0",
     "x^4 = x * x * x * x", "n^3 * n = n^4"),
]


def problems():
    for index, split in enumerate(("train", "train", "validation", "test")):
        for row in FAMILIES:
            yield split, maths.parse(row[index])


def _read(result, spans):
    """Attribute diagnostics by source line, independently of message order."""
    diagnostics = [json.loads(line) for line in result.stdout.splitlines()]
    errors = set()
    audits = {}
    for msg in diagnostics:
        line = msg["pos"]["line"]
        owner = next((name for name, (start, end) in spans.items() if start <= line <= end), None)
        if owner is None:
            raise RuntimeError(f"Unattributed Lean diagnostic at line {line}")
        if msg["severity"] == "error":
            if line == spans[owner][1]:
                raise RuntimeError(f"Lean could not audit {owner}")
            errors.add(owner)
        if msg["severity"] == "information" and line == spans[owner][1]:
            if owner in audits or not msg["data"].startswith(f"'{owner}' "):
                raise RuntimeError(f"Unexpected axiom report for {owner}")
            audits[owner] = msg["data"]
    if result.returncode != int(bool(errors)) or audits.keys() != spans.keys():
        raise RuntimeError("Incomplete Lean diagnostics or process failure")
    labels = []
    for name in spans:
        ok = lean_bridge._audited(name, audits[name])
        # Error recovery can emit sorryAx or a placeholder axiom named after
        # the failed declaration. Neither is acceptable as a proof.
        recovery = ("sorryAx" in audits[name] or
                    audits[name] == f"'{name}' depends on axioms: [{name}]")
        if not ok and not (name in errors and recovery):
            raise RuntimeError(f"Invalid axiom audit for {name}: {audits[name]}")
        labels.append(ok and name not in errors)
    return labels


def measure(batch):
    """One bounded Lean launch per batch. Do not stop on the first success."""
    lines, spans = [], {}
    for i, (p, key) in enumerate(batch):
        name = f"probe_{i}"
        start = len(lines) + 1
        lines += ["set_option linter.unusedSimpArgs false", "",
                  f"theorem {name} : {p.statement} := by"]
        lines.extend(indent(maths.STRATEGIES[key]["tactic"], "  ").splitlines())
        lines.append(f"#print axioms {name}")
        spans[name] = (start, len(lines))
    result = lean_bridge._run(lean_bridge._executable(), ["--stdin", "--json", "-j1", "-M768"],
                              90, "\n".join(lines) + "\n")
    return _read(result, spans)


def generate():
    if lean_bridge.detect()["version"] != VERSION:
        raise RuntimeError(f"Use Lean {VERSION} to generate reference labels")
    rows = []
    for split in ("train", "validation", "test"):
        group = [p for name, p in problems() if name == split]
        batch = [(p, k) for p in group for k in strategy.shortlist(p)]
        labels = []
        for start in range(0, len(batch), 32):
            labels.extend(measure(batch[start:start+32]))
        for p in group:
            scores = {k: ok for (q, k), ok in zip(batch, labels, strict=True) if p is q}
            print(split, p.normalized, [key for key, ok in scores.items() if ok], flush=True)
            rows.append(dict(expression=p.normalized, split=split, labels=scores))
    unsolved = [r["expression"] for r in rows if not any(r["labels"].values())]
    if unsolved:
        raise RuntimeError(f"No audited proof found for {unsolved}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    started = time.monotonic()
    records = generate()
    if args.write:
        DATASET.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8", newline="\n")
    elif json.loads(DATASET.read_text(encoding="utf-8")) != records:
        raise SystemExit("Local Lean outcomes differ from benchmark.json")
    print(f"Verified {len(records)} claims in {time.monotonic() - started:.2f} s")
