"""Verify internally generated proofs with a local Lean 4 distribution.

Lean source can execute arbitrary programs. Never expose verify() as an
endpoint accepting Lean text. The caller must construct code from its own
templates and validated mathematical expressions.
"""

from functools import lru_cache
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

_ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}


def _executable():
    override = os.environ.get("RSI_LEAN")
    if override:
        return shutil.which(override)
    if os.name == "nt" and "LOCALAPPDATA" in os.environ:
        local = Path(os.environ["LOCALAPPDATA"]) / "RSIMathLab"
        binary = local / "lean-4.37.1-windows" / "bin" / "lean.exe"
        if binary.is_file():
            return str(binary)
    return shutil.which("lean")


def _run(binary, args, timeout, source=""):
    # Keep generated code independent of project modules and lakefiles.
    env = os.environ.copy()
    env.pop("LEAN_PATH", None)
    with TemporaryDirectory(prefix="rsi-lean-") as workdir:
        return subprocess.run(
            [binary, *args], input=source, cwd=workdir, env=env,
            encoding="utf-8", errors="replace", timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


@lru_cache(maxsize=4)
def _version(binary):
    result = _run(binary, ["--version"], 25)
    match = re.search(r"Lean \(version (4\.[^, ]+)", result.stdout)
    if result.returncode or not match:
        raise ValueError("Could not detect a Lean 4 version.")
    return match.group(1)


def detect():
    binary = _executable()
    if binary:
        try:
            return {"available": True, "version": _version(binary)}
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return {"available": False, "version": ""}


def _audited(theorem: str, output: str) -> bool:
    """Fail closed if Lean's axiom report is missing or unrecognised."""
    audit = re.search(
        rf"^'{re.escape(theorem)}' (?:does not depend on any axioms|"
        r"depends on axioms:\s*\[([^\]]*)\])$",
        output, re.MULTILINE,
    )
    if not audit:
        return False
    names = {x.strip() for x in (audit[1] or "").split(",") if x.strip()}
    return names <= _ALLOWED_AXIOMS


def verify(source: str, timeout: int = 45) -> dict:
    """Run one trusted candidate in a fresh Lean process with a time limit."""
    start = time.monotonic()

    def report(ok, output):
        return {"ok": ok, "output": output, "elapsed": round(time.monotonic() - start, 3)}

    binary = _executable()
    if not binary:
        return report(False, "Lean 4 is unavailable. Set RSI_LEAN to the path of the Lean executable.")
    if re.search(r"\b(sorry|sorryAx|admit|axiom|unsafe|native_decide)\b", source):
        return report(False, "The proof contains a disallowed declaration or tactic.")
    theorems = re.findall(r"^theorem\s+([a-zA-Z_]\w*)\b", source, re.MULTILINE)
    if not theorems:
        return report(False, "The axiom audit requires a named theorem.")
    for theorem in theorems:
        if f"#print axioms {theorem}" not in source.splitlines():
            source += f"\n#print axioms {theorem}\n"
    try:
        result = _run(binary, ["--stdin", "-j1", "-M768"], timeout, source)
    except subprocess.TimeoutExpired:
        return report(False, f"Lean exceeded the time limit of {timeout} s.")
    except OSError as exc:
        return report(False, f"Could not start Lean (error {exc.errno}).")
    output = result.stdout.strip()
    if result.returncode:
        return report(False, output or f"Lean exited with code {result.returncode}.")
    if "sorry" in output or not all(_audited(name, output) for name in theorems):
        return report(False, "Could not verify the list of axioms.\n" + output)
    return report(True, output)
