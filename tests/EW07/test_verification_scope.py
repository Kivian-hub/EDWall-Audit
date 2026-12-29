"""Check the public runner and offline release runner on isolated toy trees."""
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SHARED = ["src/tests/AU6/test_standard_rules.py", "src/tests/AU7/test_issue_ledger.py"]
INTEGRATION = "tests/integration/test_example.py"
ARCHIVE = "src/tests/AU5/test_earlier.py"


def put(folder, name, text):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8")


@pytest.fixture
def tree(tmp_path):
    put(tmp_path, "pytest.ini", "[pytest]\ntestpaths = tests/checks " + " ".join(SHARED))
    put(tmp_path, "tools/check_portable.cjs", "// No UI in this synthetic project.")
    for name in ("ci_check.py", "verify.py"):
        shutil.copyfile(ROOT / "tools" / name, tmp_path / "tools" / name)
    for name in SHARED + [INTEGRATION, "tests/checks/test_current.py"]:
        put(tmp_path, name, "def test_one(): pass\n")
    put(tmp_path, ARCHIVE, "def test_archive(): assert False\n")
    put(tmp_path, "tools/test_scopes.json", json.dumps({INTEGRATION: "integration", ARCHIVE: "additional"}))
    put(tmp_path, "tools/archive-tests.txt", "\n".join(SHARED + [ARCHIVE]))
    put(tmp_path, "tools/integration-cases.json", json.dumps({"tests.integration.test_example": ["test_one"]}))
    return tmp_path


def check(folder, *cmd):
    env = dict(os.environ, AUDIT_VERIFY_ARCHIVES="1", PYTEST_ADDOPTS="", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    result = subprocess.run([sys.executable, "-B", *cmd], cwd=folder, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=40)
    print(result.stdout)
    return result


@pytest.mark.parametrize("name", ["tests/new/test_future.py", "src/tests/extra/new_test.py", "tools/test_future.py"])
def test_unclassified_file_fails_both_commands(tree, name):
    put(tree, name, "def test_missing(): pass\n")
    for cmd in (["tools/ci_check.py"], ["tools/verify.py", "all"]):
        result = check(tree, *cmd)
        assert result.returncode and name in result.stdout


def test_skip_reason_reaches_ci_and_blocks_current_checks(tree):
    put(tree, "tests/checks/test_current.py",
        "import pytest\ndef test_pending(): pytest.skip('Synthetic dependency unavailable')\n")
    for cmd in (["tools/ci_check.py"], ["tools/verify.py", "all"]):
        result = check(tree, *cmd)
        assert result.returncode and "Synthetic dependency unavailable" in result.stdout


def test_current_tests_do_not_inherit_archival_mode_or_omit_suffix(tree):
    put(tree, "tests/checks/today_test.py",
        "import os\ndef test_mode(): assert os.environ['AUDIT_VERIFY_ARCHIVES']=='0'\n")
    report = tree / "current.xml"
    result = check(tree, "tools/verify.py", "all", "--junitxml", str(report))
    assert result.returncode == 0
    xml = report.read_text(encoding="utf8")
    assert 'name="test_mode"' in xml and "test_example" in xml and "test_archive" not in xml


def test_integration_case_cannot_disappear_behind_equal_count(tree):
    put(tree, INTEGRATION, "def test_substitute(): pass\n")
    result = check(tree, "tools/verify.py", "integration")
    assert result.returncode and "test_one" in result.stdout


def test_ci_refuses_integration_relabelled_as_history(tree):
    put(tree, "tools/test_scopes.json", json.dumps({INTEGRATION: "additional", ARCHIVE: "additional"}))
    result = check(tree, "tools/ci_check.py")
    assert result.returncode and INTEGRATION in result.stdout
