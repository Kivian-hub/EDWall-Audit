"use strict";

const byId = id => document.getElementById(id);
const ru = {
    title: "Сверка источников", inputs: "Входы и профиль",
    skipToContent: "Перейти к содержимому",
    source: "Исходные CSV или XLSX", right: "Назначения CSV или XLSX",
    sourceSheet: "Лист исходных данных", rightSheet: "Лист назначений",
    downloads: "Скачать результаты",
    profile: "Сохранённый профиль JSON",
    scope: "Область", asOf: "Дата и время (UTC)", run: "Рассчитать", saveProfile: "Сохранить профиль",
    saveReport: "Скачать сверку", saveDetails: "Скачать детали CSV",
    register: "Вклады исходных строк", filter: "Распределение", all: "Все", issues: "Открытые замечания",
    searchKey: "Фильтр по тегу / ключу", pageSizeLabel: "Строк на странице",
    noRows: "Загрузите данные и нажмите «Рассчитать», чтобы увидеть строки.",
    noMatchingRows: "Нет строк, подходящих под фильтр.",
    noEvidence: "Выберите строку в таблице для просмотра доказательств.",
    noDeliveries: "Зарегистрированных поставок нет.",
    appTitle: "EDWall · Аудит Портативный",
    languageLabel: "Язык",
    workspacesLabel: "Разделы аудита",
    previous: "Назад", next: "Далее", key: "Исходный ключ", sourceAmount: "Исходное",
    joined: "После соединения", unit: "Ед.", status: "Статус", view: "Проверка витрины", viewFile: "Детали CSV",
    saveComparison: "Скачать сравнение", evidence: "Адреса доказательств", unique: "Однозначно", allocated: "Распределено",
    ambiguous: "Спорно", unassigned: "Без назначения", loading: "Расчёт…",
    MATCH: "Витрина совпадает", VIEW_MISMATCH: "Расхождение витрины",
    defaultProfile: "Профиль PS-01", approvalBlocked: "Согласование заблокировано",
    calculated: "Расчёт выполнен",
    saveMeasures: "Скачать показатели", measures: "Отношение и конверсия единиц",
    sourcesTitle: "Поставки источников", sourceRegisterTitle: "Регистрация поставки",
    sourceDescriptor: "Опись поставки", sourceFolder: "Папка с оригиналами", sourceProject: "Копия проекта",
    sourceRegister: "Зарегистрировать поставку", sourceOpen: "Открыть копию проекта", sourceSave: "Сохранить копию проекта",
    sourceRevision: "Ревизия", sourceSupplier: "Поставщик", sourceScope: "Договорная область",
    sourceMode: "Режим", sourceHistory: "История поставки", sourceReceipt: "Скачать квитанцию",
    sourceRows: "Скачать историю строк", sourceEvidence: "Ячейка оригинала", sourceID: "Источник",
    sourceRaw: "Скачать исходную опись",
    sourceRow: "Строка", sourceColumn: "Столбец", readCell: "Прочитать доказательство",
    sourceRegistered: "Поставка зарегистрирована", sourceRepeated: "Повтор поставки",
    sourceOpened: "Копия проекта открыта", sourceHead: "Последняя ревизия", sourceBase: "Полная основа",
    SELECT_TABLE: "Выберите таблицу до 32 МиБ", SELECT_SHEET: "Укажите лист",
    SOURCE_HASH_MISMATCH: "Хеш исходного файла изменился",
    UNSUPPORTED_PROFILE: "Неподдерживаемый профиль", INVALID_PROFILE: "Некорректный профиль",
    previewTitle: "Предпросмотр извлечения",
    previewLimits: "Офлайн-предпросмотр: только шаблоны JSON-pointer. Все данные остаются на этом устройстве.",
    previewTemplateSection: "Шаблон и версия", previewTemplateLabel: "Версионный шаблон",
    previewRefreshTemplates: "Обновить шаблоны", previewTemplateFile: "JSON шаблона",
    previewRegisterTemplate: "Зарегистрировать шаблон", previewSourcesSection: "Зарегистрированный источник",
    previewDeliveryLabel: "Поставка", previewOriginalLabel: "Оригинал",
    previewRefreshSources: "Обновить источники", previewRun: "Предпросмотр извлечения",
    previewResult: "Результат извлечения",
    previewEmpty: "Выберите шаблон и зарегистрированный оригинал, затем запустите предпросмотр.",
    previewField: "Поле", previewValue: "Значение", previewLocator: "Локатор",
};
const en = Object.fromEntries([...document.querySelectorAll("[data-msg]")].map(node => [node.dataset.msg, node.textContent]));
Object.assign(en, {sourceSheet:"Source worksheet", rightSheet:"Assignments worksheet", unique: "Unique", allocated: "Allocated", ambiguous: "Ambiguous", unassigned: "Unassigned", loading: "Calculating…",
    MATCH: "Detail view matches", VIEW_MISMATCH: "Detail view mismatch", defaultProfile: "PS-01 profile",
    approvalBlocked: "Approval blocked", calculated: "Calculation complete", SELECT_TABLE: "Select a table up to 32 MiB",
    SELECT_SHEET: "Specify the worksheet", SOURCE_HASH_MISMATCH: "Source file hash changed",
    UNSUPPORTED_PROFILE: "Unsupported profile", INVALID_PROFILE: "Invalid profile"});
