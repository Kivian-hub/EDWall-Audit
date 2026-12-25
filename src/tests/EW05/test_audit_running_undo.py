"""Audit UI-01 follow-up: running-cancel undo after worker stop (regression test)."""
from pathlib import Path

import pytest

from tectum.audit import ps01_profile
from tectum.audit.job_lock import WorkerActive
from tectum.audit.server import AuditServer

INPUT = (Path(__file__).resolve().parents[3] / "legacy" / "impact-1.2" / "Tectum-Impact-1.2"
         / "contracts" / "input" / "data")


def _queued(server):
    profile = ps01_profile(INPUT / "work.csv", INPUT / "assignments.csv")
    saved = server.register(profile, expected=0, actor="author")
    return server.enqueue(saved["id"], saved["revision"], INPUT / "work.csv", [INPUT / "assignments.csv"],
                          actor="author", scope="S", as_of="2026-12-24T15:55:00Z")


def test_running_cancel_undo_waits_for_worker_lock_then_requeues(tmp_path):
    server = AuditServer(tmp_path / "audit.sqlite3")
    job_id = _queued(server)
    job, lock = server._claim("author", job_id)
    try:
        server.cancel(job_id, actor="author")
        cancelled = server.status(job_id)
        assert cancelled["state"] == "cancelled"
        assert cancelled["events"][-1]["kind"] == "cancelled"
        assert cancelled["events"][-1]["detail"]["fromState"] == "running"
        with pytest.raises(WorkerActive):
            server.uncancel(job_id, expected=cancelled["revision"], actor="author")
    finally:
        lock.close()
    server.uncancel(job_id, expected=cancelled["revision"], actor="author")
    restored = server.status(job_id)
    assert restored["state"] == "queued"
    undone = restored["events"][-1]
    assert undone["kind"] == "cancel_undone"
    assert undone["detail"]["fromState"] == "running"
    assert undone["detail"]["cancelledRevision"] == cancelled["revision"]


def test_queued_cancel_undo_remains_available(tmp_path):
    server = AuditServer(tmp_path / "audit.sqlite3")
    job_id = _queued(server)
    server.cancel(job_id, actor="author")
    cancelled = server.status(job_id)
    server.uncancel(job_id, expected=cancelled["revision"], actor="author")
    restored = server.status(job_id)
    assert restored["state"] == "queued"
    assert restored["events"][-1]["kind"] == "cancel_undone"
    assert restored["events"][-1]["detail"]["fromState"] == "queued"
