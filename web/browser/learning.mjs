// Browser implementation of strategy.py and tinyproof.py. All state is JSON-safe.
import { parse, STRATEGIES } from "./maths.mjs";

export const POLICIES = { base: "Rules", steady: "Gradual", fast: "Fast", neural: "TinyProof" };
const rates = { steady: 0.35, fast: 1.5 };
const fallback = ["steady", "fast", "base"]; // Prefer gradual adaptation on ties.
let data, panels, reserved;

export function shortlist(p) {
  const has = tag => p.features.includes(tag);
  if (has("closed")) return ["decide", "omega", "simp", "grind"];
  if (has("linear")) return ["omega", "simp", "ac", "grind", "ring", "induction"];
  if (has("modulo")) {
    const keys = ["induction", "grind", "omega", "simp", "ring", "ac"];
    if (has("parity")) keys.unshift("parity");
    return keys;
  }
  if (has("inequality") || has("hypothesis"))
    return ["grind", "omega", "simp", "induction", "ring", "ac"];
  return ["ring", "ac", "grind", "simp", "induction", "omega"];
}

export function newModel() {
  return {
    generation: 0, samples: 0, leader: "base",
    loss: { base: 0, steady: 0, fast: 0 },
    weights: { steady: {}, fast: {} },
    stats: Object.fromEntries(Object.keys(STRATEGIES).map(key => [key, { tried: 0, won: 0 }])),
  };
}

function sigmoid(z) {
  return 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, z))));
}

const prior = i => 0.35 - 0.38 * i;

function predictions(model, p, policy) {
  const weights = model.weights[policy];
  return Object.fromEntries(shortlist(p).map((key, index) => {
    const row = weights?.[key];
    const correction = p.features.reduce((sum, tag) => sum + (row?.[tag] ?? 0), 0);
    return [key, sigmoid(prior(index) + correction / p.features.length)];
  }));
}

function learnFallback(model, p, attempts) {
  // Score all three policies before changing either trainable policy.
  for (const policy of fallback) {
    const scores = predictions(model, p, policy);
    for (const { id, ok } of attempts) {
      const error = Number(ok) - scores[id];
      model.loss[policy] += error ** 2;
      if (policy !== "base") {
        const row = model.weights[policy][id] ??= {};
        for (const tag of p.features)
          row[tag] = Math.max(-6, Math.min(6, (row[tag] ?? 0) + rates[policy] * error));
      }
    }
  }
  for (const { id, ok } of attempts) {
    model.stats[id].tried++;
    model.stats[id].won += Number(ok);
  }
  model.samples += attempts.length;
  model.generation++;
  model.leader = fallback.reduce((a, b) => model.loss[b] < model.loss[a] ? b : a);
}

function dot(a, b) {
  let total = 0;
  for (let i = 0; i < a.length; i++) total += a[i] * b[i];
  return total;
}

function hidden(p) {
  const s = p.normalized;
  const inputs = [
    ...data.tags.map(tag => Number(p.features.includes(tag))),
    ...["^2", "^3", " 0", " 1", "≠"].map(token => Number(s.includes(token))),
    p.variables.length / 3, Math.min(s.length / 45, 1), 1,
  ];
  const h = [...data.projection.map(row => Math.tanh(dot(row, inputs))), 1];
  const norm = Math.sqrt(dot(h, h));
  return h.map(x => x / norm);
}

function signature(p) {
  const names = new Map(p.variables.map((name, i) => [name, "ABC"[i]]));
  return Array.from(p.normalized, c => names.get(c) ?? c).join("");
}

function sample(p, labels) {
  return {
    hidden: hidden(p),
    targets: shortlist(p).map((id, i) => ({
      index: data.keys.indexOf(id), prior: prior(i), target: labels[id],
    })),
  };
}

// The export contains Python's seeded matrices, so JS needs no second RNG.
export function initialize(payload) {
  data = payload;
  panels = { train: [], validation: [], test: [] };
  reserved = new Set();
  const seen = new Set();
  for (const { expression, split, labels } of data.benchmark) {
    const p = parse(expression);
    const sig = signature(p);
    const keys = shortlist(p);
    if (seen.has(sig) || Object.keys(labels).length !== keys.length ||
        !keys.every(key => typeof labels[key] === "boolean" && data.keys.includes(key)))
      throw new Error("Invalid or duplicate benchmark item: " + p.normalized);
    seen.add(sig);
    if (split !== "train") reserved.add(sig);
    panels[split].push(sample(p, labels));
  }
  if (Object.values(panels).some(rows => !rows.length)) throw new Error("Missing benchmark split.");
}

export function newNetwork() {
  return {
    enabled: true, version: 0, trials: 0, accepted: 0, last: null,
    previous: null, weights: data.weights.map(row => row.slice()),
  };
}

function scores(weights, item) {
  return item.targets.map(({ index, prior, target }) => ({
    index, target, prediction: sigmoid(prior + dot(weights[index], item.hidden)),
  }));
}

