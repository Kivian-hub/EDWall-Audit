"""Single-use local enrolment for a new named training workspace."""
from argparse import ArgumentParser
from html import escape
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
from .local_window import window, words

ROLES = (
    ("Designer", "Проектировщик"),
    ("Standards reviewer", "Нормоконтролёр"),
    ("Information management specialist", "Эксперт по управлению данными"),
    ("3D specialist", "Эксперт по 3D"),
    ("Information manager", "Менеджер по управлению данными"),
    ("Lead engineer", "Ведущий инженер"),
    ("Reference data administrator", "Администратор справочников"),
    ("Project manager", "Руководитель проекта"),
    ("Procurement specialist", "Специалист по закупкам"),
    ("Equipment supplier", "Поставщик оборудования"),
    ("Design contractor", "Проектный подрядчик"),
    ("Construction specialist", "Специалист строительства"),
    ("Handover coordinator", "Координатор передачи"),
    ("Customer representative", "Представитель заказчика"),
    ("Asset owner", "Владелец активов"),
    ("Contract manager", "Менеджер договоров"),
    ("System administrator", "Системный администратор"),
    ("Warehouse and logistics", "Склад и логистика"),
    ("Construction contractor", "Подрядчик по строительно-монтажным работам"),
    ("Construction inspector", "Строительный контроль"),
    ("Design supervisor", "Авторский надзор"),
    ("Commissioning lead", "Руководитель пусконаладочных работ"),
    ("Document controller", "Специалист по документообороту"),
    ("Technical client", "Технический заказчик"),
)
ROLE_CODE = {label.casefold(): role for role, pair in zip(ALL_ROLES, ROLES, strict=True) for label in pair}


def training_team(project):
    """Editable identities for an isolated training project. No source grants."""
    members = [(code, code) for code in ALL_ROLES] + [
        ("R03-Intake", "R03"), ("R05-Access", "R05"), ("R17-Ops", "R17"),
        ("R02-independent", "R02"), ("R10B", "R10"), ("R11-A", "R11"), ("R11-B", "R11"),
    ]
    return "\n".join(f"{project}-{name} {ROLES[ALL_ROLES.index(role)][0]} {number}"
                     for number, (name, role) in enumerate(members, 101))


def _entry(line):
    parts = line.split()
    if len(parts) < 3:
        return parts
    name = " ".join(parts[1:-1])
    return [parts[0], ROLE_CODE.get(name.casefold(), name), parts[-1]]



def enrol(workspace, text):
    rows = [_entry(line) for line in text.splitlines() if line.strip()]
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


def credential_table(logins):
    instructions = words(
        "Passwords are shown once. Click a password, press Ctrl+A, then Ctrl+C. "
        "Give each participant only their own password.",
        "Пароли показаны один раз. Нажмите на поле пароля, затем Ctrl+A и Ctrl+C. "
        "Передайте каждому только его пароль.")
    rows = []
    for index, (name, value) in enumerate(logins.items()):
        label = f"account-{index}"
        rows.append(f'<tr><th scope="row" id="{label}">{escape(name)}</th>'
                    f'<td><input type="text" readonly autocomplete="off" spellcheck="false" '
                    f'aria-labelledby="{label}" value="{escape(value)}"></td></tr>')
    return f"<p>{instructions}</p><table>{''.join(rows)}</table>"


class Setup(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def valid(self):
        return self.path == "/" and self.headers.get_all("Host")==[self.server.host] and time.monotonic()<self.server.expires

    def page(self, html, status=200):
        body = "<main><h1>EDWall Audit · " + self.server.project + "</h1>" + html + "</main>"
        raw, policy = window("Audit", body, "#955900", "#fbbf24")
        self.send_response(status)
        for key, value in [("Content-Type","text/html; charset=utf-8"),("Content-Length",str(len(raw))),
                            ("Cache-Control","no-store"),("Referrer-Policy","same-origin"),
                            ("Content-Security-Policy", policy)]:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self.valid():
            return self.send_error(403)
        names = "".join(f"<li>{words(*pair)}</li>" for pair in ROLES)
        team = training_team(self.server.project) if getattr(self.server, "team", False) else ""
        context = ""
        if team:
            context = (f"<p>{words('Inventory checksum', 'Контрольная сумма описи')} · "
                       f"<code>{self.server.inventory}</code></p><p>" +
                       words("Check the sample accounts and the inventory checksum before creating profiles. "
                             "These profiles start without access to any records.",
                             "Перед созданием профилей сверьте учебные записи и контрольную сумму описи. "
                             "Доступ к записям выдаётся отдельно.") + "</p>")
        self.page(f"""{context}<p>{words("Local training profiles. The information manager approves each assignment and the system administrator applies it.", "Учебные профили. Менеджер по управлению данными согласует каждое назначение, системный администратор применяет его.")}</p>
<form method="post" autocomplete="off"><label>{words("Setup code", "Код из окна установки")}
<input type="password" name="code" required></label>
<p>{words("Enter one account per line. Use the same employee number for all duties of one person.", "Укажите каждую учётную запись с новой строки. Для всех должностей одного человека используйте один номер сотрудника.")}</p>
<details><summary>{words("Available roles", "Доступные должности")}</summary><ul>{names}</ul></details>
<label>{words("Account, role and employee number separated by spaces", "Учётная запись, должность и номер сотрудника через пробел")}
<small>{words("Example", "Пример")} · {self.server.project}-Petrov {words(*ROLES[0])} 104</small>
<textarea name="people" rows="10" required>{team}</textarea></label>
<button>{words("Create accounts","Создать профили")}</button></form>""")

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
            return self.page("<p role=alert>" + words("Check the setup code, project and employee list.",
                                                         "Проверьте код установки, проект и список сотрудников.") + "</p>", 403)
        self.server.done = True
        self.page(credential_table(logins))


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,required=True)
    parser.add_argument("--project",required=True)
    parser.add_argument("--scope",required=True)
    parser.add_argument("--team-inventory", help="SHA-256 of the selected training inventory")
    args=parser.parse_args()
    require(not args.team_inventory or re.fullmatch("[a-f0-9]{64}", args.team_inventory))
    require(not args.db.exists() and re.fullmatch("[A-Za-z0-9_.-]{1,48}",args.project))
    with HTTPServer(("127.0.0.1",0),Setup) as server:
        server.host="127.0.0.1:"+str(server.server_port)
        server.team=bool(args.team_inventory)
        server.inventory=args.team_inventory
        server.code=secrets.token_urlsafe(24)
        server.target, server.project, server.scope=args.db,args.project,args.scope
        server.expires, server.done, server.timeout=time.monotonic()+300,False,1
        print(json.dumps(dict(url="http://"+server.host+"/",code=server.code)),flush=True)
        while not server.done and time.monotonic()<server.expires:
            server.handle_request()
        require(server.done)


if __name__=="__main__":
    main()
