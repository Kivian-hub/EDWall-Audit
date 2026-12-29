"""Drop actual replies at the HTTP boundary on a disposable, isolated Audit Server."""

from contextlib import closing, contextmanager
from hashlib import sha256
from http.client import HTTPConnection, RemoteDisconnected
from pathlib import Path
from threading import Thread
import json
import os
import secrets
import sys

runtime, folder = (Path(p).resolve() for p in sys.argv[1:])
local = Path(__file__).resolve().parents[1]/".local"
assert runtime.is_relative_to(local) and folder.is_relative_to(local)
for name,digest in json.loads((runtime / "checksums.json").read_bytes()).items():
    assert sha256((runtime / name).read_bytes()).hexdigest()==digest
sys.path.insert(0,str(runtime / "src"))
os.environ["PYTHONPATH"] = str(runtime / "src")
from tectum.audit.web import Workspace, LocalServer, Handler
from tectum.audit import ps01_profile

folder.mkdir()
database = folder/"training.sqlite"
interrupted = []
reports = []
secret = secrets.token_urlsafe(22)


class Drop(Handler):
    def dispatch(self,post):
        if post and self.headers.get("Exercise")=="before":
            self.payload()
            interrupted.append({"phase":"before","path":self.path})
            self.close_connection=True
            return
        super().dispatch(post)

    def reply(self,value,status=200,**headers):
        if self.headers.get("Exercise")=="after":
            interrupted.append({"phase":"after","path":self.path,"result":value,"status":status})
            self.close_connection=True
            return
        super().reply(value,status,**headers)


@contextmanager
def run():
    space = Workspace(database,"Pilot","Pumps")
    with LocalServer(("127.0.0.1",0),Drop) as server:
        server.workspace = space
        server.origin = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield space,server
        finally:
            server.shutdown()
            thread.join()
            space.worker.shutdown()


def call(path,token="",payload=None,phase="",expected=200):
    headers={"Origin":site.origin,"Cookie":token,"Content-Type":"application/json","Exercise":phase}
    with closing(HTTPConnection("127.0.0.1",site.server_port,timeout=20)) as client:
        client.request("POST" if payload is not None else "GET",path,json.dumps(payload) if payload is not None else None,headers)
        try:
            response=client.getresponse()
        except RemoteDisconnected:
            assert phase and interrupted[-1]["phase"]==phase and interrupted[-1]["path"]==path
            return None
        content=response.read()
        assert not phase and response.status==expected,(path,response.status,expected)
        if path=="/api/login" and expected==200:
            return response.getheader("Set-Cookie").split(";")[0]
        return json.loads(content)


def login(name="author",code=200):
    return call("/api/login",payload={"name":name,"password":secret},expected=code)


with run() as (workspace,site):
    for account in ("author","second"):
        workspace.account(account,"author","Pumps",secret)
    first=login()
    other=login("second")
    left=folder/"Orders.csv"
    right=folder/"Assignments.csv"
    left.write_bytes(b"work_id,cost,currency\r\n0001,12.75,EUR\r\n")
    right.write_bytes(b"assignment_id,work_id,contractor\r\n01,0001,East\r\n")
    profile=dict(ps01_profile(left,right),profileId="Unit costs")
    receipt=workspace.store.register(profile,expected=0,actor="author")
    key=workspace.store.enqueue(receipt["id"],receipt["revision"],left,[right],actor="author",
                                scope="Pumps",as_of="2026-12-27T14:00:00Z")
    _, lock=workspace.store._claim("author",key)
    lock.close()
    job="/api/jobs/"+key
    for action,event,state,status in (("recover","recovered","queued",409),
                                       ("cancel","cancelled","cancelled",200),
                                       ("uncancel","cancel_undone","queued",409),
                                       ("start","completed","completed",409)):
        before=call(job,first)
        path=job+"/"+action
        payload={} if action=="start" else {"expected":before["revision"]}
        assert call(path,other,payload,expected=403)=={"error":"ACCESS_DENIED"}
        call(path,first,payload,"before")
        assert call(job,first)==before
        call(path,first,payload,"after")
        if action=="start":
            workspace.tasks[key].result(timeout=30)
        after=call(job,first)
        assert interrupted[-1]["status"]==200
        assert after["state"]==state and sum(r["kind"]==event for r in after["events"])==1
        replay=call(path,first,payload,expected=status)
        unchanged=call(job,first)
        assert unchanged==after
        reports.append(dict(action=action,before=before,after=after,retryStatus=status,retry=replay,
                            noSecondChange=unchanged==after))
        print(action,"before unchanged, after",state,"replay",status,"once")
    assert len(after["artifacts"])==5
    workspace.remove("author")
    assert call(job,first,expected=401)=={"error":"SIGN_IN_REQUIRED"}
    assert call(job+"/report.json",first,expected=401)=={"error":"SIGN_IN_REQUIRED"}

with run() as (workspace,site):
    assert call(job,first,expected=401)=={"error":"SIGN_IN_REQUIRED"}
    assert login(code=401)=={"error":"INVALID_LOGIN"}
    assert call(job,login("second"))==after
    for artifact in after["artifacts"]:
        assert sha256(workspace.store.artifact(key,artifact["name"])).hexdigest()==artifact["sha"]
    print("Old account and session denied after restart. All five files match.")
assert len(interrupted)==8
(folder/"result.json").write_text(json.dumps({"requests":interrupted,"outcomes":reports},indent=2),encoding="utf-8")
