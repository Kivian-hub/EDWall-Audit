"use strict";

// An observation made in this window never mutates an extracted value or the source.
const previewChecks = new WeakMap();
function previewName(id, lang) {
    const labels = {
        "equipment-report": ["Equipment report", "Отчёт об оборудовании"],
        "equipment-docx": ["Equipment · DOCX", "Оборудование · DOCX"],
        "equipment-pdf": ["Equipment · PDF", "Оборудование · PDF"],
        "equipment-xml": ["Equipment · XML", "Оборудование · XML"],
        "equipment-two-row": ["Equipment · Two header rows", "Оборудование · Две строки заголовка"],
        "equipment-power": ["Equipment power", "Мощность оборудования"],
        delivery: ["Delivery", "Поставка"],
    };
    return Object.hasOwn(labels, id) ? labels[id][lang === "ru" ? 1 : 0] : id;
}
function previewReference(item, lang) {
    return previewName(item.id, lang) + (lang === "ru" ? " · Версия " : " · Version ") + item.version;
}
function previewProof(where, value, lang) {
    const node = document.getElementById(where);
    node.replaceChildren();
    if (!value) return;
    const details = document.createElement("details");
    const title = document.createElement("summary");
    title.textContent = lang === "ru" ? "Проверить идентификатор и контрольную сумму" : "Check identifier and checksum";
    const items = [value.id, value.originalRevision, value.actor];
    if (value.at) items.push(new Date(value.at).toLocaleString(lang));
    details.append(title, items.filter(Boolean).join(" · "), document.createElement("br"), "SHA-256 · " + value.sha256);
    node.append(details);
}

function renderPreviewFields(result, lang, allowChecks) {
    const text = (en, ru) => lang === "ru" ? ru : en;
    const fields = {
        equipment: text("Equipment", "Оборудование"), service: text("Service", "Назначение"),
        document: text("Document", "Документ"), factId: text("Record identifier", "Идентификатор записи"),
        reportedCell: text("Reported cell", "Ячейка в отчёте"),
        power: text("Power", "Мощность"), unit: text("Unit", "Единица"),
        reference: text("Reference", "Ссылка"), title: text("Title", "Заголовок"),
        reportId: text("Report number", "Номер отчёта"), revision: text("Revision", "Ревизия"),
    };
    const el = (tag, value) => {
        const item = document.createElement(tag);
        if (value != null) item.textContent = value;
        return item;
    };
    const body = document.getElementById("preview-fields");
    const hint = document.getElementById("preview-limits");
    hint.textContent = allowChecks
        ? text("Manual checks last only in this window until you change the selection or repeat extraction. Formal approval is separate.",
            "Ручные отметки хранятся в этом окне до смены выбора или повторного извлечения. Официальное согласование выполняется отдельно.")
        : text("Automatic extraction only. Check values against the original before use.",
            "Показано автоматическое извлечение. Перед использованием сверьте значения с оригиналом.");
    const checks = previewChecks.get(result) ?? new Map();
    previewChecks.set(result, checks);
    const rows = [];
    function collect(value, key, prefix = "") {
        if (Array.isArray(value)) {
            value.forEach((item, i) => collect(item, key, prefix + (i + 1) + " · "));
        } else if (value && typeof value === "object") {
            if (Object.hasOwn(value, "locator") && Object.hasOwn(value, "value")) {
                rows.push([prefix + (Object.hasOwn(fields, key) ? fields[key] : key), value]);
            } else {
                for (const [name, item] of Object.entries(value)) collect(item, name, prefix);
            }
        }
    }
    for (const key of ["records", "documentFields", "title"]) collect(result[key], key);
    body.replaceChildren();
    if (!rows.length) {
        const cell = body.insertRow().insertCell();
        cell.colSpan = 3;
        cell.textContent = text("No fields were extracted.", "Поля не извлечены.");
    }
    for (const [field, item] of rows) {
        const row = body.insertRow();
        const name = row.insertCell(), source = row.insertCell(), address = row.insertCell();
        const version = result.template?.version;
        name.append(el("strong", field), el("div", text("Version ", "Версия ") + (version || "—")));
        const empty = item.value == null || String(item.value).trim() === "" || !item.locator || !version;
        source.append(el("div", item.value == null || String(item.value).trim() === "" ? "—" : String(item.value)));
        const state = el("div"), note = el("div");
        state.setAttribute("role", "status");
        source.append(state, note);
        const locator = item.locator || text("No source address", "Нет адреса в источнике");
        let place = "";
        if (item.table) place = text("Table ", "Таблица ") + item.table + text(", row ", ", строка ") + item.row +
            text(", cell ", ", ячейка ") + item.cell;
        else if (item.paragraph) place = text("Paragraph ", "Абзац ") + item.paragraph;
        else if (item.page) place = text("Page ", "Страница ") + item.page + text(", line ", ", строка ") + item.line +
            text(", column ", ", столбец ") + item.column;
        if (place) {
            address.append(el("div", place));
            const details = el("details");
            details.append(el("summary", text("Source address", "Адрес в источнике")), el("div", locator));
            address.append(details);
        } else address.textContent = locator;
        function paint() {
            const check = checks.get(item);
            state.textContent = empty ? text("Not extracted. Review the original.", "Не извлечено. Проверьте оригинал.")
                : check?.match === true ? text("Checked manually", "Сверено вручную")
                : check?.match === false ? text("Disputed. Verify the source.", "Спорно. Уточните по оригиналу.")
                : text("Extracted automatically. Unverified.", "Извлечено автоматически. Не проверено.");
            note.textContent = check?.reason ?? "";
        }
        paint();
        if (empty || !allowChecks) continue;
        const details = el("details"), label = el("label"), input = el("textarea");
        input.rows = 2;
        input.maxLength = 512;
        input.value = checks.get(item)?.reason ?? "";
        label.append(text("What did you check?", "Что вы сверили?"), input);
        details.append(el("summary", text("Compare with original", "Сверить с оригиналом")), label);
        const buttons = [];
        for (const match of [true, false]) {
            const button = el("button", match ? text("Matches", "Совпадает") : text("Dispute", "Оспорить"));
            button.type = "button";
            button.onclick = () => {
                const reason = input.value.trim();
                if (!reason) return;
                checks.set(item, {match, reason});
                paint();
                details.open = false;
                details.querySelector("summary").focus();
            };
            buttons.push(button);
            details.append(button);
        }
        input.oninput = () => { for (const button of buttons) button.disabled = !input.value.trim(); };
        input.oninput();
        source.append(details);
    }
}
