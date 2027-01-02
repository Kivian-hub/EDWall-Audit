"use strict";
const wfText = (en, ru) => (document.documentElement.lang === "ru" ? ru : en);

function wfField(labelText, el) {
  const wrap = document.createElement("label");
  wrap.append(namedNode("span", labelText), el);
  return wrap;
}

function wfInput(id, placeholder, type = "text", value = "") {
  const input = document.createElement("input");
  if (id) input.id = id;
  input.type = type;
  input.placeholder = placeholder;
  input.value = value;
  input.setAttribute("aria-label", placeholder);
  return input;
}

function wfSelect(items, label) {
  const sel = document.createElement("select");
  sel.setAttribute("aria-label", label);
  for (const [val, txt] of items) sel.append(new Option(txt, val));
  return sel;
}

function wfDownloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

function wfReadBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("FILE_READ_FAILED"));
    reader.onload = () => {
      const bytes = new Uint8Array(reader.result);
      let bin = "";
      for (let i = 0; i < bytes.length; i += 8192) {
        bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
      }
      resolve(btoa(bin));
    };
    reader.readAsArrayBuffer(file);
  });
}

function buildAccessPanel(onRefresh) {
  const panel = document.createElement("details");
  panel.id = "assigned-access-panel";
  panel.className = "panel";
  panel.append(namedNode("summary", wfText("Access assignments", "Назначения доступа")));
  const out = namedNode("p", "");
  out.setAttribute("role", "status");
  out.className = "workflow-result";
  const formHost = document.createElement("div");
  const listHost = document.createElement("div");
  const loadBtn = namedNode("button", wfText("Load assignments", "Загрузить назначения"));
  loadBtn.type = "button";
  loadBtn.dataset.wf = "load-assignments";

  const drawGrants = (data) => {
    listHost.replaceChildren();
    for (const g of data.grants || []) {
      const row = document.createElement("div");
      row.className = "actions";
      row.dataset.grantId = g.id;
      const obj=data.objects.find(o=>o.ref===g.ref);
      const area=obj?JSON.parse(obj.area):{};
      const label={pending:wfText("Pending","Ожидает"),active:wfText("Active","Действует"),revoked:wfText("Revoked","Отозвано")};
      row.append(namedNode("span", [g.subject,area.object_id,area.revision,label[g.state]||g.state,
        g.id.slice(0,8),JSON.parse(g.actions).map(assignmentTerms.operation).join(", ")].filter(Boolean).join(" · ")));
      if(g.instruction){
        const x=g.instruction;
        row.append(namedNode("p",[wfText("Instruction","Поручение"),x.owner,x.reason,x.at].join(" · ")));
      }else if(!g.replaced && session.role==="R05" && session.name===g.approver && g.state!=="pending"){
        const step=g.state==="active"?"revoke":"restore";
        const b=namedNode("button",step==="revoke"?wfText("Request revocation","Поручить отзыв"):
          wfText("Request restoration","Поручить восстановление"));
        b.type="button";
        const why=wfInput("",wfText("Access reason","Основание изменения доступа"));
        b.onclick=action(async()=>{
          if(!why.value.trim()){why.focus();return;}
          await api("assignments",{action:"instruct",request:step,id:g.id,reason:why.value.trim()});
          await loadPolicy(false);
        });
        row.append(why,b);
      }
      if (session.role === "R17" && g.state === "pending") {
        const b = namedNode("button", wfText("Apply", "Применить"));
        b.type = "button";
        b.className = "primary";
        b.onclick = action(async () => {
          const r = await api("assignments", {action: "apply", id: g.id});
          await loadPolicy(false);
          out.textContent = wfText("Applied", "Применено") + " · " + r.id;
        });
        row.append(b);
      }
      if (session.role === "R17" && g.state === "active") {
        const b = namedNode("button", wfText("Revoke", "Отозвать"));
        b.type = "button";
        b.onclick = action(async () => {
          const r = await api("assignments", {action: "revoke", id: g.id});
          await loadPolicy(false);
          out.textContent = wfText("Revoked", "Отозвано") + " · " + r.id;
        });
        row.append(b);
      }
      if (session.role === "R17" && g.state === "revoked" && !g.replaced) {
        const b = namedNode("button", wfText("Restore", "Восстановить"));
        b.type = "button";
        b.onclick = action(async () => {
          const r = await api("assignments", {action: "restore", id: g.id});
          await loadPolicy(false);
          out.textContent = wfText("Restored", "Восстановлено") + " · " + (r.id || g.id);
        });
        row.append(b);
      }
      listHost.append(row);
    }
    if (!listHost.childElementCount) listHost.append(namedNode("p", wfText("No assignments yet.", "Назначений пока нет.")));
  };

  let policySeq = 0;
  let policyBusy = null;
  const loadPolicy = async (rebuildForm = true) => {
    if (policyBusy) return policyBusy;
    listHost.inert = formHost.inert = true;
    panel.setAttribute("aria-busy","true");
    const job = (async () => {
      const data = await api("assignments", {action: "list"});
      if (rebuildForm && session.role === "R05") {
        formHost.replaceChildren(buildApproveForm(data, () => loadPolicy(false), out));
      }
      drawGrants(data);
      panel.dataset.policySeq = String(++policySeq);
    })();
    policyBusy = job;
    try { await job; } finally {
      if (policyBusy === job) {
        policyBusy = null;
        listHost.inert = formHost.inert = false;
        panel.removeAttribute("aria-busy");
      }
    }
  };
  loadBtn.onclick = action(() => loadPolicy(true));
  panel.ontoggle = () => { if (panel.open && !listHost.childElementCount) loadBtn.click(); };
  panel.append(loadBtn, out, formHost, listHost);
  return panel;
}

