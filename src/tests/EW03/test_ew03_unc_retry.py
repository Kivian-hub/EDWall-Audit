"""EW-03 UNC-path interrupt/retry evidence."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew03-unc-retry"


def load():
    return json.loads((OUT / "summary.json").read_bytes())


def test_unc_path_is_loopback_admin_share_not_local_drive():
    s = load()
    p = s["path"]
    assert p["unc"].startswith("\\\\127.0.0.1\\D$\\")
    assert p["uncDrive"] == "\\\\127.0.0.1\\D$" and p["isUnc"] is True
    assert p["isRemoteHost"] is False and p["samefileLocal"] is True
    assert "not independent remote SMB" in p["note"]


def test_unc_truncated_and_outage_refused_with_state_unchanged():
    s = load()
    assert s["truncatedCopy"] == {"code": "SOURCE_TRUNCATED", "locator": "model.json", "stateUnchanged": True}
    o = s["uncOutage"]
    assert o["code"] == "MISSING_FILE" and o["locator"] == "model.json"
    assert o["stateUnchanged"] is True and o["deliveryCountAfter"] == 1
    assert o["dbSha256Before"] == o["dbSha256After"]
    assert (s["initialState"]["elements"], s["initialState"]["issues"], s["initialState"]["links"]) == (2, 3, 2)


def test_unc_restore_retry_counts_and_repeat():
    s = load()
    assert s["retry"] == {"revision": "R2", "deliveryId": 2,
                          "receiptSha256": "d74145529435c800384749632a6af6f8bbeb3d431357f7bd62c70b5a96ae7615",
                          "repeated": False}
    a = s["afterRetry"]
    assert (a["elements"], a["issues"], a["links"]) == (3, 3, 4)
    assert a["linksBreakdown"] == {"registryRelations": 2, "candidateRecords": 2}
    assert a["positions"] == 14 and a["claims"] == 2
    assert s["exactRepeat"] == {"id": 2, "repeated": True}