Object.assign(en, {sourceRegistered: "Delivery registered", sourceRepeated: "Delivery repeated",
    sourceOpened: "Project copy opened", sourceHead: "Chain head", sourceBase: "Full basis",
    noRows: "Load inputs and click Calculate to view contributions.",
    noMatchingRows: "No contributions match the current filter.",
    noEvidence: "Select a contribution row to view its locators.",
    noDeliveries: "No deliveries registered yet.",
    appTitle: "EDWall · Audit Portable",
    languageLabel: "Language",
    workspacesLabel: "Audit workspaces"});
Object.assign(en, {
    INVALID_PROFILE_DATE: "Invalid UTC timestamp in the profile. Choose a corrected profile or clear the file.",
    NEED_SOURCE: "Choose the source CSV or XLSX file.",
    NEED_ASSIGNMENTS: "Choose at least one assignments CSV or XLSX file.",
    INVALID_SCOPE_OR_DATE: "Enter a scope and a valid UTC time, for example 2026-01-15T09:30:00Z.",
    WORKSHEET_MISMATCH: "Match the worksheet names to the selected files in order. Check the saved profile."
});
Object.assign(ru, {
    INVALID_PROFILE_DATE: "В профиле неверная дата UTC. Выберите исправленный профиль или очистите поле файла.",
    NEED_SOURCE: "Выберите исходную таблицу CSV или XLSX.",
    NEED_ASSIGNMENTS: "Выберите хотя бы одну таблицу назначений CSV или XLSX.",
    INVALID_SCOPE_OR_DATE: "Укажите область и время UTC, например 2026-01-15T09:30:00Z.",
    WORKSHEET_MISMATCH: "Сверьте имена и порядок листов с выбранными файлами и сохранённым профилем."
});
Object.assign(ru, {reviewAssignments: "Проверить назначения", sourceCell: "Исходное значение",
    assignedOnce: "Однозначно", missingCost: "Без назначения", unclearCost: "Несколько назначений"});
Object.assign(en, {reviewAssignments: "Review assignments", sourceCell: "Source",
    assignedOnce: "Assigned", missingCost: "Unassigned", unclearCost: "Ambiguous"});
Object.assign(en, {cancelRun: "Cancel", cancelled: "Calculation cancelled. Files are still selected.",
    WORKER_FAILED: "Local calculation could not start. Reopen the original HTML in Edge or Chrome."});
Object.assign(ru, {cancelRun: "Отменить", cancelled: "Расчёт отменён. Выбранные файлы сохранены.",
    WORKER_FAILED: "Не удалось запустить расчёт. Откройте исходный HTML в Edge или Chrome."});
Object.assign(en, {sourceFiles: "Or select individual files", sourceFilesHint:
    "For files in one folder only. Selecting files clears the folder choice and vice versa."});
Object.assign(ru, {sourceFiles: "Или выберите файлы по отдельности", sourceFilesHint:
    "Только для файлов без подпапок. Выбор файлов сбросит выбор папки и наоборот."});
