// Preserve the profile wire format and the handoff freshness check.
// Only trusted workbook entries become choices, in the original file order.
const sheetJobs = new Map();
function updateSheets(id, preferred = null) {
    const target = byId(id + "-sheets");
    const files = [...byId(id).files];
    const token = {};
    sheetJobs.set(id, token);
    target.replaceChildren();
    target.hidden = true;
    const binding = byId(id + "Sheet");
    const values = files.map(() => null);
    function sync() {
        binding.value = values.length > 1 ? JSON.stringify(values) : values[0] ?? "";
    }
    sync();
    token.done = (async () => {
        for (const [index, file] of files.entries()) {
            if (sheetJobs.get(id) !== token) return;
            if (!/\.xlsx$/i.test(file.name)) continue;
            let names;
            try {
                if (file.size > limit) throw new Error("SELECT_TABLE");
                const bytes = await file.arrayBuffer();
                if (sheetJobs.get(id) !== token) return;
                const workbook = await openWorkbook(new Uint8Array(bytes));
                names = workbook.sheets.map(sheet => sheet.getAttribute("name"));
                if (!names.length || names.some(name => !name) || new Set(names).size !== names.length)
                    throw new Error("INVALID_XLSX");
            } catch (error) {
                if (sheetJobs.get(id) !== token) return;
                target.hidden = false;
                token.error = error.message === "SELECT_TABLE" ? error.message : "INVALID_XLSX";
                target.append(document.createTextNode(file.name + " · " + text(token.error)));
                return;
            }
            if (sheetJobs.get(id) !== token) return;
            const label = document.createElement("label");
            const title = document.createElement("span");
            title.dataset.msg = id + "Sheet";
            title.textContent = text(title.dataset.msg);
            const select = document.createElement("select");
            select.id = id + "-sheet-" + index;
            select.add(new Option("—", ""));
            select.required = true;
            for (const name of names) select.add(new Option(name, name));
            const choice = preferred?.[index];
            select.value = names.includes(choice) ? choice : !choice && names.length === 1 ? names[0] : "";
            values[index] = select.value || null;
            sync();
            select.onchange = () => {
                values[index] = select.value || null;
                sync();
                binding.dispatchEvent(new Event("input"));
            };
            label.append(title, (index + 1) + " · " + file.name, select);
            target.append(label);
            target.hidden = false;
        }
    })();
}

function restoreSheets(selection) {
    updateSheets("source", [selection?.sourceSheet]);
    updateSheets("right", selection?.rightSheets);
}
async function awaitSheets() {
    const jobs = [...sheetJobs.values()];
    await Promise.all(jobs.map(job => job.done));
    for (const job of jobs) if (job.error) throw new Error(job.error);
}
