"""Receive original register bytes from the employee's file chooser, retaining intake provenance."""
from base64 import b64decode,b64encode
import json
from io import BytesIO
from zipfile import ZipFile,BadZipFile
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from . import assignments as acl, named_intake
from .analytics import extract
from .assignments import dumps,require
from .sources import checked_path, POLICY


def unpack(raw):
    seen=set()
    files={}
    try:
        with ZipFile(BytesIO(raw)) as z:
            members=z.infolist()
            require(0<len(members)<=POLICY["maxFiles"] and sum(m.file_size for m in members)<=POLICY["maxTotal"])
            for member in members:
                key=member.filename
                require(":" not in key and not member.is_dir() and member.file_size<=POLICY["maxFile"]
                        and key.casefold() not in seen and key==member.orig_filename
                        and not member.flag_bits&1 and member.external_attr>>28!=10)
                checked_path(key)
                seen.add(key.casefold())
                files[key]=z.read(member)
    except (BadZipFile,NotImplementedError):
        raise ValueError("Invalid delivery") from None
    return files


def equipment(raw,project):
    columns,rows=extract(raw)
    require({"ID","Изделие","Тег"}<=set(columns) and rows)
    tags=set()
    names=set()
    for _,row in rows:
        ident=row["ID"]
        require(ident.startswith(project+"-") and len(ident)>len(project)+1 and ident not in tags)
        tags.add(ident)
        if row["Изделие"]:
            names.add(row["Изделие"])
    return dict(rows=len(tags),equipment=len(names))


def register(ws,user,files,supplier,discipline,revision="00",previous=None,stage="CHECK",row_tables=None):
    """Only locally defined logical IDs and filenames are written to a private temporary directory."""
    require(user["role"]=="R03" and files)
    with TemporaryDirectory() as temp:
        root=Path(temp)
        members=[]
        for key,(filename,raw) in sorted(files.items()):
            path=root.joinpath(*checked_path(filename))
            require(path.resolve().is_relative_to(root.resolve()))
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open("xb") as f:
                f.write(raw)
            members.append(dict(id=key,action="add",path=filename,sha256=sha256(raw).hexdigest(),bytes=len(raw)))
        info=dict(format="audit-source-1",project=ws.project,supplier=supplier,scope=ws.scope,
                  discipline=discipline,stage=stage,revision=revision,generation="1",mode="full",
                  previous=previous,fullBase=None,rowTables=row_tables or [],files=members)
        desc=dumps(info).encode()
        adapter=named_intake.stage(ws,root,desc,user["name"])
        try:
            return named_intake.perform(ws,user,dict(action="register",adapter=adapter,
                                                     descriptor=b64encode(desc).decode()))
        finally:
            with ws.lock:
                ws.presentations.pop(adapter,None)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS register_upload(
        delivery INTEGER PRIMARY KEY REFERENCES delivery(id), event TEXT NOT NULL, stats TEXT NOT NULL,
        grant_id TEXT REFERENCES local_grant(id))""")


def route(ws,user,body):
    op=body.get("action")
    with ws.store.db(write=op=="approve") as db:
        acl.validate_actor(db,user)
        require(user["role"] in ("R03","R05"))
        if op=="list":
            rows=[]
            for record,stats,key in db.execute("SELECT event,stats,grant_id FROM register_upload"):
                event=json.loads(record)
                if user["role"]=="R05" or event["actor"]==user["name"]:
                    rows.append(dict(event=event,stats=json.loads(stats),approved=key is not None))
            return rows
        if op=="approve":
            require(user["role"]=="R05" and set(body)=={"action","delivery"})
            row=db.execute("SELECT event FROM register_upload WHERE delivery=? AND grant_id IS NULL",
                           (body["delivery"],)).fetchone()
            require(row)
            event=json.loads(row[0])
            require(event["project"]==ws.project and not acl.same_employee(db,user["name"],event["actor"]))
            area=dict(project=ws.project,organization="Register",contract="C1",discipline="ALL",module="ALL",
                      package="Equipment",revision="00",status="approved",object_type="analysis",
                      object_id=ws.project+"-Equipment")
            ref=acl.bind(db,ws.project,ws.scope,event["delivery"],"Equipment",area,event["actor"])
            named_intake.log(db,user,ws.project,event["delivery"],"bind",ref,author=event["actor"],
                             source="Equipment",area=area,parent=event["id"])
            g=acl.policy(db,user,dict(action="approve",subject=event["actor"],ref=ref,
                                      fields=["id","dataset"],actions=["analyze","export"]))
            db.execute("UPDATE register_upload SET grant_id=? WHERE delivery=?",(g["id"],event["delivery"]))
            return g
    require(user["role"]=="R03" and set(body)=={"action","file"} and op=="equipment")
    raw=b64decode(body["file"],validate=True)
    stats=equipment(raw,ws.project)
    stats["sha256"]=sha256(raw).hexdigest()
    event=register(ws,user,{"Equipment":("Equipment.csv",raw)},"Register","ALL")["event"]
    with ws.store.db(write=True) as db:
        acl.validate_actor(db,user)
        db.execute("INSERT OR IGNORE INTO register_upload VALUES(?,?,?,NULL)",
                   (event["delivery"],dumps(event),dumps(stats)))
    return dict(event=event,stats=stats)
