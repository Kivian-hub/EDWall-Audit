"""Issue scoped extracts of operator-pinned EPC sources, without sharing entire books."""
from base64 import b64decode
import csv
from hashlib import sha256
from io import StringIO
import json

from . import assignments as acl, epc, named_intake, register_upload
from .assignments import require, dumps

COLUMNS = ["id", "status", "revision", "object_type", "document", "page", "tag",
           "fragment", "sha256", "attachment", "module", "package", "source"]
RIGHTS = ["card", "search", "read", "attachment", "export"]
BOOKS = {"04.12": "11_Roles/Supply/Supply.xlsx", "06.01": "11_Roles/Control/Control.xlsx"}


def required_files(project, codes, books=None):
    """List only attachments needed by the current type of delivery."""
    books = books or {}
    paths = ["SHA256SUMS.txt"]
    for group in sorted({code[:2] for code in codes}):
        for kind in ("Fields", "Register"):
            paths.append(f"12_EPC/{group}/{project}-EPC-{group}-{kind}.csv")
        for code in sorted(c for c in codes if c.startswith(group) and c not in books):
            paths.append(f"12_EPC/{group}/{project}-EPC-{code.replace('.', '')}-R00.pdf")
    return paths + [path for code, path in books.items() if code in codes]


def checked_files(files, pin):
    manifest = files.get("SHA256SUMS.txt")
    if not manifest or sha256(manifest).hexdigest() != pin:
        raise PermissionError("EPC_FILES")
    pins = {}
    for line in manifest.decode("utf-8-sig").splitlines():
        digest, path = line.split(maxsplit=1)
        if path in pins:
            raise PermissionError("EPC_FILES")
        pins[path] = digest

    def read(path):
        data = files.get(path.split("/")[-1])
        if not data or sha256(data).hexdigest() != pins.get(path):
            raise PermissionError("EPC_FILES")
        return data
    return read


