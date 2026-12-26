"""AU-5 scoped TemplateRegistry tests: migration, isolation, CLI and permissions."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import pytest

from tectum.audit import TemplateError, TemplateRegistry, template_sha256
from tectum.audit.sources import LocalFiles, SourceRegistry
from tectum.audit.template_cli import main
from tectum.audit.web import Workspace


ROOT = Path(__file__).resolve().parents[3]
OLD_SCHEMA = """
CREATE TABLE extraction_template (
    id TEXT NOT NULL,
    version TEXT NOT NULL,
    body TEXT NOT NULL,
    sha TEXT NOT NULL,
    actor TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (id, version)
);
"""


def template():
    return json.loads((ROOT / "tests" / "fixtures" / "audit-v1" / "au5-json" /
                       "equipment-power-1.0.0.json").read_text(encoding="utf-8"))


DOCUMENT = {"kind": "delivery", "facts": [
    {"source": "equipment", "field": "power", "subject": "EQ-01",
     "value": "110", "unit": "kW", "cell": "D2"},
]}


def write_legacy_database(path, value):
    body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with sqlite3.connect(path) as connection:
        connection.executescript(OLD_SCHEMA)
        connection.execute(
            "INSERT INTO extraction_template(id,version,body,sha,actor,at) VALUES (?,?,?,?,?,?)",
            (value["id"], value["version"], body, sha256(body.encode("utf-8")).hexdigest(),
             "legacy-actor", "2026-01-01T00:00:00+00:00"),
        )


def add_source(root, project, scope):
    folder = root / "originals"
    raw = json.dumps(DOCUMENT).encode("utf-8")
    path = folder / "R1" / "payload.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    descriptor = {
        "format": "audit-source-1", "project": project, "supplier": "supplier-json",
        "scope": scope, "discipline": "mechanical", "stage": "design",
        "generation": "scope-test", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "payload", "action": "add", "path": "R1/payload.json",
                   "bytes": len(raw), "sha256": sha256(raw).hexdigest()}],
    }
    registry = SourceRegistry(root / "sources.sqlite3")
    receipt = registry.register(json.dumps(descriptor).encode("utf-8"), LocalFiles(folder).open)
    return registry, receipt


def test_old_template_database_is_migrated_into_opened_scope(tmp_path):
    database = tmp_path / "templates.sqlite3"
    write_legacy_database(database, template())
    registry = TemplateRegistry(database, "JSON-01", "equipment")
    stored = registry.get("equipment-power", "1.0.0")
    assert stored["template"] == template()
    assert (stored["project"], stored["scope"]) == ("JSON-01", "equipment")
    assert stored["actor"] == "legacy-actor"
    with sqlite3.connect(database) as connection:
        columns = [row[1] for row in connection.execute("PRAGMA table_info(extraction_template)")]
        assert "project" in columns and "scope" in columns
        assert connection.execute("SELECT COUNT(*) FROM extraction_template").fetchone()[0] == 1
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
        assert "extraction_template_legacy" not in tables
    assert [item["version"] for item in registry.catalog()] == ["1.0.0"]
    assert TemplateRegistry(database, "OTHER-01", "equipment").catalog() == []
    with pytest.raises(TemplateError) as error:
        TemplateRegistry(database, "OTHER-01", "equipment").get("equipment-power", "1.0.0")
    assert error.value.code == "TEMPLATE_NOT_FOUND"


def test_unbound_legacy_open_stays_in_legacy_namespace(tmp_path):
    database = tmp_path / "templates.sqlite3"
    write_legacy_database(database, template())
    legacy = TemplateRegistry(database)
    assert legacy.get("equipment-power", "1.0.0")["project"] == ""
    assert legacy.catalog()[0]["scope"] == ""
    assert TemplateRegistry(database, "JSON-01", "equipment").catalog() == []


def test_template_scope_isolates_catalog_versions_and_same_id(tmp_path):
    database = tmp_path / "templates.sqlite3"
    own = TemplateRegistry(database, "JSON-01", "equipment")
    foreign = TemplateRegistry(database, "OTHER-01", "equipment")
    other_scope = TemplateRegistry(database, "JSON-01", "maintenance")
    original = template()
    receipt = own.register(original, actor="alice")
    assert receipt["created"] is True
    assert (receipt["project"], receipt["scope"]) == ("JSON-01", "equipment")
    assert own.catalog()[0]["sha256"] == template_sha256(original)
    assert foreign.catalog() == [] and other_scope.catalog() == []
    with pytest.raises(TemplateError) as error:
        foreign.get("equipment-power", "1.0.0")
    assert error.value.code == "TEMPLATE_NOT_FOUND"
    assert foreign.versions("equipment-power") == []
    assert other_scope.versions("equipment-power") == []

    changed = deepcopy(original)
    changed["where"]["/field"] = "current"
    foreign_receipt = foreign.register(changed, actor="bob")
    assert foreign_receipt["created"] is True
    assert (foreign_receipt["project"], foreign_receipt["scope"]) == ("OTHER-01", "equipment")
    assert own.get("equipment-power", "1.0.0")["template"] == original
    assert foreign.get("equipment-power", "1.0.0")["template"] == changed
    assert own.catalog()[0]["sha256"] == template_sha256(original)
    assert foreign.catalog()[0]["sha256"] == template_sha256(changed)

    conflicting = deepcopy(original)
    conflicting["where"]["/field"] = "current"
    with pytest.raises(TemplateError) as error:
        own.register(conflicting, actor="alice")
    assert error.value.code == "TEMPLATE_VERSION_CONFLICT"
    assert foreign.register(changed, actor="other-bob")["created"] is False


@pytest.mark.parametrize("arguments", [
    {"project": "P"}, {"scope": "S"}, {"project": "", "scope": "S"},
    {"project": "P", "scope": " "}, {"project": 1, "scope": "S"},
])
def test_template_scope_arguments_must_be_a_nonempty_pair(tmp_path, arguments):
    with pytest.raises(ValueError, match="INVALID_TEMPLATE_SCOPE"):
        TemplateRegistry(tmp_path / "templates.sqlite3", **arguments)


def test_cli_scope_register_versions_get_and_foreign_scope(tmp_path, capsys):
    database = tmp_path / "templates.sqlite3"
    fixture = ROOT / "tests" / "fixtures" / "audit-v1" / "au5-json" / "equipment-power-1.0.0.json"
    assert main(["--db", str(database), "--project", "JSON-01", "--scope", "equipment",
                 "register", str(fixture), "--actor", "operator"]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["created"] is True
    assert (receipt["project"], receipt["scope"]) == ("JSON-01", "equipment")
    assert main(["--db", str(database), "--project", "JSON-01", "--scope", "equipment",
                 "versions", "equipment-power"]) == 0
    assert [item["version"] for item in json.loads(capsys.readouterr().out)] == ["1.0.0"]
    assert main(["--db", str(database), "--project", "OTHER-01", "--scope", "equipment",
                 "versions", "equipment-power"]) == 0
    assert json.loads(capsys.readouterr().out) == []
    assert main(["--db", str(database), "--project", "OTHER-01", "--scope", "equipment",
                 "get", "equipment-power", "1.0.0"]) == 1
    captured = capsys.readouterr()
    assert "TEMPLATE_NOT_FOUND" in captured.err and captured.out == ""
    assert main(["--db", str(database), "--project", "JSON-01",
                 "versions", "equipment-power"]) == 1
    assert "INVALID_TEMPLATE_SCOPE" in capsys.readouterr().err


def test_cli_scoped_extract_refuses_delivery_from_foreign_scope(tmp_path, capsys):
    database = tmp_path / "templates.sqlite3"
    fixture = ROOT / "tests" / "fixtures" / "audit-v1" / "au5-json" / "equipment-power-1.0.0.json"
    templates = TemplateRegistry(database, "JSON-01", "equipment")
    templates.register(template(), actor="operator")
    foreign_sources, foreign_receipt = add_source(tmp_path / "foreign", "OTHER-01", "equipment")
    assert main(["--db", str(database), "--project", "JSON-01", "--scope", "equipment",
                 "extract", "--registry", str(foreign_sources.path),
                 "--delivery", str(foreign_receipt["id"]), "--source", "payload",
                 "--template", "equipment-power", "--version", "1.0.0"]) == 1
    assert "DELIVERY_NOT_FOUND" in capsys.readouterr().err
    own_sources, own_receipt = add_source(tmp_path / "own", "JSON-01", "equipment")
    assert main(["--db", str(database), "--project", "JSON-01", "--scope", "equipment",
                 "extract", "--registry", str(own_sources.path),
                 "--delivery", str(own_receipt["id"]), "--source", "payload",
                 "--template", "equipment-power", "--version", "1.0.0"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["records"][0]["equipment"]["value"] == "EQ-01"


def test_workspace_binds_templates_to_its_project_and_scope(tmp_path):
    workspace = Workspace(tmp_path / "workspace.sqlite3", "JSON-01", "equipment")
    assert (workspace.templates.project, workspace.templates.scope) == ("JSON-01", "equipment")
    workspace.templates.register(template(), actor="author")
    foreign = TemplateRegistry(tmp_path / "workspace.sqlite3", "OTHER-01", "equipment")
    assert foreign.catalog() == []
    assert [item["id"] for item in workspace.templates.catalog()] == ["equipment-power"]