const text = key => (byId("lang").value === "ru" ? ru[key] : en[key]) ?? key;
let restored = null, report = null, comparison = null, selected = null, page = 0, revision = 0;
let runMessage = null, viewMessage = null;
let pageSize = 10;

function readPref(key) {
    try { return localStorage.getItem(key); } catch { return null; }
}
function writePref(key, value) {
    try { localStorage.setItem(key, value); } catch {}
}

function status(id, message) {
    const node = byId(id);
    const [key, ...rest] = (message?.text ?? "").split(" · ");
    node.textContent = key ? [text(key), ...rest].join(" · ") : "";
    node.dataset.tone = message?.tone ?? "";
    node.setAttribute("role", message?.tone === "error" ? "alert" : "status");
}

function profileLabel() {
    const profile = report?.profile ?? restored?.profile;
    const revision = profile?.sourceRef?.version;
    byId("profile-note").textContent = profile ? profile.profileId + " · " + profile.version +
        (revision ? " · " + text("sourceRevision") + " " + revision : "") : text("defaultProfile");
}

function viewDetails() {
    byId("differences").textContent = comparison ? comparison.samples.map(item => {
        const row = item.record;
        const sign = item.direction === "missing" ? "−" : "+";
        return [sign, row.assignment || row.sourceKey || row.record, row.recipient, row.amount, row.unit]
            .filter(Boolean).join(" ");
    }).join("\n") : "";
    status("view-status", viewMessage);
}

function draw() {
    handover.rowChanged();
    const rows = report?.reconciliation.contributions ?? [];
    const needle = byId("key-filter").value.trim().toLowerCase();
    const all = byId("filter").value === "all";
    const visible = all && !needle ? rows : rows.filter(row => {
        if (!all && ["unique", "allocated"].includes(row.distribution)) return false;
        if (needle && !row.id.toLowerCase().includes(needle) && !String(row.distribution).toLowerCase().includes(needle)) return false;
        return true;
    });
    const maxPage = Math.max(0, Math.ceil(visible.length / pageSize) - 1);
    if (page > maxPage) page = maxPage;
    const tbody = byId("register");
    tbody.replaceChildren();
    for (const row of visible.slice(page * pageSize, (page + 1) * pageSize)) {
        const tr = tbody.insertRow();
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = row.id;
        button.setAttribute("aria-pressed", String(selected === row.id));
        button.onclick = () => {
            for (const item of tbody.querySelectorAll("button"))
                item.setAttribute("aria-pressed", String(item === button));
            selected = row.id;
            handover.rowChanged();
            displayEvidence(row.locators);
            button.focus({preventScroll:true});
        };
        const key = document.createElement("span");
        key.className = "print-value";
        key.textContent = row.id;
        tr.insertCell().append(button, key);
        for (const [value, numeric] of [[row.source, true], [row.joined, true], [row.unit, false],
                                        [text(row.distribution), false]]) {
            const cell = tr.insertCell();
            if (numeric) cell.className = "amount";
            cell.textContent = value;
        }
    }
    if (!visible.length) {
        const cell = tbody.insertRow().insertCell();
        cell.colSpan = 5;
        cell.className = "empty-state";
        cell.textContent = text(rows.length ? "noMatchingRows" : "noRows");
    }
    byId("counts").textContent = report ? [
        visible.length + " / " + rows.length,
        ...report.reconciliation.totals.map(total => {
            const parts = [[text("sourceCell"),total.source],[text("assignedOnce"),total.assigned],
                [text("missingCost"),total.unassigned],[text("unclearCost"),total.ambiguous]];
            return parts.filter(([,v]) => v != null).map(([k,v]) => k + " " + v + " " + total.id).join(" · ");
        }),
    ].join(" · ") : "";
    byId("previous").disabled = page === 0;
    byId("next").disabled = (page + 1) * pageSize >= visible.length;
    const review = byId("review-assignments");
    review.hidden = !rows.some(row => !["unique", "allocated"].includes(row.distribution));
    const activeLocators = visible.find(row => row.id === selected)?.locators;
    displayEvidence(activeLocators);
}

function displayEvidence(activeLocators) {
    byId("evidence-panel").hidden = !activeLocators;
    byId("evidence").textContent = activeLocators ? activeLocators.join("\n") : text("noEvidence");
}

