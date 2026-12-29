"use strict";

const issueWords = {
    "Issue register": "Журнал замечаний", "Check results file": "Файл результатов проверки",
    "Record check": "Записать проверку", "No issues to show.": "Нет доступных замечаний.",
    "Find by object or owner": "Найти по объекту или ответственному",
    "Open issues only": "Только открытые", "Owner": "Ответственный", "Due date": "Срок",
    "Assign": "Назначить", "Reason": "Основание", "Return to supplier": "Вернуть поставщику",
    "Retire absent item": "Снять замечание по отсутствующей позиции", "Reply": "Ответить",
    "Supplier reply": "Ответ поставщика", "Returned to supplier": "Возвращено поставщику",
    "Retired": "Снято", "Corrected": "Исправлено", "Reopened": "Открыто повторно",
    "Still open": "Сохраняется", "New": "Новое", "Check absence": "Проверить отсутствие",
    "Needs review": "Требуется проверка", "Check": "Проверка", "Rule revision": "Редакция правила",
    "Occurrence": "Проявление", "Change history": "История изменений", "supplier": "Поставщик",
    "Download history": "Скачать историю", "Recorded": "Записано", "Message": "Сообщение",
    "Choose a check file for this project and scope.": "Выберите результаты проверки для этого проекта и области.",
    "The issue changed. Refresh the register.": "Замечание изменилось. Обновите журнал.",
    "This check already has different results.": "У этой проверки уже есть другие результаты.",
    "The reviewer must be different from the author.": "Проверяющий и автор должны быть разными людьми.",
    "Check the file, access and required fields.": "Проверьте файл, доступ и обязательные поля.",
    "The response was lost. Refresh the issue register or retry the same action.": "Ответ не получен. Обновите журнал замечаний или повторите то же действие.",
};
const issueStates = {new:"New", persisting:"Still open", absent_pending_review:"Check absence",
    retired:"Retired", corrected:"Corrected", reopened:"Reopened", review_required:"Needs review"};
