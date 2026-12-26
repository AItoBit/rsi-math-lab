import { parse, proof, refutation, search, suggest, STRATEGIES } from "./maths.mjs";
import { learn, rank } from "./learning.mjs";
import { algebra } from "./algebra.mjs";

// A generated script can be opened in Lean Web. Each branch has to close
// every goal, otherwise 'first' tries the next strategy.
export function draft(problem, keys) {
  const blocks = keys.map(key => {
    const lines = STRATEGIES[key].tactic.split("\n").map(line => "      " + line);
    return ["  |", ...lines, "      done"].join("\n");
  });
  return "set_option linter.unusedSimpArgs false\n\ntheorem lab_result : " +
    problem.statement + " := by\n  first\n" + blocks.join("\n") + "\n";
}

export function investigate(text, bound, limit, model, net, library) {
  const start = performance.now(), p = parse(text);
  const evidence = search(p, bound);
  const order = rank(model, net, p);
  const record = {
    expression: p.normalized, statement: p.statement, features: p.features,
    bound, limit, evidence, attempts: [], suggestions: [], order,
    lean: "", source: "", draft: "", status: "open", created: new Date().toISOString(),
    policy: net.enabled ? "neural" : model.leader, neural_version: net.enabled ? net.version : null,
  };
  function lookup(id, source) {
    // Match the entire theorem and tactic, including the witness if present.
    const hit = library.entries.find(entry => entry.id === id && entry.source === source);
    record.attempts.push({ id, ok: hit ? true : null, output: hit?.output ??
      "No matching certificate in the library. This tactic has not been run on this statement." });
    if (hit) {
      record.lean = library.version;
      record.source = hit.source;
    }
    return Boolean(hit);
  }

  if (evidence.witness !== null) {
    record.status = "refuted";
    record.suggestions = suggest(p, evidence.witness, bound);
    const code = refutation(p, evidence.witness);
    if (!limit || !lookup("refutation", code)) record.draft = code;
  } else if (limit) {
    const choices = order.slice(0, limit);
    if (choices.some(id => lookup(id, proof(p, id)))) {
      record.status = "proved";
      record.neural_edit = learn(model, net, p, record.attempts.filter(a => a.ok === true));
    } else {
      record.derivation = algebra(p);
      if (record.derivation) record.status = "symbolic";
      record.draft = draft(p, choices);
    }
  } else {
    record.draft = draft(p, order);
  }
  record.generation = model.generation;
  record.next_policy = net.enabled ? "neural" : model.leader;
  record.next_order = rank(model, net, p);
  record.seconds = Math.round(performance.now() - start) / 1000;
  return record;
}
