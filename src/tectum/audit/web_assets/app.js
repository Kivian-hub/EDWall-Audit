"use strict";

const byId = id => document.getElementById(id);
const ru = {
    Theme: "Тема", "Sign out": "Выйти", "Reconciliation jobs": "Задания сверки", "Sign in": "Войти",
    "Skip to main content": "Перейти к содержимому",
    Account: "Учётная запись", Password: "Пароль", "New job": "Новое задание",
    "Profile JSON": "Профиль JSON", "Expected profile revision": "Ожидаемая ревизия профиля",
    "Profile ID": "Идентификатор профиля", "Profile revision": "Ревизия профиля", "Source table": "Исходная таблица",
    "Assignment tables in profile order": "Таблицы назначений в порядке профиля",
    "Detail view (optional)": "Витрина (необязательно)", "As of (UTC)": "Дата и время (UTC)",
    "Register profile": "Зарегистрировать профиль", "Queue job": "Поставить в очередь", "Job register": "Реестр заданий",
    Refresh: "Обновить", "Profile and revision": "Профиль и ревизия", Author: "Автор", State: "Состояние",
    "Job details": "Задание", Start: "Запустить", Cancel: "Отменить", "Report review": "Рецензия отчёта",
    Decision: "Решение", Verified: "Проверено", "Changes requested": "Запрошены исправления", Reason: "Основание",
    "Save review": "Сохранить рецензию", History: "История", queued: "В очереди", running: "Выполняется",
    "Recover interrupted job": "Вернуть прерванное задание", recovered: "Возвращено в очередь",
    WORKER_ACTIVE: "Расчёт ещё выполняется",
    cancelled: "Отменено", completed: "Завершено", failed: "Ошибка", "Approval blocked": "Согласование заблокировано",
    author: "Автор", reviewer: "Рецензент", reader: "Читатель", review: "Рецензия",
    verified: "Проверено", changes_requested: "Запрошены исправления", process_started: "Расчёт запущен",
    process_stopped: "Расчёт остановлен", ACCESS_DENIED: "Доступ запрещён", INVALID_LOGIN: "Неверные учётные данные",
    SIGN_IN_REQUIRED: "Требуется вход", "Profile registered": "Профиль зарегистрирован",
    "Review saved": "Рецензия сохранена", "Job queued": "Задание в очереди",
    "Select a local file": "Выберите локальный файл", "No jobs": "Заданий нет",
    operator: "Оператор", "Source deliveries": "Поставки источников", "Register a delivery": "Регистрация поставки",
    "Approved adapter": "Разрешённый адаптер", "Delivery descriptor": "Опись поставки",
    "Register delivery": "Зарегистрировать поставку", "Delivery register": "Реестр поставок",
    Revision: "Ревизия", Supplier: "Поставщик", Mode: "Режим", Discipline: "Дисциплина", Stage: "Стадия",
    "Delivery evidence": "Доказательства поставки", "Original descriptor": "Оригинал описи",
    "Source cell": "Ячейка источника", "Source ID": "Источник", Row: "Строка", Column: "Столбец",
    "Worksheet (optional)": "Лист (необязательно)", "Read evidence": "Прочитать доказательство",
    "Delivery registered": "Поставка зарегистрирована", "Delivery repeated": "Повтор поставки",
    "No deliveries": "Поставок нет", "Select an adapter": "Выберите адаптер",
    "Previous": "Предшественник", "Full basis": "Полная основа", "Chain head": "Последняя ревизия",
    "Extraction preview": "Предпросмотр извлечения",
    "E16 review and export": "Согласование и экспорт E16",
    "Search jobs and report keys": "Поиск заданий и ключей отчёта", Search: "Найти",
    "Search results": "Результаты поиска", "No matches": "Ничего не найдено",
    "Undo cancel": "Вернуть в очередь", cancel_undone: "Отмена отменена",
    "Open job": "Открыть задание", Delivery: "Поставка", unique: "Однозначно",
    allocated: "Распределено", ambiguous: "Неоднозначно", unassigned: "Без назначения",
};
const label = value => (byId("language").value === "ru" ? ru[value] ?? value : value) ?? "";
let session = null, selected = null, activeJob = null, activeReport = null, jobs = [];
let generation = 0, lastNotice = "", tab = "jobs";
let searchHits = null, reviewAttempt = null;

