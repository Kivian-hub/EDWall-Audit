"use strict";

const byId = id => document.getElementById(id);
const ru = {
    Jobs: "Задания", "Extraction preview": "Предпросмотр извлечения",
    "Audit pages": "Страницы аудита", Language: "Язык",
    "EDWall · Audit Server — E16": "EDWall · Сервер аудита — E16",
    Theme: "Тема", "Switch to dark theme": "Переключить на тёмную тему", "Switch to light theme": "Переключить на светлую тему",
    "Sign out": "Выйти", "E16 review and export": "Согласование и экспорт E16",
    "Skip to main content": "Перейти к содержимому",
    "Sign in": "Войти", "Submit for review": "Передать на согласование",
    "E04 envelope (JSON)": "Пакет E04 (JSON)", "E11 envelope (JSON)": "Пакет E11 (JSON)",
    Submit: "Передать", "Review register": "Реестр согласования", Refresh: "Обновить",
    "Source and revision": "Источник и ревизия", Author: "Автор", State: "Статус",
    Observations: "Наблюдения", Include: "Включить", Object: "Объект",
    "Attribute or link": "Атрибут или связь", "Value or target": "Значение или объект связи",
    Original: "Оригинал", "Select checked observations": "Выбрать проверенные наблюдения",
    Reason: "Обоснование", "Approve and publish E16": "Согласовать и выпустить E16",
    "Request changes": "Запросить исправления", "Download E16 ZIP": "Скачать E16 ZIP",
    author: "Автор", reviewer: "Рецензент", reader: "Читатель", operator: "Оператор",
    published: "Выпущено", changes_requested: "Запрошены исправления", pending: "Ожидает согласования",
    checked: "Проверено", candidate: "Кандидат", observed: "Наблюдение",
    disputed: "Спорно", rejected: "Отклонено", publish: "Согласовано и выпущено",
    "Synthetic data": "Учебные данные", "Select at least one checked observation": "Выберите хотя бы одно проверенное наблюдение",
    "No reviews in register.": "В реестре пока нет пакетов на согласование.",
    "Loading...": "Загрузка...",
    "Signed in as operator — E16 review requires author, reviewer, or reader.":
        "Вы вошли как оператор — для работы с E16 нужна роль автора, рецензента или читателя.",
    "Confirm decision": "Подтвердите решение", Confirm: "Подтвердить",
    "Keep editing": "Продолжить редактирование",
    "Publish immutable E16 release with the selected observations?": "Выпустить неизменяемый пакет E16 с выбранными наблюдениями?",
    "Record changes requested for this E16 submission?": "Зафиксировать запрос исправлений для этой подачи E16?",
    E16_CONTRACTS_REQUIRED: "Подключите закреплённую версию Contracts",
    E16_INVALID_OBSERVATION: "Неверный формат наблюдения E11",
    E16_OBJECT_CLASS_CONFLICT: "Для одного объекта указаны разные классы. Исправьте исходные данные.",
    E16_EMPTY_VALUE: "Для проверенного атрибута не указано значение.",
    E16_ORIGINAL_REQUIRED: "Оригинал отсутствует или отличается от описи",
    E16_INPUT_SCOPE_OR_COMPLETENESS: "Не совпадает область проекта или пакет неполон",
    E16_REVISION_CONFLICT: "Для этой ревизии уже записаны другие данные или решение",
    E16_PARENT_MISMATCH: "Пакет E11 ссылается на другой стандарт",
    E16_SELF_REVIEW: "Автор не может согласовать собственный пакет",
    E16_INELIGIBLE_OBSERVATION: "В выборе есть наблюдение без разрешения на выдачу",
    E16_INVALID_ENVELOPE: "Некорректная структура пакета E04 или E11",
    E16_INVALID_REVIEW: "Некорректные данные согласования E16",
    INVALID_BODY_SIZE: "Файлы превышают допустимый размер",
    STALE_JOB_REVISION: "Ревизия устарела; обновите страницу",
    ACCESS_DENIED: "Доступ запрещён", SIGN_IN_REQUIRED: "Войдите в систему",
    REQUEST_FAILED: "Ошибка запроса к серверу",
};
const enErrorNotes = {
    INVALID_BODY_SIZE: "Files exceed the request size limit",
    STALE_JOB_REVISION: "Revision is stale; refresh and try again",
    E16_OBJECT_CLASS_CONFLICT: "An object has conflicting classes. Correct the source data.",
    E16_EMPTY_VALUE: "A checked attribute is missing its value.",
    E16_ORIGINAL_REQUIRED: "The original file or its source locator is missing or invalid.",
    E16_INVALID_ENVELOPE: "Invalid E04 or E11 envelope structure",
    E16_INVALID_REVIEW: "Invalid E16 review payload",
    E16_CONTRACTS_REQUIRED: "EDWall Contracts package is required for E16",
    ACCESS_DENIED: "You do not have permission for this action",
    REQUEST_FAILED: "Server request failed",
};
const local = text => document.documentElement.lang === "ru" ? ru[text] ?? text : text;
function formatMessage(code, isError = false) {
    if (!code) return "";
    if (document.documentElement.lang === "ru") {
        const translated = ru[code];
        if (translated && isError && /^[A-Z0-9_]+$/.test(code)) return `${translated} (${code})`;
        return translated ?? code;
    }
    if (isError && enErrorNotes[code]) return `${enErrorNotes[code]} (${code})`;
    return code;
}
let session, selected, records = [], marked = new Set(), busy = false, lastNotice = "", lastNoticeError = false;

