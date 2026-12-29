"use strict";

let portablePreviewTemplateKey = null;
let portablePreviewDeliveryId = null;
let portablePreviewOriginalId = null;
let portablePreviewNotice = null;
let portablePreviewError = "";
let portablePreviewResult = null;

const portablePreviewWords = {
    previewReady: ["Preview ready", "Предпросмотр готов"],
    previewRefused: ["Extraction refused", "Извлечение отклонено"],
    templateRegistered: ["Template registered", "Шаблон зарегистрирован"],
    templateAlready: ["Template already registered", "Шаблон уже зарегистрирован"],
    invalidTemplateJson: ["Invalid template JSON", "Некорректный JSON шаблона"],
    invalidTemplate: ["Check the template type, version, field names and paths.",
        "Проверьте тип и версию шаблона, названия полей и пути к данным."],
    invalidSource: ["Check the original document type and the paths in the template.",
        "Проверьте вид исходного документа и пути к данным в шаблоне."],
    limitsPdf: ["Only positioned ASCII text in PDF 1.4 is read. Compare the table and page numbers with the original.",
        "Из PDF 1.4 читается только текст ASCII с координатами. Сверьте таблицу и номера страниц с оригиналом."],
    limitsWord: ["Only the main document paragraphs and one matching table are read. Headers and footnotes are excluded.",
        "Проверяются абзацы основного документа и одна подходящая таблица. Колонтитулы и сноски не учитываются."],
    limitsWorkbook: ["The two header rows identify columns on the selected sheet. Use a values-only copy.",
        "Столбцы определяются по двум строкам заголовка выбранного листа. Используйте копию со значениями без формул."],
    limitsXml: ["The namespace must match exactly. Only element text and attributes are read.",
        "Пространство имён должно совпадать точно. Извлекаются текст элементов и атрибуты."],
    limitsText: ["Use UTF-8 text and named groups. Matching stops after five seconds.",
        "Используйте текст UTF-8 и именованные группы. Поиск ограничен пятью секундами."],
    previewPdfLimit: ["Use a PDF 1.4 report with positioned ASCII text. Scans and other encodings require manual review.",
        "Нужен отчёт PDF 1.4 с текстом ASCII и координатами. Скан или другую кодировку проверьте вручную."],
    previewPatternTimeout: ["Matching took too long. Simplify the pattern or select a smaller document.",
        "Поиск занял слишком много времени. Упростите выражение или выберите документ меньшего размера."],
    previewTooLarge: ["The document or extracted table is too large. Select a smaller source.",
        "Документ или извлечённая таблица слишком велики. Выберите меньший источник."],
    previewDuplicate: ["Two records have the same key. Check the source and the template’s key fields.",
        "У двух строк совпадает ключ. Проверьте источник и поля ключа в шаблоне."],
    previewAmbiguous: ["Several headers, tables or fields match the template. Check the original before continuing.",
        "Шаблону соответствуют несколько заголовков, таблиц или полей. Проверьте оригинал перед продолжением."],
    previewFormula: ["Use a worksheet with stored values. Formulas cannot be used as evidence.",
        "Используйте лист с сохранёнными значениями. Формулы не подходят для подтверждения."],
    chooseTemplateFile: ["Choose a template JSON file.", "Выберите JSON-файл шаблона."],
    templateFileTooLarge: ["Template file exceeds 1 MiB", "Файл шаблона больше 1 МиБ"],
    previewNoTemplates: ["No templates loaded", "Шаблоны не загружены"],
    previewNoDeliveries: ["No registered source deliveries", "Зарегистрированных поставок нет"],
    previewNoOriginals: ["No originals in this delivery", "В этой поставке нет оригиналов"],
    previewSelectMissing: ["Select a template, delivery and original first.", "Сначала выберите шаблон, поставку и оригинал."],
    previewEmpty: ["Choose a template and a registered original, then preview.",
        "Выберите шаблон и зарегистрированный оригинал, затем запустите предпросмотр."],
    templateVersion: ["Template version", "Версия шаблона"],
    templateHash: ["Template SHA-256", "SHA-256 шаблона"],
    documentKind: ["Document kind", "Вид документа"],
    originalPath: ["Original path", "Путь оригинала"],
    delivery: ["Delivery", "Поставка"],
    noFields: ["No fields were extracted.", "Поля не извлечены."],
};

