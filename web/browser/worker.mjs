import { initialize } from "./learning.mjs";
import { investigate } from "./investigate.mjs";

self.onmessage = ({ data }) => {
  const { expressions, bound, limit, model, net, library, learning } = data;
  try {
    initialize(learning);
    for (const [index, expression] of expressions.entries()) {
      self.postMessage({ type: "progress", expression, current: index + 1 });
      const result = investigate(expression, bound, limit, model, net, library);
      self.postMessage({ type: "record", result, model, net });
    }
    self.postMessage({ type: "done" });
  } catch (error) {
    self.postMessage({ type: "error", message: error.message });
  }
};