function buildApproveForm(data, refreshGrants, out) {
  const form = document.createElement("form");
  form.className = "fields";
  form.dataset.wf = "approve-grant";
  const subj = wfSelect((data.accounts || []).map((a) => [a.name, a.name + " (" + employeeTitle(a.role) + ")"]),
    wfText("Subject", "Участник"));
  const objs = (data.objects || []).map((o) => {
    let label = o.ref.slice(0, 8) + " · " + o.source;
    try {
      const ar = JSON.parse(o.area);
      label = [assignmentTerms.value("object_type",ar.object_type), ar.object_id, ar.revision, o.ref.slice(0, 8)].filter(Boolean).join(" · ");
    } catch {}
    return [o.ref, label];
  });
  const refSel = wfSelect(objs, wfText("Object", "Объект"));
  const fieldsIn = document.createElement("fieldset"), actionsIn = document.createElement("fieldset");
  function choices(host, title, items, selected, label) {
    host.className="grant-options";
    host.replaceChildren(namedNode("legend",title));
    for (const value of items) {
      const input=document.createElement("input");
      input.type="checkbox";
      input.value=value;
      input.checked=selected.includes(value);
      input.disabled=host===fieldsIn && value==="id";
      host.append(wfField(label(value),input));
    }
  }
  function refreshOptions() {
    const profile=data.accounts.find(a=>a.name===subj.value);
    const obj=data.objects.find(o=>o.ref===refSel.value);
    const kind=obj && JSON.parse(obj.area).object_type;
    const options=data.options;
    const analytic=["analysis","service","obligation"].includes(kind);
    const sheet=["sheet_register","sheet_row"].includes(kind);
    const role=profile?.role;
    const fields=analytic?["id","dataset"]:kind==="epc"?options.epcFields:
        options.fields.filter(x=>(x!=="attachment"||!sheet) &&
          (x!=="position"||kind==="submission"&&["R03","R05"].includes(role)));
    const rights=analytic?["analyze","export","receive",...(role==="R05"?["publish"]:[])]:
        kind==="epc"?options.epcRead:[
          ...options.read.filter(x=>x!=="attachment"||!sheet),
          ...(options.decisions[role]||[]),
          ...(kind==="findings"?options.findings[role]||[]:[]),
          ...(kind==="control_sheet"&&["R01","R02","R05"].includes(role)?["analyze"]:[])
        ];
    choices(fieldsIn,wfText("Fields","Поля"),fields,analytic?fields:["id","status","revision","object_type","document","name","package","module","discipline","source"],assignmentTerms.field);
    choices(actionsIn,wfText("Actions","Действия"),new Set(rights),analytic?["analyze"]:["card","history"],assignmentTerms.operation);
  }
  subj.onchange=refSel.onchange=refreshOptions;
  refreshOptions();
  const selected=box=>Array.from(box.querySelectorAll("input:checked"),input=>input.value);
  const submit = namedNode("button", wfText("Approve assignment", "Одобрить назначение"));
  submit.type = "submit";
  submit.className = "primary";
  form.onsubmit = action(async () => {
    const fields = selected(fieldsIn);
    const actions = selected(actionsIn);
    const res = await api("assignments", {
      action: "approve", subject: subj.value, ref: refSel.value, fields, actions,
    });
    out.dataset.json = JSON.stringify(res);
    out.textContent = wfText("Approved (pending)", "Одобрено, ожидает применения администратором") + " · " + res.id;
    await refreshGrants();
  });
  form.append(
    wfField(wfText("Subject", "Участник"), subj),
    wfField(wfText("Object", "Объект"), refSel),
    fieldsIn, actionsIn,
    submit,
  );
  return form;
}