function portablePreviewWord(key) {
    const pair = portablePreviewWords[key] || [key, key];
    return byId("lang").value === "ru" ? pair[1] : pair[0];
}

function portablePreviewKey(item) {
    return item.id + "@" + item.version;
}

function portablePreviewReceipt() {
    const row = [...portableSources.deliveries].reverse()
        .find(item => String(item.id) === String(portablePreviewDeliveryId));
    return row ? portableSources.receipt(row) : null;
}

function portablePreviewSummary(definition, value) {
    const dt = document.createElement("dt");
    dt.textContent = definition;
    const dd = document.createElement("dd");
    dd.textContent = value;
    return [dt, dd];
}

let portablePreviewRequest = 0;

function drawPortablePreviewResult() {
    const error = byId("preview-error");
    error.hidden = !portablePreviewError;
    error.textContent = portablePreviewError ? portablePreviewWord("previewRefused") + " · " + text(portablePreviewError) : "";
    const empty = byId("preview-empty");
    const panel = byId("preview-result");
    if (!portablePreviewResult || portablePreviewError) {
        byId("preview-fields").replaceChildren();
        panel.hidden = true;
        empty.hidden = false;
        empty.textContent = portablePreviewError
            ? portablePreviewWord("previewRefused") + "."
            : portablePreviewWord("previewEmpty");
        return;
    }
    const result = portablePreviewResult;
    const template = result.template || {};
    byId("preview-version").textContent = previewReference(template, byId("lang").value);
    const summary = byId("preview-summary");
    summary.replaceChildren(
        ...portablePreviewSummary(portablePreviewWord("templateVersion"),
            previewReference(template, byId("lang").value)),
        ...portablePreviewSummary(portablePreviewWord("templateHash"), template.sha256 || ""),
        ...portablePreviewSummary(portablePreviewWord("documentKind"), result.sheet ? "XLSX · " + result.sheet : previewName(result.documentKind, byId("lang").value) || ""),
        ...portablePreviewSummary(portablePreviewWord("delivery"),
            result.deliveryId == null ? "" : String(result.deliveryId)),
        ...portablePreviewSummary(portablePreviewWord("originalPath"), result.source?.path || ""),
    );
    renderPreviewFields(result, byId("lang").value, true);
    const limitKey = result.pageCount ? "limitsPdf" : result.part ? "limitsWord" :
        result.sheet ? "limitsWorkbook" : result.namespace ? "limitsXml" : result.textLength != null ? "limitsText" : null;
    if (limitKey) byId("preview-limits").prepend(portablePreviewWord(limitKey) + " ");
    empty.hidden = true;
    panel.hidden = false;
}

