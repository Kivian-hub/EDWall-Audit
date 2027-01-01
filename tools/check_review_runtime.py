"""Exercise only installed code over loopback with Standard's synthetic evidence sample."""
from base64 import b64decode, b64encode
from contextlib import contextmanager
import csv
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread
from zipfile import ZipFile

runtime, sample, out = (Path(arg).resolve() for arg in sys.argv[1:])
assert out.is_relative_to(Path(__file__).resolve().parents[1] / ".local")
out.mkdir(exist_ok=False)
sha = lambda raw: sha256(raw).hexdigest()
pack = lambda value: json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
base = lambda raw: b64encode(raw).decode()
manifest = json.loads((runtime / "checksums.json").read_bytes())
for name, digest in manifest.items():
    assert sha((runtime / name).read_bytes()) == digest
sys.path.insert(0, str(runtime / "src"))
from tectum.audit.web import Workspace, LocalServer, Handler, MAX_BODY
from tectum.audit._wire.inspection import SOURCE, PAYLOAD, FACT_FIELDS
from tectum.audit._wire.package import inspect_package

raw = (sample / "next-policy.json").read_bytes()
policy = json.loads(raw)
standard = json.loads((sample / "next-requirements.json").read_bytes())
requirements = json.loads(b64decode(standard["manifest"]))
pin = {k: requirements[k] for k in ("projectId", "packageId", "revision", "kind")}
pin["manifestSha256"] = sha(b64decode(standard["manifest"]))
assert pin["manifestSha256"] == policy["manifestSha256"] and requirements["synthetic"] is True
assert {r["evidence"] for r in policy["rules"]} == {"dataSheet", "register", "certificate"}
print("Standard policy, requirements", sha(raw), sha((sample / "next-requirements.json").read_bytes()))
stamp = "2026-12-27T12:00:00Z"
results = []


def facts(source_policy=policy):
    rules = {r["classId"]: r for r in source_policy["rules"]}
    source = []
    for asset in source_policy["assets"]:
        rule = rules[asset["classId"]]
        value = {"certificate":"88.0", "register":"NC", "dataSheet":"15.5"}[rule["evidence"]]
        source.append({key: asset[key] for key in ("objectId", "site", "revision", "instance", "sourceCode",
                                                 "classId", "position")} | dict(propertyId=rule["propertyId"],
            raw=value, value=value, unit=rule["unit"], author="engineer", documentId="D-007", documentRevision="B",
            source="Supplier", evidence=rule["evidence"], observedAt=stamp))
    return source


def packet(source, revision="R2", package="Observations"):
    data = pack(source)
    payload = dict(sourceRevisions=[dict(documentId="D-007", revision="B")], observations=[
        {k: row[k] for k in FACT_FIELDS} | dict(status="checked", evidence=dict(
            fileSha256=sha(data), locator=f"{SOURCE}#/{i}")) for i, row in enumerate(source)])
    files = {PAYLOAD:pack(payload), SOURCE:data}
    meta = dict(schemaVersion="0.1.0", payloadVersion="0.1.0", profileVersion="0.1.0",
                scope=policy["scope"], projectId=policy["projectId"], createdAt=stamp, synthetic=True,
                revision=revision, limitations=[], completeness="complete", inputs=[pin],
                purpose="E11", packageId=package, producer="edwall-audit", kind="observations",
                files=[dict(path=k, sha256=sha(v), bytes=len(v)) for k,v in files.items()])
    return {"E04":standard, "E11":{"manifest":base(pack(meta)), "files":{k:base(v) for k,v in files.items()}}}


def open_workspace(db, document=raw):
    return Workspace(db, policy["projectId"], policy["scope"], training_e16=True,
                     expected_manifest_sha256=policy["manifestSha256"], inspection_policy=document)


@contextmanager
def serve(directory, document=raw):
    directory.mkdir()
    space = open_workspace(directory / "review.sqlite", document)
    for name, role in (("author","author"), ("reviewer","reviewer"), ("engineer","reviewer"), ("reader","reader"),
                       ("supplier","supplier"), ("operator","operator"), ("external","reader")):
        space.account(name,role,"Other" if name == "external" else policy["scope"], "Example-only-42")
    with LocalServer(("127.0.0.1",0), Handler) as server:
        server.workspace = space
        server.origin = f"http://127.0.0.1:{server.server_port}"
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()
            space.worker.shutdown(wait=True, cancel_futures=True)


