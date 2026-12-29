"use strict";

// An incident lives only as long as the failure shown in that workspace.
// Store no raw error, file, input value, calculation, receipt or location.
function initializeSupport() {
    Object.assign(en, {
        supportOpen: "Review details for support",
        supportHint: "Only the text below will be saved. Nothing is sent automatically.",
        supportSave: "Save details as text", supportNumber: "Reference", supportTime: "Time",
        supportStep: "Action", supportReason: "Reason",
        checkDate: "Check the scope and date", openProfile: "Open a saved profile",
        preparePacket: "Prepare a packet for Handover", checkReceipt: "Check a Handover receipt",
        checkComment: "Check a Handover comment", transferModel: "Receive a register from 3D",
        checkCosts: "Reconcile costs from a table", supportOther: "This step could not be completed. Check the selected files and try again."
    });
    Object.assign(ru, {
        supportOpen: "Проверить сведения для поддержки",
        supportHint: "В файл попадёт только текст ниже. Автоматической отправки нет.",
        supportSave: "Сохранить сведения в текстовый файл", supportNumber: "Номер обращения", supportTime: "Время",
        supportStep: "Действие", supportReason: "Причина",
        checkDate: "Проверка области и даты", openProfile: "Открытие сохранённого профиля",
        preparePacket: "Подготовка пакета для Handover", checkReceipt: "Проверка квитанции Handover",
        checkComment: "Проверка комментария Handover", transferModel: "Получение реестра из 3D",
        checkCosts: "Сверка стоимости по таблице", supportOther: "Действие не выполнено. Проверьте выбранные файлы и повторите попытку."
    });
    const version = document.querySelector("meta[name=application-version]").content;
    const reasons = new Set([
        "INVALID_PROFILE", "INVALID_PROFILE_DATE", "UNSUPPORTED_PROFILE", "INVALID_SCOPE_OR_DATE",
        "NEED_SOURCE", "NEED_ASSIGNMENTS", "WORKSHEET_MISMATCH", "SELECT_TABLE", "SELECT_SHEET",
        "NUMERIC_LIMIT", "INVALID_MEASURE", "INVALID_UNIT", "GRAIN_CONFLICT", "RIGHT_ID_CONFLICT",
        "COLUMN_MISSING", "INVALID_XLSX", "INVALID_VIEW", "mappingBlocked", "WORKER_FAILED",
        "modelInvalid", "modelTag", "modelTimeout", "modelWorksError",
        "handoverBadReceipt", "handoverBadComment", "handoverRejected", "handoverStale",
        "handoverNoteRequired", "handoverUnavailable", "handoverUnconfirmed", "handoverInvalid",
        "handoverRowsLimit", "handoverSizeLimit", "sourceLinkSize", "sourceLinkKey", "linkProject",
        "linkRevision", "linkDocument", "linkMissing", "linkUnavailable",
        "selectDescriptor", "invalidDescriptor", "invalidProject", "missingOriginal", "changedOriginal",
        "sourceRevisionConflict", "selectProject", "missingCell", "SOURCE_TRUNCATED", "SOURCE_HASH_MISMATCH",
        "chooseTemplateFile", "templateFileTooLarge", "invalidTemplateJson", "invalidTemplate",
        "previewSelectMissing", "invalidSource"
    ]);
    const steps = new Set(["run", "inspectColumns", "checkDate", "openProfile", "view", "sourceRegister",
        "sourceOpen", "readCell", "previewRegisterTemplate", "previewRun", "transferModel", "checkCosts",
        "handoverSend", "checkReceipt", "checkComment", "preparePacket", "sourceLinkFile"]);
    const defaults = new Map([["run-status","run"], ["view-status","view"], ["model-status","transferModel"],
        ["source-link-status","sourceLinkFile"], ["handover-status","handoverSend"]]);
    const panels = new Map();
    const references = new WeakMap();

    function create(node) {
        const panel = document.createElement("details");
        panel.className = "support-note";
        panel.id = node.id + "-support";
        const summary = document.createElement("summary"), hint = document.createElement("p");
        const preview = document.createElement("pre"), save = document.createElement("button");
        save.type = "button";
        panel.append(summary, hint, preview, save);
        node.after(panel);
        let current, content;
        function paint() {
            const {number, time, step, reason} = current;
            summary.textContent = text("supportOpen");
            hint.textContent = text("supportHint");
            save.textContent = text("supportSave");
            save.disabled = !panel.open;
            content = panel.open ? [
                "EDWall Audit Portable " + version,
                text("supportNumber") + " · " + number,
                text("supportTime") + " · " + time,
                text("supportStep") + " · " + text(step),
                text("supportReason") + " · " + text(reason)
            ].join("\n") : "";
            preview.textContent = content;
        }
        panel.ontoggle = paint;
        save.onclick = () => {
            if (!panel.open || save.disabled || !panel.isConnected || !panel.getClientRects().length ||
                !content || preview.textContent !== content) return;
            saveFile("Audit-" + current.number + ".txt", content, "text/plain;charset=utf-8");
        };
        return {panel, show(incident) {
            if (current !== incident) panel.open = false;
            current = incident;
            paint();
        }};
    }

    return (node, message, key) => {
        const step = message?.step ?? defaults.get(node.id);
        let view = panels.get(node);
        // A business finding, a different comparison result or turning off access
        // is not a failed operation.
        if (message?.tone !== "error" || !steps.has(step) ||
            ["approvalBlocked", "VIEW_MISMATCH", "linkDenied"].includes(key)) {
            view?.panel.remove();
            panels.delete(node);
            return;
        }
        let incident = references.get(message);
        if (!incident) {
            const number = Array.from(crypto.getRandomValues(new Uint32Array(3)),
                n => String(n % 1000000).padStart(6, "0")).join("-");
            incident = {number, time: new Date().toISOString(), step, reason: reasons.has(key) ? key : "supportOther"};
            references.set(message, incident);
        }
        if (!view) panels.set(node, view = create(node));
        view.show(incident);
    };
}
