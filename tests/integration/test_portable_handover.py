"""Offline Audit Portable handoff with a strict file-origin test peer."""

from pathlib import Path
import subprocess

from portable.build import build


def test_send_reconciliation_and_check_receipt(tmp_path):
    build(tmp_path / "Apps/Audit/EDWall-Audit-Portable-0.1.0rc8/Audit-Portable.html")
    subprocess.run(["node", str(Path(__file__).with_name("portable_handover.cjs")), str(tmp_path)],
                   check=True, timeout=90)
