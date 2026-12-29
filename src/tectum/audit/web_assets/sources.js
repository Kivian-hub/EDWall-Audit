"use strict";

let deliveries = [], adapters = [], intake = null, chain = null, cellEvidence = null, deliveryId = null;
let cellRequest = 0;
let pdfPanel;
const reviewedPdfs = new Set();

// Read exactly the authorized original. A failed PDF check cannot undo
// registration or make the rest of the delivery disappear.
async function checkDeliveryPdfs(receipt, current) {
    const panel = pdfPanel;
    if (!receipt || !panel) return;
    const valid = () => current === generation && panel === pdfPanel;
    const unread = [];
    for (const item of receipt.sources) {
        if (!valid()) return;
        if (!/[.]pdf$/i.test(item.path)) continue;
        const key = JSON.stringify([item.path,item.originalRevision,item.sha256]);
        if (reviewedPdfs.has(key)) continue;
        try {
            const response = await auditRequest("/api/sources/" + receipt.id +
                "/original?source=" + encodeURIComponent(item.id));
            if (!response.ok) throw Error("REQUEST_FAILED");
            const bytes = new Uint8Array(await response.arrayBuffer());
            if (!valid()) return;
            await panel.scan({name:item.path,revision:item.originalRevision,sha256:item.sha256,bytes});
            if (!valid()) return;
            reviewedPdfs.add(key);
        } catch {
            unread.push(item.path);
        }
    }
    if (valid()) byId("delivery-pdf-status").textContent = unread.length ?
        (document.documentElement.lang === "ru" ? "Не удалось проверить теги в PDF. " :
            "Could not check tags in PDF. ") + unread.join(", ") : "";
}

function clearCellEvidence() {
    cellRequest++;
    cellEvidence = null;
    byId("cell-evidence").textContent = "";
}

function deliveryMode(mode) {
    return label(mode === "full" ? "Full delivery" : "Changes");
}

function sourceKind(kind) {
    return label(kind === "folder" ? "Folder" : "SQLite database");
}

function resetSources() {
    pdfPanel?.destroy();
    pdfPanel = null;
    reviewedPdfs.clear();
    byId("delivery-pdf-status").textContent = "";
    deliveries = adapters = [];
    intake = chain = cellEvidence = deliveryId = null;
    for (const id of ["source-descriptor", "cell-column", "cell-sheet"]) byId(id).value = "";
}

function optionsFor(id, values) {
    const select = byId(id);
    const prior = select.value;
    select.replaceChildren(...values.map(([value, caption]) => {
        const item = namedNode("option", caption);
        item.value = value;
        return item;
    }));
    if (values.some(([value]) => value === prior)) select.value = prior;
}

