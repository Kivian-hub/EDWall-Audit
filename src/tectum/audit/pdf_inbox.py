"""Local PDF inbox. The service owns the schedule and immutable document revisions."""
from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import document_links
from .server import now
from .pdf_tasks import ReviewTasks

ASSETS = Path(__file__).with_name("web_assets")
LIMIT = 128 * 1024 * 1024
LOG = logging.getLogger(__name__)


def check(value):
    if not value:
        raise ValueError("INVALID_PDF_REVIEW")


def issue_order(group):
    """One total order per document, shared with the offline links register."""
    by_date = any(not row["issue"] or row["issue"] == row["digest"][:12] for row in group)

    def sort_key(row):
        issue = row["issue"] or ""
        parts = re.findall(r"[0-9]+|[^0-9]+", issue.lower())
        natural = () if by_date else tuple((0, int(part)) if "0" <= part[0] <= "9" else (1, part)
                                            for part in parts)
        stamp = datetime.fromisoformat(row["at"])
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        key = json.dumps([row["name"], issue, row["digest"], row["package"]],
                         ensure_ascii=False, separators=(",", ":"))
        return int(row["sequence"] or 0), natural, int(stamp.timestamp()*1000), key

    return [row["id"] for row in sorted(group, key=sort_key)]


ISSUE_DETAILS = """
    coalesce(json_extract(draft,'$.documents[0].inspection.number'),name) AS number,
    coalesce(json_extract(draft,'$.documents[0].inspection.issue'),
             json_extract(draft,'$.documents[0].revision'),'') AS issue,
    json_extract(draft,'$.documents[0].standard.package') AS package,
    json_extract(draft,'$.documents[0].inspection.sequence') AS sequence,
    json_extract(draft,'$.documents[0].inspection.at') AS at
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def launch_args(executable, profile, origin, prefix):
    """Command line for the isolated PDF worker. Edge relaunches itself unless the compat-layer relaunch is skipped."""
    args = [executable, "--headless=new", "--disable-background-networking",
            "--disable-sync", "--no-first-run", "--disable-extensions", "--disable-gpu",
            "--no-default-browser-check", "--user-data-dir=" + profile,
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]
    if Path(executable).name.lower().startswith("msedge"):
        args.append("--edge-skip-compat-layer-relaunch")
    args.append(origin + prefix)
    return args


def browser():
    for name in ("msedge", "chromium", "chromium-browser", "google-chrome"):
        path = shutil.which(name)
        if path:
            return path
    for folder in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        for binary in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            candidate = Path(os.environ.get(folder, "")) / binary
            if candidate.is_absolute() and candidate.is_file():
                return str(candidate)
    raise ValueError("Install Edge or Chromium for scheduled PDF review")


PROCESS_SCRIPT = b"""
(async()=>{
 const ask=async path=>{const res=await fetch(path);if(!res.ok)throw Error();return res};
 const data=await (await ask("options")).json();
 if(data.control){
   const api=EDWallPDF, cfg=data.control;
   const raw=new Uint8Array(await (await ask("file")).arrayBuffer());
   const standard=await api.publication(new File([await (await ask("rules")).blob()],cfg.publication));
   const pageData=await EDWallReadPDF(raw);
   for(const loc of pageData){
     const {image,marks}=await EDWallReadPDF(raw,loc.page);
     Object.assign(loc,{marks,width:image.width,height:image.height});image.close();
   }
   const check=api.rangeReview(cfg.policy,cfg.rows,cfg.project);
   const records=check.results.filter(x=>x.documentRevision===cfg.revision);
   let report=api.scan({name:cfg.name,sha256:cfg.sha256,revision:cfg.revision,locations:pageData,standard,project:cfg.project});
   report=api.update(report,0,{number:cfg.number,issue:cfg.revision,reviewer:cfg.actor});
   report=api.accept(report,0,cfg.actor,cfg.reason,check);
   const used=new Set();
   for(const x of records){
     const doc=report.documents[0];
     const i=doc.items.findIndex((r,j)=>r.tag===x.tag&&!used.has(j));
     if(i<0)throw Error("SOURCE_MISMATCH");
     used.add(i);
     const item=doc.items[i];
     const line=pageData[item.page-1].text;
     if(!line.includes(x.line)||!line.includes(cfg.number)||!line.includes(x.date))throw Error("ADDRESS_MISMATCH");
     x.page=item.page;x.offset=item.offset;x.box=item.bounds;
     if(x.errors.length){
       const note=[cfg.number+"@"+cfg.revision,x.line,x.recipient,x.source,x.errors.map(code=>controlError(code,cfg.language!=="en")).join(", "),"Standard "+x.revision].join(" / ");
       report=api.review(report,0,i,{author:cfg.actor,action:"reject",suggestion:"",at:new Date().toISOString(),note});
     }
   }
   const base64=async blob=>{let s="";const b=new Uint8Array(await blob.arrayBuffer());for(let i=0;i<b.length;i+=4096)s+=String.fromCharCode(...b.subarray(i,i+4096));return btoa(s)};
   const ru=cfg.language!=="en";
   if(cfg.inspected){
     if(cfg.inspected.sha256!==cfg.sha256||cfg.inspected.pages.length!==pageData.length||
        !pageData.every((page,i)=>cfg.inspected.pages[i]===page.page))throw Error("INSPECTION_MISMATCH");
     report=api.update(report,0,{seen:cfg.inspected.pages,at:new Date().toISOString(),comment:cfg.reason});
   }
   const doc=report.documents[0];
   return {records,collisions:check.collisions,report:await api.pack(report),raw:pageData.map(x=>x.text),
       pdf:await base64(await api.attachment(doc,cfg.project,ru,records)),xlsx:await base64(api.workbook(doc,cfg.project,ru)),csv:api.csv(report,ru)};
 }
 if (data.evidenceCount) {
   const pages=[];
   async function identifiers(image,words){
     for(const word of words){
       if(!/^[0-9]{2}-[0-9]{2}-.+-.+-[0-9]+[A-Za-z]?$/.test(word.text)||
          /^[A-Z0-9-]+$/.test(word.text))continue;
       const reads=[];
       for(const margin of [4,12]){
         const x=Math.max(0,Math.floor(word.x)-margin),y=Math.max(0,Math.floor(word.y)-margin);
         const right=Math.min(image.width,Math.ceil(word.x+word.width)+margin);
         const bottom=Math.min(image.height,Math.ceil(word.y+word.height)+margin);
         const part=await createImageBitmap(image,x,y,right-x,bottom-y);
         try{
           const read=await EDWallOCR(part,{single:true,language:"eng"});
           reads.push(read.map(w=>w.text).join("").trim());
         }finally{part.close();}
       }
       word.readings=reads;
     }
   }
   for (let index=0;index<data.evidenceCount;index++) {
     const raw=new Uint8Array(await (await ask("pdf-"+index)).arrayBuffer());
     const sha=await crypto.subtle.digest("SHA-256",raw);
     const hash=Array.from(new Uint8Array(sha),b=>b.toString(16).padStart(2,"0")).join("");
     const text=(await EDWallReadPDF(raw)).map(page=>page.text);
     for(let i=0;i<text.length;i++)if(!text[i].trim()){
       const {image}=await EDWallReadPDF(raw,i+1);
       try{
         const words=await EDWallOCR(image,{language:"eng+rus"});
         await identifiers(image,words);
         text[i]={method:"ocr",width:image.width,height:image.height,words};
       }finally{image.close();}
     }
     pages.push({hash,text});
   }
   return pages;
 }
 if(data.review){
   const review=EDWallPDF.validate(data.review);
   for(const d of review.documents)for(const item of d.items){
     if(item.kind==="exact" && !item.classes.every(c=>d.inspection.rules.some(r=>
       r.id===c.id && r.expression===c.expression && r.case_sensitive===c.case_sensitive)))throw Error();
   }
   return {links:EDWallPDF.toLinks(review,"Audit"),clean:EDWallPDF.checkedRegistry(review)};
 }
 const standard=await EDWallPDF.publication(new File([await (await ask("rules")).blob()],data.filename));
 const bytes=new Uint8Array(await (await ask("file")).arrayBuffer());
 const result=await EDWallPDF.inspectPDF({...data,standard,bytes});
 return result;
})().catch(()=>null).then(result=>fetch("result",{method:"POST",body:JSON.stringify(result)}));
"""


def analyze(executable, pdf, rules, options, stop, *, documents=None):
    """Run the packaged PDF.js, OCR and Standard evaluator with no interactive tab."""
    token = secrets.token_urlsafe(32)
    prefix = "/" + token + "/"
    complete = threading.Event()
    response = []
    assets = ["control_terms.js", "document-register.js", "pdf-reader.js", "ocr-loader.js", "pdf-review.js"]
    page = ('<!doctype html><meta charset="utf-8"><title>Local processing</title>' +
            "".join(f'<script src="{key}"></script>' for key in [*assets, "process.js"])).encode()
    files = {"file": pdf, "rules": rules, "options": json.dumps(options).encode(), "": page, "process.js": PROCESS_SCRIPT}
    if documents is not None:
        check(0 < len(documents) <= 128 and sum(map(len, documents)) <= LIMIT)
        files.update({f"pdf-{i}": data for i, data in enumerate(documents)})
        files["options"] = json.dumps({"evidenceCount": len(documents)}).encode()

    class Worker(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            self.request.settimeout(20)
            super().setup()

        def authorized(self):
            return self.path.startswith(prefix) and self.headers.get("Host") == address

        def do_GET(self):
            path = self.path[len(prefix):]
            if not self.authorized() or (path not in files and path not in assets and path != "offline-ocr.js"):
                return self.send_error(404)
            data = (ASSETS / path).read_bytes() if path == "offline-ocr.js" or path in assets else files[path]
            self.send_response(200)
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; "
                             "worker-src blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "text/javascript" if path.endswith(".js") else
                             "text/html" if not path else "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if not self.authorized() or self.path != prefix+"result" or self.headers.get("Origin") != origin:
                return self.send_error(403)
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= LIMIT:
                return self.send_error(413)
            response.append(self.rfile.read(length))
            self.send_response(204)
            self.end_headers()
            complete.set()

    with tempfile.TemporaryDirectory(prefix="pdf-check-", ignore_cleanup_errors=True) as profile, \
            ThreadingHTTPServer(("127.0.0.1", 0), Worker) as http:
        address = f"127.0.0.1:{http.server_port}"
        origin = "http://" + address
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        proc = None
        try:
            cmd = launch_args(executable, profile, origin, prefix)
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            for _ in range(3600):
                if complete.wait(0.5):
                    result = json.loads(response[0])
                    if "control" in options:
                        check(result and result["report"]["report"]["documents"][0]["sha256"] == digest(pdf))
                        return result
                    if documents is not None:
                        check(isinstance(result, list) and len(result) == len(documents))
                        check(all(item["hash"] == digest(raw) and isinstance(item["text"], list)
                                  for item, raw in zip(result, documents)))
                        return [item["text"] for item in result]
                    if "review" in options:
                        check(result and result["links"] and result["clean"])
                        return result
                    check(result and result["project"] == options["project"] and
                          result["documents"][0]["sha256"] == digest(pdf))
                    return result
                if stop.is_set() or proc.poll() is not None:
                    break
            raise RuntimeError("PDF processing interrupted")
        finally:
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            http.shutdown()
            thread.join()


def serialize(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _needs_original(item):
    """Mirror the browser gate for newly submitted decisions on immutable findings."""
    token = item.get("literal") or item["tag"]
    rect = item.get("box") or item.get("bounds")
    rec = item.get("recognition")
    return bool(item.get("rescan") or item.get("literal") or item.get("alternative")
                or (item.get("method") == "ocr" and item.get("kind") == "near")
                or (re.search("[A-Za-z]", token) and re.search("[\u0400-\u052f]", token))
                or re.search(r"-[ \t]+\d", token)
                or (rec and (rec["joined"] or rec["score"] is None or rec["score"] < 70))
                or (rect and (rect[0] < .001 or rect[1] < .001 or
                              rect[0] + rect[2] > .999 or rect[1] + rect[3] > .999)))


class Inbox:
    def __init__(self, workspace, folder, standard, minutes, at=None, outbox=None):
        self.ws = workspace
        self.root = Path(folder).resolve(strict=True)
        self.standard = Path(standard).resolve(strict=True)
        self.minutes, self.at = minutes, at
        if not self.root.is_dir() or self.standard.suffix.lower() not in (".xlsx", ".zip") or not (
                1 <= minutes <= 1440) or (at and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", at)):
            raise ValueError("Check PDF directory, rules and schedule")
        # Use a private sibling of the database unless the administrator
        # explicitly chooses another exchange directory.
        self.outbox = Path(outbox or str(workspace.store.path) + ".exports").resolve()
        if self.root == self.outbox:
            raise ValueError("Use a separate exchange directory")
        self.outbox.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.engine = browser()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.active = False
        self.problem = False
        self.delivery_problem = False
        self.delivery_lock = threading.Lock()
        self.reviews = ReviewTasks()
        self.next = None
        with self.ws.store.db(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS pdf_inspection(
                id TEXT PRIMARY KEY, name TEXT, digest TEXT, publication TEXT, original BLOB,
                draft TEXT NOT NULL, state TEXT NOT NULL, version INTEGER NOT NULL, modified TEXT,
                by_user TEXT, handover TEXT, links TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS pdf_schedule(id TEXT PRIMARY KEY, completed TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS pdf_delivery(
                review TEXT, destination TEXT, completed TEXT, PRIMARY KEY(review, destination))""")
        self.schedule = digest(serialize([str(self.root),str(self.standard),at,minutes]).encode())

    def start(self):
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=32)
        self.reviews.close()

    def deliver(self):
        """Replay undelivered approvals after an interruption without editing a prior file."""
        if getattr(self.ws, "hub", None):
            self.ws.hub.wake.set()
            return
        if not self.delivery_lock.acquire(blocking=False):
            return
        try:
            destination = str(self.outbox)
            with self.ws.store.db() as db:
                pending = db.execute("""SELECT id FROM pdf_inspection WHERE state='checked'
                    AND id NOT IN (SELECT review FROM pdf_delivery WHERE destination=?)""",
                                     (destination,)).fetchall()
            for (key,) in pending:
                if self.stop.is_set():
                    break
                with self.ws.store.db() as db:
                    name, sha, full, clean = db.execute(
                        "SELECT name, digest, links, handover FROM pdf_inspection WHERE id=?", (key,)).fetchone()
                title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', Path(name).stem).strip(" .")[:68]
                filename = f"PDF - {title} - {sha[:12]} - {key[:12]}.json"
                for recipient, data in (("3D",full), ("Hub",full), ("Handover",clean)):
                    registry = json.loads(data)
                    if not registry["events"] and not registry.get("editions"):
                        continue
                    folder = self.outbox / recipient
                    folder.mkdir(mode=0o700, exist_ok=True)
                    check(folder.resolve() == folder and folder.is_dir())
                    path = folder / filename
                    envelope = dict(registry=registry,sha256=digest(serialize(registry).encode()))
                    payload = serialize(envelope).encode()
                    if path.exists():
                        check(not path.is_symlink() and path.is_file() and path.read_bytes() == payload)
                        continue
                    with tempfile.NamedTemporaryFile(dir=folder, delete=False, suffix=".part") as stream:
                        temp = Path(stream.name)
                        stream.write(payload)
                        stream.flush()
                        os.fsync(stream.fileno())
                    try:
                        # Exclusive creation. An existing file cannot be overwritten.
                        os.link(temp, path)
                    finally:
                        temp.unlink(missing_ok=True)
                with self.ws.store.db(write=True) as db:
                    db.execute("INSERT OR IGNORE INTO pdf_delivery VALUES (?,?,?)", (key,destination,now()))
            self.delivery_problem = False
        except (OSError, ValueError, RuntimeError):
            self.delivery_problem = True
            LOG.exception("Could not export checked document links")
        finally:
            self.delivery_lock.release()

    def run(self):
        while not self.stop.is_set():
            try:
                self.deliver()
                current = datetime.now()
                with self.ws.store.db() as db:
                    row = db.execute("SELECT completed FROM pdf_schedule WHERE id=?", (self.schedule,)).fetchone()
                previous = datetime.fromisoformat(row[0]) if row else None
                if self.at:
                    scheduled = datetime.combine(current.date(),datetime.strptime(self.at,"%H:%M").time())
                    if current < scheduled:
                        scheduled -= timedelta(days=1)
                    due = (previous is None or previous < scheduled)
                    self.next = scheduled + timedelta(days=1)
                else:
                    due = not previous or current >= previous+timedelta(minutes=self.minutes)
                    self.next = (current if due else previous) + timedelta(minutes=self.minutes)
                if due:
                    self.active = True
                    self.scan()
                    if self.stop.is_set():
                        return
                    with self.ws.store.db(write=True) as db:
                        db.execute("INSERT OR REPLACE INTO pdf_schedule VALUES (?,?)",
                                   (self.schedule, current.isoformat()))
                    self.active = False
                    self.problem = False
                self.stop.wait(max(1,min(30,(self.next-datetime.now()).total_seconds())))
            except Exception:
                self.problem = True
                self.active = False
                LOG.exception("Cannot check PDF folder")
                self.stop.wait(30)

    def files(self):
        def failed(err):
            raise err
        for parent, folders, names in os.walk(self.root, onerror=failed, followlinks=False):
            path = Path(parent)
            folders[:] = [n for n in sorted(folders) if not (path/n).is_symlink() and
                          (path/n).resolve().is_relative_to(self.root) and not getattr(path/n,"is_junction",lambda:False)()]
            for name in sorted(names):
                f = path / name
                if f.suffix.lower()==".pdf" and not f.is_symlink() and f.resolve().is_relative_to(self.root) and f.is_file():
                    yield f

    def mask_history(self, publication):
        # The digest isolates publications. Interactive review and scheduled
        # scans then check the same Standard project, package and revision.
        with self.ws.store.db() as db:
            rows = db.execute("""
                SELECT state, json_extract(draft, '$.project'),
                       json_extract(draft, '$.documents[0].origin'),
                       json_extract(draft, '$.documents[0].standard'),
                       json_extract(draft, '$.documents[0].inspection.masks'),
                       json_extract(draft, '$.documents[0].inspection.at')
                FROM pdf_inspection WHERE publication=? AND state IN ('checked','working')
                  AND json_extract(draft, '$.project')=?
                  AND json_array_length(draft, '$.documents[0].inspection.masks')>0
                """, (publication, self.ws.project))
            return [dict(project=project, origin=origin, standard=json.loads(standard),
                         masks=json.loads(masks), checked=state == "checked" and bool(at))
                    for state, project, origin, standard, masks, at in rows if standard and origin == "Audit"]

    def scan(self):
        check(0 < self.standard.stat().st_size <= 32*1024*1024)
        rules = self.standard.read_bytes()
        publication = digest(rules)
        history = self.mask_history(publication)
        for path in self.files():
            if self.stop.is_set():
                return
            name = path.relative_to(self.root).as_posix()
            pdf, sha = b"", ""
            try:
                before = path.stat()
                check(0 < before.st_size <= LIMIT and len(name)<=512)
                pdf = path.read_bytes()
                if before.st_mtime_ns != path.stat().st_mtime_ns or before.st_size != len(pdf):
                    continue
                sha = digest(pdf)
                key = digest(serialize([name,sha,publication]).encode())
                with self.ws.store.db() as db:
                    if db.execute("SELECT 1 FROM pdf_inspection WHERE id=? AND state!='failed'",(key,)).fetchone():
                        continue
                config = dict(name=name, revision="", project=self.ws.project,
                              filename=self.standard.name, history=history)
                data = analyze(self.engine,pdf,rules,config,self.stop)
                state = "working"
            except Exception:
                if self.stop.is_set():
                    return
                LOG.exception("PDF needs attention: %s",name)
                key = digest(serialize([name,sha,publication]).encode())
                state, data, pdf = "failed", {}, b""
            with self.ws.store.db(write=True) as db:
                db.execute("DELETE FROM pdf_inspection WHERE name=? AND state='failed'",(name,))
                db.execute("""INSERT OR IGNORE INTO pdf_inspection VALUES (?,?,?,?,?,?,?,1,?,?,NULL,NULL)""",
                           (key,name,sha,publication,pdf,serialize(data),state,now(),""))

    def listing(self):
        with self.ws.store.db() as db:
            rows = db.execute("SELECT id,name,digest,state,modified,by_user,version,publication," +
                              ISSUE_DETAILS + " FROM pdf_inspection ORDER BY modified DESC,name").fetchall()
        try:
            stamp=digest(self.standard.read_bytes())
        except OSError:
            stamp=None
        groups={}
        for r in rows:
            if r["state"]=="checked":
                groups.setdefault(r["number"],[]).append(r)
        issued={number:issue_order(group)[-1] for number,group in groups.items()}
        items=[]
        for r in rows:
            item=dict(r)
            item.pop("at")
            item.pop("package")
            item["archived"]=item["state"]=="checked" and issued.get(item["number"])!=item["id"]
            item["stale"]=bool(stamp and stamp!=item.pop("publication"))
            items.append(item)
        return dict(items=items,running=self.active, problem=self.problem,
                    delivery_problem=self.delivery_problem,
                    folder=self.root.name,interval=self.minutes,at=self.at,
                    next=self.next.isoformat(timespec="minutes") if self.next else None)

    @staticmethod
    def prior(db,key,doc):
        number=doc["inspection"].get("number") or doc["name"]
        rows=db.execute("SELECT id,name,digest,"+ISSUE_DETAILS+"""
            FROM pdf_inspection WHERE state='checked'
            AND coalesce(json_extract(draft,'$.documents[0].inspection.number'),name)=?""",
                        (number,)).fetchall()
        ordered=issue_order(rows)
        index=ordered.index(key) if key in ordered else len(ordered)
        if not index:
            return None
        return db.execute("SELECT id,draft FROM pdf_inspection WHERE id=?", (ordered[index-1],)).fetchone()

    def get(self,key,kind):
        columns={"file":"original","report":"draft","handover":"handover","links":"links"}
        check(kind in columns)
        with self.ws.store.db() as db:
            row=db.execute("SELECT version,state,"+columns[kind]+" FROM pdf_inspection WHERE id=?",(key,)).fetchone()
            check(row and row[1]!="failed" and row[2] is not None)
            prior = self.prior(db,key,json.loads(row[2])["documents"][0]) if kind=="report" else None
            if kind=="file":
                return row[2]
            result=dict(version=row[0],report=json.loads(row[2]))
            if prior:
                result.update(predecessor=prior[0],previous=json.loads(prior[1])["documents"][0])
            return result


    def save(self, key, body, account, *, asynchronous=False, authorize=None):
        check(isinstance(body, dict) and type(body.get("version")) is int)
        if asynchronous:
            # Fail stale requests before allocating a worker or starting a browser.
            with self.ws.store.db() as db:
                row = db.execute("SELECT version,state FROM pdf_inspection WHERE id=?", (key,)).fetchone()
            if not row or row[0] != body["version"] or row[1] != "working":
                raise ValueError("STALE_PDF_REVIEW")
            return self.reviews.start(key, account["view"], lambda: self._save(key, body, account, authorize))
        with self.reviews.writing(key):
            return self._save(key, body, account, authorize)

    def _save(self, key, body, account, authorize):
        # Compare the server's original recognition and every recorded decision.
        # A stale browser may neither replace a review nor modify a checked issue.
        record = self.get(key,"report")
        if record["version"] != body["version"]:
            raise ValueError("STALE_PDF_REVIEW")
        if "predecessor" in body or "predecessor" in record:
            check(body.get("predecessor")==record.get("predecessor"))
            body={k:v for k,v in body.items() if k!="predecessor"}
        check(body.keys()=={"version","report"} and isinstance(body["report"],dict))
        old = record["report"]["documents"][0]
        nxt = body["report"]
        check(nxt.keys()==record["report"].keys() and nxt["project"]==self.ws.project and
              nxt["schema"]==record["report"]["schema"] and len(nxt["documents"])==1)
        doc=nxt["documents"][0]
        def original(d):
            return {k:v for k,v in d.items() if k not in {"inspection","items"}}
        check(original(old)==original(doc))
        prev,meta=old["inspection"],doc["inspection"]
        check(isinstance(meta,dict) and isinstance(meta.get("seen"),list)
              and len(meta["seen"])<=doc["pages"] and len(set(meta["seen"]))==len(meta["seen"])
              and all(type(p) is int and 1<=p<=doc["pages"] for p in meta["seen"]))
        check(isinstance(meta.get("sequence",""),str) and
              re.fullmatch(r"(?:[1-9][0-9]{0,8})?",meta.get("sequence","")))
        check((meta.keys()-{"sequence"}) in (prev.keys()-{"sequence"},
                                            (prev.keys()-{"sequence"})|{"number","issue"}) and
              all(isinstance(meta.get(k,""),str) and len(meta.get(k,""))<=512 for k in ("number","issue")) and not prev["at"] and meta["ocr"]==prev["ocr"] and
              meta.get("extraction")==prev.get("extraction") and meta["rules"]==prev["rules"] and
              meta["reviewer"] in ("",account["name"],prev["reviewer"]) and
              type(meta["comment"]) is str and len(meta["comment"])<=4096)
        if any(item["reviews"] for item in old["items"]):
            check(all(not prev.get(k) or meta.get(k) == prev[k] for k in ("number", "issue")))
        check(isinstance(meta["masks"],list) and meta["masks"][:len(prev["masks"])]==prev["masks"]
              and len(meta["masks"])-len(prev["masks"])<=len(doc["items"])-len(old["items"]))
        check(len(doc["items"])>=len(old["items"]) and len(doc["items"])<=150000 and
              len(meta["masks"])<=150000 and all(isinstance(x,str) and 0<len(x)<=240 for x in meta["masks"]))
        for i,item in enumerate(doc["items"]):
            check(isinstance(item,dict) and isinstance(item.get("reviews"),list) and len(item["reviews"])<=1000)
            if i<len(old["items"]):
                prior=old["items"][i]
                check({**prior,"reviews":item["reviews"]}==item)
                history=prior["reviews"]
                check(item["reviews"][:len(history)]==history)
            else:
                history=[]
                check(item.keys()=={"tag","kind","page","offset","fragment","classes","reviews","box","method"}
                      and item["kind"] in ("near","exact") and isinstance(item["tag"],str)
                      and re.fullmatch(r"[\w.:/-]{1,128}",item["tag"]) and item["classes"]
                      and 0<=item["offset"]<=2000000 and item["box"][2]>0 and item["box"][3]>0
                      and item["box"][0]+item["box"][2]<=1.00001 and item["box"][1]+item["box"][3]<=1.00001)
                check(item.get("method")=="manual" and len(item["box"])==4 and
                      all(isinstance(v,(int,float)) and 0<=v<=1 for v in item["box"]) and
                      1<=item["page"]<=doc["pages"] and item["fragment"]==item["tag"] and
                      all(c in meta["rules"] or c["id"]=="candidate" for c in item["classes"]))
            for decision in item["reviews"][len(history):]:
                check(isinstance(decision,dict) and decision.keys()=={"action","note","author","at","suggestion"}
                      and isinstance(decision["note"],str) and len(decision["note"])<=4096
                      and isinstance(decision["suggestion"],str) and len(decision["suggestion"])<=128
                      and isinstance(decision["at"],str) and len(decision["at"])<=64)
                datetime.fromisoformat(decision["at"])
                if decision.get("action") in ("correct", "confirm") and _needs_original(item):
                    check(item["page"] in meta["seen"])
                check(decision["author"]==account["name"] and decision["note"].strip() and
                      decision["action"] in ("reject","confirm","correct","comment"))
        state="checked" if meta["at"] else "working"
        links=clean=None
        if state=="checked":
            check(len(meta["seen"])==doc["pages"])
            check(meta["reviewer"]==account["name"] and (meta["comment"].strip() or
                  not (doc["unreadable"] or doc["unsupported"])))
            # Derive both outgoing registries from server-controlled masks, never
            # from a registry submitted in the request.
            built=analyze(self.engine,b"",b"",{"review":nxt},self.stop)
            links,clean=built["links"],built["clean"]
        if authorize:
            authorize()
        with self.ws.store.db(write=True) as db:
            if links:
                active=self.prior(db,key,doc)
                if (meta.get("number") or doc["name"])==(prev.get("number") or old["name"]):
                    check((active[0] if active else None)==record.get("predecessor"))
                document_links.add_editions(db,links.get("editions",[]))
            updated=db.execute("""UPDATE pdf_inspection SET draft=?, state=?, version=version+1,
                modified=?,by_user=?,links=?,handover=? WHERE id=? AND version=? AND state='working'""",
                (serialize(nxt),state,now(),account["name"],serialize(links) if links else None,
                 serialize(clean) if clean else None,key,body["version"]))
            if updated.rowcount != 1:
                raise ValueError("STALE_PDF_REVIEW")
            if links:
                previous={e["id"]:e for e in (json.loads(r[0]) for r in db.execute("SELECT body FROM document_link_event"))}
                check(len(set(previous).union(e["id"] for e in links["events"]))<=150000)
                for event in links["events"]:
                    document_links.validate(event,previous)
                    if event["id"] in previous:
                        check(previous[event["id"]]==event)
                        continue
                    db.execute("INSERT INTO document_link_event(event_id,body,recorded_by,recorded_at) VALUES (?,?,?,?)",
                               (event["id"],serialize(event),account["name"],now()))
                    previous[event["id"]]=event
        if state=="checked":
            self.deliver()
        return dict(version=record["version"]+1,state=state,delivery_problem=self.delivery_problem)
