"""Unit checks for source provenance. No live account or delivery is used."""
import json
from types import SimpleNamespace

import pytest
from tectum.audit.inspection_drawings import drawing_index
from tectum.audit.inspection_sources import coverage, position, sheet
from tectum.audit.named_intake import configure
from tectum.audit.register_inspection import scan_serial, tag_reading


def test_ocr_keeps_literal_and_requires_consensus_and_known_identity():
    tag = "01-10-CW-PT-472"
    item = dict(text="01-10-Си-РТ-472", readings=["01-190-CW-PT-472", "901-10-CW-PT-472"], x=20)
    assert tag_reading(item) == tag
    assert tag_reading(dict(item, readings=["01-10-CW-PT-472", "01-10-CV-PT-472"])) is None
    assert tag_reading(dict(item, readings=[tag, "0110-CW-PT-472"])) is None
    obj = dict(id="X-T1", eqattrs={})
    proof, pending = {}, []
    data = dict(words=[item, {"text": "SN-100-01"}], width=900, height=650)
    scan_serial("scan.pdf", 3, data, {tag: obj}, {}, None, pending, proof)
    read = proof["X-T1"]["scan"]["tag"]
    assert read["text"] == tag and read["literal"] == item["text"] and read["x"] == 20
    assert not pending and "literal" not in data["words"][0]
    scan_serial("scan.pdf", 3, data, {}, {}, None, pending, {})
    assert pending[0]["reason"] == "OCR"


def test_only_exact_tags_and_distinct_revisions():
    docs = [{"Название": "Опросный лист", "Номер": "A", "Редакция": r, "Файл": r+".pdf"}
            for r in ("00", "01")]
    hits = drawing_index(docs, [["X-23B X-23-1", "X-23"], ["ЯX-23", "X-23 X-23"]],
                         {"objects": [dict(tag="X-23", id="X-T1")]})
    assert [(v["revision"], v["page"]) for v in hits["X-T1"]] == [("00", 2), ("01", 2)]
    report = dict(drawings=hits, sources={}, project="X")
    assert sheet(lambda _: b"original", report, "X-T1", 1)["source"] == "01.pdf"
    for key, kind in [("Y-T1", 1), ("X-T1", -1), ("X-T1", True), ("X-T1", 2), ("X-T1", "other.pdf")]:
        with pytest.raises(PermissionError):
            sheet(lambda _: pytest.fail("unexpected access"), report, key, kind)


def test_ambiguous_equipment_and_unregistered_candidate():
    rows = {
        "Tags.csv": "ID;Тег;Код;Модуль\nX-1;T1;T;M01\nX-2;T2;T;M02",
        "Equipment.csv": "ID;Изделие;Тег;Код\nX-1;EQ1;T1;P\nX-2;EQ1;T2;P",
        "Links.csv": "Проект;Откуда;Куда\nX;T1;EQ1\nX;T2;EQ1\nY;T1;EQ1",
        "Masks.csv": "Код;Пример\nP;EQ1",
    }
    def load(name):
        return rows[name.split("/")[-1]].encode()
    issue = dict(object="X-3", rule="Нет в реестре", field="Тег", expected="T3")
    report = dict(sources={}, project="X", batches=[dict(items=[issue])])
    assert position(load, report, "EQ1")["matches"] == 2
    assert position(load, report, "Y-1")["matches"] == 0
    assert position(load, report, "T3")["candidate"] == "T3"
    assert not position(load, report, "T3")["records"]
    found = position(load, report, "X-1")
    assert [r["Откуда"] for r in found["links"]] == ["T1"]
    assert [r["Откуда"] for r in found["ambiguous"]] == ["T2"]


def test_identity_columns_not_attributes():
    row = {"Код": "P", "ID": "X", **{f"A{i}": "0" if i % 2 else " " for i in range(1,9)}}
    assert coverage([row])["P"] == dict(half=1, records=1, filled=4, applicable=8)


def test_server_catalog_rejects_ambiguous_or_unpinned_entries(tmp_path):
    (tmp_path / "ME").mkdir()
    app = SimpleNamespace(store=SimpleNamespace(path=tmp_path / "audit.db"), presentations={})
    path = tmp_path / "catalog.json"
    entry = dict(name="ME", actor="X-R03", sha256="a"*64)
    for invalid in ([entry, entry], [dict(entry, name="..")], [dict(entry, sha256="")]):
        path.write_text(json.dumps(invalid))
        with pytest.raises(PermissionError):
            configure(app, path)
        assert not app.presentations
    path.write_text(json.dumps([entry]))
    configure(app, path)
    assert app.presentations["ME"][:2] == ("X-R03", "a"*64)


def test_receipts_are_pinned_local_and_only_for_current_owner(tmp_path):
    from base64 import b64encode
    from hashlib import sha256
    from secrets import token_urlsafe
    from tectum.audit.named_intake import perform
    from tectum.audit.web import Workspace

    folder = tmp_path / "inbox"
    folder.mkdir()
    data = b"ID;Tag\n1;EXAMPLE\n"
    (folder / "Tags.csv").write_bytes(data)
    source = dict(id="Tags", path="Tags.csv", action="add", bytes=len(data), sha256=sha256(data).hexdigest())
    raw = json.dumps(dict(format="audit-source-1", project="NPS", scope="DS", supplier="A", discipline="ALL",
                          stage="CHECK", revision="00", generation="1", mode="full", previous=None,
                          fullBase=None, rowTables=[], files=[source])).encode()
    catalog = tmp_path / "catalog.json"
    pin = sha256(raw).hexdigest()
    catalog.write_text(json.dumps([dict(name="inbox", actor="NPS-R03", sha256=pin)]))
    ws = Workspace(tmp_path / "unit.db", "NPS", "DS")
    for account in ("R03", "R05", "R17"):
        ws.account("NPS-" + account, account, "DS", token_urlsafe(20))
    owner = ws.get_account("NPS-R05")
    registrar = ws.get_account("NPS-R03")
    read = dict(action="receipts")
    with pytest.raises(PermissionError):
        perform(ws, owner, read)
    configure(ws, catalog)
    assert not perform(ws, owner, read)["receipts"]
    event = perform(ws, registrar, dict(action="register", adapter="inbox", descriptor=b64encode(raw).decode()))["event"]
    assert perform(ws, owner, read)["receipts"] == [dict(event=event, sources=["Tags"])]
    for invalid in [registrar, ws.get_account("NPS-R17"), dict(owner, scope="OTHER"), dict(owner, salt=b"old"),
                    dict(owner, epoch=owner["epoch"] + 1)]:
        with pytest.raises(PermissionError):
            perform(ws, invalid, read)
    ws.project = "KOT"
    assert not perform(ws, owner, read)["receipts"]
    ws.project = "NPS"
    for invalid in [("KOT-R03", pin), ("NPS-R03", "f" * 64)]:
        ws.intake_pins["inbox"] = invalid
        assert not perform(ws, owner, read)["receipts"]
