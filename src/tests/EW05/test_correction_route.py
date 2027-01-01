import pytest
from tectum.audit import correction_route as route


def example():
    return {**{"03_Input/CSV/"+name+".csv":b"id\n1\n" for name in ("Tags","Equipment","Links")},
            "03_Input/CSV/Documents.csv":"Номер;Редакция;Файл\nTest-123;03;04_Design/D.pdf\n".encode(),
            "04_Design/D.pdf": b"%PDF-1.7\n"}


def test_revision_requires_the_current_project_and_every_declared_file():
    data=example()
    assert route.inventory("Test",data)==("03",1,False)
    data["07_3D/Test.ifc"]=b"ISO-10303-21;\n"
    assert route.inventory("Test",data)==("03",1,True)
    for other in ["07_3D/Foreign.ifc","Model.xlsx","Local.pdf"]:
        with pytest.raises(PermissionError):
            route.inventory("Test",{**data,other:b"unrelated"})
    with pytest.raises(PermissionError):
        route.inventory("Else",data)
    with pytest.raises(PermissionError):
        route.inventory("Test",{**data,"04_Design/D.pdf":b"wrong"})


def test_correction_is_addressed_and_stage_bound():
    item=dict(recipient="Test-R01",issuer="Test-R02",parent="issue")
    assert route.operation(item,"Test-R01",None,None) == ("answer","issue")
    assert route.operation(item,"Test-R02",None,None) is None
    answer=dict(id="reply",actor="Test-R01",parent="issue")
    assert route.operation(item,"Test-R02",answer,None)==("recheck","reply")
    assert route.operation(item,"Test-R01",answer,None) is None
    assert route.operation(item,"Test-R02",answer,dict(id="done")) is None
    assert route.operation(item,"Other-R02",answer,None) is None
    assert route.operation({**item,"issuer":"Test-R01"},"Test-R01",answer,None) is None
