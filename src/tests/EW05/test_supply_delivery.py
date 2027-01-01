"""The supply intake accepts exact named inventories only."""
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest


def package(content, inventory):
    out=BytesIO()
    with ZipFile(out,"w") as z:
        for key,data in content.items():
            z.writestr(key,data)
        z.writestr("SHA256SUMS.txt",inventory)
    return out.getvalue()


def test_supply_archive_requires_complete_inventory():
    from tectum.audit.supply_route import inventory
    line=sha256(b"{}").hexdigest()+"  document.json\n"
    assert inventory(package({"document.json":b"{}"},line))["document.json"]==b"{}"
    for files,manifest in (({"document.json":b"[]"},line),
                           ({"document.json":b"{}", "extra":b""},line),
                           ({"document.json":b"{}"},line+line),
                           ({"document.json":b"{}"},"")):
        with pytest.raises((PermissionError,ValueError)):
            inventory(package(files,manifest))


def test_owner_and_operator_cannot_replace_reviewers():
    from tectum.audit.supply_route import roster
    assert roster("KOT")=={"KOT-R03":"reconcile","KOT-R02":"review","KOT-R05":"approve","KOT-R13":"export"}
