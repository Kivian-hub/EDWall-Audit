"use strict";

const pvId = id => document.getElementById(id);
const pvRu = {
    Jobs: "Задания", "E16 review and export": "Согласование и экспорт E16",
    "Audit pages": "Страницы аудита", Language: "Язык", "Sign out": "Выйти",
    "EDWall · Audit Server — Extraction preview": "EDWall · Сервер аудита — Предпросмотр извлечения",
    "Switch to dark theme": "Переключить на тёмную тему", "Switch to light theme": "Переключить на светлую тему",
    "Back to server": "Назад к серверу",
    "Skip to main content": "Перейти к содержимому",
    "Extraction preview": "Предпросмотр извлечения",
    "Sign in to Audit Server": "Войдите в Audit Server",
    "Template and version": "Шаблон и версия",
    "Versioned template": "Версионный шаблон",
    "Refresh templates": "Обновить шаблоны",
    "Upload a versioned template": "Загрузить версионный шаблон",
    "Template JSON": "JSON шаблона",
    "Register template": "Зарегистрировать шаблон",
    "Registered source": "Зарегистрированный источник",
    "Delivery": "Поставка",
    "Original": "Оригинал",
    "Refresh sources": "Обновить источники",
    "Preview extraction": "Предпросмотр извлечения",
    "Preview result": "Результат извлечения",
    "Choose a template and a registered original, then preview.":
        "Выберите шаблон и зарегистрированный оригинал, затем запустите предпросмотр.",
    "Field": "Поле", "Value": "Значение", "Locator": "Локатор", "Theme": "Тема",
    "No templates in this scope": "В этой области шаблонов нет",
    "No deliveries in this scope": "В этой области поставок нет",
    "No originals in this delivery": "В этой поставке нет оригиналов",
    "Signed in as author — you can register templates here. Extraction preview requires reader or operator.":
        "Вы вошли как автор — здесь можно регистрировать шаблоны. Предпросмотр извлечения доступен ролям читателя и оператора.",
    "Signed in as reviewer — extraction preview requires reader or operator.":
        "Вы вошли как рецензент — предпросмотр извлечения доступен ролям читателя и оператора.",
    "Loading...": "Загрузка...",
    "Loading templates": "Загрузка шаблонов", "Loading sources": "Загрузка источников",
    "Template registered": "Шаблон зарегистрирован",
    "Template already present": "Шаблон уже зарегистрирован",
    "Choose a template JSON file.": "Выберите JSON-файл шаблона.",
    "Invalid template JSON": "Некорректный JSON шаблона",
    "Preview ready": "Предпросмотр готов",
    "Extraction refused": "Извлечение отклонено",
    "Select a template, delivery and original first.": "Сначала выберите шаблон, поставку и оригинал.",
    "No fields were extracted.": "Поля не извлечены.",
    "Template version": "Версия шаблона", "Template SHA-256": "SHA-256 шаблона",
    "Document kind": "Вид документа", "Original path": "Путь оригинала",
    author: "Автор", reviewer: "Рецензент", reader: "Читатель", operator: "Оператор",
};

let pvLanguage = "en";
let pvSession = null;
let pvTemplates = [], pvDeliveries = [], pvSources = [];
let pvResult = null, pvError = "", pvNoticeText = "", pvNoticeError = false;

const pvTr = key => pvLanguage === "ru" ? (pvRu[key] ?? key) : key;

function pvReadPref(key) {
    try { return localStorage.getItem(key); } catch { return null; }
}
function pvWritePref(key, value) {
    try { localStorage.setItem(key, value); } catch {}
}
function pvSyncThemeButton() {
    const isDark = document.documentElement.dataset.theme === "dark";
    const btn = pvId("preview-theme");
    btn.setAttribute("aria-pressed", String(isDark));
    btn.setAttribute("aria-label", pvTr(isDark ? "Switch to light theme" : "Switch to dark theme"));
}

function pvSetNotice(text, error = false) {
    pvNoticeText = text;
    pvNoticeError = error;
    const node = pvId("preview-notice");
    node.textContent = text;
    node.dataset.error = String(error);
    node.setAttribute("role", error ? "alert" : "status");
}

async function pvRequest(path, options = {}) {
    const response = await fetch(path, options);
    let data = {};
    try { data = await response.json(); } catch { data = {}; }
    if (!response.ok) {
        const error = new Error(data.error || "REQUEST_FAILED");
        error.status = response.status;
        throw error;
    }
    return data;
}

const pvPost = (path, body) => pvRequest(path, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
});

function pvOption(value, text) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = text;
    return option;
}