function notice(value, error = false) {
    lastNotice = value;
    byId("notice").textContent = label(value);
    byId("notice").dataset.error = String(error);
}

function reset() {
    generation++;
    session = selected = activeJob = activeReport = null;
    jobs = [];
    tab = "jobs";
    searchHits = reviewAttempt = null;
    resetSources();
    draw();
}

async function api(path, body) {
    const response = await fetch("/api/" + path, body === undefined ? {} : {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
    });
    if (!response.ok) {
        const data = await response.json();
        if (response.status === 401 || response.status === 403 && path === "me") reset();
        throw new Error(data.error);
    }
    return response.json();
}

function namedNode(tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
}

function selectJob(jobId) {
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

function drawSearch() {
    const list = byId("search-results"), status = byId("search-status");
    list.replaceChildren();
    if (!searchHits) { status.textContent = ""; return; }
    const count = searchHits.jobs.length + searchHits.contributions.length + searchHits.sources.length;
    status.textContent = count ? label("Search results") + ": " + count : label("No matches");
    for (const job of searchHits.jobs) {
        const item = document.createElement("li"), button = namedNode("button",
            label("Open job") + ": " + job.profile_id + " · " + job.profile_revision + " · " + label(job.state));
        button.dataset.searchJob = job.id;
        button.onclick = action(() => selectJob(job.id));
        item.append(button); list.append(item);
    }
    for (const hit of searchHits.contributions) {
        const item = document.createElement("li"), button = namedNode("button",
            label("Open job") + ": " + hit.id + " · " + label(hit.distribution) + " · " +
            hit.source + " → " + hit.joined + " " + (hit.unit ?? ""));
        button.dataset.searchContribution = hit.id;
        button.onclick = action(() => selectJob(hit.jobId));
        item.append(button); list.append(item);
    }
    for (const delivery of searchHits.sources) {
        const item = document.createElement("li");
        item.textContent = label("Delivery") + " " + delivery.id + " · " +
            [delivery.supplier, delivery.discipline, delivery.stage, delivery.mode].filter(Boolean).join(" · ");
        list.append(item);
    }
}

function draw() {
    byId("page-title").textContent = label(tab === "sources" ? "Source deliveries" : "Reconciliation jobs");
    byId("login").hidden = Boolean(session);
    byId("logout").hidden = byId("workspace").hidden = !session;
    byId("submission").hidden = session?.role !== "author";
    byId("section-tabs").hidden = session?.role !== "reader";
    byId("sources-section").hidden = !session || tab !== "sources";
    byId("jobs-section").hidden = tab !== "jobs";
    byId("sources-tab").setAttribute("aria-pressed", String(tab === "sources"));
    byId("jobs-tab").setAttribute("aria-pressed", String(tab === "jobs"));
    drawSources();
    byId("identity").textContent = session ? [session.project, session.scope, session.name, label(session.role)].join(" · ") : "";
    const rows = byId("jobs");
    rows.replaceChildren();
    for (const job of jobs) {
        const row = rows.insertRow();
        const button = namedNode("button", job.profile_id + " · " + job.profile_revision);
        button.dataset.job = job.id;
        button.onclick = action(() => selectJob(job.id));
        row.insertCell().append(button);
        row.insertCell().textContent = job.actor;
        row.insertCell().textContent = label(job.state);
    }
    if (!jobs.length) {
        const empty = rows.insertRow().insertCell();
        empty.colSpan = 3;
        empty.textContent = label("No jobs");
    }
    const job = activeJob;
    byId("job-state").textContent = job ? job.id + " · " + label(job.state) : "";
    const own = job && session?.role === "author" && job.actor === session.name;
    byId("start").hidden = !own || job.state !== "queued";
    byId("cancel").hidden = !own || !["queued", "running"].includes(job.state);
    byId("recover").hidden = !own || job.state !== "running";
    const lastCancelled = [...(job?.events ?? [])].reverse().find(event => event.kind === "cancelled");
    byId("uncancel").hidden = !(own && job.state === "cancelled" && lastCancelled
        && ["queued", "running"].includes(lastCancelled.detail?.fromState));
    byId("review").hidden = !job || job.state !== "completed" || session?.role !== "reviewer";
    byId("totals").textContent = (activeReport?.reconciliation.totals ?? [])
        .map(row => row.source + " → " + row.joined + " " + row.id).join(" · ");
    const comparison = activeReport?.comparison;
    byId("comparison").textContent = [
        comparison && comparison.status + " · " + (comparison.differenceCount ?? "—"),
        activeReport?.calculation.approvalBlocked && label("Approval blocked"),
    ].filter(Boolean).join(" · ");
    const downloads = byId("downloads");
    downloads.replaceChildren();
    for (const artifact of job?.artifacts ?? []) {
        if (!["report.json", "reconciliation.json", "detail.csv", "stdout.log", "stderr.log"].includes(artifact.name)) continue;
        const link = namedNode("a", artifact.name);
        link.href = "/api/jobs/" + job.id + "/" + artifact.name;
        downloads.append(link);
    }
    byId("events").replaceChildren(...(job?.events ?? []).map(event => namedNode("li",
        [label(event.kind), event.actor, label(event.detail.decision), event.detail.reason].filter(Boolean).join(" · "))));
    drawSearch();
}

async function refresh() {
    if (tab === "sources") return refreshSources();
    const current = generation;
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
    draw();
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
            notice(error.message, true);
        } finally {
            if (control) control.disabled = false;
        }
    };
}

