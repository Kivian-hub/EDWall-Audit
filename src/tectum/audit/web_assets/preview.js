"use strict";

const pvId = id => document.getElementById(id);
const pvRu = {
    "No confirmation received. Refresh the templates and check the version before retrying.":
        "Подтверждение не получено. Обновите шаблоны и проверьте версию перед повтором.",
    Jobs: "Задания", "Review and export agreed data": "Согласование и выгрузка данных",
    "Audit pages": "Страницы аудита", Language: "Язык", "Sign out": "Выйти",
    "EDWall · Audit Server — Extraction preview": "EDWall · Сервер аудита — Предпросмотр извлечения",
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
    "Field": "Поле", "Value": "Значение", "Source location": "Место в источнике",
    "Download original": "Скачать оригинал",
    "Full delivery": "Полная поставка", "Changes": "Изменения",
    "Check the template, the original and their versions.": "Проверьте шаблон, оригинал и их версии.",
    "The transfer stopped before completion. Nothing was applied. Send the request again.":
        "Передача прервалась. Изменения не применены. Повторите отправку.",
    "Several matches found. Check the layout and review the original manually.":
        "Найдено несколько совпадений. Проверьте разметку и сверьте оригинал вручную.",
    "No text layer found. Review the original manually.": "Текстовый слой не найден. Проверьте оригинал вручную.",
    "Sign in again and check your permissions.": "Войдите заново и проверьте права доступа.",
    "Check the selected file and refresh the list.": "Проверьте выбранный файл и обновите список.",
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

let pvRequestId = 0, pvSourceRequest = 0;
let pvLanguage = "en";
let pvSession = null;
const notifySessionChange = guardAuditSession(() => pvSession);
let pvTemplates = [], pvDeliveries = [], pvSources = [];
let pvResult = null, pvError = "", pvNoticeText = "", pvNoticeError = false;

const pvTr = key => pvLanguage === "ru" ? (pvRu[key] ?? key) : key;

function pvReadPref(key) {
    try { return localStorage.getItem(key); } catch { return null; }
}
function pvWritePref(key, value) {
    try { localStorage.setItem(key, value); } catch {}
}

function pvSetNotice(text, error = false) {
    pvNoticeText = text;
    pvNoticeError = error;
    const node = pvId("preview-notice");
    node.textContent = pvTr(text);
    node.dataset.error = String(error);
    node.setAttribute("role", error ? "alert" : "status");
}

async function pvRequest(path, options = {}) {
    const response = await auditRequest(path, options);
    const data = response.ok ? await response.json() : await response.json().catch(() => ({}));
    if (!response.ok) {
        if (response.status === 401 && pvSession) {
            pvClearSession();
            pvSetNotice("Sign in again and check your permissions.", true);
        }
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
    previewProof("preview-template-summary", item, pvLanguage);
}

function pvPopulateTemplates(preferred = null) {
    const select = pvId("preview-template");
    const prior = preferred || (select.selectedOptions[0]?.dataset.key ?? null);
    select.replaceChildren(...pvTemplates.map((item, index) => {
        const option = pvOption(String(index),
            previewReference(item, pvLanguage));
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
            entry.revision + " · " + pvTr(entry.mode === "full" ? "Full delivery" : "Changes") + " · " + entry.supplier + " · #" + entry.id);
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
    previewProof("preview-source-summary", source, pvLanguage);
}

function pvPopulateSources() {
    const select = pvId("preview-source");
    const prior = select.value;
    select.replaceChildren(...pvSources.map(source => {
        const option = pvOption(source.id,
            source.path + " · " + source.originalRevision);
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
    const request = ++pvSourceRequest;
    pvSources = [];
    pvPopulateSources();
    if (!delivery) return;
    const receipt = await pvRequest("/api/sources/" + encodeURIComponent(delivery));
    if (request !== pvSourceRequest || delivery !== pvId("preview-delivery").value || !pvSession) return;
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

function pvExplain(error) {
    if (error.message === "TEMPLATE_UNCONFIRMED") return "No confirmation received. Refresh the templates and check the version before retrying.";
    if (error.message === "INCOMPLETE_UPLOAD") return "The transfer stopped before completion. Nothing was applied. Send the request again.";
    if (error.status === 401 || error.status === 403) return "Sign in again and check your permissions.";
    if (/AMBIGUOUS|DUPLICATE_KEY/.test(error.message)) {
        return "Several matches found. Check the layout and review the original manually.";
    }
    if (error.message.startsWith("NO_TEXT")) return "No text layer found. Review the original manually.";
    return "Check the template, the original and their versions.";
}

function pvInvalidate() {
    pvRequestId++;
    pvResult = null;
    pvError = "";
    pvSetNotice("");
    pvDrawResult();
    pvId("preview-run").disabled = !["operator", "reader"].includes(pvSession?.role);
}

function pvDrawResult() {
    pvId("preview-error").hidden = !pvError;
    pvId("preview-error").textContent = pvTr(pvError);
    if (pvError || !pvResult) {
        pvId("preview-result").hidden = true;
        pvId("preview-empty").hidden = Boolean(pvError);
        pvId("preview-fields").replaceChildren();
        pvId("preview-download").removeAttribute("href");
        pvId("preview-summary").replaceChildren();
        pvId("preview-version").textContent = "";
        return;
    }
    const result = pvResult;
    const template = result.template || {};
    pvId("preview-version").textContent = previewReference(template, pvLanguage);
    const summary = pvId("preview-summary");
    summary.replaceChildren();
    for (const [label, value] of [
        [pvTr("Template version"), previewReference(template, pvLanguage)],
        [pvTr("Template SHA-256"), template.sha256 || ""],
        [pvTr("Document kind"), previewName(result.documentKind, pvLanguage) || ""],
        [pvTr("Delivery"), result.deliveryId == null ? "" : String(result.deliveryId)],
        [pvTr("Original path"), result.source?.path || ""],
    ]) {
        const dt = document.createElement("dt"); dt.textContent = label;
        const dd = document.createElement("dd"); dd.textContent = value;
        summary.append(dt, dd);
    }
    pvId("preview-download").href = "/api/sources/" + result.deliveryId + "/original?source=" +
        encodeURIComponent(result.source.id);
    renderPreviewFields(result, pvLanguage, pvSession?.role === "operator");
    pvId("preview-empty").hidden = true;
    pvId("preview-result").hidden = false;
}

function pvApplyLanguage() {
    document.documentElement.lang = pvLanguage;
    document.title = pvTr("EDWall · Audit Server — Extraction preview");
    for (const node of document.querySelectorAll("[data-i]")) node.textContent = pvTr(node.dataset.i);
    for (const node of document.querySelectorAll("[data-i-aria]")) node.setAttribute("aria-label", pvTr(node.dataset.iAria));
    appearanceLabels();
    if (pvSession) pvId("preview-context").textContent =
        auditIdentity(pvSession, pvTr(pvSession.role));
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
        pvSetNotice("Select a template, delivery and original first.", true);
        return;
    }
    pvInvalidate();
    const request = pvRequestId;
    pvSetNotice("Loading...");
    pvId("preview-run").disabled = true;
    try {
        const result = await pvPost("/api/templates/extract", {
            delivery: Number(delivery), source, template: template.id, version: template.version,
        });
        if (request !== pvRequestId) return;
        if (result.template?.sha256 !== pvSelectedTemplate()?.sha256 ||
            result.source?.sha256 !== pvCurrentSource()?.sha256 || result.source?.id !== source ||
            String(result.deliveryId) !== delivery) throw new Error();
        pvResult = result;
        pvSetNotice("Preview ready");
    } catch (error) {
        if (request !== pvRequestId) return;
        pvError = pvExplain(error);
        pvSetNotice("Extraction refused", true);
    } finally {
        if (request === pvRequestId) {
            pvId("preview-run").disabled = false;
            pvDrawResult();
        }
    }
}

function pvClearSession() {
    pvSession = null;
    pvSourceRequest++;
    pvInvalidate();
    pvTemplates = pvDeliveries = pvSources = [];
    pvId("preview-template-file").value = "";
    for (const id of ["preview-template","preview-delivery","preview-source","preview-template-summary",
                      "preview-source-summary","preview-context"]) pvId(id).replaceChildren();
    pvId("preview-logout").hidden = true;
    pvId("preview-signin").hidden = false;
    pvId("preview-app").hidden = true;
}

function pvBind() {
    pvId("preview-download").onclick = async event => {
        event.preventDefault();
        try { await auditDownload(event.currentTarget); }
        catch(error) {
            if (error.status === 401) pvClearSession();
            pvSetNotice(pvExplain(error),true);
        }
    };
    pvId("preview-language").onchange = () => {
        pvLanguage = pvId("preview-language").value === "ru" ? "ru" : "en";
        pvWritePref("auditLanguage", pvLanguage);
        pvApplyLanguage();
    };
    pvId("preview-logout").onclick = async () => {
        try { await pvPost("/api/logout", {}); } catch {}
        notifySessionChange();
        pvClearSession();
        pvSetNotice("");
    };
    pvId("preview-template").onchange = () => { pvUpdateTemplateSummary(); pvInvalidate(); };
    pvId("preview-source").onchange = () => { pvUpdateSourceSummary(); pvInvalidate(); };
    pvId("preview-delivery").onchange = async () => {
        pvInvalidate();
        try { await pvLoadDeliveryDetail(); }
        catch (error) { pvSetNotice(pvExplain(error), true); }
    };
    pvId("preview-template-refresh").onclick = async () => {
        pvInvalidate();
        try { await pvLoadTemplates(); pvInvalidate(); }
        catch (error) { pvSetNotice(pvExplain(error), true); }
    };
    pvId("preview-refresh").onclick = async () => {
        pvInvalidate();
        try { await pvLoadDeliveries(); pvInvalidate(); }
        catch (error) { pvSetNotice(pvExplain(error), true); }
    };
    pvId("preview-run").onclick = pvRun;
    pvId("preview-upload-form").onsubmit = async event => {
        event.preventDefault();
        const file = pvId("preview-template-file").files[0];
        if (!file) { pvSetNotice("Choose a template JSON file.", true); return; }
        let template;
        try { template = JSON.parse((await file.text()).replace(/^\uFEFF/, "")); }
        catch (error) { pvSetNotice("Invalid template JSON", true); return; }
        pvId("preview-template-upload").disabled = true;
        try {
            const receipt = await pvPost("/api/templates", {template}).catch(error => {
                if (error.status) throw error;
                throw new Error("TEMPLATE_UNCONFIRMED");
            });
            pvSetNotice(receipt.created ? "Template registered" : "Template already present");
            await pvLoadTemplates(template.id + "@" + template.version);
            pvResult = null; pvError = ""; pvDrawResult();
        } catch (error) {
            pvSetNotice(pvExplain(error), true);
        } finally {
            pvId("preview-template-upload").disabled = false;
        }
    };
}

async function pvBoot() {
    const params = new URLSearchParams(location.search);
    bindAppearance();
    const linkedLang = params.get("lang");
    if (linkedLang === "en" || linkedLang === "ru") pvWritePref("auditLanguage", linkedLang);
    pvLanguage = (linkedLang === "en" || linkedLang === "ru")
        ? linkedLang
        : (pvReadPref("auditLanguage") === "ru" ? "ru" : "en");
    pvId("preview-language").value = pvLanguage;
    pvApplyLanguage();
    pvBind();
    pvSetNotice("Loading...");
    try { pvSession = await pvRequest("/api/me"); }
    catch (error) {
        pvId("preview-signin").hidden = false;
        pvId("preview-app").hidden = true;
        pvId("preview-logout").hidden = true;
        pvSetNotice(pvExplain(error), true);
        return;
    }
    pvSetNotice("");
    if (pvSession.role === "supplier") return location.replace("/?lang=" + pvLanguage);
    document.getElementById("agreed-link").hidden = pvSession.role === "operator";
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
        auditIdentity(pvSession, pvTr(pvSession.role));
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
        pvSetNotice(pvExplain(error), true);
    }
}

pvBoot();
