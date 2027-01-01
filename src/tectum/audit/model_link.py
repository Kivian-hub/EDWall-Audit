"""Match selected model facts against registered IFC bytes. Never import drawing associations."""
import json
from . import exchange
from .assignments import dumps, require, validate_actor, visible
from .followup import _object, current, utc
from .register_inspection import ROOT, digest, original_files, table, unique, model_records


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS selected_model_facts (
        ref TEXT NOT NULL, manifest TEXT NOT NULL, actor TEXT NOT NULL, data TEXT NOT NULL,
        PRIMARY KEY(ref,manifest,actor))""")


def allowed(objects):
    return exchange.MODEL_ATTRIBUTES | {prefix+k for obj in objects
        for family,prefix in (("attrs","EDWall_Properties."),("eqattrs","EDWall_Equipment."))
        for k in obj[family]}


def verify(row, model):
    attrs=row["attributes"]
    uid=attrs["RecordId"]
    require(uid in model)
    obj=model[uid]
    require(row["tag"]==obj["tag"] and row["elementId"]==obj["guid"])
    require(sum(r["tag"]==row["tag"] for r in model.values())==1 and
            sum(r["guid"]==row["elementId"] for r in model.values())==1)
    values={**obj["meta"],**{"EDWall_Properties."+k:v for k,v in obj["attributes"].items()},
            **{"EDWall_Equipment."+k:v for k,v in obj["equipment"].items()}}
    require(all(values.get(k,"")==v for k,v in attrs.items()))
    return uid


def permitted(db,user,site,ref):
    row=db.execute("SELECT report FROM inspection WHERE ref=?",(ref,)).fetchone()
    kind="inspection" if row else "correction"
    entry=_object(db,user,ref,"reconcile",kind)
    if not row:
        row=db.execute("SELECT data FROM reinspection WHERE ref=?",(ref,)).fetchone()
    require(row)
    meta=json.loads(row[0])
    require(meta["project"]==site and meta["ref"]==ref and not meta.get("blocked") and not meta.get("partial"))
    return entry,meta


def dispatch(store,user,site,body):
    require(user["role"]=="R03" and user["name"]==site+"-R03")
    with store.db() as db:
        validate_actor(db,user)
        if body=={"action":"list"}:
            output=[]
            for raw, in db.execute("SELECT data FROM selected_model_facts WHERE actor=? ORDER BY rowid",(user["name"],)):
                card=json.loads(raw)
                if card["project"]!=site or not next(visible(db,user,"reconcile",card["ref"]),None):
                    continue
                if card["release"]:
                    ev=current(db,card["ref"],"Registry","release")
                    if not ev or card["release"]!=ev["id"]:
                        continue
                output.append(card)
            return output
        require(set(body)=={"action","packet"} and body["action"]=="inspect")
        packet=body["packet"]
        require(set(packet)=={"kind","manifest","files"} and packet["kind"]=="E10")
        raw,contents=exchange.decode({k:packet[k] for k in ("manifest","files")})
        manifest=json.loads(raw)
        require(manifest["projectId"]==site and manifest["producer"]=="edwall-3d" and manifest["synthetic"] is True)
        snap=json.loads(contents[exchange.PAYLOAD])["snapshot"]
        path="07_3D/"+site+".ifc"
        matches=[]
        for obj,_ in visible(db,user,"reconcile"):
            kind=json.loads(obj["area"])["object_type"]
            if kind not in ("inspection","correction"):
                continue
            sql="SELECT report FROM inspection WHERE ref=?" if kind=="inspection" else "SELECT data FROM reinspection WHERE ref=?"
            result=db.execute(sql,(obj["ref"],)).fetchone()
            if result:
                meta=json.loads(result[0])
                if not meta.get("blocked") and not meta.get("partial") and meta["hashes"].get(path)==snap["sourceSha256"]:
                    matches.append(obj["ref"])
        require(len(matches)==1)
        ref=matches[0]
        obj,meta=permitted(db,user,site,ref)
        source,old=permitted(db,user,site,meta.get("previous",ref))
        files=original_files(db,obj["delivery"])
        design=original_files(db,source["delivery"])["CAD/design.json"]
        require(digest(design)==old["hashes"]["CAD/design.json"] and digest(files[path])==snap["sourceSha256"])
        release=current(db,ref,"Registry","release")
        sources=meta.get("sources",{})
        if release:
            require(release["actor"]==site+"-R05" and release["project"]==site)
            rec=db.execute("SELECT data,sha FROM verification_file WHERE ref=? AND path='proof.json'",(ref,)).fetchone()
            require(rec and rec[1]==digest(rec[0]))
            sources=json.loads(rec[0])
    catalog=json.loads(design.decode("utf-8-sig"))
    require(catalog["project"]==site)
    root,summary,_=exchange.check_package(packet,"inbound",site,site+"-IFC",True,lambda pin:None,
                                            model_fields=allowed(catalog["objects"]))
    require(summary["rows"]==1 and not summary["withoutElement"])
    fact=root.payload["objects"][0]
    model=model_records(files[path],site)
    uid=verify(fact,model)
    pins=meta["hashes"]
    require(digest(files[ROOT+"Documents.csv"])==pins[ROOT+"Documents.csv"])
    docs=unique(table(files[ROOT+"Documents.csv"]),"Файл")
    links=[]
    if release:
        for filename,page in sources[uid].values():
            doc=docs[filename]
            require(doc["Номер"].startswith(site+"-") and digest(files[filename])==pins[filename])
            links.append(dict(producer="edwall-audit",project=site,revision=manifest["revision"],tag=fact["tag"],
                 verified=True,manifestSha256=digest(raw),document=doc["Номер"],page=page,
                 documentRevision=doc["Редакция"],documentSha256=pins[filename],release=release["id"]))
    card=dict(ref=ref,project=site,revision=manifest["revision"],manifest=digest(raw),source=digest(files[path]),
              record=uid,fact=fact,links=links,release=release["id"] if release else None,actor=user["name"],
              at=utc(),candidate=True,transferred=False)
    with store.db(write=True) as db:
        permitted(db,user,site,ref)
        permitted(db,user,site,meta.get("previous",ref))
        db.execute("INSERT OR IGNORE INTO selected_model_facts VALUES(?,?,?,?)",
                   (ref,digest(raw),user["name"],dumps(card)))
        saved=db.execute("SELECT data FROM selected_model_facts WHERE ref=? AND manifest=? AND actor=?",
                         (ref,digest(raw),user["name"])).fetchone()
        return json.loads(saved[0])
