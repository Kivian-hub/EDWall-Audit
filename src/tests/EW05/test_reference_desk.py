import pytest


def test_unmoved_references_have_no_supplier_recipient():
    from tectum.audit.reference_desk import recipients
    row=dict(row="NPS-S001",kind="passport",author="NPS-R10",inspector="NPS-R12",moved=False)
    assert recipients("NPS",[row],False)=={"NPS-R02":["review"]}
    changed=dict(row,moved=True)
    assert set(recipients("NPS",[changed],False))=={"NPS-R02","NPS-R09","NPS-R10"}
    assert set(recipients("NPS",[changed],True))=={"NPS-R02","NPS-R09","NPS-R10","NPS-R03","NPS-R11-A"}
    with pytest.raises(PermissionError):
        recipients("KOT",[changed],True)


def test_reply_requires_manual_sheet_comparison():
    from tectum.audit.reference_desk import validate_amendment
    request=[dict(current=dict(page=26),original=dict(page=25))]
    assert validate_amendment(request,"26")==request
    for wrong in ("25","","026","27","26,26"):
        with pytest.raises(PermissionError):
            validate_amendment(request,wrong)
