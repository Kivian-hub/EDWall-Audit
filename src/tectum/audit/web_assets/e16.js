"use strict";

const byId = id => document.getElementById(id);
const ru = {
    Jobs: "Задания", Theme: "Тема", "E16 review and export": "Согласование и экспорт E16",
    "Skip to main content": "Перейти к содержимому",
    "Sign in": "Войти", "Submit for review": "Передать на согласование",
    "E04 envelope (JSON)": "Пакет E04 (JSON)", "E11 envelope (JSON)": "Пакет E11 (JSON)",
    Submit: "Передать", "Review register": "Реестр согласования", Refresh: "Обновить",
    "Source and revision": "Источник и ревизия", Author: "Автор", State: "Статус",
    Observations: "Наблюдения", Include: "Включить", Object: "Объект",
    "Attribute or link": "Атрибут или связь", "Value or target": "Значение или объект связи",
    Original: "Оригинал", "Select checked observations": "Выбрать проверенные наблюдения",
    Reason: "Обоснование", "Approve and publish E16": "Согласовать и выпустить E16",
    "Request changes": "Вернуть на доработку", "Download E16 ZIP": "Скачать E16 ZIP",
    author: "Автор", reviewer: "Согласующий", reader: "Читатель", published: "Выпущено",
    changes_requested: "Возвращено на доработку", pending: "Ожидает согласования",
    checked: "Проверено", candidate: "Кандидат", observed: "Наблюдение",
    disputed: "Спорно", rejected: "Отклонено", publish: "Согласовано и выпущено",
    "Synthetic data": "Учебные данные", "Select at least one checked observation": "Выберите хотя бы одно проверенное наблюдение",
    E16_CONTRACTS_REQUIRED: "Подключите закреплённую версию Contracts",
    E16_INVALID_OBSERVATION: "Неверный формат наблюдения E11",
    E16_ORIGINAL_REQUIRED: "Оригинал отсутствует или отличается от описи",
    E16_INPUT_SCOPE_OR_COMPLETENESS: "Не совпадает область проекта или пакет неполон",
    E16_REVISION_CONFLICT: "Для этой ревизии уже записаны другие данные или решение",
    E16_PARENT_MISMATCH: "Пакет E11 ссылается на другой стандарт",
    E16_SELF_REVIEW: "Автор не может согласовать собственный пакет",
    E16_INELIGIBLE_OBSERVATION: "В выборе есть наблюдение без разрешения на выдачу",
    ACCESS_DENIED: "Доступ запрещён", SIGN_IN_REQUIRED: "Войдите в систему",
};
const local = text => document.documentElement.lang === "ru" ? ru[text] ?? text : text;
let session, selected, records = [], marked = new Set(), busy = false, lastNotice = "";

function node(tag, text) {
    const value = document.createElement(tag);
    value.textContent = text;
    return value;
}

