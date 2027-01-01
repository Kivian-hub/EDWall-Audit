"""Bind a new engineering determination to a released response without editing the original."""
import json

from .assignments import require
from .register_inspection import digest


def evidence(case, rows):
    source, field = case["decision"], case["after"]
    require(source["Владелец"]=="R06" and field["Решение"]==source["ID"])
    value = field["Значение"]
    if source["Состояние"]=="Согласовано":
        require(value and value==source["Принятое значение"])
        return None
    require(source["Состояние"]=="На проверке" and not source["Принятое значение"] and
            field["Поле"]=="A3" and value and value==source["Вариант 2"])
    matches=[(pin,x) for pin,x in rows if x["objectId"]==field["ID"] and
             x["equipment"]==field["Изделие"] and x["tag"]==source["Тег"] and
             x["globalId"]==case["model"] and x["serial"]==value]
    require(len(matches)==1)
    release,item=matches[0]
    trail=item["history"]["events"]
    require(release and trail["vendor"] and trail["request"] and trail["engineering"])
    return dict(id=source["ID"],value=value,objectId=field["ID"],equipment=field["Изделие"],
                supplier=item["supplier"],row=item["row"],vendor=trail["vendor"],request=trail["request"],
                engineering=trail["engineering"],release=release,document=item["document"],
                sha256=item["documentSha256"],page=item["page"])


def resolutions(db, meta, target):
    from .followup import current
    rows=[]
    for ref,raw in db.execute("SELECT ref,report FROM supply_review WHERE previous=?",(meta["previous"],)):
        released=current(db,ref,"supply","release")
        if not released:
            continue
        report=json.loads(raw)
        require(released["project"]==report["project"]==meta["project"] and
                released["evidence"]==digest(raw.encode()))
        rows.extend((released["id"],item) for item in report["rows"])
    return [entry for case in meta["packages"][target]["technical"] if (entry:=evidence(case,rows))]


def confirm(expected, answer):
    require(len(expected)<=1 and answer==(expected[0]["value"] if expected else ""))
    return expected


def verified(db, meta, target):
    from .followup import current
    for party in (("A","B") if target=="Registry" else (target,)):
        event=current(db,meta["ref"],party,"technical")
        require(event and event["actor"]==meta["project"]+"-R06" and
                event["technical"]==meta["packages"][party]["technical"] and
                event.get("resolutions",[])==resolutions(db,meta,party))
