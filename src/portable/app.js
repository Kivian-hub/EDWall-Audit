"use strict";

const byId = id => document.getElementById(id);
const ru = {
    NUMERIC_LIMIT: "Слишком много цифр. Допустимо до 28 цифр до точки и до 12 после неё. Проверьте исходную ячейку.",
    INVALID_MEASURE: "Некорректное число. Введите, например, 12.34 без пробелов, валюты и разделителя тысяч. Исправьте ячейку и повторите расчёт.",
    GRAIN_CONFLICT: "Ключ пуст или повторяется. Укажите уникальный ключ в каждой строке, например P-001 и P-002. Сверьте указанные строки и повторите расчёт.",
    pageRange: "Страница таблицы", rowsOnPage: "Строки", totalsScope: "Итоги рассчитаны по всей сверке.",
    sourceSubtotal: "Сумма исходных значений по фильтру", fullTotals: "Вся сверка",
    subtotalScope: "Сумма по фильтру учитывает все страницы выборки.",
    yes: "Да", no: "Нет",
    saveScope: "Скачать область проверки", tagCount: "Подсчёт тегов", allocationCheck: "Сверка распределения",
    outsideScope: "Свойства, комплектность и приёмка заказчиком не проверены.",
    hubIdLimit: "В Hub нельзя передать ключ длиннее 240 символов. Сверка сохранит ключ целиком.",
    title: "Сверка источников", inputs: "Входы и профиль",
    skipToContent: "Перейти к содержимому",
    source: "Исходные CSV или XLSX", right: "Назначения CSV или XLSX",
    sourceSheet: "Лист исходных данных", rightSheet: "Лист назначений",
    downloads: "Скачать результаты",
    profile: "Сохранённый профиль JSON",
    scope: "Область", asOf: "Дата и время (UTC)", run: "Рассчитать", saveProfile: "Сохранить профиль",
    saveReview: "Сверка строк (CSV)", saveReport: "Сверка для обмена (JSON)", saveDetails: "Детали для обмена (CSV)",
    register: "Вклады исходных строк", filter: "Распределение", all: "Все", issues: "Открытые замечания",
    searchKey: "Фильтр по тегу / ключу", pageSizeLabel: "Строк на странице",
    noRows: "Загрузите данные и нажмите «Рассчитать», чтобы увидеть строки.",
    noMatchingRows: "Нет строк, подходящих под фильтр.",
    noEvidence: "Выберите строку в таблице для просмотра доказательств.",
    noDeliveries: "Зарегистрированных поставок нет.",
    appTitle: "EDWall · Аудит Портативный",
    shareDocuments: "Передать ссылки на документы и историю связей этих тегов. Содержимое файлов останется здесь.",
    languageLabel: "Язык",
    workspacesLabel: "Разделы аудита",
    previous: "Назад", next: "Далее", key: "Исходный ключ", sourceAmount: "Исходное",
    joined: "После соединения", unit: "Ед.", status: "Статус", view: "Проверка витрины", viewFile: "Детали CSV",
    saveComparison: "Скачать сравнение", evidence: "Адреса доказательств", unique: "Однозначно", allocated: "Распределено",
    ambiguous: "Спорно", unassigned: "Без назначения", loading: "Расчёт…",
    MATCH: "Витрина совпадает", VIEW_MISMATCH: "Расхождение витрины",
    defaultProfile: "Распределение затрат", approvalBlocked: "Согласование заблокировано",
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
    previewLimits: "Шаблоны для JSON, TXT, XLSX, XML, DOCX и простых PDF с текстом. Файлы остаются на устройстве.",
    previewTemplateSection: "Шаблон и версия", previewTemplateLabel: "Версионный шаблон",
    previewRefreshTemplates: "Обновить шаблоны", previewTemplateFile: "JSON шаблона",
    previewRegisterTemplate: "Зарегистрировать шаблон", previewSourcesSection: "Зарегистрированный источник",
    previewDeliveryLabel: "Поставка", previewOriginalLabel: "Оригинал",
    previewRefreshSources: "Обновить источники", previewRun: "Предпросмотр извлечения",
    previewResult: "Результат извлечения",
    previewEmpty: "Выберите шаблон и зарегистрированный оригинал, затем запустите предпросмотр.",
    previewField: "Поле", previewValue: "Значение", previewLocator: "Место в источнике",
};
const en = Object.fromEntries([...document.querySelectorAll("[data-msg]")].map(node => [node.dataset.msg, node.textContent]));
Object.assign(en, {
    NUMERIC_LIMIT: "Too many digits. Use up to 28 digits before the decimal point and 12 after it. Check the source cell.",
    INVALID_MEASURE: "Invalid number. Enter a value such as 12.34 without spaces, currency or grouping. Correct the cell and run again.",
    GRAIN_CONFLICT: "Empty or repeated key. Supply a unique key per row, such as P-001 and P-002. Compare the listed rows and run again.",
    pageRange: "Table page", rowsOnPage: "Rows", totalsScope: "Totals cover the entire reconciliation.",
    sourceSubtotal: "Filtered source subtotal", fullTotals: "Full reconciliation",
    subtotalScope: "The subtotal includes matching rows on all pages.",
    yes: "Yes", no: "No",
    tagCount: "Tag count", allocationCheck: "Allocation check",
    outsideScope: "Properties, completeness and customer acceptance unchecked.",
    hubIdLimit: "Hub cannot index keys over 240 characters. The review retains the full key.",
    sourceSheet:"Source worksheet", rightSheet:"Assignments worksheet", unique: "Unique", allocated: "Allocated", ambiguous: "Ambiguous", unassigned: "Unassigned", loading: "Calculating…",
    MATCH: "Detail view matches", VIEW_MISMATCH: "Detail view mismatch", defaultProfile: "Cost allocation",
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
    shareDocuments: "Include document references and their history for these tags. File contents stay here.",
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
Object.assign(en, {
    UNASSIGNED: "No recipient assigned",
    AMBIGUOUS: "Several recipients match",
    ROUNDING_REMAINDER: "Rounding difference",
    MULTIPLE_UNITS: "Review each unit separately",
    RATIO_BLOCKED: "Ratio cannot be calculated",
    CALCULATION_BLOCKED: "Check the calculation",
    reviewIssue: "Review this row in Audit",
    countUnit: "tags",
    tagProfile: "Tag reconciliation",
    tagCostProfile: "Costs by model tag",
    SOURCE_TRUNCATED: "The source file is incomplete. Select the full copy listed in the inventory.",
    costProfile: "Cost allocation",
    RIGHT_ORPHAN: "An assignment has no matching source row.", INVALID_SHARES: "Check the allocation shares.",
    MULTIPLE_GLOBAL_IDS: "Several identifiers match the same row.", INVALID_UNIT: "Enter a unit as text.",
    RIGHT_ID_CONFLICT: "Use a unique assignment identifier.", COLUMN_MISSING: "Add the missing column.",
    MODEL_PROJECT: "Select the same project as the 3D model. Check the project on every row.",
    INVALID_XLSX: "Choose a readable Excel workbook.", INVALID_VIEW: "Choose the saved comparison file.",
    inputError: "Check the selected files and the column mapping, then try again."
});
Object.assign(ru, {
    UNASSIGNED: "Не указан получатель",
    AMBIGUOUS: "Подходят несколько получателей",
    ROUNDING_REMAINDER: "Остаток после округления",
    MULTIPLE_UNITS: "Проверьте каждую единицу отдельно",
    RATIO_BLOCKED: "Нельзя вычислить отношение",
    CALCULATION_BLOCKED: "Проверьте расчёт",
    reviewIssue: "Проверьте строку в Audit",
    countUnit: "шт.",
    tagProfile: "Сверка тегов",
    tagCostProfile: "Стоимость по тегам модели",
    SOURCE_TRUNCATED: "Исходный файл получен не полностью. Выберите полную копию из описи.",
    costProfile: "Распределение затрат",
    RIGHT_ORPHAN: "Для назначения нет строки в исходной таблице.", INVALID_SHARES: "Проверьте доли распределения.",
    MULTIPLE_GLOBAL_IDS: "Строке соответствуют несколько идентификаторов.", INVALID_UNIT: "Укажите единицу измерения текстом.",
    RIGHT_ID_CONFLICT: "Укажите уникальный номер назначения.", COLUMN_MISSING: "Добавьте недостающий столбец.",
    MODEL_PROJECT: "Выберите проект модели 3D. Проверьте, что во всех строках указан один и тот же проект.",
    INVALID_XLSX: "Выберите доступную для чтения книгу Excel.", INVALID_VIEW: "Выберите сохранённый файл сравнения.",
    inputError: "Проверьте файлы и сопоставление столбцов, затем повторите попытку."
});
Object.assign(en, {
    inspectColumns:"Check columns", mappingTitle:"Input columns", mappingReady:"Columns checked. No calculation was run.",
    mappingBlocked:"Check the file and profile before calculating. The inputs do not match.",
    mappingUnused:"Not used in this calculation", mappingMissing:"Missing required columns",
    mappingRemoved:"Removed columns", mappingAdded:"New columns", mappingOrder:"Column names or order changed",
    mappingDelimiter:"File separator changed", mappingHash:"File contents differ from the saved profile",
    mappingPolicy:"Decimals use a point. Empty or whitespace-only keys are missing. Each amount needs a value and a unit.",
    mappingTypes:{text:"Text",integer:"Integer",decimal:"Number",unit:"Unit",boolean:"Yes or no",unused:"Unused"},
    mappingSeparators:{",":"Comma",";":"Semicolon","\t":"Tab"}, mappingSample:"Examples", mappingFields:"Column and type",
    mappingHint:"A saved profile includes example values from the selected files."
});
Object.assign(en, {mappingLink:"Source link"});
Object.assign(ru, {mappingLink:"Ссылка на источник"});
Object.assign(ru, {
    inspectColumns:"Проверить столбцы", mappingTitle:"Входные столбцы", mappingReady:"Столбцы проверены. Расчёт не запускался.",
    mappingBlocked:"Файлы не соответствуют профилю. Проверьте сопоставление перед расчётом.",
    mappingUnused:"Не используются в расчёте", mappingMissing:"Нет обязательных столбцов",
    mappingRemoved:"Удалённые столбцы", mappingAdded:"Новые столбцы", mappingOrder:"Изменились заголовки или порядок",
    mappingDelimiter:"Изменился разделитель", mappingHash:"Содержимое файла отличается от сохранённого профиля",
    mappingPolicy:"Дробная часть отделяется точкой. Пустые ключи и ключи из пробелов считаются пропущенными. Для каждой суммы нужны значение и единица.",
    mappingTypes:{text:"Текст",integer:"Целое число",decimal:"Число",unit:"Единица",boolean:"Да или нет",unused:"Не используется"},
    mappingSeparators:{",":"Запятая",";":"Точка с запятой","\t":"Табуляция"}, mappingSample:"Примеры", mappingFields:"Столбец и тип",
    mappingHint:"В сохранённый профиль войдут примеры значений из выбранных файлов."
});
let mapping = null;
function drawMapping() {
    const panel = byId("input-mapping"), content = byId("column-report");
    panel.hidden = !mapping;
    content.replaceChildren();
    if (!mapping) return;
    function child(parent, tag, value) {
        const item = document.createElement(tag);
        item.textContent = value;
        parent.append(item);
        return item;
    }
    child(content,"p",text("mappingPolicy"));
    mapping.schema.forEach((table,i)=>{
        const diff = mapping.changes[i];
        child(content,"h3",[table.name,table.sheet,text("mappingSeparators")[table.delimiter]].filter(Boolean).join(" · "));
        for(const [field,key] of [["required","mappingMissing"],["added","mappingAdded"],["removed","mappingRemoved"],["unused","mappingUnused"]]) {
            const columns = diff[field].filter(name => field !== "unused" || i !== 0 || !linkColumns.has(name));
            if(columns.length) child(content,"p",text(key)+" · "+columns.join(", "));
        }
        for(const [field,key] of [["headerChanged","mappingOrder"],["delimiterChanged","mappingDelimiter"],["contentChanged","mappingHash"]]) {
            if(diff[field]) child(content,"p",text(key));
        }
        const list = child(content,"ul","");
        for(const col of table.columns) {
            const link = i === 0 && col.type === "unused" && linkColumns.has(col.name);
            child(list,"li",[sourceColumnLabel(col.name), link ? text("mappingLink") : text("mappingTypes")[col.type],
                ...(link ? [] : col.examples)].join(" · "));
        }
    });
    child(content,"p",text("mappingHint"));
}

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
    const unknown = message?.tone === "error" && text(key) === key;
    const label = unknown ? text("inputError") : text(key);
    if (key === "GRAIN_CONFLICT" && rest.length) {
        const raw = rest.pop();
        try {
            const parts = JSON.parse(raw);
            if (Array.isArray(parts)) rest.push(parts.map(value => value == null ? "—" : String(value)).join(" / "));
        } catch { /* A malformed key still has its source row addresses. */ }
    }
    const issues = (message?.issues ?? []).map(code => text(code) === code ? text("reviewIssue") : text(code));
    node.textContent = key ? [label, ...(unknown ? [] : rest), ...issues].join(" · ") : "";
    node.dataset.tone = message?.tone ?? "";
    node.setAttribute("role", message?.tone === "error" ? "alert" : "status");
    showSupport(node, message, key);
}

function profileLabel() {
    const profile = report?.profile ?? restored?.profile;
    const labels = new Map([["3D-Tag-counts","tagProfile"],["3D-Tag-costs","tagCostProfile"],["PS-01","costProfile"]]);
    const label = labels.get(profile?.profileId);
    const source = profile?.sourceRef?.version;
    byId("profile-note").textContent = profile ? (label ? text(label) : profile.profileId) + " · " + profile.version +
        (source && source !== "Unspecified" && profile.profileId !== "PS-01" ? " · " + text("sourceRevision") + " " + source : "") : text("defaultProfile");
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

function displayUnit(unit) {
    return unit === "count" && report?.profile.profileId === "3D-Tag-counts" ? text("countUnit") : unit;
}

function visibleRows(rows) {
    const needle = byId("key-filter").value.trim().toLowerCase();
    const group = byId("filter").value;
    const all = group === "all";
    return all && !needle ? rows : rows.filter(row => {
        if (group === "issues" && ["unique", "allocated"].includes(row.distribution)) return false;
        if (!all && group !== "issues" && row.distribution !== group) return false;
        if (needle && !row.id.toLowerCase().includes(needle) && !String(row.distribution).toLowerCase().includes(needle)) return false;
        return true;
    });
}

function draw() {
    const rows = report?.reconciliation.contributions ?? [];
    reviewFocus.summary(rows);
    const visible = visibleRows(rows);
    const maxPage = Math.max(0, Math.ceil(visible.length / pageSize) - 1);
    if (page > maxPage) page = maxPage;
    const tbody = byId("register");
    tbody.replaceChildren();
    const currentRows = visible.slice(page * pageSize, (page + 1) * pageSize);
    if (selected != null && !currentRows.some(item => item.id === selected)) {
        selected = null;
    }
    handover.rowChanged();
    for (const row of currentRows) {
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
            reviewFocus.row(row);
            button.focus({preventScroll:true});
        };
        const key = document.createElement("span");
        key.className = "print-value";
        key.textContent = row.id;
        tr.insertCell().append(button, key);
        for (const [value, numeric] of [[row.source, true], [row.joined, true], [displayUnit(row.unit), false],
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
    const subtotal = byId("source-subtotal");
    const filtered = byId("filter").value !== "all" || byId("key-filter").value.trim() !== "";
    subtotal.hidden = !filtered || !visible.length;
    subtotal.textContent = subtotal.hidden ? "" : [
        text("sourceSubtotal"),
        ...sourceSubtotals(visible).map(({unit, value}) => value + " " + displayUnit(unit))
    ].join(" · ");
    byId("row-count").textContent = report ? text("rowsOnPage") + " " + visible.length + " / " + rows.length : "";
    byId("full-totals").textContent = report ? [
        text("fullTotals"),
        ...report.reconciliation.totals.map(total => {
            const parts = [[text("sourceCell"),total.source],[text("assignedOnce"),total.assigned],
                [text("missingCost"),total.unassigned],[text("unclearCost"),total.ambiguous]];
            return parts.filter(([,v]) => v != null).map(([k,v]) => k + " " + v + " " + displayUnit(total.id)).join(" · ");
        }),
    ].join(" · ") : "";
    const range = byId("print-range");
    range.hidden = !report;
    const first = page * pageSize;
    range.textContent = report ? [
        ...(currentRows.length ? [text("pageRange") + " " + (page + 1) + " / " + (maxPage + 1),
            text("rowsOnPage") + " " + (first + 1) + "–" + (first + currentRows.length) + " / " + visible.length] :
            [text("noMatchingRows")]),
        text(subtotal.hidden ? "totalsScope" : "subtotalScope")
    ].join(" · ") : "";
    byId("previous").disabled = page === 0;
    byId("next").disabled = (page + 1) * pageSize >= visible.length;
    const review = byId("review-assignments");
    review.hidden = !rows.some(row => !["unique", "allocated"].includes(row.distribution));
    reviewFocus.row(currentRows.find(row => row.id === selected));
}

function checkScope(result) {
    const {profile, reconciliation: {meta, totals, contributions}} = result;
    return {
        schema: "edwall.audit.scope.v1", scope: meta.scope, asOf: meta.asOf,
        profile: profile.profileId + "@" + profile.version, measure: profile.measure,
        kind: profile.profileId === "3D-Tag-counts" && totals.length && totals.every(t => t.id === "count")
            ? "tagCount" : "allocationCheck",
        totals: totals.map(({id, source}) => ({unit: id, source})),
        inputs: [profile.sourceRef, ...profile.steps.map(step => step.rightRef)].map(({path, sha256}) => ({path, sha256})),
        unchecked: ["properties", "completeness", "customerAcceptance"],
        calculationBlocked: result.calculation.approvalBlocked,
        exceedsHubIdLimit: contributions.some(row => row.id.length > 240)
    };
}

function scopeLabel(result) {
    const scope = checkScope(result);
    return [text(scope.kind), ...scope.totals.map(t => t.source + " " + (scope.kind === "tagCount" ? text("countUnit") : t.unit)),
        ...scope.inputs.map(ref => ref.path), text("outsideScope"),
        ...(scope.exceedsHubIdLimit ? [text("hubIdLimit")] : [])].join(" · ");
}

function refresh() {
    drawMapping();
    byId("check-scope").hidden = !report;
    byId("check-scope").textContent = report ? scopeLabel(report) : "";
    byId("save-scope").disabled = !report;
    byId("reconciliation-page").classList.toggle("has-results", !!report);
    for (const id of ["result-files", "comparison-panel"]) byId(id).hidden = !report;
    documentLinks.paint();
    modelInbox.paint();
    handover.paint();
    profileLabel();
    status("run-status", runMessage);
    viewDetails();
    draw();
    for (const id of ["save-profile", "save-report", "save-review", "save-details", "view"]) byId(id).disabled = !report;
    byId("save-comparison").disabled = !comparison;
    const showMeasures = Boolean(report && Object.keys(report.measures).length);
    byId("save-measures").disabled = !showMeasures;
    byId("measure-panel").hidden = !showMeasures;
    byId("measure-output").textContent = showMeasures ? JSON.stringify(report.measures, null, 2) : "";
    byId("input-order").textContent = [...byId("right").files].map(file => file.name).join(" → ");
}

function invalidate(reason) {
    reviewFocus.reset();
    handover.reset(reason);
    documentLinks.bind(null);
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
    mapping = null;
    byId("input-mapping").open = false;
    report = comparison = runMessage = viewMessage = selected = null;
    page = 0;
    byId("view").value = "";
    refresh();
}

let activeRun = null;

function setRunning(running) {
    byId("inspect-columns").disabled = byId("run").disabled = running;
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
                if (data.mapping) {
                    mapping = data.mapping;
                } else if (data.progress !== undefined) {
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
        if (restored.inputSchema !== undefined && !validateInputSchema(restored.inputSchema, restored.profile.steps.length + 1))
            throw new Error("INVALID_PROFILE");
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
        runMessage = {text: error instanceof SyntaxError ? "INVALID_PROFILE" : error.message,
            step: "openProfile", tone: "error"};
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

async function calculate(preview = false) {
    const step = preview ? "inspectColumns" : "run";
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
            runMessage = {text: "SELECT_SHEET", step, tone: "error"};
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
        const request = {inputs, restored, scope, asOf, preview};
        let result;
        try {
            result = await reconcileAsync(request);
        } catch (error) {
            if (error.message !== "BIND_MODEL" || current !== revision) throw error;
            const name = rightFiles[0].name;
            const question = document.documentElement.lang === "ru"
                ? "В старой таблице нет кода проекта. Проверьте источник. Введите название проекта для этой сверки"
                : "The legacy workbook has no project ID. Verify the source. Type the project name for this comparison";
            const answer = window.prompt(question + "\n" + name + "\n" + scope);
            if (current !== revision || answer !== scope || byId("scope").value.trim() !== scope)
                throw Error("MODEL_PROJECT");
            result = await reconcileAsync({...request, confirmedProject: scope});
        }
        if (current !== revision) return;
        if (mapping && (preview || mapping.blocked || mapping.changes.some((row,i) =>
            row.unused.some(column => i !== 0 || !linkColumns.has(column)))))
            byId("input-mapping").open = true;
        if (!result) {
            setRunning(false);
            runMessage = mapping?.blocked ? {text:"mappingBlocked", step, tone:"error"} : {text:"mappingReady", tone:"ok"};
            refresh();
            return;
        }
        documentLinks.bind(result);
        report = result;
        handover.bind(selection);
        setRunning(false);
        runMessage = {text: report.calculation.approvalBlocked ? "approvalBlocked" : "calculated",
                      tone: report.calculation.approvalBlocked ? "error" : "ok"};
        if (report.calculation.issues.length) {
            runMessage.issues = [...new Set(report.calculation.issues.map(issue => issue.code))];
        }
    } catch (error) {
        if (current !== revision) return;
        setRunning(false);
        const code = error instanceof SyntaxError ? "WORKSHEET_MISMATCH" : error.message;
        runMessage = {text: code, step, tone: "error"};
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
        invalidate(id === "scope" ? "project" : id === "asOf" ? "revision" : "document");
        if (id === "source") updateSheets(id, [restored?.inputSelection?.sourceSheet]);
        if (id === "right") updateSheets(id, restored?.inputSelection?.rightSheets);
    });
}
byId("asOf").addEventListener("change", () => {
    if (!validAuditUtc(byId("asOf").value.trim())) {
        invalidate();
        runMessage = {text: "INVALID_SCOPE_OR_DATE", step: "checkDate", tone: "error"};
        markError("asOf");
    }
});
byId("asOf").value = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
byId("profile").onchange = event => restoreProfile(event.target.files[0]);
byId("run").onclick = () => calculate();
byId("inspect-columns").onclick = () => calculate(true);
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
        runMessage = {text: "INVALID_SCOPE_OR_DATE", step: "checkDate", tone: "error"};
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
        const value = field.type === "checkbox" ? text(field.checked ? "yes" : "no") :
            field.files ? [...field.files].map(file => file.name).join(", ") :
            field.selectedOptions ? field.selectedOptions[0]?.textContent : field.value;
        output.textContent = value || "—";
    }
});

byId("save-profile").onclick = () => saveCalculation("audit-profile.json", {
    format: "audit-portable-profile-1", profile: report.profile, inputSelection: report.inputSelection,
    scope: report.reconciliation.meta.scope, asOf: report.reconciliation.meta.asOf,
    ...(mapping ? {inputSchema: mapping.schema} : {}),
    ...(restored?.calculationOptions ? {calculationOptions: restored.calculationOptions} : {}),
});
byId("save-scope").onclick = () => saveCalculation("check-scope.json", checkScope(report));
byId("save-report").onclick = () => saveCalculation("reconciliation.json", report.reconciliation);
byId("save-review").onclick = () => saveCalculation(...reviewExport(report, document.documentElement.lang));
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
function renderPortableLanguage(lang) {
    document.documentElement.lang = lang;
    document.title = text("appTitle");
    byId("lang").setAttribute("aria-label", text("languageLabel"));
    const nav = document.querySelector("main nav");
    if (nav) nav.setAttribute("aria-label", text("workspacesLabel"));
    for (const node of document.querySelectorAll("[data-msg]")) node.textContent = text(node.dataset.msg);
    appearanceLabels();
    refresh();
    drawPortableSources();
}
byId("lang").onchange = event => {
    const lang = event.target.value === "ru" ? "ru" : "en";
    writePref("auditLanguage", lang);
    updateLaunchOption("lang",lang);
    renderPortableLanguage(lang);
};
const showSupport = initializeSupport();
const reviewFocus = initializeReviewFocus();
const documentLinks = AuditLinks.reconciliation();
const handover = initializeHandover();
const incomingModel = location.hash.startsWith("#edwall-3d=");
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
renderPortableLanguage(initialLang);
initializeStandardReview();
