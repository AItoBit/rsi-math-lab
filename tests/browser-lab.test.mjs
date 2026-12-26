import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { EXAMPLES, parse } from "../web/browser/maths.mjs";
import { initialize, newModel, newNetwork } from "../web/browser/learning.mjs";
import { investigate } from "../web/browser/investigate.mjs";
import { algebra } from "../web/browser/algebra.mjs";

const data = name => JSON.parse(readFileSync(new URL("../web/browser/" + name, import.meta.url), "utf8"));
const library = data("certificates.json");
initialize(data("learning.json"));
const run = (text, bound=20, limit=3) => investigate(text, bound, limit, newModel(), newNetwork(), library);

test("Every starter example has an exact certificate in a fresh notebook", () => {
  for (const { expression } of EXAMPLES) {
    const r = run(expression);
    assert.ok(r.source, expression);
    assert.equal(r.status, r.evidence.witness ? "refuted" : "proved");
    assert.equal(r.attempts.at(-1).ok, true);
    assert.ok(library.entries.some(entry => entry.source === r.source));
    assert.equal(r.lean, "4.37.1");
    assert.equal(r.draft, "");
  }
});

test("The library does not decide a similar or changed conjecture", () => {
  const expression = "n^2 <= 4*n+5";
  const short = run(expression, 5);
  assert.equal(short.status, "open");
  assert.equal(short.source, "");
  assert.match(short.draft, /theorem lab_result/);
  assert.ok(short.attempts.every(a => a.ok === null));
  assert.equal(short.generation, 0);
  assert.deepEqual(run(expression, 6).evidence.witness, {n:6});
  const other = run("n^2 <= 4*n+6");
  assert.equal(other.status, "refuted");
  assert.equal(other.source, "");
  assert.match(other.draft, /theorem lab_result : ¬/);
});

test("Search only never grants a certificate, even when a match exists", () => {
  const r = run("a+b=b+a", 20, 0);
  assert.equal(r.status, "open");
  assert.equal(r.attempts.length, 0);
  assert.equal(r.generation, 0);
  assert.equal(r.source, "");
});

test("Only a complete audited script can count as a proof", () => {
  const text = EXAMPLES[0].expression;
  const entry = library.entries[0];
  const changed = { ...entry, source: entry.source + "-- unrelated" };
  const result = investigate(text, 20, 8, newModel(), newNetwork(), {entries: [changed]});
  assert.equal(result.status, "symbolic");
  assert.equal(result.generation, 0);
  assert.equal(result.source, "");
});

test("Polynomial comparisons use exact coefficients over all naturals", () => {
  for (const text of [
    "(n+11)^2=n^2+22*n+121", "x^4 + 7 > x^4", "x*x*y >= 0",
    "n+2 != n", "(x + 5) - 3 = x + 2", "(x * 10 + 3) % 5 = 3",
    "x^2 + 2*x + 1 <= (x+1)^2", "10000^6 + 1 > 10000^6",
  ]) assert.ok(algebra(parse(text)), text);
  for (const text of [
    "a-b+b=a", "n < n+0", "x*y > 0", "n != 2*n", "n <= 100",
    "n % 2 = 0", "n^2 <= 4*n+5", "n > 0 -> n - 2 + 2 = n"
  ]) assert.equal(algebra(parse(text)), null, text);
  assert.equal(run("n <= 100", 100).status, "open");
});

test("A user can test a correction to truncated subtraction", () => {
  const wrong = run("a - b + b = a");
  assert.deepEqual(wrong.evidence.witness, {a:0, b:1});
  assert.equal(run(wrong.suggestions[0].expression).status, "proved");
});
