// Static browser transport for the shared lab UI. A search worker can be
// terminated immediately without disturbing already completed notebook entries.
import { EXAMPLES, STRATEGIES, parse } from "./maths.mjs";
import { POLICIES, action, initialize, newModel, newNetwork, summary } from "./learning.mjs";

const storageKey = "rsi-math-lab:browser:v1";

async function asset(filename) {
  const response = await fetch(new URL(filename, import.meta.url));
  if (!response.ok) throw new Error("Missing browser asset: " + filename);
  return response.json();
}

const [learning, library] = await Promise.all([asset("learning.json"), asset("certificates.json")]);
initialize(learning);

let worker = null, persistent = true;
let job = { busy: false, last: null, error: "" };
let store = { net: newNetwork(), model: newModel(), history: [], total: 0 };
try {
  const raw = localStorage.getItem(storageKey);
  if (raw) {
    const saved = JSON.parse(raw);
    if (!Array.isArray(saved.history) || !saved.model?.stats || !Number.isSafeInteger(saved.total))
      throw new Error("Invalid notebook");
    summary(saved.net);
    store = saved;
  }
} catch {
  persistent = false;
}

function save() {
  if (persistent) {
    try { localStorage.setItem(storageKey, JSON.stringify(store)); }
    catch { persistent = false; }
  }
  document.getElementById("storage").textContent = persistent ?
    "Saved in this browser" : "Session only · export before closing";
}

function finish(message = "") {
  worker?.terminate();
  worker = null;
  job = { ...job, busy: false, error: message };
}

function start({ expressions, bound, limit }) {
  if (worker) throw new Error("An investigation is already running.");
  if (!Array.isArray(expressions) || expressions.length < 1 || expressions.length > 16)
    throw new Error("Submit between 1 and 16 conjectures.");
  if (!Number.isInteger(bound) || bound < 0 || bound > 100)
    throw new Error("Use a search bound from 0 to 100.");
  if (!Number.isInteger(limit) || limit < 0 || limit > 8)
    throw new Error("Choose between 0 and 8 strategies.");
  for (const text of expressions) parse(text);
  const current = new Worker(new URL("worker.mjs", import.meta.url), { type: "module" });
  worker = current;
  job = { busy: true, phase: "Searching over natural numbers", expression: expressions[0],
          current: 1, count: expressions.length, last: null, error: "" };
  current.onerror = () => {
    if (current === worker) finish("Could not run the browser worker. Reload and retry.");
  };
  current.onmessage = ({ data }) => {
    if (current !== worker) return;
    if (data.type === "progress") Object.assign(job, data);
    if (data.type === "record") {
      store.net = data.net;
      store.model = data.model;
      job.last = ++store.total;
      store.history.unshift({ ...data.result, id: job.last });
      store.history.length = Math.min(store.history.length, 200);
      save();
    }
    if (data.type === "done") finish();
    if (data.type === "error") finish(data.message);
  };
  current.postMessage({ expressions, bound, limit, model: store.model, net: store.net, library, learning });
  return job;
}

export function request(route, body) {
  switch (route) {
    case "state": {
      const { weights, ...model } = store.model;
      if (!persistent) save();
      return { model, neural: summary(store.net), history: store.history, total: store.total,
               examples: EXAMPLES, strategies: STRATEGIES, policies: POLICIES,
               lean: { available: false, version: library.version } };
    }
    case "run": return start(body);
    case "job": return job;
    case "stop":
      if (worker) finish("Investigation stopped. Completed results are in the notebook.");
      return job;
    case "neural": {
      if (worker) throw new Error("Wait for the current search to finish.");
      const info = action(store.net, body.action);
      save();
      return info;
    }
    default: throw new Error("Unsupported browser action.");
  }
}
