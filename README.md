# RSI Math Lab

**[Open RSI Math Lab in your browser](https://aitobit.github.io/rsi-math-lab/)** · No installation or sign-in required.

Write a conjecture over the natural numbers. Investigate it, inspect a counterexample or a proof, and try a suggested revision. **TinyProof** ranks Lean tactics and tests changes to its own solver and editor weights.

## Try the web lab

1. [Open the lab](https://aitobit.github.io/rsi-math-lab/web/). Select **Browse examples** or type `a - b + b = a`.
2. Press **Investigate**. For `a = 0` and `b = 1` the two sides are 1 and 0, because subtraction on natural numbers stops at zero.
3. Select the suggested correction `b ≤ a → a - b + b = a`, investigate it and choose **View certificate**. Inspect the axiom audit or download the proof.

Use **Load file** to try [five sample conjectures](examples/conjectures.txt) or a UTF-8 text file of your own. Put one claim on each line, up to 16 per file. **Save output** downloads one result. **Notebook → Export JSON** downloads the current selection.

| Capability | Browser edition | Local edition |
| --- | --- | --- |
| Exact counterexample search | In a Web Worker with BigInt | Python integers |
| Lean proofs | Exact matches to 149 prechecked scripts for 51 claims | Runs the installed Lean toolchain on new claims |
| New claims | Polynomial comparison, generated scripts and optional Lean Web checking | Direct Lean attempts and axiom audits |
| TinyProof | Client-side training on the built-in benchmark and known successful scripts | Benchmark training and observed local attempts |
| Notebook | Last 200 results in this browser | SQLite database |

The browser runs the search, suggestions, symbolic checks and TinyProof on your device. It uses no application server. **Open in Lean Web** explicitly opens the displayed Lean source in the [Lean Web editor](https://live.lean-lang.org/) using its [documented code parameter](https://github.com/leanprover-community/lean4web/blob/main/doc/Usage.md). That service checks the code on its server. The lab never treats opening a draft as proof. Your notebook stays on this device. Export it before clearing site data.

## Run locally with Lean 4

Use **Python 3.10+** with SQLite and a modern browser. There are no pip packages, API keys, model downloads, GPU requirements, or frontend build steps.

1. For formal verification, install [Lean 4](https://lean-lang.org/install/) with an active default toolchain. Tested with [Lean 4.37.1](https://github.com/leanprover/lean4/releases/tag/v4.37.1). Without Lean, numerical search and the notebook still work.
2. On Windows, double-click **Start.cmd**. On other platforms, run `python3 app.py` from the project directory.
3. Open [the local lab](http://127.0.0.1:8765/) if your browser does not open automatically. Choose **Browse examples** or type your own conjecture, then click **Investigate** or press **Ctrl + Enter**.

For a different port or a headless launch, use `python app.py --port 8766 --no-browser`. To stop the server, choose **User guide → Shut down local server** or press Ctrl+C in its terminal. Closing the browser alone leaves the server running.

### More examples

| Input | What to look for |
| --- | --- |
| `(a + b)^2 = a^2 + 2 * a * b + b^2` | Expansion and reordering |
| `n^2 <= 4 * n + 5` | Search only through 5, then through 6. The first run misses the counterexample. |
| `(n^3 + 2 * n) % 3 = 0` | Induction over the natural numbers |
| `a <= b -> b <= c -> a <= c` | Linear arithmetic with two hypotheses |

## What results mean

- **Proved** requires a successful Lean check of the universal statement and an axiom audit. The numerical search alone can never produce this status.
- **Symbolic result** is a browser-only derivation using exact polynomial coefficients. The check compares the conclusion over all natural inputs, independently of any hypotheses. It skips uncertain truncated subtraction and stops if expansion becomes too large. It carries no Lean certificate.
- **Refuted** means an exact integer assignment satisfies the hypotheses and falsifies the conclusion. When Lean is enabled, the lab also tries to certify the negation. The result indicates whether a certificate exists.
- **Unresolved** means neither a counterexample nor a proof was obtained. Try more attempts, a wider range, or a revised statement.
- **Stopped** means the user ended a local search before a conclusion. In the browser, Stop terminates the worker immediately and retains completed entries.

In **Lean code**, copy or download the certificate and independently run `lean lab-1.lean` with the downloaded filename. The bridge checks every named theorem with `#print axioms`. It allows only `propext`, `Classical.choice`, and `Quot.sound`. The app uses fixed tactic templates. It does not expose a general Lean execution endpoint.

## Language and limits

- Up to three universally quantified variables from `a b c m n x y z`. The domain includes 0.
- Arithmetic includes `+`, `-`, `*`, `^` with constant exponents 0–6, and `%` with constant divisors 1–1000. Use explicit multiplication. Parentheses, `²`, `³`, `×`, and `·` are supported.
- Comparisons include `=`, `!=`, `<`, `<=`, `>`, and `>=`. Use `->` to chain up to three hypotheses. Unicode comparisons and arrows work too.
- Each input allows 200 characters, 80 tokens and literals up to 10000. A conservative size check limits intermediate results for bounded search.
- The range 0–100 is inclusive. The case count includes assignments skipped because a hypothesis was false. A universal implication may be true vacuously.
- Suggested changes are new claims. The lab screens them against the original counterexample and a box bounded by the smaller of 12 and the selected limit. Each needs its own investigation.

## Train TinyProof on CPU

Open **Learning → Train full pass** to run 20 rounds using previously measured Lean outcomes. This works offline, even without a local Lean installation. **Train one round** advances by one training case. The **Use TinyProof** switch pauses neural learning and activates the fallback ranking. **Undo last edit** restores the weights immediately before the most recent accepted edit. Only one parent is stored. Undo preserves cumulative counters.

TinyProof starts at v0 in a new notebook. Accepted edits persist with the notebook. In browser mode, missing certificates mean the strategy is untested and give no training label. Only observed successes from certificate lookups can trigger learning outside manual training. In local mode, Lean attempts provide success and failure labels, including timeouts. Search-only runs, stopped jobs, refutations and formulas reserved for selection or testing do not train TinyProof. Variable renamings of reserved formulas are excluded too. The network only chooses the order of the existing tactics. Lean retains sole authority over proof certificates.

### How the weights change

This is a small, independent experiment inspired by [R³ / RSI Freedom](https://github.com/ZhecanJamesWang/RSI-Freedom). It uses a fixed numerical editing algorithm with learned gains. It does not run a language model, generate editing programs, or reproduce the paper’s 27B experiment.

- **Solver.** A seeded, frozen 21 × 32 projection maps problem features through tanh. The normalized hidden vector includes a bias. Eight output rows adjust rule-based tactic logits. Eight more produce per-tactic edit gates. The 1,200 parameters include 528 editable weights.
- **Editor.** For a labeled example, the model's errors, gate outputs and hidden vector determine a rank-one patch on the combined output matrix. Each round tests four copies with two step sizes and two directions for changing the gates. The Frobenius norm is capped at 1.25 per proposal.
- **Editor evaluation.** The parent and proposed editors each apply a further repair to identical parent solvers using up to four other training cases. These temporary solvers are discarded. Their average prediction error on the selection panel measures the quality of the editor in that round.
- **Retention.** An edit must reduce the direct Brier error without reducing first-choice hits. The editor must also beat both the old editor and the unedited parent on the repair check. Otherwise the parent stays active. The surviving model drives the next search and writes the next edit. A rejected round is normal.

The selection panel is reused. Its score is a training diagnostic. It cannot establish general improvement. Different rounds can use different repair probes, so compare editor errors within the same round.

### Reproduce the experiment

```sh
python tinyproof.py
python benchmark.py --check
```

The first command starts from seeded weights, trains for one pass, and scores the separate test set. It never opens your notebook. The second requires Lean 4.37.1 and rechecks the 236 tactic labels in `benchmark.json` against the generated theorems and axiom reports. `benchmark.py --write` explicitly regenerates the fixture.

The benchmark has 20 training, 10 selection and 10 test conjectures. All 40 are provable. The sets share problem families and contain no identical formulas after variable renaming.

| First tactic | Test claims proved on the first attempt |
| --- | ---: |
| Initial network with rule priors | 6 / 10 |
| Always use `grind` (best single tactic on training data) | 9 / 10 |
| TinyProof after one pass, 12 accepted edits | 10 / 10 |

Test Brier error fell from 0.2290 to 0.1501 in this run. The difference from the strongest constant tactic was **one case**. These measurements describe this small benchmark only. They measure ordering, not the discovery of new proofs or changes to Lean.

### Fallback ranking

The original policies continue to track attempted tactics and take over when TinyProof is disabled.

1. A fixed rule set chooses an initial order from eight tactics. Problem features include subtraction, powers, parity and hypotheses.
2. Two online logistic models adjust per-tactic scores at different learning rates. Each attempted tactic receives a binary label. An untried tactic gets no label. Timeouts count as unsuccessful attempts.
3. All three policies predict before each update. The one with the lowest cumulative mean squared prediction error selects the fallback order. The **Learning** view shows errors, proof searches and accepted proofs per tactic.

These metrics describe observed attempts, which depend on prior selections and stop at first success. They do not establish improvement on unseen problems.

## Local data and resource use

The server binds to `127.0.0.1`. It processes one investigation at a time, with a single Lean worker (`-j1 -M768`) and a 45-second timeout per attempt. The memory setting is a Lean allocation limit, not a hard cap on operating system memory. The UI can queue all 11 examples.

SQLite stores the notebook and learned weights in `~/.rsi-math-lab/notebook.sqlite3`. Set `RSI_DATA` to choose another folder. The notebook displays the latest 200 runs and exports the filtered view as JSON. To back up every run and learned weight, close the server and copy the database. Keep it private.

Use `RSI_LEAN` to specify a trusted executable. Otherwise the lab checks the local Windows installation under `%LOCALAPPDATA%/RSIMathLab/lean-4.37.1-windows/bin` and then the system PATH. Lean runs in a temporary directory, so an elan toolchain configured only inside a project may be unavailable.

## Browser development

GitHub Pages publishes the root of `main`. The root links to `web/`, which contains the self-contained static site. All assets use relative paths. For a local preview, serve the repository with `python -m http.server 8000 --bind 127.0.0.1` and open [the preview](http://127.0.0.1:8000/web/). Opening the HTML as a file does not support module workers.

Use Node.js 22+ to run the browser engine tests. The Python checks reproduce the seeded network data and the exact-source certificate library. The certificate check requires Lean 4.37.1. Replace `--check` with `--write` to regenerate either file.

```sh
node --test tests/*.test.mjs
python tools/browser_learning.py --check
python tools/browser_certificates.py --check
```

## Local tests

```sh
python -m unittest -v
```

The suite covers parsing, exact search, suggested revisions, ranking updates, persistence, HTTP request validation, and Lean certificates. Lean integration tests skip when the executable is unavailable.
