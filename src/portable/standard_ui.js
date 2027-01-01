function standardMapping(state) {
    const {$,t,option,columns,el,invalidate,display}=state;
    const normalized = v => v.toLowerCase().trim().replace(/[_\s-]/gu,"");
    function guess(names) {
        const keys = names.filter(Boolean).map(normalized);
        const hits = state.table.columns.filter(col => keys.includes(normalized(col)));
        return hits.length === 1 ? hits[0] : "";
    }
    function select(select, preferred, kind = "skipped") {
        const empty = option("",t(kind));
        empty.dataset.std = kind;
        select.replaceChildren(empty,...state.table.columns.map(c => option(c)));
        select.value = preferred;
    }
    function attributes() {
        const items = new Map();
        const present = new Set(state.table && $("class").value ? state.table.rows.map(row => String(row.cells.get($("class").value)?.value)) : []);
        for (const rule of state.pub.rules) {
            if (rule.stage !== $("stage").value) continue;
            const c = state.pub.classes.get(rule.classId);
            if (present.size && ![c.code,c.name,c.id].some(k => present.has(k))) continue;
            if (!items.has(rule.code) || rule.unit) items.set(rule.code,rule);
        }
        return items;
    }
    function mapFields() {
        invalidate();
        columns.clear();
        $("fields").replaceChildren();
        if (!state.table || !state.pub) return;
        const items = attributes();
        if (items.size * state.table.columns.length > 30000 || items.size > 500) {
            display("tooLarge",true);
            $("run").disabled = true;
            return;
        }
        for (const [code, rule] of items) {
            const row = el("div");
            row.className = "std-field";
            row.append(el("strong", [code,rule.title].filter(Boolean).join(" · ")));
            const choice = (kind, names) => {
                const label = el("label"), caption = el("span",t(kind)), menu = el("select");
                caption.dataset.std = kind;
                select(menu,guess(names));
                menu.dataset.property = code;
                menu.dataset.field = kind;
                menu.addEventListener("change",invalidate);
                label.append(caption,menu);row.append(label);
                return menu;
            };
            const field = choice("column",[code,rule.title]);
            const unit = rule.unit ? choice("unit",[code+"_unit",rule.title+"_unit",code+"_ед",code+"_единица"]) : null;
            columns.set(code,{field,unit});
            $("fields").append(row);
        }
        if (!items.size) display("unknownClass",true);
        linkedOptions();
    }
    function linkedRules() {
        if (!state.pub) return [];
        return state.pub.rules.filter(r => r.stage===$("stage").value && columns.has(r.code) &&
            ["decimal","number","integer"].includes(r.kind) && r.state!=="notApplicable");
    }
    function linkedOptions() {
        $("link-options").hidden=!state.related;
        $("unlink").hidden=!$("other").files.length;
        if (!state.related || !state.pub || !state.table) return;
        const selected=$("link-class").value;
        const ids=new Set(linkedRules().map(r=>r.classId));
        $("link-class").replaceChildren(...[...ids].map(id=>option(id,state.pub.classes.get(id).code)));
        if(ids.has(selected))$("link-class").value=selected;
        linkedProperties();
    }
    function linkedProperties() {
        const previous=$("link-property").value;
        const rules=linkedRules().filter(r=>r.classId===$("link-class").value);
        $("link-property").replaceChildren(...rules.map(r=>option(r.code)));
        if(rules.some(r=>r.code===previous))$("link-property").value=previous;
        linkedColumns();
    }
    function linkedColumns() {
        invalidate();
        const code=$("link-property").value;
        for (const [key,names] of [["tag",["tag","тег","equipment tag","обозначение"]],["field",[code]],["unit",[code+"_unit",code+"_ед"]]]) {
            const menu=$("link-"+key);
            const label=option("",t("choose"));label.dataset.std="choose";
            menu.replaceChildren(label,...state.related.columns.map(c=>option(c)));
            const matches=state.related.columns.filter(c=>names.some(n=>normalized(n)===normalized(c)));
            menu.value=matches.length===1?matches[0]:"";
        }
    }
    return {guess,select,attributes,mapFields,linkedOptions,linkedProperties,linkedColumns};
}

