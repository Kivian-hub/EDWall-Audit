"""Generate a large synthetic 3D sheet without storing any workbooks in Git."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from portable.build import build


def test_large_tag_register_and_safety_boundaries(tmp_path):
    build(tmp_path / "Audit.html")
    sheet = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    book = tmp_path / "Model.xlsx"
    columns = ["Tag", "Name", "Category", "IFC Class", "Discipline", "Module", "PBS",
               "Storey", "Status", "GlobalId", "3D"]
    with ZipFile(book, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{sheet}" xmlns:r="{rel}">'
                         '<sheets><sheet name="Tag Register" sheetId="1" r:id="r1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", f'<Relationships><Relationship Id="r1" '
                         f'Target="worksheets/sheet1.xml" Type="{rel}/worksheet"/></Relationships>')
        with archive.open("xl/worksheets/sheet1.xml", "w") as stream:
            stream.write(f'<worksheet xmlns="{sheet}"><sheetData>'.encode())
            for index in range(1, 1202):
                row = columns if index == 1 else [f"T-{index}", "x" * 30000, "", "", "", "", "",
                                                  "", "", f"Глобальный &amp; {index}", "Yes"]
                cells = "".join(f'<c r="{letter}{index}" t="inlineStr"><is>'
                                f'<t xml:space="preserve">{text}</t></is></c>'
                                for letter, text in zip("ABCDEFGHIJK", row, strict=True))
                stream.write(f'<row r="{index}">{cells}</row>'.encode())
            stream.write(b'</sheetData><autoFilter ref="A1:K1201"/></worksheet>')
        assert archive.getinfo("xl/worksheets/sheet1.xml").file_size > 32 * 1024**2
    work = tmp_path / "Work.csv"
    work.write_text("work_id,cost,currency\nT-1201,9.12,CU\n", encoding="utf8")

    # A second sheet exercises the same streaming reader below the DOM threshold.
    with ZipFile(book) as original, ZipFile(tmp_path / "small.xlsx", "w", ZIP_DEFLATED) as small:
        for name in ("xl/workbook.xml", "xl/_rels/workbook.xml.rels"):
            small.writestr(name, original.read(name))
        rows = [
            columns,
            ['001,"Д"', "", "", "", "", "", "", "", "", "000AB", "Yes"],
            ["Case-2", "", "", "", "", "", "", "", "", "", "Yes"],
            ["CASE-2", "", "", "", "", "", "", "", "", "A, B", "Yes"],
        ]
        xml = f'<worksheet xmlns="{sheet}"><sheetData>'
        for i, row in enumerate(rows, 1):
            cells = "".join(f'<c r="{letter}{i}" t="inlineStr"><is><t>{text}</t></is></c>'
                            for letter, text in zip("ABCDEFGHIJK", row, strict=True))
            xml += f'<row r="{i}">{cells}</row>'
        small.writestr("xl/worksheets/sheet1.xml", xml + "</sheetData></worksheet>")

    def ref(file):
        return dict(path=file.name, version="R9", sha256=sha256(file.read_bytes()).hexdigest())

    profile = dict(profileId="Model", version="1.0.0", grain=["work_id"], measure="cost", scale=2,
                   unitField="currency", measureKind="sum", allocation="single", rounding="HALF_EVEN",
                   sourceRef=ref(work), steps=[dict(rightRef=ref(book), rightRowKey=["Tag"], leftKey=["work_id"],
                   rightKey=["Tag"], recipientKey=["GlobalId"], keyTypes=[dict(left="text", right="text")],
                   join="inner", minMatches=1, maxMatches=1, filters=[])])
    (tmp_path / "profile.json").write_text(json.dumps(profile), encoding="utf8")
    subprocess.run(["node", str(Path(__file__).with_name("portable_tag_register.cjs")), str(tmp_path)],
                   check=True, timeout=90)
