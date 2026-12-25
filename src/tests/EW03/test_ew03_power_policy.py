"""EW-03 POWER_CONFLICTS policy check after new R1/R2 and E11 R2 evidence."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew03-power-policy"


def load():
    return json.loads((OUT / "check.json").read_bytes())


def test_power_conflicts_remain_unresolved_and_not_adjudicated():
    c = load()
    assert c["stillUnresolved"] is True and c["allPassed"] is True
    assert c["conflicts"]["P-101"]["distinctNumericValues"] == ["90", "110", "150", "160"]
    assert c["conflicts"]["P-102"]["distinctNumericValues"] == ["60", "160"]
    assert all(v["conflict"] is True and v["adjudicated"] is False for v in c["conflicts"].values())
    assert "adjudicated=false" in c["policy"]


def test_new_r1_r2_model_and_e11_r2_values_do_not_resolve_conflict():
    c = load()
    for tag, v in c["conflicts"].items():
        assert v["afterNewInputsDistinct"] == v["distinctNumericValues"]
    assert c["downstream"]["E16"] == [["pos-p102", "160", "agreed", "DEC-101"]]
    assert [x[0] for x in c["downstream"]["E12"]] == ["pos-p102", "pos-p103"]
    assert len(c["checks"]) == 5 and all(x["pass"] for x in c["checks"])
