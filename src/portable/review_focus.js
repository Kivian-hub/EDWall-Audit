"use strict";

// Display names never replace the original table headers in the file or export.
function sourceColumnLabel(column) {
    const names = {
        work_id:["Source key","Исходный ключ"], cost:["Value","Значение"],
        currency:["Unit","Единица измерения"], assignment_id:["Assignment","Назначение"],
        contractor:["Recipient","Получатель"], project_id:["Project","Проект"],
        site_id:["Site","Площадка"], position_id:["Position","Позиция"],
        instance_id:["Equipment instance","Экземпляр оборудования"], revision:["Revision","Редакция"],
        document_id:["Document","Документ"], tag:["Tag","Тег"],
        standard_revision:["Requirements revision","Редакция требований"],
        publication_sha256:["Publication checksum","Контрольная сумма публикации"],
        stage_id:["Stage","Стадия"], class_id:["Class","Класс"],
        property_id:["Property","Свойство"], requirement_id:["Requirement","Требование"],
    };
    return Object.hasOwn(names, column) ? names[column][document.documentElement.lang === "ru" ? 1 : 0] : column;
}

const linkColumns = new Set(["project_id","site_id","position_id","instance_id","revision","document_id","tag",
    "standard_revision","publication_sha256","stage_id","class_id","property_id","requirement_id"]);

