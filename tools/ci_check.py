"""Local equivalent of the read-only Audit GitHub CI smoke job (no network)."""
from __future__ import annotations
import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    start = time.time()
    files = sorted(p for p in (ROOT / "src" / "tectum").rglob("*.py") if "__pycache__" not in p.parts)
    for path in files:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    print(json.dumps({"step": "compile", "files": len(files), "exit": 0}))

    svgs = sorted((ROOT / "docs" / "images").glob("*.svg"))
    for svg in svgs:
        ET.parse(svg)
    print(json.dumps({"step": "svg-xml", "files": len(svgs), "exit": 0}))

    subprocess.run(["node", str(ROOT / "tools" / "check_portable.cjs")], cwd=ROOT, check=True)
    # pytest.ini declares every standalone path. Cross-module and historical
    # jobs are intentionally separate and fail if their inputs are missing.
    cmd = [sys.executable, "-B", "-m", "pytest", "-rs", "-q"]
    completed = subprocess.run(cmd, cwd=ROOT)
    if completed.returncode:
        return completed.returncode
    print(json.dumps({"step": "pytest", "suite": "standalone", "exit": 0}))
    print(json.dumps({"elapsedSeconds": round(time.time() - start, 3), "result": "CI_SELF_CHECK_OK"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