function pvSelectedTemplate() {
    const select = pvId("preview-template");
    return select.disabled ? null : pvTemplates[Number(select.value)] || null;
}

function pvUpdateTemplateSummary() {
    const item = pvSelectedTemplate();
    pvId("preview-template-summary").textContent = item
        ? item.id + " @ " + item.version + " · " + item.sha256 + " · " + item.actor + " · " + item.at : "";
}

function pvPopulateTemplates(preferred = null) {
    const select = pvId("preview-template");
    const prior = preferred || (select.selectedOptions[0]?.dataset.key ?? null);
    select.replaceChildren(...pvTemplates.map((item, index) => {
        const option = pvOption(String(index),
            item.id + " @ " + item.version + " · " + item.sha256.slice(0, 12));
        option.dataset.key = item.id + "@" + item.version;
        return option;
    }));
    if (!pvTemplates.length) {
        select.append(pvOption("", pvTr("No templates in this scope")));
        select.disabled = true;
    } else {
        select.disabled = false;
        const found = [...select.options].findIndex(option => option.dataset.key === prior);
        select.value = String(found >= 0 ? found : 0);
    }
    pvUpdateTemplateSummary();
}

function pvPopulateDeliveries(preferred = null) {
    const select = pvId("preview-delivery");
    const prior = preferred || select.value;
    select.replaceChildren(...pvDeliveries.map(entry => {
        const option = pvOption(String(entry.id),
            entry.revision + " · " + entry.mode + " · " + entry.supplier + " · #" + entry.id);
        option.dataset.revision = entry.revision;
        return option;
    }));
    if (!pvDeliveries.length) {
        select.append(pvOption("", pvTr("No deliveries in this scope")));
        select.disabled = true;
    } else {
        select.disabled = false;
        if (pvDeliveries.some(entry => String(entry.id) === String(prior))) select.value = String(prior);
    }
}

function pvCurrentSource() {
    return pvSources.find(source => source.id === pvId("preview-source").value) || null;
}

function pvUpdateSourceSummary() {
    const source = pvCurrentSource();
    pvId("preview-source-summary").textContent = source
        ? source.originalRevision + " · " + source.path + " · " + source.sha256 : "";
}

function pvPopulateSources() {
    const select = pvId("preview-source");
    const prior = select.value;
    select.replaceChildren(...pvSources.map(source => {
        const option = pvOption(source.id,
            source.id + " · " + source.path + " · " + source.sha256.slice(0, 12));
        return option;
    }));
    if (!pvSources.length) {
        select.append(pvOption("", pvTr("No originals in this delivery")));
        select.disabled = true;
    } else {
        select.disabled = false;
        if (pvSources.some(source => source.id === prior)) select.value = prior;
    }
    pvUpdateSourceSummary();
}

async function pvLoadTemplates(preferred = null) {
    pvTemplates = await pvRequest("/api/templates");
    pvPopulateTemplates(preferred);
}

async function pvLoadDeliveryDetail(preferredSource = null) {
    const delivery = pvId("preview-delivery").value;
    if (!delivery) { pvSources = []; pvPopulateSources(); return; }
    const receipt = await pvRequest("/api/sources/" + encodeURIComponent(delivery));
    pvSources = receipt.sources || [];
    pvPopulateSources();
    if (preferredSource && pvSources.some(source => source.id === preferredSource)) {
        pvId("preview-source").value = preferredSource;
        pvUpdateSourceSummary();
    }
}

async function pvLoadDeliveries() {
    pvDeliveries = await pvRequest("/api/sources");
    pvPopulateDeliveries();
    await pvLoadDeliveryDetail();
}

function pvSetError(code) {
    pvError = code || "";
    pvId("preview-error").hidden = !pvError;
    pvId("preview-error").textContent = pvError ? pvTr("Extraction refused") + ": " + pvError : "";
    pvId("preview-result").hidden = !pvResult || Boolean(pvError);
    pvId("preview-empty").hidden = Boolean(pvResult) && !pvError;
    if (pvError || !pvResult) {
        pvId("preview-empty").hidden = false;
        if (pvError) pvId("preview-empty").textContent = pvTr("Extraction refused") + ".";
        else pvId("preview-empty").textContent = pvTr("Choose a template and a registered original, then preview.");
        pvId("preview-result").hidden = true;
    }
}

