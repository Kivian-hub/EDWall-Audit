"use strict";

// Keep raw envelope names, server errors and receipt digests out of user-facing labels.
const exchangeText = {
    title: ["Package exchange", "Обмен пакетами"],
    route: ["Direction", "Направление"],
    in: ["Incoming", "Входящие"],
    out: ["Outgoing", "Исходящие"],
    refresh: ["Refresh journal", "Обновить журнал"],
    input: ["Package with its source files (JSON)", "Пакет с исходными файлами (JSON)"],
    preview: ["Preview", "Предпросмотр"],
    submit: ["Register package", "Зарегистрировать пакет"],
    receipts: ["Receipts", "Квитанции"],
    history: ["Recent activity", "Последние действия"],
    sample: ["Training data only.", "Только учебные данные."],
    outgoing: ["Outgoing files are for training only. Download the registered file for transfer.",
        "Исходящие файлы доступны только в учебном режиме. Для передачи скачайте зарегистрированный файл."],
    incoming: ["Review the package before registering it.", "Проверьте пакет перед регистрацией."],
    scope: ["Registration keeps the original and leaves all reviews and decisions unchanged.",
        "Регистрация сохраняет оригинал. Результаты проверки и согласования остаются прежними."],
    E02: ["Standard requirements", "Требования стандарта"],
    E10: ["Model facts", "Данные модели"],
    E11: ["Source observations", "Сведения из источников"],
    E12: ["Checked data", "Проверенные данные"],
    E13: ["Quality checks", "Проверки качества"],
    E14: ["Model links", "Связи с моделью"],
    E15: ["Model finding", "Замечание по модели"],
    E18: ["Data returned for correction", "Возврат данных на исправление"],
    revision: ["Revision", "Ревизия"],
    rows: ["Records", "Записи"],
    unsupported: ["Unsupported rules", "Неподдерживаемые правила"],
    candidates: ["Proposed links", "Предложенные связи"],
    ambiguous: ["Additional links to the same object", "Дополнительные связи с тем же объектом"],
    modelRevision: ["Model revision", "Ревизия модели"],
    withoutElement: ["Records without a model element ID", "Записи без идентификатора элемента модели"],
    limitations: ["Limitations", "Ограничения"],
    dependencies: ["Source packages", "Исходные пакеты"],
    releaseId: ["Delivery", "Выдача"],
    responsibleId: ["Assigned to", "Ответственный"],
    dueAt: ["Due date", "Срок"],
    subjectId: ["Subject", "Объект"],
    generation: ["Journal version", "Версия журнала"],
    proposed: ["One package will be added. No records will be replaced or removed.",
        "Будет добавлен один пакет. Ни одна запись не будет заменена или удалена."],
    existing: ["Already registered. You can request the original receipt again.",
        "Пакет уже зарегистрирован. Можно повторно получить прежнюю квитанцию."],
    download: ["Download original", "Скачать оригинал"],
    waiting: ["Checking…", "Идёт проверка…"],
    empty: ["No entries yet.", "Записей пока нет."],
    registered: ["Package registered.", "Пакет зарегистрирован."],
    duplicate: ["Original receipt returned. No second entry was created.",
        "Получена прежняя квитанция. Пакет не зарегистрирован повторно."],
    conflict: ["Different contents for this revision. The original is unchanged. Check the file or provide a new revision.",
        "У этой ревизии другое содержимое. Оригинал сохранён. Проверьте файл или передайте новую ревизию."],
    stale: ["The journal changed. Preview again.", "Журнал изменился. Повторите предпросмотр."],
    lost: ["No reply. Refresh the journal or retry the same package to retrieve its receipt.",
        "Нет ответа. Обновите журнал или повторите передачу того же пакета, чтобы получить квитанцию."],
    invalid: ["Check the file, direction and included sources.", "Проверьте файл, направление и исходные пакеты."],
    choose: ["Choose a package first.", "Сначала выберите пакет."],
    denied: ["Check your access, project, scope and training mode.",
        "Проверьте права доступа, проект, область и учебный режим."],
    unavailable: ["Could not load the journal. Refresh it before continuing.",
        "Не удалось загрузить журнал. Обновите его перед продолжением."],
    missing: ["A source package is missing. Check the originals and their revisions.",
        "Отсутствует исходный пакет. Проверьте оригиналы и их ревизии."],
    snapshot: ["Register the matching model facts first.", "Сначала зарегистрируйте данные соответствующей модели."],
    changed: ["The file does not match the inventory. Request a fresh copy.",
        "Файл не соответствует описи. Запросите новую копию."],
    limit: ["The package exceeds the size limit.", "Пакет превышает допустимый размер."],
};

