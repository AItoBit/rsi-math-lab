"""Lean refutations and experimental revisions of conjectures."""

from itertools import product
import re

from maths import Problem, _COMPARE, parse, search


def _holds(part, args):
    left, relation, right = part
    return _COMPARE[relation](left.value(args), right.value(args))


def _validate(p, witness):
    if (not isinstance(witness, dict) or set(witness) != set(p.variables)
            or any(type(n) is not int or not 0 <= n <= 100 for n in witness.values())):
        raise ValueError("A witness from the bounded search is required.")
    args = tuple(witness[v] for v in p.variables)
    if not all(_holds(h, args) for h in p._parts[:-1]) or _holds(p._parts[-1], args):
        raise ValueError("The witness does not refute the conjecture.")


def refutation(p: Problem, witness: dict) -> str:
    """Instantiate the proposition at the witness and refute the closed case."""
    _validate(p, witness)
    source = f"theorem lab_result : ¬ ({p.statement}) := by\n"
    if not p.variables:
        return source + "  decide\n"
    values = " ".join(str(witness[v]) for v in p.variables)
    concrete = re.sub(r"[a-z]", lambda m: str(witness[m[0]]), p.normalized)
    return (source + "  intro h\n"
            f"  have contra : ¬ ({concrete}) := by decide\n"
            f"  exact contra (h {values})\n")


def _variants(p, witness):
    left, op, right = p._parts[-1]
    conclusion = f"{left.text} {op} {right.text}"
    # Avoid adding hypotheses that simply repeat the comparison.
    simple = all(t.literal or t.text in p.variables for t in (left, right))
    if not simple:
        for x, y in re.findall(r"\b([a-z]) - ([a-z]|[0-9]+)\b", conclusion):
            yield (f"{y} ≤ {x} → {p.normalized}",
                   "Prevent natural number subtraction from truncating a negative result to zero.")
        for v in p.variables:
            if witness[v] == 0:
                yield f"0 < {v} → {p.normalized}", f"Exclude the case {v} = 0."
        if len(p.variables) == 1:
            v = p.variables[0]
            n = witness[v]
            if n >= 2:
                yield (f"{v} ≤ {n - 1} → {p.normalized}",
                       "Restrict the domain to values below the counterexample.")
            if 1 <= n <= 4:
                yield (f"{n + 1} ≤ {v} → {p.normalized}",
                       "Explore values above the counterexample.")
            if "parity" in p.features and f"{v} % 2" not in (left.text, right.text):
                r = 1 - n % 2
                yield (f"{v} % 2 = {r} → {p.normalized}",
                       "Test numbers of the opposite parity to the counterexample.")
    weaker = {"=": ("≤", "≥"), "<": ("≤",), ">": ("≥",)}
    for relation in weaker.get(op, ()):
        if relation == "≥" and right.text == "0" or relation == "≤" and left.text == "0":
            continue
        alt = f"{left.text} {relation} {right.text}"
        if alt not in p.normalized.split(" → ") and left.text != right.text:
            yield (p.normalized[:-len(conclusion)] + alt,
                   f"Check whether the weaker relation {relation} holds.")


def suggest(p: Problem, witness: dict, bound: int) -> list[dict]:
    """Screen revisions against the witness and a small sample before verification."""
    _validate(p, witness)
    if not p.variables:
        return []
    limit = min(bound, 12)
    suggestions = []
    seen = set()
    for text, reason in _variants(p, witness):
        if text in seen:
            continue
        seen.add(text)
        try:
            candidate = parse(text)
        except ValueError:
            continue  # An additional hypothesis can exceed the parser's limits.
        args = tuple(witness[v] for v in candidate.variables)
        hypotheses = candidate._parts[:-1]
        if all(_holds(h, args) for h in hypotheses) and not _holds(candidate._parts[-1], args):
            continue
        if search(candidate, limit)["witness"] is not None:
            continue
        # Require at least two assignments that satisfy the hypotheses.
        domain = product(range(limit + 1), repeat=len(candidate.variables))
        cases = (a for a in domain if all(_holds(h, a) for h in hypotheses))
        if next(cases, None) is None or next(cases, None) is None:
            continue
        suggestions.append({"expression": candidate.normalized, "reason": reason})
        if len(suggestions) == 3:
            break
    return suggestions