function readPref(key) {
    try { return localStorage.getItem(key); } catch { return null; }
}
function writePref(key, value) {
    try { localStorage.setItem(key, value); } catch {}
}
function syncThemeButton() {
    const isDark = document.documentElement.dataset.theme === "dark";
    const btn = byId("theme");
    btn.setAttribute("aria-pressed", String(isDark));
    btn.setAttribute("aria-label", local(isDark ? "Switch to light theme" : "Switch to dark theme"));
}
function setNotice(text, isError = false) {
    lastNotice = text;
    lastNoticeError = isError;
    const node = byId("notice");
    node.textContent = formatMessage(text, isError);
    node.dataset.error = String(isError);
    node.setAttribute("role", isError ? "alert" : "status");
}
function confirmDecision(message) {
    const dialog = byId("confirm-dialog");
    if (!dialog || typeof dialog.showModal !== "function") return Promise.resolve(window.confirm(message));
    byId("confirm-message").textContent = message;
    return new Promise(resolve => {
        const finish = value => {
            dialog.close();
            resolve(value);
        };
        byId("confirm-ok").onclick = () => finish(true);
        byId("confirm-cancel").onclick = () => finish(false);
        dialog.oncancel = event => { event.preventDefault(); finish(false); };
        dialog.showModal();
    });
}

function node(tag, text) {
    const value = document.createElement(tag);
    value.textContent = text;
    return value;
}

async function api(path = "", body) {
    const response = await fetch("/api" + path, body === undefined ? {} : {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
    });
    let data = {};
    try { data = await response.json(); } catch { data = {}; }
    if (!response.ok) {
        if (response.status === 401) {
            session = selected = null;
            render();
        }
        throw Error(data.error || "REQUEST_FAILED");
    }
    return data;
}

function run(operation) {
    return async event => {
        event.preventDefault();
        if (busy) return;
        busy = true;
        byId("workspace").setAttribute("aria-busy", "true");
        setNotice("", false);
        try {
            await operation(event);
        } catch (error) {
            setNotice(error.message, true);
        } finally {
            busy = false;
            byId("workspace").setAttribute("aria-busy", "false");
            render();
        }
    };
}