function buildIntakePanel(onRefresh) {
  const panel = document.createElement("details");
  panel.id = "assigned-intake-panel";
  panel.className = "panel";
  panel.append(namedNode("summary", wfText("Intake and source binding", "Приём и привязка источников")));
  const out = namedNode("p", "");
  out.setAttribute("role", "status");
  out.className = "workflow-result";
  if (session.role === "R03") {
    const form = document.createElement("form");
    form.className = "fields";
    form.dataset.wf = "intake-register";
    const adapter = wfInput("", "adapter", "text", "local");
    const fileIn = wfInput("", wfText("Descriptor JSON", "Дескриптор JSON"), "file");
    fileIn.accept = ".json";
    const submit = namedNode("button", wfText("Register intake", "Зарегистрировать поставку"));
    submit.type = "submit";
    submit.className = "primary";
    form.onsubmit = action(async () => {
      if (!fileIn.files || !fileIn.files[0]) throw new Error("DESCRIPTOR_REQUIRED");
      const descriptor = await wfReadBase64(fileIn.files[0]);
      const res = await api("assigned/intake", {action: "register", adapter: adapter.value.trim(), descriptor});
      out.dataset.json = JSON.stringify(res);
      out.textContent = wfText("Registered delivery", "Поставка зарегистрирована") + " · #" + res.id + " · " + (res.event?.id || "");
    });
    form.append(wfField(wfText("Adapter", "Адаптер"), adapter),
      wfField(wfText("Descriptor JSON", "Дескриптор JSON"), fileIn), submit);
    panel.append(form, out);
    return panel;
  }
  const form = document.createElement("form");
  form.className = "fields";
  form.dataset.wf = "intake-bind";
  const delivery = wfInput("", "delivery", "number");
  const source = wfInput("", "source");
  const author = wfInput("", "author");
  const parent = wfInput("", "parent");
  const area = wfInput("", "area JSON");
  const details = wfInput("", "details JSON", "text", "{}");
  const submit = namedNode("button", wfText("Bind source", "Привязать источник"));
  submit.type = "submit";
  submit.className = "primary";
  form.onsubmit = action(async () => {
    const res = await api("assigned/intake", {
      action: "bind", delivery: Number(delivery.value), source: source.value.trim(),
      author: author.value.trim(), parent: parent.value.trim(),
      area: JSON.parse(area.value), details: JSON.parse(details.value || "{}"),
    });
    out.dataset.json = JSON.stringify(res);
    out.textContent = wfText("Bound source", "Источник привязан") + " · " + res.ref;
  });
  form.append(
    wfField("Delivery", delivery), wfField("Source", source), wfField("Author", author),
    wfField("Parent", parent), wfField("Area JSON", area), wfField("Details JSON", details), submit,
  );
  if(session.guidedIntake)receiptFields(panel,out,form);
  else panel.append(form, out);
  return panel;
}

