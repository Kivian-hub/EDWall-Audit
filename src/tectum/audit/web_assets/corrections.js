"use strict";
function revisionCall(action,fields={}) {
  return api("assigned/revisions",{action,...fields});
}
function revisionIntake(){
  const t=wfText,panel=regPanel(t("Corrected deliveries","Исправленные поставки"));
  const main=namedNode("div",""),status=regStatus();
  let turn=0;
  function input(source){
    const block=namedNode("section",""),ctl=wfInput("",t("Corrected archive","Архив исправлений"),"file");
    ctl.accept=".zip";
    block.append(namedNode("h3",source.project+" · "+source.at),
      namedNode("p",t("Findings received by authors","Получено авторами замечаний")+" · "+source.count),
      namedNode("p",t("Select a ZIP with four CSV registers, all current PDFs and, when available, the corrected IFC.",
        "Выберите ZIP с четырьмя реестрами CSV, всеми текущими PDF и исправленным IFC при наличии.")),
      wfField(ctl.placeholder,ctl),regButton(t("Receive revision","Принять редакцию"),async()=>{
        if(!ctl.files[0]){ctl.focus();return;}
        status.textContent=t("Reading files…","Чтение файлов…");
        try{
          const r=await revisionCall("submit",{previous:source.ref,file:await wfReadBase64(ctl.files[0])});
          status.textContent=t("Registered","Зарегистрировано")+" · "+r.event.id;await load();
        }catch(e){
          status.textContent=t("Check the files and revision. Finish the previous review before continuing.",
            "Проверьте состав и редакцию. Завершите предыдущую проверку.");throw e;
        }
      }));
    main.append(block);
  }
  async function load(){
    const seq=++turn,data=await revisionCall("list");
    if(seq!==turn||!panel.isConnected)return;
    main.replaceChildren();
    const labels={reconcile:t("Reconcile","Сверить"),export:t("Export issued files","Скачать выданное"),
      submit:t("Submit DS","Предъявить DS"),review:t("Review","Проверить"),technical_decision:t("Technical decision","Техническое решение"),
      approve:t("Approve","Утвердить"),release:t("Release","Выпустить")};
    for(const row of data.rows){
      const r=row.origin,box=namedNode("section","");
      box.append(namedNode("h3",t("Revision ","Редакция ")+row.revision),
        namedNode("p",[r.event.actor,r.event.at,r.sha256].join(" · ")),
        namedNode("p",[t("Documents","Документы"),r.documents,t("Files","Файлы"),r.count,
          r.model?t("With IFC","С IFC"):t("Without IFC · no release","Без IFC · выпуск запрещён")].join(" · ")));
      if(["R05","R17"].includes(session.role)){
        for(const [name,ops] of Object.entries(row.roster))box.append(namedNode("p",name+" · "+ops.map(k=>labels[k]).join(", ")));
      }
      if(!row.approved&&session.role==="R05"||row.approved&&!row.applied&&session.role==="R17"){
        const accept=wfInput("",t("Checked assignments","Назначения проверены"),"checkbox");
        box.append(wfField(accept.placeholder,accept),regButton(row.approved?t("Apply assignments","Назначить права"):
          t("Approve assignments","Согласовать права"),async()=>{
            if(!accept.checked){accept.focus();return;}
            const result=await revisionCall(row.approved?"apply":"approve",{delivery:row.delivery,sha256:r.sha256,decision:row.decision});
            status.textContent=t("Recorded","Записано")+" · "+result.id;await load();
          }));
      }else box.append(namedNode("p",row.applied?t("Assigned","Права назначены"):row.approved?
        t("Awaiting administrator","Ожидается администратор"):t("Awaiting approval","Ожидается согласование")));
      if(row.ref){
        const detail=namedNode("div","");
        box.append(regButton(row.status?t("Open comparison","Открыть сверку"):t("Compare revisions","Сверить редакции"),async()=>{
          detail.replaceChildren();
          const seq=turn;
          status.textContent=t("Checking each sheet, tag and link…","Проверяются листы, теги и связи…");
          let result;
          try{result=await revisionCall("compare",{ref:row.ref,previous:row.previous});}
          catch(e){
            status.textContent=t("Review unavailable. Check files, assignments and release of supply verification.",
              "Проверка недоступна. Проверьте файлы, назначения и выпуск сверки поставок.");throw e;
          }
          if(seq!==turn||!panel.isConnected)return;
          status.textContent=result.blocked?t("Return required","Нужен возврат"):result.partial?
            t("Partial check · release withheld","Частичная проверка · выдача удержана"):t("Ready for replies","Ожидаются ответы");
          detail.append(namedNode("p",[t("Batches","Пакеты"),result.batches||0,t("Checked","Проверено"),result.items||0,
            t("Deferred","Отложено"),(result.held||[]).length].join(" · ")));
          for(const q of result.problems||[])detail.append(namedNode("p",[q.object,q.expected,q.rule,q.source,q.location,q.recipient].join(" · ")));
          detail.append(regButton(t("Save comparison","Сохранить сверку"),()=>regSave("Review-"+row.revision,result)));
        }),detail);
      }
      main.append(box);
    }
    if(session.role==="R03")for(const source of data.sources)input(source);
    if(!main.childElementCount)main.append(namedNode("p",t("No deliveries ready","Готовых поставок нет")));
  }
  panel.append(regButton(t("Refresh revisions","Обновить редакции"),load),status,main);
  panel.ontoggle=()=>{if(panel.open)action(load)();};
  return panel;
}

