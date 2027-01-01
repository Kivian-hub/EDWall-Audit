import pytest


def test_package_visibility_and_request_order():
    from tectum.audit.release_queue import visible_to, plan
    assert visible_to("NPS","NPS-R11-A","R11","A",[])
    assert not visible_to("NPS","NPS-R11-A","R11","B",["submit"])
    assert not visible_to("NPS","KOT-R11-A","R11","A",[])
    assert not visible_to("NPS","NPS-R13","R13","A",["submit","technical","reconcile","review","approve"])
    assert visible_to("NPS","NPS-R13","R13","B",list(plan("B")))
    assert not visible_to("NPS","NPS-R06","R06","Registry",[])
    assert list(plan("Registry"))==["reconcile","review","approve","release"]


def test_new_action_requires_correct_sequence():
    from tectum.audit.release_queue import advance
    assert advance("B",[],"R11")=="submit"
    assert advance("B",[],"R06") is None
    assert advance("A",["submit"],"R06")=="technical"
    assert advance("Registry",["reconcile"],"R02")=="review"
    with pytest.raises(PermissionError):
        advance("A",["technical","submit"],"R03")
