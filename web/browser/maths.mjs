// Browser counterpart of maths.py and repairs.py. Keep the catalogue and
// fixed Lean tactics in sync with maths.py. No user text is executed.

export const STRATEGIES = {
  "omega": {
    "name": "Linear arithmetic",
    "tactic": "intros\nomega",
    "description": "Solve linear equations and inequalities over the natural numbers with omega."
  },
  "simp": {
    "name": "Simplification",
    "tactic": "intros\nsimp_all",
    "description": "Rewrite the goal and its hypotheses using Lean’s simplification rules."
  },
  "ac": {
    "name": "Reordering",
    "tactic": "intros\nac_rfl",
    "description": "Compare sums and products using associativity and commutativity."
  },
  "grind": {
    "name": "Automated reasoning",
    "tactic": "intros\ngrind",
    "description": "Combine hypotheses, congruence, and arithmetic with grind."
  },
  "ring": {
    "name": "Algebraic expansion",
    "tactic": "intros\nsimp only [Nat.pow_two, Nat.add_mul, Nat.mul_add, Nat.two_mul, Nat.mul_two, Nat.mul_one, Nat.one_mul] <;> ac_rfl",
    "description": "Expand squares and products of sums before reordering the terms."
  },
  "induction": {
    "name": "Induction",
    "tactic": "intro k\ninduction k <;> intros <;> simp_all [Nat.succ_eq_add_one, Nat.pow_succ, Nat.add_mul, Nat.mul_add] <;> omega",
    "description": "Prove the base case and the successor step for the first variable."
  },
  "parity": {
    "name": "Parity cases",
    "tactic": "intro k\nhave split_k : ∃ t : Nat, k = 2 * t ∨ k = 2 * t + 1 := ⟨k / 2, by omega⟩\nobtain ⟨t, h | h⟩ := split_k\nall_goals subst k\nall_goals intros\nall_goals simp only [Nat.pow_two, Nat.add_mul, Nat.mul_add, Nat.two_mul, Nat.mul_two, Nat.one_mul, Nat.mul_one] <;> omega",
    "description": "Split the first variable into even and odd cases and expand products."
  },
  "decide": {
    "name": "Direct computation",
    "tactic": "decide",
    "description": "Evaluate numerical statements with no free variables using Lean’s kernel."
  }
};
for (const strategy of Object.values(STRATEGIES)) Object.freeze(strategy);
Object.freeze(STRATEGIES);

const names = new Set("abcmnxyz");
const relations = {
  "=": (a, b) => a === b, "≠": (a, b) => a !== b,
  "<": (a, b) => a < b, ">": (a, b) => a > b,
  "≤": (a, b) => a <= b, "≥": (a, b) => a >= b,
};
const operations = {
  "+": (a, b) => a + b,
  "-": (a, b) => a < b ? 0n : a - b,
  "*": (a, b) => a * b,
  "%": (a, b) => a % b,
  "^": (a, b) => a ** b,
};
const precedence = {"+": 1, "-": 1, "*": 2, "%": 2, "^": 3};
const features = {"+": "addition", "-": "subtraction", "*": "multiplication", "%": "modulo", "^": "power"};
const aliases = {
  "=>": "→", "->": "→", "⇒": "→", "<=": "≤", ">=": "≥", "!=": "≠", "==": "=",
  "−": "-", "×": "*", "·": "*", "**": "^",
};
const allowed = new Set([...names, ...Object.keys(relations), ...Object.keys(operations), "(", ")", "→"]);
const maxBound = 100;
const depthChange = token => Number(token === "(") - Number(token === ")");

