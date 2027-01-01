"""Regression coverage for references on immutable supplier and contractor editions."""
from copy import deepcopy
import pytest

from tectum.audit.sheet_review import amend, dependencies, evidence, occurrence, PRINTED


def test_row_identity_separates_parent_and_near_match():
    pages = ["V-11 EQ-2 M01 0.5 V-10  Смонтировано",
             "V-100 EQ-1 V-10 EQ-10 X-V-10 EQ-1", "V-10   EQ-1   M01"]
    assert occurrence(pages, "V-10", "EQ-1") == [3]
    assert occurrence(pages + pages, "V-10", "EQ-1") == [3, 6]
    assert occurrence(pages, "V-10", "EQ-0") == []


def test_both_printed_references():
    text = "Закупка 05_Procurement/X.pdf • лист 4 Проект 04_Design/Y.pdf • лист 17"
    assert PRINTED.findall(text) == [("05_Procurement/X.pdf", "4"), ("04_Design/Y.pdf", "17")]
    assert PRINTED.findall("06_AsBuilt/Y.pdf • лист 12") == [("06_AsBuilt/Y.pdf", "12")]


@pytest.mark.parametrize("page", [False,True,0,3,-1,"1"])
def test_claim_is_a_real_page(page):
    with pytest.raises(PermissionError):
        evidence({"Листов":"2"}, ["a","b"], page, "digest")


def release():
    item = dict(row="X-S001",objectId="X-T1",tag="T-11",equipment="EQ-12",globalId="G1",
                tagClass="C1",revision="02",characteristics={"DN":"50"},xyz=[1,2,3])
    links = [dict(id="X-S001-04",row=item["row"],original=dict(file="X.pdf",page=1),
                  current=dict(file="X.pdf",page=2),moved=True)]
    files = {f"Supply/{folder}Contractor/Release_{rev}.csv":b"saved-"+rev.encode()
             for folder in ("","History/") for rev in ("00","01")}
    files["Supply/Contractor/Release_02.csv"] = (
        "Строка;ID;Тег;Изделие;Класс тега;Параметр;Значение;GlobalId;X;Y;Z;Документ;Лист;Редакция\r\n"
        "X-S001;X-T1;T-11;EQ-12;C1;DN;50;G1;1;2;3;X.pdf;1;02\r\n").encode()
    return [item],files,links


def test_sheet_amendment_excludes_numeric_fields_and_preserves_history():
    args = release()
    old = deepcopy(args)
    result = dependencies(*args)
    assert old == args
    changed, = amend(result["dependencies"],"contractor")
    assert changed["current"]["page"] == 2 and changed["original"]["page"] == 1
    assert set(changed) == {"source","sourceSha256","id","original","current"}
    assert not amend(result["dependencies"],"passport")


@pytest.mark.parametrize("change", ["page","document","tag","coordinates","number","archive","duplicate"])
def test_sheet_amendment_rejects_unrelated_change(change):
    rows,files,links=release()
    if change=="page":
        links[0]["original"]["page"]=2
    elif change=="document":
        links[0]["original"]["file"]="Y.pdf"
    elif change=="tag":
        rows[0]["tag"]="X-111"
    elif change=="coordinates":
        rows[0]["xyz"][0]=9
    elif change=="number":
        rows[0]["characteristics"]["DN"]="25"
    elif change=="archive":
        files["Supply/Contractor/Release_01.csv"]=b"new"
    else:
        path="Supply/Contractor/Release_02.csv"
        files[path]+=files[path].splitlines(keepends=True)[1]
    with pytest.raises(PermissionError):
        dependencies(rows,files,links)

