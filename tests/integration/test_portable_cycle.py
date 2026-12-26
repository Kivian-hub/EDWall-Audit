"""EW03. Exercise today's bundled UI and compare downloaded bytes to the server registry."""
import io
import json
from pathlib import Path
import subprocess

from portable.build import build
from tectum.audit.sources import SourceRegistry
from .wire import FIXTURE, digest


def test_offline_browser_and_server_restore_identical_bytes(tmp_path):
    build(tmp_path / "Audit.html")
    subprocess.run(["node", str(Path(__file__).with_name("portable_cycle.cjs")), str(tmp_path)],
                   check=True, timeout=90)
    report = json.loads((tmp_path / "result.json").read_bytes())
    png = (tmp_path / "cycle.png").read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) == report["bytes"] > 10000
    assert digest(png) == report["screenshot"] and report["browser"] and report["requests"]
    assert digest((tmp_path / "Audit.html").read_bytes()) == report["app"]
    server = SourceRegistry(tmp_path / "sources.sqlite3")
    for revision in ("R1", "R2"):
        descriptor = (FIXTURE / f"{revision}-descriptor.json").read_bytes()
        model = (FIXTURE / f"{revision}-model.json").read_bytes()
        receipt = server.register(descriptor, lambda name: io.BytesIO(model))
        assert receipt["sha256"] == digest(descriptor)
    browser = json.loads((tmp_path / "receipt.json").read_bytes())
    for field in ("sha256", "revision", "mode", "generation", "sources"):
        assert browser[field] == receipt[field]
    assert (tmp_path / "descriptor.json").read_bytes() == server.original_descriptor(2)
    assert (tmp_path / "retained.json").read_bytes() == server.original(1, "model")[1]
    assert (tmp_path / "restored.json").read_bytes() == server.original(2, "model")[1]
