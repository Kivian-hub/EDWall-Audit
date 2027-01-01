"use strict";

let portableSources = new PortableSources();
let portableDelivery = null;
let portableCell = null;
let portableCellRequest = 0;
let portableSourceStatus = null;
let portableSourceBusy = false;

function portableNode(tag, textValue) {
    const node = document.createElement(tag);
    node.textContent = textValue;
    return node;
}

function portableDeliveryMode(mode) {
    return text(mode === "full" ? "fullDelivery" : "deliveryChanges");
}

function clearPortableCell() {
    portableCellRequest++;
    portableCell = null;
    byId("intake-cell-evidence").textContent = "";
    if (portableSourceStatus?.step === "readCell") {
        portableSourceStatus = null;
        status("intake-status", null);
    }
}

function drawPortableSources() {
    status("intake-status", portableSourceStatus);
    for (const id of ["intake-register", "intake-open"]) byId(id).disabled = portableSourceBusy;
    byId("intake-save").disabled = portableSourceBusy || !portableSources.deliveries.length;
    byId("intake-details").hidden = !portableDelivery;
    const list = byId("intake-deliveries");
    list.replaceChildren();
    for (const row of [...portableSources.deliveries].reverse()) {
        const tr = list.insertRow();
        const button = portableNode("button", row.revision);
        button.type = "button";
        button.dataset.delivery = row.id;
        button.setAttribute("aria-pressed", String(portableDelivery?.id === row.id));
        button.onclick = () => {
            portableDelivery = row;
            AuditPDF.delivery(portableSources,portableSources.receipt(row));
            clearPortableCell();
            drawPortableSources();
        };
        tr.insertCell().append(button);
        for (const value of [row.stream.context.supplier, row.stream.context.scope, portableDeliveryMode(row.mode)]) {
            tr.insertCell().textContent = value;
        }
    }
    if (!portableSources.deliveries.length) {
        const cell = list.insertRow().insertCell();
        cell.colSpan = 4;
        cell.className = "empty-state";
        cell.textContent = text("noDeliveries");
    }
    if (!portableDelivery) return drawPortablePreview();
    const receipt = portableSources.receipt(portableDelivery);
    const head = portableDelivery.stream.revisions.at(-1);
    byId("intake-head").textContent = [
        receipt.stream.project, receipt.stream.discipline, receipt.stream.stage, receipt.revision, receipt.sha256,
    ].join(" · ");
    byId("intake-basis").textContent = text("sourceHead") + " · " + head.revision + " / " +
        text("sourceBase") + " · " + receipt.fullBase.revision;
    byId("intake-history").replaceChildren(...portableDelivery.stream.revisions.map(row =>
        portableNode("li", row.revision + " · " + portableDeliveryMode(row.mode))));
    byId("intake-originals").replaceChildren(...receipt.sources.map(source => {
        const li = document.createElement("li");
        const button = portableNode("button", source.path);
        button.dataset.original = source.id;
        button.onclick = () => saveFile(source.path.split("/").at(-1),
            portableSources.originals.get(source.sha256), "application/octet-stream");
        li.append(button, portableNode("p", source.originalRevision + " · " + source.sha256));
        return li;
    }));
    const select = byId("intake-cell-source");
    const prior = select.value;
    select.replaceChildren(...receipt.sources.map(source => {
        const option = portableNode("option", source.id);
        option.value = source.id;
        return option;
    }));
    if (receipt.sources.some(source => source.id === prior)) select.value = prior;
    byId("intake-cell").hidden = !receipt.sources.length;
    byId("intake-cell-evidence").textContent = portableCell ?
        [portableCell.originalRevision, portableCell.address, portableCell.raw ?? "—", portableCell.sha256].join(" · ") : "";
    drawPortablePreview();
}

function sourceFailure(error, step) {
    const code = error.message?.split(" · ", 1)[0];
    if (step === "sourceOpen") return code === "SELECT_PROJECT" ? "selectProject" : "invalidProject";
    if (step === "readCell") return "missingCell";
    switch (code) {
        case "SELECT_DESCRIPTOR": return "selectDescriptor";
        case "MISSING_FILE": return "missingOriginal";
        case "DIGEST_MISMATCH": case "SIZE_MISMATCH": return "changedOriginal";
        case "SOURCE_TRUNCATED": return code;
        case "REVISION_CONFLICT": case "STALE_PREDECESSOR": case "MISSING_PREDECESSOR":
        case "PREDECESSOR_HASH_MISMATCH": case "PREDECESSOR_REQUIRED": return "sourceRevisionConflict";
        default: return "invalidDescriptor";
    }
}

async function sourceAction(step, fn) {
    if (portableSourceBusy) return;
    portableSourceBusy = true;
    portableSourceStatus = {text: "loading"};
    drawPortableSources();
    try {
        portableSourceStatus = {text: await fn(), tone: "ok"};
    } catch (error) {
        portableSourceStatus = {text: sourceFailure(error, step), step, tone: "error"};
    } finally {
        portableSourceBusy = false;
        drawPortableSources();
    }
}