function exportStandardFindings({report,journal,csv,t,value}){
    const a=report.record, comments=new Map();
    for (const entry of journal) {
        if (!["comment","documentChecked"].includes(entry.action) || entry.sourceHash!==a.sourceHash ||
            entry.publicationHash!==a.publicationHash || entry.relatedHash!==a.relatedHash || entry.project!==a.project || entry.revision!==a.revision ||
            entry.stage!==a.stage || entry.sheet!==a.sheet) continue;
        const key=JSON.stringify([entry.cell,entry.property,!!entry.linked]);
        if (!comments.has(key)) comments.set(key,[]);
        comments.get(key).push(entry.reason);
    }
    csv("Audit-checks.csv",[
        ["project","revision","standard","stage","tag","class","property","value","unit","expected","status","source","sheet","cell","reviewer","reason","comments","source_sha256","standard_sha256","compared_with","register_sha256"],
        ...report.results.map(r=>[a.project,a.revision,a.standard,a.stage,r.tag,r.classId,r.property,r.value,r.unit,
            r.expected,t(r.status),r.source,r.sheet,r.cell,value("reviewer"),value("reason"),
            comments.get(JSON.stringify([r.cell,r.property,!!r.linked]))?.join(" / ")||"",r.linked?a.relatedHash:a.sourceHash,a.publicationHash,r.requirement,a.sourceHash])
    ]);
}

