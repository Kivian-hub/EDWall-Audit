"""AU-8 inbound E10/E14/E15 duplicate-protection tests."""

from __future__ import annotations

from copy import deepcopy

import pytest

from tectum.audit import InboundConflict, InboundRegister


def test_accept_e10_e14_e15_once_and_duplicate_does_not_recount():
    reg = InboundRegister()
    for kind, payload in [("E10", {"facts": [{"id": "e1", "power": "110"}]}),
                          ("E14", {"links": [{"id": "l1"}]}),
                          ("E15", {"finding": {"id": "f1"}})]:
        result = reg.accept(kind, "PKG-" + kind, "R1", payload)
        assert result["accepted"] is True and result["duplicate"] is False
    assert reg.counts() == {"E10": 1, "E14": 1, "E15": 1}
    before = reg.snapshot()
    again = reg.accept("E10", "PKG-E10", "R1", {"facts": [{"id": "e1", "power": "110"}]})
    assert again["duplicate"] is True and again["accepted"] is False
    assert reg.counts() == {"E10": 1, "E14": 1, "E15": 1}
    assert reg.snapshot() == before
    assert again["receipt"] == before["records"][0]["receipt"]


def test_same_package_revision_with_different_bytes_conflicts_without_mutating_state():
    reg = InboundRegister()
    reg.accept("E10", "P-1", "R1", {"facts": [{"id": "e1", "power": "110"}]})
    before = reg.snapshot()
    with pytest.raises(InboundConflict, match="PACKAGE_REVISION_CONFLICT"):
        reg.accept("E10", "P-1", "R1", {"facts": [{"id": "e1", "power": "160"}]})
    assert reg.snapshot() == before
    with pytest.raises(InboundConflict, match="UNKNOWN_INBOUND_KIND"):
        reg.accept("E16", "P-1", "R1", {})
    assert reg.snapshot() == before


def test_new_revision_is_a_new_unique_record_and_counts_increase():
    reg = InboundRegister()
    p1 = {"facts": [{"id": "e1", "power": "110"}]}
    p2 = {"facts": [{"id": "e1", "power": "160"}]}
    r1 = reg.accept("E10", "P-1", "R1", p1)
    r2 = reg.accept("E10", "P-1", "R2", p2)
    assert r1["receipt"] != r2["receipt"]
    assert reg.counts()["E10"] == 2
    assert all(r["accepted"] for r in [r1, r2])
