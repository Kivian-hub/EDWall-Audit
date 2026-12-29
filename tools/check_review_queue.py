"""Exercise source review and interrupted jobs with the local browser and synthetic data."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from check_reconciliation import table
from tectum.audit import ps01_profile
from tectum.audit.web import Handler, Workspace


def review(target, portable):
    target.mkdir()
    ids = [str(i).zfill(4) for i in range(1, 18)]
    for ext in ("csv", "xlsx"):
        table(target / f"Orders.{ext}", [("work_id", "cost", "currency"),
                                         *((key, "1.500", "EUR") for key in ids)])
        table(target / f"Assignments.{ext}", [("assignment_id", "work_id", "contractor"),
              *(("E" + key, key, "East") for key in ids[:15]),
              *(("W" + key, key, "West") for key in ids[:14])])
    password = secrets.token_urlsafe(20)
    ws = Workspace(target / "training.sqlite", "Training", "Pumps")
    ws.account("Alice", "author", "Pumps", password)
    ws.account("Carol", "reader", "Pumps", password)
    source, right = target / "Orders.csv", target / "Assignments.csv"
    saved = ws.store.register(ps01_profile(source, right), expected=0, actor="Alice")
    jobs = []
    for language in ("en", "ru"):
        job_id = ws.store.enqueue(saved["id"], saved["revision"], source, [right], actor="Alice",
                                  as_of="2026-12-27T12:00:00Z", scope="Pumps", idempotency_key=language)
        state, lock = ws.store._claim("Alice", job_id)
        lock.close()
        jobs.append(job_id)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.workspace = ws
        server.origin = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            subprocess.run(["node", str(Path(__file__).with_suffix(".cjs")), server.origin,
                            str(target), str(portable), *jobs], check=True, timeout=180,
                           env={**os.environ, "TRAINING_LOGIN": password})
        finally:
            server.shutdown()
            thread.join()
            ws.worker.shutdown()
    for job_id in jobs:
        job = ws.store.status(job_id)
        assert job["state"] == "completed" and job["report_sha"]
        assert sum(event["kind"] == "completed" for event in job["events"]) == 1
        assert sum(item["name"] == "report.json" for item in job["artifacts"]) == 1
    states = sorted(row["state"] for row in ws.jobs())
    assert states == ["cancelled", "cancelled", "completed", "completed"], states
    print("Two recovered jobs with one report each. Two response losses with one queued job each.")


if __name__ == "__main__":
    review(*[Path(value).resolve() for value in sys.argv[1:]])