async function api(path = "", body) {
    const response = await fetch("/api" + path, body === undefined ? {} : {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) {
        if (response.status === 401) {
            session = selected = null;
            render();
        }
        throw Error(data.error);
    }
    return data;
}

function run(operation) {
    return async event => {
        event.preventDefault();
        if (busy) return;
        busy = true;
        byId("workspace").setAttribute("aria-busy", "true");
        byId("notice").textContent = lastNotice = "";
        try {
            await operation(event);
        } catch (error) {
            byId("notice").textContent = local(lastNotice = error.message);
        } finally {
            busy = false;
            byId("workspace").setAttribute("aria-busy", "false");
        }
    };
}

function render() {
    document.querySelectorAll("[data-i]").forEach(item => {item.textContent = local(item.dataset.i);});
    byId("observations-region").setAttribute("aria-label", local("Observations"));
    byId("signed-out").hidden = Boolean(session);
    byId("workspace").hidden = !session;
    if (!session) return;
    byId("identity").textContent = [session.project, session.scope, session.name, local(session.role)].join(" · ");
    byId("e16-intake").hidden = session.role !== "author";
    byId("register").replaceChildren();
    for (const item of records) {
        const tr = byId("register").insertRow();
        const open = node("button", item.package_id + " · " + item.revision);
        open.dataset.reviewId = item.id;
        open.addEventListener("click", run(() => load(item.id)));
        tr.insertCell().append(open);
        tr.insertCell().textContent = item.author;
        tr.insertCell().textContent = local(item.state);
    }
    byId("details").hidden = !selected;
    if (!selected) return;
    const allowed = session.role === "reviewer" && !selected.decision && session.name !== selected.author;
    byId("pins").textContent = [selected.synthetic ? local("Synthetic data") : "",
        "E04 " + selected.standardPin.manifestSha256, "E11 " + selected.observationsPin.manifestSha256]
        .filter(Boolean).join(" · ");
    byId("decision").textContent = selected.decision ?
        [local(selected.decision.outcome), selected.decision.reviewer, selected.decision.at,
         selected.decision.reason, selected.release?.manifestSha256].filter(Boolean).join(" · ") : "";
    byId("e16-review").hidden = !allowed;
    byId("download").hidden = !selected.release;
    if (selected.release) byId("download").href = "/api/e16/" + selected.id + "/archive";
    else byId("download").removeAttribute("href");
    byId("observations").replaceChildren();
    for (const item of selected.observations) {
        const row = item.candidate;
        const tr = byId("observations").insertRow();
        tr.dataset.observationIndex = item.index;
        tr.dataset.status = row.status;
        const input = document.createElement("input");
        input.type = "checkbox";
        input.disabled = !allowed || !item.eligible;
        input.checked = selected.decision?.approved.includes(item.index) ?? marked.has(item.index);
        input.setAttribute("aria-label", local("Include") + " " + row.objectId + " " + (row.propertyId ?? row.relationId));
        input.addEventListener("change", () => input.checked ? marked.add(item.index) : marked.delete(item.index));
        tr.insertCell().append(input);
        tr.insertCell().textContent = row.objectId;
        tr.insertCell().textContent = row.propertyId ?? row.relationId;
        tr.insertCell().textContent = row.targetId ?? [row.value, row.unit].filter(Boolean).join(" ");
        tr.insertCell().textContent = local(row.status);
        const original = node("a", item.sourceLocator);
        original.href = "/api/e16/" + selected.id + "/original/" + item.index;
        tr.insertCell().append(original);
    }
}

async function load(id) {
    const selectedRecord = await api("/e16/" + id);
    if (selected?.id !== selectedRecord.id) {
        marked = new Set();
        byId("reason").value = "";
    }
    selected = selectedRecord;
    render();
}

async function refresh() {
    records = await api("/e16");
    if (selected) await load(selected.id);
    else render();
}

byId("language").value = localStorage.auditLanguage === "ru" ? "ru" : "en";
document.documentElement.lang = byId("language").value;
document.documentElement.dataset.theme = localStorage.auditTheme === "dark" ? "dark" : "light";
byId("language").addEventListener("change", () => {
    document.documentElement.lang = localStorage.auditLanguage = byId("language").value;
    render();
    byId("notice").textContent = local(lastNotice);
});
byId("theme").addEventListener("click", () => {
    const root = document.documentElement;
    root.dataset.theme = localStorage.auditTheme = root.dataset.theme === "dark" ? "light" : "dark";
});
byId("refresh").addEventListener("click", run(refresh));
byId("select-eligible").addEventListener("click", () => {
    marked = new Set(selected.observations.filter(row => row.eligible).map(row => row.index));
    render();
});
byId("e16-intake").addEventListener("submit", run(async () => {
    const files = [byId("e04").files[0], byId("e11").files[0]];
    if (files.reduce((size, file) => size + file.size, 0) > 15 * 1024 * 1024) throw Error("INVALID_BODY_SIZE");
    const [E04, E11] = await Promise.all(files.map(async file => JSON.parse(await file.text())));
    const item = await api("/e16", {E04, E11});
    byId("e16-intake").reset();
    await load(item.id);
    await refresh();
}));
byId("e16-review").addEventListener("submit", run(async event => {
    const outcome = event.submitter?.value ?? "publish";
    const approved = outcome === "publish" ? [...marked] : [];
    if (outcome === "publish" && !approved.length) throw Error("Select at least one checked observation");
    selected = await api("/e16/" + selected.id + "/review", {approved, outcome, reason: byId("reason").value});
    await refresh();
}));
render();
run(async () => {
    session = await api("/me");
    if (session.role === "operator") session = null;
    if (session) await refresh();
    else render();
})({preventDefault() {}});