function pvCollect(value, name, rows) {
    if (Array.isArray(value)) {
        value.forEach((item, index) => pvCollect(item, name + "[" + index + "]", rows));
        return;
    }
    if (!value || typeof value !== "object") return;
    if (Object.prototype.hasOwnProperty.call(value, "locator")
        && Object.prototype.hasOwnProperty.call(value, "value")) {
        rows.push({field: name, value: value.value, locator: value.locator});
        return;
    }
    for (const [key, item] of Object.entries(value)) {
        if (item && typeof item === "object") pvCollect(item, name ? name + "." + key : key, rows);
    }
}

function pvDrawResult() {
    pvSetError(pvError);
    if (pvError || !pvResult) return;
    const result = pvResult;
    const template = result.template || {};
    pvId("preview-version").textContent = (template.id || "") + " @ " + (template.version || "");
    const summary = pvId("preview-summary");
    summary.replaceChildren();
    for (const [label, value] of [
        [pvTr("Template version"), (template.id || "") + " @ " + (template.version || "")],
        [pvTr("Template SHA-256"), template.sha256 || ""],
        [pvTr("Document kind"), result.documentKind || ""],
        [pvTr("Delivery"), result.deliveryId == null ? "" : String(result.deliveryId)],
        [pvTr("Original path"), result.source?.path || ""],
    ]) {
        const dt = document.createElement("dt"); dt.textContent = label;
        const dd = document.createElement("dd"); dd.textContent = value;
        summary.append(dt, dd);
    }
    const rows = [];
    pvCollect(result.records || [], "records", rows);
    for (const [key, value] of Object.entries(result)) {
        if (!["records", "template", "source", "documentKind", "deliveryId"].includes(key)
            && value && typeof value === "object") pvCollect(value, key, rows);
    }
    const body = pvId("preview-fields");
    body.replaceChildren();
    for (const row of rows) {
        const tr = document.createElement("tr");
        for (const value of [row.field, row.value === null ? "null" : String(row.value), row.locator]) {
            const td = document.createElement("td"); td.textContent = value; tr.append(td);
        }
        body.append(tr);
    }
    if (!rows.length) {
        const tr = document.createElement("tr");
        const td = document.createElement("td"); td.colSpan = 3;
        td.textContent = pvTr("No fields were extracted."); tr.append(td); body.append(tr);
    }
    pvId("preview-empty").hidden = true;
    pvId("preview-result").hidden = false;
}

function pvApplyLanguage() {
    document.documentElement.lang = pvLanguage;
    document.title = pvTr("EDWall · Audit Server — Extraction preview");
    for (const node of document.querySelectorAll("[data-i]")) node.textContent = pvTr(node.dataset.i);
    for (const node of document.querySelectorAll("[data-i-aria]")) node.setAttribute("aria-label", pvTr(node.dataset.iAria));
    pvSyncThemeButton();
    if (pvSession) pvId("preview-context").textContent =
        [pvSession.project, pvSession.scope, pvSession.name, pvTr(pvSession.role)].join(" · ");
    pvPopulateTemplates();
    pvPopulateDeliveries();
    pvPopulateSources();
    if (pvSession?.role === "author") {
        pvId("preview-role-note").textContent = pvTr("Signed in as author — you can register templates here. Extraction preview requires reader or operator.");
    } else if (pvSession?.role === "reviewer") {
        pvId("preview-role-note").textContent = pvTr("Signed in as reviewer — extraction preview requires reader or operator.");
    }
    pvSetNotice(pvNoticeText, pvNoticeError);
    pvDrawResult();
}

async function pvRun() {
    const template = pvSelectedTemplate();
    const delivery = pvId("preview-delivery").value;
    const source = pvId("preview-source").value;
    if (!template || !delivery || !source) {
        pvSetNotice(pvTr("Select a template, delivery and original first."), true);
        return;
    }
    pvError = "";
    pvResult = null;
    pvDrawResult();
    pvId("preview-run").disabled = true;
    try {
        pvResult = await pvPost("/api/templates/extract", {
            delivery: Number(delivery), source, template: template.id, version: template.version,
        });
        pvError = "";
        pvSetNotice(pvTr("Preview ready"));
    } catch (error) {
        pvError = error.message;
        pvSetNotice(error.message, true);
    } finally {
        pvId("preview-run").disabled = false;
        pvDrawResult();
    }
}

