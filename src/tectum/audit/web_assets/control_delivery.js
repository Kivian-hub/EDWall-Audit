"use strict";
// All transitions are checked by the same named routes used by other Audit clients.
function controlQueue() {
  const tr=wfText;
  const queue=namedNode("details",""), contents=namedNode("div",""), result=namedNode("p","");
  result.setAttribute("role","status");queue.className="panel";
  const refresh=namedNode("button",tr("Refresh tasks","Обновить задания"));
  const labels={
    assigned:tr("Assignment approved","Назначение согласовано"),
    enabled:tr("Ready for upload","Ожидается загрузка"),
    sent:tr("Sent by author","Передано автором"),
    registered:tr("Registered","Зарегистрировано"),
    bound:tr("Assignments submitted for application","Назначения переданы для применения")
  };
  const call=(action,params={})=>api("assigned/control-delivery",{action,...params});
  let generation=0;
  const upload=async input=>wfReadBase64(input.files[0]);
  function field(parent,label,type="text"){
    const node=wfInput("",label,type); node.required=true;
    parent.append(wfField(label,node));return node;
  }
  function choose(parent,label,people,role,optional){
    const options=people.filter(p=>p.role===role).map(p=>[p.name,p.name]);
    const sel=wfSelect([["",optional?tr("None","Нет"):tr("Choose…","Выберите…")],...options],label);
    sel.required=!optional;parent.append(wfField(label,sel));return sel;
  }
  async function finish(promise){
    result.textContent=tr("Checking…","Идёт проверка…");
    try {
      const answer=await promise;
      await load();
      result.textContent=[labels[answer.event.stage],answer.event.actor,answer.event.at,answer.event.id].join(" · ");
    }catch(e){
      result.textContent=tr("Check the assignment, source files and receipt of the preceding return.",
                            "Проверьте назначение, исходные файлы и получение предыдущего возврата.");
      throw e;
    }
  }
  function plan(people){
    const form=namedNode("form","");form.className="fields";
    const number=field(form,tr("Document number","Номер документа"));
    const revision=field(form,tr("Document revision","Редакция документа"));revision.pattern="[0-9]{2}";
    const author=choose(form,tr("Author","Автор"),people,"R01");
    const reviewer=choose(form,tr("Independent reviewer","Независимый проверяющий"),people,"R02");
    const approver=choose(form,tr("Release owner","Ответственный за выпуск"),people,"R05");
    const delegate=choose(form,tr("Temporary review assignment for the author","Временная функция проверки у автора"),people,"R02",true);
    const rules=field(form,tr("Standard publication (ZIP)","Выдача Standard (ZIP)"),"file");rules.accept=".zip";
    const policy=field(form,tr("Issued ranges (E02)","Выданные диапазоны (E02)"),"file");policy.accept=".json";
    const reason=field(form,tr("Purpose and scope","Цель и границы проверки"));
    form.append(namedNode("button",tr("Approve task","Согласовать задание")));
    form.onsubmit=action(async()=>finish(call("assign",{number:number.value.trim(),revision:revision.value.trim(),
      author:author.value,reviewer:reviewer.value,approver:approver.value,delegate:delegate.value,
      reason:reason.value.trim(),rules:await upload(rules),policy:await upload(policy)})));
    const details=namedNode("details","");
    details.append(namedNode("summary",tr("New task · VA / M01","Новое задание · VA / M01")),form);
    contents.append(details);
  }
  function task(item){
    const section=namedNode("section","");
    section.append(namedNode("h3",[item.number,item.revision,labels[item.stage]].join(" · ")),
      namedNode("p",[item.author,item.reviewer,item.delegate,item.approver,item.owner].filter(Boolean).join(" · ")));
    if(item.edition)section.append(namedNode("p","Standard "+item.edition+" · "+item.policySha256));
    for(const h of item.history||[]){
      section.append(namedNode("p",[labels[h.stage],h.actor,h.at,h.reason,h.pdfSha256,h.descriptor,h.id].filter(Boolean).join(" · ")));
    }
    if(item.stage==="enabled" && session.role==="R01"){
      const form=namedNode("form","");form.className="fields";
      const pdf=field(form,tr("Drawing or schedule (PDF)","Чертёж или ведомость (PDF)"),"file");pdf.accept=".pdf";
      const book=field(form,tr("Data for this revision (XLSX)","Данные этой редакции (XLSX)"),"file");book.accept=".xlsx";
      const reason=field(form,tr("Transmittal or response","Сопроводительная запись или ответ"));
      form.append(namedNode("button",tr("Send to intake","Передать на регистрацию")));
      form.onsubmit=action(async()=>finish(call("send",{id:item.id,reason:reason.value.trim(),pdf:await upload(pdf),book:await upload(book)})));
      section.append(form);
    }
    const step={R17:["assigned","enable",tr("Enable task","Применить задание")],
      R03:["sent","register",tr("Register delivery","Зарегистрировать поставку")],
      R05:["registered","bind",tr("Approve access to this revision","Согласовать доступ к редакции")]}[session.role];
    if(step && item.stage===step[0]){
      const button=namedNode("button",step[2]);button.type="button";
      button.onclick=action(()=>finish(call(step[1],{id:item.id})));
      if(step[1]==="bind")section.append(namedNode("p",tr(
        "Participants can open and download this revision. The author, independent reviewer and release owner can build personal reports on its checks. The author can reply, reviewers can check and the release owner can approve and issue.",
        "Участники могут открыть и скачать редакцию. Автор, независимый проверяющий и ответственный за выпуск могут строить личные отчёты по проверке. Автор отвечает, проверяющие сверяют, ответственный утверждает и выпускает.")));
      section.append(button);
    }
    contents.append(section);
  }
  async function load(){
    const id=++generation;
    const info=await call("list");
    if(!queue.isConnected||generation!==id)return;
    contents.replaceChildren();
    if(session.role==="R05")plan(info.people);
    for(const item of info.issues)task(item);
    if(!info.issues.length)contents.append(namedNode("p",tr("No open tasks","Открытых заданий нет")));
  }
  queue.append(namedNode("summary",tr("Control sheets · VA / M01","Контрольные ведомости · VA / M01")),refresh,result,contents);
  refresh.onclick=action(load);
  queue.ontoggle=()=>{if(queue.open)action(load)();};
  return queue;
}