function renderAssignedAdmin(list, onRefresh) {
  if (!session || !session.role) return;
  if (session.epcDispatch) list.append(epcDispatch());
  if (session.epcIntake) list.append(epcIntake());
  if (session.epcSelection) list.append(savedExtracts());
  if (["R03","R05"].includes(session.role)) list.append(equipmentQueue());
  if (session.role==="R03") list.append(selectedModelFacts());
  if (["R02","R03","R05","R09","R10","R11","R12","R13","R17"].includes(session.role)) list.append(referenceDesk());
  if (["R03","R05","R17"].includes(session.role)) list.append(inspectionQueue());
  if (["R03","R05","R17"].includes(session.role)) list.append(revisionIntake());
  if (["R03","R05","R17","R02","R13"].includes(session.role)) list.append(procurementReview());
  if (["R11","R06","R03","R02","R05","R13"].includes(session.role)) list.append(verifiedReleases());
  if (["R01","R02","R03","R04","R10","R11","R12"].includes(session.role)) list.append(revisionMailbox());
  if (["R01","R02","R03","R04","R10","R11","R12"].includes(session.role)) list.append(findingMailbox());
  if (["R01","R03","R05","R17"].includes(session.role)) list.append(controlQueue());
  if (session.role === "R05" || session.role === "R17") list.append(buildAccessPanel(onRefresh));
  if (session.role === "R03" || session.role === "R05") list.append(buildIntakePanel(onRefresh));
}

function equipmentQueue(){
  const t=wfText, panel=namedNode("details",""), list=namedNode("div",""), notice=namedNode("p","");
  const call=(action,data={})=>api("assigned/register-upload",{action,...data});
  panel.className="panel";notice.setAttribute("role","status");
  panel.append(namedNode("summary",t("Equipment register","Реестр изделий")));
  const button=(title,fn)=>{
    const b=namedNode("button",title);b.type="button";b.onclick=action(fn);return b;
  };
  const load=async()=>{
    const rows=await call("list");
    if(!panel.isConnected)return;
    list.replaceChildren();
    for(const {event,stats,approved} of rows){
      list.append(namedNode("h3",[event.project,"Equipment.csv",event.actor,event.at].join(" · ")),
        namedNode("p",[t("Records","Записи"),stats.rows,t("Equipment IDs","Номера изделий"),stats.equipment].join(" · ")),
        namedNode("p",stats.sha256),namedNode("p",event.id));
      if(approved)list.append(namedNode("p",t("Assignment submitted","Назначение передано")));
      else if(session.role==="R05"){
        list.append(namedNode("p",t("Allow this IM specialist to analyse and export the register.",
          "Разрешить этому эксперту IM анализировать реестр и выгружать результаты.")),
          button(t("Approve register access","Согласовать доступ к реестру"),async()=>{
            await call("approve",{delivery:event.delivery});await load();
          }));
      }
    }
  };
  if(session.role==="R03"){
    const file=wfInput("",t("Original equipment CSV","Реестр изделий CSV"),"file");file.accept=".csv";
    panel.append(file,button(t("Register equipment","Зарегистрировать реестр"),async()=>{
      if(!file.files[0]){file.focus();return;}
      try{
        const r=await call("equipment",{file:await wfReadBase64(file.files[0])});
        notice.textContent=t("Registered","Зарегистрировано")+" · "+r.event.id;file.value="";
        await load();
      }catch(e){
        notice.textContent=t("Check the file format, project and unique tag IDs.",
          "Проверьте формат файла, проект и уникальность идентификаторов тегов.");throw e;
      }
    }));
  }
  panel.append(button(t("Refresh register","Обновить реестр"),load),notice,list);
  panel.ontoggle=()=>{if(panel.open)action(load)();};
  return panel;
}

