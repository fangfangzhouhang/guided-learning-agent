"""Check normalized SHA-256 and rerun the complete offline acceptance suite."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "DELIVERY.md"
ENTRY = re.compile(r"^([a-f0-9]{64})  (.+)$", re.M)


def digest(name):
    raw = (ROOT / name).read_bytes()
    if b"\x00" not in raw:
        raw = raw.replace(b"\r\n", b"\n")
    if name == "DELIVERY.md":
        raw = re.sub(rb"(?m)^[0-9a-f]{64}  DELIVERY\.md$", b"0" * 64 + b"  DELIVERY.md", raw)
    return hashlib.sha256(raw).hexdigest()


def verify():
    entries = ENTRY.findall(MANIFEST.read_text(encoding="utf-8"))
    names = {path for _, path in entries}
    if "DELIVERY.md" not in names or len(names) != len(entries):
        raise SystemExit("Missing manifest or duplicate path")
    if (ROOT / ".git").exists():
        tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
                      .decode().rstrip("\0").split("\0"))
        if tracked != names:
            raise SystemExit(f"Manifest and tracked file list differ: {tracked ^ names}")
    for expected, path in entries:
        if not (ROOT / path).resolve().is_relative_to(ROOT) or digest(path) != expected:
            raise SystemExit(f"SHA-256 mismatch: {path}")
    print(f"SHA-256 OK: {len(entries)} files", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hash-only", action="store_true")
    args = parser.parse_args()
    verify()
    if args.hash_only:
        return
    env = dict(os.environ, LLM_API_KEY="", PYTHONUTF8="1")
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "actual.json"
        for argv in (["-m", "pytest", "-q"], ["evals/run_evals.py", "--json", str(out)]):
            subprocess.run([sys.executable, *argv], cwd=ROOT, env=env, check=True)
        reference = ROOT / "evals" / "baseline-f9c2707-offline.json"
        if json.loads(out.read_text(encoding="utf8")) != json.loads(reference.read_text(encoding="utf8")):
            raise SystemExit("Harness changed: check per-case outcomes against the baseline")
    print("All 8 teaching cases and all 30 offline decisions match the baseline.")


if __name__ == "__main__":
    main()