function render() {
    document.title = local("EDWall · Audit Server — E16");
    document.querySelectorAll("[data-i]").forEach(item => { item.textContent = local(item.dataset.i); });
    document.querySelectorAll("[data-i-aria]").forEach(item => { item.setAttribute("aria-label", local(item.dataset.iAria)); });
    syncThemeButton();
    const isOperator = session?.role === "operator";
    byId("signed-out").hidden = Boolean(session);
    byId("logout").hidden = !session;
    byId("operator-notice").hidden = !isOperator;
    byId("workspace").hidden = !session || isOperator;
    if (!session || isOperator) return;
    byId("identity").textContent = [session.project, session.scope, session.name, local(session.role)].join(" · ");
    byId("e16-intake").hidden = session.role !== "author";
    byId("register").replaceChildren();
    for (const item of records) {
        const tr = byId("register").insertRow();
        const open = node("button", item.package_id + " · " + item.revision);
        open.type = "button";
        open.dataset.reviewId = item.id;
        open.setAttribute("aria-pressed", String(selected?.id === item.id));
        open.addEventListener("click", run(() => load(item.id)));
        tr.insertCell().append(open);
        tr.insertCell().textContent = item.author;
        tr.insertCell().textContent = local(item.state);
    }
    if (!records.length) {
        const empty = byId("register").insertRow().insertCell();
        empty.colSpan = 3;
        empty.className = "empty-state";
        empty.textContent = local(busy ? "Loading..." : "No reviews in register.");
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

const params = new URLSearchParams(location.search);
const linkedLang = params.get("lang");
const linkedTheme = params.get("theme");
if (linkedLang === "en" || linkedLang === "ru") writePref("auditLanguage", linkedLang);
if (linkedTheme === "dark" || linkedTheme === "light") writePref("auditTheme", linkedTheme);
byId("language").value = (linkedLang === "en" || linkedLang === "ru")
    ? linkedLang
    : (readPref("auditLanguage") === "ru" ? "ru" : "en");
document.documentElement.lang = byId("language").value;
document.documentElement.dataset.theme = (linkedTheme === "light" || linkedTheme === "dark")
    ? linkedTheme
    : (readPref("auditTheme") === "dark" ? "dark" : "light");
byId("language").addEventListener("change", () => {
    const lang = byId("language").value === "ru" ? "ru" : "en";
    document.documentElement.lang = lang;
    writePref("auditLanguage", lang);
    render();
    setNotice(lastNotice, lastNoticeError);
});
byId("theme").addEventListener("click", () => {
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    writePref("auditTheme", root.dataset.theme);
    syncThemeButton();
});
byId("logout").addEventListener("click", run(async () => {
    await api("/logout", {});
    session = selected = null;
    records = [];
    marked = new Set();
    render();
}));
byId("refresh").addEventListener("click", run(refresh));
byId("select-eligible").addEventListener("click", () => {
    marked = new Set(selected.observations.filter(row => row.eligible).map(row => row.index));
    render();
});
byId("e16-intake").addEventListener("submit", run(async () => {
    const files = [byId("e04").files[0], byId("e11").files[0]];
    if (files.reduce((size, file) => size + file.size, 0) > 15 * 1024 * 1024) throw Error("INVALID_BODY_SIZE");
    const [E04, E11] = await Promise.all(files.map(async file => JSON.parse((await file.text()).replace(/^\uFEFF/, ""))));
    const item = await api("/e16", {E04, E11});
    byId("e16-intake").reset();
    await load(item.id);
    await refresh();
}));
byId("e16-review").addEventListener("submit", run(async event => {
    const outcome = event.submitter?.value ?? "publish";
    const approved = outcome === "publish" ? [...marked] : [];
    if (outcome === "publish" && !approved.length) throw Error("Select at least one checked observation");
    const promptKey = outcome === "publish"
        ? "Publish immutable E16 release with the selected observations?"
        : "Record changes requested for this E16 submission?";
    if (!(await confirmDecision(local(promptKey)))) return;
    selected = await api("/e16/" + selected.id + "/review", {approved, outcome, reason: byId("reason").value});
    await refresh();
}));
render();
run(async () => {
    session = await api("/me");
    if (session.role !== "operator") await refresh();
    else render();
})({preventDefault() {}});
