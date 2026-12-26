import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "../web/browser/maths.mjs";
import {
  action, evaluateTest, initialize, learn, newModel, newNetwork, rank, summary,
} from "../web/browser/learning.mjs";

const data = JSON.parse(readFileSync(new URL("../web/browser/learning.json", import.meta.url)));
initialize(data);

function close(a, b) {
  assert.ok(Math.abs(a - b) < 1e-12, a + " differs from " + b);
}

test("one full pass reproduces Python validation and held-out scores", () => {
  const net = newNetwork();
  const before = summary(net);
  assert.equal(before.parameters, 1200);
  assert.equal(before.train_size, 20);
  assert.equal(before.validation_size, 10);
  assert.equal(before.current.hits, 6);
  close(before.current.loss, 0.2676018114231186);
  assert.equal(evaluateTest(net).hits, 6);
  close(evaluateTest(net).loss, 0.22896571349641937);

  const after = action(net, "epoch");
  assert.equal(after.trials, 20);
  assert.equal(after.version, 12);
  assert.equal(after.current.hits, 10);
  close(after.current.loss, 0.10958831562664577);
  assert.equal(evaluateTest(net).hits, 10);
  close(evaluateTest(net).loss, 0.15006135247369662);
  assert.deepEqual(after.baseline, before.current);
  assert.deepEqual(rank(newModel(), net, parse("a + b = b + a")),
    ["grind", "omega", "induction", "simp", "ac", "ring"]);
  assert.deepEqual(summary(JSON.parse(JSON.stringify(net))), after);
  assert.deepEqual(summary(newNetwork()), before);
});

test("bounded edits change both heads and undo restores exactly one checkpoint", () => {
  const net = newNetwork();
  const initial = newNetwork().weights;
  const event = action(net, "train").last;
  assert.ok(event.accepted && event.after < event.before);
  assert.ok(event.meta_after < Math.min(event.meta_before, event.before));
  assert.ok(event.hits_after >= event.hits_before);
  assert.ok(event.delta <= data.maxNorm);
  const delta = net.weights.flatMap((row, i) => row.map((w, j) => w - initial[i][j]));
  close(Math.hypot(...delta), event.delta);
  const n = data.keys.length;
  assert.notDeepEqual(net.weights.slice(0, n), initial.slice(0, n));
  assert.notDeepEqual(net.weights.slice(n), initial.slice(n));
  const result = action(net, "undo");
  assert.deepEqual(net.weights, initial);
  assert.equal(result.version, 0);
  assert.equal(result.accepted, 1);
  assert.equal(result.trials, 1);
  assert.equal(result.can_undo, false);
  assert.equal("weights" in result, false);
  assert.throws(() => action(net, "undo"), /previous checkpoint/);
});

test("only measured outcomes update fallback policies, including when paused", () => {
  const net = newNetwork(), model = newModel(), p = parse("x = x");
  const observed = [{ id: "omega", ok: false }, { id: "simp", ok: true }];
  assert.equal(learn(model, net, p, [{ id: "grind" }, { id: "refutation", ok: true }]), null);
  assert.deepEqual(model, newModel());
  const event = learn(model, net, p, observed);
  assert.equal(event.source, "notebook");
  close(event.after, 0.2677196532515237);
  assert.equal(net.trials, 1);
  assert.equal(net.version, 0);
  assert.deepEqual(net.weights, newNetwork().weights);
  assert.equal(model.samples, 2);
  assert.equal(model.generation, 1);
  assert.equal(model.leader, "steady");
  close(model.loss.base, 0.601675863009026);
  assert.deepEqual(model.stats.simp, { tried: 1, won: 1 });
  assert.deepEqual(model.stats.omega, { tried: 1, won: 0 });
  assert.deepEqual(model.stats.ac, { tried: 0, won: 0 });
  action(net, "toggle");
  assert.throws(() => action(net, "train"), /Enable TinyProof/);
  assert.throws(() => action(net, "epoch"), /Enable TinyProof/);
  assert.equal(learn(model, net, p, observed), null);
  assert.equal(model.generation, 2);
  assert.equal(model.leader, "fast");
  assert.equal(rank(model, net, p)[0], "simp");
  assert.equal(net.trials, 1);
  assert.equal(action(net, "toggle").enabled, true);
});

test("reserved problems stay out of live neural training under variable renaming", () => {
  const net = newNetwork();
  for (const expression of ["a ≤ b → a + 2 ≤ b + 2", "x < y → y < z → x + 2 ≤ z"]) {
    assert.equal(learn(newModel(), net, parse(expression), [{ id: "omega", ok: true }]), null);
  }
  assert.deepEqual(net, newNetwork());
});
