"""AU-6 first registry slice tests: stable positions, observations, R1→R2 events."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from tectum.audit import (
    build_equipment_registry,
    build_equipment_registry_from_views,
    find_source_conflicts,
    stable_position_id,
)
from tectum.audit.sources import SourceRegistry


ROOT = Path(__file__).resolve().parents[3]
DB = ROOT / ".local" / "checks" / "au4-e05-draft-final" / "candidate.sqlite3"


def views_and_registry():
    registry = SourceRegistry(DB)
    views = []
    for delivery in (1, 2):
        receipt = registry.receipt(delivery)
        views.append({"delivery": delivery, "revision": receipt["revision"],
                      "mode": receipt["mode"], "stream": receipt["stream"],
                      "rows": registry.rows(delivery)})
    return views, build_equipment_registry(registry, [1, 2])


def test_positions_have_stable_ids_and_row_order_does_not_change_them():
    views, result = views_and_registry()
    assert [item["key"] for item in result["positions"]] == [
        ["EQ-01"], ["EQ-02"], ["EQ-03"], ["EQ-04"]]
    ids = {tuple(item["key"]): item["id"] for item in result["positions"]}
    assert ids[("EQ-01",)] == "pos-20b97dee32246121"
    assert ids[("EQ-02",)] == "pos-0b645e13ba7a9b08"
    assert stable_position_id("equipment", ["EQ-01"]) == ids[("EQ-01",)]
    assert stable_position_id("equipment", ["EQ-01", "A"]) != stable_position_id("equipment", ["EQ-01"])
    swapped = deepcopy(views)
    for view in swapped:
        view["rows"]["tables"][0]["rows"].reverse()
    assert build_equipment_registry_from_views(swapped) == result


def test_r1_to_r2_events_and_observation_ledger():
    _, result = views_and_registry()
    assert len(result["observations"]) == 18
    assert len(result["absences"]) == 1
    assert [(event["type"], event.get("key")) for event in result["events"]] == [
        ("added", ["EQ-04"]), ("absent_pending_review", ["EQ-02"]),
        ("value_changed", ["EQ-01"])]
    changed = next(event for event in result["events"] if event["type"] == "value_changed")
    assert changed["field"] == "power"
    assert changed["before"]["raw"] == "110" and changed["after"]["raw"] == "160"
    assert changed["before"]["locator"] == "R1/equipment.csv#B2"
    assert changed["after"]["locator"] == "R2/equipment.csv#C2"
    assert all(obs["locator"] and obs["evidence"] for obs in result["observations"])
    fields = {(obs["delivery"], obs["field"], obs["raw"]) for obs in result["observations"]}
    assert (1, "power", "110") in fields and (2, "power", "160") in fields
    assert (1, "power", "20") in fields and (2, "power", "40") in fields


def test_absence_pending_review_preserves_position_and_history():
    _, result = views_and_registry()
    by_key = {tuple(item["key"]): item for item in result["positions"]}
    absent = by_key[("EQ-02",)]
    assert absent["state"] == "absent_pending_review"
    assert absent["current"] is None
    assert absent["lastSeenDelivery"] == 1
    assert absent["lastKnown"]["power"]["raw"] == "20"
    assert result["absences"][0]["positionId"] == absent["id"]
    assert result["absences"][0]["previous"]["originalRevision"] == "R1"
    assert by_key[("EQ-01",)]["state"] == "present"
    assert by_key[("EQ-01",)]["current"]["power"]["raw"] == "160"
    assert by_key[("EQ-03",)]["current"]["power"]["originalRevision"] == "R1"


def test_conflicts_are_explicit_and_revision_change_is_not_a_conflict():
    _, result = views_and_registry()
    assert result["sourceConflicts"] == []
    assert [event["type"] for event in result["events"]].count("value_changed") == 1
    good = [{"positionId": "p1", "field": "power", "raw": "160", "source": "supplier-a", "locator": "a#1"},
            {"positionId": "p1", "field": "power", "raw": "160", "source": "supplier-b", "locator": "b#1"}]
    assert find_source_conflicts(good) == []
    bad = good + [{"positionId": "p1", "field": "power", "raw": "170", "source": "supplier-b", "locator": "b#2"}]
    conflicts = find_source_conflicts(bad)
    assert len(conflicts) == 1 and conflicts[0]["state"] == "unresolved"
    assert [entry["raw"] for entry in conflicts[0]["values"]] == ["160", "160", "170"]


def test_duplicate_position_key_and_empty_key_are_rejected():
    _, result = views_and_registry()
    views, _ = views_and_registry()
    views[0]["rows"]["tables"][0]["rows"].append(deepcopy(views[0]["rows"]["tables"][0]["rows"][0]))
    with pytest.raises(ValueError, match="DUPLICATE_POSITION_KEY"):
        build_equipment_registry_from_views(views)
    with pytest.raises(ValueError, match="key must be non-empty"):
        stable_position_id("equipment", [""])
    assert len(result["documents"]) == 2
    assert result["documents"][0]["path"] == "R1/equipment.csv"
