"use strict";

let portableSources = new PortableSources();
let portableDelivery = null;
let portableCell = null;
let portableSourceStatus = null;
let portableSourceBusy = false;

function portableNode(tag, textValue) {
    const node = document.createElement(tag);
    node.textContent = textValue;
    return node;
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
            portableCell = null;
            drawPortableSources();
        };
        tr.insertCell().append(button);
        for (const value of [row.stream.context.supplier, row.stream.context.scope, row.mode]) {
            tr.insertCell().textContent = value;
        }
    }
    if (!portableSources.deliveries.length) {
        const cell = list.insertRow().insertCell();
        cell.colSpan = 4;
        cell.className = "empty-state";
        cell.textContent = text("noDeliveries");
    }
    if (!portableDelivery) return;
    const receipt = portableSources.receipt(portableDelivery);
    const head = portableDelivery.stream.revisions.at(-1);
    byId("intake-head").textContent = [
        receipt.stream.project, receipt.stream.discipline, receipt.stream.stage, receipt.revision, receipt.sha256,
    ].join(" · ");
    byId("intake-basis").textContent = text("sourceHead") + " · " + head.revision + " / " +
        text("sourceBase") + " · " + receipt.fullBase.revision;
    byId("intake-history").replaceChildren(...portableDelivery.stream.revisions.map(row =>
        portableNode("li", row.revision + " · " + row.mode)));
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

async function sourceAction(fn) {
    if (portableSourceBusy) return;
    portableSourceBusy = true;
    portableSourceStatus = {text: "loading"};
    drawPortableSources();
    try {
        portableSourceStatus = {text: await fn(), tone: "ok"};
    } catch (error) {
        portableSourceStatus = {text: error.message, tone: "error"};
    } finally {
        portableSourceBusy = false;
        drawPortableSources();
    }
}

function initializePortableSources() {
    for (const page of ["sources", "reconciliation", "preview"]) {
        byId("workspace-" + page).onclick = () => {
            for (const item of ["sources", "reconciliation", "preview"]) {
                byId(item + "-page").hidden = page !== item;
                byId("workspace-" + item).setAttribute("aria-pressed", String(page === item));
            }
        };
    }
    const tree = byId("intake-folder");
    const individual = byId("intake-files");
    tree.onchange = () => { if (tree.files.length) individual.value = ""; };
    individual.onchange = () => { if (individual.files.length) tree.value = ""; };
    byId("intake-register").onclick = () => sourceAction(async () => {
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
        portableCell = null;
        return result.repeated ? "sourceRepeated" : "sourceRegistered";
    });
    byId("intake-save").onclick = () => saveFile("audit-source-project.json", portableSources.transfer());
    byId("intake-open").onclick = () => sourceAction(async () => {
        const replacement = await PortableSources.restore(byId("intake-project").files[0]);
        portableSources = replacement;
        portableDelivery = replacement.deliveries.at(-1) ?? null;
        portableCell = null;
        return "sourceOpened";
    });
    byId("intake-receipt").onclick = () => saveFile("delivery-receipt.json", portableSources.receipt(portableDelivery));
    byId("intake-raw").onclick = () => saveFile("delivery-descriptor.json", portableDelivery.raw, "application/octet-stream");
    byId("intake-rows").onclick = () => saveFile("delivery-rows.json", portableDelivery.rows);
    byId("intake-cell").onsubmit = event => {
        event.preventDefault();
        sourceAction(async () => {
            const selected = portableDelivery;
            const source = selected.members.get(byId("intake-cell-source").value);
            const path = source.path.split("/").at(-1);
            const file = new File([portableSources.originals.get(source.sha256)], path);
            const column = byId("intake-cell-column").value;
            const index = Number(byId("intake-cell-row").value);
            const table = await readInput(file, byId("intake-cell-sheet").value);
            const cell = table.rows.find(row => row.index === index)?.cells.get(column);
            sourceRequire(cell, "CELL_NOT_FOUND", column + "#" + index);
            if (portableDelivery === selected) portableCell = {...source, address: cell.address, raw: cell.value};
            return "";
        });
    };
    drawPortableSources();
}
