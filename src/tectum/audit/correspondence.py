"""Read a submitted package and its dated correspondence from local originals."""
from datetime import date
from hashlib import sha256
import csv
import io
import json

from .assignments import require, visible

TABLES = {"Calendar": 10, "Comments": 14, "Responses": 9, "History": 5, "Events": 7}
STATES = {"Принят": "accepted", "Возвращён": "returned", "Черновик": "draft"}


def day(value):
    require(isinstance(value, str) and date.fromisoformat(value).isoformat() == value)
    return value


def originals(db, user, project, delivery):
    files = db.execute("""SELECT m.logical_id,b.sha,b.bytes FROM membership m
        JOIN delivery d ON d.id=m.delivery_id JOIN stream t ON t.id=d.stream_id
        JOIN source s ON s.id=m.source_id JOIN original b ON b.id=s.blob_id
        WHERE d.id=? AND t.project=? AND t.scope=? AND b.size<=8388608""",
                       (delivery, project, user["scope"]))
    tables = {}
    for name, digest, raw in files:
        if name not in TABLES:
            continue
        require(sha256(raw).hexdigest() == digest)
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";", strict=True))
        require(rows and all(len(row) == TABLES[name] for row in rows))
        tables[name] = rows[1:]
    require(tables.keys() == TABLES.keys())
    return tables


def timeline(db, user, project, body):
    require(set(body) == {"ref", "asOf"} and isinstance(body["ref"], str))
    cutoff = day(body["asOf"])
    internal = user["role"] in ("R03", "R05")
    client = user["role"] == "R14"
    require(internal or client or user["role"] == "R11")
    allowed = {}
    for row, _ in visible(db, user, "history"):
        area = json.loads(row["area"])
        journal = json.loads(row["body"]).get("journal")
        if (area["project"] == project and area["object_type"] == "submission"
                and "correspondence" in json.loads(row["fields"]) and type(journal) is int):
            allowed[row["ref"]] = (area, journal)
    require(body["ref"] in allowed)
    area, journal = allowed[body["ref"]]
    side, package = area["organization"], area["package"]
    require(package == area["object_id"])
    data = originals(db, user, project, journal)
    relevant = {a["package"]: a for a, j in allowed.values() if j == journal and a["organization"] == side}
    dates = {}
    for row in data["Calendar"]:
        key = row[2]
        if key not in relevant:
            continue
        item = relevant[key]
        require(key not in dates and row[1] == side and row[4] == item["revision"]
                and STATES.get(row[8]) == item["status"])
        if day(row[3]) > cutoff:
            continue
        if client:
            require(row[6] and day(row[6]) <= cutoff and row[8] != "Черновик")
        dates[key] = row
    require(package in dates)
    entry = dates[package]
    require(not entry[7] or day(entry[7]) <= cutoff)
    events = [dict(date=r[0], actor=r[3], action=r[4], reason=r[5])
              for r in data["Events"] if r[1] == entry[0] and r[2] == side and day(r[0]) <= cutoff
              and (internal or r[6] == ("Заказчик" if client else "Подрядчик"))]
    if client:
        require(any(e["action"] == "Предъявлен заказчику" and e["date"] == entry[6]
                    and e["reason"] == package for e in events))
    issues = []
    for line, c in enumerate(data["Comments"], 2):
        if c[2] != package or c[3] != side or day(c[1]) > cutoff:
            continue
        if (client and c[4] != "R14") or (user["role"] == "R11" and c[6] != "R11-" + side):
            continue
        issue = dict(id=c[0], opened=c[1], table=c[7], object=c[8], field=c[9], requirement=c[10],
                     comment=c[11], due=c[12], responses=[])
        if not client:
            issue.update(assignee=c[6])
        if internal:
            issue.update(row=line, repeats=c[13], history=[r[1:] for r in data["History"]
                                                         if r[0] == c[0] and day(r[1]) <= cutoff])
        for r in data["Responses"]:
            if r[1] != c[0] or r[6] not in dates or day(r[2]) > cutoff:
                continue
            if client and r[4] != "R14" or user["role"] == "R11" and r[3] != "R11-" + side:
                continue
            response = dict(id=r[0], sent=r[2], author=r[3], recipient=r[4], text=r[5], package=r[6])
            if r[8] and day(r[8]) <= cutoff:
                response.update(result=r[7], decided=r[8])
            if internal:
                response["recorded"] = all(
                    any(h[0] == when and h[1] == role and h[3] == r[0] for h in issue["history"])
                    for when, role in [(r[2], r[3]), (response.get("decided"), r[4])] if when)
            issue["responses"].append(response)
        issues.append(issue)
    return dict(package=package, asOf=cutoff, revision=entry[4], status=area["status"],
                issued=entry[6], events=events, issues=issues)