function buildWorkflowActions(ref, fields, onRefresh) {
  const kind = fields.object_type;
  const form = document.createElement("form");
  form.className = "fields";
  form.dataset.wfKind = kind || "";
  form.dataset.wfRef = ref;
  const out = namedNode("p", "");
  out.setAttribute("role", "status");
  out.className = "workflow-result";

  if (kind === "inspection") {
    return [inspectionResults(ref)];
  }

  const maps = {
    control_sheet: ["assigned/control", [
      ["submit", wfText("Submit revision", "Передать редакцию")],
      ["review", wfText("Review", "Проверить")],
      ["receive", wfText("Confirm return", "Подтвердить получение возврата")],
      ["accept_review", wfText("Accept review", "Принять проверку")],
      ["approve", wfText("Approve", "Утвердить")],
      ["release", wfText("Release", "Выпустить")],
      ["receive_release", wfText("Confirm release", "Подтвердить получение выпуска")],
    ]],
    submission: ["assigned/decision", [
      ["prepare", wfText("Prepare", "Подготовить")],
      ["technical_decision", wfText("Technical decision", "Техническое решение")],
      ["review", wfText("Review", "Проверить")],
      ["return", wfText("Return", "Вернуть")],
      ["approve", wfText("Approve", "Утвердить")],
      ["release", wfText("Release", "Выпустить")],
      ["accept", wfText("Accept", "Принять")],
    ]],
    technical: ["assigned/decision", [
      ["prepare", wfText("Prepare", "Подготовить")],
      ["technical_decision", wfText("Technical decision", "Техническое решение")],
      ["review", wfText("Review", "Проверить")],
      ["return", wfText("Return", "Вернуть")],
      ["approve", wfText("Approve", "Утвердить")],
      ["release", wfText("Release", "Выпустить")],
    ]],
    findings: ["assigned/round", [
      ["issue", wfText("Issue finding", "Выдать замечание")],
      ["answer", wfText("Answer finding", "Ответить на замечание")],
      ["recheck", wfText("Recheck finding", "Перепроверить замечание")],
      ["release_round", wfText("Release round", "Выпустить раунд")],
    ]],
    ds_enquiry: ["assigned/clarification", [
      ["issue", wfText("Issue enquiry","Выдать запрос")], ["receive", wfText("Receive","Получить")],
      ["answer", wfText("Answer","Ответить")], ["recheck", wfText("Recheck","Перепроверить")],
      ["acknowledge", wfText("Receive return","Получить возврат")], ["supplement", wfText("Supplement","Дополнить")],
      ["verify", wfText("Verify","Сверить")], ["technical", wfText("Confirm basis","Подтвердить основание")],
      ["review", wfText("Review","Проверить")], ["approve", wfText("Approve","Согласовать")],
      ["release", wfText("Release","Выпустить")], ["deliver", wfText("Deliver","Передать")],
    ]],
    correction: ["assigned/followup", [
      ["register", "register"], ["return", "return"], ["receive", "receive"], ["answer", "answer"],
      ["recheck", "recheck"], ["submit", "submit"], ["technical", "technical"], ["reconcile", "reconcile"],
      ["review", "review"], ["approve", "approve"], ["release", "release"], ["export", "export"],
    ]],
    supply: ["assigned/supply", [
      ["reconcile", wfText("Reconcile supply", "Сверить поставки")],
      ["review", wfText("Review", "Проверить")],
      ["approve", wfText("Approve", "Утвердить")],
      ["release", wfText("Release", "Выпустить")],
      ["export", wfText("Export accepted supply", "Выгрузить принятые поставки")],
    ]],
    sheet_register: ["assigned/sheets", [
      ["inspect", "inspect"], ["match_A", "match_A"], ["review", "review"],
      ["approve", "approve"], ["release", "release"], ["receive", "receive"], ["export", "export"],
    ]],
    sheet_row: ["assigned/sheets", [
      ["confirm", "confirm"], ["issue", "issue"], ["send", "send"],
      ["get_vendor", "get_vendor"], ["reply_vendor", "reply_vendor"],
      ["get_site", "get_site"], ["reply_site", "reply_site"], ["track", "track"],
      ["refer_A", "refer_A"], ["get_A", "get_A"], ["reply_A", "reply_A"],
      ["check_A", "check_A"], ["recheck", "recheck"],
    ]],
  };
  const spec = maps[kind];
  if (!spec) return [];
  const [endpoint, items] = spec;
  const actSel = wfSelect(items.map(([key,title]) => [key, title === key ? assignmentTerms.operation(key,kind) : title]), wfText("Action", "Действие"));
  const parentIn = wfInput("", wfText("Previous event number or reference", "Номер или ссылка на предыдущее событие"));
  const extraIn = wfInput("", wfText("Reference to a related record", "Ссылка на связанную запись"));
  const reasonIn = wfInput("", wfText("Reason or supporting data", "Основание или подтверждающие данные"));
  const syncBtn = namedNode("button", wfText("Fill latest event", "Подставить последнее событие"));
  syncBtn.type = "button";
  syncBtn.onclick = action(async () => {
    out.textContent = wfText("Loading history…", "Загрузка истории…");
    parentIn.value = "";
    submit.disabled = true;
    let rows;
    try {
      rows = await api("assigned?action=history&ref=" + ref);
    } catch (error) {
      out.textContent = wfText("Refresh failed", "Не удалось обновить историю");
      throw error;
    } finally {
      submit.disabled = false;
    }
    const last = rows[rows.length - 1];
    if (kind === "submission" || kind === "technical") {
      parentIn.value = String(rows.length);
    } else if (last) {
      parentIn.value = last.id || "";
      if (last.requested) reasonIn.value = JSON.stringify(last.requested);
    }
    out.textContent = wfText("History items", "Событий в истории") + ": " + rows.length;
  });
  const submit = namedNode("button", wfText("Execute action", "Выполнить действие"));
  submit.type = "submit";
  submit.className = "primary";
  form.onsubmit = action(async () => {
    const res = await submitWorkflow(endpoint, kind, ref, actSel.value, parentIn.value.trim(),
      extraIn.value.trim(), reasonIn.value.trim());
    if (typeof res === "string") {
      out.textContent = res;
    } else {
      const ev = res.event || res;
      out.dataset.json = JSON.stringify(res.rows ? res : ev);
      out.textContent = [wfText("Recorded", "Сохранено"), assignmentTerms.operation(ev.action || actSel.value, kind), assignmentTerms.value("status",ev.status) || "", ev.id || ""].filter(Boolean).join(" · ");
    }
  });
  form.append(
    wfField(wfText("Action", "Действие"), actSel),
    wfField(kind === "submission" || kind === "technical" ? wfText("Expected count", "Число решений") : wfText("Previous event", "Предыдущее событие"), parentIn),
    wfField(wfText("Target / Previous", "Цель / Предыдущий"), extraIn),
    wfField(wfText("Reason / Data", "Основание / Данные"), reasonIn),
    syncBtn, submit,
  );
  if(session.guidedIntake && kind==="ds_enquiry")correspondenceFields(form,actSel,parentIn,extraIn,reasonIn);
  if(session.guidedIntake && kind==="technical"){
    extraIn.parentElement.hidden=true;
    reasonIn.placeholder=wfText("Basis and decision","Основание и решение");
  }
  return [form, out];
}

