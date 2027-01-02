"use strict";
function clearEpcFileError(){
  if(lastNotice==="EPC_FILES")notice("");
}

// Only listed sources are sent. Add files from successive Windows dialogs.
function epcPicker(input,files,required,status,submit) {
  const t=wfText,details=namedNode("details",""),summary=namedNode("summary",""),list=namedNode("ul","");
  details.append(summary,list);
  const paths=required.map(path=>[path.split("/").pop(),path]);
  const names=new Set(paths.map(([name])=>name));
  const update=(skipped=0)=>{
    const missing=paths.filter(([name])=>!files.has(name));
    summary.textContent=t("Missing files","Недостающие файлы")+" · "+missing.length;
    list.replaceChildren(...missing.map(([,path])=>namedNode("li",path)));
    submit.disabled=missing.length>0||paths.length===0;
    status.textContent=t("Selected files","Выбрано файлов")+" · "+files.size+" / "+names.size+
      (skipped?" · "+t("Outside the list, skipped","Вне списка, пропущено")+" · "+skipped:"");
    if(!missing.length)details.open=false;
  };
  input.onchange=()=>{
    let skipped=0;
    for(const f of input.files){
      if(names.has(f.name))files.set(f.name,f);
      else skipped++;
    }
    input.value="";
    update(skipped);
  };
  const clear=regButton(t("Clear files","Очистить список"),()=>{
    files.clear();input.value="";update();
  });
  update();
  const folder=wfInput("",t("Or choose the 12_EPC folder","Или выберите папку 12_EPC"),"file");
  folder.setAttribute("webkitdirectory","");
  folder.multiple=true;
  folder.onchange=()=>{
    let skipped=0;
    const expected=new Set(required.filter(path=>path.startsWith("12_EPC/")));
    for(const f of folder.files){
      if(expected.has(f.webkitRelativePath))files.set(f.name,f);
      else skipped++;
    }
    folder.value="";
    update(skipped);
  };
  const single=namedNode("label",t("Choose individual files","Выбрать отдельные файлы"));
  single.append(input);
  const bulk=namedNode("label",t("Or add listed files from 12_EPC","Или добавить файлы из списка из папки 12_EPC"));
  bulk.append(folder);
  return [details,single,bulk,clear,submit];
}

