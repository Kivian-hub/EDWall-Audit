"use strict";

const byId = id => document.getElementById(id);
const ru = {
    "Add references from this review":"Добавить ссылки из этой проверки",
    "References added for review":"Ссылки добавлены для проверки",
    "These references are already in the register":"Эти ссылки уже внесены в реестр",
    Jobs: "Задания", "Extraction preview": "Предпросмотр извлечения",
    "Audit pages": "Страницы аудита", Language: "Язык",
    "EDWall · Audit Server — Data review": "EDWall · Сервер аудита — Согласование данных",
    "Sign out": "Выйти", "Review and export agreed data": "Согласование и выгрузка данных",
    "Skip to main content": "Перейти к содержимому",
    "Sign in": "Войти", "Submit for review": "Передать на согласование",
    "Published requirements (JSON)": "Опубликованные требования (JSON)", "Source observations (JSON)": "Исходные наблюдения (JSON)",
    Submit: "Передать", "Review register": "Реестр согласования", Refresh: "Обновить",
    "Source and revision": "Источник и ревизия", Author: "Автор", State: "Статус",
    Observations: "Наблюдения", Include: "Включить", Object: "Объект",
    "Attribute or link": "Атрибут или связь", "Value or target": "Значение или объект связи",
    Original: "Оригинал", "Select checked observations": "Выбрать проверенные наблюдения",
    Reason: "Обоснование", "Approve and issue data": "Согласовать и выпустить данные",
    "Request changes": "Запросить исправления", "Download agreed data (ZIP)": "Скачать согласованные данные (ZIP)",
    "Download supporting records (CSV)": "Скачать подтверждения (CSV)",
    "Review details for support": "Проверить сведения для поддержки",
    "Only the text below will be saved. Nothing is sent automatically.": "В файл попадёт только текст ниже. Автоматической отправки нет.",
    "Save details as text": "Сохранить сведения в текстовый файл",
    "Expected document": "Требуемый документ", "Organization": "Организация",
    "Another reviewer must approve these observations.": "Согласовать наблюдения должен другой проверяющий.",
    "Check the source and submit a corrected revision.": "Проверьте источник и передайте исправленную редакцию.",
    "Source code": "Код источника", "Object revision": "Редакция объекта",
    "Other identifiers": "Другие обозначения", "Observation": "Наблюдение",
    author: "Автор", reviewer: "Рецензент", reader: "Читатель", operator: "Оператор",
    published: "Выпущено", changes_requested: "Запрошены исправления", pending: "Ожидает согласования",
    checked: "Проверено", candidate: "Кандидат", observed: "Наблюдение",
    disputed: "Спорно", rejected: "Отклонено", publish: "Согласовано и выпущено",
    "Synthetic data": "Учебные данные", "Select at least one checked observation": "Выберите хотя бы одно проверенное наблюдение",
    "No reviews in register.": "В реестре пока нет пакетов на согласование.",
    "Loading...": "Загрузка...",
    "Signed in as operator — data review requires author, reviewer, or reader.":
        "Вы вошли как оператор — для согласования данных нужна роль автора, рецензента или читателя.",
    "Confirm decision": "Подтвердите решение", Confirm: "Подтвердить",
    "Keep editing": "Продолжить редактирование",
    "Issue the selected observations as a fixed revision?": "Выпустить выбранные наблюдения в неизменяемой редакции?",
    "Send the submitted data back for correction?": "Зафиксировать запрос исправлений для этого пакета?",
    E16_INVALID_OBSERVATION: "Неверный формат исходного наблюдения",
    E16_OBJECT_CLASS_CONFLICT: "Для одного объекта указаны разные классы. Исправьте исходные данные.",
    E16_EMPTY_VALUE: "Для проверенного атрибута не указано значение.",
    E16_ORIGINAL_REQUIRED: "Оригинал отсутствует или отличается от описи",
    E16_INPUT_SCOPE_OR_COMPLETENESS: "Не совпадает область проекта или пакет неполон",
    E16_REVISION_CONFLICT: "Для этой ревизии уже записаны другие данные или решение",
    E16_PARENT_MISMATCH: "Пакет наблюдений ссылается на другой стандарт",
    E16_SELF_REVIEW: "Автор не может согласовать собственный пакет",
    E16_INELIGIBLE_OBSERVATION: "В выборе есть наблюдение без разрешения на выдачу",
    E16_INVALID_ENVELOPE: "Некорректная структура требований или наблюдений",
    E16_INVALID_REVIEW: "Проверьте выбор строк и обоснование решения.",
    E04_DIGEST_MISMATCH: "Выберите редакцию требований, которую утвердил получатель.",
    DIGEST_MISMATCH: "Файлы расходятся с описью или утверждёнными требованиями.",
    SCOPE_MISMATCH: "Проверьте проект, площадку, позицию и экземпляр оборудования.",
    INPUT_LIMIT: "Пакет превышает допустимый объём данных.",
    E16_OBSERVATION_LIMIT: "Передайте от 1 до 2 000 наблюдений.",
    E16_NOT_PUBLISHED: "Выпуск не подтверждён. Обновите реестр.",
    E16_REQUIREMENTS_OPEN: "Устраните замечания и выберите все проверенные значения.",
    "Requirements": "Требования",
    "Property checks": "Проверка свойств", "Choose every checked value to issue this revision.": "Для выпуска выберите все проверенные значения.",
    "Return for correction before issue.": "Перед выпуском верните данные на исправление.",
    "Value missing": "Нет значения", "Conflicting sources": "Противоречие источников",
    "Not checked": "Не проверено", "Wrong unit": "Не та единица измерения",
    "Out of range": "Значение вне диапазона", "Invalid format": "Проверьте формат",
    "Not applicable": "Не применяется", "Check the source document": "Проверьте документ-источник",
    "Rule needs clarification": "Уточните правило", "Optional value omitted": "Необязательное значение отсутствует",
    INVALID_BODY_SIZE: "Файлы превышают допустимый размер",
    REVIEW_UNCONFIRMED: supportCauses.unconfirmed[1],
    INCOMPLETE_UPLOAD: "Передача прервалась. Изменения не применены. Повторите отправку.",
    STALE_JOB_REVISION: "Ревизия устарела; обновите страницу",
    ACCESS_DENIED: "Доступ запрещён", SIGN_IN_REQUIRED: "Войдите в систему",
    REQUEST_FAILED: "Ошибка запроса к серверу",
};
const enErrorNotes = {
    E04_DIGEST_MISMATCH: "Choose the requirements revision approved by the recipient.",
    DIGEST_MISMATCH: "Files differ from the inventory or approved requirements.",
    SCOPE_MISMATCH: "Check the project, site, position and equipment instance.",
    INPUT_LIMIT: "This package exceeds the data limit.",
    E16_OBSERVATION_LIMIT: "Submit between 1 and 2,000 observations.",
    E16_NOT_PUBLISHED: "Issue not confirmed. Refresh the register.",
    SIGN_IN_REQUIRED: "Sign in again to continue.",
    E16_INVALID_OBSERVATION: "Check the format of each observation.",
    E16_REQUIREMENTS_OPEN: "Resolve the outstanding checks and select every checked value.",
    E16_SELF_REVIEW: "Ask another reviewer to confirm the data.",
    E16_REVISION_CONFLICT: "This revision already has different data or a recorded decision.",
    E16_PARENT_MISMATCH: "The observations refer to different requirements.",
    E16_INELIGIBLE_OBSERVATION: "Choose only values that passed the checks.",
    E16_INPUT_SCOPE_OR_COMPLETENESS: "Select complete files for this project and scope.",
    INVALID_BODY_SIZE: "Files exceed the request size limit",
    REVIEW_UNCONFIRMED: supportCauses.unconfirmed[0],
    INCOMPLETE_UPLOAD: "The transfer stopped before completion. Nothing was applied. Send the request again.",
    STALE_JOB_REVISION: "Revision is stale; refresh and try again",
    E16_OBJECT_CLASS_CONFLICT: "An object has conflicting classes. Correct the source data.",
    E16_EMPTY_VALUE: "A checked attribute is missing its value.",
    E16_ORIGINAL_REQUIRED: "The original file or its source locator is missing or invalid.",
    E16_INVALID_ENVELOPE: "Check the requirements and observation files.",
    E16_INVALID_REVIEW: "Check the selection and the reason for the decision.",
    ACCESS_DENIED: "You do not have permission for this action",
    REQUEST_FAILED: "Server request failed",
};
const enStates = {pending:"Awaiting review", checked:"Checked", observed:"Observed", candidate:"Candidate",
    disputed:"Disputed", rejected:"Rejected", publish:"Approved and issued", published:"Issued",
    author:"Author", reviewer:"Reviewer", reader:"Reader", changes_requested:"Changes requested"};
