"use strict";

const byId = id => document.getElementById(id);
const ru = {
    Jobs: "Задания", "Audit pages": "Страницы аудита", Language: "Язык",
    "EDWall · Audit Server": "EDWall · Сервер аудита",
    "Sign out": "Выйти", "Reconciliation jobs": "Задания сверки", "Sign in": "Войти",
    "Skip to main content": "Перейти к содержимому",
    Account: "Учётная запись", Password: "Пароль", "New job": "Новое задание",
    Profile: "Профиль", "Job inputs": "Входные данные задания",
    "Profile JSON": "Профиль JSON", "Expected profile revision": "Ожидаемая ревизия профиля",
    "Profile ID": "Идентификатор профиля", "Profile revision": "Ревизия профиля", "Source table": "Исходная таблица",
    "Assignment tables in profile order": "Таблицы назначений в порядке профиля",
    "Detail view (optional)": "Витрина (необязательно)", "As of (UTC)": "Дата и время (UTC)",
    "ISO-8601 UTC format, e.g. 2026-12-26T06:00:00Z": "Формат ISO-8601 UTC, например 2026-12-26T06:00:00Z",
    "Register profile": "Зарегистрировать профиль", "Queue job": "Поставить в очередь", "Job register": "Реестр заданий",
    Refresh: "Обновить", "Profile and revision": "Профиль и ревизия", Author: "Автор", State: "Статус",
    "Job details": "Задание", "Select a job from the register to view details.": "Выберите задание из реестра для просмотра деталей.",
    Start: "Запустить", Cancel: "Отменить", "Report review": "Рецензия отчёта",
    Decision: "Решение", Verified: "Проверено", "Changes requested": "Запрошены исправления", Reason: "Обоснование",
    "Save review": "Сохранить рецензию", History: "История", queued: "В очереди", running: "Выполняется",
    "Recover interrupted job": "Вернуть прерванное задание", recovered: "Возвращено в очередь",
    WORKER_ACTIVE: "Расчёт ещё выполняется",
    cancelled: "Отменено", completed: "Завершено", failed: "Ошибка", "Approval blocked": "Согласование заблокировано",
    author: "Автор", reviewer: "Рецензент", reader: "Читатель", review: "Рецензия",
    verified: "Проверено", changes_requested: "Запрошены исправления", process_started: "Расчёт запущен",
    process_stopped: "Расчёт остановлен", ACCESS_DENIED: "Доступ запрещён", INVALID_LOGIN: "Неверные учётные данные",
    SIGN_IN_REQUIRED: "Требуется вход", "Profile registered": "Профиль зарегистрирован",
    "Review saved": "Рецензия сохранена", "Job queued": "Задание в очереди",
    "Select a local file": "Выберите локальный файл", "No jobs": "Заданий нет", "No history yet.": "Событий пока нет.",
    operator: "Оператор", "Source deliveries": "Поставки источников", "Register a delivery": "Регистрация поставки",
    "Approved adapter": "Разрешённый адаптер", "Delivery descriptor": "Опись поставки",
    "Register delivery": "Зарегистрировать поставку", "Delivery register": "Реестр поставок",
    Revision: "Ревизия", Supplier: "Поставщик", Mode: "Режим", Discipline: "Дисциплина", Stage: "Стадия",
    "Delivery evidence": "Доказательства поставки", "Original descriptor": "Оригинал описи",
    "Source cell": "Ячейка источника", "Source ID": "Источник", Row: "Строка", Column: "Столбец",
    "Worksheet (optional)": "Лист (необязательно)", "Read evidence": "Прочитать доказательство",
    "Delivery registered": "Поставка зарегистрирована", "Delivery repeated": "Повтор поставки",
    "Full delivery": "Полная поставка", Changes: "Изменения", Folder: "Папка", "SQLite database": "База данных SQLite",
    "No deliveries": "Поставок нет", "Select an adapter": "Выберите адаптер",
    "Previous": "Предшественник", "Full basis": "Полная основа", "Chain head": "Последняя ревизия",
    "Extraction preview": "Предпросмотр извлечения",
    "Review and export agreed data": "Согласование и выгрузка данных",
    "Search jobs and report keys": "Поиск заданий и ключей отчёта", Search: "Найти",
    "Search results": "Результаты поиска", "No matches": "Ничего не найдено",
    "Undo cancel": "Вернуть в очередь", cancel_undone: "Отмена отменена",
    "Open job": "Открыть задание", "Open delivery": "Открыть поставку", Delivery: "Поставка", unique: "Однозначно",
    allocated: "Распределено", ambiguous: "Неоднозначно", unassigned: "Без назначения",
    "Loading...": "Загрузка...", "Confirm action": "Подтвердите действие", Confirm: "Подтвердить",
    "Keep editing": "Продолжить редактирование",
    "Cancel this job? You can undo cancellation only while the job state allows it.": "Отменить это задание? Вернуть его можно, пока состояние задания позволяет отмену.",
};
const jobText = {
    en: {
        worker_stopped: "The worker stopped before saving a result. The author can return this job to the queue.",
        access_changed: "Calculation stopped because the author’s access changed. Restore access before retrying.",
        cancelled: "Cancelled by the author. No result was saved.",
        queued: "Queued", running: "Running", completed: "Completed", failed: "Failed",
        cancelledEvent: "Cancelled", recovered: "Returned to queue", cancel_undone: "Cancellation undone",
        process_started: "Calculation started", process_stopped: "Calculation stopped",
        review: "Review", verified: "Verified", changes_requested: "Changes requested",
        VIEW_MISMATCH: "Differences found", MATCH: "Matches", "report.json": "Report (JSON)",
        "reconciliation.json": "Reconciliation for exchange (JSON)", "detail.csv": "Details for exchange (CSV)",
        failedHint: "No report was saved. Check the selected files and profile before creating a new job.",
        processFailure: "Check the job history."
    },
    ru: {
        worker_stopped: "Расчёт прерван до сохранения результата. Автор может вернуть задание в очередь.",
        access_changed: "Расчёт остановлен из-за изменения прав автора. Перед повтором восстановите доступ.",
        cancelled: "Автор отменил расчёт. Результат не сохранён.",
        cancelledEvent: "Отменено", VIEW_MISMATCH: "Найдены расхождения", MATCH: "Совпадает",
        "report.json": "Отчёт (JSON)", "reconciliation.json": "Сверка для обмена (JSON)", "detail.csv": "Детали для обмена (CSV)",
        failedHint: "Отчёт не сохранён. Проверьте файлы и профиль перед созданием нового задания.",
        processFailure: "Проверьте историю задания."
    },
};
const jobLabelText = key => {
    if (!key) return "";
    const lang = byId("language").value;
    return jobText[lang]?.[key] ?? ru[key] ?? jobText[lang].processFailure;
};
const errorDescriptions = {
    en: {
        SUBMISSION_UNCONFIRMED: "The response was lost. Check the queue or retry here with the same files and time.",
        PROFILE_UNCONFIRMED: "No confirmation received. Retry with the same profile and revision.",
        DELIVERY_UNCONFIRMED: "No confirmation received. Refresh the sources and check the delivery before retrying.",
        JOB_UNCONFIRMED: "No confirmation received. Refresh the job and check its history before retrying.",
        WORKER_ACTIVE: "Calculation is still stopping. Refresh the job and try again.",
        STALE_JOB: "The job changed. Check its current state before trying again.",
        IDEMPOTENCY_CONFLICT: "The previous request contained different inputs. Check the queue before starting again.",
        JOB_NOT_QUEUED: "This job has already left the queue. Refresh its details.",
        WORK_QUEUE_FULL: "The queue is full. Wait for another job to finish.",
        INVALID_BODY_SIZE: "File or request exceeds the size limit",
        INCOMPLETE_UPLOAD: "The transfer stopped before completion. Nothing was applied. Send the request again.",
        CELL_NOT_FOUND: "Check the worksheet, row and column against the original table.",
        STALE_JOB_REVISION: "This job was updated elsewhere; refresh and try again",
        E16_INVALID_ENVELOPE: "Check the requirements and observation files.",
        E16_INVALID_REVIEW: "Check the selection and the reason for the decision.",
        EPC_FILES: "Check the project inventory and the selected files. Choose missing or changed originals again.",
        ACCESS_DENIED: "You do not have permission for this action",
        LOGIN_PAUSED: "Too many sign-in attempts. Try again in a minute.",
        INVALID_LOGIN: "Invalid account name or password",
        SIGN_IN_REQUIRED: "Sign in to continue",
        MODEL_PROJECT: "Select the same project as the 3D model. Check the project on every row.",
        REQUEST_FAILED: "Server request failed",
    },
    ru: {
        SUBMISSION_UNCONFIRMED: "Ответ не получен. Проверьте очередь или повторите здесь с теми же файлами и временем.",
        PROFILE_UNCONFIRMED: "Подтверждение не получено. Повторите с тем же профилем и редакцией.",
        DELIVERY_UNCONFIRMED: "Подтверждение не получено. Обновите источники и проверьте поставку перед повтором.",
        JOB_UNCONFIRMED: "Подтверждение не получено. Обновите задание и проверьте его историю перед повтором.",
        WORKER_ACTIVE: "Расчёт ещё останавливается. Обновите задание и повторите действие.",
        STALE_JOB: "Задание изменилось. Перед повтором проверьте его состояние.",
        IDEMPOTENCY_CONFLICT: "Предыдущий запрос содержал другие данные. Проверьте очередь перед повторным запуском.",
        JOB_NOT_QUEUED: "Задание уже вышло из очереди. Обновите его состояние.",
        WORK_QUEUE_FULL: "Очередь заполнена. Дождитесь завершения другого задания.",
        INVALID_BODY_SIZE: "Файл или запрос превышает допустимый размер",
        INCOMPLETE_UPLOAD: "Передача прервалась. Изменения не применены. Повторите отправку.",
        CELL_NOT_FOUND: "Сверьте лист, строку и столбец с исходной таблицей.",
        STALE_JOB_REVISION: "Задание уже обновлено в другом окне; обновите страницу",
        E16_INVALID_ENVELOPE: "Некорректная структура требований или наблюдений",
        E16_INVALID_REVIEW: "Проверьте данные согласования.",
        EPC_FILES: "Сверьте опись проекта и файлы. Выберите недостающие или изменённые оригиналы заново.",
        ACCESS_DENIED: "Недостаточно прав для этого действия",
        LOGIN_PAUSED: "Слишком много попыток входа. Повторите через минуту.",
        INVALID_LOGIN: "Неверное имя учётной записи или пароль",
        SIGN_IN_REQUIRED: "Войдите в систему для продолжения",
        MODEL_PROJECT: "Выберите проект модели 3D. Проверьте, что во всех строках указан один и тот же проект.",
        REQUEST_FAILED: "Ошибка запроса к серверу",
    },
};
const label = value => (byId("language").value === "ru" ? ru[value] ?? value : value) ?? "";
function formatError(code) {
    const lang = byId("language").value === "ru" ? "ru" : "en";
    const desc = errorDescriptions[lang][code];
    return desc ?? (label(code) !== code ? label(code) : errorDescriptions[lang].REQUEST_FAILED);
}
function bytesToBase64(bytes) {
    if (typeof bytes.toBase64 === "function") return bytes.toBase64();
    let binary = "";
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
        binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
    }
    return btoa(binary);
}
let session = null, selected = null, activeJob = null, activeReport = null, jobs = [];
const notifySessionChange = guardAuditSession(() => session);
let generation = 0, lastNotice = "", lastNoticeIsError = false, lastNoticeRawError = false, tab = "jobs";
let searchHits = null, reviewAttempt = null, isLoading = false;