async function submitWorkflow(endpoint, kind, ref, op, parent, extra, reason) {
  if (kind === "control_sheet") {
    return api(endpoint, {ref, action: op, previous: extra || null, parent: parent || null, reason});
  }
  if (kind === "submission" || kind === "technical") {
    return api(endpoint, {ref, expected: Number(parent || 0), action: op, reason});
  }
  if (kind === "findings") {
    return api(endpoint, {action: op, ref, parent: parent || null});
  }
  if (kind === "ds_enquiry") {
    const body = {ref, action: op, parent: parent || null};
    if (op === "issue") {
      const [orig, tech] = extra.split(",").map((s) => s.trim());
      body.original = orig;
      body.technical = tech;
    } else if (op === "answer" || op === "supplement") {
      body.submission = extra;
    }
    return api(endpoint, body);
  }
  if (kind === "correction") {
    if (op === "register") return api(endpoint, {ref, previous: extra || null, action: "register"});
    if (op === "export") {
      const resp = await auditRequest("/api/" + endpoint, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "export", ref, target: extra}),
      });
      if (!resp.ok) throw new Error("ACCESS_DENIED");
      wfDownloadBlob(await resp.blob(), "Audit-" + extra + ".zip");
      return wfText("Archive downloaded", "Архив скачан");
    }
    return api(endpoint, {ref, action: op, target: extra, parent, ...(op === "technical" ? {choice:reason} : {})});
  }
  if (kind === "supply") {
    if (op === "reconcile") return api(endpoint, {action: "reconcile", ref, previous: extra || parent});
    const res = await api(endpoint, {action: op, ref, parent});
    if (op === "export") {
      wfDownloadBlob(new Blob([JSON.stringify(res, null, 2)], {type: "application/json"}), "Audit-supply.json");
      return wfText("Supply exported", "Поставки выгружены");
    }
    return res;
  }
  if (kind === "sheet_register" || kind === "sheet_row") {
    if (op === "inspect") {
      const [registry, supply] = extra.split(",").map((s) => s.trim());
      return api(endpoint, {ref, action: "inspect", registry, supply});
    }
    const body = {ref, action: op, parent};
    if (op === "reply_vendor" || op === "reply_site" || op === "reply_A") {
      body.revision = extra || "01";
      body.amendment = JSON.parse(reason || "[]");
    }
    const res = await api(endpoint, body);
    if (op === "export") {
      wfDownloadBlob(new Blob([JSON.stringify(res, null, 2)], {type: "application/json"}), "Audit-sheets.json");
      return wfText("Sheets exported", "Листы выгружены");
    }
    return res;
  }
  return api(endpoint, {ref, action: op});
}

function renderCardActions(card, ref, fields, onRefresh) {
  if (!session || !session.role) return;
  if(fields.object_type==="control_sheet"){
    card.append(revisionActions(ref,fields));
    return;
  }
  if (/^R(?:1[89]|2[0-4])$/.test(session.role) || fields.object_type === "epc") {
    const dl = namedNode("button", fields.object_type === "epc"
      ? wfText("Save extract (JSON)", "Сохранить выписку (JSON)")
      : wfText("Download attachment", "Скачать вложение"));
    dl.type = "button";
    dl.onclick = action(() => auditDownload({href: "/api/assigned?action=attachment&ref=" + ref}));
    card.append(dl);
    return;
  }
  const nodes = buildWorkflowActions(ref, fields, onRefresh);
  if (!nodes.length) return;
  const box = document.createElement("details");
  box.className = "assigned-workflow";
  box.append(namedNode("summary", wfText("Record actions", "Действия по записи")), ...nodes);
  card.append(box);
}
