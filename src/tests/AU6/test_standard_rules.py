"""AU-6 STD-1 / synthetic STD-2 L03 matrix and rule evaluator tests."""

from __future__ import annotations

import csv
import os
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tectum.audit.standard_rules import StandardRuleError, evaluate_standard


def test_cross_check_preserves_duplicate_and_missing_references():
    rules = {
        "revision": "R1",
        "class_rules": [{"kind": "motor", "field": "power", "unit": "kW"}],
        "cross_checks": [{"left": "loads.motor", "right": "equipment.tag", "kind": "motor",
                          "compare": ["power", "unit"], "relation": "exact_numeric_and_unit"}],
    }
    motor = {"tag": "M-01", "kind": "motor", "power": "55", "unit": "kW"}
    outcomes = evaluate_standard(rules, [motor | {"entity_id": key} for key in ("A", "B")],
                                 [{"row_id": "duplicate", "motor": "M-01"},
                                  {"row_id": "missing", "motor": "M-1"}])["outcomes"]
    assert outcomes["duplicate"]["checks"][0]["code"] == "REFERENCE_AMBIGUOUS"
    assert outcomes["missing"]["checks"][0]["code"] == "REFERENCE_NOT_FOUND"


ROOT = Path(__file__).resolve().parents[3]
if os.environ.get("AUDIT_VERIFY_ARCHIVES") == "1":
    LEGACY = ROOT / "legacy" / "impact-1.2" / "Tectum-Impact-1.2"
    SOURCE = LEGACY / "sample" / "inputs"
    OUT = ROOT / ".local" / "checks" / "au6-standard-l03"
    FIXTURE = ROOT / "verification" / "fixtures" / "au6-standard-l03"
else:
    SOURCE = OUT = FIXTURE = ROOT / "tests/fixtures/audit-v2"


def std(rev):
    if rev == "STD-1":
        return json.loads((SOURCE / "standard.json").read_text(encoding="utf-8"))
    return json.loads((FIXTURE / "std2-derived.json").read_text(encoding="utf-8"))


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def outcome(std_name, revision, check_code=None):
    equipment = read_csv(OUT / "inputs" / revision / "equipment.csv")
    if check_code is not None:
        equipment = [dict(row, check_code=check_code) for row in equipment]
    loads = read_csv(OUT / "inputs" / revision / "loads.csv")
    result = evaluate_standard(std(std_name), equipment, loads)
    return {key: value["outcome"] for key, value in result["outcomes"].items()}


def test_std2_fixture_is_synthetic_derived_from_std1():
    one, two = std("STD-1"), std("STD-2")
    assert two["revision"] == "STD-2" and two["published"] is False
    assert two["status"] == "synthetic-au6-l03-fixture-not-published"
    assert two["derivedFrom"]["sha256"] == sha256((SOURCE / "standard.json").read_bytes()).hexdigest()
    assert two["derivedFrom"]["ruleBasis"].endswith("08-LOGIC.md:78 L03")
    assert two["class_rules"][:len(one["class_rules"])] == one["class_rules"]
    assert two["cross_checks"] == one["cross_checks"]
    assert two["class_rules"][-1] == {"kind": "pump", "field": "check_code", "required": True,
                                      "type": "text", "nonempty_after_strip": True}
    assert len(two["class_rules"]) == len(one["class_rules"]) + 1


def test_required_four_combination_matrix_and_effect_classification():
    vectors = {}
    for key in ("EQ-01", "EQ-03"):
        vectors[key] = {
            "R1/STD-1": outcome("STD-1", "R1")[key],
            "R2/STD-1": outcome("STD-1", "R2")[key],
            "R1/STD-2": outcome("STD-2", "R1")[key],
            "R2/STD-2": outcome("STD-2", "R2")[key],
        }
    assert vectors["EQ-01"] == {"R1/STD-1": "fail", "R2/STD-1": "pass",
                                "R1/STD-2": "fail", "R2/STD-2": "fail"}
    assert vectors["EQ-03"] == {"R1/STD-1": "pass", "R2/STD-1": "pass",
                                "R1/STD-2": "fail", "R2/STD-2": "fail"}
    effects = {}
    for key, v in vectors.items():
        effects[key] = {"dataEffect": v["R1/STD-1"] != v["R2/STD-1"] or v["R1/STD-2"] != v["R2/STD-2"],
                        "ruleEffect": v["R1/STD-1"] != v["R1/STD-2"] or v["R2/STD-1"] != v["R2/STD-2"]}
        effects[key]["bothReasons"] = effects[key]["dataEffect"] and effects[key]["ruleEffect"]
    assert effects["EQ-01"] == {"dataEffect": True, "ruleEffect": True, "bothReasons": True}
    assert effects["EQ-03"] == {"dataEffect": False, "ruleEffect": True, "bothReasons": False}


def test_check_code_ok_and_whitespace_rules():
    assert outcome("STD-2", "R2", check_code="OK")["EQ-01"] == "pass"
    assert outcome("STD-2", "R2", check_code="OK")["EQ-03"] == "pass"
    assert outcome("STD-2", "R2", check_code="   ")["EQ-01"] == "fail"
    assert outcome("STD-2", "R2", check_code="   ")["EQ-03"] == "fail"
    assert outcome("STD-1", "R1") == outcome("STD-1", "R1", check_code="OK")
    assert outcome("STD-1", "R2") == outcome("STD-1", "R2", check_code="   ")


def test_requirement_reason_for_empty_power_and_check_code_is_visible():
    result = evaluate_standard(std("STD-2"), read_csv(OUT / "inputs" / "R1" / "equipment.csv"),
                               read_csv(OUT / "inputs" / "R1" / "loads.csv"))
    checks = result["outcomes"]["EQ-01"]["checks"]
    assert [c["field"] for c in checks] == ["power", "check_code"]
    assert all(c["outcome"] == "fail" and c["code"] == "REQUIRED_VALUE_MISSING" for c in checks)
    assert result["outcomes"]["EQ-03"]["checks"][0]["outcome"] == "pass"
    assert result["outcomes"]["EQ-03"]["checks"][1]["outcome"] == "fail"


def test_bad_rule_or_missing_numbers_are_not_silently_ignored():
    with pytest.raises(StandardRuleError, match="class_rules"):
        evaluate_standard({"revision": "STD-1", "class_rules": []}, [])
    bad = {"revision": "STD-1", "class_rules": [{"kind": "pump", "field": "power"}]}
    result = evaluate_standard(bad, [{"entity_id": "E1", "kind": "pump", "power": "many", "unit": "kW"}], [])
    assert result["outcomes"]["E1"]["outcome"] == "fail"
    assert result["outcomes"]["E1"]["checks"][0]["code"] == "NOT_NUMERIC"
