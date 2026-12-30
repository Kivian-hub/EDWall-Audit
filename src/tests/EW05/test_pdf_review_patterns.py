"""Checked extraction patterns, publication scope and deterministic PDF editions."""
import itertools
import json
from pathlib import Path
import sqlite3
import subprocess
from types import SimpleNamespace

import pytest

from tectum.audit import pdf_inbox


ASSETS = Path(pdf_inbox.__file__).with_name("web_assets")
STANDARD = {"project": "Training", "package": "P1", "revision": "R1"}


def fixture_inbox(tmp_path, monkeypatch):
    path = tmp_path / "review.sqlite"

    def db(**_):
        connection = sqlite3.connect(path)
        connection.row_factory = sqlite3.Row
        return connection

    ws = SimpleNamespace(project="North", store=SimpleNamespace(path=path, db=db))
    folder = tmp_path / "incoming"
    folder.mkdir()
    standard = tmp_path / "publication.xlsx"
    standard.write_bytes(b"isolated local example")
    monkeypatch.setattr(pdf_inbox, "browser", lambda: "unused")
    return pdf_inbox.Inbox(ws, folder, standard, 5), db


def seed(db, key, masks, *, checked=True, project="North", revision="R1", publication="current",
         at="2026-12-30T10:00:00Z", sequence=""):
    meta = dict(masks=masks, at=at if checked else "", sequence=sequence, number="Drawing", issue=revision)
    document = dict(origin="Audit", standard=STANDARD, inspection=meta)
    report = json.dumps(dict(project=project, documents=[document]))
    with db() as conn:
        conn.execute("""INSERT INTO pdf_inspection(id,name,digest,state,draft,publication,version,modified)
                     VALUES(?,?,?,?,?,?,1,?)""",
                     (key, key + ".pdf", "a" * 64, "checked" if checked else "working",
                      report, publication, at))


