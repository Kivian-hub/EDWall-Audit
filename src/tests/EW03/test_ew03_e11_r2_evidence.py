"""EW-03 E11 R2 evidence package: actual R2 observations with resolvable sha/locator."""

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

OUT = ROOT / ".local" / "checks" / "ew03-e11-r2"
PKG = OUT / "EW03-E11-R2-01"
OLD = ROOT / ".local" / "checks" / "au8-wire" / "AU8-E11-01"


def load(p):
    return json.loads(p.read_bytes())


def files_for(pkg):
    base = pkg / "files"
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}


def test_new_e11_r2_contract_package_and_closure_pass():
    raw = (PKG / "manifest.json").read_bytes()
    files = files_for(PKG)
    packet = inspect_package(raw, files, project_id="PS-01", purpose="E11", training=True)
    old = inspect_package((OLD / "manifest.json").read_bytes(),
                          {"data/payload.json": (OLD / "files" / "data" / "payload.json").read_bytes()},
                          project_id="PS-01", purpose="E11", training=True)
    chain = verify_closure(packet, lambda pin: old if pin.identity == old.identity else None, training=True)
    assert [p.package_id for p in chain] == ["AU8-E11-01", "EW03-E11-R2-01"]
    summary = load(OUT / "summary.json")
    assert summary["package"]["manifestSha256"] == sha256(raw).hexdigest()
    assert summary["oldR1"]["manifestSha256"] == "3817365f7dfbd635cff51ca3d56b2389817a4682095e17a0e49d4f4096851c71"
    assert summary["oldR1"]["payloadSha256"] == "778b1aeed430c058b1122ca207fe14933327a5f81f672054bb07abec30862956"


def test_old_e11_r1_payload_unchanged_and_new_revision_has_real_r2_evidence():
    old = (OLD / "files" / "data" / "payload.json").read_bytes()
    assert sha256(old).hexdigest() == "778b1aeed430c058b1122ca207fe14933327a5f81f672054bb07abec30862956"
    payload = load(PKG / "files" / "data" / "payload.json")
    assert len(payload["observations"]) == 16
    counts = {}
    for o in payload["observations"]:
        r = o["evidence"]["inputRevision"]
        counts[r] = counts.get(r, 0) + 1
    assert counts == {"R1": 8, "R2": 8}
    sr = {r["revision"]: r for r in payload["sourceRevisions"]}
    assert sr["R2"]["sha256"] == "519326a053ef63ac76574cc03b2da7234e7243c08f86c81760c6b0cd76200745"
    assert sr["R2"]["locator"] == "data/e11-source-evidence-r2.json"
    assert sr["R1"]["sha256"] == "95520141fc0107038dafddf34615d8900b6188497edc50ac8716a774012bfc50"


def test_every_r2_observation_sha_and_pointer_resolves_to_record():
    doc = load(PKG / "files" / "data" / "e11-source-evidence-r2.json")
    raw = (PKG / "files" / "data" / "e11-source-evidence-r2.json").read_bytes()
    assert sha256(raw).hexdigest() == "519326a053ef63ac76574cc03b2da7234e7243c08f86c81760c6b0cd76200745"
    payload = load(PKG / "files" / "data" / "payload.json")
    r2 = [o for o in payload["observations"] if o["evidence"]["inputRevision"] == "R2"]
    assert len(r2) == 8
    for index, o in enumerate(r2):
        assert o["evidence"]["fileSha256"] == sha256(raw).hexdigest()
        assert o["evidence"]["locator"] == f"data/e11-source-evidence-r2.json#/records/{index}"
        rec = doc["records"][index]
        assert {k: v for k, v in rec.items() if k not in ("sourceOrigin", "sourceNote")} == {
            k: v for k, v in o.items() if k != "evidence"}
    values = [o["value"] for o in r2 if o.get("propertyId") == "power"]
    assert sorted(values) == sorted(["90", "160", "160", "150", "90", "60"])


def test_actual_3d_receiver_accepted_new_e11_r2_package():
    r = json.loads((OUT / "receiver.json").read_bytes())
    assert r["outcome"] == "accepted" and r["acceptance"] == "training-structural"
    assert r["receiptId"] == "3d-wire-c85283b6b020ce9d1559f42c"
    assert r["sha256"] == "06cd44685e2489e2ff39e42478bd3ed830fc0a29adf1963ce013e0b3364fcdc1"
    assert r["payloadSha256"] == "205d3ef177dce959277317b80f8b0e86fbc43970315cdef1af98fbde24cba174"
    assert r["ledgerUnmodified"] is True
