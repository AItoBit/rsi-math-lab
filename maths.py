"""A bounded language for conjectures over Nat, shared by search and Lean."""

from dataclasses import dataclass
from itertools import product
import operator
import re
from typing import Callable


EXAMPLES = [
    {"title": "Square of a sum", "expression": "(a + b)^2 = a^2 + 2 * a * b + b^2", "category": "Algebra"},
    {"title": "Commutativity of addition", "expression": "a + b = b + a", "category": "Arithmetic"},
    {"title": "Transitivity of order", "expression": "a ≤ b → b ≤ c → a ≤ c", "category": "Order"},
    {"title": "Product of consecutive numbers", "expression": "(n * (n + 1)) % 2 = 0", "category": "Parity"},
    {"title": "Square of an odd number", "expression": "(2 * n + 1)^2 % 2 = 1", "category": "Parity"},
    {"title": "Subtraction on natural numbers", "expression": "a - b + b = a", "category": "Arithmetic"},
    {"title": "A bound on squares", "expression": "n^2 ≤ 4 * n + 5", "category": "Inequalities"},
    {"title": "Doubling by induction", "expression": "2 * n = n + n", "category": "Induction"},
    {"title": "Cubes modulo three", "expression": "(n^3 + 2 * n) % 3 = 0", "category": "Induction"},
    {"title": "Subtraction with a hypothesis", "expression": "b ≤ a → a - b + b = a", "category": "Order"},
    {"title": "Divisibility by seven", "expression": "2023 % 7 = 0", "category": "Arithmetic"},
]


# Fixed tactics. All introduced names come from these templates.
STRATEGIES = {
    "omega": {
        "name": "Linear arithmetic",
        "tactic": "intros\nomega",
        "description": "Solve linear equations and inequalities over the natural numbers with omega.",
    },
    "simp": {
        "name": "Simplification",
        "tactic": "intros\nsimp_all",
        "description": "Rewrite the goal and its hypotheses using Lean’s simplification rules.",
    },
    "ac": {
        "name": "Reordering",
        "tactic": "intros\nac_rfl",
        "description": "Compare sums and products using associativity and commutativity.",
    },
    "grind": {
        "name": "Automated reasoning",
        "tactic": "intros\ngrind",
        "description": "Combine hypotheses, congruence, and arithmetic with grind.",
    },
    "ring": {
        "name": "Algebraic expansion",
        "tactic": ("intros\nsimp only [Nat.pow_two, Nat.add_mul, Nat.mul_add, Nat.two_mul, "
                   "Nat.mul_two, Nat.mul_one, Nat.one_mul] <;> ac_rfl"),
        "description": "Expand squares and products of sums before reordering the terms.",
    },
    "induction": {
        "name": "Induction",
        "tactic": ("intro k\ninduction k <;> intros <;> simp_all [Nat.succ_eq_add_one, "
                   "Nat.pow_succ, Nat.add_mul, Nat.mul_add] <;> omega"),
        "description": "Prove the base case and the successor step for the first variable.",
    },
    "parity": {
        "name": "Parity cases",
        "tactic": ("intro k\nhave split_k : ∃ t : Nat, k = 2 * t ∨ k = 2 * t + 1 := "
                   "⟨k / 2, by omega⟩\nobtain ⟨t, h | h⟩ := split_k\n"
                   "all_goals subst k\nall_goals intros\n"
                   "all_goals simp only [Nat.pow_two, Nat.add_mul, Nat.mul_add, Nat.two_mul, "
                   "Nat.mul_two, Nat.one_mul, Nat.mul_one] <;> omega"),
        "description": "Split the first variable into even and odd cases and expand products.",
    },
    "decide": {
        "name": "Direct computation",
        "tactic": "decide",
        "description": "Evaluate numerical statements with no free variables using Lean’s kernel.",
    },
}


_VARIABLES = "abcmnxyz"
_COMPARE = {"=": operator.eq, "≠": operator.ne, "<": operator.lt, ">": operator.gt,
            "≤": operator.le, "≥": operator.ge}