const local = text => document.documentElement.lang === "ru" ? ru[text] ?? text : enStates[text] ?? text;
function revisionLabel(revision) {
    const match = /^AU-(\d+)$/.exec(revision);
    return match ? (document.documentElement.lang === "ru" ? "Ревизия " : "Revision ") + match[1] : revision;
}
function sourceLabel(packageId) {
    return ["observations","Observations"].includes(packageId) ? local("Observations") : packageId;
}
function formatMessage(code, isError = false) {
    if (!code) return "";
    if (document.documentElement.lang === "ru") {
        const translated = ru[code];
        return translated ?? (isError ? ru.REQUEST_FAILED : code);
    }
    if (isError) return enErrorNotes[code] ?? (ru[code] && !/^[A-Z0-9_]+$/.test(code) ? code : enErrorNotes.REQUEST_FAILED);
    return code;
}
let session, selected, records = [], marked = new Set(), busy = false, lastNotice = "", lastNoticeError = false;
const support = reviewSupport();

function readPref(key) {
    try { return localStorage.getItem(key); } catch { return null; }
}
function writePref(key, value) {
    try { localStorage.setItem(key, value); } catch {}
}
function setNotice(text, isError = false) {
    lastNotice = text;
    lastNoticeError = isError;
    const node = byId("notice");
    node.textContent = formatMessage(text, isError);
    node.dataset.error = String(isError);
    node.setAttribute("role", isError ? "alert" : "status");
}
function confirmDecision(message) {
    const dialog = byId("confirm-dialog");
    if (!dialog || typeof dialog.showModal !== "function") return Promise.resolve(window.confirm(message));
    byId("confirm-message").textContent = message;
    return new Promise(resolve => {
        const finish = value => {
            dialog.close();
            resolve(value);
        };
        byId("confirm-ok").onclick = () => finish(true);
        byId("confirm-cancel").onclick = () => finish(false);
        dialog.oncancel = event => { event.preventDefault(); finish(false); };
        dialog.showModal();
    });
}

