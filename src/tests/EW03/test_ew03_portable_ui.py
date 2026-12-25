"""EW-03 Portable cycle in a real headed Chrome window (non-headless) via CDP."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew03-portable-ui"


def load():
    return json.loads((OUT / "results.json").read_bytes())


def test_headed_chrome_portable_cycle_completed_with_screenshot():
    r = load()
    assert r["schema"] == "ew03-portable-ui-cycle-1" and r["completed"] is True
    assert len(r["checks"]) == 7
    assert "headed (non-headless)" in r["browserMode"]
    assert r["chromeExit"]["code"] == 0
    shot = OUT / r["screenshot"]["file"]
    assert shot.exists() and shot.stat().st_size == r["screenshot"]["bytes"] == 109017
    assert sha256(shot.read_bytes()).hexdigest() == r["screenshot"]["sha256"] == "481e8b9ce07de53c48bdce346220830c6faa543c71096df41d23973e3834b886"
    assert all(u.startswith("file:") for u in r["requests"])


def test_headed_portable_uses_same_bytes_hashes_as_headless_and_server_evidence():
    r = load()
    assert r["hashes"]["R1Descriptor"] == "87ddf9bbe76bb2b2f831f84b4ffbf2195952bbed0f3f6a18354512c2364ae013"
    assert r["hashes"]["R2Descriptor"] == "d74145529435c800384749632a6af6f8bbeb3d431357f7bd62c70b5a96ae7615"
    assert r["hashes"]["restored/model.json"] == "5b18b3060be24fd4dba6802157fd0726b0a5097c1df206b40a77a4441cd20262"
    assert r["hashes"]["app"] == "5fafffdea3b378f13a409236962edb6b18a0815c97c4b27df4fe0269ec1cbc2d"
    assert r["hashes"]["r2/delivery-descriptor.json"] == r["hashes"]["R2Descriptor"]