function drawPortablePreview() {
    const catalog = portableTemplates.catalog();
    const templateSelect = byId("preview-template");
    if (!catalog.some(item => portablePreviewKey(item) === portablePreviewTemplateKey)) {
        portablePreviewTemplateKey = catalog.length ? portablePreviewKey(catalog[0]) : null;
    }
    templateSelect.replaceChildren();
    for (const item of catalog) {
        const option = document.createElement("option");
        option.value = portablePreviewKey(item);
        option.textContent = previewReference(item, byId("lang").value);
        option.dataset.version = item.version;
        templateSelect.append(option);
    }
    if (!catalog.length) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = portablePreviewWord("previewNoTemplates");
        templateSelect.append(option);
        templateSelect.disabled = true;
    } else {
        templateSelect.disabled = false;
        templateSelect.value = portablePreviewTemplateKey;
    }
    const chosenTemplate = catalog.find(item => portablePreviewKey(item) === portablePreviewTemplateKey);
    previewProof("preview-template-summary", chosenTemplate, byId("lang").value);

    const deliveries = [...portableSources.deliveries].reverse();
    const deliverySelect = byId("preview-delivery");
    if (!deliveries.some(row => String(row.id) === String(portablePreviewDeliveryId))) {
        portablePreviewDeliveryId = deliveries.length ? String(deliveries[0].id) : null;
        portablePreviewOriginalId = null;
    }
    deliverySelect.replaceChildren();
    for (const row of deliveries) {
        const option = document.createElement("option");
        option.value = String(row.id);
        const mode = portableDeliveryMode(row.mode);
        option.textContent = row.revision + " · " + mode + " · № " + row.id;
        option.dataset.revision = row.revision;
        deliverySelect.append(option);
    }
    if (!deliveries.length) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = portablePreviewWord("previewNoDeliveries");
        deliverySelect.append(option);
        deliverySelect.disabled = true;
    } else {
        deliverySelect.disabled = false;
        deliverySelect.value = portablePreviewDeliveryId;
    }
    const receipt = portablePreviewReceipt();
    const sources = receipt ? receipt.sources : [];
    if (!sources.some(source => source.id === portablePreviewOriginalId)) {
        portablePreviewOriginalId = sources.length ? sources[0].id : null;
    }
    const originalSelect = byId("preview-original");
    originalSelect.replaceChildren();
    for (const source of sources) {
        const option = document.createElement("option");
        option.value = source.id;
        option.textContent = source.path + " · " + source.originalRevision;
        originalSelect.append(option);
    }
    if (!sources.length) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = portablePreviewWord("previewNoOriginals");
        originalSelect.append(option);
        originalSelect.disabled = true;
    } else {
        originalSelect.disabled = false;
        originalSelect.value = portablePreviewOriginalId;
    }
    const source = sources.find(item => item.id === portablePreviewOriginalId);
    if (portablePreviewResult && (portablePreviewResult.source?.sha256 !== source?.sha256 ||
        String(portablePreviewResult.deliveryId) !== String(portablePreviewDeliveryId) ||
        portablePreviewResult.template?.sha256 !== chosenTemplate?.sha256)) {
        portablePreviewResult = null;
        portablePreviewNotice = null;
    }
    previewProof("preview-source-summary", source, byId("lang").value);
    byId("preview-run").disabled = !(chosenTemplate && receipt && source);
    status("preview-status", portablePreviewNotice);
    drawPortablePreviewResult();
}

async function previewTemplateUpload() {
    const step = "previewRegisterTemplate";
    const file = byId("preview-template-file").files[0];
    if (!file) {
        portablePreviewNotice = {text: "chooseTemplateFile", step, tone: "error"};
        drawPortablePreview();
        return;
    }
    if (file.size > templateFileLimit) {
        portablePreviewNotice = {text: "templateFileTooLarge", step, tone: "error"};
        drawPortablePreview();
        return;
    }
    try {
        let template;
        try { template = sourceJson(decoder.decode(await file.arrayBuffer())); }
        catch (error) {
            if (file !== byId("preview-template-file").files[0]) return;
            portablePreviewNotice = {text: "invalidTemplateJson", step, tone: "error"};
            drawPortablePreview();
            return;
        }
        if (file !== byId("preview-template-file").files[0]) return;
        const receipt = await portableTemplates.register(template, "portable");
        if (file !== byId("preview-template-file").files[0]) return;
        portablePreviewRequest++;
        portablePreviewTemplateKey = portablePreviewKey(template);
        portablePreviewResult = null;
        portablePreviewError = "";
        portablePreviewNotice = {text: receipt.created ? "templateRegistered" : "templateAlready", tone: "ok"};
    } catch (error) {
        if (file !== byId("preview-template-file").files[0]) return;
        portablePreviewNotice = {text: "invalidTemplate", step, tone: "error"};
    }
    drawPortablePreview();
}

