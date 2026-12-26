# RSI Math Lab

Local mathematics lab with Lean 4, counterexample search, and adaptive proof strategy selection.

Write a conjecture over the natural numbers. The lab tests small values, tries to prove or refute the claim with Lean, and records the outcome in a local notebook. You can inspect each attempt, download a verified `.lean` file, or investigate a suggested revision.

## Quick start

Use **Python 3.10+** with SQLite and a modern browser. There are no pip packages, API keys, model downloads, GPU requirements, or frontend build steps.

1. For formal verification, install [Lean 4](https://lean-lang.org/install/) with an active default toolchain. Tested with [Lean 4.37.1](https://github.com/leanprover/lean4/releases/tag/v4.37.1). Without Lean, numerical search and the notebook still work.
2. On Windows, double-click **Start.cmd**. On other platforms, run `python3 app.py` from the project directory.
3. Open [the local lab](http://127.0.0.1:8765/) if your browser does not open automatically. Choose **Browse examples** or type your own conjecture, then click **Investigate** or press **Ctrl + Enter**.

For a different port or a headless launch, use `python app.py --port 8766 --no-browser`. To stop the server, choose **User guide → Shut down local server** or press Ctrl+C in its terminal. Closing the browser alone leaves the server running.

### First investigation

Try `a - b + b = a`. At `a = 0` and `b = 1`, the left side equals 1 and the right side equals 0. Natural number subtraction stops at zero. Select the suggested revision `b <= a -> a - b + b = a` and run it. Lean can now prove the statement for every pair satisfying the hypothesis.

| Input | What to look for |
| --- | --- |
| `(a + b)^2 = a^2 + 2 * a * b + b^2` | Expansion and reordering |
| `n^2 <= 4 * n + 5` | Search only through 5, then through 6. The first run misses the counterexample. |
| `(n^3 + 2 * n) % 3 = 0` | Induction over the natural numbers |
| `a <= b -> b <= c -> a <= c` | Linear arithmetic with two hypotheses |

## What results mean

- **Proved** requires a successful Lean check of the universal statement and an axiom audit. The numerical search alone can never produce this status.
- **Refuted** means an exact integer assignment satisfies the hypotheses and falsifies the conclusion. When Lean is enabled, the lab also tries to certify the negation. The result indicates whether a certificate exists.
- **Unresolved** means neither a counterexample nor a proof was obtained. Try more attempts, a wider range, or a revised statement.
- **Stopped** means the user ended a search before a conclusion. Stopping waits for the current attempt to finish.

In **Lean code**, copy or download the certificate and independently run `lean lab-1.lean` with the downloaded filename. The bridge checks every named theorem with `#print axioms`. It allows only `propext`, `Classical.choice`, and `Quot.sound`. The app uses fixed tactic templates. It does not expose a general Lean execution endpoint.

## Language and limits

- Up to three universally quantified variables from `a b c m n x y z`. The domain includes 0.
- Arithmetic includes `+`, `-`, `*`, `^` with constant exponents 0–6, and `%` with constant divisors 1–1000. Use explicit multiplication. Parentheses, `²`, `³`, `×`, and `·` are supported.
- Comparisons include `=`, `!=`, `<`, `<=`, `>`, and `>=`. Use `->` to chain up to three hypotheses. Unicode comparisons and arrows work too.
- Each input allows 200 characters, 80 tokens and literals up to 10000. A conservative size check limits intermediate results for bounded search.
- The range 0–100 is inclusive. The case count includes assignments skipped because a hypothesis was false. A universal implication may be true vacuously.
- Suggested changes are new claims. The lab screens them against the original counterexample and a box bounded by the smaller of 12 and the selected limit. Each needs its own investigation.

## Learning on CPU

The lab takes inspiration from [R³ / RSI Freedom](https://github.com/ZhecanJamesWang/RSI-Freedom). This is an independent symbolic application. It has no LLM, LoRA training, or recursive editing of neural model weights.

1. A fixed rule set chooses an initial order from eight tactics. Problem features include subtraction, powers, parity and hypotheses.
2. Two online logistic models adjust per-tactic scores at different learning rates. Each attempted tactic receives a binary label. An untried tactic gets no label. Timeouts count as unsuccessful attempts.
3. All three policies predict before each update. The one with the lowest cumulative mean squared prediction error selects the next order. The **Learning** view shows errors, generations and accepted proofs per tactic.

One generation is one completed update after a proof search. Counterexamples and search-only runs skip training. These metrics describe observed attempts, which depend on prior selections and stop at first success. They do not establish improvement on unseen problems.

## Local data and resource use

The server binds to `127.0.0.1`. It processes one investigation at a time, with a single Lean worker (`-j1 -M768`) and a 45-second timeout per attempt. The memory setting is a Lean allocation limit, not a hard cap on operating system memory. The UI can queue all 11 examples.

SQLite stores the notebook and learned weights in `~/.rsi-math-lab/notebook.sqlite3`. Set `RSI_DATA` to choose another folder. The notebook displays the latest 200 runs and exports the filtered view as JSON. To back up every run and learned weight, close the server and copy the database. Keep it private.

Use `RSI_LEAN` to specify a trusted executable. Otherwise the lab checks the local Windows installation under `%LOCALAPPDATA%/RSIMathLab/lean-4.37.1-windows/bin` and then the system PATH. Lean runs in a temporary directory, so an elan toolchain configured only inside a project may be unavailable.

## Tests

```sh
python -m unittest -v
```

The suite covers parsing, exact search, suggested revisions, ranking updates, persistence, HTTP request validation, and Lean certificates. Lean integration tests skip when the executable is unavailable.
