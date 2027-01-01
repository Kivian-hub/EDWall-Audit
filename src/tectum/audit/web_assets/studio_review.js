"use strict";

// Presentation of the authenticated, pinned E16 record. Never derive approval from a check.
function reviewStudio() {
    const tools = byId("studio-filters"), search = byId("studio-find"), sheet = byId("studio-inspector");
    const enabled = () => document.documentElement.dataset.interface === "studio";
    const tr = (en, ru) => document.documentElement.lang === "ru" ? ru : en;
    const value = row => row.targetId ?? [row.value, row.unit].filter(Boolean).join(" ");
    let owner, filter = "all", rows = [], anchor;
    function close() {
        anchor?.closest("tr")?.removeAttribute("data-active");
        sheet.hidden = true;
        sheet.replaceChildren();
        anchor = null;
    }
    function back() {
        const previous = anchor;
        close();
        previous?.focus();
    }
    sheet.onkeydown = event => { if (event.key === "Escape") back(); };
    function clear() {
        close();
        rows = [];
        filter = "all";
        search.value = "";
        tools.hidden = true;
        owner = null;
    }
    function filtered() {
        return enabled() && (filter !== "all" || !!search.value.trim());
    }
    function apply() {
        close();
        const query = search.value.trim().toLowerCase();
        let count = 0;
        for (const row of rows) {
            row.element.hidden = (filter !== "all" && row.state !== filter) || !row.text.includes(query);
            if (!row.element.hidden) count++;
            if (row.element.hidden && marked.delete(row.item.index)) row.input.checked = false;
            row.input.disabled = !row.allowed || filtered() || !row.item.eligible;
        }
        for (const button of tools.querySelectorAll("button")) {
            button.setAttribute("aria-pressed", String(filter === button.value));
        }
        byId("studio-count").textContent = count + " / " + rows.length + (filtered()
            ? tr(" · Clear filters to review the whole revision", " · Сбросьте фильтры для решения по всей редакции") : "");
        byId("e16-review").hidden = !rows.some(row => row.allowed) || filtered();
        if (filtered()) byId("source-documents").hidden = true;
        else renderLinks();
    }
    function change(mode) {
        filter = mode;
        if (filter === "all") search.value = "";
        apply();
        renderInspection();
    }
    search.oninput = () => { apply(); renderInspection(); };
    document.addEventListener("keydown", event => {
        if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey ||
            !(event.ctrlKey || event.metaKey) || event.code !== "KeyK" || tools.hidden ||
            document.querySelector("dialog[open]")) return;
        event.preventDefault();
        search.focus();
        search.select();
    });
    function inspect(row) {
        if (busy || row.element.hidden || !row.element.isConnected || selected !== owner) return;
        close();
        anchor = row.button;
        row.element.dataset.active = "";
        sheet.hidden = false;
        const dismiss = node("button", tr("Back to row", "К строке"));
        dismiss.type = "button";
        dismiss.onclick = back;
        sheet.append(node("h3", row.label), node("p", row.status), dismiss);
        // Compare only visible observations with exactly the same object and property / relationship.
        const peers = rows.filter(other => !other.element.hidden && other.key === row.key);
        studioPair(sheet, peers.map(other => {
            const {item, check, original} = other;
            const action = node("button", local("Original") + " " + (item.index + 1));
            action.type = "button";
            action.onclick = () => {
                if (action.isConnected && selected === owner && !other.element.hidden) original.click();
            };
            return {label:[check?.documentId || sourceLabel(selected.observationsPin.packageId),
                check?.documentRevision || selected.observationsPin.revision, other.status].join(" · "),
                value:value(item.candidate), address:check?.locator || item.sourceLocator, action};
        }));
        sheet.focus();
    }
    function begin(record) {
        close();
        if (!enabled() || !record) { clear(); return; }
        if (record !== owner) clear();
        owner = record;
        rows = [];
        tools.hidden = false;
        search.placeholder = tr("Object, property or value", "Объект, свойство или значение");
        search.setAttribute("aria-label", search.placeholder);
        for (const button of tools.querySelectorAll("button")) button.remove();
        const states = {all:tr("All", "Все"), issue:tr("Needs attention", "Требуют проверки"),
            checked:local("checked"), approved:tr("Approved", "Согласовано")};
        for (const [mode, title] of Object.entries(states)) {
            const button = node("button", title);
            button.value = mode;
            button.type = "button";
            button.onclick = () => change(mode);
            tools.insertBefore(button, search);
        }
    }
    function add(element, item, check, input, allowed, original) {
        if (!owner) return;
        const approved = owner.decision?.approved.includes(item.index);
        const state = approved ? "approved" : item.eligible ? "checked" : "issue";
        const label = element.cells[1].textContent + " · " + element.cells[2].textContent;
        const status = approved ? tr("Approved", "Согласовано") :
            check?.outcome === "conflict" ? local("Conflicting sources") : element.cells[4].textContent;
        element.cells[4].textContent = status;
        element.cells[4].className = "studio-state";
        element.dataset.result = state === "issue" ? "issue" : "ok";
        const button = node("button", element.cells[1].textContent);
        button.type = "button";
        const text = [label, item.candidate.objectId, item.candidate.propertyId, value(item.candidate),
            check?.documentId, status].join(" ").toLowerCase();
        const row = {element,item,check,input,allowed,original,button,label,status,state,text,key:JSON.stringify(item.key)};
        rows.push(row);
        button.onclick = () => inspect(row);
        element.cells[1].replaceChildren(button);
    }
    return {begin, add, filtered, finish() { if (owner) apply(); }};
}