const notifySessionChange = guardAuditSession(() => session);
function node(tag, text) {
    const value = document.createElement(tag);
    value.textContent = text;
    return value;
}

async function api(path = "", body, binary = false, proof = false) {
    const headers = {};
    if (path.startsWith("/pdf-inbox/") && body?.report?.documents?.[0]?.inspection?.at)
        headers.Prefer = "respond-async";
    if (proof) headers["Audit-Action"] = "proof";
    // A write may already be durable when its reply is lost or truncated.
    const noReply = () => {
        throw Error(body !== undefined && path.startsWith("/e16") ? "REVIEW_UNCONFIRMED" : "REQUEST_FAILED");
    };
    const response = await auditRequest("/api" + path, body === undefined ? {headers} : {
        method: "POST", headers: {...headers, "Content-Type": "application/json"}, body: JSON.stringify(body),
    }).catch(noReply);
    if (!response.ok) {
        if ([401,403].includes(response.status)) {
            session = selected = null;
            records = [];
            marked.clear();
            render();
        }
        const data = await response.json().catch(() => ({}));
        throw Object.assign(Error(data.error || "REQUEST_FAILED"), {reference:response.headers.get("Audit-Reference")});
    }
    return binary ? response.blob() : response.json().catch(noReply);
}

function run(operation, step = "open") {
    return async event => {
        event.preventDefault();
        if (busy) return;
        busy = true;
        byId("workspace").setAttribute("aria-busy", "true");
        setNotice("", false);
        support.clear();
        try {
            await operation(event);
        } catch (error) {
            setNotice(error.message, true);
            if (error.message !== "SIGN_IN_REQUIRED" || error.reference) support.show(step, error);
        } finally {
            busy = false;
            byId("workspace").setAttribute("aria-busy", "false");
            render();
        }
    };
}