const exchangeLabel = key => exchangeText[key][document.documentElement.lang === "ru" ? 1 : 0];
const exchangeNode = key => byId("exchange-" + key);
let exchangeUser = null, exchangeJournal = null, exchangePreview = null, exchangeMessage = "";
let exchangeBusy = false, exchangeFailed = false;

function exchangeDescription(row) {
    const labels = [exchangeLabel(row.kind), row.packageId, exchangeLabel("revision") + " " + row.revision];
    for (const key of ["generation", "rows", "unsupported", "candidates", "ambiguous", "modelRevision", "withoutElement",
                       "limitations", "dependencies", "releaseId", "responsibleId", "dueAt", "subjectId"]) {
        if (row[key] !== undefined) labels.push(exchangeLabel(key) + " " + row[key]);
    }
    if (row.at) labels.push(row.actor, new Date(row.at).toLocaleString(document.documentElement.lang));
    return labels.join(" · ");
}

function resetExchange() {
    exchangeJournal = exchangePreview = null;
    exchangeMessage = exchangeNode("file").value = "";
    exchangeBusy = exchangeFailed = false;
}

function drawExchange() {
    const panel = byId("exchange");
    if (session !== exchangeUser) {
        exchangeUser = session;
        resetExchange();
        panel.open = false;
        exchangeNode("direction").value = "inbound";
    }
    panel.hidden = !["author", "reader", "reviewer"].includes(session?.role);
    const author = session?.role === "author";
    exchangeNode("author").hidden = !author;
    for (const key of ["title", "route", "in", "out", "refresh", "input", "preview", "submit", "receipts", "history"]) {
        exchangeNode(key).textContent = exchangeLabel(key);
    }
    const direction = exchangeNode("direction").value;
    exchangeNode("help").textContent = [
        exchangeJournal?.trainingOnly && exchangeLabel("sample"),
        author && exchangeLabel(direction === "outbound" ? "outgoing" : "incoming"), exchangeLabel("scope"),
    ].filter(Boolean).join(" ");
    for (const key of ["direction", "file", "preview", "refresh"]) exchangeNode(key).disabled = exchangeBusy;
    exchangeNode("submit").disabled = exchangeBusy || !exchangePreview;
    const summary = exchangePreview?.summary;
    exchangeNode("summary").textContent = summary ? exchangeDescription(summary) + " · " +
        exchangeLabel("generation") + " " + summary.expectedGeneration + ". " +
        exchangeLabel(summary.duplicate ? "existing" : "proposed") : "";
    const result = exchangeNode("result");
    result.dataset.error = String(exchangeFailed);
    result.setAttribute("role", exchangeFailed ? "alert" : "status");
    result.textContent = exchangeBusy ? exchangeLabel("waiting") : exchangeMessage ? exchangeLabel(exchangeMessage) : "";
    for (const [key, rows] of [["list", exchangeJournal?.receipts], ["events", exchangeJournal?.events]]) {
        const list = exchangeNode(key);
        list.replaceChildren();
        if (!rows?.length && exchangeJournal) list.append(namedNode("li", exchangeLabel("empty")));
        for (const row of rows ?? []) {
            const item = namedNode("li", exchangeDescription(row));
            if (row.result) {
                item.append(" · " + exchangeLabel(row.result));
            } else if (author) {
                const download = namedNode("button", exchangeLabel("download"));
                download.type = "button";
                download.disabled = exchangeBusy;
                download.setAttribute("aria-label", exchangeLabel("download") + " · " + exchangeDescription(row));
                download.onclick = () => runExchange("download", row);
                item.append(" ", download);
            }
            list.append(item);
        }
    }
}

