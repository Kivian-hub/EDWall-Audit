"""AU-6 registry graph tests: hierarchy, instances, documents, relations, identity decisions."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from tectum.audit import (
    RegistryGraphError,
    active_instance_ids,
    find_source_conflicts,
    hierarchy_chain,
    load_model,
    validate_registry_graph,
)


ROOT = Path(__file__).resolve().parents[3]
SCENARIO = ROOT / "verification" / "fixtures" / "au6-cfihos-model" / "registry-graph-scenario.json"


def graph():
    return json.loads(SCENARIO.read_text(encoding="utf-8"))


def test_graph_scenario_covers_hierarchy_instances_documents_relations_decisions():
    g = graph()
    counts = validate_registry_graph(g, load_model())
    assert counts == {"hierarchy": 3, "positions": 11, "instances": 9,
                      "documents": 2, "relations": 2, "identityDecisions": 4}
    assert hierarchy_chain(g, "system-01") == ["system-01", "unit-01", "site-01"]
    assert active_instance_ids(g)["pos-p101"] == "inst-p101-new"
    assert active_instance_ids(g)["pos-p102"] == "inst-p102"
    assert g["notPublishedStandard"] is True and g["testFixture"] is True


def test_hierarchy_cycle_and_unknown_class_are_rejected():
    g = graph()
    bad = deepcopy(g)
    bad["hierarchy"][0]["parentId"] = "system-01"
    with pytest.raises(RegistryGraphError, match="HIERARCHY_CYCLE"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(g)
    bad["positions"][0]["className"] = "unknown CFIHOS class"
    with pytest.raises(RegistryGraphError, match="UNKNOWN_CLASS"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(g)
    bad["positions"][0]["hierarchyId"] = "missing-system"
    with pytest.raises(RegistryGraphError, match="UNKNOWN_POSITION_HIERARCHY"):
        validate_registry_graph(bad, load_model())


def test_instance_lifecycle_requires_one_active_and_consistent_replacement():
    g = graph()
    old, new = g["instances"][0], g["instances"][1]
    assert old["status"] == "retired" and old["supersededBy"] == new["id"]
    assert new["status"] == "active" and new["validFrom"] == 2
    bad = deepcopy(g)
    bad["instances"].append({"id": "inst-extra", "positionId": "pos-p102", "serial": "X",
                             "status": "active", "validFrom": 1, "validTo": None})
    with pytest.raises(RegistryGraphError, match="MULTIPLE_ACTIVE_INSTANCES"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(g)
    bad["identityDecisions"][1]["oldInstanceId"] = "inst-p102"
    with pytest.raises(RegistryGraphError, match="REPLACEMENT_POSITION"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(g)
    bad["instances"][1]["status"] = "retired"
    with pytest.raises(RegistryGraphError, match="ACTIVE_INSTANCE_REQUIRED"):
        validate_registry_graph(bad, load_model())


def test_documents_and_relations_require_known_targets_and_states():
    bad = deepcopy(graph())
    bad["documents"][0]["linkedObjectIds"].append("missing-object")
    with pytest.raises(RegistryGraphError, match="UNKNOWN_DOCUMENT_LINK"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(graph())
    bad["relations"][0]["toId"] = "missing-position"
    with pytest.raises(RegistryGraphError, match="UNKNOWN_RELATION_ENDPOINT"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(graph())
    bad["relations"][0]["status"] = "maybe"
    with pytest.raises(RegistryGraphError, match="RELATION_STATUS"):
        validate_registry_graph(bad, load_model())


def test_identity_decisions_require_actor_basis_and_valid_lifecycle_targets():
    bad = deepcopy(graph())
    bad["identityDecisions"][0]["actor"] = " "
    with pytest.raises(RegistryGraphError, match="DECISION_ACTOR"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(graph())
    bad["identityDecisions"][0]["basis"] = ""
    with pytest.raises(RegistryGraphError, match="DECISION_BASIS"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(graph())
    bad["identityDecisions"][2]["toIds"] = ["pos-split-a"]
    with pytest.raises(RegistryGraphError, match="SPLIT_TARGET"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(graph())
    for item in bad["positions"]:
        if item["id"] == "pos-split-old":
            item["state"] = "present"
    with pytest.raises(RegistryGraphError, match="ACTIVE_INSTANCE_REQUIRED"):
        validate_registry_graph(bad, load_model())
    bad = deepcopy(graph())
    bad["identityDecisions"][2]["fromId"] = "pos-p102"
    with pytest.raises(RegistryGraphError, match="SPLIT_STATE"):
        validate_registry_graph(bad, load_model())


def test_conflicting_source_claims_are_preserved_unresolved():
    g = graph()
    before = deepcopy(g["claims"])
    conflicts = find_source_conflicts(g["claims"])
    assert len(conflicts) == 1 and conflicts[0]["state"] == "unresolved"
    assert conflicts[0]["positionId"] == "pos-p101" and conflicts[0]["field"] == "power"
    assert sorted(v["raw"] for v in conflicts[0]["values"]) == ["150", "160"]
    assert g["claims"] == before
