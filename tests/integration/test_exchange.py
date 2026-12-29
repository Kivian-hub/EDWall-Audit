"""Exercise the same authenticated, transactional routes the browser uses."""

from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from hashlib import sha256
from http.client import HTTPConnection, IncompleteRead
import json
from secrets import token_urlsafe
import shutil
from threading import Thread

import pytest

from tectum.audit.web import Handler, LocalServer, Workspace


def package(kind="E10", *, package_id="Model", model="M-7", element="G1", field="elementId", pin=None, **changes):
    if kind == "E10":
        payload = {"modelRevision": model, "snapshot": {"elementCount": 1},
                   "objects": [{field: element, "value": "110.00"}]}
    else:
        payload = {"snapshot": {"modelRevision": model, "snapshotSha256": pin},
                   "links": [{"elementId": element, "objectId": "Pump", "actorId": "operator",
                              "reason": "New candidate", "status": "candidate"}]}
    raw = json.dumps(payload).encode()
    manifest = dict(schemaVersion="0.1.0", profileVersion="0.1.0", payloadVersion="0.1.0",
                    kind="model-facts" if kind == "E10" else "links", producer="edwall-3d", purpose=kind,
                    projectId="Training", scope="Pumps", packageId=package_id, revision="R7",
                    createdAt="2026-12-23T20:00:00Z", inputs=[], completeness="complete",
                    limitations=[], synthetic=True,
                    files=[dict(path="data/payload.json", bytes=len(raw), sha256=sha256(raw).hexdigest())])
    manifest.update(changes)
    return dict(kind=kind, manifest=b64encode(json.dumps(manifest).encode()).decode(),
                files={"data/payload.json": b64encode(raw).decode()})


@contextmanager
def running(db, *, training=True, handler=Handler):
    space = Workspace(db, "Training", "Pumps", training_e16=training)
    with LocalServer(("127.0.0.1", 0), handler) as http:
        http.workspace = space
        http.origin = f"http://127.0.0.1:{http.server_port}"
        worker = Thread(target=http.serve_forever, kwargs={"poll_interval": 0.02})
        worker.start()

        def send(token, body=None, route="inbound"):
            with closing(HTTPConnection("127.0.0.1", http.server_port, timeout=10)) as client:
                client.request("POST" if body is not None else "GET", "/api/" + route,
                               None if body is None else json.dumps(body),
                               {"Content-Type": "application/json", "Origin": http.origin,
                                "Cookie": "audit_session=" + token})
                result = client.getresponse()
                return result.status, json.loads(result.read())

        try:
            yield space, send
        finally:
            http.shutdown()
            worker.join()
            space.worker.shutdown()


def sign_in(space, name="writer", role="author", scope="Pumps"):
    password = token_urlsafe(26)
    space.account(name, role, scope, password)
    return space.login({"name": name, "password": password})


def preview(send, token, original):
    status, result = send(token, original, "inbound/preview")
    assert status == 200 and result["approval"] is False
    return original | {key: result[key] for key in ("expectedGeneration", "previewId")}


def test_exchange_retains_receipt_on_restart_and_database_copy(tmp_path):
    db, copy = tmp_path / "work.db", tmp_path / "copy.db"
    with running(db) as (space, send):
        token = sign_in(space)
        original = package()
        assert send(token, original) == (400, {"error": "PREVIEW_REQUIRED"})
        body = preview(send, token, original)
        assert send(token)[1]["receipts"] == []
        assert send(token, body | package(element="G9")) == (400, {"error": "PREVIEW_REQUIRED"})
        status, result = send(token, body)
        assert status == 201 and result["receipt"]["approval"] is False
        assert result["receipt"]["manifestSha256"] == sha256(b64decode(original["manifest"])).hexdigest()
    shutil.copyfile(db, copy)
    with running(copy) as (space, send):
        # A new account salt requires a new preview, not a second registration.
        token = sign_in(space)
        again = preview(send, token, original)
        status, duplicate = send(token, again)
        assert status == 200 and duplicate["duplicate"] and duplicate["receipt"] == result["receipt"]
        assert send(token, again | package(element="G9")) == (409, {"error": "IDEMPOTENCY_CONFLICT", "generation": 1})
        assert send(token, route="inbound?kind=E10&packageId=Model&revision=R7") == (200, original)
        state = send(token)[1]
        assert state["generation"] == 1 and state["receipts"] == [result["receipt"]]
        assert [row["result"] for row in state["events"]] == ["conflict", "duplicate", "registered"]
        with space.store.db() as conn:
            assert conn.execute("SELECT count(*) FROM e16_review").fetchone()[0] == 0
    with running(copy, training=False) as (space, send):
        token = sign_in(space)
        assert send(token)[1]["receipts"] == []
        assert send(token, original, "inbound/preview")[0] == 403
    with pytest.raises(ValueError, match="WORKSPACE_MISMATCH"):
        Workspace(copy, "Other", "Pumps")