// Only a selected source row is read back. Its values never enter the exchange payload.
function initializeReviewFocus() {
    Object.assign(en, {
        uniqueReason: "One assignment matches this source row.",
        allocatedReason: "The amount is split across the matched assignments.",
        ambiguousReason: "Check the matching assignments and allocation rules before approval.",
        unassignedReason: "No complete recipient was found. Check the key and assignment table.",
        cellCount: "Matching assignments", cellLoading: "Checking the original table…",
        cellRefused: "The selected file or source cell differs from the calculation. Select the original and run again.",
        localDiscussion: "Discussion is local. Save the profile and history before closing. Reopen the same inputs to resume.",
        cellBlank: "Empty cell", originalValue: "Original value",
    });
    Object.assign(ru, {
        uniqueReason: "Для исходной строки найдено одно назначение.",
        allocatedReason: "Сумма распределена по найденным назначениям.",
        ambiguousReason: "Перед согласованием сверьте найденные назначения и правила распределения.",
        unassignedReason: "Получатель не определён. Проверьте ключ и таблицу назначений.",
        cellCount: "Найдено назначений", cellLoading: "Проверяем исходную таблицу…",
        cellRefused: "Файл или ячейка не соответствуют расчёту. Выберите оригинал и повторите расчёт.",
        localDiscussion: "Обсуждение хранится в окне. Перед закрытием сохраните профиль и историю. Для продолжения откройте те же файлы.",
        cellBlank: "Пустая ячейка", originalValue: "Исходное значение",
        originalColumns: "Исходные поля таблицы",
        inspectCell: "Открыть исходную ячейку", discussRow: "Обсудить строку", backToQueue: "Вернуться к выбранной строке",
    });
    const dialog = byId("source-fragment"), values = byId("fragment-values");
    const originalFields = byId("fragment-original"), raw = byId("fragment-raw");
    const summaryLine = byId("fragment-summary");
    let current, returnTo, request = 0;
    const groups = ["all", "ambiguous", "unassigned"];
    for (const group of groups) {
        byId("group-" + group).onclick = () => {
            byId("filter").value = group;
            byId("key-filter").value = "";
            page = 0;
            selected = report.reconciliation.contributions.find(item => group === "all" || item.distribution === group)?.id;
            draw();
            byId("register").querySelector("button")?.focus();
        };
    }
    function summary(rows) {
        byId("review-groups").hidden = !rows.length;
        if (!rows.length) return;
        const counts = {all: rows.length, ambiguous: 0, unassigned: 0};
        for (const item of rows) {
            if (item.distribution === "ambiguous" || item.distribution === "unassigned") counts[item.distribution]++;
        }
        for (const key of groups) {
            const button = byId("group-" + key);
            button.textContent = text(key) + " · " + counts[key];
            button.setAttribute("aria-pressed", String(byId("filter").value === key));
            button.disabled = !counts[key];
        }
    }
    function row(item) {
        current = item;
        byId("evidence-panel").hidden = !item;
        byId("evidence").textContent = item?.locators.join("\n") ?? "";
        byId("case-key").textContent = item?.id ?? "";
        byId("case-cause").textContent = item ? text(item.distribution + "Reason") : "";
        byId("case-quantity").textContent = item ? [text("sourceCell") + " " + item.source + " " + displayUnit(item.unit),
            text("cellCount") + " " + item.matches].join(" · ") : "";
    }
    function clearEvidence() {
        values.replaceChildren();
        raw.replaceChildren();
        originalFields.ontoggle = null;
        originalFields.open = false;
        originalFields.hidden = true;
        summaryLine.textContent = "";
    }
    function dismiss() {
        request++;
        if (dialog.open) dialog.close();
        clearEvidence();
    }
    function reset() {
        current = null;
        dismiss();
    }
    dialog.onclose = () => {
        request++;
        clearEvidence();
        if (returnTo) {
            const restore = returnTo;
            returnTo = null;
            byId("source-fragment-back").textContent = text("backToQueue");
            restore();
            return;
        }
        byId("register").querySelector('button[aria-pressed="true"]')?.focus();
    };
    async function readOriginal(original) {
        const snapshot = report;
        const file = byId("source").files[0], profile = snapshot.profile;
        const target = original.locators[0];
        const table = await readInput(file, snapshot.inputSelection.sourceSheet);
        if (snapshot !== report || file !== byId("source").files[0] ||
            table.sha256 !== profile.sourceRef.sha256) throw new Error();
        const source = table.rows.find(r => r.cells.get(profile.measure)?.address === target);
        if (!source) throw new Error();
        return {source, target, anchor:auditSourceAnchor(source, target, table.sha256)};
    }
    function display(original, {source, target, anchor}, restore, backLabel) {
        if (restore) {
            returnTo = restore;
            byId("source-fragment-back").textContent = text(backLabel);
            clearEvidence();
            dialog.showModal();
        }
        const name = anchor ? [anchor.tag, anchor.site, anchor.instance, anchor.document,
            text("sourceRevision") + " " + anchor.revision] : [];
        summaryLine.textContent = [original.id, target, ...name].join(" · ");
        function append(container, label, cell) {
            const line = document.createElement("div");
            const heading = document.createElement("dt"), data = document.createElement("dd");
            if (cell.address === target) line.dataset.selected = "";
            heading.textContent = label;
            data.textContent = cell.value == null || cell.value === "" ? text("cellBlank") : String(cell.value);
            line.append(heading, data);
            container.append(line);
        }
        const compact = new Set(["work_id","cost","currency","site_id","position_id","instance_id",
            "revision","document_id","tag","standard_revision"]);
        for (const [column, cell] of source.cells) {
            if (compact.has(column) || cell.address === target || (!anchor && !linkColumns.has(column))) {
                append(values, sourceColumnLabel(column), cell);
            }
        }
        // Retain the original spelling for inspection, without leaving a second
        // copy of the identifiers in a closed disclosure or a printed report.
        originalFields.ontoggle = () => {
            raw.replaceChildren();
            if (originalFields.open)
                for (const [column, cell] of source.cells) append(raw, column, cell);
        };
        originalFields.hidden = false;
        byId("fragment-content").scrollTop = 0;
        values.querySelector("[data-selected]")?.scrollIntoView({block: "nearest"});
    }
    byId("case-discuss").onclick = () => handover.discuss();
    byId("case-open").onclick = async () => {
        if (!current || !report) return;
        const check = ++request, original = current;
        clearEvidence();
        summaryLine.textContent = text("cellLoading");
        dialog.showModal();
        try {
            const evidence = await readOriginal(original);
            if (check !== request || !dialog.open) return;
            display(original, evidence);
        } catch {
            if (check === request) summaryLine.textContent = text("cellRefused");
        }
    };
    return {summary, row, reset, dismiss, readOriginal, display};
}
