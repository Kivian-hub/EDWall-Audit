"""Persistence, cancellation and rights during real local calculation subprocesses."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep

import pytest

from tectum.audit import ps01_profile
from tectum.audit.server import AuditServer
from tectum.audit.web import Workspace, Refused


SRC = Path(__file__).resolve().parents[2]
INPUT = SRC.parent / "tests/fixtures/audit-v1/contracts/input/data"
TIME = "2026-12-24T15:55:00Z"


def submit(store, *, key="submission", at=TIME, authorize=None):
    source, right = INPUT / "work.csv", INPUT / "assignments.csv"
    saved = store.register(ps01_profile(source, right), expected=0, actor="author")
    return store.enqueue(saved["id"], saved["revision"], source, [right],
                         scope="S", actor="author", as_of=at, idempotency_key=key, authorize=authorize)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", str(SRC))
    space = Workspace(tmp_path / "local.sqlite", "Project", "S")
    space.account("author", "author", "S", "example-only-test")
    try:
        yield space
    finally:
        space.worker.shutdown(cancel_futures=True)


def test_command_replay_after_lost_reply_and_dual_submit(workspace):
    store = workspace.store
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(lambda _: submit(store), range(2)))
    assert ids[0] == ids[1] == submit(AuditServer(store.path))
    with pytest.raises(ValueError, match="IDEMPOTENCY_CONFLICT"):
        submit(store, at="2026-12-24T15:55:01Z")
    assert len(workspace.jobs()) == 1
    store.cancel(ids[0], actor="author", expected=1)
    store.uncancel(ids[0], actor="author", expected=2)
    with pytest.raises(ValueError, match="STALE_JOB"):
        store.cancel(ids[0], actor="author", expected=1)
    assert store.status(ids[0])["state"] == "queued"


def test_dead_process_restart_and_concurrent_work_one(workspace):
    job_id = submit(workspace.store)
    child = subprocess.run([sys.executable, "-B", "-c",
        "from tectum.audit.server import AuditServer;import os,sys;"
        "s=AuditServer(sys.argv[1]);job,lock=s._claim('author',sys.argv[2]);os._exit(27)",
        str(workspace.store.path), job_id], timeout=15)
    assert child.returncode == 27
    reopened = AuditServer(workspace.store.path)
    state = reopened.status(job_id)
    assert state["interruption"] == "worker_stopped" and not state["artifacts"]
    assert workspace.jobs()[0]["interruption"] == "worker_stopped"
    reopened.recover(job_id, expected=state["revision"], actor="author")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: reopened.work_one(actor="author", job_id=job_id), range(2)))
    assert results.count(None) == 1
    result = reopened.status(job_id)
    assert result["state"] == "completed" and result["report_sha"]
    assert sum(e["kind"] == "completed" for e in result["events"]) == 1
    assert sum(a["name"] == "report.json" for a in result["artifacts"]) == 1
    assert submit(reopened) == job_id


@pytest.mark.parametrize("stage,revoked", [("parse", False), ("report", False), ("report", True)])
def test_stop_child_during_real_parsing_and_report_write(workspace, monkeypatch, tmp_path, stage, revoked):
    marker = tmp_path / "reached"
    # Synchronise at the actual parser and report writer, not at a guessed delay.
    child = """
import sys, time
from pathlib import Path
from tectum.audit import report
stage, marker = sys.argv[1:3]
del sys.argv[1:3]
original = report.load_table if stage == "parse" else report.detail_csv
def pause_after(*args, **kwargs):
    result = original(*args, **kwargs)
    Path(marker).write_text(stage)
    time.sleep(30)
    return result
if stage == "parse":
    report.load_table = pause_after
else:
    report.detail_csv = pause_after
sys.exit(report.main())
"""
    popen = subprocess.Popen
    def controlled(command, **kwargs):
        pos = command.index("-m")
        assert command[pos+1] == "tectum.audit.report"
        return popen([*command[:pos], "-c", child, stage, str(marker), *command[pos+2:]], **kwargs)
    monkeypatch.setattr(subprocess, "Popen", controlled)
    job_id = submit(workspace.store)
    account = workspace.get_account("author")
    workspace.start(job_id, account)
    task = workspace.tasks[job_id]
    deadline = monotonic() + 12
    while not marker.exists() and monotonic() < deadline and not task.done():
        sleep(0.025)
    assert marker.exists()
    state = workspace.store.status(job_id)
    assert state["state"] == "running" and "interruption" not in state
    if revoked:
        workspace.remove("author")
    else:
        workspace.store.cancel(job_id, actor="author")
    task.result(timeout=10)
    state = workspace.store.status(job_id)
    assert state["state"] == "cancelled" and not state["artifacts"] and state["report_sha"] is None
    assert state["interruption"] == ("access_changed" if revoked else "cancelled")
    assert "process_stopped" in [event["kind"] for event in state["events"]]
    assert not list(tmp_path.glob(".audit-job-*"))


def test_rights_revoked_between_calculation_and_commit(workspace, monkeypatch):
    job_id = submit(workspace.store)
    account = workspace.get_account("author")
    token = workspace.login({"name": "author", "password": "example-only-test"})
    calculate = workspace.store._calculate
    def revoke(*args):
        result = calculate(*args)
        assert "report.json" in result[1]
        workspace.account("author", "reader", "S", "replacement-password")
        return result
    monkeypatch.setattr(workspace.store, "_calculate", revoke)
    workspace.run_job(job_id, "author", account["salt"])
    state = workspace.store.status(job_id)
    assert state["state"] == "cancelled" and state["interruption"] == "access_changed"
    assert not state["artifacts"] and state["report_sha"] is None
    with pytest.raises(Refused):
        workspace.identity(token)
    with pytest.raises(PermissionError):
        submit(workspace.store, authorize=workspace.author_permission("author",account["salt"]))


@pytest.mark.parametrize("code,files", [(1, {"report.json": b"partial"}), (0, {"report.json": b"partial"})])
def test_incomplete_or_failed_run_never_exposes_a_result(workspace, monkeypatch, code, files):
    job_id = submit(workspace.store)
    monkeypatch.setattr(workspace.store,"_calculate",lambda *args: (code,files))
    result = workspace.store.work_one(actor="author", job_id=job_id)
    assert result["state"] == "failed" and result["report_sha"] is None and not result["artifacts"]


@pytest.mark.parametrize("heading", ["Model project", "Проект модели"])
def test_model_input_uses_workspace_project_before_persisting(workspace, tmp_path, heading):
    store = workspace.store
    source = INPUT / "work.csv"
    right = tmp_path / "tags.csv"
    rows = (INPUT / "assignments.csv").read_text(encoding="utf-8").splitlines()
    for i, last in enumerate(["Other", "", "S", "Project"]):
        data = [f"{rows[0]},GlobalId,3D,{heading}"]
        data.extend(f"{line},id,Yes,Project" for line in rows[1:-1])
        data.append(f"{rows[-1]},id,Yes,{last}")
        right.write_text("\n".join(data), encoding="utf-8")
        profile = ps01_profile(source, right, version=f"1.0.{i}")
        saved = store.register(profile, expected=i, actor="author")

        def submit_tags():
            return store.enqueue(saved["id"], saved["revision"], source, [right],
                                 actor="author", scope="S", as_of=TIME)

        if last != "Project":
            with pytest.raises(ValueError, match="MODEL_PROJECT"):
                submit_tags()
            assert not workspace.jobs()
        else:
            job = submit_tags()
            assert store.status(job)["state"] == "queued"
