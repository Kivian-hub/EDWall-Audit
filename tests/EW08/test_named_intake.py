"""Product boundaries for the addressed desktop intake and reinspection workflow."""
from base64 import b64encode
from hashlib import sha256
from secrets import token_hex

import pytest

from tectum.audit import assignments, followup, named_intake, supply_review
from tectum.audit.web import Workspace


def test_protected_intake_and_reopen(tmp_path):
    project = "PLANT"
    w = Workspace(tmp_path / "local.db", project, "DS")
    try:
        for role in ("R01","R03","R05"):
            w.account(role,role,"DS",token_hex(16))
        raw = b"ID;tag\r\n1;HV-111\r\n"
        (tmp_path / "a.csv").write_bytes(raw)
        manifest = dict(format="audit-source-1",project=project,scope="DS",supplier="A",
                        discipline="VA",stage="CHECK",revision="01",generation="1",mode="full",
                        previous=None,fullBase=None,rowTables=[],files=[dict(
                            id="sheet",action="add",path="a.csv",bytes=len(raw),sha256=sha256(raw).hexdigest())])
        descriptor = assignments.dumps(manifest).encode()
        alias = named_intake.stage(w,tmp_path,descriptor,"R03")
        form = dict(action="register",adapter=alias,descriptor=b64encode(descriptor).decode())
        invoke = lambda role, data: named_intake.perform(w,w.get_account(role),data)
        with pytest.raises(PermissionError):
            invoke("R01",form)
        with pytest.raises(PermissionError):
            invoke("R03",dict(form,descriptor=b64encode(descriptor+b" ").decode()))
        delivery = invoke("R03",form)
        with pytest.raises(PermissionError):
            invoke("R03",form)
        area = dict(project=project,organization="A",contract="C",discipline="VA",module="M01",
                    package="PK",revision="01",status="submitted",object_type="document",object_id="D")
        binding = dict(action="bind",delivery=delivery["id"],author="R01",source="sheet",area=area,
                       details={},parent=delivery["event"]["id"])
        for role,body in [("R03",binding),("R05",dict(binding,parent="unknown")),
                          ("R05",dict(binding,area=dict(area,project="other")))]:
            with pytest.raises(PermissionError):
                invoke(role,body)
        saved = invoke("R05",binding)
        assert saved["actor"]=="R05" and delivery["event"]["actor"]=="R03"
        w.account("R17","R17","DS",token_hex(16))
        owner, operator = w.get_account("R05"), w.get_account("R17")
        with w.store.db(write=True) as db:
            grant = assignments.policy(db, owner, dict(action="approve",subject="R01",ref=saved["ref"],
                                                       fields=["id"],actions=["card"]))
            assignments.policy(db,operator,dict(action="apply",id=grant["id"]))
            assignments.policy(db,operator,dict(action="revoke",id=grant["id"]))
            restore = dict(action="restore",id=grant["id"])
            with pytest.raises(PermissionError):
                assignments.policy(db,owner,restore)
            with pytest.raises(PermissionError):
                assignments.policy(db,operator,dict(restore,actions=["card","export"]))
            restored = assignments.policy(db,operator,restore)
            assert restored["actions"]==["card"] and restored["id"]!=grant["id"]
            with pytest.raises(PermissionError):
                assignments.policy(db,operator,restore)
        person = w.get_account("R01")
        with w.store.db() as db:
            rows = assignments.listing(db,person,"card")
            assignments.present_links(db,person,rows)
            assert len(rows)==1 and rows[0]["ref"]!=saved["ref"]
            with pytest.raises(PermissionError):
                assignments.resolve_link(db,person,saved["ref"])
            assert assignments.resolve_link(db,person,rows[0]["ref"])==saved["ref"]
    finally:
        w.worker.shutdown()
    reopened = Workspace(tmp_path / "local.db",project,"DS")
    try:
        with reopened.store.db() as db:
            assert [r[0] for r in db.execute("SELECT id FROM named_intake ORDER BY rowid")]==[binding["parent"],saved["id"]]
    finally:
        reopened.worker.shutdown()


def test_reinspection_addresses_missing_callout():
    batch, src = "P-REG", "04_Design/P-7012.pdf"
    record = dict(id="original",source=src,sha256="a"*64,field="tag",object="T",location="1")
    original = dict(batches=[dict(batch=batch,items=[record])])
    returns = {batch:dict(actor="P-R02",recipient="P-R01-CV-M01",ref="assigned",id="old")}
    def check(text):
        return followup.check_drawing_returns(original,returns,{src:b"new"},{src:[text,"01-PS-1"]},
                                              {"T":{"Тег":"01-PS-1"}},{src:src})
    assert check("01-PS-1  ")==[]
    for text in ("01-PS-10","01-РS-1",""):
        failed, = check(text)
        assert failed["id"]=="original" and failed["pagesFound"]==[2]
        assert failed["recipient"]=="P-R01-CV-M01" and failed["parent"]=="old"


def test_batch_read_does_not_hide_a_broken_pdf(monkeypatch):
    docs = {"contracts/a":b"1","contracts/b":b"2"}
    def read(*args,documents):
        if len(documents)>1 or b"unreadable" in documents:
            raise ValueError("INVALID_PDF_REVIEW")
        return documents
    monkeypatch.setattr(supply_review.pdf_inbox,"browser",lambda: "local")
    monkeypatch.setattr(supply_review.pdf_inbox,"analyze",read)
    assert supply_review.read_documents(docs,["a","b"])=={"a":b"1","b":b"2"}
    docs["contracts/b"]=b"unreadable"
    with pytest.raises(ValueError,match="INVALID_PDF_REVIEW"):
        supply_review.read_documents(docs,["a","b"])


def test_contractor_comparison_uses_immutable_business_keys(monkeypatch):
    from tectum.audit import ds_clarification as review
    columns = "Строка;ID;Выпуск;Редакция;Значение\n"
    files = {"Release_00.csv": (columns+"P-S1;P-T1;2026-09-15;00;\n").encode(),
             "Release_01.csv": (columns+"P-S1;P-T1;2026-10-21;01;32\n").encode()}
    monkeypatch.setattr(review,"original_files",lambda db,delivery:files)
    result = review.compare_releases(None,{"delivery":1},"P")
    assert result["changes"]==[dict(row="P-S1",field="Значение",before="",after="32")]
    with pytest.raises(PermissionError):
        review.compare_releases(None,{"delivery":1},"other")
    files["Release_01.csv"] = files["Release_01.csv"].replace(b"P-T1",b"P-T2")
    with pytest.raises(PermissionError):
        review.compare_releases(None,{"delivery":1},"P")