async function localFile(file) {
    if (!file) throw new Error("Select a local file");
    if (file.size > 11 * 1024 * 1024) throw new Error("INVALID_BODY_SIZE");
    const bytes = new Uint8Array(await file.arrayBuffer());
    return {name: file.name, data: bytes.toBase64()};
}

byId("as-of").value = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
byId("login").onsubmit = action(async () => {
    await api("login", {name: byId("name").value.trim(), password: byId("password").value});
    byId("password").value = "";
    session = await api("me");
    tab = session.role === "operator" ? "sources" : "jobs";
    notice("");
    await refresh();
});
byId("logout").onclick = action(async () => {
    await api("logout", {});
    reset();
    notice("");
    for (const id of ["profile", "source", "right", "compare", "profile-id", "revision", "reason", "name"]) {
        byId(id).value = "";
    }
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
byId("enqueue").onclick = action(async () => {
    const compare = byId("compare").files[0];
    const data = await api("jobs", {
        profileId: byId("profile-id").value.trim(), revision: Number(byId("revision").value),
        asOf: byId("as-of").value, source: await localFile(byId("source").files[0]),
        right: await Promise.all([...byId("right").files].map(localFile)),
        compare: compare ? await localFile(compare) : null,
    });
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
        await api("jobs/" + selected + "/" + id, id === "recover" ? {expected: activeJob.revision} : {});
        await refresh();
    });
}
byId("uncancel").onclick = action(async () => {
    for (let attempt = 0; attempt < 100; attempt++) {
        try {
            await api("jobs/" + selected + "/uncancel", {expected: activeJob.revision});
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
byId("theme").onclick = () => {
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
};
byId("language").onchange = () => {
    document.documentElement.lang = byId("language").value;
    for (const node of document.querySelectorAll("[data-i]")) node.textContent = label(node.dataset.i);
    notice(lastNotice, byId("notice").dataset.error === "true");
    draw();
};
async function awaitSession() {
    try {
        session = await api("me");
        tab = session.role === "operator" ? "sources" : "jobs";
        await refresh();
    } catch (error) {
        if (error.message !== "SIGN_IN_REQUIRED") notice(error.message, true);
    }
}
initSources();
const deepLink = new URLSearchParams(location.search);
const linkedTheme = deepLink.get("theme");
if (linkedTheme === "light" || linkedTheme === "dark") {
    document.documentElement.dataset.theme = linkedTheme;
}
const linkedLang = deepLink.get("lang");
if (linkedLang === "en" || linkedLang === "ru") {
    byId("language").value = linkedLang;
    byId("language").onchange();
}
awaitSession();
setInterval(() => {
    if (session && tab === "jobs" && selected && ["queued", "running"].includes(activeJob?.state)) {
        refresh().catch(error => notice(error.message, true));
    }
}, 1000);