let issueRows = [], issueEpoch = 0;
function resetIssues() {
    issueEpoch++;
    issueRows = [];
    byId("issue-list").replaceChildren();
    byId("issue-file").value = byId("issue-filter").value = "";
    byId("issue-open").checked = false;
    byId("issue-panel").open = false;
}
function issueLine(row, event) {
    const state = event.outcome === "unknown" ? "Needs review" : issueStates[event.state];
    const text = [event.at.slice(0, 10), event.actor, label("Occurrence") + " " + event.episode];
    if (event.action === "observe") {
        text.push(label("Check") + " " + event.run, label("Rule revision") + " " + event.ruleVersion, label(state));
        for (const ref of Array.isArray(event.refs?.documents) ? event.refs.documents : []) {
            if (typeof ref?.locator === "string") text.push(ref.locator);
        }
    } else if (event.action === "assign") text.push(label("Owner"), event.owner, event.due);
    else text.push(label(({respond:"Supplier reply", return:"Returned to supplier", retire:"Retired"})[event.action]), event.text);
    return text.join(" · ");
}
function drawIssues() {
    const panel = byId("issue-panel");
    panel.hidden = !session || session.role === "operator";
    byId("issue-import").hidden = session?.role !== "author";
    if (!session || !panel.open) return;
    const list = byId("issue-list");
    const open = new Set([...list.querySelectorAll("details[open]")].map(n=>n.dataset.issue));
    const saved = new Map([...list.querySelectorAll("input,textarea")].map(n=>[n.id,n.value]));
    list.replaceChildren();
    const query = byId("issue-filter").value.toLowerCase();
    for (const row of issueRows) {
        const key = row.key;
        const fields = [key.subjectId, key.propertyId, key.supplierId, row.assignment?.owner];
        const active = !["retired", "corrected"].includes(row.state);
        if (!fields.join(" ").toLowerCase().includes(query) || (byId("issue-open").checked && !active && !row.reviewRequired)) continue;
        const card = document.createElement("details");
        card.dataset.issue = row.caseId;
        card.open = open.has(row.caseId);
        const state = row.reviewRequired ? "Needs review" : issueStates[row.state];
        card.append(namedNode("summary", [key.subjectId, key.propertyId, label(state), key.supplierId,
            row.assignment?.owner, row.assignment?.due].filter(Boolean).join(" · ")));
        const history = document.createElement("ol");
        for (const event of row.timeline) history.append(namedNode("li", issueLine(row, event)));
        card.append(namedNode("h3", label("Change history")), history);
        function command(kind, title, fields) {
            const form = document.createElement("form");
            form.className = "block";
            const inputs = {};
            for (const [name, caption, type] of fields) {
                const field = document.createElement(type === "textarea" ? type : "input");
                if (type !== "textarea") field.type = type;
                field.name = name;
                field.id = [row.caseId, row.version, kind, name].join("-");
                field.required = true;
                field.maxLength = type === "textarea" ? 2048 : 256;
                field.value = saved.get(field.id) ?? row.assignment?.[name] ?? "";
                const labelNode = namedNode("label", label(caption));
                labelNode.append(field);
                form.append(labelNode);
                inputs[name] = field;
            }
            const button = namedNode("button", label(title));
            button.type = "submit";
            form.append(button);
            const requestId = crypto.randomUUID();
            form.onsubmit = action(()=>loadIssues({caseId:row.caseId, action:kind, requestId, expected:row.version,
                ...Object.fromEntries(Object.entries(inputs).map(([name,field])=>[name,field.value]))}));
            card.append(form);
        }
        if (active && session.role === "reviewer") {
            command("assign", "Assign", [["owner","Owner","text"],["due","Due date","date"]]);
            command("return", "Return to supplier", [["text","Message","textarea"]]);
            if (row.state === "absent_pending_review" && !row.reviewRequired) {
                command("retire", "Retire absent item", [["text","Reason","textarea"]]);
            }
        }
        if (active && session.role === "supplier" && row.returned) command("respond","Reply",[["text","Message","textarea"]]);
        list.append(card);
    }
    if (!list.childElementCount) list.append(namedNode("p", label("No issues to show.")));
}
async function loadIssues(body) {
    const epoch = ++issueEpoch;
    try {
        const rows = await api("issues", body);
        if (epoch !== issueEpoch) return;
        issueRows = rows;
        drawIssues();
        notice(body ? "Recorded" : "");
    } catch(error) {
        if (!session && error.message === "SIGN_IN_REQUIRED") return notice(error.message, true, true);
        if (epoch !== issueEpoch) return;
        if (error instanceof TypeError && body) {
            return notice("The response was lost. Refresh the issue register or retry the same action.", true);
        }
        const messages = {STALE_ISSUE:"The issue changed. Refresh the register.",
            SEPARATION_OF_DUTIES:"The reviewer must be different from the author.",
            IDEMPOTENCY_CONFLICT:"This check already has different results."};
        notice(messages[error.message] ?? "Check the file, access and required fields.", true);
    }
}
function initIssues() {
    Object.assign(ru, issueWords);
    byId("issue-panel").ontoggle = () => {
        if (byId("issue-panel").open && session) loadIssues();
    };
    byId("issue-refresh").onclick = action(()=>loadIssues());
    byId("issue-filter").oninput = byId("issue-open").onchange = drawIssues;
    byId("issue-submit").onclick = action(async()=>{
        const file = byId("issue-file").files[0], epoch = issueEpoch;
        let input;
        try {
            if (file && file.size <= 8000000) input = JSON.parse(await file.text());
        } catch { /* localized notice below */ }
        if (epoch !== issueEpoch) return;
        if (!input || !Array.isArray(input.observations)) return notice("Choose a check file for this project and scope.", true);
        await loadIssues({...input, action:"observe"});
    });
    byId("issue-export").onclick = action(async()=>{
        const epoch = issueEpoch;
        const current = await api("issues");
        if (epoch !== issueEpoch) return;
        const lines = current.flatMap(row=>[[row.key.subjectId,row.key.propertyId,row.key.supplierId].join(" · "),
            ...row.timeline.map(e=>issueLine(row,e)), ""]);
        const a = document.createElement("a");
        a.download = document.documentElement.lang === "ru" ? "История замечаний.txt" : "Issue history.txt";
        a.href = URL.createObjectURL(new Blob(["\ufeff",lines.join("\r\n")],{type:"text/plain;charset=utf-8"}));
        a.click();
        setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    });
}
