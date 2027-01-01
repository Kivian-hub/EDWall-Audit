"use strict";

// The displayed source identifiers belong to the review. They never appear in
// the separate support note, which uses only the fixed phrases below.
const proofLabels = {
    dataSheet:["Data sheet", "Технический паспорт"], register:["Register", "Реестр"],
    certificate:["Certificate", "Сертификат"], advisory:["Advisory", "Рекомендация"],
    blocking:["Required for issue", "Условие выпуска"], required:["Required", "Обязательно"],
    optional:["Optional", "Необязательно"], notApplicable:["Not applicable", "Не применяется"]
};
const supportSteps = {
    open:["Open a review", "Открытие согласования"],
    send:["Submit for review", "Передача на согласование"],
    decide:["Record a decision", "Сохранение решения"],
    source:["Download the original", "Загрузка оригинала"],
    report:["Download supporting records", "Выгрузка подтверждений"],
    issue:["Download agreed data", "Выгрузка согласованных данных"]
};
const supportCauses = {
    unconfirmed:["No confirmation received. Refresh the review register and check this revision before retrying.",
        "Подтверждение не получено. Обновите реестр согласования и проверьте эту редакцию перед повтором."],
    access:["Access changed. Sign in again.", "Доступ изменился. Войдите заново."],
    size:["The input exceeds the review limit.", "Превышен допустимый объём данных для согласования."],
    revision:["The requirements or source revision do not match.", "Не совпадают требования или редакция источника."],
    file:["Check the requirements and observation files.", "Проверьте файлы требований и наблюдений."],
    decision:["Check the selection, review status and reason.", "Проверьте выбор строк, статус и обоснование решения."],
    failed:["The action could not be completed. Refresh and retry.", "Не удалось завершить действие. Обновите страницу и повторите попытку."]
};
function proofText(key) {
    return (proofLabels[key] ?? ["Check manually", "Проверьте вручную"])[document.documentElement.lang === "ru" ? 1 : 0];
}

function reviewProperty(check) {
    if (!check || document.documentElement.lang !== "ru") return check?.propertyName;
    const names = {Flow:"Расход", Power:"Мощность", State:"Состояние"};
    return Object.hasOwn(names,check.propertyName) ? names[check.propertyName] : check.propertyName;
}

function reviewFile(name, content) {
    const link = document.createElement("a");
    const url = URL.createObjectURL(content);
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
}

function reviewSupport() {
    const panel = byId("review-support"), preview = byId("support-preview"), save = byId("support-save");
    let note, exact = "";
    function render() {
        const index = document.documentElement.lang === "ru" ? 1 : 0;
        const labels = index ? ["Номер обращения", "Время", "Действие", "Причина"] : ["Reference", "Time", "Action", "Reason"];
        const show = Boolean(note && panel.open);
        const location = note?.recorded
            ? ["The administrator can look up this reference in the local server journal.",
               "Администратор может найти этот номер в локальном журнале сервера."]
            : ["This number is for your own records. It has no matching server entry.",
               "Этот номер для ваших записей. В журнале сервера его нет."];
        byId("support-location").textContent = show ? location[index] : "";
        save.disabled = !show;
        exact = show ? ["EDWall Audit Server 0.1.0rc10", ...[note.reference, note.time, supportSteps[note.step][index],
            supportCauses[note.cause][index]].map((value, i) => labels[i] + " · " + value)].join("\n") : "";
        preview.textContent = exact;
    }
    function clear() {
        note = null;
        panel.open = false;
        panel.hidden = true;
        render();
    }
    function show(step, error) {
        const reason = error.message;
        const cause = reason === "REVIEW_UNCONFIRMED" ? "unconfirmed"
            : ["SIGN_IN_REQUIRED", "ACCESS_DENIED", "E16_SELF_REVIEW"].includes(reason) ? "access"
            : ["INVALID_BODY_SIZE", "INPUT_LIMIT", "E16_OBSERVATION_LIMIT"].includes(reason) ? "size"
            : ["DIGEST_MISMATCH", "E04_DIGEST_MISMATCH", "SCOPE_MISMATCH", "E16_REVISION_CONFLICT",
               "E16_PARENT_MISMATCH", "E16_INPUT_SCOPE_OR_COMPLETENESS"].includes(reason) ? "revision"
            : step === "send" ? "file" : step === "decide" ? "decision" : "failed";
        // A browser-side failure has no corresponding server request.
        const recorded = /^\d{6}-\d{6}-\d{6}$/.test(error.reference);
        const reference = recorded ? error.reference
            : Array.from(crypto.getRandomValues(new Uint32Array(3)), n => String(n % 1000000).padStart(6, "0")).join("-");
        note = {step, cause, reference, recorded, time:new Date().toISOString()};
        panel.hidden = false;
        render();
    }
    panel.ontoggle = render;
    save.onclick = () => {
        if (!note || !panel.open || !panel.getClientRects().length || save.disabled || !exact || exact !== preview.textContent) return;
        reviewFile("Audit-" + note.reference + ".txt", new Blob([exact], {type:"text/plain;charset=utf-8"}));
    };
    return {show, clear, render};
}

