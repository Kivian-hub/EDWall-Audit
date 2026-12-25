"""AU-6 CFIHOS 2.0.0 test-model fixture/loader tests."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json

import pytest

from tectum.audit import (
    StandardModelError,
    class_chain,
    class_properties,
    has_class_relation,
    load_model,
    validate_model,
)


ROOT = Path(__file__).resolve().parents[3]
REPO = ROOT.parent
PROFILE = REPO / "Standard" / "src" / "schemas" / "cfihos" / "2.0.0" / "profile.json"


def test_cfihos_model_is_readable_representative_and_marked_test_fixture():
    model = load_model()
    assert model["schema"] == "audit-cfihos-2.0.0-test-model-1"
    assert model["notPublished"] is True
    assert "NOT a published EDWall Standard" in model["title"]
    assert len(model["classes"]) == 7 and len(model["properties"]) == 10
    assert len(model["classProperties"]) == 10 and len(model["classRelations"]) == 7
    source = model["source"]
    assert source["profileSha256"] == sha256(PROFILE.read_bytes()).hexdigest()
    assert source["profileVersion"] == "1.0.0" and source["release"] == "2.0"
    assert source["libraryBytes"] == 64032768 and source["libraryNotCopiedToBuild"] is True


def test_cfihos_class_hierarchy_and_inherited_properties():
    model = load_model()
    assert class_chain(model, "centrifugal pump") == [
        "centrifugal pump", "pump", "mechanical equipment class", "class"]
    assert class_chain(model, "class") == ["class"]
    assert len(class_properties(model, "pump")) == 10
    assert "pump type" in class_properties(model, "centrifugal pump")
    assert class_properties(model, "class") == []
    assert has_class_relation(model, "pump", "centrifugal pump") is True
    assert has_class_relation(model, "pump", "class") is False


def test_cfihos_model_rejects_unknown_parent_and_cycle_without_changing_file():
    path = Path(__file__).resolve().parents[3] / "verification" / "fixtures" / "au6-cfihos-model" / "cfihos-2.0.0-test-model.json"
    before = sha256(path.read_bytes()).hexdigest()
    model = json.loads(path.read_text(encoding="utf-8"))
    broken = deepcopy(model)
    broken["classes"][0]["parent"] = "no such class"
    with pytest.raises(StandardModelError, match="UNKNOWN_PARENT"):
        validate_model(broken)
    cycle = deepcopy(model)
    cycle["classes"][0]["parent"] = cycle["classes"][0]["name"]
    with pytest.raises(StandardModelError, match="CLASS_CYCLE"):
        validate_model(cycle)
    assert before == sha256(path.read_bytes()).hexdigest()


def test_cfihos_model_refuses_unmarked_or_missing_class_property_reference():
    model = load_model()
    bad = deepcopy(model)
    bad["notPublished"] = False
    with pytest.raises(StandardModelError, match="NOT_PUBLISHED_FLAG"):
        validate_model(bad)
    bad = deepcopy(model)
    bad["classProperties"][0]["property"] = "not a CFIHOS property"
    with pytest.raises(StandardModelError, match="CLASS_PROPERTY_REFERENCE"):
        validate_model(bad)