function initializePortableSources() {
    Object.assign(en, {
        fullDelivery: "Full delivery", deliveryChanges: "Changes",
        selectProject: "Choose a project copy saved by Audit.",
        invalidProject: "The project copy could not be opened. Choose a complete copy saved by Audit. The current project has not changed.",
        selectDescriptor: "Choose a delivery inventory up to 1 MiB.",
        invalidDescriptor: "Check the delivery inventory, file names and revisions. Use the matching originals.",
        missingOriginal: "An original is missing. Select all the files listed in the inventory.",
        changedOriginal: "An original differs from the inventory. Select the matching copy.",
        sourceRevisionConflict: "Check the delivery revision and register earlier revisions in order.",
        missingCell: "Check the worksheet, row and column against the original table."
    });
    Object.assign(ru, {
        fullDelivery: "Полная поставка", deliveryChanges: "Изменения",
        selectProject: "Выберите копию проекта, сохранённую в Audit.",
        invalidProject: "Не удалось открыть копию проекта. Выберите полную копию, сохранённую в Audit. Текущий проект не изменён.",
        selectDescriptor: "Выберите опись поставки размером до 1 МиБ.",
        invalidDescriptor: "Проверьте опись поставки, названия файлов и редакции. Выберите соответствующие оригиналы.",
        missingOriginal: "Не хватает оригинала. Выберите все файлы из описи.",
        changedOriginal: "Оригинал отличается от указанного в описи. Выберите соответствующий файл.",
        sourceRevisionConflict: "Проверьте редакцию поставки. Зарегистрируйте предыдущие редакции по порядку.",
        missingCell: "Сверьте лист, строку и столбец с исходной таблицей."
    });
    for (const page of ["standard", "sources", "reconciliation", "preview"]) {
        byId("workspace-" + page).onclick = () => {
            if (page !== "reconciliation" && selected != null) {
                selected = null;
                draw();
            }
            for (const item of ["standard", "sources", "reconciliation", "preview"]) {
                byId(item + "-page").hidden = page !== item;
                byId("workspace-" + item).setAttribute("aria-pressed", String(page === item));
            }
        };
    }
    const tree = byId("intake-folder");
    const individual = byId("intake-files");
    tree.onchange = () => { if (tree.files.length) individual.value = ""; };
    individual.onchange = () => { if (individual.files.length) tree.value = ""; };
    for (const input of [tree, individual, byId("intake-descriptor"), byId("intake-project")]) {
        input.addEventListener("change", () => {
            if (portableSourceStatus?.tone === "error") {
                portableSourceStatus = null;
                drawPortableSources();
            }
        });
    }
    byId("intake-register").onclick = () => sourceAction("sourceRegister", async () => {
        const descriptor = byId("intake-descriptor").files[0];
        sourceRequire(descriptor && descriptor.size <= sourcePolicy.maxDescriptor, "SELECT_DESCRIPTOR");
        const folder = new Map();
        const useFolder = tree.files.length > 0;
        for (const file of useFolder ? tree.files : individual.files) {
            const path = useFolder ? file.webkitRelativePath.split("/").slice(1).join("/") : file.name;
            sourceRequire(path && !folder.has(path), "DUPLICATE_PATH", path);
            folder.set(path, file);
        }
        const result = await portableSources.register(new Uint8Array(await descriptor.arrayBuffer()), async entry => {
            const file = folder.get(entry.path);
            sourceRequire(file, "MISSING_FILE", entry.path);
            sourceRequire(file.size <= entry.bytes, "SIZE_MISMATCH", entry.path);
            return new Uint8Array(await file.arrayBuffer());
        });
        portableDelivery = result.row;
        AuditPDF.delivery(portableSources,portableSources.receipt(portableDelivery));
        portableCell = null;
        return result.repeated ? "sourceRepeated" : "sourceRegistered";
    });
    byId("intake-save").onclick = () => saveFile("audit-source-project.json", portableSources.transfer());
    byId("intake-open").onclick = () => sourceAction("sourceOpen", async () => {
        sourceRequire(byId("intake-project").files.length, "SELECT_PROJECT");
        const replacement = await PortableSources.restore(byId("intake-project").files[0]);
        portableSources = replacement;
        portableDelivery = replacement.deliveries.at(-1) ?? null;
        for (const row of replacement.deliveries) {
            if (row.stream.context.project === portableDelivery.stream.context.project) {
                AuditPDF.delivery(replacement,replacement.receipt(row));
            }
        }
        portableCell = null;
        portablePreviewRequest++;
        portablePreviewResult = portablePreviewNotice = portablePreviewDeliveryId = portablePreviewOriginalId = null;
        portablePreviewError = "";
        return "sourceOpened";
    });
    byId("intake-receipt").onclick = () => saveFile("delivery-receipt.json", portableSources.receipt(portableDelivery));
    byId("intake-raw").onclick = () => saveFile("delivery-descriptor.json", portableDelivery.raw, "application/octet-stream");
    byId("intake-rows").onclick = () => saveFile("delivery-rows.json", portableDelivery.rows);
    byId("intake-cell").addEventListener("input", clearPortableCell);
    byId("intake-cell").onsubmit = event => {
        event.preventDefault();
        if (portableSourceBusy) return;
        clearPortableCell();
        const request = portableCellRequest;
        sourceAction("readCell", async () => {
            const selected = portableDelivery;
            const source = selected.members.get(byId("intake-cell-source").value);
            const path = source.path.split("/").at(-1);
            const file = new File([portableSources.originals.get(source.sha256)], path);
            const column = byId("intake-cell-column").value;
            const index = Number(byId("intake-cell-row").value);
            let table;
            try {
                table = await readInput(file, byId("intake-cell-sheet").value);
            } catch (error) {
                if (request !== portableCellRequest) return "";
                throw error;
            }
            if (request !== portableCellRequest) return "";
            const cell = table.rows.find(row => row.index === index)?.cells.get(column);
            sourceRequire(cell, "CELL_NOT_FOUND", column + "#" + index);
            if (portableDelivery === selected) portableCell = {...source, address: cell.address, raw: cell.value};
            return "";
        });
    };
    drawPortableSources();
}
