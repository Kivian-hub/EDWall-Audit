"""Restore a stopped Audit review deployment to a new local profile, with active WAL contents."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from threading import Thread
from time import perf_counter
import json
import shutil
import sqlite3
import subprocess
import sys

runtime, sample, before, out = (Path(arg).resolve() for arg in sys.argv[1:])
root = Path(__file__).resolve().parents[1]
assert before.is_relative_to(root / ".local") and out.is_relative_to(root / ".local")
out.mkdir()
sys.path[:0] = [str(runtime / "src"), str(root.parent / "tools")]
from local_state_snapshot import checksum, take, verify, restore
from tectum.audit.web import Workspace, LocalServer, Handler, Refused
from tectum.audit.server import encode
from tectum.audit.review_support import lookup

checksums = json.loads((runtime / "checksums.json").read_bytes())
for path,digest in checksums.items():
    assert checksum(runtime / path) == digest


def mount(directory):
    config = json.loads((directory / "deployment.json").read_bytes())
    assert config["runtime"] == checksum(runtime / "checksums.json")
    raw = (directory / "policy.json").read_bytes()
    assert sha256(raw).hexdigest() == config["policy"]
    return Workspace(directory / "review.sqlite",config["project"],config["scope"],training_e16=True,
                     expected_manifest_sha256=config["manifest"],inspection_policy=raw)


def expect_denial(action, code):
    try:
        action()
        raise AssertionError("Access unexpectedly allowed")
    except Refused as error:
        assert error.status == code


def summary(space):
    records = space.e16.list()
    assert sorted(r["state"] for r in records) == ["changes_requested","published"]
    details = {r["revision"]: space.e16.get(r["id"]) for r in records}
    assert details["R1"]["decision"]["outcome"] == "changes_requested"
    assert details["R2"]["decision"]["outcome"] == "publish"
    key = details["R2"]["id"]
    with space.store.db() as db:
        accounts = [tuple(r) for r in db.execute("SELECT name, role, scope FROM web_account ORDER BY name")]
    assert not any(row[0] == "reader" for row in accounts)
    return dict(accounts=accounts, reviews=sha256(encode(details).encode()).hexdigest(),
                archive=sha256(space.e16.archive(key)).hexdigest(),
                source=sha256(space.e16.original(key,1)).hexdigest())


@contextmanager
def listener(space):
    with LocalServer(("127.0.0.1",0),Handler) as server:
        server.workspace = space
        server.origin = f"http://127.0.0.1:{server.server_port}"
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server.origin
        finally:
            server.shutdown()
            worker.join()
            space.worker.shutdown(cancel_futures=True)


def run(lang):
    old = before / lang
    folder = out / lang
    source = folder / "stopped"
    target = folder / "restored"
    backup = folder / "snapshot"
    source.mkdir(parents=True)
    database = old / "review.sqlite"
    assert not database.with_name(database.name+"-wal").exists()
    shutil.copyfile(database,source / "review.sqlite")
    shutil.copyfile(sample/"next-policy.json",source/"policy.json")
    policy = json.loads((source/"policy.json").read_bytes())
    config = dict(runtime=checksum(runtime/"checksums.json"),policy=checksum(source/"policy.json"),
                  project=policy["projectId"],scope=policy["scope"],manifest=policy["manifestSha256"])
    (source/"deployment.json").write_text(encode(config),encoding="utf-8")
    log = before.with_suffix(".log").read_text(encoding="utf-8")
    requests = json.loads((old/"result.json").read_bytes())["notes"]
    lines = []
    for item in requests:
        matches = [line for line in log.splitlines() if item["reference"] in line and "Audit review |" in line]
        assert len(matches) == int(item["name"] in ("stale","mismatch"))
        match = lookup(source / "review.sqlite",item["reference"],russian=lang=="ru")
        assert bool(match) == bool(matches)
        if match:
            assert item["reference"] in match
            if item["name"] == "stale":
                assert ("Выгрузка подтверждений" if lang=="ru" else "Download supporting records") in match
            else:
                assert ("Передача на согласование" if lang=="ru" else "Submit for review") in match
        lines.extend(matches)
    (source/"review.log").write_text("\n".join(lines)+"\n",encoding="utf-8")
    files = ["review.sqlite","review.log","deployment.json","policy.json"]
    space = mount(source)
    user = {"name":"reader","password":"Example-only-42"}
    stale = space.login(user)
    reviewer = space.login(user | {"name":"reviewer"})
    assert space.identity(stale)["role"] == "reader"
    # Keep a reader open so the final committed revocation stays in the WAL.
    connection = sqlite3.connect(source/"review.sqlite")
    try:
        connection.execute("BEGIN")
        assert connection.execute("SELECT count(*) FROM web_account WHERE name='reader'").fetchone()[0] == 1
        space.remove("reader")
        expect_denial(lambda: space.identity(stale),401)
        original = summary(space)
        space.worker.shutdown(cancel_futures=True)
        start = perf_counter()
        pin = take(source,files,backup)
        copied = perf_counter()
        inventory = verify(backup,pin)
        assert inventory["review.sqlite"]["includedWal"] is True
    finally:
        connection.close()
    (folder/"inventory-pin.txt").write_text(pin+"\n",encoding="ascii")
    for index, change in enumerate(files+["inventory.json"]):
        wrong = folder / ("damaged-"+str(index+1))
        shutil.copytree(backup,wrong)
        bad = wrong/change if change == "inventory.json" else wrong/"files"/change
        raw = bad.read_bytes()
        bad.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        try:
            restore(wrong,pin,target)
            raise AssertionError("Damaged snapshot restored")
        except ValueError as error:
            print("Refused",change,error)
            assert not target.exists()
    recovery = perf_counter()
    assert restore(backup,pin,target) == inventory
    restored = perf_counter()
    for name in files:
        assert checksum(target/name) == inventory[name]["sha256"]
    updated = mount(target)
    assert not updated.sessions and summary(updated) == original
    expect_denial(lambda: updated.identity(reviewer),401)
    expect_denial(lambda: updated.identity(stale),401)
    expect_denial(lambda: updated.login(user),401)
    scoped = updated.login(user | {"name":"external"})
    expect_denial(lambda: updated.identity(scoped),403)
    assert updated.identity(updated.login(user | {"name":"reviewer"}))["role"] == "reviewer"
    ready = perf_counter()
    with listener(updated) as origin:
        subprocess.run(["node",str(Path(__file__).with_name("check_review_runtime.cjs")),origin,
                        str(folder),lang,"--restored"],check=True,timeout=60)
    for name in ("proof.csv","Agreed-data.zip","original"):
        assert checksum(old/name) == checksum(folder/name)
    return dict(inventory=pin,files=len(files),wal=True,damaged=5,requests=len(lines),
                rows=inventory["review.sqlite"]["rows"],snapshotSeconds=copied-start,
                restoreSeconds=restored-recovery,verifiedSeconds=ready-recovery,
                lastDecision=original["reviews"],archive=original["archive"],csv=checksum(folder/"proof.csv"))


result = {lang:run(lang) for lang in ("en","ru")}
(out/"result.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps(result,indent=2))