function tokenize(text) {
  if (typeof text !== "string" || !text.trim()) {
    throw new Error("Enter an equation or inequality over the natural numbers.");
  }
  if ([...text].length > 200) throw new Error("Limit each conjecture to 200 characters.");
  const tokens = [];
  let depth = 0;
  const expanded = text.replaceAll("²", "^2").replaceAll("³", "^3");
  for (const [raw] of expanded.matchAll(/[0-9]+|->|=>|<=|>=|!=|==|\*\*|\S/gu)) {
    let token = aliases[raw] ?? raw;
    if (/^[0-9]+$/.test(token)) {
      if (Number(token) > 10000) throw new Error("Use natural numbers between 0 and 10000.");
      token = String(Number(token));
    } else if (!allowed.has(token)) {
      throw new Error(`Unsupported symbol ‘${raw}’. Use a, b, c, m, n, x, y, or z as variables.`);
    }
    depth += depthChange(token);
    if (depth < 0) throw new Error("Unexpected closing parenthesis.");
    tokens.push(token);
  }
  if (depth) throw new Error("Missing closing parenthesis.");
  if (tokens.length > 80) throw new Error("This conjecture exceeds the limit of 80 symbols.");
  return tokens;
}

function unwrap(tokens) {
  while (tokens[0] === "(") {
    let depth = 0;
    const end = tokens.findIndex(token => (depth += depthChange(token)) === 0);
    if (end !== tokens.length - 1) break;
    tokens = tokens.slice(1, -1);
  }
  return tokens;
}

function join(lhs, op, rhs) {
  const a = lhs.maximum, b = rhs.maximum;
  if (op === "^" && (!rhs.literal || b > 6n)) {
    throw new Error("Use a constant exponent between 0 and 6.");
  }
  if (op === "%" && (!rhs.literal || b < 1n || b > 1000n)) {
    throw new Error("The divisor after % must be a constant between 1 and 1000.");
  }
  const combine = operations[op];
  // Bound each term before evaluating any assignments. Nat subtraction may
  // be as large as its left operand even when the right operand is large.
  const maximum = op === "-" ? a : op === "%" ? b - 1n : combine(a, b);
  if (maximum >= 2n ** 128n) {
    throw new Error("Intermediate values could be too large. Try smaller exponents.");
  }
  const degree = op === "^" ? lhs.degree * Number(b)
    : op === "*" ? lhs.degree + rhs.degree : Math.max(lhs.degree, rhs.degree);
  const prec = precedence[op];
  const left = lhs.prec < prec || (prec === 3 && lhs.prec === 3) ? `(${lhs.text})` : lhs.text;
  const right = rhs.prec <= prec ? `(${rhs.text})` : rhs.text;
  const text = left + (op === "^" ? "^" : ` ${op} `) + right;
  return Object.freeze({
    text, op, left: lhs, right: rhs, maximum, degree, prec,
    value: args => combine(lhs.value(args), rhs.value(args)),
  });
}

function comparison(tokens, variables) {
  let index = 0;
  function expression(minPrec = 1) {
    const token = tokens[index++];
    let lhs;
    const slot = variables.indexOf(token);
    if (token === "(") {
      lhs = expression();
      if (tokens[index++] !== ")") {
        throw new Error("Expected a closing parenthesis. Use * for multiplication.");
      }
    } else if (slot !== -1) {
      lhs = Object.freeze({text: token, maximum: BigInt(maxBound), degree: 1, prec: 4, value: args => args[slot]});
    } else if (/^[0-9]+$/.test(token)) {
      const n = BigInt(token);
      lhs = Object.freeze({text: token, maximum: n, degree: 0, prec: 4, literal: true, value: () => n});
    } else {
      throw new Error("Expected a natural number, a variable, or an expression in parentheses.");
    }
    while (precedence[tokens[index]] >= minPrec) {
      const op = tokens[index++];
      const rhs = expression(precedence[op] + 1);
      if (op === "^" && tokens[index] === "^") {
        throw new Error("Use parentheses to separate consecutive powers.");
      }
      lhs = join(lhs, op, rhs);
    }
    return lhs;
  }
  const left = expression();
  const op = tokens[index++];
  if (!Object.hasOwn(relations, op)) {
    throw new Error("Use =, ≠, <, ≤, >, or ≥ to compare values. Use * for multiplication.");
  }
  const right = expression();
  if (index !== tokens.length) {
    throw new Error("Use one comparison per clause. Separate hypotheses with →.");
  }
  const compare = relations[op];
  return Object.freeze({left, op, right, compare, holds: args => compare(left.value(args), right.value(args))});
}