// This reading copy is independent of the immutable machine archive.
function proofFile(record) {
    const report = record.inspection, decision = record.decision;
    if (!record.release || !report?.eligible || decision?.outcome !== "publish" ||
        JSON.stringify(report.selected) !== JSON.stringify(decision.approved)) throw Error("E16_NOT_PUBLISHED");
    const russian = document.documentElement.lang === "ru";
    const headers = russian
        ? ["Организация", "Проект", "Область", "Редакция требований", "Редакция наблюдений", "Площадка", "Объект", "Позиция",
           "Экземпляр", "Редакция объекта", "Код источника", "Другие обозначения", "Свойство", "Применимость", "Вид документа",
           "Значимость", "Номер документа", "Редакция документа", "Строка источника", "Исходное значение", "Согласованное значение",
           "Единица", "Автор наблюдения", "Время наблюдения", "Проверил", "Время согласования"]
        : ["Organization", "Project", "Scope", "Requirements revision", "Observation revision", "Site", "Object", "Position",
           "Instance", "Object revision", "Source code", "Other identifiers", "Property", "Applicability", "Document type",
           "Importance", "Document number", "Document revision", "Source row", "Original value", "Agreed value",
           "Unit", "Observed by", "Observation time", "Reviewed by", "Approval time"];
    const quote = value => {
        const raw = String(value ?? "");
        const text = /^\s*[=+@-]/u.test(raw) && !/^-?\d+(?:\.\d+)?$/.test(raw) ? "'" + raw : raw;
        return '"' + text.replaceAll('"', '""') + '"';
    };
    const line = cells => cells.map(quote).join(",");
    const lines = [line(headers)];
    const assets = new Map(report.assets.map(a => [a.objectId, a]));
    const passed = new Map(report.checks.filter(c => c.outcome === "passed" && c.indices.length === 1).map(c => [c.indices[0],c]));
    for (const index of decision.approved) {
        const check = passed.get(index), asset = assets.get(check?.objectId);
        if (!asset || !check || !record.observations[index]?.eligible) throw Error("E16_NOT_PUBLISHED");
        const source = /#\/(\d+)$/.exec(check.locator);
        lines.push(line([report.organization, report.projectId, report.scope, revisionLabel(record.standardPin.revision),
            revisionLabel(record.observationsPin.revision), asset.site, asset.objectId, asset.position, asset.instance, asset.revision,
            asset.sourceCode, asset.aliases.join(" · "), reviewProperty(check), proofText(check.applicability), proofText(check.evidence),
            proofText(check.criticality), check.documentId, check.documentRevision, source ? Number(source[1]) + 1 : "",
            check.original, check.value, check.unit, check.author, check.observedAt, decision.reviewer, decision.at]));
    }
    reviewFile(russian ? "Подтверждения.csv" : "Supporting records.csv",
        new Blob(["\ufeff", lines.join("\r\n") + "\r\n"], {type:"text/csv;charset=utf-8"}));
}
