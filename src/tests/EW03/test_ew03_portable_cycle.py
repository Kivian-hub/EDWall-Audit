"""EW-03 actual offline Chrome Portable cycle on the same R1/R2 descriptor and model bytes."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew03-portable"


def load():
    return json.loads((OUT / "results.json").read_bytes())


def test_portable_cycle_completed_offline_with_expected_checks():
    r = load()
    assert r["completed"] is True
    assert len(r["checks"]) == 7
    assert r["requests"] == [
        (ROOT / ".local" / "build" / "Audit-ew03.html").as_uri(),
        (ROOT / ".local" / "checks" / "ew03-portable" / "relocated" / "Audit.html").as_uri(),
    ]
    assert r["hashes"]["app"] == "5fafffdea3b378f13a409236962edb6b18a0815c97c4b27df4fe0269ec1cbc2d"
    assert r["hashes"]["restored/model.json"] == "5b18b3060be24fd4dba6802157fd0726b0a5097c1df206b40a77a4441cd20262"
    assert r["hashes"]["r2/delivery-descriptor.json"] == r["hashes"]["R2Descriptor"]
    assert r["chromeExit"]["code"] == 0


def test_portable_uses_same_descriptor_hashes_as_server_retry_evidence():
    r = load()
    server = json.loads((ROOT / ".local" / "checks" / "ew03-interrupt-retry" / "summary.json").read_bytes())
    assert r["hashes"]["R1Descriptor"] == server["initialState"]["receiptSha256"]
    assert r["hashes"]["R2Descriptor"] == server["afterRetry"]["receiptSha256"]
    assert r["hashes"]["restored/model.json"] == "5b18b3060be24fd4dba6802157fd0726b0a5097c1df206b40a77a4441cd20262"