_OPERATIONS = {"+": operator.add, "-": lambda x, y: max(0, x - y), "*": operator.mul,
               "%": operator.mod, "^": operator.pow}
_PRECEDENCE = {"+": 1, "-": 1, "*": 2, "%": 2, "^": 3}
_FEATURES = {"+": "addition", "-": "subtraction", "*": "multiplication", "%": "modulo", "^": "power"}
_ALIASES = {"=>": "→", "->": "→", "⇒": "→", "<=": "≤", ">=": "≥", "!=": "≠", "==": "=",
            "−": "-", "×": "*", "·": "*", "**": "^"}
_TOKEN = re.compile(r"[0-9]+|->|=>|<=|>=|!=|==|\*\*|[^\s]")
_ALLOWED = {*_VARIABLES, *_COMPARE, *_OPERATIONS, "(", ")", "→"}
_MAX_BOUND = 100


def _tokenize(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Enter an equation or inequality over the natural numbers.")
    if len(text) > 200:
        raise ValueError("Limit each conjecture to 200 characters.")
    text = text.translate(str.maketrans({"²": "^2", "³": "^3"}))
    tokens = []
    depth = 0
    for raw in _TOKEN.findall(text):
        token = _ALIASES.get(raw, raw)
        if token.isascii() and token.isdecimal():
            if int(token) > 10000:
                raise ValueError("Use natural numbers between 0 and 10000.")
            token = str(int(token))
        elif token not in _ALLOWED:
            raise ValueError(f"Unsupported symbol ‘{raw}’. Use a, b, c, m, n, x, y, or z as variables.")
        depth += (token == "(") - (token == ")")
        if depth < 0:
            raise ValueError("Unexpected closing parenthesis.")
        tokens.append(token)
    if depth:
        raise ValueError("Missing closing parenthesis.")
    if len(tokens) > 80:
        raise ValueError("This conjecture exceeds the limit of 80 symbols.")
    return tokens


def _unwrap(tokens):
    while tokens and tokens[0] == "(":
        depth = 0
        for i, t in enumerate(tokens):
            depth += (t == "(") - (t == ")")
            if depth == 0:
                break
        if i != len(tokens) - 1:
            break
        tokens = tokens[1:-1]
    return tokens


@dataclass(frozen=True)
class _Term:
    text: str
    value: Callable[[tuple[int, ...]], int]
    maximum: int
    degree: int
    precedence: int = 4
    literal: bool = False


def _join(lhs, op, rhs):
    a, b = lhs.maximum, rhs.maximum
    if op == "^" and (not rhs.literal or b > 6):
        raise ValueError("Use a constant exponent between 0 and 6.")
    if op == "%" and (not rhs.literal or not 1 <= b <= 1000):
        raise ValueError("The divisor after % must be a constant between 1 and 1000.")
    fn = _OPERATIONS[op]
    maximum = a if op == "-" else b - 1 if op == "%" else fn(a, b)
    # A conservative static bound limits the cost of nested powers during search.
    if maximum.bit_length() > 128:
        raise ValueError("Intermediate values could be too large. Try smaller exponents.")
    if op == "^":
        degree = lhs.degree * b
    elif op == "*":
        degree = lhs.degree + rhs.degree
    else:
        degree = max(lhs.degree, rhs.degree)
    prec = _PRECEDENCE[op]
    left = f"({lhs.text})" if lhs.precedence < prec or prec == lhs.precedence == 3 else lhs.text
    right = f"({rhs.text})" if rhs.precedence <= prec else rhs.text
    sep = "^" if op == "^" else f" {op} "
    return _Term(left + sep + right, lambda args: fn(lhs.value(args), rhs.value(args)),
                 maximum, degree, prec)


class _Parser:
    def __init__(self, tokens, variables):
        self.tokens = iter(tokens)
        self.variables = variables
        self.peek = next(self.tokens, None)

    def take(self):
        t = self.peek
        self.peek = next(self.tokens, None)
        return t

    def expression(self, min_precedence=1):
        token = self.take()
        if token == "(":
            lhs = self.expression()
            if self.take() != ")":
                raise ValueError("Expected a closing parenthesis. Use * for multiplication.")
        elif token in self.variables:
            lhs = _Term(token, operator.itemgetter(self.variables.index(token)), _MAX_BOUND, 1)
        elif token and token.isdecimal():
            n = int(token)
            lhs = _Term(token, lambda args: n, n, 0, literal=True)
        else:
            raise ValueError("Expected a natural number, a variable, or an expression in parentheses.")
        while _PRECEDENCE.get(self.peek, 0) >= min_precedence:
            op = self.take()
            rhs = self.expression(_PRECEDENCE[op] + 1)
            if op == "^" and self.peek == "^":
                raise ValueError("Use parentheses to separate consecutive powers.")
            lhs = _join(lhs, op, rhs)
        return lhs

    def comparison(self):
        lhs = self.expression()
        op = self.take()
        if op not in _COMPARE:
            raise ValueError("Use =, ≠, <, ≤, >, or ≥ to compare values. Use * for multiplication.")
        rhs = self.expression()
        if self.peek is not None:
            raise ValueError("Use one comparison per clause. Separate hypotheses with →.")
        return lhs, op, rhs


@dataclass(frozen=True)
class Problem:
    normalized: str
    statement: str
    variables: list[str]
    features: list[str]
    _parts: tuple[tuple[_Term, str, _Term], ...]


def parse(text: str) -> Problem:
    """Generate a Lean proposition from reconstructed tokens only."""
    tokens = _unwrap(_tokenize(text))
    variables = list(dict.fromkeys(t for t in tokens if t in _VARIABLES))
    if len(variables) > 3:
        raise ValueError("Use at most three distinct variables.")
    if tokens.count("→") > 3:
        raise ValueError("Use at most three hypotheses.")
    clauses = [[]]
    depth = 0
    for token in tokens:
        depth += (token == "(") - (token == ")")
        if token == "→":
            if depth:
                raise ValueError("Place arrows outside parentheses.")
            clauses.append([])
        else:
            clauses[-1].append(token)
    parts = tuple(_Parser(_unwrap(c), variables).comparison() for c in clauses)
    normalized = " → ".join(f"{l.text} {op} {r.text}" for l, op, r in parts)
    prefix = f"∀ ({' '.join(variables)} : Nat), " if variables else ""
    features = [name for op, name in _FEATURES.items() if op in tokens]
    features.append("equality" if parts[-1][1] == "=" else "inequality")
    nonlinear = any(max(l.degree, r.degree) > 1 for l, _, r in parts)
    features.append("nonlinear" if nonlinear else "linear")
    if len(parts) > 1:
        features.append("hypothesis")
    if not variables:
        features.append("closed")
    if len(variables) == 1:
        features.append("inductive")
    if re.search(r"% 2\b", normalized):
        features.append("parity")
    return Problem(normalized, prefix + normalized, variables, features, parts)


def search(p: Problem, bound: int) -> dict:
    """Test tuples in lexicographic order, including both 0 and the upper bound."""
    if type(bound) is not int or not 0 <= bound <= _MAX_BOUND:
        raise ValueError("The search bound must be an integer between 0 and 100.")
    hypotheses = [(l.value, _COMPARE[op], r.value) for l, op, r in p._parts[:-1]]
    left, relation, right = p._parts[-1]
    compare = _COMPARE[relation]
    for checked, args in enumerate(product(range(bound + 1), repeat=len(p.variables)), 1):
        if hypotheses and not all(test(l(args), r(args)) for l, test, r in hypotheses):
            continue
        x, y = left.value(args), right.value(args)
        if not compare(x, y):
            return {"witness": dict(zip(p.variables, args)), "checked": checked, "lhs": x, "rhs": y}
    return {"witness": None, "checked": checked, "lhs": None, "rhs": None}
