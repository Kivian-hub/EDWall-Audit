"""EW04. Rebuild immutable revisions from synthetic E11 observations."""
import json

from tectum.audit._wire.projection import check_projection
import pytest

from tectum.audit.projection import build_local_projection, to_contracts_payload, ProjectionError
from tectum.audit._wire.validation import ContractError
from .wire import FIXTURE, PROJECT, closure, digest, e04, raw, wire

CASE = json.loads((FIXTURE / "projection.json").read_bytes())


def build(revision):
    std = e04()
    parents = [std]
    if revision == "R4":
        parents.append(wire("E11", "R3", CASE["sources"]["R3"], [std]))
    report = wire("E11", revision, CASE["sources"][revision], parents)
    observations = report.payload["observations"]
    candidates = [
        row | {"evidence": {"inputId": report.pin["packageId"], "inputRevision": revision,
                            "locator": f"data/payload.json#/observations/{i}",
                            "fileSha256": digest(report.files["data/payload.json"])}}
        for i, row in enumerate(observations)
    ]
    local = build_local_projection(candidates, purpose="E16")
    projection = wire("E16", revision, to_contracts_payload(local), [std, report])
    return projection, report, parents, candidates


@pytest.mark.parametrize("revision", ["R2", "R3", "R4"])
def test_reproduced_revisions_have_distinct_pins_and_complete_closure(revision):
    packet, report, parents, _ = build(revision)
    assert CASE["synthetic"] is True
    assert CASE["expected"][revision] == dict(
        pin=packet.pin, payloadSha256=digest(packet.files["data/payload.json"]))
    manifest = json.loads(packet.manifest)
    inherited = {k: manifest[k] for k in (
        "projectId", "packageId", "revision", "kind", "producer", "profileVersion", "purpose",
        "createdAt", "scope", "inputs", "limitations")}
    check_projection(raw(inherited | packet.payload), purpose="E16", project_id=PROJECT)
    chain = closure(packet.inspect("E16"), report.inspect("E11"), parents[0].inspect("E04"),
                    *(p.inspect("E11") for p in parents[1:]))
    expected = [("E04", "R1")]
    if revision == "R4":
        expected.append(("E11", "R3"))
    assert [(p.purpose, p.revision) for p in chain] == expected + [("E11", revision), ("E16", revision)]


def test_r4_includes_only_confirmed_p101_power_and_existing_link():
    packet, report, _, rows = build("R4")
    assert report.payload["observations"][:4] == CASE["sources"]["R3"]["observations"]
    assert len(rows) == 5 and rows[0]["status"] == "observed"
    assert packet.payload == {"values": [rows[4]], "links": [rows[3]]}
    assert rows[4]["objectId"] == "pos-p101" and rows[4]["propertyId"] == "power"
    assert (rows[4]["raw"], rows[4]["value"], rows[4]["unit"]) == ("90", "90", "kW")
    assert rows[4]["status"] == "agreed" and rows[4]["decisionId"] == "training-p101-power-review"
    assert rows[3]["decisionId"] == "DEC-102"
    for i in (3, 4):
        assert rows[i]["evidence"]["locator"] == f"data/payload.json#/observations/{i}"
    assert not build("R3")[0].payload["values"]


def test_disputed_p102_and_changed_parent_cannot_be_published():
    packet, report, parents, rows = build("R4")
    with pytest.raises(ProjectionError, match="DISPUTED_FIELD_AGREED"):
        build_local_projection(rows + [rows[1] | dict(status="agreed", decisionId="invalid")], purpose="E16")
    with pytest.raises(ContractError, match="REVISION_UNAVAILABLE"):
        closure(packet.inspect("E16"), report.inspect("E11"), parents[0].inspect("E04"))
    changed = wire("E11", "R3", CASE["sources"]["R2"], [parents[0]])
    with pytest.raises(ContractError, match="DIGEST_MISMATCH"):
        closure(packet.inspect("E16"), report.inspect("E11"), parents[0].inspect("E04"), changed.inspect("E11"))
