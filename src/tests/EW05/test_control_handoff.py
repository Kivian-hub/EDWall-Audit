"""The employee behind two functions cannot approve their own issue."""
from contextlib import contextmanager
import pytest
from tectum.audit import assignments, control_review, web


def test_same_employee_is_not_an_independent_reviewer(tmp_path):
    with closing_workspace(tmp_path) as ws:
        from tectum.audit.training_setup import enrol
        enrol(ws, "Q-Author R01 Alex\nQ-Temp R02 Alex\nQ-Other R02 Brook")
        with ws.store.db() as db:
            assert assignments.same_employee(db, "Q-Author", "Q-Temp")
            assert not assignments.same_employee(db, "Q-Author", "Q-Other")
            assert assignments.same_employee(db, "Q-Author", "Q-Author")
            with pytest.raises(PermissionError):
                control_review.independent(db, "Q-Author", "Q-Temp")
            control_review.independent(db, "Q-Author", "Q-Other")
        assert ws.get_account("Q-Temp")["role"] == "R02"
        with pytest.raises((PermissionError,ValueError)):
            enrol(ws,"Q-Author R02 Charlie")


def test_roster_rejects_incomplete_or_duplicate_entries_before_enrolling(tmp_path):
    from tectum.audit.training_setup import enrol
    with closing_workspace(tmp_path) as ws:
        for bad in ("Q-1 R01 a\nQ-1 R02 b","Q-1 R01 a\nQ-2 R26 c","Q-1 R02 a\nQ-3 R02","OTHER-1 R01 X"):
            with pytest.raises((PermissionError,ValueError)):
                enrol(ws,bad)
            assert ws.get_account("Q-1") is None


def test_document_issue_requires_correct_role_and_previous_receipt(tmp_path):
    from base64 import b64encode
    from io import BytesIO
    from zipfile import ZipFile
    from tectum.audit.training_setup import enrol
    from tectum.audit.control_delivery import route
    with closing_workspace(tmp_path) as ws:
        enrol(ws, "Q-1 R01 A\nQ-2 R02 B\nQ-5 R05 C\nQ-Access R05 D\nQ-17 R17 E")
        def call(who, **data):
            return route(ws, ws.get_account("Q-"+who), data)
        archive=BytesIO()
        with ZipFile(archive,"w") as z:
            z.writestr("readme","test")
        req=dict(action="assign",number="Q-10-MP-4368-8101",revision="00",author="Q-1",reviewer="Q-2",
                 delegate="",approver="Q-5",reason="Review original",policy=b64encode(assignments.dumps(
                     dict(schema="edwall.standard.range/1",projectId="Q",recipient="Audit",purpose="E02",
                          revision="1.1",versions=[dict(revision="1.1",effective="2026-09-01"),
                                                   dict(revision="1.1a",effective="2026-10-20")])).encode()).decode(),
                 rules=b64encode(archive.getvalue()).decode())
        with pytest.raises(PermissionError):
            call("1", **req)
        with pytest.raises(PermissionError):
            call("Access", **dict(req,revision="01"))
        with pytest.raises(PermissionError):
            call("Access", **dict(req,approver="Q-Access"))
        with pytest.raises(PermissionError):
            call("Access", **dict(req,number="OTHER-10-MP-4368-8101"))
        call("Access", **req)
        assert call("Access",action="list")["issues"][0]["edition"]=="1.1a"
        with pytest.raises(PermissionError):
            call("Access", **req)