def request(server, path, expected, cookie="", body=None, *, view="", length=None):
    hdr = {"Origin":server.origin, "Content-Type":"application/json", "Cookie":cookie}
    if view:
        hdr["Audit-View"] = view
    if length:
        hdr["Content-Length"] = str(length)
    client = HTTPConnection("127.0.0.1",server.server_port, timeout=30)
    try:
        client.request("POST" if body is not None else "GET", "/api/" + path,
                       body if isinstance(body,bytes) or body is None else pack(body), hdr)
        res = client.getresponse()
        content = res.read()
        assert res.status == expected, (path, res.status, expected, content[:300])
        reference = res.getheader("Audit-Reference")
        if path.startswith("e16") and expected >= 400:
            assert reference and b"Example-only" not in content and b"observations[" not in content
        results.append(dict(path=path,status=res.status,reference=reference,bytes=len(content)))
        if path == "login":
            return res.getheader("Set-Cookie").split(";")[0]
        if path == "me":
            return res.getheader("Audit-View")
        return json.loads(content) if res.getheader("Content-Type") == "application/json" else content
    finally:
        client.close()


def login(server, user):
    return request(server,"login",200,body={"name":user,"password":"Example-only-42"})


with serve(out / "api") as site:
    users = {k:login(site,k) for k in ("author","reviewer","reader","engineer","supplier","operator","external")}
    submit = lambda data, expected=201: request(site,"e16",expected,users["author"],data)
    good = packet(facts())
    case = submit(good)
    key = "e16/" + case["id"]
    assert case["inspection"]["eligible"] and case["inspection"]["selected"] == [0,1,2]
    assert submit(good) == case
    changed = facts()
    changed[1]["evidence"] = "dataSheet"
    submit(packet(changed),409)
    bad = submit(packet(changed,"R3"))
    incorrect = "e16/" + bad["id"]
    assert not bad["inspection"]["eligible"] and bad["inspection"]["checks"][1]["outcome"] == "source"
    review = dict(approved=[0,1,2],reason="Verified",outcome="publish")
    reject = dict(approved=[],reason="Missing certificate",outcome="changes_requested")
    request(site,incorrect+"/review",400,users["reviewer"],review)
    request(site,incorrect+"/review",400,users["reviewer"],review|{"approved":[0,2]})
    first = request(site,incorrect+"/review",200,users["reviewer"],reject)
    assert first == request(site,incorrect+"/review",200,users["reviewer"],reject)
    request(site,incorrect+"/review",409,users["reviewer"],reject|{"reason":"Changed"})
    request(site,incorrect+"/archive",400,users["reader"])
    request(site,key+"/review",403,users["engineer"],review)
    request(site,key+"/review",400,users["reviewer"],review|{"approved":[0,1]})
    published = request(site,key+"/review",200,users["reviewer"],review)
    assert published == request(site,key+"/review",200,users["reviewer"],review)
    archive = request(site,key+"/archive",200,users["reader"])
    for role, cookie in users.items():
        read = role in ("reader","author","reviewer","engineer")
        for path in ("e16",key,key+"/original/1",key+"/archive"):
            value = request(site,path,200 if read else 403,cookie)
            if read and path.endswith("archive"):
                assert value == archive
        if role != "author":
            request(site,"e16",403,cookie,good)
        if role not in ("reviewer","engineer"):
            request(site,key+"/review",403,cookie,review)
    stale = request(site,"me",200,users["reader"])
    site.workspace.remove("reader")
    for suffix in ("","/original/1","/archive"):
        request(site,key+suffix,401,users["reader"])
    site.workspace.account("reader","reader",policy["scope"],"Example-only-42")
    fresh = login(site,"reader")
    request(site,key,401,users["reader"])
    request(site,key+"/archive",401,fresh,view=stale)
    assert request(site,key+"/archive",200,fresh) == archive
    site.workspace.account("author","reviewer",policy["scope"],"Example-only-42")
    request(site,key+"/review",403,login(site,"author"),review)
    site.workspace.account("author","author",policy["scope"],"Example-only-42")
    users["author"] = login(site,"author")
    for field in ("sourceCode","site","position","instance","revision"):
        incorrect = facts()
        incorrect[1][field] = "old-M-102"
        assert submit(packet(incorrect,"R4"),400)["error"] == "SCOPE_MISMATCH"
    assert len(request(site,"e16",200,fresh)) == 2
    for delta in (-1,0,1):
        size = MAX_BODY + delta
        body = pack(good).ljust(size) if delta <= 0 else b""
        response = request(site,"e16",201 if delta <= 0 else 413,users["author"],body,length=size)
        assert delta > 0 or response == published
        rows = [facts()[0]] * (2000 + delta)
        trial = submit(packet(rows,"Rows"+str(len(rows))),201 if delta <= 0 else 400)
        if delta <= 0:
            assert len(trial["observations"]) == len(rows) and not trial["inspection"]["eligible"]
        else:
            assert trial["error"] == "E16_OBSERVATION_LIMIT"
        package = "Z" * (96 + delta)
        test = submit(packet(facts(),package=package),201 if delta <= 0 else 400)
        if delta <= 0:
            assert test["observationsPin"]["packageId"] == package
            path = "e16/" + test["id"] + "/review"
            request(site,path,200,users["reviewer"],review|{"reason":"a"*(2000+delta)})
        else:
            draft = submit(packet(facts(),"Reason"))
            request(site,"e16/"+draft["id"]+"/review",400,users["reviewer"],review|{"reason":"a"*2001})
        print("Size, rows, package, reason",size,len(rows),len(package),2000+delta,"checked")

