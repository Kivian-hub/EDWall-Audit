"use strict";

const byId = id => document.getElementById(id);
const ru = {
    theme: "Сменить тему", title: "Сверка источников", inputs: "Входы и профиль",
    source: "Исходные CSV или XLSX", right: "Назначения CSV или XLSX",
    sourceSheet: "Лист исходных данных", rightSheet: "Лист назначений", profile: "Сохранённый профиль JSON",
    scope: "Область", asOf: "Дата и время (UTC)", run: "Рассчитать", saveProfile: "Сохранить профиль",
    saveReport: "Скачать сверку", saveDetails: "Скачать детали CSV",
    register: "Вклады исходных строк", filter: "Распределение", all: "Все", issues: "Открытые замечания",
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
Object.assign(en, {unique: "Unique", allocated: "Allocated", ambiguous: "Ambiguous", unassigned: "Unassigned", loading: "Calculating…",
    MATCH: "Detail view matches", VIEW_MISMATCH: "Detail view mismatch", defaultProfile: "PS-01 profile",
    approvalBlocked: "Approval blocked", calculated: "Calculation complete", SELECT_TABLE: "Select a table up to 32 MiB",
    SELECT_SHEET: "Specify the worksheet", SOURCE_HASH_MISMATCH: "Source file hash changed",
    UNSUPPORTED_PROFILE: "Unsupported profile", INVALID_PROFILE: "Invalid profile"});
Object.assign(en, {sourceRegistered: "Delivery registered", sourceRepeated: "Delivery repeated",
    sourceOpened: "Project copy opened", sourceHead: "Chain head", sourceBase: "Full basis"});
const text = key => (byId("lang").value === "ru" ? ru[key] : en[key]) ?? key;
let restored = null, report = null, comparison = null, selected = null, page = 0, revision = 0;
let runMessage = null, viewMessage = null;
const pageSize = 4;

function status(id, message) {
    const node = byId(id);
    const [key, ...rest] = (message?.text ?? "").split(" · ");
    node.textContent = key ? [text(key), ...rest].join(" · ") : "";
    node.dataset.tone = message?.tone ?? "";
}

function profileLabel() {
    byId("profile-note").textContent = restored ? restored.profile.profileId + " · " + restored.profile.version : text("defaultProfile");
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
    const rows = report?.reconciliation.contributions ?? [];
    const visible = rows.filter(row => byId("filter").value === "all" || !["unique", "allocated"].includes(row.distribution));
    const tbody = byId("register");
    tbody.replaceChildren();
    for (const row of visible.slice(page * pageSize, (page + 1) * pageSize)) {
        const tr = tbody.insertRow();
        const button = document.createElement("button");
        button.textContent = row.id;
        button.onclick = () => {
            selected = row.id;
            byId("evidence").textContent = row.locators.join("\n");
        };
        tr.insertCell().append(button);
        for (const [value, numeric] of [[row.source, true], [row.joined, true], [row.unit, false],
                                        [text(row.distribution), false]]) {
            const cell = tr.insertCell();
            if (numeric) cell.className = "amount";
            cell.textContent = value;
        }
    }
    byId("counts").textContent = report ? [
        visible.length + " / " + rows.length,
        ...report.reconciliation.totals.map(total => total.source + " → " + total.joined + " " + total.id),
    ].join(" · ") : "";
    byId("previous").disabled = page === 0;
    byId("next").disabled = (page + 1) * pageSize >= visible.length;
    byId("evidence").textContent = rows.find(row => row.id === selected)?.locators.join("\n") ?? "";
}

function refresh() {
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
    revision++;
    report = comparison = runMessage = viewMessage = selected = null;
    page = 0;
    byId("view").value = "";
    refresh();
}

function defaultProfile(source, right) {
    const ref = table => ({path: table.name, address: table.name, version: "R2", sha256: table.sha256});
    return {profileId: "PS-01", version: "1.0.0", sourceRef: ref(source), grain: ["work_id"],
            measure: "cost", unitField: "currency", measureKind: "sum", allocation: "single", scale: 2,
            rounding: "HALF_EVEN", steps: [{rightRef: ref(right), rightRowKey: ["assignment_id"],
                leftKey: ["work_id"], rightKey: ["work_id"], keyTypes: [{left: "text", right: "text"}],
                join: "inner", minMatches: 1, maxMatches: 1, recipientKey: ["contractor"], filters: []}]};
}

async function restoreProfile(file) {
    invalidate();
    restored = null;
    const current = revision;
    if (!file) return refresh();
    try {
        if (file.size > 1048576) throw new Error("INVALID_PROFILE");
        const saved = JSON.parse(await file.text());
        if (current !== revision) return;
        if (saved.format && saved.format !== "audit-portable-profile-1") throw new Error("INVALID_PROFILE");
        restored = saved.format ? saved : {profile: saved};
        if (!supportedProfile(restored.profile)) throw new Error("UNSUPPORTED_PROFILE");
        if (restored.inputSelection) {
            byId("sourceSheet").value = restored.inputSelection.sourceSheet ?? "";
            const sheets = restored.inputSelection.rightSheets;
            byId("rightSheet").value = sheets.length > 1 ? JSON.stringify(sheets) : sheets[0] ?? "";
        }
        if (typeof restored.scope === "string") byId("scope").value = restored.scope;
        if (typeof restored.asOf === "string") byId("asOf").value = restored.asOf;
    } catch (error) {
        if (current !== revision) return;
        restored = {invalid: true, profile: {profileId: "—", version: "—"}};
        runMessage = {text: error instanceof SyntaxError ? "INVALID_PROFILE" : error.message, tone: "error"};
    }
    refresh();
}

async function calculate() {
    invalidate();
    const current = revision;
    runMessage = {text: "loading"};
    refresh();
    try {
        if (restored?.invalid) throw new Error("INVALID_PROFILE");
        const scope = byId("scope").value.trim();
        const asOf = byId("asOf").value.trim();
        if (!scope || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(asOf) ||
            !Number.isFinite(Date.parse(asOf))) throw new Error("INVALID_SCOPE_OR_DATE");
        const rightFiles = [...byId("right").files];
        const rightSheet = byId("rightSheet").value;
        const sheets = rightFiles.length <= 1 ? [rightSheet || null] :
            rightSheet ? JSON.parse(rightSheet) : rightFiles.map(() => null);
        if (!Array.isArray(sheets) || sheets.length !== rightFiles.length) throw new Error("WORKSHEET_MISMATCH");
        const [source, ...rights] = await Promise.all([
            readInput(byId("source").files[0], byId("sourceSheet").value),
            ...rightFiles.map((file, index) => readInput(file, sheets[index])),
        ]);
        if (current !== revision) return;
        if (restored?.inputSelection &&
            (restored.inputSelection.sourceSheet !== source.sheet ||
             json(restored.inputSelection.rightSheets) !== json(rights.map(table => table.sheet)))) {
            throw new Error("WORKSHEET_MISMATCH");
        }
        if (!restored && rights.length !== 1) throw new Error("UNSUPPORTED_PROFILE");
        report = reconcilePortable(restored?.profile ?? defaultProfile(source, rights[0]),
                                   source, rights, scope, asOf, restored?.calculationOptions);
        runMessage = {text: report.calculation.approvalBlocked ? "approvalBlocked" : "calculated",
                      tone: report.calculation.approvalBlocked ? "error" : "ok"};
        if (report.calculation.issues.length) {
            runMessage.text += " · " + [...new Set(report.calculation.issues.map(issue => issue.code))].join(", ");
        }
    } catch (error) {
        if (current !== revision) return;
        runMessage = {text: error.message, tone: "error"};
    }
    refresh();
}

async function checkView(file) {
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
    byId(id).addEventListener("change", invalidate);
}
byId("asOf").value = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
byId("profile").onchange = event => restoreProfile(event.target.files[0]);
byId("run").onclick = calculate;
byId("view").onchange = event => checkView(event.target.files[0]);
byId("save-profile").onclick = () => saveFile("audit-profile.json", {
    format: "audit-portable-profile-1", profile: report.profile, inputSelection: report.inputSelection,
    scope: report.reconciliation.meta.scope, asOf: report.reconciliation.meta.asOf,
    ...(restored?.calculationOptions ? {calculationOptions: restored.calculationOptions} : {}),
});
byId("save-report").onclick = () => saveFile("reconciliation.json", report.reconciliation);
byId("save-details").onclick = () => saveFile("detail.csv", writeDetail(report), "text/csv;charset=utf-8");
byId("save-measures").onclick = () => saveFile("measures.json", report.measures);
byId("save-comparison").onclick = () => saveFile("comparison.json", comparison);
byId("filter").onchange = () => { page = 0; draw(); };
byId("previous").onclick = () => { page--; draw(); };
byId("next").onclick = () => { page++; draw(); };
byId("theme").onclick = () => {
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
};
byId("lang").onchange = event => {
    document.documentElement.lang = event.target.value;
    for (const node of document.querySelectorAll("[data-msg]")) node.textContent = text(node.dataset.msg);
    refresh();
    drawPortableSources();
};
initializePortableSources();
initializePortableTemplates();
const deepLink = new URLSearchParams(location.search);
const linkedTheme = deepLink.get("theme");
if (linkedTheme === "light" || linkedTheme === "dark") {
    document.documentElement.dataset.theme = linkedTheme;
}
const linkedLang = deepLink.get("lang");
if (linkedLang === "en" || linkedLang === "ru") {
    byId("lang").value = linkedLang;
    byId("lang").onchange({target: byId("lang")});
} else {
    refresh();
}
