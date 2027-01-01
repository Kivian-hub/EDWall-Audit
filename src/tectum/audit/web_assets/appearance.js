// Both editions share display preferences only. No work data is stored here.
function appearanceLabels() {
    const ru = document.documentElement.lang === "ru";
    document.getElementById("interface-label").textContent = ru ? "Интерфейс" : "Interface";
    document.getElementById("theme-label").textContent = ru ? "Тема" : "Theme";
    const density = document.getElementById("studio-density");
    if (density) {
        density.setAttribute("aria-label", ru ? "Плотность" : "Density");
        density.options[0].text = ru ? "Обычная" : "Regular";
        density.options[1].text = ru ? "Компактная" : "Compact";
    }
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

function updateLaunchOption(key,value) {
    const url=new URL(location.href);
    if (!url.searchParams.has(key)) return;
    url.searchParams.set(key,value);
    try { history.replaceState(history.state,"",url); } catch { /* File readers can restrict URL updates. */ }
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
            updateLaunchOption(param,field.value);
            apply(field.value);
            try { localStorage.setItem(key, field.value); } catch { /* Keep this tab working. */ }
        }
        field.addEventListener("change", change);
        if (values.includes(linked)) field.dataset.chosen = "true";
        apply(field.value);
    }
    const density = document.createElement("select");
    density.id = "studio-density";
    density.append(new Option("Regular", "regular"), new Option("Compact", "compact"));
    document.getElementById("theme").closest("label").after(density);
    function applyDensity() {
        density.hidden = root.dataset.interface !== "studio";
        if (density.hidden) delete root.dataset.density;
        else root.dataset.density = density.value;
    }
    preference("studio-density", "density", "edwall.studio.density.v1", "regular", applyDensity);
    preference("interface", "ui", "edwall.interface.v1", "atlas", value => {
        root.dataset.interface = value;
        applyDensity();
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

// Display only. Callers supply the current review's own evidence and permitted actions.
function studioPair(host, sources) {
    const pair = document.createElement("div");
    pair.className = "studio-pair";
    for (const {label, value, address, action} of sources) {
        const cell = document.createElement("div");
        for (const [tag, text] of [["small", label], ["strong", value || "—"], ["small", address]]) {
            const line = document.createElement(tag);
            line.textContent = text;
            cell.append(line);
        }
        if (action) cell.append(action);
        pair.append(cell);
    }
    host.append(pair);
}
