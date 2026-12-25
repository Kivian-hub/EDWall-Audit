"""EW-02 R3 passport-change: independent Audit recheck response checks."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT.parent / "Contracts" / "src"
if str(CONTRACTS) not in sys.path:
    sys.path.insert(0, str(CONTRACTS))
from edwall_contracts.standard import inspect_standard  # noqa: E402

ROUND = (ROOT.parent / "Standard" / ".local" / "codex" / "qa"
         / "EW02-ST-D2-notApplicable-passport-E22-24-4287a0cbc99044c5")
OUT = ROOT / ".local" / "checks" / "ew02-r3-recheck"
BASIS_SHA = "0847bae98fe145a71f183f622d4e02f02ef0232069e8ff9051c29e62edbbacd6"
NEW_CHECKSUM = "d703f72a61a1b20c3365f58922020501b1d3cf2983e9f053d87132926d95004c"
REQ_ID = "7f5b90618b094c7095da77eebb40e23e/030078017ea7488d9de7403515bfce64/8f8e26c937084fd0ab35370c4c1a245d"


def response():
    return json.loads((OUT / "recheck-response.json").read_bytes())


def test_recheck_response_confirms_required_not_r3_acceptance():
    value = response()
    assert sha256((OUT / "recheck-response.json").read_bytes()).hexdigest() == "3e725bf258a68d7a31961805ecd1e4f14e302f4699253ad11e078ae857657845"
    assert value["schema"] == "ew02-recheck-response-1"
    assert value["responder"] == "Audit" and value["recipient"] == "Standard"
    assert value["basisSha256"] == BASIS_SHA
    assert value["recheckRequired"] is True and value["acknowledgedForR3"] is True
    assert value["r3Accepted"] is False and value["boundary"]["productAcceptance"] is False
    assert value["verification"]["priorAuditReceiptSha256"] == "9000de37147807c9546bc7ea0d302a259a5bf48e06f9d09210e50fbef3b54a3c"
    assert value["verification"]["r2SnapshotChecksum"] == "884b53b2c4cb16eeba2ff104526fa5936d97c3f2c66819ca5f4b12b972e965a0"
    assert value["verification"]["r3SnapshotChecksum"] == NEW_CHECKSUM


def test_recomputed_r2_r3_diff_is_only_metadata_plus_document_requirement():
    con = sqlite3.connect(f"file:{(ROUND / 'store' / 'b688fbe17b9c4e72a9d3b7cdbda1f88c.soma.sqlite').as_posix()}?mode=ro", uri=True)
    rows = con.execute("SELECT revision, snapshot FROM workflow WHERE state='published' AND revision IN ('R2','R3') ORDER BY generation").fetchall()
    con.close()
    snaps = {rev: json.loads(snap) for rev, snap in rows}
    for snap in snaps.values():
        snap["standard"] = json.loads(snap["standard"])
    changed = []
    def walk(a, b, path):
        if type(a) is not type(b): changed.append(path); return
        if isinstance(a, dict):
            for key in set(a) | set(b): walk(a.get(key), b.get(key), path + "/" + str(key))
        elif isinstance(a, list):
            for a_item, b_item in zip(a, b): walk(a_item, b_item, path)
        elif a != b: changed.append(path)
    walk(snaps["R2"], snaps["R3"], "")
    assert len(changed) == 8
    assert "/standard/documents/" + REQ_ID + "/state" in changed
    assert "/standard/documents/" + REQ_ID + "/reason" in changed
    old = snaps["R2"]["standard"]["documents"][REQ_ID]
    new = snaps["R3"]["standard"]["documents"][REQ_ID]
    assert old["state"] == "required" and new["state"] == "optional"


def test_r3_xlsx_and_old_e02_native_support_recheck_and_basis_baseline_warning():
    old = inspect_standard((ROOT / ".local" / "checks" / "ew02-e02-training" / "package" / "files" / "data" / "native.xlsx").read_bytes(),
                           "xlsx", expected_version="1.1.0", expected_project="PS-01")
    new = inspect_standard((ROUND / "variants" / "passport-change-R3-EDWall-3D.xlsx").read_bytes(),
                           "xlsx", expected_version="1.1.0")
    assert new.revision == "R3" and new.publication_sha256 == NEW_CHECKSUM
    assert new.tables["DocumentRequirements"][0]["state"] == "optional"
    assert old.tables["DocumentRequirements"][0]["state"] == "required"
    value = response()["verification"]
    assert value["oldAuditE02NativeSha256"] == "1b3d103631ea5371c9008efdc964c7e7b040cc4b31ff6955efc4bbc870c77f08"
    assert value["basisOldStandardFileMatchesAuditOldNative"] is False
    assert value["basisOldStandardFileMatchesStandardR1Export"] is True
    assert value["priorModelOmittedDocumentRequirements"] is True
