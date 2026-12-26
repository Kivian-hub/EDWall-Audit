"""Run one explicitly identified suite. No result substitutes for a different suite."""
import argparse
import os
from configparser import ConfigParser
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def select():
    parser = ConfigParser(interpolation=None)
    parser.read(ROOT / "pytest.ini", encoding="utf8")
    standalone = set()
    for part in parser["pytest"]["testpaths"].split():
        path = ROOT / part
        if not path.exists():
            raise SystemExit(f"Missing standalone target: {part}")
        standalone.update(path.rglob("test_*.py") if path.is_dir() else [path])
    integration = set((ROOT / "tests" / "integration").rglob("test_*.py"))
    if not integration or standalone & integration:
        raise SystemExit("Missing or overlapping integration tests")
    all_tests = {p for base in ("tests", "src/tests") for p in (ROOT / base).rglob("test_*.py")}
    historical = {ROOT / line for line in (ROOT / "tools/archive-tests.txt").read_text(
        encoding="utf-8").splitlines() if line}
    current = standalone | integration
    mismatch = all_tests ^ (current | historical)
    if mismatch:
        raise SystemExit("Missing or unclassified test modules: " + ", ".join(
            str(p.relative_to(ROOT)) for p in sorted(mismatch)))
    return {"standalone": standalone, "integration": integration,
            "historical": historical, "all": current}


def run(name, modules, xml):
    files = sorted(str(p.relative_to(ROOT)) for p in modules)
    if not files:
        raise SystemExit(f"Empty suite: {name}")
    print(f"Suite {name}: {len(files)} modules", flush=True)
    cmd = [sys.executable, "-B", "-m", "pytest", "-rsfE"]
    if xml:
        cmd.append("--junitxml=" + str(xml.resolve()))
    # AU6 and AU7 exercise the same assertions on both sets of inputs. Never
    # inherit a caller's mode, and keep the two runs in separate processes.
    env = dict(os.environ, AUDIT_VERIFY_ARCHIVES="1" if name == "historical" else "0")
    return subprocess.call(cmd + files, cwd=ROOT, env=env)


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