function controlError(code) {
  const t=wfText, meaning={
    MASK:t("Invalid designation format","Неверный формат обозначения"),
    RANGE:t("Outside the allocated range","Номер вне выделенного диапазона"),
    DUPLICATE:t("Duplicate designation","Повтор обозначения"),
    RECIPIENT:t("Number assigned to another supplier","Номер выделен другому поставщику"),
    PBS:t("Check breakdown structure","Проверьте структуру объекта"),
    DN:t("Invalid nominal diameter","Недопустимый номинальный диаметр"),
    code:t("Class code mismatch","Код класса не совпадает"),
    unit:t("Unit mismatch","Единица измерения не совпадает"),
    revision:t("Check effective edition","Проверьте версию на дату документа")};
  return meaning[code]?meaning[code]+" ("+code+")":code;
}

function revisionActions(ref,fields) {
  const tr=wfText, host=namedNode("section",""), out=namedNode("div",""), status=namedNode("p","");
  status.setAttribute("role","status");
  const names={submit:tr("Submit for review","Передать на проверку"),review:tr("Review revision","Проверить редакцию"),
    receive:tr("Receive findings","Получить замечания"),accept_review:tr("Receive verified revision","Получить проверенную редакцию"),
    close:tr("Close resolved findings","Закрыть устранённые замечания"),
    approve:tr("Approve revision","Утвердить редакцию"),release:tr("Issue revision","Выпустить редакцию"),
    receive_release:tr("Confirm receipt of issue","Подтвердить получение выдачи")};
  const statuses={received:tr("Received","Получено"),submitted:tr("Submitted","Передано"),
    verified:tr("Verified","Проверено"),returned:tr("Returned","Возвращено"),issued:tr("Issued","Выпущено"),
    closed:tr("Closed","Закрыто"),delivered:tr("Delivered","Доставлено"),approved:tr("Approved","Утверждено")};
  function show(e){
    out.replaceChildren();
    status.textContent=[statuses[e.status],e.number,e.revision,e.actor,e.at,e.id].join(" · ");
    out.append(namedNode("p",e.reason),namedNode("p","SHA-256 · "+e.sourceSha256));
    const lines=e.lines||[];
    out.append(namedNode("h3",[tr("Rows","Строки"),lines.length,tr("Findings","Замечания"),
      lines.reduce((n,r)=>n+r.errors.length,0),tr("Rows with findings","Строк с замечаниями"),lines.filter(r=>r.errors.length).length].join(" · ")));
    for(const r of lines){
      out.append(namedNode("p",[r.line,r.tag,r.recipient,tr("Sheet","Лист")+" "+r.page,
        "DN "+(r.dn||"—"),r.unit,"Standard "+r.revision,r.errors.map(controlError).join(", ")||tr("OK","Верно"),
        r.new?.length?tr("New","Новые")+" "+r.new.join(", "):"",
        r.repeated?.length?tr("Repeated","Повторные")+" "+r.repeated.join(", "):"",
        r.resolved?.length?tr("Resolved","Снято")+" "+r.resolved.map(controlError).join(", "):""].filter(Boolean).join(" · ")));
    }
  }
  let proof=null;
  const source=namedNode("button",tr("Open original PDF","Открыть оригинал PDF"));
  const viewer=namedNode("div","");
  source.type="button";
  source.onclick=action(async()=>{
    viewer.replaceChildren();proof=null;
    const response=await auditRequest("/api/assigned?action=attachment&ref="+ref);
    if(!response.ok)throw Object.assign(Error("REQUEST_FAILED"),{status:response.status});
    const bytes=new Uint8Array(await response.arrayBuffer());
    const sha256=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
    if(sha256!==fields.sha256)throw Error("SOURCE_MISMATCH");
    const pages=await EDWallReadPDF(bytes),seen=new Set();
    if(!host.isConnected)return;
    for(const page of pages){
      const {image}=await EDWallReadPDF(bytes,page.page);
      if(!host.isConnected){image.close();return;}
      const canvas=document.createElement("canvas");
      canvas.width=image.width;canvas.height=image.height;
      canvas.getContext("2d").drawImage(image,0,0);image.close();
      const title=tr("Sheet","Лист")+" "+page.page+" / "+pages.length;
      canvas.setAttribute("aria-label",title);
      const check=wfInput("",tr("I checked sheet ","Сверил лист ")+page.page,"checkbox");
      check.onchange=()=>{
        if(check.checked)seen.add(page.page);else seen.delete(page.page);
        proof=seen.size===pages.length?{sha256,pages:pages.map(p=>p.page)}:null;
      };
      viewer.append(namedNode("h3",title),canvas,namedNode("p",page.text));
      if(session.role==="R02")viewer.append(wfField(check.placeholder,check));
    }
  });
  host.append(source,viewer);
  const reason=wfInput("",tr("Reason for decision","Основание решения"));
  host.append(wfField(tr("Reason for decision","Основание решения"),reason));
  const team=namedNode("details","");
  team.append(namedNode("summary",tr("Review and issue responsibilities","Кто закрывает замечания и выпускает документ")),
    namedNode("p",tr("Only the independent reviewer can close findings. Only the release owner can issue an approved revision.",
      "Только независимый проверяющий закрывает замечания. Только ответственный за выпуск выдаёт утверждённую редакцию.")));
  for(const op of ({R01:["submit","receive","receive_release","close"],R02:["review","close","release"],R05:["accept_review","approve","release"]}[session.role]||[])){
    const button=namedNode("button",names[op]);button.type="button";
    button.onclick=action(async()=>{
      if(!reason.value.trim()){reason.focus();return;}
      if(op==="review"&&!proof){
        status.textContent=tr("Check every sheet in the original PDF.","Сверьте каждый лист оригинала PDF.");
        source.focus();return;
      }
      status.textContent=tr("Checking…","Идёт проверка…");out.replaceChildren();
      try{
        const response=await api("assigned/control",{ref,action:op,guided:true,reason:reason.value.trim(),
          language:tr("en","ru"),...(op==="review"?{inspected:proof}:{})});
        if(!host.isConnected)return;
        show(response.event);reason.value="";
      }catch(e){
        status.textContent=tr("Action refused or unavailable. Check independence, access and the current revision.",
          "Действие отклонено или недоступно. Проверьте независимость, доступ и текущую редакцию.");
        throw e;
      }
    });
    if(op==="close"&&session.role!=="R02"||op==="release"&&session.role!=="R05")team.append(button);
    else host.append(button);
  }
  host.append(team,status,out);return host;
}