def evaluate(source, data):
    result = subprocess.run(
        ["node", "-e", source], cwd=ASSETS, input=json.dumps(data), text=True,
        capture_output=True, encoding="utf8", timeout=45,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    return json.loads(result.stdout)


@pytest.mark.parametrize("count", [199, 200, 201])
def test_manual_and_scheduled_extraction_at_batch_boundary(tmp_path, monkeypatch, count):
    inbox, db = fixture_inbox(tmp_path, monkeypatch)
    masks = [f"^AA-{i:03d}$" for i in range(count - 1)] + ["^ZXQ-[0-9]{4}$"]
    seed(db, "one", masks[:100])
    seed(db, "two", masks[100:][::-1] + masks[:1])
    seed(db, "working", ["^DRAFT-123$"], checked=False)
    seed(db, "other", ["^FOREIGN-123$"], project="South")
    seed(db, "old", ["^OLD-123$"], publication="previous")
    history = inbox.mask_history("current")
    assert len(history) == 3
    data = evaluate(r"""
        const assert = require('node:assert/strict');
        const {history, masks} = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
        require('./pdf-review.js');
        const pdf = globalThis.EDWallPDF;
        const standard = {
            meta: {project_id:'Training', package_id:'P1', revision:'R1'},
            Classes:[{id:'pump', code:'Pump'}],
            ClassRules:[{class_id:'pump', expression:'^P-[0-9]{3}$'}]
        };
        const source = history.map(x => ({
            standard:x.standard, origin:x.origin,
            inspection:{at:x.checked?'2026-12-30T10:00:00Z':'', masks:x.masks}
        }));
        const portable = pdf.maskHistory({project:'North', documents: source.reverse()});
        const text='ZXQ-4205 DRAFT-123 FOREIGN-123 OLD-123 P-101';
        function inspect(history){
            return pdf.scan({standard, project:'North', name:'sheet.pdf', sha256:'3'.repeat(64),
                locations:[{page:1,text},{page:2,text,boxes:[{at:0,length:8,box:[.1,.1,.2,.1]}]}],history});
        }
        const report = inspect(history);
        assert.deepEqual(report,inspect(portable));
        const doc=report.documents[0];
        assert.deepEqual(doc.items.map(x=>x.tag),['ZXQ-4205','P-101','P-101','ZXQ-4205']);
        assert.equal(doc.items[0].kind,'near');
        assert.equal(doc.items.at(-1).method,'ocr');
        assert.deepEqual(doc.items.at(-1).box,[.1,.1,.2,.1]);
        assert.deepEqual(doc.inspection.extraction.applied,masks);
        assert.deepEqual(doc.inspection.extraction.pending,['^DRAFT-123$']);
        const foreign = {...history[0], checked:true, masks:['^DRAFT-123$'], project:'South'};
        const old = {...foreign, project:'North', standard:{...history[0].standard,revision:'R0'}};
        assert.deepEqual(report,inspect([...history,foreign,old]));
        const invalid = {...history[0], checked:true, masks:['(unsupported)']};
        assert.deepEqual(inspect([...history,invalid]).documents[0].inspection.extraction.skipped,['(unsupported)']);
        console.log(JSON.stringify(doc.inspection.extraction.applied.length));
        """, dict(history=history, masks=masks))
    assert data == count


def test_issue_order_is_independent_of_delivery(tmp_path, monkeypatch):
    inbox, db = fixture_inbox(tmp_path, monkeypatch)
    for key, revision, at in [("early", "R10", "01"), ("late", "R2", "09"), ("mid", "R3", "04")]:
        seed(db, key, [], revision=revision, at=f"2026-01-{at}T12:00:00Z")
    assert inbox.get("early", "report")["predecessor"] == "mid"
    assert "predecessor" not in inbox.get("late", "report")
    assert [r["id"] for r in inbox.listing()["items"] if not r["archived"]] == ["early"]
    seed(db, "marked", [], revision="R1", at="2025-01-01T12:00:00Z", sequence="2")
    assert inbox.get("marked", "report")["predecessor"] == "early"
    assert [r["id"] for r in inbox.listing()["items"] if not r["archived"]] == ["marked"]
    with db() as conn:
        rows = conn.execute("SELECT id,name,digest," + pdf_inbox.ISSUE_DETAILS + " FROM pdf_inspection").fetchall()
    for permutation in itertools.permutations(rows):
        assert pdf_inbox.issue_order(permutation) == ["late", "mid", "early", "marked"]


def test_browser_uses_explicit_order_on_export():
    assert evaluate(r"""
        const assert=require('node:assert/strict');
        require('./document-register.js');require('./pdf-review.js');
        const pdf=globalThis.EDWallPDF;
        const standard={meta:{project_id:'Training',package_id:'P1',revision:'R1'},
            Classes:[{id:'pump',code:'Pump'}], ClassRules:[{class_id:'pump',expression:'^P-[0-9]{3}$'}]};
        const draft=pdf.scan({name:'Drawing.pdf',sha256:'2'.repeat(64),standard,
            locations:[{text:'',page:1}],project:'North'});
        for(const sequence of ['0','01','1.5','1000000000',2])
            assert.throws(()=>pdf.update(draft,0,{sequence}),/orderError/);
        function checked(revision,sequence,day){
            const doc=pdf.update(draft,0,{number:'Sheet',issue:revision,sequence,reviewer:'Engineer',
                seen:[1],at:'2026-12-'+day+'T00:00:00Z'}).documents[0];
            return {...doc,revision};
        }
        const current=checked('R1','3','01'), prior=checked('R10','','02'), first=checked('R2','','03');
        const report={...draft,documents:[prior,current,first]};
        assert.equal(pdf.priorReview(report,current),prior);
        assert.equal(pdf.priorReview(report,prior),first);
        const links=pdf.toLinks(report,'Audit');
        console.log(JSON.stringify(links.editions[1].sequence));
    """, {}) == "3"
