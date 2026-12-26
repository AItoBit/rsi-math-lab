import assert from "node:assert/strict";
import test from "node:test";

import {
  EXAMPLES, STRATEGIES, parse, search, suggest, proof, refutation,
} from "../web/browser/maths.mjs";

test("normalization and binder order agree with the local lab", () => {
  const p = parse(" (b <= a) -> (a − b) + b == a ");
  assert.equal(p.statement, "∀ (b a : Nat), b ≤ a → a - b + b = a");
  assert.deepEqual(p.variables, ["b", "a"]);
  assert.deepEqual(p.features, ["addition", "subtraction", "equality", "linear", "hypothesis"]);
  const q = parse("((x + y)² = x ** 2 + 2 × x · y + y^2)");
  assert.equal(q.normalized, "(x + y)^2 = x^2 + 2 * x * y + y^2");
  assert.equal(q.parts[0].left.op, "^");
  assert.equal(q.parts[0].left.right.maximum, 2n);
  assert.deepEqual(structuredClone(q), JSON.parse(JSON.stringify(q)));
  assert.equal(parse("n³ % 02 = 0").features.at(-1), "parity");
  assert(!parse("n³ % 20 = 0").features.includes("parity"));
});

test("operators respect precedence, parentheses and Nat semantics", () => {
  for (const text of [
    "1 + 2 * 3^2 = 19", "12 % 5 * 2 = 4", "2 * (3 % 5) = 6", "1 - 2 + 3 = 3",
    "7 - (6 - 4) = 5", "(2^3)^2 = 64", "0^0 = 1", "3 != 4", "4 >= 4", "1 < 3 => 2 > 1",
  ]) {
    const p = parse(text);
    assert.equal(parse(p.normalized).statement, p.statement);
    assert.equal(search(p, 0).witness, null, text);
  }
  assert.deepEqual(search(parse("a - b + b = a"), 100),
    {witness: {a: 0, b: 1}, checked: 2, lhs: 1, rhs: 0});
  assert.equal(search(parse("a ≥ b → a - b + b = a"), 10).witness, null);
  assert.deepEqual(search(parse("x > 1 → x ≠ 2 → x < 3"), 4).witness, {x: 3});
});

test("reject malformed and out-of-language inputs", () => {
  for (const text of [
    null, 42, "", " ", "(", "(a = a", "a) = (a", "a + = a", "a a = b", "a = -1",
    "a = b = c", "a < b →", "n = n\n#eval 1", "x = x --", "by decide", "m = m; import Lean",
    "__import__('os')", "n = ²", "٣=3", "(x = y → y = z) → x = z", "n^2^3 = n",
    "n = 3 / 2", "2x = 0", "a + b = c + x", "n^n = 1", "n^7 = 0", "n % m = 1",
    "n % 0 = 3", "n % 1001 = 1", "10001 = 0", "((10000^6)^6)^6 = 1",
    "1=2→".repeat(4) + "x=x", "x+".repeat(41) + "x=x", " ".repeat(201) + "x=x",
  ]) assert.throws(() => parse(text), Error, String(text));
  for (const n of [-1, 101, 2.5, null, "3", true]) {
    assert.throws(() => search(parse("x=x"), n), /search bound/);
  }
});

test("bounded search counts all tuples, including skipped hypotheses and both endpoints", () => {
  const p = parse("n^2 ≤ 4 * n + 5");
  assert.deepEqual(search(p, 5), {witness: null, checked: 6, lhs: null, rhs: null});
  assert.deepEqual(search(p, 6), {witness: {n: 6}, checked: 7, lhs: 36, rhs: 29});
  assert.deepEqual(search(parse("0 = 1"), 100), {witness: {}, checked: 1, lhs: 0, rhs: 1});
  assert.equal(search(parse("a ≤ b → b ≤ c → a ≤ c"), 10).checked, 11 ** 3);
  assert.equal(EXAMPLES.length, 11);
  for (const [i, row] of EXAMPLES.entries()) {
    assert.equal(search(parse(row.expression), 12).witness !== null, [5, 6].includes(i), row.title);
  }
});

test("values beyond Number precision remain exact and JSON safe", () => {
  const p = parse("10000^6 + 1 = 10000^6");
  assert.deepEqual(JSON.parse(JSON.stringify(search(p, 0))), {
    witness: {}, checked: 1, lhs: "1000000000000000000000001", rhs: "1000000000000000000000000",
  });
  assert.equal(search(parse("10000^6 + 1 - 10000^6 = 1"), 0).witness, null);
});

test("revision screening checks the witness, sample and nonempty domains", () => {
  function revisions(text) {
    const p = parse(text);
    const rows = suggest(p, search(p, 30).witness, 30);
    assert(rows.length <= 3);
    for (const row of rows) {
      assert(row.reason.length);
      assert.equal(search(parse(row.expression), 12).witness, null);
    }
    return rows.map(row => row.expression);
  }
  assert.equal(revisions("a - b + b = a")[0], "b ≤ a → a - b + b = a");
  assert(revisions("n^2 ≤ 4 * n + 5").includes("n ≤ 5 → n^2 ≤ 4 * n + 5"));
  assert.deepEqual(revisions("n^2 % 2 = 0"), ["n % 2 = 0 → n^2 % 2 = 0"]);
  for (const text of ["n % 2 = 0", "1 = 2", "n > 15 → n^2 < 19 * n + 21"]) {
    assert.deepEqual(revisions(text), []);
  }
  assert(!revisions("n^2 < 19 * n + 21").includes("n^2 ≤ 19 * n + 21"));
});

test("Lean source uses only validated expressions, tactic names and witnesses", () => {
  const p = parse("0 < n → n = 2");
  for (const bad of [{}, {n: 0}, {n: 2}, {n: -1}, {n: true}, {n: "1\n#eval 0"}, {n: 1, x: 2}]) {
    assert.throws(() => refutation(p, bad));
  }
  assert.throws(() => proof(p, "toString"));
  assert.throws(() => proof({...p, statement: "False := by sorry"}, "ac"));
  assert.throws(() => { p.parts[0].op = "="; }, TypeError);
  assert.equal(Object.keys(STRATEGIES).length, 8);
  assert.equal(proof(parse("x + y = y + x"), "ac"),
    "set_option linter.unusedSimpArgs false\n\ntheorem lab_result : ∀ (x y : Nat), x + y = y + x := by\n  intros\n  ac_rfl\n");
  assert.equal(refutation(parse("0=1"), {}), "theorem lab_result : ¬ (0 = 1) := by\n  decide\n");
  assert.equal(refutation(parse("a - b + b = a"), {b: 1, a: 0}),
    "theorem lab_result : ¬ (∀ (a b : Nat), a - b + b = a) := by\n"
    + "  intro h\n  have contra : ¬ (0 - 1 + 1 = 0) := by decide\n  exact contra (h 0 1)\n");
});
