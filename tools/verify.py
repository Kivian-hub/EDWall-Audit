"""Run one explicitly identified suite. No result substitutes for a different suite."""
import argparse
import json
import os
from configparser import ConfigParser
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SHARED = {"src/tests/AU6/test_standard_rules.py", "src/tests/AU7/test_issue_ledger.py"}


def discover():
    """Include new source directories, but never walk archived inputs or local build trees."""
    ignored = {".git", ".local", ".venv", "venv", ".pytest_cache", "__pycache__", "node_modules",
               "build", "dist", "htmlcov"}
    found = set()
    for folder, children, files in ROOT.walk():
        children[:] = [d for d in children if d not in ignored and
                       not (folder == ROOT and d in {"legacy", "verification"})]
        for name in files:
            if name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")):
                found.add((folder / name).relative_to(ROOT).as_posix())
    return found


def required_examples():
    cases = json.loads((ROOT / "tools/integration-cases.json").read_bytes())
    if not isinstance(cases, dict) or not cases or not all(
        isinstance(names, list) and names and all(isinstance(n, str) and n for n in names)
        and len(names) == len(set(names)) for names in cases.values()
    ):
        raise SystemExit("Invalid required integration case list")
    return {(module, name) for module, names in cases.items() for name in names}


def select():
    parser = ConfigParser(interpolation=None)
    parser.read(ROOT / "pytest.ini", encoding="utf8")
    found = discover()
    standalone = set()
    for part in parser["pytest"]["testpaths"].split():
        group = {path for path in found if path == part or path.startswith(part.rstrip("/") + "/")}
        if not group or standalone & group:
            raise SystemExit(f"Missing, empty or overlapping standalone target: {part}")
        standalone.update(group)
    integration = {p for p in found if p.startswith("tests/integration/")}
    if not integration or standalone & integration:
        raise SystemExit("Missing or overlapping integration tests")
    archive = (ROOT / "tools/archive-tests.txt").read_text(encoding="utf8").splitlines()
    historical = set(archive)
    if len(archive) != len(historical) or historical & standalone != SHARED or historical & integration:
        raise SystemExit("Duplicate or overlapping archive assignments")
    current = standalone | integration
    mismatch = found ^ (current | historical)
    if mismatch:
        raise SystemExit("Missing or unclassified test modules: " + ", ".join(sorted(mismatch)))
    declared = json.loads((ROOT / "tools/test_scopes.json").read_bytes())
    expected = {p: "integration" if p in integration else "additional" for p in found - standalone}
    wrong = [p for p in expected.keys() | declared.keys() if p not in expected or declared.get(p) != expected[p]]
    if wrong:
        raise SystemExit("Inconsistent test scopes: " + ", ".join(sorted(wrong)))
    pinned = {module for module, _ in required_examples()}
    modules = {path[:-3].replace("/", ".") for path in integration}
    if pinned != modules:
        raise SystemExit("Integration case inventory differs: " + ", ".join(sorted(pinned ^ modules)))
    return {"standalone": standalone, "integration": integration,
            "historical": historical, "all": current}


def check_results(name, modules, xml):
    rows = list(ET.parse(xml).iter("testcase"))
    observed = {(r.get("classname", ""), r.get("name", "")) for r in rows}
    problems = []
    for row in rows:
        for tag in ("skipped", "failure", "error"):
            detail = row.find(tag)
            if detail is not None:
                reason = detail.get("message") or detail.text or "no reason given"
                problems.append(f"{row.get('classname')}::{row.get('name')} {tag}: {reason}")
    if len(rows) != len(observed):
        problems.append("Duplicate results")
    for path in sorted(modules):
        module = path[:-3].replace("/", ".")
        if not any(owner == module or owner.startswith(module + ".") for owner, _ in observed):
            problems.append("No tests executed for " + path)
    if name in ("integration", "all"):
        for module, case in sorted(required_examples() - observed):
            problems.append(f"Missing required case {module}::{case}")
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"Suite {name}: {len(rows)} test results, {len(problems)} coverage issues", flush=True)
    return 1 if problems else 0


def run(name, modules, xml):
    files = sorted(modules)
    if not files:
        raise SystemExit(f"Empty suite: {name}")
    if xml is None:
        folder = ROOT / ".local"
        folder.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            return run(name, modules, Path(temp) / "results.xml")
    print(f"Suite {name}: {len(files)} modules", flush=True)
    cmd = [sys.executable, "-B", "-m", "pytest", "-rsfE", "-q"]
    cmd.append("--junitxml=" + str(xml.resolve()))
    # AU6 and AU7 exercise the same assertions on both sets of inputs. Never
    # inherit a caller's mode, and keep the two runs in separate processes.
    env = dict(os.environ, AUDIT_VERIFY_ARCHIVES="1" if name == "historical" else "0")
    code = subprocess.call(cmd + files, cwd=ROOT, env=env)
    return code or check_results(name, modules, xml)


if __name__ == "__main__":
    suites = select()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=[*suites, "with-archives"])
    parser.add_argument("--junitxml", type=Path)
    args = parser.parse_args()
    if args.suite == "with-archives":
        xml = args.junitxml
        current = run("all", suites["all"], xml)
        archive_xml = xml.with_name(xml.stem + "-historical.xml") if xml else None
        archived = run("historical", suites["historical"], archive_xml)
        print(f"Current exit {current}, historical exit {archived}")
        sys.exit(current or archived)
    sys.exit(run(args.suite, suites[args.suite], args.junitxml))