// A document is opened from its immutable server copy. Each action uses the
// version that was last acknowledged by the server.
let inboxOwner, inboxDialog, inboxList;
function drawInbox(){
    const host=byId("pdf-inbox");
    const allowed=session && ["author","reviewer"].includes(session.role);
    host.hidden=!allowed;
    if(inboxOwner!==session){
        inboxDialog?.destroy();
        inboxDialog=inboxList=null;
        inboxOwner=session;
        if(allowed) refreshInbox(session);
    }
    host.replaceChildren();
    if(!allowed || !inboxList)return;
    const account=session;
    const tr=(en,ru)=>document.documentElement.lang==="ru"?ru:en;
    const action=(en,ru,fn)=>{
        const button=node("button",tr(en,ru));button.type="button";
        button.onclick=async()=>{
            button.disabled=true;
            try{await fn();}catch{setNotice(tr("Reload the list and check your permissions.","Обновите список и проверьте права."),true);}
            finally{button.disabled=false;}
        };
        return button;
    };
    const head=node("h2",tr("PDF review queue","Нормоконтроль PDF"));
    host.append(head,action("Refresh","Обновить",()=>refreshInbox(account)));
    const plan=inboxList.at || (inboxList.interval+" "+tr("minutes","мин"));
    host.append(node("p",inboxList.folder+" · "+plan+" · "+(inboxList.problem?tr("Folder unavailable","Папка недоступна"):
        inboxList.running?tr("Checking documents","Проверка документов"):
        tr("Next check","Следующая проверка")+" "+(inboxList.next||"—"))));
    if(inboxList.delivery_problem)host.append(node("p",tr("Document links are saved in Audit. Check write access to the exchange directory. The server will retry.",
        "Связи сохранены в Audit. Проверьте доступ к папке обмена. Сервер повторит выгрузку.")));
    const table=node("table",""),rows=node("tbody","");
    for(const item of inboxList.items){
        const row=node("tr",""),open=node("td","");
        row.append(node("td",item.name),node("td",[item.number!==item.name?item.number:"",item.issue||""].filter(Boolean).join(" · ")||"—"),
            node("td",item.state==="checked"?tr("Checked","Проверен"):item.state==="failed"?
                tr("Could not read file","Не удалось прочитать файл"):tr("In progress","В работе")),
            node("td",item.by_user),open);
        if(item.archived)row.append(node("td",tr("Archived revision","Архивная редакция")));
        else if(item.stale)row.append(node("td",tr("Rules changed · review again","Правила изменились · нужна повторная проверка")));
        if(item.state!=="failed")open.append(action("Open report","Открыть отчёт",async()=>{
            const path="/pdf-inbox/"+item.id;
            const [record,file]=await Promise.all([api(path+"/report"),api(path+"/file",undefined,true)]);
            if(session!==account)throw Error();
            inboxDialog?.destroy();
            let version=record.version,loading=true;
            inboxDialog=EDWallPDF.mount({module:"Audit",user:account.name,isolated:true,connected:!!account.hub,previousReview:()=>record.previous,
                language:()=>document.documentElement.lang, project:()=>account.project,
                readOnly:()=>session!==account||item.state==="checked",
                async set(report){
                    if(loading)return;
                    if(account!==session)throw Error("changed");
                    let res;
                    try {
                        res=await api(path,{version,report,predecessor:record.predecessor});
                        let delay=200;
                        while(res.ticket){
                            await new Promise(resolve=>setTimeout(resolve,delay));
                            if(account!==session || !/^[a-f0-9]{32}$/.test(res.ticket))throw Error();
                            res=await api(path+"/progress/"+res.ticket);
                            delay=Math.min(2000,delay*2);
                        }
                        if(account!==session || res.version!==version+1)throw Error();
                    } catch {throw Error("changed");}
                    version=res.version;
                    if(res.state!=="checked"){
                        const refreshed=await api(path+"/report");
                        if(refreshed.version!==version)throw Error("changed");
                        record.previous=refreshed.previous;record.predecessor=refreshed.predecessor;
                    }
                    if(res.state==="checked"){
                        inboxList.delivery_problem=res.delivery_problem;
                        item.state="checked";item.by_user=account.name;
                        try{
                            const latest=await api("/document-links");
                            if(session===account){linkState=EDWallLinks.validate(latest);linkDialog?.refresh();}
                        }catch{/* Reopen the register to refresh after a lost reply. */}
                        drawInbox();
                    }
                }});
            await inboxDialog.load(record.report,file);
            loading=false;
            inboxDialog.show();
        }));
        rows.append(row);
    }
    table.append(rows);host.append(table);
}
async function refreshInbox(account){
    try{
        const data=await api("/pdf-inbox");
        if(session===account){inboxList=data.enabled?data:null;drawInbox();}
    }catch{
        if(session===account)byId("pdf-inbox").textContent="PDF · "+(document.documentElement.lang==="ru"?
            "Не удалось загрузить очередь. Обновите страницу.":"Cannot open the queue. Reload the page.");
    }
}


