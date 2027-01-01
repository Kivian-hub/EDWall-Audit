"""Single-use local enrolment for a new named training workspace."""
from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs
import json
import os
import re
import secrets
import time

from .assignments import ALL_ROLES, require
from .web import Workspace


def enrol(workspace, text):
    rows = [line.split() for line in text.splitlines() if line.strip()]
    require(0 < len(rows) <= 300 and all(len(row) == 3 for row in rows))
    require(len({row[0] for row in rows}) == len(rows))
    for name, role, employee in rows:
        require(name.startswith(workspace.project+"-") and role in ALL_ROLES
                and all(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", field) for field in (name, employee)))
    with workspace.store.db() as db:
        require(not db.execute("SELECT 1 FROM web_account").fetchone())
    result = {}
    for name, role, employee in rows:
        result[name] = secrets.token_urlsafe(21)
        workspace.account(name, role, workspace.scope, result[name])
    with workspace.store.db(write=True) as db:
        db.executemany("INSERT INTO local_employee VALUES(?,?)", [(a, e) for a, _, e in rows])
    return result


def install(target, project, scope, text):
    require(not target.exists())
    with TemporaryDirectory(dir=target.parent) as folder:
        path = Path(folder)/"new.db"
        ws = Workspace(path, project, scope)
        try:
            credentials = enrol(ws, text)
        finally:
            ws.worker.shutdown()
        os.link(path, target)
    return credentials


class Setup(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def valid(self):
        return self.path == "/" and self.headers.get_all("Host")==[self.server.host] and time.monotonic()<self.server.expires

    def page(self, html):
        raw = ("""<!doctype html><html lang="en"><meta charset="utf-8"><title>EDWall Audit</title>
<style>body{font:17px/1.5 "Segoe UI",sans-serif;max-width:48rem;margin:4vh auto;padding:1rem}
input,button,textarea{font:inherit;padding:.6em}textarea{width:95%}button{background:#155e55;color:white}
th,td{padding:.5em;border-bottom:1px solid #abb3ba}td{font-family:monospace}</style><main>
<h1>EDWall Audit · """ + self.server.project + "</h1>" + html + "</main></html>").encode()
        self.send_response(200)
        for key, value in [("Content-Type","text/html; charset=utf-8"),("Content-Length",str(len(raw))),
                            ("Cache-Control","no-store"),("Referrer-Policy","same-origin"),
                            ("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; "
                             "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")]:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.valid():
            return self.send_error(403)
        self.page("""<p>Local training accounts only. R05 approves and R17 applies each assignment.</p>
<p>Учебные профили. Назначения отдельно согласует R05 и применяет R17.</p>
<form method="post" autocomplete="off"><label>Setup code · Код из окна установки
<input type="password" name="code" required></label>
<p>Use one employee ID for all functions of the same person.<br>
Для всех функций одного сотрудника указывайте один и тот же код сотрудника.</p>
<label>Account, role, employee ID · Учётная запись, роль и код сотрудника через пробел
<textarea name="people" rows="10" required></textarea></label>
<button>Create accounts · Создать профили</button></form>""")

    def do_POST(self):
        if not self.valid() or self.headers.get_all("Origin") != ["http://"+self.server.host]:
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length","0"))
            require(0 < size <= 65536 and self.headers.get_content_type()=="application/x-www-form-urlencoded")
            data = parse_qs(self.rfile.read(size).decode("ascii"))
            require(set(data)=={"people","code"} and all(len(v)==1 for v in data.values())
                    and secrets.compare_digest(data["code"][0].encode(), self.server.code.encode()))
            logins = install(self.server.target, self.server.project, self.server.scope, data["people"][0])
        except (ValueError, PermissionError, FileExistsError):
            return self.send_error(403, "Check setup code, project and roster")
        self.server.done = True
        self.page("""<p>Passwords are shown once. Hand each participant only their own password.
Пароли показаны один раз. Передайте каждому только его пароль.</p><table>""" +
                  "".join(f"<tr><th>{a}</th><td>{p}</td></tr>" for a,p in logins.items()) + "</table>")


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,required=True)
    parser.add_argument("--project",required=True)
    parser.add_argument("--scope",required=True)
    args=parser.parse_args()
    require(not args.db.exists() and re.fullmatch("[A-Za-z0-9_.-]{1,48}",args.project))
    with HTTPServer(("127.0.0.1",0),Setup) as server:
        server.host="127.0.0.1:"+str(server.server_port)
        server.code=secrets.token_urlsafe(24)
        server.target, server.project, server.scope=args.db,args.project,args.scope
        server.expires, server.done, server.timeout=time.monotonic()+300,False,1
        print(json.dumps(dict(url="http://"+server.host+"/",code=server.code)),flush=True)
        while not server.done and time.monotonic()<server.expires:
            server.handle_request()
        require(server.done)


if __name__=="__main__":
    main()
