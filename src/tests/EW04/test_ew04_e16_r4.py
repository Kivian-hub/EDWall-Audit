"""EW-04 Audit E16 R4 training revision checks (P-101 power agreement)."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
EDWALL = ROOT.parent
CONTRACTS = EDWALL / "Contracts" / "src"
if str(CONTRACTS) not in sys.path:
    sys.path.insert(0, str(CONTRACTS))
from edwall_contracts.package import inspect_package, verify_closure  # noqa: E402
from edwall_contracts.projection import check_projection  # noqa: E402

OUT = ROOT / ".local" / "checks" / "ew04-e16-r4"
E16 = OUT / "SIM-EW04-E16-R4-01"
E11 = OUT / "SIM-EW04-E11-R4-01"
E11_R3 = EDWALL / ".local" / "ew04" / "r3-synthetic" / "packages" / "SIM-EW04-E11-R3-01"
STD = EDWALL / ".local" / "ew04" / "r3-synthetic" / "packages" / "SIM-EW04-STD-E04-MODEL"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_pkg(folder: Path):
    raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    files = {entry["path"]: (folder / "files" / entry["path"]).read_bytes() for entry in manifest["files"]}
    return raw, manifest, files


def test_e16_r4_package_projection_and_closure():
    summary = load(OUT / "summary.json")
    raw, manifest, files = load_pkg(E16)
    payload = json.loads(files["data/payload.json"])
    assert sha256(raw).hexdigest() == summary["e16"]["manifestSha256"] == "808a4a44e6051de17ba916bd84b8223432c19d6c71cbd48c31040ca187997793"
    assert sha256(files["data/payload.json"]).hexdigest() == summary["e16"]["payloadSha256"] == "2dc27561a52dc8eec6d0089891234e4e3646dd40004cb04c153df5b488107848"
    packet = inspect_package(raw, files, project_id="PS-01", purpose="E16", training=True)
    assert (packet.package_id, packet.revision, packet.kind) == ("SIM-EW04-E16-R4-01", "R4", "validated")
    inherited = ("projectId", "packageId", "revision", "kind", "producer", "profileVersion", "purpose", "createdAt", "scope", "inputs", "limitations")
    check_projection(json.dumps({**{k: manifest[k] for k in inherited}, **payload}).encode(), purpose="E16", project_id="PS-01")
    assert summary["checkCount"] == len(summary["checks"]) == 19 and all(c["ok"] for c in summary["checks"])
    assert summary["unchangedHashes"]["E16_R3"] == "4c1051c4e730b253b5cf9b9f01c8ea8573daee577d917f8a477289fb5181582a"
    assert summary["unchangedHashes"]["E16_R2"] == "bf63f56794194f19e5908d9edc390888218239f90a55d160d259214d085de5be"
    assert summary["closure"] == ["SIM-EW04-STD-E04-MODEL/1", "SIM-EW04-E11-R3-01/R3", "SIM-EW04-E11-R4-01/R4", "SIM-EW04-E16-R4-01/R4"]
    std_raw, std_man, std_files = load_pkg(STD)
    r3_raw, r3_man, r3_files = load_pkg(E11_R3)
    r4_raw, r4_man, r4_files = load_pkg(E11)
    std = inspect_package(std_raw, std_files, project_id="PS-01", purpose="E04", training=True)
    r3 = inspect_package(r3_raw, r3_files, project_id="PS-01", purpose="E11", training=True)
    r4 = inspect_package(r4_raw, r4_files, project_id="PS-01", purpose="E11", training=True)
    lib = {p.reference: p for p in (std, r3, r4)}
    chain = verify_closure(packet, lambda pin: lib.get(pin), training=True)
    assert [f"{p.package_id}/{p.revision}" for p in chain] == summary["closure"]
    assert r4.revision == "R4" and r3.revision == "R3"


def test_e16_r4_emits_only_the_newly_agreed_p101_value_and_existing_link():
    payload = load(E16 / "files" / "data" / "payload.json")
    assert payload["values"] == [{
        "objectId": "pos-p101", "classId": "CFIHOS-30000521", "propertyId": "power",
        "raw": "90", "value": "90", "unit": "kW", "status": "agreed",
        "decisionId": "SIM-EW04-P101-POWER-REVIEW-01",
        "evidence": {"inputId": "SIM-EW04-E11-R4-01", "inputRevision": "R4",
                     "fileSha256": "dee86679e11379f71e8b524376484a0ded181b9ef708ed9a4545f78c1616e523",
                     "locator": "data/payload.json#/observations/4"},
    }]
    assert len(payload["links"]) == 1 and payload["links"][0]["decisionId"] == "DEC-102"
    assert payload["links"][0]["evidence"]["locator"] == "data/payload.json#/observations/3"
    assert not any(row.get("objectId") == "pos-p102" and row.get("propertyId") == "power" for row in payload["values"])
    e11 = load(E11 / "files" / "data" / "payload.json")
    row = e11["observations"][4]
    assert row["id"] == "obs-r4-1" and row["objectId"] == "pos-p101" and row["property"] == "power"
    assert row["value"] == "90" and row["unit"] == "kW" and row["status"] == "agreed"
    assert row["decisionId"] == "SIM-EW04-P101-POWER-REVIEW-01"
    assert e11["observations"][0]["status"] == "reported-training" and len(e11["observations"]) == 5
