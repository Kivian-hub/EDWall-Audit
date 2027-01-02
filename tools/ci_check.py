"""Local equivalent of the read-only Audit GitHub CI smoke job (no network)."""
from __future__ import annotations
import argparse
import json
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

if __package__:
    from . import verify
else:
    import verify

ROOT = Path(__file__).resolve().parents[1]


def verify_test_paths():
    suites = verify.select()
    print(json.dumps({"step": "test scope", "modules": {k: len(v) for k, v in suites.items()},
                      "required integration cases": len(verify.required_examples())}), flush=True)
    return suites["standalone"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junitxml", type=Path, default=ROOT / ".local" / "standalone-ci.xml")
    args = parser.parse_args()
    standalone = verify_test_paths()
    start = time.time()
    files = sorted(p for p in (ROOT / "src" / "tectum").rglob("*.py") if "__pycache__" not in p.parts)
    for path in files:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    print(json.dumps({"step": "compile", "files": len(files), "exit": 0}))

    svgs = sorted((ROOT / "docs" / "images").glob("*.svg"))
    for svg in svgs:
        ET.parse(svg)
    print(json.dumps({"step": "svg-xml", "files": len(svgs), "exit": 0}))

    code = verify.run("standalone", standalone, args.junitxml)
    if code:
        return code
    print(json.dumps({"step": "pytest", "suite": "standalone", "exit": 0}))
    subprocess.run(["node", str(ROOT / "tools" / "check_standard.cjs")], cwd=ROOT, check=True)
    subprocess.run(["node", str(ROOT / "tools" / "check_exchange.cjs")], cwd=ROOT, check=True)
    subprocess.run(["node", str(ROOT / "tools" / "check_portable.cjs")], cwd=ROOT, check=True)
    print(json.dumps({"elapsedSeconds": round(time.time() - start, 3), "result": "CI_SELF_CHECK_OK"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
