"""Local equivalent of the read-only Audit GitHub CI smoke job (no network)."""
from __future__ import annotations
import os, subprocess, sys, json, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
def main():
    start = time.time()
    files = sorted(p for p in (ROOT / "src" / "tectum").rglob("*.py") if "__pycache__" not in p.parts)
    for path in files:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    print(json.dumps({"step":"compile", "files":len(files), "exit":0}))
    targets = [
        (["tests/EW07"], None),
        (
            [
                "src/tests/AU5/test_security_regressions.py",
                "src/tests/AU5/test_contracts_bridge.py",
                "src/tests/AU5/test_e02_e31_intake.py",
            ],
            {**os.environ, "PYTHONPATH": str(ROOT / "src")},
        ),
    ]
    for target, env in targets:
        cmd = [sys.executable, "-B", "-m", "pytest", "-q", *target]
        completed = subprocess.run(cmd, cwd=ROOT, env=env)
        if completed.returncode != 0: return completed.returncode
        print(json.dumps({"step":"pytest", "target":target, "exit":completed.returncode}))
    print(json.dumps({"elapsedSeconds":round(time.time()-start,3), "result":"CI_SELF_CHECK_OK"}))
    return 0
if __name__ == "__main__": raise SystemExit(main())