let inspectionOwner;
let linkState, linkDialog, pdfDialog;
async function storeLinks(next) {
    const previous = linkState;
    if (!previous || next.project !== previous.project) throw Error("project");
    const events = next.events.slice(previous.events.length);
    const editions=next.editions?.slice(previous.editions?.length||0)||[];
    if (!events.length&&!editions.length) return;
    try {
        const saved = await api("/document-links", {project:previous.project,expected:previous.events.length,events,editions});
        if (linkState !== previous) throw Error("changed");
        linkState = EDWallLinks.validate(saved);
    } catch (error) {
        if (error.message === "STALE_DOCUMENT_LINKS") throw Error("changed");
        throw error;
    }
}
let hubOwner, hubBusy=false, hubSeen=0, hubSources={}, hubStandard=0;
const sharedPanel=node("section");
sharedPanel.id="shared-project";
sharedPanel.hidden=true;
byId("pdf-inbox").before(sharedPanel);
function clearShared(){
    hubOwner=null;hubSeen=hubStandard=0;hubSources={};
    sharedPanel.replaceChildren();sharedPanel.hidden=true;
}
async function refreshShared(){
    if(!session?.hub || !["author","reviewer","reader"].includes(session.role)){
        clearShared();return;
    }
    if(hubBusy)return;
    const owner=session;
    const tr=(en,ru)=>document.documentElement.lang==="ru"?ru:en;
    if(owner!==hubOwner){clearShared();hubOwner=owner;}
    hubBusy=true;
    try{
        const value=await api("/shared-project?since="+hubSeen);
        if(session===owner&&byId("project-selection")&&JSON.stringify(owner.connection?.projects)!==JSON.stringify(value.projects)){
            owner.connection=value;
            const picker=byId("project-selection");
            picker.replaceChildren();
            EDWallLinks.projectPicker(picker,owner.project,value,document.documentElement.lang==="ru");
        }
        if(session!==owner)return;
        const modelChanged=!!value.sources["3D"];
        for(const [source,row] of Object.entries(value.sources)){
            hubSources[source]=row;
            hubSeen=Math.max(hubSeen,row.version);
        }
        sharedPanel.hidden=false;
        const title=tr("Project data via Hub","Данные проекта через Hub");
        const status=value.online?tr("Connected","На связи"):value.problem==="conflict"?
            tr("Version conflict. Check the source","Конфликт версий. Проверьте источник"):
            tr("Offline. Showing saved data","Нет связи. Показаны сохранённые данные");
        const models=hubSources["3D"]?.data.records||[], delivery=hubSources.Handover?.data;
        const standard=hubSources.Standard;
        if(!sharedPanel.firstChild||modelChanged||sharedPanel.lang!==document.documentElement.lang){
            const input=node("input"), rows=node("div"), heading=node("h3"), detail=node("p");
            input.type="search";input.placeholder=tr("Find a model tag","Найти тег модели");
            input.setAttribute("aria-label",input.placeholder);
            const show=()=>{
                rows.replaceChildren();
                const key=input.value.trim();
                for(const row of models.filter(r=>!key||r.tag.includes(key)).slice(0,30)){
                    const open=node("button",[row.tag,row.name,row.class,row.storey].filter(Boolean).join(" · "));
                    open.type="button";open.onclick=()=>linkDialog?.show(row.tag);rows.append(open);
                }
            };
            input.oninput=show;
            const panel=node("details");
            panel.append(node("summary",tr("Model sources for review","Данные модели для проверки")+" · "+models.length),input,rows);
            panel.ontoggle=()=>{if(panel.open)show();};
            sharedPanel.replaceChildren(heading,detail,panel);
            EDWallLinks.catalogPanel(sharedPanel,()=>EDWallLinks.dossier(linkState||EDWallLinks.empty(owner.project),hubSources),
                document.documentElement.lang==="ru");
            sharedPanel.lang=document.documentElement.lang;
        }
        sharedPanel.firstChild.textContent=title+" · "+status;
        sharedPanel.children[1].textContent=[standard?"Standard · "+standard.data.revision:"",
            delivery?"Handover · "+delivery.revision+" · "+delivery.tags.length:""].filter(Boolean).join("     ");
        if(standard&&pdfDialog&&hubStandard!==standard.version){
            const blob=await api("/shared-standard",undefined,true);
            if(session!==owner)return;
            const rules=await EDWallPDF.publication(new File([blob],"Standard.xlsx"));
            if(session===owner){await pdfDialog.applyStandard(rules);hubStandard=standard.version;}
        }
    }catch{
        if(session===owner){sharedPanel.hidden=false;sharedPanel.replaceChildren();
            sharedPanel.textContent=tr("Check the Hub connection and Standard publication.","Проверьте подключение к Hub и публикацию Standard.");}
    }finally{hubBusy=false;}
}
setInterval(()=>{if(!document.hidden && session?.hub)refreshShared();},4000);


