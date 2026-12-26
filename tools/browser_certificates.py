"""Reproduce the exact-source Lean certificate library used by the browser.

Run python tools/browser_certificates.py --check with Lean 4.37.1 or pass
--write to rebuild the JSON after all statements have an audited certificate.
Only generated templates enter Lean. No notebook or browser input is read.
"""

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

import benchmark
import lab
import lean_bridge
import maths
import repairs
import strategy

LIBRARY = ROOT / "web" / "browser" / "certificates.json"
FORBIDDEN = re.compile(r"\b(sorry|sorryAx|admit|axiom|unsafe|native_decide)\b")


def candidates():
    """Map each supported claim to candidate (tactic, source) pairs."""
    groups = {}
    for example in maths.EXAMPLES:
        p = maths.parse(example["expression"])
        witness = maths.search(p, 20)["witness"]
        if witness is not None:
            choices = [("refutation", repairs.refutation(p, witness))]
        else:
            choices = [(key, lab.proof(p, key)) for key in strategy.shortlist(p)]
        groups[p.normalized] = choices

    # Labels only select candidates. Re-run Lean and check every stored proof.
    for row in json.loads(benchmark.DATASET.read_text(encoding="utf-8")):
        p = maths.parse(row["expression"])
        groups.setdefault(p.normalized, [
            (key, lab.proof(p, key)) for key, accepted in row["labels"].items() if accepted
        ])
    return groups


def batch(entries, offset):
    """Keep the original declaration and proof verbatim inside a unique namespace."""
    lines, spans = [], {}
    for number, (key, source) in enumerate(entries, offset):
        if FORBIDDEN.search(source) or source.count("theorem lab_result : ") != 1:
            raise ValueError(f"Unexpected declaration for {key}")
        scope = f"BrowserCert{number}"
        start = len(lines) + 1
        lines.append(f"namespace {scope}")
        lines.extend(source.splitlines())
        lines.append("#print axioms lab_result")
        spans[f"{scope}.lab_result"] = (start, len(lines))
        lines.append(f"end {scope}")
    result = lean_bridge._run(lean_bridge._executable(), ["--stdin", "--json", "-j1", "-M768"],
                              90, "\n".join(lines) + "\n")
    # benchmark._read attributes every diagnostic by line, checks the exit code
    # and requires a complete axiom audit, even for failed tactic attempts.
    labels = benchmark._read(result, spans)
    reports = {msg["pos"]["line"]: msg["data"]
               for msg in map(json.loads, result.stdout.splitlines())
               if msg["severity"] == "information"}
    for (key, source), (_, line), valid in zip(entries, spans.values(), labels, strict=True):
        if valid:
            yield {"id": key, "source": source, "output": reports[line]}


def generate():
    version = lean_bridge.detect()["version"]
    if version != benchmark.VERSION:
        raise RuntimeError(f"Use Lean {benchmark.VERSION} to generate the browser library")
    groups = candidates()
    entries = [item for choices in groups.values() for item in choices]
    verified = []
    for i in range(0, len(entries), 32):
        verified.extend(batch(entries[i:i + 32], i))
        print(f"Audited {min(i + 32, len(entries))}/{len(entries)} candidates", flush=True)
    hits = {(entry["id"], entry["source"]) for entry in verified}
    missing = [name for name, options in groups.items() if not hits.intersection(options)]
    if missing:
        raise RuntimeError(f"Missing certificates for {missing}")
    print(f"{len(verified)} certificates for {len(groups)} claims")
    return {"version": version, "entries": verified}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = generate()
    if args.write:
        LIBRARY.parent.mkdir(exist_ok=True, parents=True)
        LIBRARY.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8", newline="\n")
    elif data != json.loads(LIBRARY.read_text(encoding="utf-8")):
        raise SystemExit("Local Lean outcomes differ from the browser certificate library")
