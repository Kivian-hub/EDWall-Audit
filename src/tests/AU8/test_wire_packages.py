"""AU-8 wire-envelope tests against Contracts 0.1.1 validators (read-only)."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

# Import Audit first (tests run against Audit/src); then add Contracts for its validators.
from tectum.audit import projection_digest  # noqa: F401

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT.parent / "Contracts" / "src"
if str(CONTRACTS) not in sys.path:
    sys.path.insert(0, str(CONTRACTS))
from edwall_contracts.package import inspect_package, verify_closure  # noqa: E402
from edwall_contracts.projection import check_projection  # noqa: E402

WIRE = ROOT / ".local" / "checks" / "au8-wire"
STANDARD = (ROOT.parent / "Standard" / ".local" / "codex" / "qa"
            / "AU8-STD-2-L03-fixture-5b7fb28e10b041da" / "package")
STANDARD_SHA = "623ca932685b08f72db48f6f98346aa2ebe53541c7f31e1a76ab275a1a2b0ff2"
PURPOSES = {"AU8-E10-01": "E10", "AU8-E11-01": "E11", "AU8-E12-01": "E12",
            "AU8-E13-01": "E13", "AU8-E14-01": "E14", "AU8-E15-01": "E15",
            "AU8-E16-01": "E16", "AU8-E22-01": "E22", "AU8-E26-01": "E26"}
ENVELOPE_FIELDS = {"schemaVersion", "payloadVersion", "kind", "producer", "profileVersion",
                   "purpose", "projectId", "packageId", "revision", "createdAt", "scope",
                   "inputs", "files", "completeness", "limitations", "synthetic"}


def load(name):
    base = WIRE / name
    raw = (base / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    files = {p.relative_to(base / "files").as_posix(): p.read_bytes()
             for p in (base / "files").rglob("*") if p.is_file()}
    return manifest, raw, files


def load_standard():
    base = STANDARD
    raw = (base / "manifest.json").read_bytes()
    files = {p.relative_to(base / "files").as_posix(): p.read_bytes()
             for p in (base / "files").rglob("*") if p.is_file()}
    packet = inspect_package(raw, files, project_id="PS-01", purpose="E03", training=True)
    assert packet.manifest_sha256 == STANDARD_SHA
    return packet


@pytest.mark.parametrize("name,purpose", sorted(PURPOSES.items()))
def test_each_au8_package_passes_contract_inspect_package(name, purpose):
    manifest, raw, files = load(name)
    assert set(manifest) == ENVELOPE_FIELDS
    assert manifest["schemaVersion"] == "0.1.0" and manifest["payloadVersion"] == "0.1.0"
    assert manifest["projectId"] == "PS-01" and manifest["synthetic"] is True
    checked = inspect_package(raw, files, project_id="PS-01", purpose=purpose, training=True)
    assert checked.purpose == purpose and checked.kind == manifest["kind"]
    assert checked.manifest_sha256 == sha256(raw).hexdigest()


@pytest.mark.parametrize("purpose", ["E12", "E16"])
def test_validated_packages_use_real_standard_pin_and_pass_check_projection(purpose):
    name = "AU8-" + purpose + "-01"
    manifest, raw, files = load(name)
    assert {"standard", "observations"} <= {item["kind"] for item in manifest["inputs"]}
    assert manifest["inputs"][0]["manifestSha256"] == STANDARD_SHA
    assert manifest["inputs"][1]["kind"] == "observations"
    e11_hash = sha256((WIRE / "AU8-E11-01" / "manifest.json").read_bytes()).hexdigest()
    assert manifest["inputs"][1]["manifestSha256"] == e11_hash
    data = json.loads(files["data/payload.json"])
    inherited = ("projectId", "packageId", "revision", "kind", "producer", "profileVersion",
                 "purpose", "createdAt", "scope", "inputs", "limitations")
    check_projection((json.dumps({**{k: manifest[k] for k in inherited}, **data},
                                 ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
                     purpose=purpose, project_id="PS-01")
    assert set(data) == {"values", "links"}
    if purpose == "E16":
        assert all(row["status"] == "agreed" for row in data["values"] + data["links"])
        assert all(row["objectId"] != "pos-p101" for row in data["values"])


def test_evidence_file_sha256_is_real_e11_payload_not_placeholder():
    e11_raw = (WIRE / "AU8-E11-01" / "files" / "data" / "payload.json").read_bytes()
    e11_payload = json.loads(e11_raw)
    actual = sha256(e11_raw).hexdigest()
    assert actual != "a" * 64
    for name in ("AU8-E12-01", "AU8-E16-01"):
        data = json.loads(load(name)[2]["data/payload.json"])
        for row in data["values"] + data["links"]:
            ev = row["evidence"]
            assert ev["fileSha256"] == actual
            assert ev["inputId"] == "AU8-E11-01"
            assert ev["locator"].startswith("data/payload.json#/observations/")
            index = int(ev["locator"].rsplit("/", 1)[1])
            assert index < len(e11_payload["observations"])
    assert all("a" * 64 not in (WIRE / name / "files" / "data" / "payload.json").read_text()
               for name in ("AU8-E12-01", "AU8-E16-01"))




def test_e11_evidence_uses_real_source_fixture_sha_and_json_pointers():
    source = ROOT / "verification" / "fixtures" / "au8-wire" / "e11-source-evidence.json"
    source_sha = sha256(source.read_bytes()).hexdigest()
    assert source_sha == "95520141fc0107038dafddf34615d8900b6188497edc50ac8716a774012bfc50"
    data = json.loads(load("AU8-E11-01")[2]["data/payload.json"])
    assert len(data["observations"]) == 8
    assert all(row["evidence"]["fileSha256"] == source_sha for row in data["observations"])
    assert [row["evidence"]["locator"] for row in data["observations"]] == [
        "e11-source-evidence.json#/records/" + str(i) for i in range(8)]
    assert "a" * 64 not in json.dumps(data)


def test_verify_closure_passes_all_roots_with_real_standard_parent():
    standard = load_standard()
    packets = {standard.identity: standard}
    for name, purpose in PURPOSES.items():
        _manifest, raw, files = load(name)
        packets[( "PS-01", name, "R1")] = inspect_package(raw, files, project_id="PS-01",
                                                           purpose=purpose, training=True)
    def lookup(pin):
        return packets.get(pin.identity)
    for name in ("AU8-E12-01", "AU8-E13-01", "AU8-E16-01", "AU8-E22-01", "AU8-E26-01"):
        chain = verify_closure(packets[("PS-01", name, "R1")], lookup, training=True)
        assert any(item.kind == "standard" and item.manifest_sha256 == STANDARD_SHA for item in chain)
        assert chain[-1].package_id == name


def test_payload_shapes_match_contract_required_fields():
    payloads = {name: json.loads(load(name)[2]["data/payload.json"]) for name in PURPOSES}
    assert set(payloads["AU8-E11-01"]) == {"sourceRevisions", "observations"}
    assert payloads["AU8-E11-01"]["sourceRevisions"]
    assert set(payloads["AU8-E13-01"]) == {"ruleRevision", "coverage", "findings"}
    assert set(payloads["AU8-E10-01"]) == {"modelRevision", "snapshot", "objects"}
    assert set(payloads["AU8-E14-01"]) == {"snapshot", "links"}
    assert set(payloads["AU8-E15-01"]) == {"subjectId", "actorId", "reason", "status"}
    assert set(payloads["AU8-E22-01"]) == {"subjectId", "actorId", "reason", "changes"}
    assert payloads["AU8-E22-01"]["changes"]
    assert set(payloads["AU8-E26-01"]) == {"sourceRevisions", "rules", "profiles",
                                            "resultHashes", "limitations", "agreedFacts"}


def test_e26_profile_011_is_draft_hub_data_inventory_and_package_is_valid():
    profiles = json.loads((CONTRACTS / "edwall_contracts" / "profiles-0.1.1.json").read_bytes())
    matches = [item for item in profiles["profiles"] if item.get("purpose") == "E26"]
    assert len(matches) == 1
    assert matches[0] == {"kind": "data-inventory", "producer": "edwall-audit",
                          "profileVersion": "0.1.0", "purpose": "E26",
                          "recipient": "Hub", "description": "Data and checks inventory for the Hub",
                          "state": "draft"}
    manifest, _raw, files = load("AU8-E26-01")
    assert manifest["kind"] == "data-inventory" and manifest["inputs"]
    data = json.loads(files["data/payload.json"])
    assert all(isinstance(data[name], list) for name in data)
    assert data["limitations"]
    assert any(item["kind"] == "standard" and item["manifestSha256"] == STANDARD_SHA
               for item in data["rules"])
    assert any(item["kind"] == "value" for item in data["agreedFacts"])
    assert any(item["kind"] == "link" for item in data["agreedFacts"])
    e16 = json.loads(load("AU8-E16-01")[2]["data/payload.json"])
    assert len(data["agreedFacts"]) == len(e16["values"]) + len(e16["links"])