function initializeStandardReview() {
    const $ = key => byId("std-" + key);
    const t = key => standardLabels[byId("lang").value === "ru" ? "ru" : "en"][key];
    const el = (name, content = "") => {
        const node = document.createElement(name);
        node.textContent = content;
        return node;
    };
    const option = (key, label) => new Option(label || key, key);
    const enc = new TextEncoder();
    const maxLog = 8 * 1024 * 1024;
    const {requireThat} = StandardCheck;
    let pub, table, report, pending = 0, page = 0, current = null, returnTo = null;
    let journal = [], dirty = false, noticeKey = "chooseFiles", noticeError = false;
    let related = null;
    const columns = new Map();
    const changes = new Map();
    const value = id => $(id).value.trim();
    const perPage = 20;
    let generation = 0;
    const documents = AuditLinks.review({
        project:() => value("project"),
        choose:project => {
            if (project !== project.trim() || project.length > $("project").maxLength) throw Error("project");
            $("project").value = project;
            projectNames();
        },
        host:$("documents"), change() { ++generation;dirty=true;drawLog(); }
    });
    AuditPDF.mount(registry => {
        if (!documentLinks.merge(registry)) documents.merge(registry);
    });
    $("document").onchange=()=>AuditPDF.file($("document").files[0],value("doc-revision"),value("project"));
    const picker=el("select"), savedProjects=new Set();
    picker.setAttribute("aria-label",document.documentElement.lang==="ru"?"Выбор проекта":"Select project");
    $("project").after(picker);
    function projectNames(){
        const current=value("project");
        if(current)savedProjects.add(current);
        const ru=byId("lang").value==="ru";
        picker.replaceChildren(new Option(ru?"Новый проект":"New project",""),
            ...[...savedProjects].map(name=>new Option(name,name)));
        picker.value=current;
    }
    picker.onchange=()=>{
        $("project").value=picker.value;
        $("project").dispatchEvent(new Event("input"));
        $("project").dispatchEvent(new Event("change"));
        if(!value("project"))$("project").focus();
    };
    byId("lang").addEventListener("change",projectNames);
    projectNames();
    $("project").addEventListener("change",() => {
        projectNames();
        const name = value("project");
        AuditPDF.publication(pub,name);
        if (![table, related].every(item => matchesModelProject(item, name))) display("modelProject",true);
        else if (!pending && $("other").files.length && !related) void loadRelated(false);
    });
    const display = (key, error = false) => {
        noticeKey = t(key) ? key : "invalid";
        noticeError = error;
        $("notice").textContent = t(noticeKey);
        $("notice").dataset.error = String(error);
    };
    function closeOrigin() {
        returnTo?.closest("tr")?.removeAttribute("data-active");
        $("origin").hidden=true;
        $("diff").replaceChildren();
        $("original").replaceChildren();
        $("location").textContent=$("comment").value=$("document").value="";
        current=returnTo=null;
    }
    function invalidate() {
        closeOrigin();
        report = null;
        documents.refresh();
        $("origin").hidden = $("report").hidden = $("review").hidden = true;
        $("feedback").textContent = $("comment").value = $("reason").value = "";
        $("rows").replaceChildren();
        $("run").disabled = !table || !pub || !!pending || (!!$("other").files.length && !related);
        $("linked").hidden = !(table && pub);
        $("template").disabled = !pub || !!pending;
        display(pub && table ? "ready" : "chooseFiles");
    }
    function updateStages() {
        $("stage").disabled = !pub;
        $("stage").replaceChildren(...(pub?.stages || []).map(s => option(s.id, s.name)));
        if (pub?.stages.some(s => s.name === "FEED")) {
            $("stage").value = pub.stages.find(s => s.name === "FEED").id;
        }
        $("meta").textContent = pub ? [pub.file, pub.meta.profile, pub.meta.revision].join(" · ") : "";
    }
    const {guess,select,attributes,mapFields,linkedOptions,linkedProperties,linkedColumns}=standardMapping({
        get pub(){return pub;},get table(){return table;},get related(){return related;},
        $,t,option,columns,el,invalidate,display
    });
    function resetRelated() {
        changes.set("other",(changes.get("other")||0)+1);
        related=null;$("other").value="";$("other-sheet").replaceChildren();$("other-books").hidden=true;
        linkedOptions();invalidate();
    }
    async function loadRelated(workbook) {
        const file=$("other").files[0];
        if(!file)return resetRelated();
        const ticket=(changes.get("other")||0)+1;
        changes.set("other",ticket);
        related=null;pending++;
        linkedOptions();invalidate();display("loading");
        let error;
        try {
            requireThat(file.size<=limit,"tooLarge");
            if(workbook){
                $("other-sheet").replaceChildren();$("other-books").hidden=true;
                if(/\.xlsx$/i.test(file.name)){
                    const book=await openWorkbook(new Uint8Array(await file.arrayBuffer()));
                    if(changes.get("other")!==ticket)return;
                    $("other-sheet").replaceChildren(...book.sheets.map(s=>option(s.getAttribute("name"))));
                    $("other-books").hidden=false;
                }
            }
            const data=await readInput(file,$("other-sheet").value||null);
            requireThat(data.rows.length && data.rows.length<=12000 && data.columns.length<=250,"tooLarge");
            requireThat(matchesModelProject(data,value("project")),"modelProject");
            if(changes.get("other")===ticket)related=data;
        } catch(e){error=e.message;}
        finally {
            pending--;invalidate();linkedOptions();
            if(error&&changes.get("other")===ticket)display(error,true);
        }
    }
    function setup() {
        $("map").hidden = !(pub && table);
        if (table && pub) {
            select($("tag"),guess(["tag","тег","обозначение","equipment tag","objectId"]),"choose");
            select($("class"),guess(["class","класс","classId","class_code","код класса"]),"choose");
            $("map").open = !$("tag").value || !$("class").value;
        }
        mapFields();
    }
    function mapping() {
        return {tag:$("tag").value,cls:$("class").value,
            fields:Object.fromEntries([...columns].map(([key,c])=>[key,c.field.value])),
            units:Object.fromEntries([...columns].map(([key,c])=>[key,c.unit?.value || ""]))};
    }
    async function load(kind) {
        const type = kind === "sheet" ? "table" : kind;
        const ticket = (changes.get(type) || 0) + 1;
        changes.set(type,ticket);
        if (type === "file") {pub = null;updateStages();} else table = null;
        if (kind === "table") {
            $("sheet").replaceChildren();
            $("sheets").hidden = true;
        }
        pending++;
        setup();
        display("loading");
        const file = $(type).files[0];
        let error;
        try {
            requireThat(file && file.size <= limit, "tooLarge");
            if (type === "file") {
                const loaded = await StandardCheck.publication(file);
                if (changes.get(type) !== ticket) return;
                requireThat(loaded.meta.project_id.length <= $("project").maxLength &&
                    loaded.meta.project_id === loaded.meta.project_id.trim(),"invalid");
                requireThat([table,related].every(item => matchesModelProject(item,loaded.meta.project_id)),"modelProject");
                pub = loaded;
                updateStages();
                $("project").value = pub.meta.project_id;
                projectNames();
                AuditPDF.publication(pub, pub.meta.project_id);
            } else {
                if (kind === "table" && /\.xlsx$/i.test(file.name)) {
                    const workbook = await openWorkbook(new Uint8Array(await file.arrayBuffer()));
                    if (changes.get(type) !== ticket) return;
                    $("sheet").replaceChildren(...workbook.sheets.map(s => option(s.getAttribute("name"))));
                    $("sheets").hidden = false;
                }
                const parsed = await readInput(file, $("sheet").value || null);
                requireThat(parsed.rows.length && parsed.rows.length <= 12000 && parsed.columns.length <= 250,"tooLarge");
                requireThat(matchesModelProject(parsed,value("project")),"modelProject");
                if (changes.get(type) === ticket) table = parsed;
            }
        } catch (e) {
            if (type === "file" && changes.get(type) === ticket) AuditPDF.publication(null,"");
            error = e.message;
        }
        finally {
            pending--;
            setup();
            if (error && changes.get(type) === ticket) {
                // A rejected file can be chosen again after correcting the
                // project, even if the browser suppresses same-file changes.
                if (error === "modelProject") {
                    $(type).value = "";
                    if (type === "table") {
                        $("sheet").replaceChildren();
                        $("sheets").hidden = true;
                    }
                }
                display(error,true);
            }
        }
    }
    async function sample() {
        if (pending) return;
        resetRelated();
        $("file").value = $("table").value = "";
        $("sheet").replaceChildren();$("sheets").hidden = true;
        const sampleRows = [
            "Tag,Class,POWER,POWER_unit,VOLTAGE,VOLTAGE_unit",
            "M-101,MOTOR,110,kW,400,V","M-102,MOTOR,,kW,400,V",
            "M-103,MOTOR,75,W,400,V","M-104,MOTOR,90,kW,900,V"
        ];
        const data = await readInput(new File([sampleRows.join("\r\n")],t("sampleFile")),null);
        const example = {file:t("sampleName"), digest:"demo-v1", meta:{profile:"EDWall",revision:"R1",project_id:"Demo"},
            stages:[{id:"design",name:byId("lang").value === "ru" ? "Проектирование" : "Design"}],
            classes:new Map([["MOTOR",{code:"MOTOR",id:"MOTOR",name:"Motor"}]]),
            masks:new Map([["MOTOR",[{class_id:"MOTOR",dialect:"ECMAScript",match_mode:"full",case_sensitive:"true",expression:"^M-[0-9]{3}$"}]]]),
            rules:[["POWER","kW","250"],["VOLTAGE","V","690"]].map(([code,unit,high])=>({
                classId:"MOTOR",stage:"design",kind:"decimal",state:"required",code,unit,low:"0",high
            }))};
        table=data;pub=example;
        $("project").value=t("sampleName");$("revision").value="R1";
        pub.meta.project_id = value("project");
        projectNames();
        AuditPDF.publication(pub, value("project"));
        updateStages();setup();display("sampleNote");
    }
    function csv(name, rows) {
        const quote = value => {
            let s = String(value ?? "");
            if (/^[\s\u0000-\u001f]*[=+@-]/.test(s)) s="'"+s;
            return '"' + s.replaceAll('"','""') + '"';
        };
        saveFile(name,"\uFEFF"+rows.map(r=>r.map(quote).join(",")).join("\r\n")+"\r\n","text/csv;charset=utf-8");
    }
    function template() {
        const codes = new Set(["Tag","Class"]);
        for (const item of attributes().values()) {
            codes.add(item.code);
            if (item.unit) codes.add(item.code+"_unit");
        }
        csv("Equipment.csv",[[...codes]]);display("docTip");
    }
    function check() {
        invalidate();
        const project=value("project"),revision=value("revision");
        if (!project || !revision) return display("fill",true);
        try {
            requireThat([table,related].every(item => matchesModelProject(item,project)),"modelProject");
            const map=mapping();
            const results=StandardCheck.evaluate(pub,table,$("stage").value,map);
            let link;
            if (related) {
                link={property:value("link-property"),equipmentClass:value("link-class"),
                    tag:$("link-tag").value,field:$("link-field").value,unit:$("link-unit").value};
                const comparisons=checkLinkedRegister(table,map,related,link,pub.classes,150000-results.length);
                results.push(...comparisons);
            }
            const stage=$("stage").selectedOptions[0].textContent;
            const standard=pub.meta.revision;
            const record={project,revision,standard,stage,source:table.name,sourceHash:table.sha256,
                publication:pub.file,publicationHash:pub.digest,sheet:table.sheet||""};
            if (related) Object.assign(record,{related:related.name,relatedHash:related.sha256,relatedSheet:related.sheet || "",link});
            const prior=journal.find(r=>r.project===project && r.stage===stage && r.revision===revision && r.sheet===record.sheet);
            if (prior && (prior.sourceHash!==record.sourceHash || prior.publicationHash!==record.publicationHash || prior.relatedHash!==record.relatedHash)) {
                return display("sameFile",true);
            }
            const used = new Set([map.tag,map.cls,...Object.values(map.fields),...Object.values(map.units)]);
            report={record,results,unmapped:table.columns.filter(c=>!used.has(c))};
            $("filter").value="all";$("search").value="";page=0;
            $("report").hidden=$("review").hidden=false;
            display("docTip");drawReport();$("summary").scrollIntoView({block:"nearest"});
        } catch(e) {display(e.message,true);}
    }
    const studio = () => document.documentElement.dataset.interface === "studio";
    function sourceRow(data, location) {
        const source=data.rows.find(row=>row.index===location.row);
        $("original").replaceChildren();
        for (const [k,cell] of source.cells) {
            const dt=el("dt",k),dd=el("dd",cell.value??"—");
            if (k===location.column) dt.className=dd.className="selected";
            $("original").append(dt,dd);
        }
    }
    function openRow(item,button) {
        if (!button.isConnected || byId("standard-page").hidden) return;
        closeOrigin();
        current=item;returnTo=button;
        button.closest("tr").dataset.active="true";
        $("proof").hidden=item.status!=="evidence";
        $("doc-revision").value=$("doc-status").textContent="";
        $("origin").hidden=false;
        $("diff").hidden=!studio();
        const data=item.linked?related:table;
        const address=(file,place)=>[file.name,file.sheet,place.cell].filter(Boolean).join(" · ");
        const original=[address(data,item),item.column||t("columnMissing"),t(item.status),item.requirement].filter(Boolean).join(" · ");
        $("location").textContent=original;
        sourceRow(data,item);
        if (studio()) {
            $("diff").append(el("strong",[item.tag,item.property,t(item.status)].join(" · ")));
            const show=(file,place)=>{
                const action=el("button",place.cell);
                action.type="button";
                action.onclick=()=>{
                    if (current!==item || !action.isConnected) return;
                    sourceRow(file,place);
                    $("location").textContent=address(file,place);
                    $("original").scrollIntoView({block:"nearest"});
                };
                return action;
            };
            const rule={label:t("rule"),value:item.expected,address:[pub.file,pub.meta.revision].join(" · ")};
            studioPair($("diff"),[
                {label:t("value"),value:[item.value || "—",item.unit].filter(Boolean).join(" "),
                 address:address(data,item),action:show(data,item)},
                item.reference ? {label:t("equipmentRef"), value:item.expected,address:address(table,item.reference),
                    action:show(table,item.reference)} : item.linked ? {label:t("equipmentRef"),value:t(item.status),address:table.name} : rule
            ]);
        }
        $("origin").focus();
    }
    function drawTable() {
        if(!report)return;
        closeOrigin();
        $("context").hidden=!studio();
        const {project,revision,stage,source,standard}=report.record;
        $("context").textContent=[project,source,revision,stage,"Standard "+standard,t("localOnly")].join(" · ");
        const headings=Array.from($("rows").closest("table").querySelectorAll("th"),th=>th.textContent);
        const mode=value("filter"),needle=value("search").toLowerCase();
        const items=report.results.filter(r=>(mode==="all"||(mode==="ok")===(r.status==="ok")) &&
            [r.tag,r.property,r.classId,r.value,r.cell,t(r.status)].some(v=>v.toLowerCase().includes(needle)));
        page=Math.min(page,Math.max(0,Math.ceil(items.length/perPage)-1));
        const start=page*perPage;
        $("rows").replaceChildren();
        for(const r of items.slice(start,start+perPage)){
            const row=el("tr");
            row.dataset.result=r.status==="ok"?"ok":"issue";
            for(const v of [r.tag,r.classId,r.property,[r.value,r.unit].filter(Boolean).join(" "),r.expected,t(r.status)]) row.append(el("td",v||"—"));
            const button=el("button",r.linked?r.source+" · "+r.cell:r.cell);
            button.type="button";button.title=[r.source,r.sheet,r.cell].filter(Boolean).join(" · ");
            button.onclick=()=>openRow(r,button);
            row.onclick=event=>{ if (studio() && !event.target.closest("button")) openRow(r,button); };
            const td=el("td");td.append(button);row.append(td);$("rows").append(row);
            for (const cell of row.cells) cell.dataset.label=headings[cell.cellIndex];
        }
        $("prev").disabled=!page;$("next").disabled=start+perPage>=items.length;
        $("count").textContent=items.length?(start+1)+"–"+Math.min(items.length,start+perPage)+" / "+items.length:t("emptyResult");
    }
    function issues() {
        return report.results.filter(r=>r.status!=="ok").map(r=>JSON.stringify([r.tag,r.classId,r.property,r.status]));
    }
    function drawReport(){
        if (!report) return;
        const bad=issues(),good=report.results.length-bad.length;
        const prev=journal.find(r=>r.project===report.record.project&&r.stage===report.record.stage&&r.revision!==report.record.revision&&Array.isArray(r.findings));
        let summary=[t("rows")+" · "+table.rows.length,t("failed")+" · "+bad.length,t("passed")+" · "+good];
        if(prev){
            const earlier=new Set(prev.findings),now=new Set(bad);
            summary.push(t("closed")+" · "+[...earlier].filter(k=>!now.has(k)).length,t("newIssues")+" · "+[...now].filter(k=>!earlier.has(k)).length);
        }
        if(related)summary.push(t("linkRows")+" · "+related.rows.length);
        if(report.unmapped.length)summary.push(t("unused")+" · "+report.unmapped.join(", "));
        $("summary").textContent=summary.join("  /  ");
        $("scope").textContent=bad.length?t("notReviewed"):t("eligible")+" · "+good;
        $("issue").disabled=bad.length>0||!good;
        drawTable();
    }
    function drawLog(){
        $("log-save").disabled=!journal.length && !documents.hasAny();
        $("events").replaceChildren();
        for (const event of journal) {
            const item=el("li");
            item.append(el("strong",[event.project,event.revision,event.stage,t(event.action)].join(" · ")),
                el("p",[event.source,event.sheet,event.cell,event.tag,event.property,event.reviewer,event.reason].filter(Boolean).join(" · ")),
                el("small",[event.at,event.publication,event.standard].join(" · ")));
            $("events").append(item);
        }
    }
    function add(entry){
        const list=[{...report.record,at:new Date().toISOString(),...entry},...journal];
        if(list.length>1000 || enc.encode(JSON.stringify(list)).length>maxLog-1024){
            display("tooMany",true);
            return false;
        }
        journal=list;++generation;dirty=true;drawLog();return true;
    }
    async function decide(action){
        if(!report)return;
        const reviewer=value("reviewer"),reason=value("reason");
        const message=(key,isError=true)=>{
            $("feedback").textContent=t(key);$("feedback").dataset.error=String(isError);
        };
        if(!reviewer||!reason)return message("sign");
        const findings=issues();
        let packet;
        if(action==="approved"){
            if(findings.length)return message("notReviewed");
            const values=report.results.filter(r=>!r.linked).map(({tag,classId,property,value,unit,source,sheet,cell})=>
                ({tag,classId,property,value,unit,source,sheet,cell}));
            const {project,revision,standard,stage}=report.record;
            packet={format:"edwall.audit.review.v1",project,revision,standard,stage,issuedAt:new Date().toISOString(),
                decision:"reviewed",reason,reviewer,values};
            const source=report, version=generation;
            try { if ($("transfer-links").checked) await documents.attach(packet); }
            catch { return message("linkError"); }
            if(source!==report || version!==generation || reviewer!==value("reviewer") || reason!==value("reason"))
                return message("linkError");
            if(!values.length||values.length>10000||enc.encode(JSON.stringify(packet)).length>maxLog||
                values.some(r=>Object.entries(r).some(([k,v])=>v.length>(k==="value"?4096:512))))return message("issueLimit");
        }
        if(!add({action,reviewer,reason,findings}))return message("tooMany");
        if(packet)saveFile("Audit-review.json",JSON.stringify(packet),"application/json;charset=utf-8");
        else csvReport();
        $("reason").value="";message("recorded",false);
    }
    function csvReport(){exportStandardFindings({report,journal,csv,t,value});}
    async function restore(){
        const input=$("log-open");
        try{
            if(dirty){$("log-status").textContent=t("historyWarning");return;}
            const version = generation;
            const file=input.files[0];requireThat(file && file.size<=maxLog);
            const raw=JSON.parse(await file.text());
            requireThat(raw.format==="edwall.audit.history.v1" && Array.isArray(raw.entries)&&raw.entries.length<=1000);
            for(const entry of raw.entries){
                requireThat(["comment","sentBack","approved","documentChecked"].includes(entry.action)&&
                    ["at","project","revision","publication","standard","stage","source","sourceHash","publicationHash","reason","sheet","reviewer"].every(k=>typeof entry[k]==="string")&&
                    ["cell","property","tag"].every(k=>entry[k]===undefined||typeof entry[k]==="string")&&
                    (!entry.findings||(Array.isArray(entry.findings)&&entry.findings.every(s=>typeof s==="string"))));
            }
            const applyLinks = await documents.read(Object.hasOwn(raw,"documentLinks") ? raw.documentLinks : []);
            if(dirty || generation!==version)throw new Error("historyWarning");
            applyLinks(); ++generation;
            journal=raw.entries;invalidate();drawLog();$("log-status").textContent=t("restored");
        } catch (e){$("log-status").textContent=t("logInvalid");}
        finally{input.value="";}
    }
    function translate(){
        for (const node of document.querySelectorAll("[data-std]")) node.textContent=t(node.dataset.std);
        display(noticeKey,noticeError);
        $("feedback").textContent=$("log-status").textContent="";
        documents.refresh();drawLog();drawReport();
    }
    $("other").onchange=()=>loadRelated(true);
    $("other-sheet").onchange=()=>loadRelated(false);
    $("unlink").onclick=resetRelated;
    $("link-class").onchange=linkedProperties;
    $("link-property").onchange=linkedColumns;
    for(const key of ["link-tag","link-field","link-unit"])$(key).onchange=invalidate;
    $("log-open").onchange=restore;
    $("transfer-links").onchange=$("save-links").onchange=()=>{++generation;};
    $("log-save").onclick=async()=>{
        const version=generation;
        const saved={format:"edwall.audit.history.v1",entries:journal};
        try {
            if (documents.hasAny() && $("save-links").checked) saved.documentLinks=await documents.backup();
            if (generation!==version) throw Error("changed");
            const data=JSON.stringify(saved);
            if(enc.encode(data).length>maxLog) {
                $("log-status").textContent=t("historySize");
                return;
            }
            saveFile("Audit-history.json",data,"application/json;charset=utf-8");
            dirty=documents.hasAny() && !saved.documentLinks;
            $("log-status").textContent=dirty?t("logOnly"):"";
        } catch { $("log-status").textContent=t("linkError"); }
    };
    $("run").onclick=check;
    $("csv").onclick=csvReport;
    $("sample").onclick=()=>sample().catch(()=>display("invalid",true));
    $("template").onclick=template;
    $("stage").onchange=$("class").onchange=mapFields;
    $("tag").onchange=$("revision").oninput=$("project").oninput=invalidate;
    for (const key of ["file","table","sheet"]) $(key).onchange=()=>load(key);
    $("prev").onclick=()=>{page--;drawTable();};
    $("next").onclick=()=>{page++;drawTable();};
    $("filter").onchange=$("search").oninput=()=>{page=0;drawTable();};
    $("close").onclick=()=>{const focus=returnTo;closeOrigin();focus?.focus();};
    $("origin").addEventListener("keydown",event=>{
        if (event.key==="Escape" && !event.isComposing) $("close").click();
    });
    byId("interface").addEventListener("change",drawTable);
    byId("main-content").querySelector("nav").addEventListener("click",event=>{
        if (event.target.closest("button[id^=workspace-]") && byId("standard-page").hidden) closeOrigin();
    });
    $("tag-documents").onclick=()=>{ if(current) documents.show(current.tag); };
    $("comment-add").onclick=()=>{
        if(!current||!value("comment"))return $("comment").focus();
        const {cell,property,tag}=current;
        if(add({action:"comment",reviewer:value("reviewer"),reason:value("comment"),cell,property,tag,linked:!!current.linked})){
            $("comment").value="";$("location").textContent+=" · "+t("recorded");
        }
    };
    $("document-check").onclick=async()=>{
        const file=$("document").files[0], item=current;
        const reviewer=value("reviewer"),reason=value("comment");
        if(!file || !file.size || file.size>limit || file.name!==item?.value || !reviewer || !reason){
            $("doc-status").textContent=t("docError");return;
        }
        const revision=value("doc-revision");
        const digest=await StandardCheck.hash(await file.arrayBuffer());
        if(!report || current!==item || item.status!=="evidence" || file!==$("document").files[0])return;
        if (reviewer!==value("reviewer") || reason!==value("comment") || revision!==value("doc-revision")) return;
        let next;
        try { next=documents.checked(item,digest,revision,reviewer,reason); }
        catch { $("doc-status").textContent=t("linkError");return; }
        if(!add({action:"documentChecked",reviewer,reason,cell:item.cell,property:item.property,tag:item.tag,
                document:file.name,documentHash:digest,documentRevision:revision}))return;
        documents.commit(next);
        item.status="ok";
        item.expected=t("documentChecked")+" · "+reviewer;
        $("comment").value="";
        drawReport();
        $("summary").scrollIntoView({block:"nearest"});
    };
    $("return").onclick=()=>decide("sentBack");
    $("issue").onclick=()=>decide("approved");
    display("chooseFiles");translate();
    byId("lang").addEventListener("change",translate);
    // Keep an incoming model or an external source link in the workspace that can open it.
    if (!incomingModel && location.hash !== "#reconciliation" && !deepLink.has("operation")) {
        byId("workspace-standard").click();
    }
    for (const id of ["source","right"]) {
        byId(id).addEventListener("change", () => byId("workspace-reconciliation").click());
    }
    const inResults = () => !byId("standard-page").hidden && !$("report").hidden;
    function focusResult(event) {
        if (!inResults()) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        $("search").focus();
        $("search").select();
    }
    byId("jump-filter").addEventListener("click",focusResult,true);
    document.addEventListener("keydown",event=>{
        if (!event.defaultPrevented && !event.isComposing && !event.altKey && !event.shiftKey &&
            (event.ctrlKey || event.metaKey) && event.code==="KeyK" && !document.querySelector("dialog[open]")) {
            focusResult(event);
        }
    },true);
}
