"use strict";

// The source workspace and the standards workspace may open different
// projects. Keep the text, notes and decisions of each project separate.
const AuditPDF = (() => {
    let panel, project = "", activeStandard, generation = 0;
    const reports = new Map();
    const get = () => reports.get(project) || null;
    const set = data => {
        if(project && data.project!==project)throw Error("project");
        reports.set(project,data);
    };
    let queue = Promise.resolve();
    const label = () => document.documentElement.lang;
    const isPdf = name => /[.]pdf$/i.test(name);
    function select(name) {
        if (project === name) return;
        if (!project && (!get() || get().project === name)) {
            if (get()) {
                reports.set(name,get());
                reports.delete("");
            }
            project = name;
        } else {
            generation++;
            project = name;
            // The Standard file is a reusable set of rules. Only the project
            // data, original PDF cache and folder permissions are scoped.
            panel.clear();
            const selected = activeStandard;
            if (selected) run(() => panel.applyStandard(selected),selected.file);
        }
        panel.refresh();
    }
    function error(file) {
        byId("pdf-intake-status").textContent = file + " · " + (label() === "ru"
            ? "Не удалось проверить теги. Откройте проверку PDF и сверьте файл и правила класса."
            : "Could not check tags. Open the PDF review and check the file and class rules.");
    }
    function run(fn, file) {
        const version = generation;
        queue = queue.then(async () => {
            if (generation !== version) return;
            try { await fn(); }
            catch { if (version === generation) error(file); }
        });
        return queue;
    }
    function mount(onLinks) {
        panel = EDWallPDF.mount({module:"Audit",host:byId("pdf-check"),language:label,
            standard:() => activeStandard,project:() => project,get,set,onLinks});
        byId("lang").addEventListener("change", () => panel.refresh());
    }
    function publication(pub,name) {
        activeStandard = null;
        select(name);
        activeStandard = pub;
        byId("pdf-intake-status").textContent = "";
        if (pub) return run(() => panel.applyStandard(pub),pub.file);
    }
    function file(file,revision,name) {
        if (!file || !isPdf(file.name)) return;
        if (name && name !== project) select(name);
        byId("pdf-intake-status").textContent = "";
        return run(async () => {
            if (file.size > 128 * 1024 * 1024) throw Error("limit");
            const version = generation;
            const bytes = new Uint8Array(await file.arrayBuffer());
            if (generation === version) await panel.scan({name:file.name,revision,bytes});
        }, file.name);
    }
    function delivery(sources,receipt) {
        select(receipt.stream.project);
        const files = receipt.sources.filter(item => isPdf(item.path));
        if (!files.length) return;
        byId("pdf-intake-status").textContent = "";
        for (const item of files) {
            run(async () => {
                // PDF readers may transfer their buffer. Keep the registered original intact.
                const bytes = sources.originals.get(item.sha256).slice();
                await panel.scan({name:item.path,revision:item.originalRevision,sha256:item.sha256,bytes});
            },item.path);
        }
        return queue;
    }
    return {mount,publication,file,delivery};
})();
