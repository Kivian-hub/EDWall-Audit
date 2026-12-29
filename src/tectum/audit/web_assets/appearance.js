// Both editions share display preferences only. No work data is stored here.
function appearanceLabels() {
    const ru = document.documentElement.lang === "ru";
    document.getElementById("interface-label").textContent = ru ? "Интерфейс" : "Interface";
    document.getElementById("theme-label").textContent = ru ? "Тема" : "Theme";
    const names = ru ? ["Системная", "Светлая", "Тёмная"] : ["System", "Light", "Dark"];
    const theme = document.getElementById("theme");
    names.forEach((name, index) => { theme.options[index].textContent = name; });
    for (const link of document.querySelectorAll(".server-shell nav a, #signed-out a, #preview-signin a")) {
        const prefs = new URLSearchParams({
            lang: document.documentElement.lang, ui: document.documentElement.dataset.interface, theme: theme.value
        });
        link.search = prefs.toString();
    }
}

function bindAppearance() {
    const root = document.documentElement;
    const query = new URLSearchParams(location.search);
    const dark = window.matchMedia("(prefers-color-scheme: dark)");
    function preference(id, param, key, fallback, apply) {
        const field = document.getElementById(id);
        const values = Array.from(field.options, option => option.value);
        const linked = query.get(param);
        let stored;
        try { stored = localStorage.getItem(key); } catch { /* Storage may be blocked on file URLs. */ }
        field.value = values.includes(linked) ? linked : values.includes(stored) ? stored : fallback;
        // Distinguish an explicit choice from the default on a first standalone visit.
        if (values.includes(stored)) field.dataset.chosen = "true";
        function change() {
            field.dataset.chosen = "true";
            apply(field.value);
            try { localStorage.setItem(key, field.value); } catch { /* Keep this tab working. */ }
        }
        field.addEventListener("change", change);
        if (values.includes(linked)) change();
        else apply(field.value);
    }
    preference("interface", "ui", "edwall.interface.v1", "atlas", value => {
        root.dataset.interface = value;
    });
    function applyTheme(value) {
        root.dataset.theme = value === "auto" ? (dark.matches ? "dark" : "light") : value;
    }
    preference("theme", "theme", "auditTheme", "auto", applyTheme);
    dark.addEventListener("change", () => applyTheme(document.getElementById("theme").value));
    appearanceLabels();

    // Only forward the display controls, never other parameters or a token.
    document.addEventListener("change", event => {
        if (event.target.matches("header select")) appearanceLabels();
    });
    const jump = document.getElementById("jump-filter");
    const search = document.getElementById("key-filter") || document.getElementById("search");
    if (!search) return;
    function focusSearch() {
        if (jump) document.getElementById("workspace-reconciliation").click();
        search.focus();
        search.select();
    }
    if (jump) jump.addEventListener("click", focusSearch);
    search.setAttribute("aria-keyshortcuts", "Control+k Meta+k");
    document.addEventListener("keydown", event => {
        if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey) return;
        if (!(event.ctrlKey || event.metaKey) || event.code !== "KeyK") return;
        if (document.querySelector("dialog[open]") || search.disabled || (!jump && !search.getClientRects().length)) return;
        event.preventDefault();
        focusSearch();
    });
}