function refresh() {
    byId("reconciliation-page").classList.toggle("has-results", !!report);
    for (const id of ["result-files", "comparison-panel"]) byId(id).hidden = !report;
    modelInbox.paint();
    handover.paint();
    profileLabel();
    status("run-status", runMessage);
    viewDetails();
    draw();
    for (const id of ["save-profile", "save-report", "save-details", "view"]) byId(id).disabled = !report;
    byId("save-comparison").disabled = !comparison;
    const showMeasures = Boolean(report && Object.keys(report.measures).length);
    byId("save-measures").disabled = !showMeasures;
    byId("measure-panel").hidden = !showMeasures;
    byId("measure-output").textContent = showMeasures ? JSON.stringify(report.measures, null, 2) : "";
    byId("input-order").textContent = [...byId("right").files].map(file => file.name).join(" → ");
}

function invalidate() {
    handover.reset();
    activeRun?.();
    setRunning(false);
    for (const id of ["source", "right", "scope", "asOf", "rightSheet", "profile"]) {
        const input = byId(id);
        if (input.getAttribute("aria-describedby") === "run-status") {
            input.removeAttribute("aria-invalid");
            input.removeAttribute("aria-describedby");
        }
    }
    revision++;
    report = comparison = runMessage = viewMessage = selected = null;
    page = 0;
    byId("view").value = "";
    refresh();
}

let activeRun = null;

function setRunning(running) {
    byId("run").disabled = running;
    byId("cancel-run").hidden = !running;
    byId("run-progress").hidden = !running;
    byId("run-progress").removeAttribute("value");
    byId("run-percent").textContent = "";
}

function reconcileAsync(message) {
    const script = new Blob([byId("table-core").textContent, "\n",
        byId("calculation-worker").textContent], {type: "text/javascript"});
    const url = URL.createObjectURL(script);
    return new Promise((resolve, reject) => {
        let worker;
        let done = false;
        const finish = (value, error) => {
            if (done) return;
            done = true;
            worker?.terminate();
            URL.revokeObjectURL(url);
            activeRun = null;
            if (error) reject(new Error(error));
            else resolve(value);
        };
        try {
            worker = new Worker(url);
            activeRun = () => finish(null);
            worker.onerror = worker.onmessageerror = () => finish(null, "WORKER_FAILED");
            worker.onmessage = ({data}) => {
                if (done) return;
                if (data.progress !== undefined) {
                    byId("run-progress").value = data.progress;
                    byId("run-percent").textContent = data.progress + "%";
                } else {
                    finish(data.result, data.error);
                }
            };
            worker.postMessage(message);
        } catch {
            finish(null, "WORKER_FAILED");
        }
    });
}

async function restoreProfile(file) {
    invalidate();
    restored = null;
    const current = revision;
    if (!file) { restoreSheets(null); return refresh(); }
    try {
        if (file.size > 1048576) throw new Error("INVALID_PROFILE");
        const saved = JSON.parse(await file.text());
        if (current !== revision) return;
        if (saved.format && saved.format !== "audit-portable-profile-1") throw new Error("INVALID_PROFILE");
        restored = saved.format ? saved : {profile: saved};
        if (!supportedProfile(restored.profile)) throw new Error("UNSUPPORTED_PROFILE");
        if (Object.hasOwn(restored, "asOf") && !validAuditUtc(restored.asOf)) {
            throw new Error("INVALID_PROFILE_DATE");
        }
        const sheetName = value => value === null || typeof value === "string";
        if (restored.inputSelection && (!sheetName(restored.inputSelection.sourceSheet) ||
            !Array.isArray(restored.inputSelection.rightSheets) || !restored.inputSelection.rightSheets.every(sheetName)))
            throw new Error("INVALID_PROFILE");
        restoreSheets(restored.inputSelection);
        if (typeof restored.scope === "string") byId("scope").value = restored.scope;
        if (typeof restored.asOf === "string") byId("asOf").value = restored.asOf;
    } catch (error) {
        if (current !== revision) return;
        restored = {invalid: true, profile: {profileId: "—", version: "—"}};
        runMessage = {text: error instanceof SyntaxError ? "INVALID_PROFILE" : error.message, tone: "error"};
        markError("profile");
        return;
    }
    refresh();
}

