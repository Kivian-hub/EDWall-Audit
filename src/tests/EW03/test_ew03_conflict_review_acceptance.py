"""EW-03 Audit acceptance of corrected 3D conflict-review training package (Contracts 0.1.4)."""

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

OUT = ROOT / ".local" / "checks" / "ew03-conflict-review-acceptance"
PKG = ROOT.parent / "3D" / ".local" / "codex" / "exchange" / "ew03-conflict-review-return" / "conflict-review-return"


def load(p):
    return json.loads(p.read_bytes())


def test_corrected_conflict_review_package_accepted_with_contracts_closure():
    r = load(OUT / "receipt.json")
    raw = (PKG / "manifest.json").read_bytes()
    m = json.loads(raw)
    files = {x["path"]: (PKG / "files" / x["path"]).read_bytes() for x in m["files"]}
    assert sha256(raw).hexdigest() == r["manifestSha256"] == "7c8f85651015c9f6c780781a61831396206400cd9b456c87b093fd49c87c1e2e"
    assert sha256(files["data/payload.json"]).hexdigest() == r["payloadSha256"] == "dae4bd03ee1033f2c720e22bd6685998d3d17cab82cd0f81050d2315c45025a9"
    pkt = inspect_package(raw, files, project_id="PS-01", purpose="training-conflict-return", training=True)
    assert pkt.package_id == "EW03-CONFLICT-RETURN-3D-01" and pkt.kind == "conflict-review"
    assert r["inspectPackage"] == "PASS" and r["verifyClosure"] == "PASS"
    assert r["profileState"] == "draft" and r["contractsRegistryVersion"] == "0.1.4"
    assert r["accepted"] is True and r["acceptance"] == "accepted-training-structural"
    assert [p["packageId"] for p in r["closure"]] == ["STD-2-L03-fixture", "AU8-E11-01",
        "EW03-E11-R2-01", "AU8-E12-01", "EW03-CONFLICT-RETURN-3D-01"]
    assert r["boundary"]["trainingOnly"] is True and r["boundary"]["adjudication"] is False


def test_corrected_returned_observations_match_scene_and_roots_resolve():
    r = load(OUT / "receipt.json")
    payload = load(PKG / "files" / "data" / "payload.json")
    obs = payload["returnedObservations"]
    assert [o["returnId"] for o in obs] == ["EW03-RT-R1-G02-POWER", "EW03-RT-R2-G02-POWER"]
    assert [o["originRoot"] for o in obs] == ["AU8-E11-01#observations/2", "EW03-E11-R2-01#observations/9"]
    assert [o["bindingStatus"] for o in obs] == ["unresolved-candidate", "candidate"]
    assert "candidateRecordIds" not in obs[0]
    assert obs[1]["candidateRecordIds"] == ["EW03-CAND-P102-G02"]
    assert obs[1]["candidatePositionIds"] == ["pos-p102"]
    assert all(o["objectId"] is None and o["derivedFromAudit"] is True and o["countedIndependent"] is False for o in obs)
    assert r["semanticChecks"]["matchedActualSceneSeed"] is True
    assert r["semanticChecks"]["originsResolve"] is True
    assert r["semanticChecks"]["noAdjudicationFrom3D"] is True


def test_conflict_checks_are_unresolved_and_match_policy_values():
    r = load(OUT / "receipt.json")
    p = load(PKG / "files" / "data" / "payload.json")
    c = {x["conflictId"]: x for x in p["conflictChecks"]}
    assert c["POWER_CONFLICTS:P-101"]["distinctNumericValues"] == ["90", "110", "150", "160"]
    assert c["POWER_CONFLICTS:P-102"]["distinctNumericValues"] == ["60", "160"]
    assert all(x["state"] == "unresolved" and x["adjudicated"] is False for x in c.values())
    assert c["POWER_CONFLICTS:P-102"]["sceneElementsByRevision"] == {"R1": ["G-02"], "R2": ["G-02", "G-05"]}
    assert c["POWER_CONFLICTS:P-101"]["sceneElementsByRevision"] == {"R1": ["G-01"], "R2": ["G-01"]}
    assert r["semanticChecks"]["correctedBeforeAcceptance"]["oldPayloadSha256"].startswith("fa7939b1")
