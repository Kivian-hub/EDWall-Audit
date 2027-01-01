"""Read-only original register and sheet drill-down for the authorized inspection owner."""
import base64
import json
from collections import Counter, defaultdict

from .assignments import require
from .register_inspection import FIELDS, ROOT, _authorized, digest, table


def original(db, delivery, report, path):
    """Resolve only a stored member of the inspected delivery, never a path supplied by a client."""
    row = db.execute("""SELECT b.bytes FROM membership m JOIN source s ON m.source_id=s.id
          JOIN original b ON b.id=s.blob_id WHERE m.delivery_id=? AND s.path=?""",
                     (delivery, path)).fetchone()
    require(row and digest(row[0]) == report["hashes"].get(path))
    return row[0]


def coverage(rows):
    by_code = defaultdict(Counter)
    for item in rows:
        group = by_code[item["Код"]]
        count = sum(bool(item[field].strip()) for field in FIELDS)
        group.update(records=1, applicable=len(FIELDS), filled=count, half=int(count * 2 == len(FIELDS)))
    return dict(sorted(by_code.items()))


def overview(load):
    links = table(load(ROOT + "Links.csv"))
    tags, equipment = [table(load(ROOT + f + ".csv")) for f in ("Tags", "Equipment")]
    return dict(Tags=coverage(tags), Equipment=coverage(equipment), relations=Counter(
        r["Вид связи"] for r in links), counts=dict(Tags=len(tags), Equipment=len(equipment), Links=len(links)))


def position(load, report, query):
    require(isinstance(query, str) and 0 < len(query) <= 128)
    tags, equipment = [table(load(ROOT + f + ".csv")) for f in ("Tags", "Equipment")]
    matches = {r["ID"] for r in tags + equipment if query in (r["ID"], r["Тег"], r.get("Изделие"))}
    candidates = {item["object"]: item["expected"] for batch in report["batches"] for item in batch["items"]
                  if item["rule"] == "Нет в реестре" and item["field"] == "Тег"}
    matches.update(uid for uid, tag in candidates.items() if query in (uid, tag))
    if len(matches) != 1:
        choices = [{"id": r["ID"], "tag": r["Тег"], "module": r["Модуль"]}
                   for r in tags if r["ID"] in matches and r["ID"].startswith(report["project"] + "-")]
        choices.extend({"id": uid, "tag": tag, "module": "—"} for uid, tag in candidates.items()
                       if uid in matches and uid.startswith(report["project"] + "-"))
        return dict(matches=len(matches), choices=choices)
    key, = matches
    require(key.startswith(report["project"] + "-"))
    rows = [r for r in tags + equipment if r["ID"] == key]
    identifiers = {s for r in rows for s in (r.get("Изделие"), r["Тег"]) if s}
    if key in candidates:
        identifiers.add(candidates[key])
    rules = [r for r in table(load("01_RDL/Audit/Masks.csv")) if r["Код"] in {v["Код"] for v in rows}]
    other = {s for r in tags + equipment if r["ID"] != key for s in (r.get("Изделие"), r["Тег"]) if s}
    links, uncertain = [], []
    for link in table(load(ROOT + "Links.csv")):
        common = {link["Откуда"], link["Куда"]} & identifiers
        if common and link["Проект"] == report["project"]:
            (links if common - other else uncertain).append(link)
    sheets = report["sources"].get(key, {})
    issues = [r for b in report["batches"] for r in b["items"] if r["object"] == key]
    return dict(matches=1, key=key, records=rows, rules=rules, links=links, ambiguous=uncertain, sources=sheets,
                issues=issues, candidate=candidates.get(key), drawings=report.get("drawings", {}).get(key, []))


def sheet(load, report, key, kind):
    require(isinstance(key, str) and key.startswith(report["project"] + "-"))
    sources = report["sources"].get(key, {})
    if type(kind) is int:
        entries = report.get("drawings", {}).get(key, [])
        require(0 <= kind < len(entries))
        path, page = entries[kind]["source"], entries[kind]["page"]
    else:
        require(isinstance(kind, str) and kind in ("Tags", "AsBuilt", "Equipment", "scan") and kind in sources)
        selected = sources[kind]
        path, page = (selected["source"], selected["page"]) if kind == "scan" else selected
    require(path.endswith(".pdf") and type(page) is int and page > 0)
    data=load(path)
    return dict(source=path, page=page, sha256=digest(data), pdf=base64.b64encode(data).decode("ascii"))


def resolve(workspace, account, body):
    require(isinstance(body,dict) and isinstance(body.get("ref"),str))
    ref=body["ref"]
    with workspace.store.db() as db:
        delivery=_authorized(db,account,workspace.project,ref)
        row=db.execute("SELECT report FROM inspection WHERE ref=?", (ref,)).fetchone()
        require(row)
        report=json.loads(row[0])
        require(report["project"]==workspace.project and report["ref"]==ref)
        def load(path):
            return original(db,delivery,report,path)
        if set(body)=={"ref"}:
            result=overview(load)
        elif set(body)=={"ref","query"}:
            result=position(load,report,body["query"])
        else:
            require(set(body)=={"ref","key","kind"})
            result=sheet(load,report,body["key"],body["kind"])
        return dict(result,project=workspace.project,ref=ref,inspection=report["at"])