def test_rule_uses_issue_date_not_order_or_header():
    from tectum.audit.control_delivery import editions, applicable
    old=dict(revision="1.1",effective="2026-09-01")
    latest=dict(revision="1.1a",effective="2026-10-20")
    policy=dict(schema="edwall.standard.range/1",projectId="Q",recipient="Audit",
                purpose="E02",revision="1.1",versions=[latest,old])
    rules=editions(policy,"Q")
    assert applicable(rules,"2026-10-19")==old
    assert applicable(rules,"2026-10-20")==latest
    for stamp in ("2026-08-31","2026-09-31","20261020"):
        with pytest.raises(PermissionError):
            applicable(rules,stamp)
    for bad in (dict(projectId="X"),dict(revision="ghost"),dict(versions=[]),
                dict(versions=[old,dict(latest,effective=old["effective"])]),
                dict(versions=[old,dict(latest,revision="1.1")])):
        with pytest.raises(PermissionError):
            editions(dict(policy,**bad),"Q")


def test_decision_requires_exact_current_source_and_complete_pages():
    from tectum.audit.control_review import inspected
    proof=dict(sha256="ab"*32,pages=[1,2])
    assert inspected(proof,"ab"*32,2)==[1,2]
    for invalid in (None,{},dict(proof,sha256="ba"*32),dict(proof,pages=[1]),
                    dict(proof,pages=[1,1]),dict(proof,pages=[True,2])):
        with pytest.raises(PermissionError):
            inspected(invalid,"ab"*32,2)


def test_control_extract_keeps_sheet_revision_and_distinguishes_new_repeated():
    from tectum.audit.analytics import extract
    from tectum.audit.personal_views import control_extract
    line=dict(line="L03",tag="AA-HV- 7003",revision="1.1",page=1,recipient="V01",dn="80",unit="мм",
              date="2026-09-20",code="HV",errors=["MASK","DN"],repeated=["MASK"],new=["DN"],resolved=["unit"])
    data=control_extract(dict(number="QA-8101",revision="01",status="returned",actor="Q-2",
                              sourceSha256="aa"*32,lines=[line]))
    _,rows=extract(data)
    assert len(rows)==1
    row=rows[0][1]
    assert (row["Revision"],row["Standard"],row["Row"],row["New"],row["Repeated"],row["Resolved"])==(
        "01","1.1","L03","DN","MASK","unit")


def test_saved_report_link_bound_to_project_and_exact_id():
    from tectum.audit.personal_views import parse_link
    link="EDWall/Audit/Q/"+"1"*32
    assert parse_link(link,"Q")=="1"*32
    for invalid in ("",link+"0",link.replace("/Q/","/X/"),link.upper(),None):
        with pytest.raises(PermissionError):
            parse_link(invalid,"Q")


def test_project_equipment_has_composite_identity():
    from tectum.audit.register_upload import equipment
    raw="ID;Изделие;Тег\nQ-T000001;EQ-000001;P-100\nQ-T000002;EQ-000001;HV-100\n".encode()
    assert equipment(raw,"Q")==dict(rows=2,equipment=1)
    for invalid in (raw.replace(b"Q-T0",b"X-T0"),raw.replace(b"000002",b"000001"),raw.splitlines()[0]):
        with pytest.raises(PermissionError):
            equipment(invalid,"Q")


def test_closure_requires_independent_review_of_exact_same_lines():
    from tectum.audit.control_review import closure
    old=dict(number="Q-8101",author="Q-1",revision="01",status="returned",
             lines=[dict(line="L01",errors=["DN"]),dict(line="L02",errors=[])])
    now=dict(old,revision="02",status="verified",actor="Q-2",
             lines=[dict(line="L01",errors=[],resolved=["DN"]),dict(line="L02",errors=[],resolved=[])])
    assert closure(old,now,"Q-2")==1
    for bad in (dict(now,number="Other"),dict(now,actor="Q-1"),dict(now,status="returned"),
                dict(now,lines=now["lines"][:1]),dict(now,revision="03"),
                dict(now,lines=[dict(x,resolved=[]) for x in now["lines"]])):
        with pytest.raises(PermissionError):
            closure(old,bad,"Q-2")


@contextmanager
def closing_workspace(path):
    ws=web.Workspace(path/"ui.db","Q","DS")
    try:
        yield ws
    finally:
        ws.worker.shutdown()