function readPref(key) {
    try { return localStorage.getItem(key); } catch { return null; }
}
function writePref(key, value) {
    try { localStorage.setItem(key, value); } catch {}
}
function applyLanguage() {
    const lang = byId("language").value === "ru" ? "ru" : "en";
    document.documentElement.lang = lang;
    document.title = label("EDWall · Audit Server");
    for (const node of document.querySelectorAll("[data-i]")) node.textContent = label(node.dataset.i);
    for (const node of document.querySelectorAll("[data-i-aria]")) node.setAttribute("aria-label", label(node.dataset.iAria));
    appearanceLabels();
    notice(lastNotice, lastNoticeIsError, lastNoticeRawError);
    draw();
}

function notice(value, error = false, rawError = false) {
    lastNotice = value;
    lastNoticeIsError = error;
    lastNoticeRawError = rawError;
    const node = byId("notice");
    node.textContent = value ? (rawError ? formatError(value) : label(value)) : "";
    node.dataset.error = String(error);
    node.setAttribute("role", error ? "alert" : "status");
}

function confirmAction(message) {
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

function reset() {
    clearAssigned();
    generation++;
    session = selected = activeJob = activeReport = null;
    jobs = [];
    tab = "jobs";
    searchHits = reviewAttempt = queueAttempt = null;
    resetSources();
    resetIssues();
    for (const id of ["profile", "source", "right", "compare", "profile-id", "revision", "reason", "name", "search"]) {
        byId(id).value = "";
    }
    byId("decision").value = "verified";
    byId("expected").value = "0";
    draw();
}

const initialSession = new AbortController();
async function api(path, body, initial = false) {
    function noReply() {
        const code = path === "profiles" ? "PROFILE_UNCONFIRMED" : path === "sources" ? "DELIVERY_UNCONFIRMED"
            : path.startsWith("jobs/") ? "JOB_UNCONFIRMED" : "REQUEST_FAILED";
        throw new TypeError(body === undefined ? "REQUEST_FAILED" : code);
    }
    const response = await auditRequest("/api/" + path, initial ? {signal: initialSession.signal} : body === undefined ? {} : {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
    }).catch(noReply);
    const data = response.ok ? await response.json().catch(noReply) : await response.json().catch(() => ({}));
    if (!response.ok) {
        // A signed-out startup is normal. Keep any login already being typed.
        if (!initial && (response.status === 401 || response.status === 403 && path === "me")) reset();
        throw new Error(data.error || "REQUEST_FAILED");
    }
    return data;
}

function namedNode(tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
}

function selectJob(jobId) {
    notice("");
    generation++;
    selected = jobId;
    activeJob = activeReport = null;
    if (tab === "sources") tab = "jobs";
    byId("reason").value = "";
    byId("decision").value = "verified";
    reviewAttempt = null;
    draw();
    return refresh();
}

function selectDelivery(id) {
    notice("");
    generation++;
    deliveryId = id;
    intake = chain = cellEvidence = null;
    tab = "sources";
    draw();
    return refreshSources();
}

function jobLabel(job) {
    const isRu = byId("language").value === "ru";
    const profile = job.profile_id === "PS-01" ? (isRu ? "Распределение затрат" : "Cost allocation")
        : job.profile_id === "3D-Tag-counts" ? (isRu ? "Подсчёт тегов" : "Tag counts") : job.profile_id;
    return profile + (isRu ? " · Ревизия " : " · Revision ") + job.profile_revision +
        (isRu ? " · Задание " : " · Job ") + job.id.slice(0, 8);
}

function jobState(job) {
    if (job.interruption === "worker_stopped" ||
        (job.id === activeJob?.id && activeJob.interruption === "worker_stopped" && job.state === "running")) {
        return byId("language").value === "ru" ? "Прервано" : "Interrupted";
    }
    return jobLabelText(job.state === "cancelled" ? "cancelledEvent" : job.state);
}

function drawSearch() {
    const list = byId("search-results"), status = byId("search-status");
    list.replaceChildren();
    if (!searchHits) { status.textContent = ""; return; }
    const count = searchHits.jobs.length + searchHits.contributions.length + searchHits.sources.length;
    status.textContent = count ? label("Search results") + ": " + count : label("No matches");
    for (const job of searchHits.jobs) {
        const item = document.createElement("li"), button = namedNode("button",
            label("Open job") + ": " + jobLabel(job) + " · " + jobState(job));
        button.type = "button";
        button.dataset.searchJob = job.id;
        button.onclick = action(() => selectJob(job.id));
        item.append(button); list.append(item);
    }
    for (const hit of searchHits.contributions) {
        const item = document.createElement("li"), button = namedNode("button",
            label("Open job") + ": " + hit.id + " · " + label(hit.distribution) + " · " +
            hit.source + " → " + hit.joined + " " + (hit.unit ?? ""));
        button.type = "button";
        button.dataset.searchContribution = hit.id;
        button.onclick = action(() => selectJob(hit.jobId));
        item.append(button); list.append(item);
    }
    for (const delivery of searchHits.sources) {
        const item = document.createElement("li"), button = namedNode("button",
            label("Open delivery") + ": " + delivery.id + " · " +
            [delivery.supplier, delivery.discipline, delivery.stage, deliveryMode(delivery.mode)].filter(Boolean).join(" · "));
        button.type = "button";
        button.dataset.searchDelivery = delivery.id;
        button.onclick = action(() => selectDelivery(delivery.id));
        item.append(button); list.append(item);
    }
}

function draw() {
    if (drawAssigned()) return;
    const supplier = session?.role === "supplier";
    document.getElementById("agreed-link").hidden = supplier || session?.role === "operator";
    byId("preview-link").hidden = supplier;
    byId("search-panel").hidden = supplier;
    drawIssues();
    drawExchange();
    byId("page-title").textContent = label(supplier ? "Issue register" : tab === "sources" ? "Source deliveries" : "Reconciliation jobs");
    byId("login").hidden = Boolean(session);
    byId("logout").hidden = byId("workspace").hidden = !session;
    byId("project-selection")?.remove();
    if(session){
        const panel=document.createElement("div");
        panel.id="project-selection";
        byId("workspace").prepend(panel);
        EDWallLinks.projectPicker(panel,session.project,session.connection,document.documentElement.lang==="ru");
    }
    byId("submission").hidden = session?.role !== "author";
    byId("section-tabs").hidden = session?.role !== "reader";
    byId("sources-section").hidden = !session || tab !== "sources";
    byId("jobs-section").hidden = supplier || tab !== "jobs";
    byId("sources-tab").setAttribute("aria-pressed", String(tab === "sources"));
    byId("jobs-tab").setAttribute("aria-pressed", String(tab === "jobs"));
    drawSources();
    byId("identity").textContent = session ? auditIdentity(session, label(session.role)) : "";
    const rows = byId("jobs");
    rows.replaceChildren();
    for (const job of jobs) {
        const row = rows.insertRow();
        const button = namedNode("button", jobLabel(job));
        button.title = job.id;
        button.type = "button";
        button.dataset.job = job.id;
        button.setAttribute("aria-pressed", String(selected === job.id));
        button.onclick = action(() => selectJob(job.id));
        row.insertCell().append(button);
        row.insertCell().textContent = job.actor;
        row.insertCell().textContent = jobState(job);
    }
    if (!jobs.length) {
        const empty = rows.insertRow().insertCell();
        empty.colSpan = 3;
        empty.className = "empty-state";
        empty.textContent = label(isLoading ? "Loading..." : "No jobs");
    }
    const job = activeJob;
    byId("job-empty").hidden = Boolean(job || isLoading && selected);
    byId("job-empty").textContent = label("Select a job from the register to view details.");
    byId("job-state").textContent = job ? jobLabel(job) + " · " + jobState(job) : (isLoading && selected ? label("Loading...") : "");
    const own = job && session?.role === "author" && job.actor === session.name;
    byId("start").hidden = !own || job.state !== "queued";
    byId("cancel").hidden = !own || !["queued", "running"].includes(job.state);
    const interruption = job?.interruption ?? (job?.state === "failed" ? "failedHint" : "");
    byId("job-interruption").textContent = jobLabelText(interruption);
    byId("job-interruption").hidden = !interruption;
    byId("recover").hidden = !own || interruption !== "worker_stopped";
    const lastCancelled = [...(job?.events ?? [])].reverse().find(event => event.kind === "cancelled");
    byId("uncancel").hidden = !(own && job.state === "cancelled" && lastCancelled
        && ["queued", "running"].includes(lastCancelled.detail?.fromState));
    byId("review").hidden = !job || job.state !== "completed" || session?.role !== "reviewer";
    byId("totals").textContent = (activeReport?.reconciliation.totals ?? [])
        .map(row => row.source + " → " + row.joined + " " + row.id).join(" · ");
    const comparison = activeReport?.comparison;
    byId("comparison").textContent = [
        comparison && jobLabelText(comparison.status) + " · " + (comparison.differenceCount ?? "—"),
        activeReport?.calculation.approvalBlocked && label("Approval blocked"),
    ].filter(Boolean).join(" · ");
    const downloads = byId("downloads");
    downloads.replaceChildren();
    if (activeReport) {
        const lang = byId("language").value;
        const button = namedNode("button", lang === "ru" ? "Сверка строк (CSV)" : "Row reconciliation (CSV)");
        button.type = "button";
        button.onclick = action(async () => {
            const current = generation;
            const report = await api("jobs/" + job.id + "/report.json");
            if (generation !== current || selected !== job.id) return;
            const [name, raw, type] = reviewExport(report, lang);
            const link = document.createElement("a");
            link.href = URL.createObjectURL(new Blob([raw], {type}));
            link.download = name;
            link.click();
            setTimeout(() => URL.revokeObjectURL(link.href), 3000);
        });
        downloads.append(button);
    }
    for (const artifact of job?.artifacts ?? []) {
        if (!["report.json", "reconciliation.json", "detail.csv"].includes(artifact.name)) continue;
        const link = namedNode("a", jobLabelText(artifact.name));
        link.href = "/api/jobs/" + job.id + "/" + artifact.name;
        link.onclick = action(()=>auditDownload(link));
        downloads.append(link);
    }
    const events = job?.events ?? [];
    if (events.length) {
        byId("events").replaceChildren(...events.map(event => namedNode("li",
            [jobLabelText(event.kind === "cancelled" ? "cancelledEvent" : event.kind), event.actor, jobLabelText(event.detail.decision), event.detail.reason].filter(Boolean).join(" · "))));
    } else {
        const empty = namedNode("li", label("No history yet."));
        empty.className = "empty-state";
        byId("events").replaceChildren(empty);
    }
    drawSearch();
}

async function refresh() {
    if (isAssigned()) return refreshAssigned();
    if (session?.role === "supplier") {
        draw();
        byId("issue-panel").open = true;
        return;
    }
    if (tab === "sources") return refreshSources();
    const current = generation;
    isLoading = true;
    draw();
    try {
        const list = await api("jobs");
        if (current !== generation) return;
        const id = selected;
        const job = id ? await api("jobs/" + id) : null;
        const report = job?.state === "completed" ? await api("jobs/" + id + "/report.json") : null;
        if (current !== generation) return;
        if (job && activeJob?.id === job.id && activeJob.revision > job.revision) return;
        jobs = list;
        activeJob = job;
        activeReport = report;
    } finally {
        if (current === generation) {
            isLoading = false;
            draw();
        }
    }
}

function action(fn) {
    return async event => {
        event?.preventDefault();
        const control = event?.submitter ?? (event?.currentTarget instanceof HTMLButtonElement ? event.currentTarget : null);
        if (control) control.disabled = true;
        try {
            await fn();
        } catch (error) {
            byId("password").value = "";
            if (error.status === 401) reset();
            notice(error.message, true, true);
        } finally {
            if (control) {
                control.disabled = false;
                // The opener was disabled when the dialog closed. Until the next
                // paint the browser may still report its hidden button as focused.
                const active = document.activeElement;
                if (control.isConnected && (active === document.body || active?.closest("dialog:not([open])"))) {
                    control.focus();
                }
            }
        }
    };
}

async function localFile(file) {
    if (!file) throw new Error("Select a local file");
    if (file.size > 11 * 1024 * 1024) throw new Error("INVALID_BODY_SIZE");
    const bytes = new Uint8Array(await file.arrayBuffer());
    return {name: file.name, data: bytesToBase64(bytes)};
}

byId("as-of").value = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
byId("login").onsubmit = action(async () => {
    initialSession.abort();
    await api("login", {name: byId("name").value.trim(), password: byId("password").value});
    byId("password").value = "";
    notifySessionChange();
    session = await api("me");
    tab = session.role === "operator" ? "sources" : "jobs";
    notice("");
    await refresh();
});
byId("logout").onclick = action(async () => {
    await api("logout", {});
    notifySessionChange();
    reset();
    notice("");
});
byId("register").onclick = action(async () => {
    const file = byId("profile").files[0];
    if (!file) throw new Error("Select a local file");
    if (file.size > 1048576) throw new Error("INVALID_BODY_SIZE");
    const data = await api("profiles", {
        profile: JSON.parse((await file.text()).replace(/^\uFEFF/, "")), expected: Number(byId("expected").value),
    });
    byId("profile-id").value = data.id;
    byId("revision").value = data.revision;
    byId("expected").value = data.revision;
    notice("Profile registered");
});
let queueAttempt = null;
byId("enqueue").onclick = action(async () => {
    const compare = byId("compare").files[0];
    const body = {
        profileId: byId("profile-id").value.trim(), revision: Number(byId("revision").value),
        asOf: byId("as-of").value, source: await localFile(byId("source").files[0]),
        right: await Promise.all([...byId("right").files].map(localFile)),
        compare: compare ? await localFile(compare) : null,
    };
    // Replay the exact same submission if the response was lost. Keep only its digest.
    const fingerprint = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify(body)))).join(".");
    if (queueAttempt?.fingerprint !== fingerprint) queueAttempt = {fingerprint, key: crypto.randomUUID()};
    let data;
    try {
        data = await api("jobs", {...body, idempotencyKey: queueAttempt.key});
    } catch (error) {
        if (error instanceof TypeError) throw new Error("SUBMISSION_UNCONFIRMED");
        throw error;
    }
    if (!data?.id) throw new Error("SUBMISSION_UNCONFIRMED");
    queueAttempt = null;
    generation++;
    selected = data.id;
    activeJob = activeReport = null;
    notice("Job queued");
    draw();
    await refresh();
});
byId("refresh").onclick = action(refresh);
for (const name of ["jobs", "sources"]) {
    byId(name + "-tab").onclick = action(async () => {
        generation++;
        tab = name;
        draw();
        await refresh();
    });
}
for (const id of ["start", "cancel", "recover"]) {
    byId(id).onclick = action(async () => {
        if (id === "cancel" && !(await confirmAction(label("Cancel this job? You can undo cancellation only while the job state allows it.")))) {
            return;
        }
        await api("jobs/" + selected + "/" + id, id === "start" ? {} : {expected: activeJob.revision});
        notice("");
        await refresh();
    });
}
byId("uncancel").onclick = action(async () => {
    for (let attempt = 0; attempt < 100; attempt++) {
        try {
            await api("jobs/" + selected + "/uncancel", {expected: activeJob.revision});
            notice("");
            break;
        } catch (error) {
            if (error.message !== "WORKER_ACTIVE" || attempt === 99) throw error;
            await new Promise(resolve => setTimeout(resolve, 100));
            await refresh();
            if (activeJob?.state !== "cancelled") return;
        }
    }
    await refresh();
});
byId("review").onsubmit = action(async () => {
    const intent = {expected: activeJob.revision, reportSha: activeJob.report_sha,
        decision: byId("decision").value, reason: byId("reason").value};
    const intentKey = JSON.stringify(intent);
    if (!reviewAttempt || reviewAttempt.jobId !== selected || reviewAttempt.intentKey !== intentKey) {
        reviewAttempt = {jobId: selected, intentKey, key: crypto.randomUUID()};
    }
    await api("jobs/" + selected + "/review", {...intent, idempotencyKey: reviewAttempt.key});
    reviewAttempt = null;
    byId("reason").value = "";
    notice("Review saved");
    await refresh();
});
byId("search-form").onsubmit = action(async () => {
    searchHits = await api("search?q=" + encodeURIComponent(byId("search").value.trim()));
    drawSearch();
});
byId("language").onchange = () => {
    const lang = byId("language").value === "ru" ? "ru" : "en";
    writePref("auditLanguage", lang);
    updateLaunchOption("lang",lang);
    applyLanguage();
};
async function awaitSession() {
    try {
        const account = await api("me", undefined, true);
        if (initialSession.signal.aborted) return;
        session = account;
        tab = session.role === "operator" ? "sources" : "jobs";
        await refresh();
    } catch (error) {
        if (!initialSession.signal.aborted && error.message !== "SIGN_IN_REQUIRED") notice(error.message, true, true);
    }
}
initSources();
initIssues();
initExchange();
const deepLink = new URLSearchParams(location.search);
bindAppearance();
const linkedLang = deepLink.get("lang");
const savedLang = readPref("auditLanguage");
byId("language").value = (linkedLang === "en" || linkedLang === "ru")
    ? linkedLang
    : (savedLang === "ru" ? "ru" : "en");
applyLanguage();
byId("workspace-loading").hidden = true;
byId("login").removeAttribute("inert");
awaitSession();
setInterval(() => {
    if (document.hidden) return;
    if (session && tab === "jobs" && selected && ["queued", "running"].includes(activeJob?.state)) {
        refresh().catch(error => notice(error.message, true, true));
    }
}, 1000);