function renderLinks() {
    const allowed = session && !["operator","supplier"].includes(session.role);
    byId("source-documents").hidden = !(allowed && session.role !== "reader" &&
        selected?.inspection?.checks.some(row => row.documentId));
    if (!allowed) {
        clearShared();
        linkDialog?.destroy();
        pdfDialog?.destroy();
        pdfDialog = linkDialog = linkState = null;
    } else if (linkState) {
        const language = () => document.documentElement.lang;
        const account = session;
        pdfDialog ??= EDWallPDF.mount({module:"Audit",host:byId("review-pdf"),connected:!!account.hub,language,readOnly:()=>account.role==="reader",user:account.name,
            project:()=>account.project,
            onLinks:account.role === "reader" ? undefined : async registry => {
                if (session !== account) throw Error("changed");
                await storeLinks(EDWallLinks.merge(linkState,registry));
                linkDialog.refresh();
            }});
        linkDialog ??= EDWallLinks.mount({module:"Audit",sources:()=>hubSources,pdf:async row=>{
                if(pdfDialog?.openLink(row))return;
                const match=inboxList?.items?.find(i=>i.digest===row.sha256&&i.name===row.document&&(i.issue||"")===row.revision);
                if(!match||account!==session)return;
                const path="/pdf-inbox/"+match.id;
                const [record,file]=await Promise.all([api(path+"/report"),api(path+"/file",undefined,true)]);
                if(account!==session)return;
                inboxDialog?.destroy();
                inboxDialog=EDWallPDF.mount({module:"Audit",user:account.name,isolated:true,connected:!!account.hub,
                    language:()=>document.documentElement.lang,project:()=>account.project,readOnly:()=>true,previous:record.previous});
                inboxDialog.load(record.report,file);inboxDialog.openLink(row);
            },host:byId("register-documents"),connected:!!account.hub,
            language,readOnly:()=>session?.role==="reader",
            onFile:async (file,revision) => {
                const bytes = new Uint8Array(await file.arrayBuffer());
                if (session === account) await pdfDialog.scan({name:file.name,revision,bytes});
            },
            get:()=>linkState,set:storeLinks});
        linkDialog.refresh();
        pdfDialog.refresh();
    }
}
byId("source-documents").onclick = run(async () => {
    const inspection = selected.inspection;
    const assets = new Map(inspection.assets.map(asset=>[asset.objectId,asset]));
    const links = [];
    for (const [i,record] of inspection.checks.entries()) {
        if (!record.documentId) continue;
        const asset = assets.get(record.objectId);
        links.push({id:"Audit:inspection:" + selected.id + ":" + i, module:"Audit",origin:"mention",
            tag:asset.sourceCode,document:record.documentId,revision:record.documentRevision,
            locator:record.locator,author:record.author,at:record.observedAt,
            note:[asset.site,asset.position,asset.instance].join(" · ")});
    }
    const next = EDWallLinks.addMany(linkState,links);
    const added = next.events.length > linkState.events.length;
    await storeLinks(next);
    setNotice(added ? "References added for review" : "These references are already in the register");
});
function renderInspection() {
    const report = selected.inspection;
    const target = byId("inspection");
    // The order of checks is fixed within one immutable submission. Reuse
    // disclosure state only for that same submission and authenticated view.
    const same = inspectionOwner?.session === session && inspectionOwner?.id === selected.id;
    const expanded = same ? Array.from(target.querySelectorAll("details"), item => item.open) : [];
    inspectionOwner = report ? {session, id: selected.id} : undefined;
    target.hidden = !report;
    target.replaceChildren();
    byId("publish").disabled = !!report && (!report.eligible ||
        report.selected.some(index => !marked.has(index)) || report.checks.some(row => row.author === session.name));
    if (!report) return;
    const labels = {passed:"checked", missing:"Value missing", conflict:"Conflicting sources", unchecked:"Not checked",
        range:"Out of range", unit:"Wrong unit", decimal:"Invalid format", code:"Invalid format", length:"Invalid format",
        digits:"Invalid format", excluded:"Not applicable", source:"Check the source document", "optional-empty":"Optional value omitted"};
    const positions = new Map(report.assets.map(item => [item.objectId, item]));
    const list = document.createElement("ul");
    for (const [index, check] of report.checks.entries()) {
        const asset = positions.get(check.objectId);
        const item = node("li", [asset.site, asset.position, asset.instance, reviewProperty(check),
            local(labels[check.outcome] || "Rule needs clarification")].join(" · "));
        item.append(node("div", [local("Expected document") + " · " + proofText(check.evidence),
            proofText(check.criticality), check.documentId, check.documentRevision].filter(Boolean).join(" · ")));
        const info = node("details","");
        info.open = expanded[index] === true;
        info.append(node("summary",local("Object") + " · " + asset.objectId),node("p",[
            local("Object revision") + " · " + asset.revision, local("Source code") + " · " + asset.sourceCode,
            asset.aliases.length && local("Other identifiers") + " · " + asset.aliases.join(", "),
            check.author && local("Observation") + " · " + check.author, check.observedAt
        ].filter(Boolean).join(" · ")));
        item.append(info);
        list.append(item);
    }
    target.append(node("h3", local("Property checks")),node("p",local("Organization") + " · " + report.organization), list);
    if (!selected.decision && session.role === "reviewer") {
        const other = selected.author === session.name || report.checks.some(row => row.author === session.name);
        target.append(node("p", local(other ? "Another reviewer must approve these observations." :
            report.eligible ? "Choose every checked value to issue this revision." : "Return for correction before issue.")));
    } else if (!selected.decision && !report.eligible && session.role === "author") {
        target.append(node("p", local("Check the source and submit a corrected revision.")));
    }
}

