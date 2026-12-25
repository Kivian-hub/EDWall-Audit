"""EW-02 R3-addressed E02 acceptance tests (Audit training-structural)."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT.parent / "Contracts" / "src"
if str(CONTRACTS) not in sys.path:
    sys.path.insert(0, str(CONTRACTS))
from edwall_contracts.package import inspect_package, verify_closure  # noqa: E402

BASE = (ROOT.parent / "Standard" / ".local" / "codex" / "qa"
        / "EW02-R3-E02-E04-wire-f4137346f5ac407a" / "r3-wire")
OUT = ROOT / ".local" / "checks" / "ew02-r3-e02-acceptance"
PROJECT = "b688fbe17b9c4e72a9d3b7cdbda1f88c"
MANIFEST_SHA = "4ca1f70c62d781090149bc8550d814ac93ed3cc7633c182e20e00ddeddab7f74"
PARENT_SHA = "696ce0bf8d6930f511606fbaa144e685c3d985475bdefed1045464578be58d0b"
REQ_ID = "7f5b90618b094c7095da77eebb40e23e/030078017ea7488d9de7403515bfce64/8f8e26c937084fd0ab35370c4c1a245d"


def package(path):
    raw = (path / "manifest.json").read_bytes()
    files = {p.relative_to(path / "files").as_posix(): p.read_bytes()
             for p in (path / "files").rglob("*") if p.is_file()}
    return json.loads(raw), raw, files


def test_r3_e02_wire_inspects_and_closes_to_r3_parent():
    manifest, raw, files = package(BASE / "E02")
    assert sha256(raw).hexdigest() == MANIFEST_SHA
    assert manifest["projectId"] == PROJECT and manifest["purpose"] == "E02"
    assert manifest["packageId"] == "STD-2-L03-fixture-E02" and manifest["revision"] == "R3"
    assert manifest["inputs"][0]["manifestSha256"] == PARENT_SHA
    packet = inspect_package(raw, files, project_id=PROJECT, purpose="E02", training=True)
    parent_manifest, parent_raw, parent_files = package(BASE / "E03")
    assert sha256(parent_raw).hexdigest() == PARENT_SHA and parent_manifest["purpose"] == "E03"
    parent = inspect_package(parent_raw, parent_files, project_id=PROJECT, purpose="E03", training=True)
    chain = verify_closure(packet, lambda pin: {packet.identity: packet, parent.identity: parent}.get(pin.identity), training=True)
    assert [x.manifest_sha256 for x in chain] == [PARENT_SHA, MANIFEST_SHA]


def test_r3_model_has_all_tables_and_optional_document_requirement():
    model = json.loads((OUT / "e02-model-r3.json").read_bytes())
    assert model["schema"] == "ew02-e02-data-model-r3-1"
    assert len(model["counts"]) == 23 and sum(model["counts"].values()) == 259
    assert model["counts"]["DocumentRequirements"] == 1
    row = model["tables"]["DocumentRequirements"][0]
    assert row["id"] == REQ_ID and row["state"] == "optional"
    assert "passport optional at supply" in row["condition"]
    recheck = model["documentRequirementsRecheck"]
    assert recheck["priorState"] == "required" and recheck["state"] == "optional"
    assert model["sourceStandard"]["nativeSha256"] == "e035149e0686a3791f1ea3b66448a687864ab5d5bc66313e0e6b243ae482a9db"
    assert model["sourceStandard"]["publicationSha256"].startswith("d703f72a")


def test_new_r3_e02_receipt_replaces_old_r1_as_current_acceptance():
    receipt_bytes = (OUT / "receipt.json").read_bytes()
    assert sha256(receipt_bytes).hexdigest() == "b84dfd10904b0b8e5d6810fe8dd2884dd06a034615900402b4bd8b980257646d"
    receipt = json.loads(receipt_bytes)
    assert receipt["receiptId"] == "audit-wire-e02-4ca1f70c62d78109"
    assert receipt["recipient"] == "Audit" and receipt["purpose"] == "E02" and receipt["revision"] == "R3"
    assert receipt["projectId"] == PROJECT and receipt["manifestSha256"] == MANIFEST_SHA
    assert receipt["payloadSha256"] == "3b1a6659ad174139c3564b0b826613ef4766796b0da46aef97a4f19134b630ca"
    assert receipt["nativeSha256"] == "e035149e0686a3791f1ea3b66448a687864ab5d5bc66313e0e6b243ae482a9db"
    assert receipt["publicationSha256"].startswith("d703f72a")
    assert receipt["result"] == "accepted" and receipt["acceptance"] == "training-structural"
    assert receipt["closure"] == "complete" and len(receipt["closureChain"]) == 2
    assert receipt["dataModel"]["containsDocumentRequirements"] is True
    assert receipt["boundary"]["productAcceptance"] is False and receipt["boundary"]["publication"] is False
    assert receipt["recheckAcknowledged"]["responseId"] == "audit-recheck-r3-0847bae98fe145a7"
    assert receipt["supersedesToPrior"]["oldReceiptId"] == "audit-wire-e02-a87af484dd718eca"
    validation = json.loads((OUT / "validation.json").read_bytes())
    assert validation["receiptSha256"] == sha256(receipt_bytes).hexdigest()
    assert validation["documentRequirement"]["state"] == "optional"
