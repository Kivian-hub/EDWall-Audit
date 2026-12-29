"""Check complete source inventories at the server boundary, including a persisted refusal."""

import base64
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from threading import Thread

runtime, folder = [Path(p).resolve() for p in sys.argv[1:]]
local = Path(__file__).resolve().parents[1] / ".local"
assert all(p.is_relative_to(local) for p in (runtime, folder))
for name, digest in json.loads((runtime / "checksums.json").read_bytes()).items():
    assert sha256((runtime / name).read_bytes()).hexdigest() == digest
sys.path.insert(0, str(runtime / "src"))
from tectum.audit.web import Workspace, Handler, LocalServer, SourceAdapters
from tectum.audit.sources import POLICY
from tectum.audit.review_support import lookup

folder.mkdir()
root = folder / "inputs"
root.mkdir()
result = []
database = folder / "inputs.sqlite"
space = Workspace(database, "Station", "Pumps")
password = secrets.token_urlsafe(18)
space.account("Test", "operator", "Pumps", password)
space.adapters = SourceAdapters(["Workshop=" + str(root)])
cookie = ""


def request(path, body=None, expected=200):
    with closing(HTTPConnection("127.0.0.1", server.server_port,timeout=90)) as client:
        headers = {"Origin":server.origin, "Cookie":cookie, "Content-Type":"application/json"}
        client.request("POST" if body else "GET", path, json.dumps(body).encode() if body else None, headers)
        reply = client.getresponse()
        content = reply.read()
        assert reply.status == expected, (reply.status,expected,content[:240])
        return content,reply


def scenarios():
    global cookie
    _, login = request("/api/login",dict(name="Test",password=password))
    cookie = login.getheader("Set-Cookie").split(";")[0]
    issue = request("/api/e16", expected=403)[1].getheader("Audit-Reference")
    # Use separate supplier streams for each committed boundary.
    cases = []
    for name, limit in [("descriptor",1048576),("sourceId",160),("files",2048),("file",33554432),("total",268435456)]:
        for delta in (-1,0,1):
            cases.append((name,limit+delta,delta))
    assert (POLICY["maxDescriptor"],POLICY["maxFiles"],POLICY["maxFile"],POLICY["maxTotal"]) == (1048576,2048,33554432,268435456)
    # Distinct names are required, identical content is permitted. Actual full
    # bytes are streamed and checked for each member, including the 256 MiB case.
    def member(count, size, name):
        file = root/f"{name}-{count}.txt"
        if file.exists():
            assert file.stat().st_size==size
        else:
            with file.open("xb") as stream:
                stream.write(b"7"*size)
        return dict(id=f"Original-{count}",action="add",path=file.name,
                    bytes=size, sha256=sha256(file.read_bytes()).hexdigest())
    tiny = [member(i,1,"Sample") for i in range(2049)]
    full = [member(i,33554432,"Table") for i in range(8)]
    for name, size, delta in cases:
        if name=="files":
            items = tiny[:size]
        elif name=="sourceId":
            items = [dict(tiny[0],id="0"*(size-1)+"7")]
        elif name=="file":
            items = [member(size,size,"Original")]
        elif name=="total":
            items = full[:7]+[member(size,33554431,"Last")] if delta<0 else full+(tiny[8:9] if delta>0 else [])
        else:
            items = tiny[:1]
        record=dict(format="audit-source-1",project="Station",scope="Pumps",supplier=f"{name}-{size}",
                    discipline="Mechanical",stage="Pilot",generation="Test",mode="full",revision="R1",
                    fullBase=None,previous=None,files=items)
        raw=json.dumps(record,separators=(",",":")).encode()
        if name=="descriptor":
            raw=raw.ljust(size,b" ")
        before=json.loads(request("/api/sources")[0])
        content,reply=request("/api/sources",dict(adapter="Workshop",descriptor=base64.b64encode(raw).decode()),
                              expected=400 if delta>0 else 201)
        parsed=json.loads(content)
        after=json.loads(request("/api/sources")[0])
        if delta>0:
            assert before==after
            code={"files":"INVALID_INVENTORY","sourceId":"INVALID_SOURCE_ID","file":"INVALID_FILE",
                  "total":"DELIVERY_LIMIT","descriptor":"DESCRIPTOR_LIMIT"}[name]
            assert parsed["error"].startswith(code),parsed
        else:
            assert len(after)==len(before)+1
            assert parsed["sha256"]==sha256(raw).hexdigest()
            assert {(r["id"],r["bytes"],r["sha256"]) for r in parsed["sources"]}=={
                (r["id"],r["bytes"],r["sha256"]) for r in items}
            assert request("/api/sources/"+str(parsed["id"])+"/descriptor")[0]==raw
            code="registered"
        result.append(dict(limit=name,value=size,status=reply.status,reason=code,
                           descriptor=sha256(raw).hexdigest(),sourceCount=len(items),
                           bytes=sum(r["bytes"] for r in items),before=len(before),after=len(after)))
        print(result[-1],flush=True)
    return issue


with LocalServer(("127.0.0.1",0),Handler) as server:
    server.workspace = space
    server.origin = f"http://127.0.0.1:{server.server_port}"
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        number = scenarios()
    finally:
        server.shutdown()
        thread.join()
        space.worker.shutdown()
print("Stopped server. Checking offline lookup.")
for lang in ("en","ru"):
    for ref,db,expected in [(number,database,0),("000000-000000-000000",database,1),
                            (number,folder/"missing.sqlite",2)]:
        cmd = [sys.executable,"-B","-X","utf8","-m","tectum.audit.review_support",str(db),ref]
        if lang=="ru":
            cmd.append("--ru")
        probe=subprocess.run(cmd,env={**os.environ,"PYTHONPATH":str(runtime/"src")},
                             capture_output=True,text=True,encoding="utf-8")
        print("Command",cmd,"exit",probe.returncode,probe.stdout,probe.stderr)
        assert probe.returncode==expected and not (folder/"missing.sqlite").exists()
        if not expected:
            assert probe.stdout.strip()==lookup(db,ref,russian=lang=="ru")
            assert ("Открытие согласования" if lang=="ru" else "Open a review") in probe.stdout
        assert not any(marker in probe.stdout+probe.stderr for marker in ("Test","Station","Pumps","PRIVATE","sqlite",password))
(folder/"result.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
