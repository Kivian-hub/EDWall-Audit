"""AU-8 Audit receiver and E14→E10 snapshot tests for incoming E10/E14/E15."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

from tectum.audit import InboundConflict, validate_e14_snapshot

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT.parent / "Contracts" / "src"
if str(CONTRACTS) not in sys.path:
    sys.path.insert(0, str(CONTRACTS))
from edwall_contracts.package import inspect_package, verify_closure  # noqa: E402

WIRE = ROOT / ".local" / "checks" / "au8-wire"
ACCEPT = ROOT / ".local" / "checks" / "au8-audit-acceptance"
NAMES = {"E10": "AU8-E10-01", "E14": "AU8-E14-01", "E15": "AU8-E15-01"}
MANIFESTS = {"E10": "9d3a2ec04cad1b35b25e2ecff6c620f7ba8e3746466602768e6afbccfb937563",
             "E14": "8f896874af9d94f3abb6690f03b21b584e85b1f0b4e612948f37535d851cebf0",
             "E15": "a40993a0ae3458c88328670aa4d2d68942d3ab993641ec716aa6eec67c8ef3b7"}
RECEIPTS = {"E10": "9248f96efa484221d2ca8678e8afe378ab1a3ac655008ac5be8f17f341c12d57",
            "E14": "cc0ad645badd050f6dfa3bd5db4d352ebaa5284731b9a4fc62f1687bda27b2d5",
            "E15": "7efb76327c6920114c6b29703efa0490ea07e3243b7eba7db9709cf94c22f105"}


def wire_package(name):
    base = WIRE / name
    raw = (base / "manifest.json").read_bytes()
    files = {p.relative_to(base / "files").as_posix(): p.read_bytes()
             for p in (base / "files").rglob("*") if p.is_file()}
    return raw, files, json.loads(files["data/payload.json"])


def test_audit_receipts_accept_current_e10_e14_e15_with_recipient_audit():
    summary = json.loads((ACCEPT / "acceptance.json").read_bytes())
    assert set(summary["receipts"]) == {"E10", "E14", "E15"}
    for purpose, name in NAMES.items():
        receipt_bytes = (ACCEPT / (name + ".receipt.json")).read_bytes()
        receipt = json.loads(receipt_bytes)
        assert sha256(receipt_bytes).hexdigest() == RECEIPTS[purpose]
        assert sha256(receipt_bytes).hexdigest() == summary["receipts"][purpose]["receiptSha256"]
        assert receipt["recipient"] == "Audit" and receipt["recipientId"] == "EDWall-Audit"
        assert receipt["purpose"] == purpose and receipt["packageId"] == name
        assert receipt["manifestSha256"] == MANIFESTS[purpose]
        assert receipt["result"] == "accepted" and receipt["acceptance"] == "training-structural"
        assert receipt["training"] is True and receipt["synthetic"] is True
        assert receipt["boundary"]["productAcceptance"] is False
        assert receipt["boundary"]["profileState"] == "draft"
        assert receipt["contracts"] == {"inspectPackage": "PASS", "verifyClosure": "PASS",
                                        "checkProjection": "not-applicable"}


def test_audit_receiver_acceptance_reruns_inspect_and_closure():
    packets = {}
    payloads = {}
    for purpose, name in NAMES.items():
        raw, files, payload = wire_package(name)
        payloads[purpose] = payload
        assert sha256(raw).hexdigest() == MANIFESTS[purpose]
        packets[purpose] = inspect_package(raw, files, project_id="PS-01", purpose=purpose,
                                           training=True)

    def lookup(pin):
        return next((p for p in packets.values() if p.reference == pin), None)

    for purpose, packet in packets.items():
        chain = verify_closure(packet, lookup, training=True)
        assert chain[-1].package_id == NAMES[purpose]
        assert chain[-1].manifest_sha256 == MANIFESTS[purpose]
    check = validate_e14_snapshot(payloads["E10"], payloads["E14"],
                                   e10_manifest_sha256=MANIFESTS["E10"])
    assert check["passed"] is True and check["modelRevision"] == "M-1"
    assert check["linkedElementIds"] == ["G-01"] and check["elementCount"] == 2


def test_e14_snapshot_must_match_e10_manifest_model_revision_and_elements():
    e10 = wire_package("AU8-E10-01")[2]
    e14 = wire_package("AU8-E14-01")[2]
    validate_e14_snapshot(e10, e14, e10_manifest_sha256=MANIFESTS["E10"])
    bad = deepcopy(e14)
    bad["snapshot"]["snapshotSha256"] = "0" * 64
    with pytest.raises(InboundConflict, match="SNAPSHOT_SHA_MISMATCH"):
        validate_e14_snapshot(e10, bad, e10_manifest_sha256=MANIFESTS["E10"])
    bad = deepcopy(e14)
    bad["snapshot"]["modelRevision"] = "M-2"
    with pytest.raises(InboundConflict, match="SNAPSHOT_MODEL_REVISION_MISMATCH"):
        validate_e14_snapshot(e10, bad, e10_manifest_sha256=MANIFESTS["E10"])
    bad = deepcopy(e14)
    bad["links"][0]["elementId"] = "G-404"
    with pytest.raises(InboundConflict, match="SNAPSHOT_ELEMENT_UNKNOWN"):
        validate_e14_snapshot(e10, bad, e10_manifest_sha256=MANIFESTS["E10"])
    bad_e10 = deepcopy(e10)
    bad_e10["snapshot"]["elementCount"] = 3
    with pytest.raises(InboundConflict, match="SNAPSHOT_ELEMENT_COUNT_MISMATCH"):
        validate_e14_snapshot(bad_e10, e14, e10_manifest_sha256=MANIFESTS["E10"])
