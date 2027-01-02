"use strict";

// Bind requests to the account that loaded the view. The value is neither
// an authentication token nor a URL parameter. Start a new binding on sign-in.
let auditView = "";
async function auditRequest(path, options = {}) {
    const signingIn = path === "/api/login";
    const binding = auditView;
    const headers = new Headers(options.headers);
    if (binding && !signingIn) headers.set("Audit-View", binding);
    const response = await fetch(path,{...options,headers});
    // A rejected request must not unbind the next request from this tab.
    if (response.ok && binding === auditView) {
        if (signingIn || path === "/api/logout") auditView = "";
        if (path === "/api/me") auditView = response.headers.get("Audit-View") || "";
    }
    return response;
}

function auditDownloadName(disposition) {
    const name = /^attachment; filename="([^"\r\n]+)"$/.exec(disposition)?.[1];
    const legacy = /^(?:[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*|Agreed-data\.zip)$/;
    const extract = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}-EPC-[0-9]{4}-R[0-9]{2}\.json$/;
    if (!name || !(legacy.test(name) || extract.test(name))) throw Error("REQUEST_FAILED");
    return name;
}

// A cached table or a link from an earlier session cannot authorize a download.
async function auditDownload(link) {
    const response = await auditRequest(link.href);
    if (!response.ok) {
        throw Object.assign(new Error(response.status === 401 ? "SIGN_IN_REQUIRED" : "REQUEST_FAILED"),
                            {status:response.status});
    }
    const filename = auditDownloadName(response.headers.get("Content-Disposition"));
    const local = document.createElement("a");
    local.href = URL.createObjectURL(await response.blob());
    local.download = filename;
    local.click();
    setTimeout(()=>URL.revokeObjectURL(local.href),5000);
}

function employeeTitle(code) {
    const titles = [
        ["Designer","Проектировщик"],
        ["Standards reviewer","Нормоконтролёр"],
        ["Information management specialist","Эксперт по управлению данными"],
        ["3D specialist","Эксперт по 3D"],
        ["Information manager","Менеджер по управлению данными"],
        ["Lead engineer","Ведущий инженер"],
        ["Reference data administrator","Администратор справочников"],
        ["Project manager","Руководитель проекта"],
        ["Procurement specialist","Специалист по закупкам"],
        ["Equipment supplier","Поставщик оборудования"],
        ["Design contractor","Проектный подрядчик"],
        ["Construction specialist","Специалист строительства"],
        ["Handover coordinator","Координатор передачи"],
        ["Customer representative","Представитель заказчика"],
        ["Asset owner","Владелец активов"],
        ["Contract manager","Менеджер договоров"],
        ["System administrator","Системный администратор"],
        ["Warehouse and logistics","Склад и логистика"],
        ["Construction contractor","Подрядчик по строительно-монтажным работам"],
        ["Construction inspector","Строительный контроль"],
        ["Design supervisor","Авторский надзор"],
        ["Commissioning lead","Руководитель пусконаладочных работ"],
        ["Document controller","Специалист по документообороту"],
        ["Technical client","Технический заказчик"]
    ];
    const title = /^R\d{2}$/.test(code) && titles[Number(code.slice(1))-1];
    return title ? title[Number(document.documentElement.lang==="ru")] : code;
}

function auditIdentity(user, role) {
    const ru = document.documentElement.lang === "ru";
    const project = /^[a-f0-9]{32}$/i.test(user.project)
        ? (ru ? "Проект " : "Project ") + user.project.slice(0, 8) : user.project;
    const scope = user.scope === "commissioning" ? (ru ? "Пусконаладка" : "Commissioning") :
        user.scope === "R03-CHECK" ? (ru ? "Проверка проекта" : "Project review") : user.scope;
    if (/^R\d{2}$/.test(role)) return [project,scope,user.name,employeeTitle(role)].join(" · ");
    const title = ru ? role : role.slice(0, 1).toUpperCase() + role.slice(1);
    return [project, scope, user.name, title].join(" · ");
}

// A tab can outlive its login cookie. Hide its view while confirming the current account.
function guardAuditSession(current) {
    const channel = typeof BroadcastChannel === "function" ? new BroadcastChannel("audit-session") : null;
    let generation = 0, leaving = false;
    function clear() {
        if (leaving) return;
        leaving = true;
        generation++;
        document.body.hidden = true;
        document.body.replaceChildren();
        location.reload();
    }
    function hide() {
        generation++;
        if (current()) document.body.hidden = true;
    }
    async function verify() {
        if (leaving || document.hidden) return;
        const check = ++generation, account = current();
        if (!account) {
            document.body.hidden = false;
            return;
        }
        document.body.hidden = true;
        try {
            const reply = await auditRequest("/api/me", {cache:"no-store", signal:AbortSignal.timeout(6000)});
            const identity = reply.ok ? await reply.json() : null;
            if (generation !== check) return;
            if (!identity || ["name", "role", "project", "scope"].some(key => account[key] !== identity[key])) {
                clear();
                return;
            }
            document.body.hidden = false;
        } catch {
            if (generation === check) clear();
        }
    }
    if (channel) channel.onmessage = () => { if (current()) clear(); };
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", event => { if (event.persisted) verify(); });
    document.addEventListener("visibilitychange", () => document.hidden ? hide() : verify());
    window.addEventListener("focus", verify);
    return () => channel?.postMessage("changed");
}
