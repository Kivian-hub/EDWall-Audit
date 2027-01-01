"""Additional EPC clarification on immutable DS releases, separate from customer decisions."""
import json
from collections import Counter

from .assignments import require, dumps
from .followup import _object, current, event, TABLES
from .register_inspection import digest, original_files, table, unique, FIELDS
from .revision_review import history
from .correspondence import timeline


def dataset(db, user, project, ref, release, proof):
    source = _object(db,user,ref,"history","submission")
    area = json.loads(source["area"])
    party = proof["decision"]["Подрядчик"]
    require(area["organization"]==party and area["revision"]==release and
            source["author"]==project+"-R11-"+party and area["discipline"]=="ME" and
            area["package"].startswith(project+"-DS-") and area["package"].endswith("-"+release+"-"+party))
    files = original_files(db,source["delivery"])
    require(set(files)=={k+".csv" for k in TABLES})
    data = {k:table(files[k+".csv"]) for k in TABLES}
    for rows in data.values():
        require(rows and all(r["Пакет"]==area["package"] and r["Подрядчик"]==party for r in rows))
    tags = unique(data["Tags"],"ID")
    products = unique(data["Equipment"],"ID")
    require(tags.keys()==products.keys() and all(tags[k]["Тег"]==r["Тег"] for k,r in products.items()))
    for k in ("TagProps","EqProps"):
        require(Counter((r["ID"],r["Поле"]) for r in data[k])==Counter((i,f) for i in tags for f in FIELDS))
    for k in ("DocTag","DocDoc","TagTag"):
        unique(data[k],"ID связи")
    require(all(r["ID"] in tags and tags[r["ID"]]["Тег"]==r["Тег"] for r in data["DocTag"]))
    require(all(r["ID"] in tags and tags[r["ID"]]["Тег"]==r["Общий объект"] for r in data["DocDoc"]))
    require(all(r["ID отправителя"] in tags and tags[r["ID отправителя"]]["Тег"]==r["Откуда"]
                for r in data["TagTag"]))
    matches = [r for r in data["TagProps"] if r["Тег"]==proof["tag"] and r["Поле"]==proof["attribute"]]
    require(len(matches)==1)
    prop = matches[0]
    uid = prop["ID"]
    require(tags[uid]["Раздел"]=="ME" and tags[uid]["GlobalId"]==proof["globalId"] and
            prop["Свойство и единица"]==proof["label"] and prop["ID поля"])
    doc = proof["documents"][0 if release=="00" else 1]
    require((prop["Номер"],prop["Редакция"],prop["Лист"],prop["Значение"])==
            (doc["number"],doc["revision"],str(doc["page"]),doc["value"]))
    if release!="00":
        require(prop["Решение"]==proof["id"])
    linked = {(r["Номер"],r["Редакция"],r["Лист"]) for r in data["DocTag"] if r["ID"]==uid}
    require(all((d["number"],d["revision"],str(d["page"])) in linked for d in
                proof["documents"][:1 if release=="00" else 2]))
    prev, latest = proof["documents"]
    chain = [r for r in data["DocDoc"] if r["ID"]==uid and r["Вид связи"]=="Заменяет" and
             (r["Документ 1"],r["Редакция 1"],r["Документ 2"],r["Редакция 2"],r["Основание"])==
             (latest["number"],latest["revision"],prev["number"],prev["revision"],
              f'Листы {latest["page"]} и {prev["page"]}')]
    require(len(chain)<=1)
    return dict(ref=ref,package=area["package"],sourceStatus=area["status"],property=prop,document=doc,
                counts={k:len(v) for k,v in data.items()},files={k:digest(v) for k,v in files.items()},
                replacement=chain,author=source["author"])


def compare_releases(db, row, project):
    files=original_files(db,row["delivery"])
    require(set(files)=={"Release_00.csv","Release_01.csv"})
    a,b=[unique(table(files[n]),"Строка") for n in sorted(files)]
    require(a.keys()==b.keys() and a)
    diffs=[]
    for k,x in a.items():
        y=b[k]
        require(k.startswith(project+"-") and x["Редакция"]=="00" and y["Редакция"]=="01"
                and x["Выпуск"]<y["Выпуск"] and x["ID"]==y["ID"])
        for field in x.keys()-{"Редакция","Выпуск"}:
            if x[field]!=y[field]:
                diffs.append(dict(row=k,field=field,before=x[field],after=y[field]))
    return dict(count=len(a),changes=sorted(diffs,key=lambda r:(r["row"],r["field"])),
                files={k:digest(v) for k,v in files.items()})


STEPS = {
    "issue":("R03","return",None,"returned"),
    "receive":("R11","submit","issue","received"),
    "answer":("R11","submit","receive","answered"),
    "recheck":("R03","reconcile","answer","returned"),
    "acknowledge":("R11","submit","recheck","received"),
    "supplement":("R11","submit","acknowledge","answered"),
    "verify":("R03","reconcile","supplement","verified"),
    "technical":("R06","technical_decision","verify","substantiated"),
    "review":("R02","review","technical","verified"),
    "approve":("R05","approve","review","approved"),
    "release":("R05","release","approve","issued"),
    "deliver":("R13","check_completeness","release","received")
}