def test_exchange_serializes_duplicate_and_stale_commands(tmp_path):
    with running(tmp_path / "journal.db") as (space, send):
        token = sign_in(space)
        commands = [preview(send, token, package(package_id=name)) for name in ("Alpha", "Beta")]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda command: send(token, command), commands))
            assert sorted(code for code, _ in results) == [201, 409]
            assert any(item.get("error") == "STALE_REVISION" for _, item in results)
            next_body = preview(send, token, package(package_id="Gamma"))
            duplicates = list(pool.map(lambda command: send(token, command), [next_body, next_body]))
            assert sorted(code for code, _ in duplicates) == [200, 201]
            assert duplicates[0][1]["receipt"] == duplicates[1][1]["receipt"]
        assert len(send(token)[1]["receipts"]) == 2


def test_interrupted_reply_keeps_one_receipt_and_safe_log(tmp_path, capsys):
    class Interrupted(Handler):
        def send(self, status, *args, **kwargs):
            if self.path != "/api/inbound" or status != 201:
                return super().send(status, *args, **kwargs)
            writer = self.wfile

            class StopAfterHeaders:
                def write(self, raw):
                    if raw.startswith(b"HTTP/"):
                        return writer.write(raw)
                    raise ConnectionAbortedError("private location")

            try:
                self.wfile = StopAfterHeaders()
                return super().send(status, *args, **kwargs)
            finally:
                self.wfile = writer

    with running(tmp_path / "journal.db", handler=Interrupted) as (space, send):
        token = sign_in(space)
        command = preview(send, token, package())
        with pytest.raises(IncompleteRead):
            send(token, command)
        status, result = send(token, command)
        assert status == 200 and result["duplicate"]
        assert send(token)[1]["receipts"] == [result["receipt"]]
    log = capsys.readouterr().err
    assert "Reply interrupted. Ответ прерван." in log
    assert all(word not in log for word in ("Traceback", "private location", "request | 500", token))


def test_exchange_checks_project_scope_roles_and_revocation(tmp_path):
    class Revoke(Handler):
        def read_upload(self, **kwargs):
            data = super().read_upload(**kwargs)
            if self.path == "/api/inbound":
                self.server.workspace.remove("writer")
            return data

    with running(tmp_path / "journal.db", handler=Revoke) as (space, send):
        author = sign_in(space)
        for role in ("reviewer", "reader", "operator", "supplier"):
            token = sign_in(space, role, role)
            assert send(token, package(), "inbound/preview")[0] == 403
            assert send(token, package())[0] == 403
            assert send(token)[0] == (200 if role in ("reviewer", "reader") else 403)
            assert send(token, route="inbound?kind=E10&packageId=Model&revision=R7")[0] == 403
        for item in (package(projectId="Other"), package(scope="Other")):
            assert send(author, item, "inbound/preview")[0] == 403
        assert send(sign_in(space, "outside", scope="Other"))[0] == 403
        assert send(author, preview(send, author, package())) == (403, {"error": "ACCESS_DENIED"})
        assert send(author)[0] == 401
        assert send(sign_in(space))[1]["receipts"] == []


def test_exchange_requires_matching_model_without_promoting_candidates(tmp_path):
    with running(tmp_path / "journal.db") as (space, send):
        token = sign_in(space)
        source = package()
        pin = sha256(b64decode(source["manifest"])).hexdigest()
        links = package("E14", package_id="Links", pin=pin)
        assert send(token, links, "inbound/preview") == (400, {"error": "SNAPSHOT_REQUIRED"})
        assert send(token, preview(send, token, source))[0] == 201
        for changes in ({"model": "wrong"}, {"element": "missing"}):
            invalid = package("E14", package_id="Links", pin=pin, **changes)
            assert send(token, invalid, "inbound/preview")[0] == 400
        assert send(token, links | {"files": source["files"]}, "inbound/preview")[0] == 400
        status, response = send(token, preview(send, token, links))
        assert status == 201 and response["receipt"]["candidates"] == 1
        assert response["receipt"]["dependencies"] == 1
        assert response["receipt"]["approval"] is False and response["receipt"]["snapshotSha256"] == pin
        assert send(token, route="inbound?kind=E14&packageId=Links&revision=R7") == (200, links)
        other = package(package_id="Facts", field="id")
        status, result = send(token, preview(send, token, other))
        assert status == 201 and result["receipt"]["withoutElement"] == 1
        invalid = package("E14", package_id="WrongLinks", pin=result["receipt"]["manifestSha256"])
        assert send(token, invalid, "inbound/preview")[0] == 400