async function runExchange(operation, row) {
    if (!session || exchangeBusy) return;
    const user = session;
    const direction = exchangeNode("direction").value;
    const opener = document.activeElement;
    const file = exchangeNode("file").files[0];
    exchangeBusy = true;
    exchangeFailed = false;
    exchangeMessage = "";
    if (operation === "preview") exchangePreview = null;
    drawExchange();
    try {
        if (operation === "preview") {
            if (!file) throw new Error("CHOOSE_FILE");
            if (file.size > 16 * 1024 * 1024) throw new Error("INPUT_LIMIT");
            const original = JSON.parse(await file.text());
            if (session !== user) return;
            const summary = await api(direction + "/preview", original);
            if (session === user) exchangePreview = {original, summary};
        } else if (operation === "download") {
            const {kind, packageId, revision} = row;
            const original = await api(direction + "?" + new URLSearchParams({kind, packageId, revision}));
            if (session !== user) return;
            const link = document.createElement("a");
            link.href = URL.createObjectURL(new Blob([JSON.stringify(original)], {type: "application/json"}));
            link.download = exchangeLabel(kind) + " " + row.generation + ".json";
            link.click();
            setTimeout(() => URL.revokeObjectURL(link.href), 3000);
        } else {
            if (operation === "submit") {
                const {original, summary: {previewId, expectedGeneration}} = exchangePreview;
                const response = await api(direction, {...original, previewId, expectedGeneration});
                if (session !== user) return;
                exchangePreview = null;
                exchangeMessage = response.duplicate ? "duplicate" : "registered";
            }
            const journal = await api(direction);
            if (session === user) exchangeJournal = journal;
        }
    } catch (error) {
        if (session !== user) return;
        exchangeFailed = true;
        const issue = {CHOOSE_FILE: "choose", IDEMPOTENCY_CONFLICT: "conflict", STALE_REVISION: "stale",
            SNAPSHOT_REQUIRED: "snapshot", REVISION_UNAVAILABLE: "missing", DIGEST_MISMATCH: "changed",
            ACCESS_DENIED: "denied", SAMPLE_REQUIRED: "denied", SAMPLE_MISMATCH: "denied",
            INPUT_LIMIT: "limit", INVALID_BODY_SIZE: "limit"}[error.message];
        const lost = operation === "submit" && exchangePreview && error instanceof TypeError;
        exchangeMessage = issue || (lost ? "lost" : operation === "preview" || exchangePreview ? "invalid" : "unavailable");
        if (operation === "submit" && !lost) exchangePreview = null;
    } finally {
        if (session === user) {
            exchangeBusy = false;
            drawExchange();
            if (document.activeElement === document.body && opener && byId("exchange").open) {
                if (opener.isConnected && !opener.disabled) opener.focus();
                else exchangeNode("result").focus();
            }
        }
    }
}

function initExchange() {
    byId("exchange").ontoggle = event => {
        if (event.target.open && !exchangeJournal) runExchange("refresh");
    };
    exchangeNode("direction").onchange = () => { resetExchange(); runExchange("refresh"); };
    exchangeNode("file").onchange = () => {
        exchangePreview = null;
        exchangeMessage = "";
        exchangeFailed = false;
        drawExchange();
    };
    for (const key of ["refresh", "preview", "submit"]) exchangeNode(key).onclick = () => runExchange(key);
}