const studioReview = reviewStudio();
byId("interface").addEventListener("change", () => render());
function render() {
    studioReview.begin(session && session.role !== "operator" ? selected : null);
    document.title = local("EDWall · Audit Server — Data review");
    document.querySelectorAll("[data-i]").forEach(item => { item.textContent = local(item.dataset.i); });
    document.querySelectorAll("[data-i-aria]").forEach(item => { item.setAttribute("aria-label", local(item.dataset.iAria)); });
    appearanceLabels();
    support.render();
    renderLinks();
    drawInbox();
    const isOperator = session?.role === "operator";
    byId("signed-out").hidden = Boolean(session);
    byId("logout").hidden = !session;
    byId("operator-notice").hidden = !isOperator;
    byId("workspace").hidden = !session || isOperator;
    byId("project-selection")?.remove();
    if(session&&!isOperator){
        const select=node("div");select.id="project-selection";
        byId("workspace").prepend(select);
        EDWallLinks.projectPicker(select,session.project,session.connection,document.documentElement.lang==="ru");
    }
    if (!session || isOperator) {
        inspectionOwner = undefined;
        for (const id of ["identity", "register", "observations", "decision", "pins", "inspection"]) {
            byId(id).replaceChildren();
        }
        byId("reason").value = "";
        byId("e16-intake").reset();
        byId("download").hidden = byId("proof").hidden = true;
        byId("e16-review").hidden = true;
        byId("details").hidden = true;
        return;
    }
    byId("identity").textContent = auditIdentity(session, local(session.role));
    byId("e16-intake").hidden = session.role !== "author";
    byId("register").replaceChildren();
    for (const item of records) {
        const tr = byId("register").insertRow();
        const open = node("button", sourceLabel(item.package_id) + " · " + revisionLabel(item.revision));
        open.type = "button";
        open.dataset.reviewId = item.id;
        open.setAttribute("aria-pressed", String(selected?.id === item.id));
        open.addEventListener("click", run(() => load(item.id)));
        tr.insertCell().append(open);
        tr.insertCell().textContent = item.author;
        tr.insertCell().textContent = local(item.state);
    }
    if (!records.length) {
        const empty = byId("register").insertRow().insertCell();
        empty.colSpan = 3;
        empty.className = "empty-state";
        empty.textContent = local(busy ? "Loading..." : "No reviews in register.");
    }
    byId("details").hidden = !selected;
    if (!selected) return;
    const allowed = session.role === "reviewer" && !selected.decision && session.name !== selected.author;
    byId("pins").textContent = [selected.synthetic ? local("Synthetic data") : "",
        local("Requirements") + " · " + revisionLabel(selected.standardPin.revision),
        local("Observations") + " · " + revisionLabel(selected.observationsPin.revision)]
        .filter(Boolean).join(" · ");
    renderInspection();
    byId("decision").textContent = selected.decision ?
        [local(selected.decision.outcome), selected.decision.reviewer,
         new Date(selected.decision.at).toLocaleString(document.documentElement.lang),
         selected.decision.reason]
            .filter(Boolean).join(" · ") : "";
    byId("e16-review").hidden = !allowed;
    byId("download").hidden = !selected.release;
    byId("proof").hidden = !(selected.release && selected.inspection?.eligible);
    byId("observations").replaceChildren();
    for (const item of selected.observations) {
        const row = item.candidate;
        const tr = byId("observations").insertRow();
        tr.dataset.observationIndex = item.index;
        tr.dataset.status = row.status;
        const input = document.createElement("input");
        input.type = "checkbox";
        input.disabled = !allowed || !item.eligible;
        input.checked = selected.decision?.approved.includes(item.index) ?? marked.has(item.index);
        input.addEventListener("change", () => {
            if (input.checked) marked.add(item.index); else marked.delete(item.index);
            renderInspection();
        });
        const target = document.createElement("label");
        target.className = "observation-choice";
        target.append(input);
        tr.insertCell().append(target);
        const asset = selected.inspection?.assets.find(a => a.objectId === row.objectId);
        const check = selected.inspection?.checks.find(c => c.indices.includes(item.index));
        const objectLabel = asset ? asset.position + " · " + asset.instance : row.objectId;
        const property = reviewProperty(check) || (row.propertyId === "power"
            ? (document.documentElement.lang === "ru" ? "Мощность" : "Power") : null);
        const description = property || local("Attribute or link") + " " + (item.index + 1);
        input.setAttribute("aria-label", local("Include") + " " + objectLabel + " · " + description);
        tr.insertCell().textContent = objectLabel;
        tr.insertCell().textContent = property ?? row.propertyId ?? row.relationId;
        tr.insertCell().textContent = row.targetId ?? [row.value, row.unit].filter(Boolean).join(" ");
        tr.insertCell().textContent = check && check.outcome !== "passed" ? local("Not checked") : local(row.status);
        const original = node("button", check?.documentId ?? local("Original") + " " + (item.index + 1));
        original.type = "button";
        const key = selected.id;
        original.addEventListener("click", run(async () => {
            if (selected?.id !== key || !original.isConnected) return;
            const blob = await api("/e16/" + key + "/original/" + item.index, undefined, true);
            reviewFile(local("Original") + (check ? ".json" : ""), blob);
        }, "source"));
        tr.insertCell().append(original);
        studioReview.add(tr, item, check, input, allowed, original);
    }
    studioReview.finish();
    for (const id of ["register", "observations"]) {
        const body = byId(id);
        const headings = [...body.closest("table").querySelectorAll("th")].map(th => th.textContent);
        for (const tr of body.rows) for (const td of tr.cells) td.dataset.label = headings[td.cellIndex];
    }
}

