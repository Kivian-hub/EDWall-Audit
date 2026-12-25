"""EW-04 alignment: E16 R2 from EW03-E11-R2-01, conflict-respecting projection and closure."""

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
from edwall_contracts.projection import check_projection  # noqa: E402

OUT = ROOT / ".local" / "checks" / "ew04-e16-r2"
PKG = OUT / "AU8-E16-01-R2"
E11R2 = ROOT / ".local" / "checks" / "ew03-e11-r2" / "EW03-E11-R2-01"


def load(p):
    return json.loads(p.read_bytes())


def test_e16_r2_package_and_projection_and_closure_pass():
    s = load(OUT / "summary.json")
    raw = (PKG / "manifest.json").read_bytes()
    man = json.loads(raw)
    payload = (PKG / "files" / "data" / "payload.json").read_bytes()
    assert sha256(raw).hexdigest() == s["manifestSha256"] == "bf63f56794194f19e5908d9edc390888218239f90a55d160d259214d085de5be"
    assert sha256(payload).hexdigest() == s["payloadSha256"] == "852482a5acdc7f4770fd14ffe6094b021c83c02a68b5578b17936a377ab3a889"
    pkt = inspect_package(raw, {"data/payload.json": payload}, project_id="PS-01", purpose="E16", training=True)
    assert pkt.package_id == "AU8-E16-01" and pkt.revision == "R2" and pkt.kind == "validated"
    inherited = ("projectId", "packageId", "revision", "kind", "producer", "profileVersion",
                 "purpose", "createdAt", "scope", "inputs", "limitations")
    check_projection(json.dumps({**{k: man[k] for k in inherited}, **json.loads(payload)}).encode(),
                     purpose="E16", project_id="PS-01")
    assert s["inspectPackage"] == s["checkProjection"] == s["verifyClosure"] == "PASS"
    assert [c["packageId"] for c in s["closure"]] == ["STD-2-L03-fixture", "AU8-E11-01", "EW03-E11-R2-01", "AU8-E16-01"]
    assert s["closureLength"] == 4


def test_e16_r2_excludes_conflicted_value_and_duplicate_link():
    s = load(OUT / "summary.json")
    p = load(PKG / "files" / "data" / "payload.json")
    assert p == {"values": [], "links": [{
        "objectId": "pos-p101", "classId": "CFIHOS-30000521", "relationId": "drives",
        "targetId": "pos-p102", "status": "agreed", "decisionId": "DEC-102",
        "evidence": {"inputId": "EW03-E11-R2-01", "inputRevision": "R2",
                     "fileSha256": "205d3ef177dce959277317b80f8b0e86fbc43970315cdef1af98fbde24cba174",
                     "locator": "data/payload.json#/observations/14"}}]}
    sel = s["selection"]
    assert sel["fromObservations"] == 16 and sel["emitted"] == {"values": 0, "links": 1}
    assert sel["agreedInE11R2"][0]["index"] == 2 and sel["agreedInE11R2"][0]["included"] is False
    assert "POWER_CONFLICTS:P-102 unresolved" in sel["agreedInE11R2"][0]["reason"]
    assert sel["agreedInE11R2"][1]["index"] == 6 and sel["agreedInE11R2"][1]["included"] is False
    assert sel["agreedInE11R2"][2]["index"] == 14 and sel["agreedInE11R2"][2]["included"] is True
    lim = " ".join(load(PKG / "manifest.json")["limitations"]).lower()
    assert "conflicted p-102 power" in lim and "duplicate agreed r1 link" in lim
    assert "values=[]" in lim


def test_e16_r2_parents_and_r1_unchanged():
    s = load(OUT / "summary.json")
    man = load(PKG / "manifest.json")
    assert [x["packageId"] for x in man["inputs"]] == ["STD-2-L03-fixture", "EW03-E11-R2-01"]
    assert s["inputManifestSha256"] == "06cd44685e2489e2ff39e42478bd3ed830fc0a29adf1963ce013e0b3364fcdc1"
    assert load(E11R2 / "manifest.json")["revision"] == "R2"
    assert (ROOT / ".local" / "checks" / "au8-wire" / "AU8-E16-01" / "manifest.json").read_bytes().__len__() > 0
    assert sha256((ROOT / ".local" / "checks" / "au8-wire" / "AU8-E16-01" / "manifest.json").read_bytes()).hexdigest() == "4da014054ca750b3b2277f3dbe3266b19ee656d0ea677873126449da5c7b791a"
    assert s["decision"]["decisionId"] == "EW03-POWER-CONFLICTS-DEC-001"
    assert s["decision"]["result"] == "leave-unresolved"