def extracts(project, read, people):
    def table(group, kind):
        raw = read(f"12_EPC/{group}/{project}-EPC-{group}-{kind}.csv")
        return list(csv.DictReader(StringIO(raw.decode("utf-8-sig")), delimiter=";"))

    outputs = {}
    groups = {}
    for role, codes in epc.RECIPIENTS.items():
        for code in codes.split():
            group = code[:2]
            if group not in groups:
                groups[group] = table(group, "Register"), table(group, "Fields")
            register, values = groups[group]
            ident = project + "-EPC-" + code.replace(".", "")
            row, = (r for r in register if r["ID"] == ident)
            require(row["Проект"] == project and row["Получатель"].split()[0] == role)
            name = row["Образец"]
            selected = [r for r in values if r["Код обмена"] == code]
            if code in BOOKS:
                require(not selected and name == BOOKS[code].split("/")[-1])
                source = read(BOOKS[code])
                page = row["Основание"]
                fragment = " · ".join(row[k] for k in ("Документ", "Тип данных", "Условие"))
            else:
                require(name == ident + "-R00.pdf" and selected)
                source = read(f"12_EPC/{group}/{name}")
                require(source.startswith(b"%PDF-"))
                require(all(r["ID"].startswith(ident+"-") and r["Документ"] == name
                            and r["Тег"] == row["Тег"] and r["Лист"] for r in selected))
                page = ", ".join(dict.fromkeys(r["Лист"] for r in selected))
                fragment = "\n".join(r["Поле"]+" · "+r["Значение"] for r in selected)
            details = dict(exchange=code, recipient=people[role], document=name, page=page, tag=row["Тег"],
                           fragment=fragment, source=sha256(source).hexdigest())
            area = dict(project=project, organization="V01", contract=project+"-CT-01",
                        discipline="ALL", module="M01", package=project+"-PK-M01", revision="00",
                        status="issued", object_type="epc", object_id=ident)
            epc.check_route(area,role,details)
            require(ident not in outputs and len(fragment)<=4096)
            data = dict(schema="edwall.audit.epc/1", training=True, area=area, details=details)
            outputs[ident] = (ident+".json", dumps(data).encode())
    return outputs


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS epc_extract_batch (
               pin TEXT PRIMARY KEY, receipt TEXT NOT NULL, approval TEXT)""")


def intake(ws, user, body):
    pin = ws.epc_manifest
    require(user["role"] == "R03" and set(body) == {"action","files"} and isinstance(body["files"],dict))
    with ws.store.db() as db:
        acl.validate_actor(db,user)
        people = {}
        for role in epc.RECIPIENTS:
            name = ws.project+"-"+role
            require(db.execute("SELECT 1 FROM web_account WHERE scope=? AND name=? AND role=?",
                               (ws.scope,name,role)).fetchone() and not acl.same_employee(db,name,user["name"]))
            people[role] = name
    files = {key:b64decode(value,validate=True) for key,value in body["files"].items() if isinstance(value,str)}
    records = extracts(ws.project,checked_files(files,pin),people)
    event = register_upload.register(ws,user,records,"V01","ALL",stage="EPC")["event"]
    with ws.store.db(write=True) as db:
        acl.validate_actor(db,user)
        db.execute("INSERT OR IGNORE INTO epc_extract_batch VALUES(?,?,NULL)",(pin,dumps(event)))
        require(db.execute("SELECT receipt FROM epc_extract_batch WHERE pin=?", (pin,)).fetchone()[0]==dumps(event))
    return dict(delivery=event["delivery"], total=len(records))


def route(ws,user,body):
    pin = getattr(ws,"epc_manifest",None)
    require(pin and user["role"] in ("R03","R05") and isinstance(body,dict))
    if body == {"action": "requirements"}:
        require(user["role"] == "R03")
        with ws.store.db() as db:
            acl.validate_actor(db, user)
        codes = {c for group in epc.RECIPIENTS.values() for c in group.split()}
        return dict(required=required_files(ws.project, codes, BOOKS))
    if body.get("action")=="register":
        return intake(ws,user,body)
    require(body in ({"action":"list"},{"action":"approve","pin":pin}))
    approve = body["action"]=="approve"
    with ws.store.db(write=approve) as db:
        acl.validate_actor(db,user)
        batch=db.execute("SELECT receipt,approval FROM epc_extract_batch WHERE pin=?",(pin,)).fetchone()
        if not batch:
            require(not approve)
            return {}
        event=json.loads(batch[0])
        require(event["project"]==ws.project and (user["role"]=="R05" or user["name"]==event["actor"]))
        if approve:
            require(user["role"]=="R05" and not batch[1] and not acl.same_employee(db,user["name"],event["actor"]))
        items=[]
        for key,blob in db.execute("""SELECT m.logical_id,b.bytes FROM membership m
            JOIN source s ON m.source_id=s.id JOIN original b ON s.blob_id=b.id
            WHERE m.delivery_id=? ORDER BY m.logical_id""",(event["delivery"],)):
            data=json.loads(blob)
            who=data["details"]["recipient"]
            items.append(dict(id=key,account=who,source=data["details"]["source"]))
            if approve:
                ref=acl.bind(db,ws.project,ws.scope,event["delivery"],key,data["area"],event["actor"],data["details"])
                named_intake.log(db,user,ws.project,event["delivery"],"bind",ref,author=event["actor"],
                                 source=key,area=data["area"],parent=event["id"])
                acl.policy(db,user,dict(action="approve",subject=who,ref=ref,fields=COLUMNS,actions=RIGHTS))
        require(len(items)==sum(len(v.split()) for v in epc.RECIPIENTS.values()))
        if approve:
            db.execute("UPDATE epc_extract_batch SET approval=? WHERE pin=?",(user["name"],pin))
        return dict(pin=pin,items=items,event=event["id"],actor=event["actor"],approved=batch[1] or (user["name"] if approve else ""))


def features(ws, user):
    if not getattr(ws,"epc_manifest",None):
        return {}
    from .epc_dispatch import enabled
    return dict(epcDispatch=enabled(ws, user), epcIntake=user["role"] in ("R03", "R05"),
                epcSelection=user["role"] in epc.RECIPIENTS)
