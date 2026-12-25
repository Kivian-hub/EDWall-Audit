"""EW-03 server-folder interrupt/retry on new R1/R2 snapshot bytes."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew03-interrupt-retry"


def load(name):
    return json.loads((OUT / name).read_bytes())


def test_truncated_r2_folder_update_rolls_back_to_r1_state():
    s = load("summary.json")
    i = load("interrupt.json")
    assert i["error"]["code"] == "SOURCE_TRUNCATED"
    assert i["stateUnchanged"] is True
    assert i["deliveriesAfter"] == 1
    assert i["before"] == i["after"]
    assert (i["after"]["elements"], i["after"]["issues"], i["after"]["links"]) == (2, 3, 2)


def test_retry_after_completing_copy_accepts_r2_with_expected_counts():
    s = load("summary.json")
    after = s["afterRetry"]
    assert after["revision"] == "R2"
    assert (after["elements"], after["issues"], after["links"]) == (3, 3, 4)
    assert after["elementsBreakdown"] == {"modelObjects": 2, "geometryOnly": 1}
    assert after["linksBreakdown"] == {"registryRelations": 2, "candidateRecords": 2}
    assert after["registryPositions"] == 14 and after["registryClaims"] == 2
    assert after["issueStates"] == {"persisting": 1, "retired": 1, "new": 1}
    assert s["retry"]["outcome"] == "accepted" and s["retry"]["repeated"] is False


def test_exact_repeat_keeps_the_same_delivery_and_receipt_hashes():
    s = load("summary.json")
    assert s["exactRepeat"] == {"id": s["retry"]["deliveryId"], "repeated": True}
    assert sha256((OUT / "R1-descriptor.json").read_bytes()).hexdigest() == s["initialState"]["receiptSha256"]
    assert sha256((OUT / "R2-descriptor.json").read_bytes()).hexdigest() == s["afterRetry"]["receiptSha256"]
    assert s["initialState"]["deliveryId"] == 1 and s["afterRetry"]["deliveryId"] == 2
