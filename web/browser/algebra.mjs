// A deliberately small sufficient test for universal polynomial comparisons.
// Monomials are sorted strings of variable names, coefficients are exact integers.
// Giving up on large expansions or unsupported operations always means "unknown".
const constant = n => new Map(n ? [["", n]] : []);

function accumulate(p, key, amount) {
  const value = (p.get(key) ?? 0n) + amount;
  if (value) p.set(key, value);
  else p.delete(key);
}

function add(a, b, sign = 1n) {
  const result = new Map(a);
  for (const [k, n] of b) accumulate(result, k, sign * n);
  return result;
}

const nonnegative = p => [...p.values()].every(n => n >= 0n);

function multiply(a, b) {
  if (a.size * b.size > 20000) return null;
  const p = new Map();
  for (const [x, n] of a) {
    for (const [y, m] of b) {
      if (x.length + y.length > 30) return null;
      accumulate(p, [...x, ...y].sort().join(""), n * m);
      if (p.size > 250) return null;
    }
  }
  return p;
}

function polynomial(t) {
  if (t.literal) return constant(BigInt(t.text));
  if (!t.op) return new Map([[t.text, 1n]]);
  const a = polynomial(t.left), b = polynomial(t.right);
  if (!a || !b) return null;
  switch (t.op) {
    case "+": return add(a, b);
    case "*": return multiply(a, b);
    case "^": {
      let result = constant(1n);
      for (let i = 0; result && i < Number(t.right.text); i++) result = multiply(result, a);
      return result;
    }
    case "-": {
      // Nat subtraction saturates. Only expand if the sign is certain for every input.
      const diff = add(a, b, -1n);
      if (nonnegative(diff)) return diff;
      if (nonnegative(add(b, a, -1n))) return constant(0n);
      return null;
    }
    case "%": {
      const d = BigInt(t.right.text);
      for (const [k, n] of a) if (k && n % d !== 0n) return null;
      return constant((a.get("") ?? 0n) % d);
    }
    default: return null;
  }
}

function show(p) {
  if (!p.size) return "0";
  if (p.size > 30) return p.size + " nonzero terms";
  return [...p].sort(([x],[y]) => y.length - x.length || x.localeCompare(y))
    .map(([k,n]) => {
      const powers = [...new Set(k)].map(v => {
        const power = k.split(v).length - 1;
        return power === 1 ? v : v + "^" + power;
      }).join(" · ");
      return !k ? String(n) : n === 1n ? powers : n + " · " + powers;
    }).join(" + ");
}

// The conclusion must hold even without the hypotheses. A bounded search result
// is never an input to this check.
export function algebra(p) {
  const {left, right, op} = p.parts.at(-1);
  const a = polynomial(left), b = polynomial(right);
  if (!a || !b) return null;
  const ab = add(a, b, -1n), ba = add(b, a, -1n);
  const positive = q => nonnegative(q) && (q.get("") ?? 0n) > 0n;
  if (!ab.size && ["=", "≤", "≥"].includes(op))
    return "Both sides reduce to the same polynomial over ℕ.\n" + show(a);
  for (const [q, direction, weak, strict] of [
    [ab, "Left minus right", "≥", ">"], [ba, "Right minus left", "≤", "<"]
  ]) {
    if (op === weak && nonnegative(q) || [strict, "≠"].includes(op) && positive(q)) {
      return direction + " in ℤ reduces to " + show(q) +
        ".\nAll coefficients are nonnegative" + (positive(q) ? " and the constant is positive." : ".");
    }
  }
  return null;
}
