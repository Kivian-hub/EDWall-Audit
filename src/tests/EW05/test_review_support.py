"""Server refusals persist without personal information or original input."""

from contextlib import closing
from http.client import HTTPConnection
import json
import sqlite3
from threading import Thread

import pytest

from tectum.audit import review_support as journal
from tectum.audit.web import Handler, LocalServer, Workspace


def test_restart_and_locked_store_keep_response(tmp_path, capsys):
    database = tmp_path / "test #1.sqlite"
    path = "/api/e16/" + "a"*64 + "/review"
    for attempt in range(2):
        with LocalServer(("127.0.0.1", 0), Handler) as server:
            server.workspace = Workspace(database, "Site", "Area")
            server.origin = f"http://127.0.0.1:{server.server_port}"
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                def request(route):
                    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as client:
                        client.request("POST", route, b'{"reason":"PERSONAL"}', {"Origin":server.origin})
                        reply = client.getresponse()
                        assert reply.status == 401 and json.loads(reply.read()) == {"error":"SIGN_IN_REQUIRED"}
                        return reply.getheader("Audit-Reference")
                if not attempt:
                    reference = request(path)
                    assert journal.REFERENCE.fullmatch(reference)
                    request("/api/e16/PRIVATE?file=D:/PERSONAL")
                else:
                    with server.workspace.store.db(write=True):
                        assert request(path) is None
                    assert "Record a decision" in journal.lookup(database, reference)
                    assert "Сохранение решения" in journal.lookup(database, reference, russian=True)
                    with server.workspace.store.db() as db:
                        assert len(db.execute("SELECT * FROM web_review_refusal").fetchall()) == 2
                        assert db.execute("SELECT count(*) FROM e16_review").fetchone()[0] == 0
                        assert "PRIVATE" not in str(list(map(tuple,db.execute("SELECT * FROM web_review_refusal"))))
            finally:
                server.shutdown()
                thread.join()
                server.workspace.worker.shutdown()
    logged = capsys.readouterr().err
    assert reference in logged and "PERSONAL" not in logged and "PRIVATE" not in logged


def test_retention_collision_and_missing_database(tmp_path, monkeypatch):
    db = tmp_path / "training.sqlite"
    with pytest.raises(sqlite3.Error):
        journal.lookup(db, "000001-000001-000001")
    assert not db.exists()
    with closing(sqlite3.connect(db)) as connection:
        journal.initialize(connection)
    monkeypatch.setattr(journal, "LIMIT", 2)
    monkeypatch.setattr(journal, "randbelow", lambda _: 1)
    first = journal.record(db, "source", "access")
    assert journal.record(db, "send", "file") is None
    assert "Download the original" in journal.lookup(db, first)
    for n in (2,3):
        monkeypatch.setattr(journal, "randbelow", lambda _, number=n: number)
        last = journal.record(db, "issue", "size")
    assert journal.lookup(db, first) is None
    assert "Download agreed data" in journal.lookup(db, last)
    assert journal.lookup(db, last + " ") is None
    with pytest.raises(ValueError):
        journal.record(db, "PRIVATE", "failed")
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.execute("UPDATE web_review_refusal SET reason='PRIVATE'")
    with pytest.raises(ValueError, match="Invalid support record"):
        journal.lookup(db, last)
