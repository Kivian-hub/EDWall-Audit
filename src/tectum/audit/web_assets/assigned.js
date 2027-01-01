"use strict";
let assignedRows = [], assignedGeneration = 0, assignedOwner = null;
const isAssigned = () => /^R\d{2}$/.test(session?.role || "");
const assignedText = (en, ru) => document.documentElement.lang === "ru" ? ru : en;
let assignedLoading = false;
function clearAssigned() {
    assignedLoading = false;
    assignedGeneration++;
    assignedRows = [];
    assignedOwner = null;
    byId("assigned-pin-status").textContent = "";
    byId("assigned-query").value = "";
    byId("assigned-list").replaceChildren();
    byId("assigned-list").hidden = false;
    byId("assigned-context").textContent = "";
}
function drawAssigned() {
    const active = isAssigned();
    byId("assigned").hidden = !active;
    document.querySelector(".server-shell nav").hidden = active;
    if (!active) return false;
    byId("workspace").hidden = byId("login").hidden = true;
    byId("logout").hidden = false;
    const technical = session.role === "R17" || session.role === "R16";
    byId("assigned-context").textContent = auditIdentity(session, session.role);
    byId("page-title").textContent = assignedText("Assigned records", "Доступные записи");
    byId("assigned-find").hidden = technical;
    byId("assigned-label").textContent = assignedText("Record or tag", "Запись или тег");
    byId("assigned-pin").textContent = assignedText("Save filter","Сохранить фильтр");
    byId("assigned-go").textContent = assignedText("Search", "Найти");
    byId("assigned-export").textContent = assignedText("Export permitted records", "Скачать разрешённые записи");
    const list = byId("assigned-list");
    if (assignedLoading) {
        const status = namedNode("p", assignedText("Loading available records…","Загрузка доступных записей…"));
        status.setAttribute("role","status");
        list.replaceChildren(status);
        return true;
    }
    const oldView=list.querySelector("section[data-open-report]");
    const remembered=oldView && {id:oldView.dataset.openReport,sha:oldView.dataset.sourceHash,
        groups:new Set([...oldView.querySelectorAll("details[open]")].map(el=>el.dataset.rowGroup))};
    list.replaceChildren();
    const views = document.createElement("section");
    const zoom=namedNode("select","");
    const zoomLabel=assignedText("Workspace zoom","Масштаб рабочей области");
    zoom.setAttribute("aria-label",zoomLabel);
    for(const factor of ["90","100","110","125","150","175","200"])zoom.append(new Option(factor+"%",factor));
    let factor="100";
    try{factor=localStorage.getItem("auditWorkScale")||factor;}catch{}
    zoom.value=factor;
    if(!zoom.value)zoom.value="100";
    list.style.zoom=zoom.value+"%";
    zoom.onchange=()=>{
        list.style.zoom=zoom.value+"%";
        try{localStorage.setItem("auditWorkScale",zoom.value);}catch{}
    };
    list.append(wfField(zoomLabel,zoom));
    const open = namedNode("button", assignedText("Reports and charts","Отчёты и диаграммы"));
    open.onclick = action(() => openAnalytics(views));
    if (!/^R(?:1[89]|2[0-4])$/.test(session.role)) {
        list.append(open, views);
        if(remembered)action(()=>openAnalytics(views,remembered))();
    }
    if (typeof renderAssignedAdmin === "function") renderAssignedAdmin(list, refreshAssigned);
    if (!assignedRows.length) list.append(namedNode("p", assignedText("No records to display.", "Нет доступных записей.")));
    appendAssignedCards(list);
    return true;
}
function appendAssignedCards(list) {
    const terms = assignmentTerms;
    for (const {ref, fields} of assignedRows) {
        const card = document.createElement("details");
        card.append(namedNode("summary", [fields.id, fields.revision].filter(Boolean).join(" · ")));
        for (const [key, value] of Object.entries(fields)) {
            if (key === "correspondence" || key === "position") continue;
            const label=fields.object_type==="control_sheet"&&key==="status" ?
                assignedText("Status at registration","Статус при регистрации") : terms.field(key);
            const row = namedNode("p", label + " · " + terms.value(key,value));
            row.className = "assigned-field";
            card.append(row);
        }
        if (["control_sheet","submission","technical","correction","findings","supply","ds_enquiry","sheet_register","sheet_row"].includes(fields.object_type)) {
            const events = document.createElement("section");
            const show = namedNode("button", assignedText("Review history","История проверки"));
            show.onclick = action(async () => {
                const current = assignedGeneration;
                events.replaceChildren();
                const rows = await api("assigned?action=history&ref=" + ref);
                if (current !== assignedGeneration) return;
                if (!rows.length) events.append(namedNode("p", assignedText("No events yet","Событий пока нет")));
                for (const e of rows) {
                    const entry = document.createElement("details");
                    entry.append(namedNode("summary", [e.actor,terms.operation(e.action,fields.object_type),terms.value("status",e.status),e.revision,e.at].filter(Boolean).join(" · ")));
                    entry.append(namedNode("p", [e.id,e.parent,e.reason,e.sourceSha256,e.reportSha].filter(Boolean).join(" · ")));
                    for (const r of e.lines || []) entry.append(namedNode("p",
                        [r.line,r.tag,assignedText("Sheet ","Лист ")+r.page,r.errors.map(code=>controlError(code)).join(", ")||assignedText("Passed","Проверка пройдена")].join(" · ")));
                    if (e.finding) entry.append(namedNode("p", [e.finding.id,e.finding.rule,
                        e.finding.expected,e.finding.source,e.finding.location].join(" · ")));
                    if (e.package) entry.append(namedNode("p", e.package));
                    for (const link of e.links || []) {
                        entry.append(namedNode("p", [link.row,link.tag,link.source,link.current.document,
                            assignedText("Revision and sheet","Редакция и лист"),
                            link.original.revision + " / " + link.original.page + " → " +
                            link.current.revision + " / " + link.current.page].join(" · ")));
                    }
                    events.append(entry);
                }
                if (fields.object_type === "technical") {
                    const data = await api("assigned/comparison",{ref});
                    if (current !== assignedGeneration) return;
                    events.append(namedNode("h3",[data.tag,data.attribute,data.label].join(" · ")),
                        namedNode("p",[data.globalId,assignedText("Model","Модель"),data.model].join(" · ")));
                    for (const v of data.documents) events.append(namedNode("p",
                        [v.number+"@"+v.revision,assignedText("Sheet ","Лист ")+v.page,v.value,v.fragment,v.sha256].join(" · ")));
                }
                if (fields.object_type === "control_sheet" && rows.some(e=>e.action==="review")) {
                    const button = namedNode("button", assignedText("Download review PDF","Скачать протокол PDF"));
                    button.onclick = action(async () => {
                        const packet = await api("assigned/control",{ref, action:"report"});
                        if (current !== assignedGeneration) return;
                        const data = Uint8Array.from(atob(packet.artifacts.pdf), c=>c.charCodeAt(0));
                        const url = URL.createObjectURL(new Blob([data],{type:"application/pdf"}));
                        const link = document.createElement("a");
                        link.href = url;
                        link.download = packet.event.number + "_R" + packet.event.revision + ".pdf";
                        link.click();
                        setTimeout(()=>URL.revokeObjectURL(url),30000);
                    });
                    events.append(button);
                }
            });
            card.append(show,events);
        }
        if (fields.position) {
            const id = document.createElement("input");
            id.placeholder = assignedText("Position ID", "ID позиции");
            id.setAttribute("aria-label", id.placeholder);
            const show = namedNode("button", assignedText("View position", "Открыть позицию"));
            const data = document.createElement("section");
            id.oninput = () => data.replaceChildren();
            show.onclick = action(async () => {
                data.replaceChildren();
                const stamp = assignedGeneration;
                const p = await api("assigned/position", {ref, id: id.value.trim()});
                if (stamp !== assignedGeneration || p.id !== id.value.trim()) return;
                data.append(namedNode("h3", [p.project, p.id, p.tag, p.equipment].join(" · ")),
                    namedNode("p", [p.module, p.discipline, p.GlobalId].join(" · ")));
                for (const [slot, field] of Object.entries(p.fields)) {
                    const section = document.createElement("details");
                    section.append(namedNode("summary", [slot, field.label, field.value].join(" · ")),
                        namedNode("p", [field.document, field.revision, assignedText("Page ", "Лист ")+field.page,
                            field.address, field.decision, field.propertyId, field.sha256].filter(Boolean).join(" · ")));
                    if (!field.linked) section.append(namedNode("p", assignedText("Check link", "Проверьте связь")));
                    data.append(section);
                }
            });
            card.append(id, show, data);
        }
        if (fields.correspondence) {
            const date = document.createElement("input");
            date.type = "date";
            date.value = fields.asOf || new Date().toISOString().slice(0, 10);
            date.setAttribute("aria-label", assignedText("As of", "На дату"));
            const show = namedNode("button", assignedText("Correspondence", "История ответов"));
            const history = document.createElement("section");
            show.onclick = action(async () => {
                history.replaceChildren();
                const current = assignedGeneration;
                const data = await api("assigned/correspondence", {ref, asOf: date.value});
                if (current !== assignedGeneration || data.asOf !== date.value) return;
                for (const event of data.events) {
                    history.append(namedNode("p", [event.date, event.actor, terms.operation(event.action), event.reason].join(" · ")));
                }
                for (const q of data.issues) {
                    history.append(namedNode("h3", [q.id, q.requirement, q.table, q.object, q.field].join(" · ")),
                        namedNode("p", [q.comment, q.assignee, q.due].filter(Boolean).join(" · ")));
                    for (const r of q.responses) history.append(namedNode("p",
                        [r.id, r.sent, r.author+" → "+r.recipient, r.package, r.text, r.result, r.decided]
                            .filter(Boolean).join(" · ")));
                }
            });
            date.onchange = () => history.replaceChildren();
            card.append(date, show, history);
        }
        if (typeof renderCardActions === "function") renderCardActions(card, ref, fields, refreshAssigned);
        list.append(card);
    }
}
async function refreshAssigned() {
    if (["R16","R17"].includes(session.role)) {
        drawAssigned();
        return;
    }
    const id = ++assignedGeneration;
    // Publishing interactive panels before the card response would discard the first click.
    assignedRows = [];
    assignedLoading = true;
    drawAssigned();
    try {
        if (assignedOwner !== session) {
            const saved = await api("assigned/saved-search", {});
            if (id !== assignedGeneration) return;
            assignedOwner = session;
            byId("assigned-query").value = saved.query;
        }
        const q = byId("assigned-query").value;
        const rows = await api("assigned" + (q ? "?q=" + encodeURIComponent(q) : "?action=card"));
        if (id === assignedGeneration) assignedRows = rows;
    } finally {
        if (id === assignedGeneration) {
            assignedLoading = false;
            drawAssigned();
        }
    }
}
document.addEventListener("DOMContentLoaded", () => {
    const query = byId("assigned-query"), status = byId("assigned-pin-status");
    query.oninput = () => { status.textContent = ""; };
    byId("assigned-pin").onclick = action(async () => {
        const owner = session, text = query.value.trim();
        const saved = await api("assigned/saved-search", {query:text});
        if (owner !== session || text !== query.value.trim()) return;
        query.value = saved.query;
        await refreshAssigned();
        if (owner === session) status.textContent = text ? assignedText("Filter saved","Фильтр сохранён")
            : assignedText("Filter cleared","Фильтр снят");
    });
    byId("assigned-find").onsubmit = action(refreshAssigned);
    byId("assigned-export").onclick = action(() => auditDownload({href:"/api/assigned?action=export"}));
    let polling = false;
    const verifySession = async () => {
        if (!isAssigned() || polling || document.hidden) return;
        polling = true;
        const initial = session;
        try { await api("me"); }
        catch { if (session === initial) reset(); }
        finally { polling = false; }
    };
    document.addEventListener("visibilitychange", () => {
        if (!isAssigned()) return;
        if (document.hidden) byId("assigned-list").hidden = true;
        else verifySession().finally(() => { byId("assigned-list").hidden = false; });
    });
    setInterval(verifySession, 2000);
});

