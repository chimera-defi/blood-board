"""Runs mailbox.jsonl through the Blood adapter and the Python adapter, and compares every line.

Stdlib only. Builds the Blood adapter with the Blood toolchain ($BLOOD, else `blood` on PATH, else
~/.blood/toolchains/v0.0.26/blood) into a temp dir, runs both adapters on a fresh log, and checks each output line
against its expect. Exit 0 only if both implementations match every line.

Usage: python3 conformance/run.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAILBOX = os.path.join(HERE, "mailbox.jsonl")
PY_ADAPTER = os.path.join(ROOT, "compare", "python", "conformance_adapter.py")


def blood_bin():
    return os.environ.get("BLOOD") or shutil.which("blood") or os.path.expanduser("~/.blood/toolchains/v0.0.26/blood")


def run_adapter(cmd, ops):
    r = subprocess.run(cmd, input=ops, capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit(f"{cmd[0]} exited {r.returncode}: {r.stderr.strip()}")
    return [json.loads(line) for line in r.stdout.splitlines()]


def main():
    with open(MAILBOX) as f:
        cases = [json.loads(line) for line in f if line.strip()]
    ops = "".join(json.dumps(c["op"]) + "\n" for c in cases)
    with tempfile.TemporaryDirectory() as d:
        adapter = os.path.join(d, "blood-adapter")
        subprocess.run([blood_bin(), "build", "conformance.main", "-o", adapter], cwd=ROOT, check=True)
        outs = {
            "blood": run_adapter([adapter, os.path.join(d, "blood.jsonl")], ops),
            "python": run_adapter([sys.executable, PY_ADAPTER, os.path.join(d, "python.sqlite")], ops),
        }
    bad = 0
    for name, got in outs.items():
        if len(got) > len(cases):
            bad += len(got) - len(cases)
            print(f"{name}: {len(got) - len(cases)} unexpected output lines")
        mismatches = [(i + 1, c["expect"], got[i] if i < len(got) else None)
                      for i, c in enumerate(cases) if i >= len(got) or json.dumps(got[i]) != json.dumps(c["expect"])]
        bad += len(mismatches)
        print(f"{name}: {len(cases) - len(mismatches)}/{len(cases)} lines match")
        for line, expect, actual in mismatches:
            print(f"  line {line}: expected {json.dumps(expect)}, got {json.dumps(actual)}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