function markError(field) {
    const input = byId(field);
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", "run-status");
    refresh();
    input.focus();
}

async function calculate() {
    invalidate();
    setRunning(true);
    const current = revision;

    runMessage = {text: "loading"};
    refresh();
    try {
        if (restored?.invalid) throw new Error("INVALID_PROFILE");
        const scope = byId("scope").value.trim();
        const asOf = byId("asOf").value.trim();
        if (!scope || !validAuditUtc(asOf)) throw new Error("INVALID_SCOPE_OR_DATE");
        const rightFiles = [...byId("right").files];
        if (!byId("source").files.length) throw new Error("NEED_SOURCE");
        if (!rightFiles.length) throw new Error("NEED_ASSIGNMENTS");
        await awaitSheets();
        if (current !== revision) return;
        const selection = handover.snapshot();
        const missing = document.querySelector("#source-sheets select:has(option:checked[value='']), #right-sheets select:has(option:checked[value=''])");
        if (missing) {
            setRunning(false);
            runMessage = {text: "SELECT_SHEET", tone: "error"};
            refresh();
            missing.focus();
            return;
        }
        const rightSheet = byId("rightSheet").value;
        const sheets = rightFiles.length <= 1 ? [rightSheet || null] :
            rightSheet ? JSON.parse(rightSheet) : rightFiles.map(() => null);
        if (!Array.isArray(sheets) || sheets.length !== rightFiles.length) throw new Error("WORKSHEET_MISMATCH");
        const allSheets = [byId("sourceSheet").value, ...sheets];
        const inputs = await Promise.all([byId("source").files[0], ...rightFiles].map(async (file, index) =>
            /\.xlsx$/i.test(file.name) ? {table: await readInput(file, allSheets[index], true)}
                : {file, sheet: allSheets[index]}));
        if (current !== revision) return;
        const result = await reconcileAsync({inputs, restored, scope, asOf});
        if (current !== revision) return;
        report = result;
        handover.bind(selection);
        setRunning(false);
        runMessage = {text: report.calculation.approvalBlocked ? "approvalBlocked" : "calculated",
                      tone: report.calculation.approvalBlocked ? "error" : "ok"};
        if (report.calculation.issues.length) {
            runMessage.text += " · " + [...new Set(report.calculation.issues.map(issue => issue.code))].join(", ");
        }
    } catch (error) {
        if (current !== revision) return;
        setRunning(false);
        const code = error instanceof SyntaxError ? "WORKSHEET_MISMATCH" : error.message;
        runMessage = {text: code, tone: "error"};
        const field = new Map([["NEED_SOURCE", "source"], ["NEED_ASSIGNMENTS", "right"],
            ["WORKSHEET_MISMATCH", "right"], ["INVALID_PROFILE", "profile"],
            ["INVALID_SCOPE_OR_DATE", byId("scope").value.trim() ? "asOf" : "scope"]]).get(code);
        if (field) return markError(field);
    }
    refresh();
}

async function checkView(file) {
    handover.viewChanged();
    comparison = viewMessage = null;
    refresh();
    if (!report || !file) return;
    const current = report;
    try {
        if (file.size > limit) throw new Error("INVALID_VIEW");
        const contents = await file.text();
        if (current !== report || byId("view").files[0] !== file) return;
        comparison = compareView(current, contents);
        viewMessage = {text: comparison.status + " · " + comparison.differenceCount,
                       tone: comparison.differenceCount ? "error" : "ok"};
    } catch (error) {
        if (current !== report || byId("view").files[0] !== file) return;
        viewMessage = {text: error.message, tone: "error"};
    }
    refresh();
}

function saveFile(name, value, type = "application/json") {
    const blob = new Blob([type === "application/json" ? json(value) + "\n" : value], {type});
    const address = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = address;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(address), 3000);
}

