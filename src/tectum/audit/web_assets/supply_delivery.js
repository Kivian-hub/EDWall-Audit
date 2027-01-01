"use strict";
function procurementReview(){
  const t=wfText,title=t("Supply acceptance","Приёмка поставок");
  const panel=regPanel(title),status=regStatus(),list=namedNode("div","");
  const call=(action,body={})=>api("assigned/supply-delivery",{action,...body});
  const labels={
    approveAccess:t("Approve assignment list","Согласовать список назначений"),
    applyAccess:t("Activate assignments","Применить назначения"),
    reconcile:t("Match documents and equipment","Сверить документы и оборудование"),
    review:t("Confirm independent review","Подтвердить независимую проверку"),
    approve:t("Approve verified matches","Утвердить проверенные совпадения"),
    release:t("Release to Handover","Разрешить передачу в Handover"),
    export:t("Download accepted supply","Сохранить принятую поставку")};
  let generation=0;
  function control(box,caption,accept){
    const el=wfInput("",caption,"file");
    el.accept=accept;
    box.append(wfField(caption,el));
    return el;
  }
  function intake(source){
    const box=namedNode("section","");
    box.append(namedNode("h3",source.project+" · "+source.at),
      namedNode("p",t("Choose the original register and both archives as downloaded. Use files for the same project.",
        "Выберите исходную книгу и оба выгруженных архива того же проекта без перепаковки.")));
    const workbook=control(box,t("Source workbook","Исходная ведомость"),".xlsx"),
          handover=control(box,t("Handover requests","Запросы Handover"),".zip"),
          contracts=control(box,t("Contracts delivery","Выдача Contracts"),".zip");
    box.append(regButton(t("Register supply package","Зарегистрировать поставку"),async()=>{
      for(const el of [workbook,handover,contracts])if(!el.files[0]){el.focus();return;}
      status.textContent=t("Verifying inventory…","Проверка состава…");
      try{
        const receipt=await call("submit",{previous:source.ref,workbook:await wfReadBase64(workbook.files[0]),
          handover:await wfReadBase64(handover.files[0]),contracts:await wfReadBase64(contracts.files[0])});
        await load();
        status.textContent=t("Registered","Зарегистрировано")+" · "+receipt.event.id;
      }catch(e){
        status.textContent=t("Check the project, source register, previous decisions and package contents.",
          "Проверьте объект, исходную книгу, предыдущие решения и состав архивов.");throw e;
      }
    }));
    list.append(box);
  }
  function drawReport(box,entry){
    const r=entry.report;
    box.append(namedNode("h3",t("Equipment lines","Позиций")+" · "+r.rows.length),
      namedNode("p",t("Issues checked","Проверено замечаний")+" · "+r.criticalIssues.length+" · "+
        t("Links","Связи")+" · "+r.relations.length));
    for(const line of r.rows){
      const d=namedNode("details","");
      d.className="supply-line";
      d.append(namedNode("summary",[line.row,line.tag,line.equipment,line.serial].join(" · ")),
        namedNode("p",[line.supplier,line.objectId,line.globalId].join(" · ")));
      for(const doc of line.documents){
        const p=namedNode("p",doc.file+" · "+t("Page","Лист")+" "+doc.page+" · "+doc.sha256);
        if(session.role!=="R13"){
          p.append(regButton(t("Save PDF","Сохранить PDF"),async()=>{
            const result=await call("document",{ref:entry.ref,row:line.row,kind:doc.kind,sha256:doc.sha256});
            wfDownloadBlob(new Blob([Uint8Array.from(atob(result.content),c=>c.charCodeAt(0))],
              {type:"application/pdf"}),result.name);
          }));
        }
        d.append(p);
      }
      const decision=line.history.approval;
      d.append(namedNode("p",[decision.actor,decision.recordedAt,decision.id,decision.decision,decision.reason].join(" · ")));
      for(const issue of line.criticalIssues)d.append(namedNode("p",issue.id+" · "+issue.reason));
      box.append(d);
    }
  }
  function render(entry){
    const r=entry.receipt,box=namedNode("section","");
    box.append(namedNode("h3",entry.project+" · "+t("Supply 02","Поставка 02")),
      namedNode("p",[r.event.actor,r.event.at,r.event.id,t("Files","Файлы"),r.count].join(" · ")));
    for(const [name,pin]of Object.entries(r.hashes)){
      const label={workbook:"Supply.xlsx",contracts:"Contracts",handover:"Handover"}[name];
      box.append(namedNode("p",label+" · "+pin));
    }
    for(const [account,step]of Object.entries(entry.roster||{})){
      box.append(namedNode("p",account+" · "+labels[step]+(step==="approve"?" · "+labels.release:"")));
    }
    for(const step of [entry.consent,entry.assignment].filter(Boolean))
      box.append(namedNode("p",[step.actor,step.at,step.id].join(" · ")));
    for(const step of entry.steps||[])
      box.append(namedNode("p",[labels[step.action],step.actor,step.at,step.id].join(" · ")));
    if(entry.report)drawReport(box,entry);
    box.append(regButton(t("Save review log","Сохранить журнал сверки"),()=>regSave(entry.project+"-review",entry)));
    const op=entry.next;
    if(op){
      const text=t("I checked this project and this delivery","Проверены проект и поставка");
      const confirm=wfInput("",text,"checkbox");
      if(!["reconcile","export"].includes(op))box.append(wfField(text,confirm));
      box.append(regButton(labels[op],async()=>{
        if(!["reconcile","export"].includes(op)&&!confirm.checked){confirm.focus();return;}
        status.textContent=t("Processing…","Обработка…");
        let result;
        try{
          if(op==="approveAccess"||op==="applyAccess"){
            result=await call(op,{delivery:entry.delivery,hashes:r.hashes,parent:entry.consent?.id});
          }else{
            const link=op==="reconcile"?{previous:entry.parent}:{parent:entry.parent};
            result=await api("assigned/supply",{ref:entry.ref,action:op,...link});
          }
          if(op==="export")regSave(entry.project+"-accepted-supply",result);
          else await load();
          status.textContent=t("Done","Готово")+" · "+labels[op]+(result.id?" · "+result.id:"");
        }catch(e){
          status.textContent=t("Action refused. Check the previous step and project materials.",
            "Действие отклонено. Проверьте предыдущий шаг и исходные документы.");throw e;
        }
      }));
    }
    list.append(box);
  }
  async function load(){
    const n=++generation,data=await call("list");
    if(n!==generation||!panel.isConnected)return;
    list.replaceChildren();
    for(const source of data.sources)intake(source);
    for(const item of data.items)render(item);
    if(!data.items.length&&!data.sources.length)list.append(namedNode("p",t("No assigned deliveries","Нет назначенных поставок")));
  }
  panel.append(regButton(t("Refresh supplies","Обновить поставки"),load),status,list);
  panel.ontoggle=()=>{if(panel.open)action(load)();};
  return panel;
}