// Saved views always reopen from the currently permitted source.
function analyticsControls(panel, request, t) {
    const choose = (title, items) => {
        const field = document.createElement("select");
        field.setAttribute("aria-label", title);
        field.replaceChildren(...items.map(([key, value]) => new Option(value, key)));
        return field;
    };
    const button = (title, fn) => {
        const control = namedNode("button", title);
        control.onclick = action(fn);
        return control;
    };
    const input = title => {
        const control = document.createElement("input");
        control.placeholder = title;
        control.setAttribute("aria-label", title);
        return control;
    };
    const address=input(t("Saved report link","Ссылка на сохранённый отчёт")),notice=namedNode("p","");
    notice.setAttribute("role","status");
    const saveFile=doc=>wfDownloadBlob(new Blob([JSON.stringify(doc)],{type:"application/json"}),"Audit-"+doc.id+".json");
    const byLink=async op=>{
        const link=address.value.trim();
        if(!link){address.focus();return;}
        notice.textContent="";
        try{
            const doc=await request(op,{link});
            if(op==="export")saveFile(doc);
            else{
                const entry=panel.querySelector('[data-view="'+doc.id+'"]');
                if(!entry)throw Error("REQUEST_FAILED");
                entry.click();
            }
            notice.textContent=[doc.name,doc.options.group,doc.result.count].join(" · ");
        }catch(e){
            notice.textContent=t("This report or filter is unavailable for this account.","Отчёт или отбор недоступен для этой учётной записи.");
            throw e;
        }
    };
    const links=namedNode("div","");links.className="actions";
    links.append(address,button(t("Open saved filter","Открыть сохранённый отбор"),()=>byLink("open")),
        button(t("Export by link","Скачать по ссылке"),()=>byLink("export")),notice);
    panel.append(links);
    return {address, choose, input, button};
}
async function openAnalytics(panel,remembered=null) {
    const t = assignedText, stamp = assignedGeneration, terms=assignmentTerms;
    const request = async (action, params = {}) => {
        const data = await api("assigned/views", {action, ...params});
        if (stamp !== assignedGeneration || !panel.isConnected) throw new Error("SIGN_IN_REQUIRED");
        return data;
    };
    const {sources, views} = await request("list");
    panel.replaceChildren();
    delete panel.dataset.openReport;
    const {address, choose, input, button} = analyticsControls(panel, request, t);
    if (!sources.length) {
        panel.append(namedNode("p", t("No approved extracts", "Нет разрешённых выборок")));
        return;
    }
    const source = choose(t("Source","Источник"), sources.map(s => [s.ref, s.name+" · "+s.revision]));
    const kind = choose(t("Type","Вид"), [["report",t("Report","Отчёт")],["dashboard",t("Dashboard","Витрина")],
        ["chart",t("Chart","Диаграмма")]]);
    const name = input(t("Name","Название"));
    const editor = document.createElement("div"), saved = document.createElement("div"), display = document.createElement("section");
    editor.className = saved.className = "actions";
    const labels = [t("Group by","Группировать по"),t("Filter","Отбор"),t("Distinct key","Уникальный ключ"),
        t("Sum","Сумма"),t("Units","Единицы")];
    const configure = (savedOptions=null) => {
        const columns = sources.find(s => s.ref === source.value).columns.map(c => [c,terms.column(c)]);
        const fields = labels.map((title,i) => choose(title, i ? [["",title+" —"],...columns] : columns));
        const [group, filter, key, measure, unit] = fields;
        const value = input(t("Exact value","Точное значение"));
        if(savedOptions){
            group.value=savedOptions.group;
            const entry=Object.entries(savedOptions.filter)[0];
            filter.value=entry?.[0]||"";
            value.value=entry?.[1]||"";
            key.value=savedOptions.key[0]||"";
            measure.value=savedOptions.measure||"";
            unit.value=savedOptions.unit||"";
        }
        const save = button(t("Save personal view","Сохранить для себя"), async () => {
            const data = await request("save", {kind:kind.value, ref:source.value, name:name.value.trim(), options:{
                group:group.value, filter:filter.value ? {[filter.value]:value.value} : {},
                key:key.value ? [key.value] : [], measure:measure.value || null, unit:unit.value || null}});
            await openAnalytics(panel);
            panel.querySelector('[data-view="'+data.id+'"]').click();
        });
        editor.replaceChildren(group,filter,value,key,measure,unit,save);
    };
    source.onchange = () => configure();
    configure();
    let turn = 0;
    const renderView=async (v,restore=null) => {
            const current = ++turn, id = v.id;
            display.replaceChildren();
            delete panel.dataset.openReport;
            const doc = await request("open", {id});
            if (turn !== current) return;
            panel.dataset.openReport=id;
            panel.dataset.sourceHash=doc.sha256;
            const result = doc.result;
            const origin = sources.find(s => s.ref === doc.ref);
            source.value=doc.ref;
            kind.value=doc.kind;
            name.value=doc.name;
            configure(doc.options);
            address.value=doc.link;
            display.append(namedNode("h3", doc.name+" · "+result.count),
                namedNode("p",doc.link),
                namedNode("p", [origin.name, origin.revision, terms.column(doc.options.group), ...Object.entries(doc.options.filter)
                    .map(([k,x]) => terms.column(k)+" = "+terms.value(k,x))].join(" · ")));
            const rows = document.createElement("section");
            rows.className = doc.kind === "dashboard" ? "assigned-dashboard" : "";
            const max = Math.max(1, ...result.groups.map(g => Math.abs(Number(g.value))));
            for (const g of result.groups) {
                const block = document.createElement("details");
                const caption = terms.value(doc.options.group,g.label);
                const summary = namedNode("summary", [caption || t("Empty","Нет значения"),g.value,g.unit].filter(Boolean).join(" · "));
                if (doc.kind === "chart") {
                    const bar = document.createElement("meter");
                    bar.max = max; bar.value = Math.abs(Number(g.value));
                    bar.setAttribute("aria-label", caption);
                    summary.append(bar);
                }
                const detail=namedNode("div","");
                block.dataset.rowGroup=JSON.stringify([g.label,g.unit]);
                block.append(summary,detail);
                block.ontoggle = () => {
                    detail.replaceChildren();
                    if (block.open) for (const index of g.rows) {
                        detail.append(namedNode("p", "#"+index+" · "+Object.entries(result.sources[index])
                            .map(([key,x]) => terms.column(key)+" = "+terms.value(key,x)).join(" · ")));
                    }
                };
                rows.append(block);
                if(restore?.sha===doc.sha256&&restore.groups.has(block.dataset.rowGroup))block.open=true;
            }
            display.append(rows, button(t("Export view","Скачать выборку"), async () => {
                const output = await request("export", {id});
                const link = document.createElement("a");
                link.href = URL.createObjectURL(new Blob([JSON.stringify(output)], {type:"application/json"}));
                link.download = "Audit-"+id+".json"; link.click();
                setTimeout(() => URL.revokeObjectURL(link.href), 5000);
            }));
            if (v.own) {
                const sharing=namedNode("p","");
                sharing.setAttribute("role","status");
                display.append(button(t("Publish to the project","Опубликовать для проекта"),async()=>{
                    try{
                        const r=await request("publish",{id});
                        sharing.textContent=t("Published","Опубликовано")+" · "+r.count;
                    }catch(e){
                        sharing.textContent=t("Publication refused. Check approved recipients and sharing rights.",
                          "Публикация отклонена. Проверьте получателей и право публикации.");
                        throw e;
                    }
                }),sharing);
            }
            if (session.role === "R05" && v.own) {
                const group = input(t("Approved accounts, comma-separated","Допущенные учётные записи через запятую"));
                const log = namedNode("p", "");
                display.append(group);
                for (const [op, title] of [["share",t("Share","Открыть доступ")], ["withdraw",t("Withdraw","Отозвать")],
                    ["log",t("Activity","Журнал")]]) display.append(button(title, async () => {
                    if (op !== "log") await request(op,{id, group:group.value.split(",").map(s => s.trim())});
                    const events = await request("log",{id});
                    log.textContent = events.map(e => [e.at,e.actor,terms.operation(e.operation),e.subject].join(" · ")).join(" / ");
                }));
                display.append(log);
            }
    };
    for (const v of views) {
        const item = button(v.name,()=>renderView(v));
        item.dataset.view = v.id;
        saved.append(item);
    }
    panel.append(source,kind,name,editor,saved,display);
    if(remembered){
        const v=views.find(v=>v.id===remembered.id);
        if(v)await renderView(v,remembered);
    }
}