export function rank(model, net, p) {
  if (net?.enabled) {
    return scores(net.weights, sample(p, {}))
      .sort((a, b) => b.prediction - a.prediction)
      .map(row => data.keys[row.index]);
  }
  const values = predictions(model, p, model.leader);
  return Object.keys(values).sort((a, b) => values[b] - values[a]);
}

function evaluate(weights, items) {
  let loss = 0, hits = 0;
  for (const item of items) {
    const rows = scores(weights, item);
    hits += Number(rows.reduce((a, b) => b.prediction > a.prediction ? b : a).target);
    loss += rows.reduce((sum, row) => sum + (row.target - row.prediction) ** 2, 0) / rows.length;
  }
  return { total: items.length, hits, loss: loss / items.length };
}

export function evaluateTest(net) {
  return evaluate(net.weights, panels.test);
}

function direction(solver, editor, item, sign) {
  const n = data.keys.length;
  const vector = Array(2 * n).fill(0);
  for (const { index, prediction, target } of scores(solver, item)) {
    if (target === undefined) continue;
    const gate = sigmoid(dot(editor[n + index], item.hidden));
    const error = target - prediction;
    vector[index] = error * (0.25 + 1.5 * gate);
    vector[n + index] = sign * Math.abs(error) * gate * (1 - gate) * 2;
  }
  return vector;
}

function apply(parent, item, vector, step) {
  // Unit hidden vector makes this the exact Frobenius norm bound.
  const norm = Math.sqrt(dot(vector, vector));
  const scale = Math.min(step, data.maxNorm / Math.max(1e-12, norm));
  const weights = parent.map((row, i) =>
    row.map((w, j) => w + scale * vector[i] * item.hidden[j]));
  return { weights, delta: scale * norm };
}

function meta(parent, editor, probes) {
  // Each editor must repair the same unmodified solver on independent cases.
  let total = 0;
  for (const item of probes) {
    const patch = direction(parent, editor, item, 0);
    const child = apply(parent, item, patch, 0.6);
    total += evaluate(child.weights, panels.validation).loss;
  }
  return total / probes.length;
}

function better(a, b) {
  if (a.accepted !== b.accepted) return a.accepted;
  if (a.hits_after !== b.hits_after) return a.hits_after > b.hits_after;
  if (a.after !== b.after) return a.after < b.after;
  return a.meta_after < b.meta_after;
}

function train(net, live) {
  if (!net.enabled) throw new Error("Enable TinyProof before training.");
  const training = panels.train;
  const item = live ?? training[net.trials % training.length];
  const other = training.filter(row => row.hidden.some((x, i) => x !== item.hidden[i]));
  if (!other.length) throw new Error("No independent edit probes available.");
  const start = net.trials % other.length;
  const probes = other.slice(start).concat(other.slice(0, start)).slice(0, 4);
  const parent = net.weights;
  const before = evaluate(parent, panels.validation);
  const metaBefore = meta(parent, parent, probes);
  let best;
  for (const sign of [-1, 1]) {
    const patch = direction(parent, parent, item, sign);
    for (const step of [0.35, 1.2]) {
      const { weights, delta } = apply(parent, item, patch, step);
      const after = evaluate(weights, panels.validation);
      const metaAfter = meta(parent, weights, probes);
      const accepted = after.hits >= before.hits && after.loss < before.loss - data.epsilon &&
        metaAfter < Math.min(metaBefore, before.loss) - data.epsilon;
      const event = {
        accepted, before: before.loss, after: after.loss, delta,
        meta_before: metaBefore, meta_after: metaAfter,
        hits_before: before.hits, hits_after: after.hits,
        source: live ? "notebook" : "benchmark",
      };
      if (!best || better(event, best.event)) best = { event, weights };
    }
  }
  net.last = best.event;
  net.trials++;
  if (net.last.accepted) {
    net.previous = { version: net.version, weights: parent };
    net.weights = best.weights;
    net.version = ++net.accepted;
  }
  return net.last;
}

export function learn(model, net, p, attempts) {
  const keys = shortlist(p);
  const observed = attempts.filter(a => keys.includes(a.id) && typeof a.ok === "boolean");
  if (!observed.length) return null;
  learnFallback(model, p, observed);
  if (!net?.enabled || reserved.has(signature(p))) return null;
  const labels = Object.fromEntries(observed.map(a => [a.id, a.ok]));
  return train(net, sample(p, labels));
}

export function action(net, key) {
  switch (key) {
    case "toggle":
      net.enabled = !net.enabled;
      break;
    case "train":
      train(net);
      break;
    case "epoch":
      for (let i = 0; i < panels.train.length; i++) train(net);
      break;
    case "undo":
      if (!net.previous) throw new Error("There is no previous checkpoint.");
      Object.assign(net, net.previous, { previous: null, last: null });
      break;
    default:
      throw new Error("Unknown TinyProof action.");
  }
  return summary(net);
}

export function summary(net) {
  const { weights, previous, ...info } = net;
  return {
    ...info,
    parameters: data.projection.length * data.projection[0].length + weights.length * weights[0].length,
    can_undo: previous !== null,
    train_size: panels.train.length, validation_size: panels.validation.length,
    baseline: evaluate(data.weights, panels.validation),
    current: evaluate(weights, panels.validation),
  };
}