// The public problem description is serializable. Only problems compiled here
// carry an evaluator or can be used to generate Lean source.
const compiled = new WeakSet();

function partsOf(p) {
  if (!compiled.has(p)) throw new Error("Parse the conjecture first.");
  return p.parts;
}

export function parse(text) {
  const tokens = unwrap(tokenize(text));
  const variables = [...new Set(tokens.filter(t => names.has(t)))];
  if (variables.length > 3) throw new Error("Use at most three distinct variables.");
  if (tokens.filter(t => t === "→").length > 3) throw new Error("Use at most three hypotheses.");
  const clauses = [[]];
  let depth = 0;
  for (const t of tokens) {
    depth += depthChange(t);
    if (t === "→") {
      if (depth) throw new Error("Place arrows outside parentheses.");
      clauses.push([]);
    } else {
      clauses.at(-1).push(t);
    }
  }
  const parts = clauses.map(c => comparison(unwrap(c), variables));
  const normalized = parts.map(({left, op, right}) => `${left.text} ${op} ${right.text}`).join(" → ");
  const prefix = variables.length ? `∀ (${variables.join(" ")} : Nat), ` : "";
  const tags = Object.keys(features).filter(op => tokens.includes(op)).map(op => features[op]);
  tags.push(parts.at(-1).op === "=" ? "equality" : "inequality");
  tags.push(parts.some(({left, right}) => left.degree > 1 || right.degree > 1) ? "nonlinear" : "linear");
  if (parts.length > 1) tags.push("hypothesis");
  if (!variables.length) tags.push("closed");
  if (variables.length === 1) tags.push("inductive");
  if (/% 2\b/.test(normalized)) tags.push("parity");
  const p = {
    normalized, statement: prefix + normalized,
    variables: Object.freeze(variables), features: Object.freeze(tags),
  };
  Object.defineProperty(p, "parts", {value: Object.freeze(parts)});
  compiled.add(p);
  return Object.freeze(p);
}

const jsonNat = n => n > Number.MAX_SAFE_INTEGER ? n.toString() : Number(n);

// Enumerate tuples in lexicographic order, including both endpoints. Count
// skipped cases in checked, but count only admissible cases when screening repairs.
function scan(p, bound) {
  if (!Number.isInteger(bound) || bound < 0 || bound > maxBound) {
    throw new Error("The search bound must be an integer between 0 and 100.");
  }
  const parts = partsOf(p);
  const hypotheses = parts.slice(0, -1);
  const {left, right, compare} = parts.at(-1);
  const args = p.variables.map(() => 0n);
  const max = BigInt(bound);
  let checked = 0, admissible = 0;
  while (true) {
    checked++;
    let valid = true;
    for (const hypothesis of hypotheses) {
      if (!hypothesis.holds(args)) {
        valid = false;
        break;
      }
    }
    if (valid) {
      admissible++;
      const x = left.value(args), y = right.value(args);
      if (!compare(x, y)) {
        const witness = Object.fromEntries(p.variables.map((v, i) => [v, Number(args[i])]));
        return {admissible, evidence: {witness, checked, lhs: jsonNat(x), rhs: jsonNat(y)}};
      }
    }
    let i = args.length - 1;
    while (i >= 0 && args[i] === max) args[i--] = 0n;
    if (i < 0) break;
    args[i]++;
  }
  return {admissible, evidence: {witness: null, checked, lhs: null, rhs: null}};
}

export function search(p, bound) {
  return scan(p, bound).evidence;
}

export function proof(p, key) {
  partsOf(p);
  if (!Object.hasOwn(STRATEGIES, key)) throw new Error("Unknown Lean tactic.");
  const body = STRATEGIES[key].tactic.split("\n").map(line => "  " + line).join("\n");
  return `set_option linter.unusedSimpArgs false\n\ntheorem lab_result : ${p.statement} := by\n${body}\n`;
}