function revisionMailbox(){
  const t=wfText,panel=regPanel(t("Responses and rechecks","Ответы и повторная проверка"));
  const main=namedNode("div",""),status=regStatus();
  const verbs={return:t("Return to author","Вернуть автору"),receive:t("Acknowledge return","Получить возврат"),
    answer:t("Send corrections","Направить исправления"),recheck:t("Confirm recheck","Подтвердить повторную проверку")};
  let turn=0;
  async function load(){
    const seq=++turn,rows=await revisionCall("inbox");
    if(seq!==turn||!panel.isConnected)return;
    main.replaceChildren();
    main.append(namedNode("p",t("Addressed batches","Адресные пакеты")+" · "+rows.length),
      regButton(t("Save response history","Сохранить историю ответов"),()=>regSave("Rechecks",rows)));
    for(const rev of new Set(rows.map(r=>r.revision))){
      const box=namedNode("section","");
      const current=rows.filter(r=>r.revision===rev);
      box.append(namedNode("h3",t("Revision ","Редакция ")+rev));
      for(const [verb,title] of Object.entries(verbs)){
        const pending=current.filter(r=>r.move&&r.move[0]===verb);
        if(!pending.length)continue;
        const confirm=wfInput("",title,"checkbox");
        const count=pending.reduce((s,r)=>s+r.items.length,0);
        const text=t("Checked all listed entries","Проверены все перечисленные позиции")+" · "+count;
        box.append(wfField(text,confirm),regButton(title,async()=>{
          if(!confirm.checked){confirm.focus();return;}
          const selection=pending.map(r=>({ref:r.ref,target:r.target,parent:r.move[1]}));
          const sent=await revisionCall("move",{step:verb,selection});
          status.textContent=[t("Recorded","Записано"),sent.length,sent[0].id].join(" · ");
          await load();
        }));
      }
      for(const r of current){
        const state=r.receipt?(r.blocked?t("Received","Получено"):t("Verified","Проверено")):
          r.sent?(r.blocked?t("Returned","Возвращено"):t("Answered","Получен ответ")):t("Pending","Ожидается решение");
        const details=regPanel([r.target,r.issuer,r.recipient,r.items.length,state].join(" · "));
        for(const event of [r.sent,r.receipt])if(event)details.append(namedNode("p",[event.actor,event.at,event.id].join(" · ")));
        const list=namedNode("div","");
        details.ontoggle=()=>{
          if(!details.open||list.childElementCount)return;
          for(const q of r.items)list.append(namedNode("p",[q.object,q.field,q.value??q.expected,q.rule,q.source,
            t("Location ","Место ")+q.location,q.sha256].filter(Boolean).join(" · ")));
        };
        details.append(list);box.append(details);
      }
      main.append(box);
    }
  }
  panel.append(regButton(t("Refresh responses","Обновить ответы"),load),status,main);
  panel.ontoggle=()=>{if(panel.open)action(load)();};
  return panel;
}