api_db = out/"api"/"review.sqlite"
other = pack(policy | {"organization":"EPC South"})
for candidate in (other,None):
    try:
        open_workspace(api_db,candidate)
        raise AssertionError("Organization was not checked")
    except ValueError as exc:
        assert str(exc) == "ORGANIZATION_MISMATCH"
with serve(out/"other",other) as site:
    assert request(site,"e16",200,login(site,"reader")) == []
    request(site,key+"/archive",404,login(site,"reader"))
    separate = request(site,"e16",201,login(site,"author"),good)
    assert separate["decision"] is None and separate["inspection"]["organization"] == "EPC South"
reopened = open_workspace(api_db)
assert reopened.e16.archive(case["id"]) == archive
reopened.worker.shutdown()
(out / "http.json").write_bytes(pack(results))
print("API calls",len(results), "refusals",sum(bool(r["reference"]) for r in results))
wrong = facts()
wrong[1]["evidence"] = "dataSheet"
for name,value in (("requirements",standard), ("observations",good["E11"]), ("wrong",packet(wrong,"R1")["E11"]),
                   ("earlier",json.loads((sample/"requirements.json").read_bytes()))):
    (out/(name+".json")).write_bytes(pack(value))
for lang in ("en","ru"):
    folder = out / lang
    with serve(folder) as site:
        subprocess.run(["node",str(Path(__file__).with_suffix(".cjs")),site.origin,str(folder),lang],check=True,timeout=150)
        assert len(site.workspace.e16.list()) == 2
        assert (folder/"Agreed-data.zip").read_bytes() == site.workspace.e16.archive(case["id"])
    with ZipFile(folder/"Agreed-data.zip") as bundle:
        assert bundle.testzip() is None
        assert sorted(bundle.namelist()) == ["files/data/inspection.json","files/data/payload.json","files/data/review.json","manifest.json"]
        files = {k.removeprefix("files/"):bundle.read(k) for k in bundle.namelist() if k.startswith("files/")}
        inspect_package(bundle.read("manifest.json"),files,project_id=policy["projectId"],purpose="E16",training=True)
        assert json.loads(files["data/inspection.json"]) == case["inspection"]
        assert len(json.loads(files[PAYLOAD])["values"]) == 3
        assert (folder/"original").read_bytes() == pack(facts())
    with (folder/"proof.csv").open(encoding="utf-8-sig",newline="") as stream:
        header,*records = csv.reader(stream)
        assert len(header) == 26 and len(records) == 3 and all(len(row)==26 for row in records)
        for row, asset, check in zip(records,policy["assets"],case["inspection"]["checks"]):
            assert row[:5] == ["EPC",policy["projectId"],policy["scope"],"R2","R2"]
            assert row[5:11] == [asset[k] for k in ("site","objectId","position","instance","revision","sourceCode")]
            title = {"Flow":"Расход","Power":"Мощность","State":"Состояние"}[check["propertyName"]] if lang=="ru" else check["propertyName"]
            assert row[11] == asset["aliases"][0] and row[12] == title
            assert row[16:21] == ["D-007","B",str(check["indices"][0]+1),check["original"],check["value"]]
            assert row[22:25] == ["engineer",stamp,"reviewer"]
        assert [r[14] for r in records] == (["Технический паспорт","Сертификат","Реестр"] if lang=="ru" else
                                            ["Data sheet","Certificate","Register"])
for module in ("tectum.audit.web","tectum.audit._wire.package","tectum.audit._wire.inspection","tectum.audit._wire.validation"):
    assert Path(sys.modules[module].__file__).is_relative_to(runtime)
print("Both localized reading copies match the installed archive and the source.")