function contradicts(p, witness) {
  const parts = partsOf(p);
  const args = p.variables.map(v => BigInt(witness[v]));
  return parts.slice(0, -1).every(h => h.holds(args)) && !parts.at(-1).holds(args);
}

function validate(p, witness) {
  partsOf(p);
  if (!witness || typeof witness !== "object" || Array.isArray(witness)
      || Object.keys(witness).length !== p.variables.length
      || !p.variables.every(v => Object.hasOwn(witness, v) && Number.isInteger(witness[v])
        && witness[v] >= 0 && witness[v] <= maxBound)) {
    throw new Error("A witness from the bounded search is required.");
  }
  if (!contradicts(p, witness)) throw new Error("The witness does not refute the conjecture.");
}

export function refutation(p, witness) {
  validate(p, witness);
  const source = `theorem lab_result : ¬ (${p.statement}) := by\n`;
  if (!p.variables.length) return source + "  decide\n";
  const values = p.variables.map(v => witness[v]).join(" ");
  const concrete = p.normalized.replace(/[a-z]/g, v => witness[v]);
  return source + "  intro h\n"
    + `  have contra : ¬ (${concrete}) := by decide\n`
    + `  exact contra (h ${values})\n`;
}

function* variants(p, witness) {
  const {left, op, right} = partsOf(p).at(-1);
  const conclusion = `${left.text} ${op} ${right.text}`;
  const simple = [left, right].every(t => t.literal || p.variables.includes(t.text));
  if (!simple) {
    for (const [, x, y] of conclusion.matchAll(/\b([a-z]) - ([a-z]|[0-9]+)\b/g)) {
      yield [`${y} ≤ ${x} → ${p.normalized}`,
        "Prevent natural number subtraction from truncating a negative result to zero."];
    }
    for (const v of p.variables) {
      if (witness[v] === 0) yield [`0 < ${v} → ${p.normalized}`, `Exclude the case ${v} = 0.`];
    }
    if (p.variables.length === 1) {
      const [v] = p.variables;
      const n = witness[v];
      if (n >= 2) yield [`${v} ≤ ${n - 1} → ${p.normalized}`,
        "Restrict the domain to values below the counterexample."];
      if (n >= 1 && n <= 4) yield [`${n + 1} ≤ ${v} → ${p.normalized}`,
        "Explore values above the counterexample."];
      if (p.features.includes("parity") && ![left.text, right.text].includes(`${v} % 2`)) {
        yield [`${v} % 2 = ${1 - n % 2} → ${p.normalized}`,
          "Test numbers of the opposite parity to the counterexample."];
      }
    }
  }
  const weaker = {"=": ["≤", "≥"], "<": ["≤"], ">": ["≥"]};
  for (const relation of weaker[op] ?? []) {
    if (relation === "≥" && right.text === "0" || relation === "≤" && left.text === "0") continue;
    const alt = `${left.text} ${relation} ${right.text}`;
    if (!p.normalized.split(" → ").includes(alt) && left.text !== right.text) {
      yield [p.normalized.slice(0, -conclusion.length) + alt,
        `Check whether the weaker relation ${relation} holds.`];
    }
  }
}

export function suggest(p, witness, bound) {
  validate(p, witness);
  if (!p.variables.length) return [];
  const limit = Math.min(bound, 12);
  const suggestions = [];
  const seen = new Set();
  for (const [text, reason] of variants(p, witness)) {
    if (seen.has(text)) continue;
    seen.add(text);
    let candidate;
    try {
      candidate = parse(text);
    } catch {
      continue; // An extra hypothesis can exceed the parser's limits.
    }
    if (contradicts(candidate, witness)) continue;
    const {admissible, evidence} = scan(candidate, limit);
    if (evidence.witness !== null || admissible < 2) continue;
    suggestions.push({expression: candidate.normalized, reason});
    if (suggestions.length === 3) break;
  }
  return suggestions;
}

export const EXAMPLES = [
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
].map(e => ({...e, normalized: parse(e.expression).normalized}));