async function load(id) {
    const selectedRecord = await api("/e16/" + id);
    if (selected?.id !== selectedRecord.id) {
        marked = new Set();
        byId("reason").value = "";
    }
    selected = selectedRecord;
    render();
}

async function refresh() {
    records = await api("/e16");
    linkState = EDWallLinks.validate(await api("/document-links"));
    if (selected) await load(selected.id);
    else render();
    if(session?.hub)await refreshShared();
}

const params = new URLSearchParams(location.search);
const linkedLang = params.get("lang");
bindAppearance();
byId("language").value = (linkedLang === "en" || linkedLang === "ru")
    ? linkedLang
    : (readPref("auditLanguage") === "ru" ? "ru" : "en");
document.documentElement.lang = byId("language").value;
byId("language").addEventListener("change", () => {
    const lang = byId("language").value === "ru" ? "ru" : "en";
    document.documentElement.lang = lang;
    writePref("auditLanguage", lang);
    updateLaunchOption("lang",lang);
    render();
    setNotice(lastNotice, lastNoticeError);
});
byId("logout").addEventListener("click", run(async () => {
    await api("/logout", {});
    notifySessionChange();
    session = selected = null;
    records = [];
    marked = new Set();
    render();
}));
byId("refresh").addEventListener("click", run(refresh));
byId("download").addEventListener("click", run(async () => {
    if (!selected?.release) return;
    reviewFile("Agreed-data.zip", await api("/e16/" + selected.id + "/archive", undefined, true));
}, "issue"));
byId("proof").addEventListener("click", run(async () => {
    if (!selected?.release || !selected.inspection) return;
    const current = await api("/e16/" + selected.id, undefined, false, true);
    if (current.id !== selected.id || current.release?.manifestSha256 !== selected.release.manifestSha256) {
        throw Error("E16_NOT_PUBLISHED");
    }
    proofFile(current);
}, "report"));
byId("select-eligible").addEventListener("click", () => {
    if (busy || studioReview.filtered() || byId("e16-review").hidden) return;
    marked = new Set(selected.observations.filter(row => row.eligible).map(row => row.index));
    render();
});
byId("e16-intake").addEventListener("submit", run(async () => {
    const files = [byId("e04").files[0], byId("e11").files[0]];
    if (files.reduce((size, file) => size + file.size, 0) > 15 * 1024 * 1024) throw Error("INVALID_BODY_SIZE");
    const [E04, E11] = await Promise.all(files.map(async file => {
        try { return JSON.parse((await file.text()).replace(/^\uFEFF/, "")); }
        catch { throw Error("E16_INVALID_ENVELOPE"); }
    }));
    const item = await api("/e16", {E04, E11});
    byId("e16-intake").reset();
    await load(item.id);
    await refresh();
}, "send"));
byId("e16-review").addEventListener("submit", run(async event => {
    if (studioReview.filtered() || byId("e16-review").hidden) return;
    const outcome = event.submitter?.value ?? "publish";
    const approved = outcome === "publish" ? [...marked] : [];
    if (outcome === "publish" && !approved.length) throw Error("Select at least one checked observation");
    const promptKey = outcome === "publish"
        ? "Issue the selected observations as a fixed revision?"
        : "Send the submitted data back for correction?";
    if (!(await confirmDecision(local(promptKey)))) return;
    selected = await api("/e16/" + selected.id + "/review", {approved, outcome, reason: byId("reason").value});
    await refresh();
}, "decide"));
render();
run(async () => {
    session = await api("/me");
    if (session.role === "supplier") return location.replace("/?lang=" + document.documentElement.lang);
    if (session.role !== "operator") await refresh();
    else render();
})({preventDefault() {}});
