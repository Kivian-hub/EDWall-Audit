"use strict";

function initializeModelInbox() {
    Object.assign(en, {
        modelWaiting: "Waiting for the 3D workbook…", modelBusy: "Checking and reconciling the 3D register…",
        modelReceived: "Reconciled tag counts. No costs assumed.", modelCost: "Reconciled actual costs.",
        modelInvalid: "3D transfer rejected. Check the workbook, hash, scope and row count.",
        modelTag: "Rejected. The register needs a unique, nonblank Tag per row (up to 4,096 characters).",
        modelWorksError: "Costs were not applied. Check the CSV headers, unique work_id, amount and currency. The previous result remains.",
        modelTimeout: "3D transfer unavailable. Send again from a verified local 3D copy.",
    });
    Object.assign(ru, {
        modelChecksums: "Источник и контрольная сумма файла",
        modelHeading: "3D · Реестр тегов", modelWaiting: "Ожидание файла из 3D…",
        modelBusy: "Проверка и сверка реестра 3D…", modelReceived: "Сверено количество тегов. Стоимости не заданы.",
        modelCost: "Сверены фактические стоимости.", modelWorks: "Сверить фактические стоимости (CSV)",
        modelCount: "Снова посчитать теги", modelSave: "Сохранить Model.xlsx", modelSource: "Сохранить CSV с количеством",
        modelHint: "Один тег — одна единица. Для сверки стоимости выберите CSV со столбцами work_id, cost, currency. Значения work_id должны точно совпадать с Tag. Перед сменой сохраните замечания.",
        modelInvalid: "Передача из 3D отклонена. Проверьте файл, хеш, область и число строк.",
        modelTag: "Отклонено. Для каждой строки нужен уникальный непустой Tag длиной до 4096 символов.",
        modelWorksError: "Стоимость не применена. Проверьте заголовки CSV, уникальность work_id, суммы и валюты. Предыдущий результат сохранён.",
        modelTimeout: "Передача недоступна. Повторите из проверенной локальной копии 3D.",
    });
    const field = name => byId("model-" + name);
    const scopeLabel = byId("scope").closest("label");
    const scopeHome = document.createComment("scope");
    scopeLabel.before(scopeHome);
    let loaded, busy = false, notice, port, timer;
    function paint() {
        field("panel").hidden = !notice;
        field("options").hidden = !loaded;
        if (loaded && scopeLabel.parentElement !== field("checksum").parentElement) {
            field("checksum").after(scopeLabel);
        } else if (!loaded && scopeHome.nextSibling !== scopeLabel) {
            scopeHome.after(scopeLabel);
        }
        for (const id of ["works", "count"]) field(id).disabled = busy;
        status("model-status", notice);
        field("reference").textContent = loaded ? ["Model.xlsx", text("tagCount") + " · " + loaded.count,
            loaded.standard?.revision].filter(Boolean).join(" · ") : "";
        field("checksum").textContent = loaded ? [loaded.scope, "SHA-256 " + loaded.sha256].join(" · ") : "";
    }
    function show(key, error = false) {
        notice = key ? {text: key, step: key === "modelWorksError" ? "checkCosts" : "transferModel",
            tone: error ? "error" : busy ? "" : "ok"} : null;
        paint();
    }
    function choose(id, file) {
        const files = new DataTransfer();
        files.items.add(file);
        byId(id).files = files.files;
    }
    const projectField = byId("std-project");
    const selectedProject = () => projectField.value.trim();
    function commit(model, works, {result, sourceFile, restored: profile}, asOf) {
        if (model.project && !selectedProject()) {
            projectField.value = model.project;
            projectField.dispatchEvent(new Event("input"));
            projectField.dispatchEvent(new Event("change"));
        }
        const settings = {format: "audit-portable-profile-1", scope: model.scope, asOf, ...profile};
        const saved = new File([JSON.stringify(settings)], "3D-profile.json", {type: "application/json"});
        invalidate();
        byId("scope").value = model.scope;
        byId("asOf").value = asOf;
        choose("source", sourceFile);
        choose("right", model.file);
        choose("profile", saved);
        loaded = model;
        if (!works) loaded.countFile = sourceFile;
        restored = settings;
        restoreSheets(settings.inputSelection);
        byId("rightSheet").value = "Tag Register";
        documentLinks.bind(result, model);
        report = result;
        handover.bind(handover.snapshot());
        byId("filter").value = "all";
        byId("key-filter").value = "";
        runMessage = report.calculation.approvalBlocked ? {text: "approvalBlocked", tone: "error"}
            : {text: "calculated", tone: "ok"};
        refresh();
    }
    async function apply(model, works, checkpoint) {
        if (checkpoint !== revision || activeRun || byId("run").disabled) return false;
        busy = true;
        setRunning(true);
        show("modelBusy");
        try {
            if (works && !/\.csv$/i.test(works.name)) throw new Error("modelWorksError");
            const asOf = new Date().toISOString();
            const {table, standard, count, scope, project} = model;
            const selected = selectedProject();
            if (selected && !sameModelProject(selected,project)) throw Error("modelInvalid");
            const staged = await reconcileAsync({model: {table, standard, count, works, project}, scope, asOf, inputs: []});
            if (checkpoint !== revision || !staged) return false;
            if (selected !== selectedProject()) throw Error("modelInvalid");
            if (!works && model.registry) {
                const permitted = new Set(staged.result.reconciliation.contributions.map(row => row.id));
                if (model.registry.events.some(entry => !permitted.has(entry.tag))) throw Error("modelInvalid");
            }
            commit(model, works, staged, asOf);
            busy = false;
            show(works ? "modelCost" : "modelReceived");
            return true;
        } catch (error) {
            if (checkpoint === revision) show(works ? "modelWorksError" :
                error.message === "modelTag" ? "modelTag" : "modelInvalid", true);
            return false;
        } finally {
            busy = false;
            if (checkpoint === revision) setRunning(false);
            paint();
        }
    }
    field("works").onchange = event => {
        const file = event.target.files[0];
        event.target.value = "";
        if (file && loaded && !busy) apply(loaded, file, revision);
    };
    field("count").onclick = () => { if (loaded && !busy) apply(loaded, null, revision); };
    field("save").onclick = () => saveFile("Model.xlsx", loaded.file, loaded.file.type);
    field("source").onclick = () => saveFile("Tag-counts.csv", loaded.countFile, "text/csv;charset=utf-8");
    for (const id of ["source", "right", "profile", "sourceSheet", "rightSheet", "scope", "asOf"]) {
        const input = byId(id);
        input.addEventListener(input.type === "file" ? "change" : "input", () => {
            loaded = notice = null;
            paint();
        });
    }
    byId("cancel-run").addEventListener("click", () => {
        if (busy) show(null);
    });
    const match = /^#edwall-3d=([a-f0-9]{32})$/.exec(location.hash);
    if (location.protocol !== "file:" || !match || window !== top) return {paint};
    const sender = window.opener;
    window.opener = null;
    history.replaceState(null, "", location.href.split("#")[0]);
    const nonce = match[1], checkpoint = revision;
    const clean = value => typeof value === "string" && value && value.trim() === value &&
        !/[\x00-\x1f\x7f]/.test(value);
    async function receive({data}) {
        clearTimeout(timer);
        port.onmessage = port.onmessageerror = null;
        const sha256 = typeof data?.sha256 === "string" && /^[0-9a-f]{64}$/.test(data.sha256) ? data.sha256 : "";
        let accepted = false;
        try {
            const {type, sender, receiver, count, bytes, standard, project} = data;
            const identified = Object.hasOwn(data, "project");
            if (type !== "edwall.portable.send.v1" || sender !== "3D" || receiver !== "Audit" ||
                data.nonce !== nonce || data.source !== "model" || Object.keys(data).length !== (identified ? 10 : 9) || Object.hasOwn(data,"documentLinks") || !sha256 ||
                (identified && (!clean(project) || project.length > projectField.maxLength)) ||
                (selectedProject() && !sameModelProject(selectedProject(),project)) ||
                !Number.isInteger(count) || count < 1 || count > 100000 ||
                !(bytes instanceof ArrayBuffer) || !bytes.byteLength || bytes.byteLength > limit ||
                (standard !== null && (!clean(standard.project) || !clean(standard.revision) ||
                Object.keys(standard).length !== 2))) throw new Error();
            // Older senders have no project field. Only open those in an empty workspace.
            const scope = selectedProject() || (project ?? (standard ? standard.project + "/" + standard.revision : "3D/" + sha256));
            const raw = new Uint8Array(bytes);
            if (scope.length > 512 || await shaBytes(raw) !== sha256) throw new Error();
            const file = new File([raw], "Model.xlsx",
                {type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"});
            const table = {name: file.name, sha256, ...await readWorksheet(raw, file.name, "Tag Register", true)};
            accepted = await apply({table, file, sha256, count, scope, standard, project}, null, checkpoint);
        } catch {
            if (checkpoint === revision) show("modelInvalid", true);
        } finally {
            port.postMessage({type: "edwall.portable.receipt.v1", nonce, sha256,
                count: accepted ? data.count : 0, status: accepted ? "received" : "rejected"});
            port.close();
        }
    }
    function abort() {
        clearTimeout(timer);
        port?.close();
        show("modelTimeout", true);
    }
    try {
        const channel = new MessageChannel();
        port = channel.port1;
        port.onmessage = receive;
        port.onmessageerror = abort;
        timer = setTimeout(abort, 30000);
        window.addEventListener("pagehide", () => { clearTimeout(timer); port.close(); }, {once: true});
        sender.postMessage({type: "edwall.portable.ready.v1", nonce, receiver: "Audit"}, "*", [channel.port2]);
        show("modelWaiting");
    } catch { abort(); }
    return {paint};
}
