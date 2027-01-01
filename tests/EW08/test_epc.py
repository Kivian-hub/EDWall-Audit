"""Breaks in the EPC chain must not enable other issued records."""
import pytest

from tectum.audit.epc import check_route, compare_assets


def test_issued_epc_route_and_revision():
    area = dict(status="issued", revision="00", object_type="epc", module="M01",
                organization="V01", project="ZZ", contract="ZZ-CT-01",
                package="ZZ-PK-M01", object_id="ZZ-EPC-0909")
    record = dict(exchange="09.09", source="a" * 64, page="1", tag="P-30",
                  recipient="contractor", document="drawing", fragment="Сценарий проверки")
    check_route(area, "R19", record)
    for change in (dict(revision="01"), dict(status="draft"), dict(project="another"), dict(organization="V02")):
        with pytest.raises(PermissionError):
            check_route(dict(area, **change), "R19", record)
    for role in ("R20", "R17", "R10"):
        with pytest.raises(PermissionError):
            check_route(area, role, record)
    with pytest.raises(PermissionError):
        check_route(area, "R19", dict(record, fragment="Цена 4000 руб."))


def test_external_asset_key_is_not_identity():
    def sample(n):
        return {"Строка": f"P-S{n}", "Актив": f"P-A{n}", "Заводской номер": f"SN-{n}"}

    source = [sample(i) for i in range(3)]
    export = [sample(0), sample(1)]
    export[0]["Актив"] += "-R"
    result = compare_assets("P", source, export)
    assert [i["status"] for i in result] == ["hold", "trial", "absent"]
    assert result[0]["differences"] == ["Актив"]
    assert source[0]["Актив"] == "P-A0"
    with pytest.raises(PermissionError):
        compare_assets("P", source, export + export[:1])
    with pytest.raises(PermissionError):
        compare_assets("Q", source, export)



def test_extract_source_is_locked_to_manifest():
    from hashlib import sha256
    from tectum.audit.epc_intake import checked_files
    raw = b"test"
    manifest = (sha256(raw).hexdigest()+"  12_EPC/03/record.pdf\n").encode()
    pin = sha256(manifest).hexdigest()
    files = {"SHA256SUMS.txt":manifest, "record.pdf":raw}
    assert checked_files(files,pin)("12_EPC/03/record.pdf") == raw
    for broken in (dict(files, **{"record.pdf":b"changed"}), {}, {"SHA256SUMS.txt":manifest+b" "}):
        with pytest.raises(PermissionError):
            checked_files(broken,pin)("12_EPC/03/record.pdf")
    with pytest.raises(PermissionError):
        checked_files(files,pin)("12_EPC/08/record.pdf")