async function runPortablePreview() {
    const request = ++portablePreviewRequest;
    const item = portableTemplates.catalog().find(entry => portablePreviewKey(entry) === portablePreviewTemplateKey);
    const receipt = portablePreviewReceipt();
    const source = receipt ? receipt.sources.find(entry => entry.id === portablePreviewOriginalId) : null;
    if (!item || !receipt || !source) {
        portablePreviewNotice = {text: "previewSelectMissing", step: "previewRun", tone: "error"};
        drawPortablePreview();
        return;
    }
    portablePreviewResult = null;
    portablePreviewError = "";
    drawPortablePreviewResult();
    try {
        const bytes = portableSources.originals.get(source.sha256);
        if (!bytes) templateFail("ORIGINAL_NOT_FOUND", source.id, "original bytes are not loaded");
        if (bytes.length > templateDocumentLimit) templateFail("DOCUMENT_TOO_LARGE", "", "document exceeds the 32 MiB limit");
        const stored = portableTemplates.get(item.id, item.version).template;
        const result = await extractNativeTemplate(bytes, stored, source.path);
        if (request !== portablePreviewRequest) return;
        result.source = source;
        result.deliveryId = receipt.id;
        portablePreviewResult = result;
        portablePreviewNotice = {text: "previewReady", tone: "ok"};
    } catch (error) {
        if (request !== portablePreviewRequest) return;
        const code = String(error.message).split(" ")[0];
        const reasons = {
            UNSUPPORTED_PDF: "previewPdfLimit", PATTERN_TIMEOUT: "previewPatternTimeout",
            DOCUMENT_TOO_LARGE: "previewTooLarge", DUPLICATE_KEY: "previewDuplicate", FORMULA_CELL: "previewFormula",
            AMBIGUOUS_HEADER: "previewAmbiguous", AMBIGUOUS_FIELD: "previewAmbiguous", AMBIGUOUS_TABLE: "previewAmbiguous",
        };
        portablePreviewError = Object.hasOwn(reasons, code) ? reasons[code] : "invalidSource";
        portablePreviewNotice = {text: portablePreviewError, step: "previewRun", tone: "error"};
    }
    drawPortablePreview();
}

function initializePortableTemplates() {
    for (const key of ["previewPdfLimit", "previewPatternTimeout", "previewTooLarge", "previewDuplicate",
        "previewAmbiguous", "previewFormula", "previewReady", "templateRegistered", "templateAlready", "invalidSource",
        "invalidTemplateJson", "invalidTemplate", "chooseTemplateFile", "templateFileTooLarge", "previewSelectMissing"]) {
        [en[key], ru[key]] = portablePreviewWords[key];
    }
    byId("preview-template-file").onchange = () => {
        if (portablePreviewNotice?.step !== "previewRegisterTemplate") return;
        portablePreviewNotice = null;
        drawPortablePreview();
    };
    byId("preview-template").onchange = event => {
        portablePreviewTemplateKey = event.target.value;
        portablePreviewRequest++;
        portablePreviewResult = null; portablePreviewError = ""; portablePreviewNotice = null;
        drawPortablePreview();
    };
    byId("preview-delivery").onchange = event => {
        portablePreviewDeliveryId = event.target.value;
        portablePreviewOriginalId = null;
        portablePreviewRequest++;
        portablePreviewResult = null; portablePreviewError = ""; portablePreviewNotice = null;
        drawPortablePreview();
    };
    byId("preview-original").onchange = event => {
        portablePreviewOriginalId = event.target.value;
        portablePreviewRequest++;
        portablePreviewResult = null; portablePreviewError = ""; portablePreviewNotice = null;
        drawPortablePreview();
    };
    byId("preview-template-refresh").onclick = drawPortablePreview;
    byId("preview-refresh-sources").onclick = drawPortablePreview;
    byId("preview-template-upload").onclick = previewTemplateUpload;
    byId("preview-run").onclick = runPortablePreview;
    drawPortablePreview();
}
