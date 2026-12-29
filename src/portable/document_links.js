"use strict";

// A link is scoped to one calculation or to one named standard review. In
// particular, a matching tag in two unrelated workbooks grants no access.
const AuditLinks = (() => {
    const L = globalThis.EDWallLinks;
    const language = () => document.documentElement.lang;
    const module = "Audit";
    const tagAt = (result, index) =>
        result.sourceAnchors?.[index]?.tag ?? result.reconciliation.contributions[index].id;
    function fromAnchors(result) {
        const refs = result.sourceAnchors?.filter(Boolean) || [];
        const project = refs[0]?.project;
        if (!project || refs.some(ref => ref.project !== project)) return null;
        // The source checksum identifies the workbook, not the referenced file.
        return L.addMany(L.empty(project), refs.map(ref => ({
            module, origin:"mention", document:ref.document, tag:ref.tag, revision:ref.revision,
            id:"Audit:source:" + ref.source + ":" + ref.cell, locator:ref.cell
        })));
    }
    function reconciliation() {
        const consent = byId("share-document-links");
        const host = byId("reconciliation-documents");
        let owner, model, state, ui;
        const get = () => state;
        function paint() {
            host.hidden = !owner;
            byId("share-document-choice").hidden = !state?.events.length;
            ui?.refresh();
        }
        function bind(result, incoming = null) {
            if (owner === result) return;
            ui?.destroy();
            owner = result;
            model = incoming;
            state = model?.registry ?? (result && fromAnchors(result));
            consent.checked = model?.shareLinks ?? !!model?.registry;
            ui = null;
            if (result) {
                const tags = new Set(result.reconciliation.contributions.map((_,i) => tagAt(result,i)));
                const prior = new Set(state?.events.map(row => row.id));
                const projects = new Set(result.sourceAnchors?.filter(Boolean).map(row => row.project));
                ui = L.mount({module,host,language,get,
                onFile:AuditPDF.file,
                set(next) {
                    if (result !== owner || (state && next.project !== state.project) ||
                        projects.size > 1 || (projects.size && !projects.has(next.project)) ||
                        next.events.some(event => !tags.has(event.tag) && !prior.has(event.id))) throw Error("project");
                    state = next;
                    if (model) model.registry = next;
                    handover.linksChanged();
                    byId("share-document-choice").hidden = !state.events.length;
                }});
            }
            paint();
        }
        consent.addEventListener("change", () => {
            if (model) model.shareLinks = consent.checked;
            handover.linksChanged();
        });
        function selected(result) {
            return consent.checked && owner === result ? state : null;
        }
        function merge(registry) {
            if (!owner || byId("reconciliation-page").hidden) return false;
            if (state && state.project !== registry.project) throw Error("project");
            const projects = new Set(owner.sourceAnchors?.filter(Boolean).map(row => row.project));
            if (projects.size > 1 || (projects.size && !projects.has(registry.project))) throw Error("project");
            const tags = owner.reconciliation.contributions.map((_,i) => tagAt(owner,i));
            const subset = L.select(registry,tags);
            if (!subset.events.length) throw Error("project");
            state = state ? L.merge(state,subset) : subset;
            if (model) model.registry = state;
            handover.linksChanged();
            paint();
            return true;
        }
        return {bind,paint,selected,merge};
    }

    function review({project,choose,change,host}) {
        const states = new Map();
        const get = () => {
            const name = project();
            return name ? states.get(name) ?? L.empty(name) : null;
        };
        function remember(state) {
            if (project() && state.project !== project()) throw Error("project");
            if (!project()) choose(state.project);
            states.set(state.project,state);
            change();
        }
        const ui = L.mount({module,host,language,get,set:remember,
            onFile:AuditPDF.file});
        // Keep the document version separate from the register revision. A
        // verified file has its own checksum, even when its revision is unknown.
        function checked(item,sha256,revision,author,note) {
            const state = L.add(get(), {module,origin:"manual",tag:item.tag,document:item.value,
                revision,sha256,author,locator:[item.sheet,item.cell].filter(Boolean).join("!")} );
            return L.decide(state,state.events.at(-1).id,"confirm",{module,author,note});
        }
        async function attach(packet) {
            const state = get();
            if (!state?.events.length) return;
            const subset = L.select(L.forHandover(state),packet.values.map(row => row.tag));
            if (subset.events.length) packet.documentLinks = await L.seal(subset);
            if (get() !== state) throw Error("changed");
        }
        async function backup() {
            return Promise.all(Array.from(states.values(), state => L.seal(state)));
        }
        async function read(list) {
            if (!Array.isArray(list)) throw Error("invalid");
            const next = new Map();
            for (const envelope of list) {
                const state = await L.open(envelope);
                if (next.has(state.project)) throw Error("duplicate");
                next.set(state.project,state);
            }
            return () => {
                states.clear();
                for (const [name,state] of next) states.set(name,state);
                if (states.size === 1 && !project()) choose(states.keys().next().value);
                ui.refresh();
            };
        }
        return {checked,attach,backup,read,hasAny:() => states.size > 0,
            merge(state) {
                const prior = get();
                remember(prior ? L.merge(prior,state) : L.validate(state));
                ui.refresh();
            },
            commit(state) { remember(state);ui.refresh(); }, refresh:ui.refresh, show:ui.show};
    }
    return {tagAt,reconciliation,review};
})();
