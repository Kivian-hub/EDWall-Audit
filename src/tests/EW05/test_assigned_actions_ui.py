"""Verify Audit assigned workflow UI assets and scoped /api/assignments list RBAC."""
from pathlib import Path
import sqlite3

import pytest

from tectum.audit import assignments


def _make_db():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE stream (id INTEGER PRIMARY KEY, project TEXT, scope TEXT, supplier TEXT, discipline TEXT)")
    db.execute("CREATE TABLE delivery (id INTEGER PRIMARY KEY, stream_id INTEGER, revision TEXT)")
    db.execute("CREATE TABLE web_account (name TEXT PRIMARY KEY, role TEXT, scope TEXT, salt BLOB)")
    assignments.initialize(db)
    db.execute("INSERT INTO stream VALUES (1, 'P1', 'DS', 'ORG', 'VA')")
    db.execute("INSERT INTO delivery VALUES (1, 1, '00')")
    for name, role, scope in (
        ("owner", "R05", "DS"),
        ("admin", "R17", "DS"),
        ("author", "R01", "DS"),
        ("other", "R05", "OTHER"),
    ):
        db.execute("INSERT INTO web_account VALUES (?, ?, ?, ?)", (name, role, scope, b"secret-salt"))
    return db


def test_assigned_actions_asset_wired():
    root = Path(__file__).resolve().parents[2] / "tectum" / "audit"
    assert (root / "web_assets" / "assigned_actions.js").is_file()
    from tectum.audit.web_resources import workspace_script
    assert 'src="/workspace.js"' in (root / "web_assets" / "index.html").read_text("utf-8")
    assert (root / "web_assets" / "assigned_actions.js").read_bytes() in workspace_script()
    from tectum.audit.web import RESOURCES
    assert RESOURCES["/assigned_actions.js"] == ("assigned_actions.js", "text/javascript")
    assert RESOURCES["/epc_intake.js"] == ("epc_intake.js", "text/javascript")


def test_assignments_list_scoped_and_rbac_enforced():
    db = _make_db()
    r05 = {"name": "owner", "role": "R05", "scope": "DS", "salt": b"secret-salt", "epoch": 0}
    r17 = {"name": "admin", "role": "R17", "scope": "DS", "salt": b"secret-salt", "epoch": 0}
    r01 = {"name": "author", "role": "R01", "scope": "DS", "salt": b"secret-salt", "epoch": 0}
    data = assignments.policy(db, r05, {"action": "list"})
    assert [a["name"] for a in data["accounts"]] == ["author", "owner", "admin"]
    assert all("salt" not in a for a in data["accounts"])
    assert assignments.policy(db, r17, {"action": "list"})["accounts"] == data["accounts"]
    with pytest.raises(PermissionError):
        assignments.policy(db, r01, {"action": "list"})
