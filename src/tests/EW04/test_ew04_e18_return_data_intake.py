"""EW-04 Audit intake checks for Contracts training-return-data (E18 analogue)."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT.parent / "Contracts" / "src"
if str(CONTRACTS) not in sys.path:
    sys.path.insert(0, str(CONTRACTS))
from edwall_contracts.package import inspect_package  # noqa: E402
from tectum.audit import ReturnDataConflict, ReturnDataIntake, validate_return_data_payload  # noqa: E402

FIXTURE = ROOT.parent / "Contracts" / "fixtures" / "ew04-training-contracts-0.1.0" / "return-data"


def fixture_return():
    raw = (FIXTURE / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    files = {entry["path"]: (FIXTURE / "files" / entry["path"]).read_bytes() for entry in manifest["files"]}
    packet = inspect_package(raw, files, project_id="EW04-TRAINING", purpose="training-return-data", training=True)
    payload = json.loads(files["data/payload.json"])
    return packet, payload, raw, files


def test_accept_return_data_once_and_exact_duplicate_does_not_recount():
    packet, payload, _, _ = fixture_return()
    intake = ReturnDataIntake()
    first = intake.accept(packet, payload)
    assert first["accepted"] is True and first["duplicate"] is False
    receipt = first["receipt"]
    assert receipt["kind"] == "return-data" and receipt["purpose"] == "training-return-data"
    assert receipt["manifestSha256"] == packet.manifest_sha256 == sha256((FIXTURE / "manifest.json").read_bytes()).hexdigest()
    assert receipt["payloadCanonicalSha256"] == sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert receipt["subject"] == {"kind": "attribute", "objectId": "EW04-TRAINING-OBJECT-01", "propertyId": "power"}
    assert receipt["status"] == "open" and receipt["trainingOnly"] is True
    assert intake.counts() == {"return-data": 1}
    before = intake.snapshot()
    again = intake.accept(packet, deepcopy(payload))
    assert again["accepted"] is False and again["duplicate"] is True and again["receipt"] == receipt
    assert intake.snapshot() == before and intake.counts() == {"return-data": 1}


def test_return_data_conflict_is_rejected_without_mutating_intake():
    packet, payload, _, _ = fixture_return()
    intake = ReturnDataIntake()
    intake.accept(packet, payload)
    before = intake.snapshot()
    changed = deepcopy(payload)
    changed["reason"] = "A conflicting reason for the same return identity"
    with pytest.raises(ReturnDataConflict, match="RETURN_DATA_IDENTITY_CONFLICT"):
        intake.accept(packet, changed)
    assert intake.snapshot() == before


def test_return_data_rejects_wrong_kind_purpose_and_bad_payload():
    packet, payload, _, _ = fixture_return()
    intake = ReturnDataIntake()
    with pytest.raises(ReturnDataConflict, match="RETURN_DATA_KIND_REQUIRED"):
        intake.accept(type("NotReturnData", (), {"kind": "validated", "purpose": "training-return-data",
                                                   "synthetic": True, "partial": False})(), payload)
    with pytest.raises(ReturnDataConflict, match="TRAINING_RETURN_DATA_PURPOSE_REQUIRED"):
        intake.accept(type("WrongPurpose", (), {"kind": "return-data", "purpose": "E16",
                                                 "synthetic": True, "partial": False})(), payload)
    broken = deepcopy(payload)
    broken["subject"] = {"kind": "attribute", "objectId": "EW04-TRAINING-OBJECT-01", "propertyId": "power", "extra": 1}
    with pytest.raises(ReturnDataConflict, match="RETURN_SUBJECT_INVALID"):
        validate_return_data_payload(broken)
    broken = deepcopy(payload)
    broken["evidence"] = []
    with pytest.raises(ReturnDataConflict, match="RETURN_EVIDENCE_REQUIRED"):
        validate_return_data_payload(broken)
    assert intake.counts() == {"return-data": 0}
