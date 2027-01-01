"""EW02 rehearsal with the complete typed native payload and independent pins."""
from copy import deepcopy
import json

from tectum.audit._wire.standard import inspect_standard
import pytest

from tectum.audit.e02_intake import ingest_e02_standard
from tectum.audit._wire.validation import ContractError
from .wire import ADDRESS, FIXTURE, PROJECT, Wire, closure, digest, raw, wire

CASE = json.loads((FIXTURE / "passport.json").read_bytes())
PINS = CASE["pins"]


def standard(revision):
    csv = revision == "R1"
    path = ADDRESS / "E04/data/native.zip" if csv else FIXTURE / f"{revision}.xlsx"
    blob = path.read_bytes()
    fmt = "csv" if csv else "xlsx"
    model = inspect_standard(blob, fmt, expected_version="1.1.0", expected_project=PROJECT)
    assert model.revision == revision
    pins = PINS[revision]
    assert (model.file_sha256, model.logical_sha256, model.publication_sha256) == (
        pins["native"], pins["logical"], pins["publication"])
    payload = {"nativeVersion": "1.1.0", "format": fmt, "publicationSha256": model.publication_sha256,
               "rules": [], "unsupportedRules": ["training-rule"]}
    files = {"data/native" + path.suffix: blob}
    parent = wire("E03", revision, payload, attachments=files)
    packet = wire("E02", revision, payload, [parent], files)
    assert packet.pin["manifestSha256"] == pins["manifest"]
    assert parent.pin["manifestSha256"] == pins["parent"]
    assert digest(packet.files["data/payload.json"]) == pins["payload"]
    return model, parent, packet


def publication(model):
    return json.loads("".join(c["payload"] for c in model.tables["StandardSnapshot"]))


def test_r3_inspected_chain_and_training_boundary():
    _, parent, packet = standard("R3")
    chain = closure(packet.inspect("E02"), parent.inspect("E03"))
    assert [p.manifest_sha256 for p in chain] == [PINS["R3"]["parent"], PINS["R3"]["manifest"]]
    assert all(p.synthetic and p.revision == "R3" and not p.partial for p in chain)
    with pytest.raises(ContractError, match="ACCESS_DENIED"):
        packet.inspect("E02", training=False)


def test_model_has_all_tables_and_optional_passport():
    model, _, packet = standard("R3")
    intake = ingest_e02_standard(packet.payload, manifest=json.loads(packet.manifest))
    assert intake["status"] == "received" and intake["unsupportedRules"] == ["training-rule"]
    assert intake["publicationSha256"] == model.publication_sha256
    assert len(model.tables) == 23 and sum(map(len, model.tables.values())) == 259
    row, = model.tables["DocumentRequirements"]
    assert row["id"] == CASE["basis"]["requirementId"]
    assert row["state"] == "optional"
    assert json.loads(row["condition"])["reason"] == "Training: passport optional at supply"


def test_receipt_supersedes_prior_only_after_recheck():
    prior = None
    for revision, recorded in [("R1", CASE["prior"]), ("R3", CASE["current"])]:
        model, parent, packet = standard(revision)
        chain = closure(packet.inspect("E02"), parent.inspect("E03"))
        expected = dict(receiptId="simulation-" + chain[-1].manifest_sha256[:16],
                        recipient="Audit", projectId=PROJECT, purpose="E02", revision=revision,
                        closure=[x.manifest_sha256 for x in chain], supersedes=prior,
                        nativeSha256=model.file_sha256, publicationSha256=model.publication_sha256,
                        payloadSha256=digest(packet.files["data/payload.json"]),
                        acceptance="training-structural", publication=False, productAcceptance=False)
        if prior:
            expected["acknowledgmentSha256"] = digest(raw(CASE["acknowledgment"]))
        assert recorded == expected
        prior = recorded["receiptId"]


def test_recheck_is_not_an_acceptance():
    basis = CASE["basis"]
    assert CASE["synthetic"] is True
    assert basis["revision"] == "R3" and basis["priorAuditReceiptSha256"] == digest(raw(CASE["prior"]))
    assert CASE["acknowledgment"] == dict(
        basisSha256=digest(raw(basis)), responder="Audit", recipient="Standard",
        recheckRequired=True, acknowledgedForR3=True, productAcceptance=False, r3Accepted=False,
        baselineWarning="basis-native-is-not-prior-audit-native")


def test_only_approved_metadata_and_passport_changed():
    a, b = [publication(standard(rev)[0]) for rev in ("R2", "R3")]
    expected = deepcopy(a)
    expected["revision"] = "R3"
    expected["publication"].update(author="Synthetic reviewer R3", generation=8,
                                   reason="Training R3", revision="R3", time="2026-12-26T13:00:00Z")
    std = json.loads(expected["standard"])
    requirement = std["documents"][CASE["basis"]["requirementId"]]
    assert requirement["state"] == "required"
    requirement.update(state="optional", reason="Training: passport optional at supply")
    expected["standard"] = raw(std).decode()
    assert b == expected


def test_baseline_warning_tracks_distinct_native_and_snapshot_hashes():
    old, baseline, proposed = [standard(rev)[0] for rev in ("R1", "R2", "R3")]
    basis = CASE["basis"]
    assert basis["previousNativeSha256"] == baseline.file_sha256 != old.file_sha256
    assert basis["r2SnapshotChecksum"] == baseline.publication_sha256
    assert basis["r3SnapshotChecksum"] == proposed.publication_sha256 != baseline.publication_sha256
    assert [m.tables["DocumentRequirements"][0]["state"] for m in (old, baseline, proposed)] == [
        "required", "required", "optional"]


def test_changed_parent_or_native_rejected():
    _, _, packet = standard("R3")
    with pytest.raises(ContractError, match="REVISION_UNAVAILABLE"):
        closure(packet.inspect("E02"))
    _, parent, _ = standard("R3")
    forged = wire("E03", "R3", parent.payload | {"rules": ["different"]},
                  attachments={"data/native.xlsx": parent.files["data/native.xlsx"]})
    with pytest.raises(ContractError, match="DIGEST_MISMATCH"):
        closure(packet.inspect("E02"), forged.inspect("E03"))
    files = {"data/native.xlsx": (FIXTURE / "R2.xlsx").read_bytes()}
    with pytest.raises(ContractError, match="DIGEST_MISMATCH"):
        Wire(packet.manifest, packet.files | files).inspect("E02")
    with pytest.raises(ContractError, match="STALE_REVISION"):
        wire("E02", "R3", packet.payload, attachments=files).inspect("E02")