function pvBind() {
    pvId("preview-theme").onclick = () => {
        const root = document.documentElement;
        root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
        pvWritePref("auditTheme", root.dataset.theme);
        pvSyncThemeButton();
    };
    pvId("preview-language").onchange = () => {
        pvLanguage = pvId("preview-language").value === "ru" ? "ru" : "en";
        pvWritePref("auditLanguage", pvLanguage);
        pvApplyLanguage();
    };
    pvId("preview-logout").onclick = async () => {
        try { await pvPost("/api/logout", {}); } catch {}
        pvSession = null;
        pvTemplates = pvDeliveries = pvSources = [];
        pvResult = null; pvError = "";
        pvId("preview-logout").hidden = true;
        pvId("preview-signin").hidden = false;
        pvId("preview-app").hidden = true;
        pvId("preview-context").textContent = "";
        pvSetNotice("");
    };
    pvId("preview-template").onchange = () => { pvUpdateTemplateSummary(); pvSetError(""); pvResult = null; pvDrawResult(); };
    pvId("preview-source").onchange = () => { pvUpdateSourceSummary(); };
    pvId("preview-delivery").onchange = async () => {
        try { await pvLoadDeliveryDetail(); pvSetError(""); pvResult = null; pvDrawResult(); }
        catch (error) { pvSetNotice(error.message, true); }
    };
    pvId("preview-template-refresh").onclick = async () => {
        try { await pvLoadTemplates(); pvSetNotice(""); }
        catch (error) { pvSetNotice(error.message, true); }
    };
    pvId("preview-refresh").onclick = async () => {
        try { await pvLoadDeliveries(); pvSetNotice(""); }
        catch (error) { pvSetNotice(error.message, true); }
    };
    pvId("preview-run").onclick = pvRun;
    pvId("preview-upload-form").onsubmit = async event => {
        event.preventDefault();
        const file = pvId("preview-template-file").files[0];
        if (!file) { pvSetNotice(pvTr("Choose a template JSON file."), true); return; }
        let template;
        try { template = JSON.parse((await file.text()).replace(/^\uFEFF/, "")); }
        catch (error) { pvSetNotice(pvTr("Invalid template JSON") + ": " + error.message, true); return; }
        pvId("preview-template-upload").disabled = true;
        try {
            const receipt = await pvPost("/api/templates", {template});
            pvSetNotice(receipt.created ? pvTr("Template registered") : pvTr("Template already present"));
            await pvLoadTemplates(template.id + "@" + template.version);
            pvResult = null; pvError = ""; pvDrawResult();
        } catch (error) {
            pvSetNotice(error.message, true);
        } finally {
            pvId("preview-template-upload").disabled = false;
        }
    };
}

async function pvBoot() {
    const params = new URLSearchParams(location.search);
    const linkedTheme = params.get("theme");
    const linkedLang = params.get("lang");
    if (linkedLang === "en" || linkedLang === "ru") pvWritePref("auditLanguage", linkedLang);
    if (linkedTheme === "dark" || linkedTheme === "light") pvWritePref("auditTheme", linkedTheme);
    document.documentElement.dataset.theme = (linkedTheme === "light" || linkedTheme === "dark")
        ? linkedTheme
        : (pvReadPref("auditTheme") === "dark" ? "dark" : "light");
    pvLanguage = (linkedLang === "en" || linkedLang === "ru")
        ? linkedLang
        : (pvReadPref("auditLanguage") === "ru" ? "ru" : "en");
    pvId("preview-language").value = pvLanguage;
    pvApplyLanguage();
    pvBind();
    pvSetNotice(pvTr("Loading..."));
    try { pvSession = await pvRequest("/api/me"); }
    catch (error) {
        pvId("preview-signin").hidden = false;
        pvId("preview-app").hidden = true;
        pvId("preview-logout").hidden = true;
        pvSetNotice(error.message, true);
        return;
    }
    pvSetNotice("");
    pvId("preview-signin").hidden = true;
    pvId("preview-app").hidden = false;
    pvId("preview-logout").hidden = false;
    pvId("preview-upload-form").hidden = pvSession.role !== "author";
    const canExtract = pvSession.role === "reader" || pvSession.role === "operator";
    pvId("preview-role-note").hidden = canExtract;
    pvId("preview-run").disabled = !canExtract;
    pvId("preview-refresh").disabled = !canExtract;
    if (!canExtract) {
        pvId("preview-role-note").textContent = pvTr(pvSession.role === "author"
            ? "Signed in as author — you can register templates here. Extraction preview requires reader or operator."
            : "Signed in as reviewer — extraction preview requires reader or operator.");
    }
    pvId("preview-context").textContent =
        [pvSession.project, pvSession.scope, pvSession.name, pvTr(pvSession.role)].join(" · ");
    try {
        await pvLoadTemplates();
        if (canExtract) {
            await pvLoadDeliveries();
        } else {
            pvDeliveries = []; pvSources = [];
            pvPopulateDeliveries();
            pvPopulateSources();
        }
        pvDrawResult();
    } catch (error) {
        pvSetNotice(error.message, true);
    }
}

pvBoot();
