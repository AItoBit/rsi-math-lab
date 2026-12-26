"""Export seeded TinyProof weights and measured tactic labels for the web app."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tinyproof as tp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Fail if learning.json is stale.")
    mode.add_argument("--write", action="store_true", help="Refresh browser data from Python.")
    args = parser.parse_args()
    tp.panels()  # Validate the benchmark before publishing.
    payload = {
        "keys": tp.KEYS,
        "tags": tp.TAGS,
        "maxNorm": tp.MAX_NORM,
        "epsilon": tp.EPS,
        "projection": tp.PROJECTION,
        "weights": tp.initial()["weights"],
        "benchmark": json.loads(tp.BENCH.read_text(encoding="utf-8")),
    }
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    out = ROOT / "web" / "browser" / "learning.json"
    if args.check:
        if not out.is_file() or out.read_text(encoding="utf-8") != data:
            raise SystemExit("Run python tools/browser_learning.py --write to refresh learning.json.")
    else:
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_text(data, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
