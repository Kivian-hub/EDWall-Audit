"""Offline comparison of the installed Portable worker and Python reports on the same table bytes."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from tectum.audit import ps01_profile
from tectum.audit.report import build_report, compare_detail, detail_csv
from tectum.audit.tabular import load_table

DATE = "2026-12-27T12:00:00Z"
LONG = "000000000000000000000000000010001"
OTHER = LONG[1:]
SCOPE = "training"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
P = "http://schemas.openxmlformats.org/package/2006/relationships"


def table(path, rows):
    if path.suffix == ".csv":
        with path.open("x", encoding="utf-8-sig", newline="") as target:
            csv.writer(target).writerows(rows)
        return
    # Stable OOXML with explicit string identifiers and original decimal literals.
    body = []
    for index, row in enumerate(rows, 1):
        body.append(f'<row r="{index}">')
        for col, value in zip("ABC", row, strict=True):
            numeric = index > 1 and col == "B" and rows[0][1] == "cost" and value != "1e4"
            value = escape(value)
            data = f't="n"><v>{value}</v>' if numeric else f't="inlineStr"><is><t>{value}</t></is>'
            body.append(f'<c r="{col}{index}" {data}</c>')
        body.append("</row>")
    doc = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{doc}.sheet.main+xml"/>'
            f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{doc}.worksheet+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets><sheet name="Данные" sheetId="1" '
            'r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{P}"><Relationship Id="rId1" Type="{R}/worksheet" '
            'Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{S}"><sheetData>{"".join(body)}</sheetData></worksheet>',
    }
    with ZipFile(path, "x") as book:
        for name, text in files.items():
            book.writestr(ZipInfo(name), text.encode(), compress_type=ZIP_DEFLATED)


def cases():
    source = [(LONG, "100.00", "EUR"), (OTHER, "-100.00", "USD"), ("0001", "0.07", "EUR"),
              ("1", "-0.01", "EUR"), ("0023", "1.234567890123", "USD")]
    right = [("00", LONG, "A, Inc."), ("0", OTHER, "Бригада"), ("02", "0001", "A"),
             ("03", "0001", "B"), ("04", "1", "B"), ("05", "99", "Outside")]
    yield "mixed", source, right
    yield "reverse", source[::-1], right[::-1]
    yield "cancel", source[:2], right[:2]
    yield "correction", [(LONG, "9999999999999999999999999999.999999999999", "EUR"),
                         (OTHER, "-0.999999999999", "EUR")], right[:2]
    yield "zero", [(LONG, "-0.00", "EUR")], right[:1]
    for name, amount in [("split", "0.03"), ("tie", "0.01"), ("refund", "-0.01"),
                         ("refund2", "-0.03"), ("minuszero", "-0.00"), ("badsplit", "0.02")]:
        yield name, [(LONG, amount, "EUR")], [("0007", LONG, "A"), ("7", LONG, "B")]
    yield "exponent", [(LONG, "1e4", "EUR")], right[:1]
    yield "limit", [(LONG, "12345678901234567890123456789", "EUR")], right[:1]
    yield "precision", [(LONG, "0.0000000000001", "EUR")], right[:1]


def prepare(folder, ext, name, source, right):
    folder.mkdir()
    paths = [folder / f"{base}.{ext}" for base in ("work", "assignments")]
    table(paths[0], [("work_id", "cost", "currency"), *source])
    table(paths[1], [("assignment_id", "work_id", "contractor"), *right])
    profile = ps01_profile(*paths)
    tables = [load_table(path, version="R2") for path in paths]

    def report(shares):
        return build_report(profile, tables[0], tables[1:], scope=SCOPE, as_of=DATE, shares=shares)

    shares = []
    if name in ("split", "tie", "refund", "refund2", "minuszero", "badsplit"):
        profile["allocation"] = "split"
        profile["steps"][0]["maxMatches"] = 2
        shares = [(x["path"], "0.4" if name == "badsplit" else "0.5")
                  for x in report([])["details"] if x["record"] == "recipient"]
        assert len(shares) == 2
    output = report(shares)
    totals = {row["id"]: Decimal(row["source"]) for row in output["reconciliation"]["totals"]}
    if name in ("mixed", "reverse"):
        assert totals == {"USD": Decimal("-98.765432109877"), "EUR": Decimal("100.06")}
        assert {x["distribution"] for x in output["reconciliation"]["contributions"]} == {"unique", "ambiguous", "unassigned"}
    if name == "cancel":
        assert totals == {"USD": Decimal("-100.00"), "EUR": Decimal("100.00")}
        assert output["calculation"]["approvalBlocked"]
    if name == "correction":
        assert totals["EUR"] == Decimal("9999999999999999999999999999")
    if name in ("split", "tie", "refund", "refund2"):
        amounts = [x["amount"] for x in output["details"] if x["record"] == "recipient"]
        assert amounts == [{"split":"0.02", "tie":"0.00", "refund":"-0.00", "refund2":"-0.02"}[name]] * 2
    if name in ("limit", "precision", "exponent"):
        assert output["calculation"]["issues"][0]["code"] == ("INVALID_MEASURE" if name=="exponent" else "NUMERIC_LIMIT")
    (folder / "expected.csv").write_bytes(detail_csv(output).encode())
    (folder / "expected.json").write_text(json.dumps(output, default=str, ensure_ascii=False, indent=2), encoding="utf8")
    return {"id":folder.name, "names":[p.name for p in paths], "profile":profile, "scope":SCOPE, "asOf":DATE,
            "options":{"shares":shares}}, output


def compare(expected, actual):
    calc = expected["calculation"]
    if not calc["completeTotals"]:
        issue = calc["issues"][0]
        return [] if actual.get("error", "").split(" · ")[:2] == [issue["code"], issue["address"]] else ["refusal"]
    if "error" in actual:
        return [actual["error"]]
    failures = []
    for key, value in expected["reconciliation"].items():
        if actual["reconciliation"][key] != value:
            failures.append(key)
    if actual["calculation"]["approvalBlocked"] != calc["approvalBlocked"]:
        failures.append("approval")
    if [(x["code"],x["address"]) for x in calc["issues"]] != [
            (x["code"],x["address"]) for x in actual["calculation"]["issues"]]:
        failures.append("reasons")
    if compare_detail(expected, actual["detail"])["status"] != "MATCH":
        failures.append("details")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("portable", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    dest = args.folder.resolve()
    dest.mkdir()
    jobs, reports = [], {}
    for ext in ("csv", "xlsx"):
        for name, source, right in cases():
            job, result = prepare(dest/f"{name}-{ext}", ext, name, source, right)
            jobs.append(job)
            reports[job["id"]] = result
    (dest/"jobs.json").write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf8")
    print("Portable", sha256(args.portable.read_bytes()).hexdigest(), flush=True)
    subprocess.run(["node", str(Path(__file__).with_suffix(".cjs")), str(args.portable.resolve()), str(dest)],
                   check=True, timeout=100)
    differences = {}
    for job in jobs:
        key = job["id"]
        folder = dest/key
        for name, ref in zip(job["names"], (job["profile"]["sourceRef"], job["profile"]["steps"][0]["rightRef"]), strict=True):
            assert sha256((folder/name).read_bytes()).hexdigest() == ref["sha256"]
        for language in ("ru", "en"):
            actual = json.loads((folder/f"{language}.json").read_bytes())
            failures = compare(reports[key], actual)
            print(key, language, failures or "matched")
            if failures:
                differences[f"{key}/{language}"] = failures
    assert not differences, differences


if __name__ == "__main__":
    main()
