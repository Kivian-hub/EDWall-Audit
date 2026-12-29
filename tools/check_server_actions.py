"""Exercise the installed Audit Server with fresh, isolated bilingual projects."""

from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from threading import Thread


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def samples(folder):
    from tectum.audit import ps01_profile
    inputs = folder / "originals"
    inputs.mkdir()
    orders, assignments = inputs / "Orders.csv", inputs / "Assignments.csv"
    orders.write_bytes(b"work_id,cost,currency\r\n00017,95.50,EUR\r\n00018,4.50,EUR\r\n")
    assignments.write_bytes(b"assignment_id,work_id,contractor\r\n001,00017,East\r\n002,00018,West\r\n")
    profile = dict(ps01_profile(orders, assignments), profileId="Pump costs")
    write(folder / "Profile.json", profile)
    original = inputs / "Motors.json"
    write(original, dict(kind="delivery", facts=[dict(subject="M-001", value="95.50", unit="kW"),
                                                dict(subject="M-002", value="4.50", unit="kW")]))
    files = [dict(id=source.stem, action="add", path=source.name, bytes=source.stat().st_size,
                  sha256=sha256(source.read_bytes()).hexdigest()) for source in (original, orders)]
    write(folder / "Delivery.json", dict(
        format="audit-source-1", project="Workshop", supplier="Factory", scope="Pumps", discipline="Design",
        stage="Pilot", generation="First", revision="R1", mode="full", previous=None, fullBase=None,
        files=files, rowTables=[dict(id="Orders", keys=["work_id"])]))
    write(folder / "Template.json", dict(id="equipment-power", version="1.0.0",
          documentKind="delivery", records="/facts", where={},
          fields={k:dict(pointer="/"+v, nullable=False) for k,v in
                  [("equipment","subject"), ("power","value"), ("unit","unit")]}))
    observation = dict(subjectId="M-001", propertyId="Power", ruleFamily="Maximum", supplierId="Factory",
                       scopeId="Pumps", subjectKind="Motor", occurrenceId=0, outcome="fail",
                       refs={"documents":[{"locator":"Motors.json#/facts/0/value"}]})
    write(folder/"Issues.json",dict(projectId="Workshop", supplierId="Factory", scopeId="Pumps", run="R1",
          ruleVersion="1.0", full=True, observations=[observation,
            dict(observation, subjectId="M-002", outcome="absent", refs={})]))
    return orders, assignments, profile


def exercise(folder, language):
    from tectum.audit.web import Workspace, LocalServer, Handler, SourceAdapters
    folder.mkdir()
    orders, assignments, profile = samples(folder)
    secret = secrets.token_urlsafe(24)
    db = folder / "workspace.sqlite"
    space = Workspace(db, "Workshop", "Pumps")
    space.adapters = SourceAdapters(["Workshop="+str(orders.parent)])
    try:
        for name in ("author", "operator", "reviewer", "reader", "Factory", "North"):
            space.account(name, name if name.islower() else "supplier", "Pumps", secret)
        first = space.store.register(dict(profile, profileId="Earlier costs"), expected=0, actor="author")
        orphan = space.store.enqueue(first["id"], first["revision"], orders, [assignments], actor="author",
                                     scope="Pumps", as_of="2026-12-27T10:00:00Z")
        # A released worker lock on a claimed job represents a process stopped before calculation.
        _, lock = space.store._claim("author", orphan)
        lock.close()
        with LocalServer(("127.0.0.1", 0),Handler) as server:
            server.workspace,server.origin = space, f"http://127.0.0.1:{server.server_port}"
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                cmd = ["node", str(Path(__file__).with_suffix(".cjs")), server.origin, str(folder), language, orphan]
                print("Command",cmd,flush=True)
                result = subprocess.run(cmd,env={**os.environ,"TRAINING_LOGIN":secret},timeout=240)
                print("Node exit",result.returncode,flush=True)
                result.check_returncode()
            finally:
                server.shutdown()
                thread.join()
    finally:
        space.worker.shutdown()
    recovered = Workspace(db, "Workshop", "Pumps")
    try:
        jobs = recovered.jobs()
        assert len(jobs) == 2
        states = {row["id"]:recovered.store.status(row["id"]) for row in jobs}
        assert states[orphan]["state"] == "queued"
        final, = [state for key,state in states.items() if key != orphan]
        events = [item["kind"] for item in final["events"]]
        assert final["state"] == "completed" and events.count("completed")==1
        for kind in ("queued", "cancelled", "cancel_undone", "running"):
            assert events.count(kind) == 1
        decisions = [item["detail"]["decision"] for item in final["events"] if item["kind"]=="review"]
        assert decisions == ["changes_requested", "verified"]
        deliveries = recovered.sources.list_deliveries("Workshop", "Pumps")
        templates = recovered.templates.catalog()
        issues = recovered.issues.access(recovered.get_account("reader"))
        assert len(templates)==len(deliveries)==1
        assert sorted(row["version"] for row in issues)==[2,4]
        assert any(row["state"] == "retired" for row in issues)
        assert recovered.issues.access(recovered.get_account("Factory")) == []
        write(folder/"reopened.json",dict(jobs=states,deliveries=deliveries,templates=templates,issues=issues))
    finally:
        recovered.worker.shutdown()


def main(runtime, target):
    root = Path(__file__).resolve().parents[1]
    assert runtime.is_relative_to(root / ".local") and target.is_relative_to(root / ".local")
    inventory = runtime/"checksums.json"
    for path, digest in json.loads(inventory.read_bytes()).items():
        assert sha256((runtime/path).read_bytes()).hexdigest()==digest
        if path.startswith("src/tectum/audit/"):
            assert (runtime/path).read_bytes()==(root/path).read_bytes()
    sys.path.insert(0,str(runtime/"src"))
    os.environ["PYTHONPATH"]=str(runtime/"src")
    target.mkdir()
    for language in ("en","ru"):
        exercise(target/language,language)
    actions=[]
    for language in ("en","ru"):
        actions.extend(json.loads((target/language/"actions.json").read_bytes()))
    write(target/"actions.json",actions)
    print("Recorded",len(actions),"routes",len({(r["method"],r["path"],r["command"]) for r in actions}),
          "inventory",sha256(inventory.read_bytes()).hexdigest())


if __name__=="__main__":
    main(*[Path(value).resolve() for value in sys.argv[1:]])
