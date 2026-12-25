"""EW-02 E02 Standard→Audit: E03 rejection, derived E02 training candidate and receipt."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT.parent / "Contracts" / "src"
if str(CONTRACTS) not in sys.path:
    sys.path.insert(0, str(CONTRACTS))
from edwall_contracts.package import inspect_package, verify_closure  # noqa: E402
from tectum.contracts.validation import ContractError  # noqa: E402

SOURCE = (ROOT.parent / "Standard" / ".local" / "codex" / "qa"
          / "AU8-STD-2-L03-fixture-5b7fb28e10b041da" / "package")
OUT = ROOT / ".local" / "checks" / "ew02-e02-training"
SOURCE_SHA = "623ca932685b08f72db48f6f98346aa2ebe53541c7f31e1a76ab275a1a2b0ff2"
CANDIDATE_SHA = "a87af484dd718eca06ab660f996fc34b7a7712e7846bca41ec3e7cac765a2731"
MODEL_SHA = "4c78e70ca6867d6cfba7f8f9d4c8376ee4017ff3b6162be10a66dbf716a7985b"
RECEIPT_SHA = "9000de37147807c9546bc7ea0d302a259a5bf48e06f9d09210e50fbef3b54a3c"


def load(path):
    raw = (path / "manifest.json").read_bytes()
    files = {p.relative_to(path / "files").as_posix(): p.read_bytes()
             for p in (path / "files").rglob("*") if p.is_file()}
    return json.loads(raw), raw, files


def test_source_e03_package_is_rejected_for_e02_and_derived_e02_passes():
    manifest, raw, files = load(SOURCE)
    assert manifest["purpose"] == "E03"
    with pytest.raises(ContractError) as info:
        inspect_package(raw, files, project_id="PS-01", purpose="E02", training=True)
    assert info.value.code == "PROFILE_MISMATCH" and info.value.locator == "manifest.purpose"
    assert inspect_package(raw, files, project_id="PS-01", purpose="E03", training=True).manifest_sha256 == SOURCE_SHA

    candidate, candidate_raw, candidate_files = load(OUT / "package")
    assert candidate["purpose"] == "E02" and candidate["packageId"] == "STD-2-L03-fixture-E02"
    assert candidate["inputs"][0]["manifestSha256"] == SOURCE_SHA
    packet = inspect_package(candidate_raw, candidate_files, project_id="PS-01",
                             purpose="E02", training=True)
    assert packet.manifest_sha256 == CANDIDATE_SHA and packet.kind == "standard"
    assert candidate_files["data/payload.json"] == files["data/payload.json"]
    assert candidate_files["data/native.xlsx"] == files["data/native.xlsx"]
    assert candidate_files["data/e02-model.json"]


def test_e02_data_model_has_classes_attributes_requirements_relations_units_and_sources():
    model = json.loads((OUT / "package" / "files" / "data" / "e02-model.json").read_bytes())
    assert model["schema"] == "ew02-e02-data-model-0.1.0-training"
    assert model["counts"] == {"Classes": 5, "Attributes": 5, "Requirements": 9, "Relations": 1,
                              "Units": 1, "Sources": 3, "Stages": 4, "Disciplines": 3,
                              "Lists": 1, "ListValues": 1, "ClassRules": 3, "Rules": 1}
    assert model["types"] == {"text": 4, "decimal": 1}
    assert model["requiredStates"] == {"required": 7, "optional": 1, "undetermined": 1}
    assert any(row["relation"] == "installed" for row in model["tables"]["Relations"])
    assert any(row["symbol"] == "м³/ч" for row in model["tables"]["Units"])
    assert len(model["ranges"]) >= 1
    assert model["cardinality"]["available"] is False
    assert "no cardinality/multiplicity column" in model["cardinality"]["note"]
    assert model["sourceStandard"]["manifestSha256"] == SOURCE_SHA


def test_e02_closure_uses_source_standard_and_receipt_has_audit_identity():
    source_manifest, source_raw, source_files = load(SOURCE)
    source = inspect_package(source_raw, source_files, project_id="PS-01", purpose="E03", training=True)
    manifest, raw, files = load(OUT / "package")
    candidate = inspect_package(raw, files, project_id="PS-01", purpose="E02", training=True)
    lookup = {source.identity: source, candidate.identity: candidate}
    chain = verify_closure(candidate, lambda pin: lookup.get(pin.identity), training=True)
    assert [x.manifest_sha256 for x in chain] == [SOURCE_SHA, CANDIDATE_SHA]
    assert chain[-1].purpose == "E02"

    receipt_bytes = (OUT / "receipt.json").read_bytes()
    assert __import__("hashlib").sha256(receipt_bytes).hexdigest() == RECEIPT_SHA
    receipt = json.loads(receipt_bytes)
    assert receipt["recipient"] == "Audit" and receipt["recipientId"] == "EDWall-Audit"
    assert receipt["purpose"] == "E02" and receipt["result"] == "accepted"
    assert receipt["acceptance"] == "training-structural" and receipt["training"] is True
    assert receipt["manifestSha256"] == CANDIDATE_SHA
    assert receipt["dataModelSha256"] == MODEL_SHA
    assert receipt["sourceStandard"]["manifestSha256"] == SOURCE_SHA
    assert receipt["boundary"]["productAcceptance"] is False


def test_e02_validation_evidence_records_rejection_and_does_not_change_source():
    validation = json.loads((OUT / "validation.json").read_bytes())
    assert validation["sourceUnderE02"]["result"] == "rejected"
    assert validation["sourceUnderE02"]["code"] == "PROFILE_MISMATCH"
    assert validation["sourceUnderE03"]["result"] == "PASS"
    assert validation["candidate"]["inspectPackage"] == "PASS"
    assert validation["candidate"]["verifyClosure"] == "PASS"
    assert validation["changedSourceBytes"] is False
    assert SOURCE_SHA == __import__("hashlib").sha256((SOURCE / "manifest.json").read_bytes()).hexdigest()
