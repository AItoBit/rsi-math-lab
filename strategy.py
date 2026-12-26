"""Online tactic selection. Only observed attempts produce labels."""
import math

from maths import STRATEGIES

POLICIES = {"base": "Rules", "steady": "Gradual", "fast": "Fast"}
RATES = {"steady": 0.35, "fast": 1.5}


def shortlist(problem):
    tags = set(problem.features)
    if "closed" in tags:
        return ["decide", "omega", "simp", "grind"]
    if "linear" in tags:
        ids = ["omega", "simp", "ac", "grind", "ring", "induction"]
    elif "modulo" in tags:
        ids = ["induction", "grind", "omega", "simp", "ring", "ac"]
        if "parity" in tags:
            ids.insert(0, "parity")
    elif "inequality" in tags or "hypothesis" in tags:
        ids = ["grind", "omega", "simp", "induction", "ring", "ac"]
    else:
        ids = ["ring", "ac", "grind", "simp", "induction", "omega"]
    return ids


def initial():
    return {"generation": 0, "samples": 0, "leader": "base",
            "loss": dict.fromkeys(POLICIES, 0.0),
            "weights": {k: {} for k in RATES},
            "stats": {key: {"tried": 0, "won": 0} for key in STRATEGIES}}


def predictions(model, p):
    # Three policies share the same starting order. Two learn residual logits.
    scores = {name: {} for name in POLICIES}
    for i, key in enumerate(shortlist(p)):
        for name in POLICIES:
            w = model["weights"].get(name, {}).get(key, {})
            correction = sum(w.get(f, 0) for f in p.features) / len(p.features)
            logit = 0.35 - 0.38 * i + correction
            scores[name][key] = 1 / (1 + math.exp(-logit))
    return scores


def rank(model, p):
    scores = predictions(model, p)[model["leader"]]
    return sorted(scores, key=scores.get, reverse=True)


def learn(model, p, attempts):
    """Measure all policies before training. Untried actions remain unknown."""
    scores = predictions(model, p)
    labels = [(a["id"], int(a["ok"])) for a in attempts if a["id"] in scores["base"]]
    if not labels:
        return
    for key, y in labels:
        stats = model["stats"][key]
        stats["tried"] += 1
        stats["won"] += y
        for name in POLICIES:
            error = y - scores[name][key]
            model["loss"][name] += error ** 2
            if name in RATES:
                w = model["weights"][name].setdefault(key, {})
                for f in p.features:
                    w[f] = max(-6, min(6, w.get(f, 0) + RATES[name] * error))
    model["samples"] += len(labels)
    model["generation"] += 1
    # Prefer gradual adaptation for a tie, while keeping a static control.
    model["leader"] = min(["steady", "fast", "base"], key=model["loss"].get)
