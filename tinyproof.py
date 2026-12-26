"""TinyProof: a single CPU MLP with tactic and self-editing outputs.

All learning is numeric. No generated code, remote service, or external
package participates in proposing or scoring a weight patch.
"""
from dataclasses import dataclass
from functools import lru_cache
import json
from math import exp, sqrt, tanh
from pathlib import Path
from random import Random

import maths
import strategy

KEYS = tuple(maths.STRATEGIES)
TAGS = ("addition", "subtraction", "multiplication", "modulo", "power",
        "equality", "inequality", "linear", "nonlinear", "hypothesis",
        "closed", "inductive", "parity")
WIDTH = 32
N = len(KEYS)
MAX_NORM = 1.25
EPS = 1e-7
BENCH = Path(__file__).with_name("benchmark.json")


def _matrix(rows, cols, scale, seed):
    rng = Random(seed)
    return [[rng.uniform(-scale, scale) for _ in range(cols)] for _ in range(rows)]


# The frozen projection is reproducible and shared by every checkpoint.
PROJECTION = _matrix(WIDTH, len(TAGS) + 8, 0.58, 191)
PARAMETERS = WIDTH * len(PROJECTION[0]) + 2 * N * (WIDTH + 1)


def initial():
    return dict(enabled=True, version=0, trials=0, accepted=0, last=None,
                weights=_matrix(2*N, WIDTH+1, 0.045, 197), previous=None)


def _dot(a, b):
    return sum(map(float.__mul__, a, b))


def _hidden(p):
    s = p.normalized
    inputs = [float(tag in p.features) for tag in TAGS]
    inputs += [float(token in s) for token in ("^2", "^3", " 0", " 1", "≠")]
    inputs += [len(p.variables)/3, min(len(s)/45, 1.0), 1.0]
    h = [tanh(_dot(w, inputs)) for w in PROJECTION] + [1.0]
    norm = sqrt(_dot(h, h))
    return tuple(x/norm for x in h)


def signature(p):
    """Treat renamings of bound variables as the same problem."""
    return p.normalized.translate(str.maketrans("".join(p.variables), "ABC"[:len(p.variables)]))


@dataclass(frozen=True)
class Case:
    hidden: tuple
    # (output row, fixed rule logit, observed Lean outcome or None)
    targets: tuple


def case(p, labels):
    return Case(_hidden(p), tuple((KEYS.index(key), 0.35 - 0.38*i, labels.get(key))
                                  for i, key in enumerate(strategy.shortlist(p))))


@lru_cache(maxsize=1)
def panels():
    rows = json.loads(BENCH.read_text(encoding="utf-8"))
    data = {"train": [], "validation": [], "test": []}
    reserved = set()
    seen = set()
    for row in rows:
        p = maths.parse(row["expression"])
        split, labels = row["split"], row["labels"]
        sig = signature(p)
        if (sig in seen or set(labels) != set(strategy.shortlist(p))
                or not all(type(v) is bool for v in labels.values())):
            raise ValueError(f"Invalid or duplicate benchmark item: {p.normalized}")
        seen.add(sig)
        if split != "train":
            reserved.add(sig)
        data[split].append(case(p, labels))
    if not all(data.values()):
        raise ValueError("Missing benchmark split.")
    return data, reserved


def _sigmoid(z):
    return 1/(1+exp(-max(-30, min(30, z))))


def _scores(weights, item):
    return [(i, _sigmoid(prior + _dot(weights[i], item.hidden)), y)
            for i, prior, y in item.targets]


def rank(net, p):
    scores = _scores(net["weights"], case(p, {}))
    return [KEYS[i] for i, _, _ in sorted(scores, key=lambda x: -x[1])]


def evaluate(weights, items):
    """Mean of per-problem Brier scores and exact first-tactic hits."""
    loss = 0.0
    hits = 0
    for item in items:
        scores = _scores(weights, item)
        hits += int(max(scores, key=lambda x: x[1])[2])
        loss += sum((y-pred)**2 for _, pred, y in scores)/len(scores)
    return dict(total=len(items), hits=hits, loss=loss/len(items))