for (const id of ["source", "right", "sourceSheet", "rightSheet", "scope", "asOf"]) {
    const field = byId(id);
    field.addEventListener(field.type === "file" ? "change" : "input", () => {
        invalidate();
        if (id === "source") updateSheets(id, [restored?.inputSelection?.sourceSheet]);
        if (id === "right") updateSheets(id, restored?.inputSelection?.rightSheets);
    });
}
byId("asOf").addEventListener("change", () => {
    if (!validAuditUtc(byId("asOf").value.trim())) {
        invalidate();
        runMessage = {text: "INVALID_SCOPE_OR_DATE", tone: "error"};
        markError("asOf");
    }
});
byId("asOf").value = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
byId("profile").onchange = event => restoreProfile(event.target.files[0]);
byId("run").onclick = calculate;
byId("cancel-run").onclick = () => {
    invalidate();
    runMessage = {text: "cancelled"};
    refresh();
    byId("run").focus();
};
byId("view").onchange = event => checkView(event.target.files[0]);
function saveCalculation(...args) {
    if (!report) return;
    const meta = report.reconciliation.meta;
    if (!validAuditUtc(meta.asOf) || meta.asOf !== byId("asOf").value.trim()) {
        invalidate();
        runMessage = {text: "INVALID_SCOPE_OR_DATE", tone: "error"};
        return markError("asOf");
    }
    saveFile(...args);
}

// Print plain text alongside the controls that are hidden on paper.
window.addEventListener("beforeprint", () => {
    for (const field of document.querySelectorAll("#reconciliation-page label :is(input, select)")) {
        const label = field.closest("label");
        let output = label.querySelector(".print-value");
        if (!output) {
            output = document.createElement("span");
            output.className = "print-value";
            label.append(output);
        }
        const value = field.files ? [...field.files].map(file => file.name).join(", ") :
            field.selectedOptions ? field.selectedOptions[0]?.textContent : field.value;
        output.textContent = value || "—";
    }
});

byId("save-profile").onclick = () => saveCalculation("audit-profile.json", {
    format: "audit-portable-profile-1", profile: report.profile, inputSelection: report.inputSelection,
    scope: report.reconciliation.meta.scope, asOf: report.reconciliation.meta.asOf,
    ...(restored?.calculationOptions ? {calculationOptions: restored.calculationOptions} : {}),
});
byId("save-report").onclick = () => saveCalculation("reconciliation.json", report.reconciliation);
byId("save-details").onclick = () => saveCalculation("detail.csv", writeDetail(report), "text/csv;charset=utf-8");
byId("save-measures").onclick = () => saveCalculation("measures.json", report.measures);
byId("save-comparison").onclick = () => saveCalculation("comparison.json", comparison);
byId("review-assignments").onclick = () => {
    byId("key-filter").value = "";
    byId("filter").value = "issues";
    page = 0;
    selected = report.reconciliation.contributions.find(row =>
        !["unique", "allocated"].includes(row.distribution))?.id;
    draw();
    byId("register").querySelector("button")?.focus();
};
byId("filter").onchange = () => { page = 0; draw(); };
byId("key-filter").oninput = () => { page = 0; draw(); };
byId("page-size").onchange = event => { pageSize = Number(event.target.value) || 10; page = 0; draw(); };
byId("previous").onclick = () => { page--; draw(); };
byId("next").onclick = () => { page++; draw(); };
byId("lang").onchange = event => {
    const lang = event.target.value === "ru" ? "ru" : "en";
    document.documentElement.lang = lang;
    document.title = text("appTitle");
    writePref("auditLanguage", lang);
    byId("lang").setAttribute("aria-label", text("languageLabel"));
    const nav = document.querySelector("main nav");
    if (nav) nav.setAttribute("aria-label", text("workspacesLabel"));
    for (const node of document.querySelectorAll("[data-msg]")) node.textContent = text(node.dataset.msg);
    appearanceLabels();
    refresh();
    drawPortableSources();
};
const handover = initializeHandover();
const modelInbox = initializeModelInbox();
initializePortableSources();
initializePortableTemplates();
const deepLink = new URLSearchParams(location.search);
bindAppearance();
const linkedLang = deepLink.get("lang");
const savedLang = readPref("auditLanguage");
const initialLang = (linkedLang === "en" || linkedLang === "ru")
    ? linkedLang
    : (savedLang === "ru" ? "ru" : "en");
byId("lang").value = initialLang;
byId("lang").onchange({target: byId("lang")});