function drawSources() {
    if (session && ["reader","operator"].includes(session.role)) {
        pdfPanel ??= EDWallPDF.mount({module:"Audit",host:byId("delivery-pdf"),
            language:()=>document.documentElement.lang,project:()=>session.project});
        pdfPanel.refresh();
    }
    byId("source-intake").hidden = session?.role !== "operator";
    byId("source-details").hidden = !intake;
    optionsFor("source-adapter", adapters.map(item => [item.id, item.id + " · " + sourceKind(item.kind)]));
    byId("source-register").disabled = adapters.length === 0;
    const table = byId("deliveries");
    table.replaceChildren();
    for (const entry of deliveries) {
        const row = table.insertRow();
        const button = namedNode("button", entry.revision);
        button.dataset.delivery = entry.id;
        button.setAttribute("aria-pressed", String(entry.id === deliveryId));
        button.onclick = action(async () => {
            clearCellEvidence();
            deliveryId = entry.id;
            intake = chain = cellEvidence = null;
            drawSources();
            await refreshSources();
        });
        row.insertCell().append(button);
        for (const field of ["supplier", "mode", "discipline", "stage"]) {
            row.insertCell().textContent = field === "mode" ? deliveryMode(entry.mode) : entry[field];
        }
    }
    if (!deliveries.length) {
        const empty = table.insertRow().insertCell();
        empty.colSpan = 5;
        empty.textContent = label("No deliveries");
    }
    byId("delivery-head").textContent = intake ? [intake.revision, deliveryMode(intake.mode), intake.sha256,
        intake.origin && [intake.origin.actor, intake.origin.adapter, sourceKind(intake.origin.kind)].join(" · ")].filter(Boolean).join(" · ") : "";
    byId("delivery-references").textContent = intake ? [
        label("Previous") + " · " + (intake.previous?.revision ?? "—"),
        label("Full basis") + " · " + intake.fullBase.revision,
        label("Chain head") + " · " + (chain?.revisions.find(item => item.id === chain.head)?.revision ?? "—"),
    ].join(" / ") : "";
    const descriptor = byId("descriptor-download");
    descriptor.onclick = action(()=>auditDownload(descriptor));
    descriptor.hidden = !intake;
    if (intake) descriptor.href = "/api/sources/" + intake.id + "/descriptor";
    else descriptor.removeAttribute("href");
    byId("delivery-history").replaceChildren(...(chain?.revisions ?? []).map(item =>
        namedNode("li", item.revision + " · " + deliveryMode(item.mode))));
    byId("delivery-originals").replaceChildren(...(intake?.sources ?? []).map(source => {
        const li = document.createElement("li");
        const link = namedNode("a", source.path);
        link.href = "/api/sources/" + intake.id + "/original?source=" + encodeURIComponent(source.id);
        link.onclick = action(()=>auditDownload(link));
        link.dataset.source = source.id;
        li.append(link, namedNode("p", source.originalRevision + " · " + source.sha256));
        return li;
    }));
    byId("source-cell").hidden = !intake?.sources.length;
    optionsFor("cell-source", (intake?.sources ?? []).map(source => [source.id, source.id]));
    byId("cell-evidence").textContent = cellEvidence ? [cellEvidence.originalRevision, cellEvidence.address,
        cellEvidence.raw ?? "—", cellEvidence.sha256].join(" · ") : "";
}

async function refreshSources() {
    const current = generation;
    const requested = deliveryId;
    const list = await api("sources");
    const allowed = session?.role === "operator" ? await api("sources/adapters") : [];
    const details = requested ? await api("sources/" + requested) : null;
    const history = requested ? await api("sources/" + requested + "/history") : null;
    if (current !== generation || requested !== deliveryId) return;
    deliveries = list;
    adapters = allowed;
    intake = details;
    chain = history;
    draw();
    await checkDeliveryPdfs(details,current);
}

function initSources() {
    byId("source-refresh").onclick = action(refreshSources);
    byId("source-register").onclick = action(async () => {
        const adapter = byId("source-adapter").value;
        const file = byId("source-descriptor").files[0];
        if (!adapter) throw new Error("Select an adapter");
        if (!file) throw new Error("Select a local file");
        if (file.size > 1048576) throw new Error("INVALID_BODY_SIZE");
        const current = generation;
        const result = await api("sources", {adapter, descriptor: bytesToBase64(new Uint8Array(await file.arrayBuffer()))});
        if (current !== generation) return;
        deliveryId = result.id;
        cellEvidence = null;
        notice(result.repeated ? "Delivery repeated" : "Delivery registered");
        await refreshSources();
    });
    byId("source-cell").addEventListener("input", clearCellEvidence);
    byId("source-cell").onsubmit = action(async () => {
        clearCellEvidence();
        notice("");
        const request = cellRequest;
        const current = generation;
        const requested = deliveryId;
        const query = new URLSearchParams({
            source: byId("cell-source").value,
            row: byId("cell-row").value,
            column: byId("cell-column").value,
            sheet: byId("cell-sheet").value,
        });
        let result;
        try {
            result = await api("sources/" + requested + "/cell?" + query);
        } catch (error) {
            if (request !== cellRequest || current !== generation || requested !== deliveryId) return;
            if (error.message.startsWith("CELL_NOT_FOUND:")) throw new Error("CELL_NOT_FOUND");
            throw error;
        }
        if (request !== cellRequest || current !== generation || requested !== deliveryId) return;
        cellEvidence = result;
        drawSources();
    });
}
