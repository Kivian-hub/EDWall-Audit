from io import BytesIO
from zipfile import ZipFile
import pytest
from tectum.audit import register_upload


def archive(files):
    f=BytesIO()
    with ZipFile(f,'w') as z:
        for name,data in files:
            z.writestr(name,data)
    return f.getvalue()


def test_local_delivery_preserves_bytes_and_rejects_ambiguous_members(tmp_path):
    good=[("register/Equipment.csv",b"source\n"),("CAD/design.json",b"{}")]
    assert register_upload.unpack(archive(good))==dict(good)
    for bad in ["../other","a/../b","a\\sub/xxx","/drive", "C:/file","CON","register/equipment.csv"]:
        with pytest.raises((ValueError,PermissionError)):
            packed=archive(good+[(bad,b"test")])
            # The Windows writer normalizes slashes before serializing entry names.
            register_upload.unpack(packed.replace(b"a/sub/xxx",b"a\\sub/xxx"))


def test_target_is_a_named_account_with_valid_scope():
    from tectum.audit.inspection_route import scope
    assert scope("R01-CV-M01")==("CV","M01")
    assert scope("R10-V02")==("Supply","V02")
    assert scope("R11-B")==("DS","B")
    with pytest.raises(PermissionError):
        scope("R17")