function epcDispatch() {
  const t=wfText,node=namedNode;
  const ask=(action,fields={})=>api("assigned/epc-dispatch",{action,...fields});
  const project=session.project;
  const panel=node("section"), cards=node("div"), status=node("p");
  status.setAttribute("role","status");
  const current=()=>panel.isConnected;
  const text=t("Exchange journal","Журнал обменов");
  let turn=0;
  // Keep this denial inside its journal. Never dismiss an alert from another workflow.
  const denied=node("p","");
  denied.setAttribute("role","alert");
  function button(label,work){
    return regButton(label,async()=>{
      try {await work();}
      catch(error){
        if(error.message!=="ACCESS_DENIED")throw error;
        if(!current())return;
        turn++;
        cards.replaceChildren();
        status.textContent="";
        denied.textContent=t("Cannot complete this action. Reopen Exchange journal to check the latest receipt. If access is still denied, contact the information manager.",
          "Действие недоступно. Откройте журнал обменов снова и сверьте последнюю квитанцию. Если доступа по-прежнему нет, обратитесь к менеджеру по управлению данными.");
      }
    });
  }
  function participant(code) {
    if(code.startsWith(project+"-"))code=code.slice(project.length+1);
    const match=/^(R\d{2})(?:-(.+))?$/.exec(code);
    if(!match)return code;
    const extra=match[2]==="Intake"?t("Intake","Приём"):match[2];
    return [employeeTitle(match[1]),extra].filter(Boolean).join(" · ");
  }
  function actionLabel(kind) {
    const names={
      issue:["Sent","Отправлено"],receive:["Received","Получено"],
      register:["Registered","Зарегистрировано"],approve:["Approved","Согласовано"],
      apply:["Assignments applied","Назначения применены"],
      withdraw:["Withdrawal requested","Запрошен отзыв"],revoke:["Access withdrawn","Доступ отозван"]
    };
    return Object.hasOwn(names,kind)?t(...names[kind]):t("Journal entry","Запись журнала");
  }
  function card(row,staff) {
    const entry=row.record, item=node("details");
    item.className="inset";
    const latest=row.received||row.issued;
    const waiting=row.pending?.length>0;
    const state=waiting?t("Waiting for receipts","Ожидаются квитанции"):row.received?t("Received","Получено"):row.issued?t("Sent","Отправлено"):t("Ready","Подготовлено");
    item.append(node("summary",[entry.id,participant(entry.sender)+" → "+participant(entry.recipient),state].join(" · ")),
      node("h3",entry.title),node("p",entry.basis),node("p",entry.condition));
    for(const ref of entry.references)item.append(node("p",ref.file+" · "+ref.sha256));
    for(const r of entry.fields)item.append(node("p",[r.page,r.field,r.value].join(" · ")));
    item.append(node("p","SHA-256 · "+row.sha256));
    for(const event of [row.issued,row.received].filter(Boolean))
      item.append(node("p",[participant(event.actor),actionLabel(event.kind),event.at,event.id].join(" · ")));
    const send=staff===entry.sender;
    if(waiting){
      item.append(node("p",t("Confirm receipt of the required records, then reopen Exchange journal. Required records",
        "Проверьте получение обязательных документов, затем снова откройте журнал обменов. Нужные документы")+" · "+row.pending.join(", ")));
    }
    const handoff={
      "09.03":["After receipt, open Hub → Exchange journal and send the technical query","После получения откройте Hub → Журнал обменов и направьте запрос технического решения","0904"],
      "09.11":["After receipt, open Hub → Exchange journal and check the change list","После получения откройте Hub → Журнал обменов и сверьте ведомость изменений","0912"],
      "09.10":["Before sending, verify the instruction and applicable revision in Hub → Exchange journal","Перед отправкой сверьте указание и действующую редакцию в Hub → Журнал обменов","0909"],
      "10.03":["Before sending, check the dossier supplement in Hub → Exchange journal","Перед отправкой сверьте дополнение к досье в Hub → Журнал обменов","1002"]
    }[entry.code];
    if(handoff && (send?["09.10","10.03"]:["09.03","09.11"]).includes(entry.code))
      item.append(node("p",t(handoff[0],handoff[1])+" · "+project+"-EPC-"+handoff[2]));
    if(!waiting && (send?!row.issued:!row.received)){
      const check=node("input"), label=node("label");
      check.type="checkbox";
      label.append(check,document.createTextNode(t("I checked the address, basis and version","Проверены адресат, основание и версия")));
      const go=button(send?t("Send extract","Передать выписку"):t("Confirm receipt","Подтвердить получение"),async()=>{
        if(!check.checked){check.focus();return;}
        const result=await ask(send?"issue":"receive",
          {code:entry.code,sha256:row.sha256,parent:latest?.id||null});
        if(!current())return;
        if(result.waiting){
          status.textContent=t("Waiting for required records","Не получены обязательные документы");
          return;
        }
        await load();
        if(current())status.textContent=[entry.id,actionLabel(result.kind),result.id].join(" · ");
      });
      item.append(label,go);
    }
    item.append(button(t("Save extract","Сохранить выписку"),async()=>{
      const request=++turn;
      let data;
      try {
        data=await ask("list");
      } catch (error) {
        if(current() && request===turn)cards.replaceChildren();
        throw error;
      }
      if(!current() || request!==turn)return;
      const fresh=data.rows?.find(r=>r.record.id===entry.id);
      if(data.staff!==staff || fresh?.sha256!==row.sha256 ||
          fresh.issued?.id!==row.issued?.id || fresh.received?.id!==row.received?.id){
        await load();
        if(current())status.textContent=t("Record updated. Check the new version.",
                                         "Запись изменилась. Сверьте новую версию.");
        return;
      }
      const link=node("a");
      link.href=URL.createObjectURL(new Blob([JSON.stringify(fresh,null,2)],{type:"application/json"}));
      link.download=entry.id+".json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
    }));
    return item;
  }
  async function load(){
    const next=++turn;
    const data=await ask("list");
    if(!current()||next!==turn)return;
    denied.textContent="";
    clearEpcFileError();
    if(!data.rows){admin(data);return;}
    cards.replaceChildren(node("h2",text+" · "+project+" · "+participant(data.staff)+" · "+data.rows.length),
        ...data.rows.map(row=>card(row,data.staff)));
    status.textContent="";
  }
  function admin(state){
    status.textContent="";
    cards.replaceChildren();
    if(!state.register && session.role==="R03"){
      const input=wfInput("",t("Registers, fields, PDFs and manifest","Реестры, поля, PDF и опись"),"file");
      input.multiple=true;
      const files=new Map();
      const submit=button(t("Register mail","Зарегистрировать переписку"),async()=>{
        const payload=Object.create(null);
        for(const [key,f] of files)payload[key]=await wfReadBase64(f);
        await ask("register",{files:payload});await load();
      });
      cards.append(node("p",t("Open Missing files. Add SHA256SUMS.txt and the listed files from folders 09 and 10, one folder at a time.",
        "Откройте список недостающих файлов. Добавьте SHA256SUMS.txt и перечисленные файлы из папок 09 и 10 по очереди.")),
        ...epcPicker(input,files,state.required,status,submit));
    }
    for(const event of [state.register,state.approve,state.apply,state.withdraw,state.revoke].filter(Boolean)){
      cards.append(node("p",[participant(event.actor),actionLabel(event.kind),event.id,event.sha256].join(" · ")));
    }
    for(const r of state.items)cards.append(node("p",[r.id,participant(r.sender)+" → "+participant(r.recipient),r.references[0].sha256].join(" · ")));
    if(state.revoke)return;
    const decision=(op,previous,label)=>button(label,async()=>{
      await ask(op,{parent:previous.id});await load();
    });
    if(state.register && !state.approve && session.role==="R05")
      cards.append(decision("approve",state.register,t("Approve named routes","Согласовать адресные маршруты")));
    if(state.approve && !state.apply && session.role==="R17")
      cards.append(decision("apply",state.approve,t("Apply named routes","Применить адресные маршруты")));
    if(state.apply && !state.withdraw && session.role==="R05")
      cards.append(decision("withdraw",state.apply,t("Request withdrawal","Запросить отзыв")));
    if(state.withdraw && session.role==="R17")
      cards.append(decision("revoke",state.withdraw,t("Withdraw assignments","Отозвать назначения")));
  }
  panel.append(button(text,load),node("p",t("Training receipt only. Engineering decisions stay with the issuer.",
      "Учебная передача. Решение по документу остаётся у ответственного сотрудника.")),denied,status,cards);
  return panel;
}
