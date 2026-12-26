"""Regression coverage for the public profile facade and internal phase boundaries."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

import tectum.audit as audit
from tectum.audit import profile

ROOT = Path(__file__).resolve().parents[1] / "fixtures"
TABLES = ROOT / "audit-v1/contracts/input/data"


def test_synthetic_revision_inputs_are_exactly_pinned():
    folder = ROOT / "audit-v2"
    assert json.loads((ROOT / "manifest-v2.json").read_bytes()) == {
        file.relative_to(folder).as_posix(): sha256(file.read_bytes()).hexdigest()
        for file in folder.rglob("*") if file.is_file()
    }


@pytest.mark.parametrize("join,expected_paths", [("inner", 5), ("left", 6)])
def test_trace_retains_order_addresses_multiplicity_and_reverse_matches(join, expected_paths):
    p = profile.ps01_profile(TABLES / "work.csv", TABLES / "assignments.csv")
    p["steps"][0]["join"] = join
    source, right = [audit.load_csv(TABLES / name, version="R2") for name in ("work.csv", "assignments.csv")]
    before = deepcopy((p, source, right))
    assert isinstance(source, profile.Table) and audit.Table is profile.Table
    output = audit.preview_profile(p, source, {right.name: right}, trace_paths=True)
    assert profile.preview_profile(p, source, right, trace_paths=True) == output
    assert (p, source, right) == before
    assert output["totals"]["pathCount"] == len(output["finalPaths"]) == expected_paths
    assert [event["matches"] for event in output["pathEvents"]] == [1, 1, 2, 0, 1]
    assert output["pathEvents"][3]["emptySubstitutions"] == int(join == "left")
    assert output["multiplicity"][2]["rightRowIds"] == ["A-03", "A-06"]
    assert output["multiplicity"][2]["status"] == "above"
    assert output["multiplicity"][3]["status"] == "below"
    assert output["sourceKeys"][2]["rightAddresses"] == ["assignments.csv#4", "assignments.csv#5"]
    assert [entry["matchedSources"] for entry in output["rightKeys"][2:4]] == [["work.csv#4"]] * 2


def test_rejection_does_not_contaminate_subsequent_preview():
    p = profile.ps01_profile(TABLES / "work.csv", TABLES / "assignments.csv")
    left, right = [profile.load_csv(TABLES / name, version="R2") for name in ("work.csv", "assignments.csv")]
    invalid = deepcopy(p)
    invalid["sourceRef"]["sha256"] = "0" * 64
    invalid["steps"][0]["rightRef"]["version"] = "R1"
    rejected = profile.preview_profile(invalid, left, right)
    assert rejected["blocked"] and rejected["blockReasons"] == [
        profile.SOURCE_HASH_MISMATCH, profile.SOURCE_VERSION_MISMATCH]
    current = profile.preview_profile(p, left, right)
    assert not current["blocked"] and not current["blockReasons"]
    assert "pathEvents" not in current and "finalPaths" not in current
    with pytest.raises(audit.ProfileError) as error:
        profile.preview_profile(p, left, {})
    assert error.value.code == "SOURCE_MISSING"
