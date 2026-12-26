"""Single-worker local proof lab. Persist runs and policy state atomically."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from textwrap import indent
from threading import Event, Lock, Thread
from time import monotonic

import lean_bridge
import maths
import repairs
import strategy
import tinyproof

DATA = Path(os.environ.get("RSI_DATA", Path.home() / ".rsi-math-lab"))


def proof(p, key):
    tactic = maths.STRATEGIES[key]["tactic"]
    return ("set_option linter.unusedSimpArgs false\n\n"
            f"theorem lab_result : {p.statement} := by\n{indent(tactic, '  ')}\n")


def investigate(p, bound, limit, model, progress, stop, net=None):
    start = monotonic()
    progress("Searching for counterexamples")
    evidence = maths.search(p, bound)
    # Keep large integer witnesses exact when JSON reaches a browser.
    for side in ("lhs", "rhs"):
        if evidence[side] is not None and evidence[side] >= 2**53:
            evidence[side] = str(evidence[side])
    active = net is not None and net["enabled"]
    result = dict(expression=p.normalized, statement=p.statement, features=p.features,
                  bound=bound, limit=limit, evidence=evidence, attempts=[], suggestions=[],
                  source="", status="open", policy="neural" if active else model["leader"],
                  neural_version=net["version"] if active else None,
                  order=tinyproof.rank(net, p) if active else strategy.rank(model, p),
                  created=datetime.now(timezone.utc).isoformat())
    witness = evidence["witness"]
    lean = lean_bridge.detect()
    result["lean"] = lean["version"]

    def attempt(key, code):
        a = lean_bridge.verify(code)
        a["id"] = key
        a["output"] = a["output"][:2200]
        result["attempts"].append(a)
        if a["ok"]:
            result["source"] = code
        return a["ok"]

    if witness is not None:
        result["status"] = "refuted"
        if lean["available"] and limit and not stop.is_set():
            progress("Verifying the counterexample")
            attempt("refutation", repairs.refutation(p, witness))
        if not stop.is_set():
            progress("Exploring possible corrections")
            result["suggestions"] = repairs.suggest(p, witness, bound)
    elif lean["available"] and limit:
        order = result["order"][:limit]
        for i, key in enumerate(order, 1):
            if stop.is_set():
                break
            progress(f"{maths.STRATEGIES[key]['name']} · attempt {i} of {len(order)}")
            if attempt(key, proof(p, key)):
                result["status"] = "proved"
                break
        strategy.learn(model, p, result["attempts"])
        if active and not stop.is_set():
            progress("Evaluating TinyProof weight edits")
            result["neural_edit"] = tinyproof.learn(net, p, result["attempts"])
    if stop.is_set() and result["status"] == "open":
        result["status"] = "stopped"
    result["seconds"] = round(monotonic() - start, 3)
    result["generation"] = model["generation"]
    result["next_policy"] = "neural" if active else model["leader"]
    result["next_order"] = tinyproof.rank(net, p) if active else strategy.rank(model, p)
    return result


class Lab:
    def __init__(self, directory=DATA):
        directory.mkdir(parents=True, exist_ok=True)
        self.file = directory / "notebook.sqlite3"
        self.lock = Lock()
        self.stop = Event()
        self.job = {"busy": False, "error": "", "last": None}
        with self.db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, data TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, data TEXT)")

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.file)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def model(db):
        row = db.execute("SELECT data FROM state WHERE id=1").fetchone()
        return json.loads(row[0]) if row else strategy.initial()

    @staticmethod
    def network(db):
        row = db.execute("SELECT data FROM state WHERE id=2").fetchone()
        return json.loads(row[0]) if row else tinyproof.initial()

    @staticmethod
    def save_network(db, net):
        db.execute("INSERT OR REPLACE INTO state VALUES(2, ?)", (json.dumps(net, allow_nan=False),))

    def neural_action(self, action):
        with self.lock:
            if self.job["busy"]:
                raise ValueError("Wait for the current investigation to finish.")
            with self.db() as db:
                net = self.network(db)
                if action == "train":
                    tinyproof.train(net)
                elif action == "epoch":
                    for _ in tinyproof.panels()[0]["train"]:
                        tinyproof.train(net)
                elif action == "undo":
                    tinyproof.undo(net)
                elif action == "toggle":
                    net["enabled"] = not net["enabled"]
                else:
                    raise ValueError("Unknown TinyProof action.")
                info = tinyproof.summary(net)
                self.save_network(db, net)
                return info

    def state(self):
        with self.db() as db:
            db.execute("BEGIN")
            model = self.model(db)
            neural = tinyproof.summary(self.network(db))
            history = [dict(json.loads(data), id=i) for i, data in
                       db.execute("SELECT id, data FROM runs ORDER BY id DESC LIMIT 200")]
            total = db.execute("SELECT count(*) FROM runs").fetchone()[0]
        model.pop("weights")
        return dict(model=model, history=history, total=total, lean=lean_bridge.detect(),
                    strategies=maths.STRATEGIES, policies={**strategy.POLICIES, "neural": "TinyProof"},
                    neural=neural,
                    examples=[dict(e, normalized=maths.parse(e["expression"]).normalized)
                              for e in maths.EXAMPLES])

    def start(self, expressions, bound=20, limit=3):
        if not isinstance(expressions, list) or not 1 <= len(expressions) <= 16:
            raise ValueError("Submit between 1 and 16 conjectures.")
        if type(bound) is not int or not 0 <= bound <= 100:
            raise ValueError("The bound must be between 0 and 100.")
        if type(limit) is not int or not 0 <= limit <= 8:
            raise ValueError("Choose between 0 and 8 attempts.")
        problems = [maths.parse(e) for e in expressions]
        with self.lock:
            if self.job["busy"]:
                raise ValueError("An investigation is already running.")
            self.stop.clear()
            self.job = dict(busy=True, phase="Preparing the search", current=1,
                            expression=problems[0].normalized, count=len(problems),
                            last=None, error="")
        Thread(target=self._work, args=(problems, bound, limit)).start()

    def status(self):
        with self.lock:
            return dict(self.job, stopping=self.stop.is_set() and self.job["busy"])

    def _work(self, problems, bound, limit):
        def progress(phase):
            with self.lock:
                self.job.update(phase=phase)
        try:
            with self.db() as db:
                model = self.model(db)
                net = self.network(db)
            for i, p in enumerate(problems, 1):
                if self.stop.is_set():
                    break
                with self.lock:
                    self.job.update(current=i, expression=p.normalized)
                result = investigate(p, bound, limit, model, progress, self.stop, net)
                with self.db() as db:
                    row = db.execute("INSERT INTO runs(data) VALUES (?)", (json.dumps(result),))
                    db.execute("INSERT OR REPLACE INTO state VALUES(1, ?)", (json.dumps(model),))
                    self.save_network(db, net)
                with self.lock:
                    self.job["last"] = row.lastrowid
        except Exception as exc:
            with self.lock:
                self.job["error"] = f"Could not complete the investigation. {type(exc).__name__}: {exc}"
        finally:
            with self.lock:
                self.job["busy"] = False