def perform(db,user,project,body):
    ref,op=body.get("ref"),body.get("action")
    require(isinstance(op,str) and op in STEPS)
    role,access,previous,status=STEPS[op]
    keys={"issue":{"original","technical"},"answer":{"submission"},"supplement":{"submission"}}
    require(set(body)=={"ref","action","parent"}|keys.get(op,set()) and user["role"]==role)
    row=_object(db,user,ref,access,"ds_enquiry")
    area=json.loads(row["area"])
    require(area["discipline"]=="ME" and area["object_id"].startswith(project+"-"))
    actor=user["name"]
    get=lambda step:current(db,ref,"clarification",step)
    require(not get(op))
    values={}
    if op=="issue":
        require(actor==row["author"] and body["parent"] is None)
        technical=body["technical"]
        _object(db,user,technical,"history","technical")
        log=history(db,technical)
        require(len(log)>=3 and log[1]["role"]=="R06" and log[2]["status"]=="reviewed")
        raw=db.execute("SELECT data FROM verification_file WHERE ref=? AND path='comparison'",(technical,)).fetchone()
        require(raw and digest(raw[0])==log[1]["comparisonSha256"])
        proof=json.loads(raw[0])
        require(proof["verified"] and proof["project"]==project and len(proof["documents"])==2 and
                proof["documents"][0]["value"]!=proof["documents"][1]["value"])
        source=dataset(db,user,project,body["original"],"00",proof)
        require(source["sourceStatus"]=="returned" and actor!=source["author"])
        reason="Уточните значение и подтвердите замену листа по двум редакциям документа."
        values.update(proof=proof,submission=source,technical=technical,basis=log[1]["id"])
        first=dict(actor=actor,recipient=source["author"])
    else:
        first=get("issue")
        prev=get(previous)
        require(prev and first and body["parent"]==prev["id"])
        if role=="R11":
            require(actor==first["recipient"])
        if role=="R03":
            require(actor==first["actor"] and actor!=prev["actor"])
        if role not in ("R03","R11"):
            require(actor not in (first["actor"],first["recipient"]))
        if role in ("R02","R05","R13"):
            require(actor!=get("technical")["actor"])
        if op=="approve":
            require(actor!=prev["actor"])
        if op=="release":
            require(actor==prev["actor"])
        if op=="deliver":
            require(actor!=prev["actor"])
        proof=first["proof"]
        reason=prev["reason"]
        if op=="receive":
            values["contractor"]=compare_releases(db,row,project)
        if op in ("answer","supplement","recheck","verify"):
            revision="01" if op in ("answer","recheck") else "02"
            source=dataset(db,user,project,body["submission"] if role=="R11" else prev["submission"]["ref"],revision,proof)
            require(source["property"]["ID поля"]==first["submission"]["property"]["ID поля"])
            if role=="R03":
                require(source==prev["submission"])
            if revision=="02":
                require(source["sourceStatus"]=="accepted" and source["replacement"])
            else:
                require(source["sourceStatus"]=="returned" and not source["replacement"])
            values["submission"]=source
            reason={"answer":"Значение исправлено. Представлен лист новой редакции.",
                    "recheck":"Значение подтверждено. В DocDoc нет основания замены редакции 00 редакцией 01.",
                    "supplement":"Представлены обе редакции, листы и связь Заменяет.",
                    "verify":"Сверены семь таблиц. Значение, единица, лист и связь замены подтверждены."}[op]
            if role=="R11":
                # Acknowledging preserved correspondence does not write a decision on behalf of the customer.
                archive=first["submission"] if op=="answer" else get("answer")["submission"]
                snap=timeline(db,user,project,dict(ref=archive["ref"],asOf="2026-11-30"))
                replies=[r for x in snap["issues"] for r in x["responses"] if r["package"]==source["package"]]
                require(replies and all(r["author"]=="R11-"+proof["decision"]["Подрядчик"] for r in replies))
                values["archivedResponses"]=replies
        if op=="technical":
            _object(db,user,first["technical"],"history","technical")
            require(get("verify")["submission"]["property"]["Значение"]==proof["model"])
            values["basis"]=first["basis"]
            reason="По ME подтверждены свойство, единица и основание изменения в исходных PDF."
        if op in ("review","approve","release","deliver"):
            values["documents"]=proof["documents"]
            values["verified"]=get("verify")["submission"]
            values["scope"]="technical-clarification-only"
            values["customerDecision"]=None
    return event(db,user,ref,"clarification",op,parent=body["parent"],project=project,status=status,
                 issue=area["object_id"],recipient=first["recipient"],reason=reason,training=True,**values)