def _direction(solver, editor, item, sign):
    # The editor's own outputs determine the per-tactic gains for BOTH heads.
    # Unseen tactics never receive synthetic negatives.
    vector = [0.0]*(2*N)
    for i, pred, target in _scores(solver, item):
        if target is None:
            continue
        gate = _sigmoid(_dot(editor[N+i], item.hidden))
        error = target - pred
        vector[i] = error * (0.25 + 1.5*gate)
        vector[N+i] = sign * abs(error) * gate * (1-gate) * 2
    return vector


def _apply(weights, item, vector, scale):
    # The hidden vector has unit norm, so ||a h^T||_F = ||a||_2.
    size = sqrt(_dot(vector, vector))
    scale = min(scale, MAX_NORM/max(1e-12, size))
    out = [[w + scale*a*x for w, x in zip(row, item.hidden)]
           for row, a in zip(weights, vector)]
    return out, scale*size


def _meta(parent, editor, probes, panel):
    # Same parent solver, same further training problems. Only the edit head
    # differs. The probe copies are discarded and never enter the notebook.
    total = 0.0
    for item in probes:
        repair = _direction(parent, editor, item, 0)
        child, _ = _apply(parent, item, repair, 0.6)
        total += evaluate(child, panel)["loss"]
    return total / len(probes)


def _eligible(before, after, meta_before, meta_after):
    return (after["hits"] >= before["hits"] and after["loss"] < before["loss"] - EPS
            and meta_after < min(meta_before, before["loss"]) - EPS)


def train(net, live=None):
    """Try bounded rank-one edits on copies. Keep one or leave weights intact."""
    if not net["enabled"]:
        raise ValueError("Enable TinyProof before training.")
    data, _ = panels()
    training, panel = data["train"], data["validation"]
    t = net["trials"]
    item = training[t % len(training)] if live is None else live
    # Different training rows for the nested test, never a validation label.
    probes = [x for x in training if x.hidden != item.hidden]
    if not probes:
        raise ValueError("No independent edit probes available.")
    start = t % len(probes)
    probes = (probes[start:] + probes[:start])[:4]
    parent = net["weights"]
    before = evaluate(parent, panel)
    meta_before = _meta(parent, parent, probes, panel)
    candidates = []
    for sign in (-1, 1):
        vector = _direction(parent, parent, item, sign)
        for step in (0.35, 1.2):
            weights, delta = _apply(parent, item, vector, step)
            after = evaluate(weights, panel)
            meta_after = _meta(parent, weights, probes, panel)
            ok = _eligible(before, after, meta_before, meta_after)
            event = dict(accepted=ok, before=before["loss"], after=after["loss"],
                         meta_before=meta_before, meta_after=meta_after, delta=delta,
                         source="benchmark" if live is None else "notebook",
                         hits_before=before["hits"], hits_after=after["hits"])
            priority = (ok, after["hits"], -after["loss"], -meta_after)
            candidates.append((priority, event, weights))
    _, event, weights = max(candidates, key=lambda row: row[0])
    net["last"] = event
    net["trials"] += 1
    if event["accepted"]:
        net["previous"] = dict(version=net["version"], weights=parent)
        net["weights"] = weights
        net["accepted"] += 1
        net["version"] = net["accepted"]
    return event


def learn(net, p, attempts):
    if not net["enabled"] or not attempts or signature(p) in panels()[1]:
        return None
    labels = {a["id"]: a["ok"] for a in attempts if a["id"] in strategy.shortlist(p)}
    return train(net, case(p, labels)) if labels else None


def undo(net):
    if net["previous"] is None:
        raise ValueError("There is no previous checkpoint.")
    net.update(net["previous"])
    net.update(previous=None, last=None)


def summary(net):
    data, _ = panels()
    info = {k: v for k, v in net.items() if k not in ("weights", "previous")}
    return dict(info, parameters=PARAMETERS, can_undo=net["previous"] is not None,
                train_size=len(data["train"]), validation_size=len(data["validation"]),
                baseline=evaluate(initial()["weights"], data["validation"]),
                current=evaluate(net["weights"], data["validation"]))


if __name__ == "__main__":
    # Fixed protocol. Neither labels nor scores from the test split select edits.
    from time import perf_counter

    start = perf_counter()
    network = initial()
    dataset, _ = panels()
    for _ in dataset["train"]:
        train(network)
    elapsed = perf_counter() - start
    print(json.dumps(dict(seconds=elapsed, training=summary(network),
                          test_before=evaluate(initial()["weights"], dataset["test"]),
                          test_after=evaluate(network["weights"], dataset["test"])), indent=2))
