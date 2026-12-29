"""Synthetic identities across source deliveries, dictionary entries and replacements."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json

import pytest

from tectum.audit.cfihos_model import SCHEMA, StandardModelError, validate_model
from tectum.audit.equipment_registry import build_equipment_registry
from tectum.audit.registry_graph import GRAPH_SCHEMA, RegistryGraphError, validate_registry_graph
from tectum.audit.sources import SourceRegistry
from tectum.audit.standard_rules import StandardRuleError, evaluate_standard


def register(registry, scope, revision, tables, previous=None):
    files = {name + ".csv": text.encode() for name, text in tables.items()}
    prior = {k: previous[k] for k in ("revision", "sha256")} if previous else None
    manifest = dict(format="audit-source-1", project="Plant", supplier="Team", discipline="Power",
                    stage="Design", scope=scope, generation="1", mode="full", revision=revision,
                    previous=prior, fullBase=None, rowTables=[dict(id=name, keys=["site", "tag"])
                    for name in tables], files=[dict(id=name[:-4], path=name, bytes=len(data),
                    sha256=sha256(data).hexdigest(), action="add") for name, data in files.items()])
    raw = json.dumps(manifest, ensure_ascii=False).encode()
    return registry.register(raw, lambda name: BytesIO(files[name]))


def test_different_streams_must_not_become_one_replacement(tmp_path):
    registry = SourceRegistry(tmp_path / "data.sqlite")
    for scope in ("North", "South"):
        register(registry, scope, "1", {"equipment": f"site,tag,serial\nA,M-102,{scope}\n"})
    with pytest.raises(ValueError, match="STREAM_MISMATCH"):
        build_equipment_registry(registry, [1, 2])
    for delivery, scope in enumerate(("North", "South"), 1):
        result = build_equipment_registry(registry, [delivery])
        assert result["stream"]["scope"] == result["positions"][0]["current"]["serial"]["raw"] == scope


def test_only_equipment_absence_changes_equipment_history(tmp_path):
    registry = SourceRegistry(tmp_path / "data.sqlite")
    equipment = "site,tag,serial\nA,M-102,0001\nB,M-102,0002\n"
    first = register(registry, "Power", "1", {"equipment": equipment, "loads": "site,tag\nA,M-102\n"})
    register(registry, "Power", "2", {"equipment": equipment, "loads": "site,tag\n"}, first)
    result = build_equipment_registry(registry, [1, 2])
    assert result["absences"] == result["events"] == []
    assert {row["originalRevision"] for row in result["documents"]} == {"1", "2"}


def test_same_tag_two_sites_replacement_and_removed_column_survive_reopen(tmp_path):
    db = tmp_path / "data.sqlite"
    registry = SourceRegistry(db)
    serial = "00" + "д" * 240 + "-1"
    first_data = f"site,tag,serial,power\nA,M-102,{serial},0\nB,M-102,0002,55\n"
    first = register(registry, "Power", "1", {"equipment": first_data})
    second = {"equipment": "site,tag,serial\nB,M-102,0002\nA,M-102,0003\n"}
    register(registry, "Power", "2", second, first)
    assert register(registry, "Power", "2", second, first)["repeated"]
    reopened = SourceRegistry(db)
    assert reopened.original(1, "equipment")[1] == first_data.encode()
    before = build_equipment_registry(reopened, [1])
    after = build_equipment_registry(reopened, [2, 1])
    assert len({row["id"] for row in before["positions"]}) == 2
    assert [row["id"] for row in before["positions"]] == [row["id"] for row in after["positions"]]
    change, = [e for e in after["events"] if e["type"] == "value_changed"]
    assert (change["key"], change["before"]["raw"], change["after"]["raw"]) == (["A", "M-102"], serial, "0003")
    missing = {e["key"][0]: e["before"]["raw"] for e in after["events"] if e["type"] == "field_removed"}
    assert missing == {"A": "0", "B": "55"}
    assert build_equipment_registry(reopened, [1]) == before


@pytest.mark.parametrize("collection", ["classes", "properties"])
def test_dictionary_code_must_be_unique_within_its_own_namespace(collection):
    model = dict(schema=SCHEMA, notPublished=True,
                 classes=[dict(name=n, code=c, status="test") for n, c in [("A", "01"), ("B", "1")]],
                 properties=[dict(name=n, code=c, datatype="text") for n, c in [("C", "01"), ("D", "1")]],
                 hierarchyPaths={"A": ["A"], "B": ["B"]})
    validate_model(model)
    model[collection][1]["code"] = "01"
    with pytest.raises(StandardModelError, match="DUPLICATE_.*_CODE"):
        validate_model(model)


def test_chained_replacements_keep_the_actual_successor():
    model = {"classes": [{"name": "motor"}]}
    graph = dict(schema=GRAPH_SCHEMA, hierarchy=[dict(id="A", name="A", kind="site")],
                 positions=[dict(id="M", name="M-102", className="motor", hierarchyId="A", state="present")],
                 instances=[dict(id=n, serial=n, positionId="M", status="retired" if s else "active",
                                 supersededBy=s) for n, s in [("01","02"), ("02","03"), ("03",None)]],
                 identityDecisions=[dict(id=a, kind="replacement", actor="Test", basis="Change", targetId="M",
                                         oldInstanceId=a, newInstanceId=b) for a, b in [("01","02"), ("02","03")]])
    before = deepcopy(graph)
    assert validate_registry_graph(graph, model)["identityDecisions"] == 2
    assert graph == before
    graph["identityDecisions"][0]["newInstanceId"] = "03"
    with pytest.raises(RegistryGraphError, match="REPLACEMENT_SUCCESSOR"):
        validate_registry_graph(graph, model)


def test_missing_references_and_colliding_row_identifiers_do_not_pass():
    rules = dict(revision="1", class_rules=[dict(kind="motor", field="power")],
                 cross_checks=[dict(left="loads.motor", right="equipment.tag", kind="motor",
                                    compare=["power","unit"], relation="exact_numeric_and_unit")])
    motor = dict(entity_id="001", kind="motor", power="0", unit="kW")
    load = dict(row_id="002", power="0", unit="kW")
    check = evaluate_standard(rules, [motor], [load])["outcomes"]["002"]["checks"][0]
    assert check["outcome"] == "fail" and check["code"] == "REFERENCE_NOT_FOUND"
    for rows in ([load, load], [load | {"row_id": "001"}]):
        with pytest.raises(StandardRuleError, match="duplicate"):
            evaluate_standard(rules, [motor], rows)
