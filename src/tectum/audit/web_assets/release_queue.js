"use strict";
function verifiedReleases(){
  const t=wfText,panel=regPanel(t("Verified registers","Проверенные реестры"));
  const list=namedNode("div",""),notice=regStatus();
  const labels={submit:t("Submit registers","Предъявить реестры"),technical:t("Confirm technical decisions","Подтвердить технические решения"),
    reconcile:t("Prepare register review","Подготовить проверку реестров"),review:t("Verify registers","Проверить реестры"),
    approve:t("Approve registers","Утвердить реестры"),release:t("Authorize delivery","Разрешить выдачу")};
  let turn=0;
  const call=(action,fields={})=>api("assigned/followup",{action,...fields});
  function showRegister(box,row,name){
    const line=namedNode("details","");
    line.className="review-register";
    const cell=namedNode("summary",name),content=namedNode("div","");
    line.append(cell,content);
    let loaded=false;
    line.ontoggle=()=>{
      if(!line.open||loaded)return;
      action(async()=>{
        const data=await call("readRegister",{ref:row.ref,target:row.target,name,sha256:row.files[name]});
        if(!line.isConnected)return;
        loaded=true;
        content.replaceChildren(namedNode("p",t("Rows","Строк")+" · "+data.count+" · "+row.files[name]));
        const download=regButton(t("Save register","Сохранить реестр"),()=>{
          wfDownloadBlob(new Blob([Uint8Array.from(atob(data.content),c=>c.charCodeAt(0))],
            {type:"text/csv;charset=utf-8"}),row.package+"-"+name);
        });
        content.append(download,namedNode("p",t("Preview","Показано")+" · "+data.preview.length));
        if(!data.preview.length)return;
        const wrap=namedNode("div","");wrap.className="register-preview";wrap.tabIndex=0;
        const grid=namedNode("table","");
        const keys=Object.keys(data.preview[0]),head=grid.createTHead().insertRow();
        for(const key of keys)head.append(namedNode("th",key));
        const body=grid.createTBody();
        for(const item of data.preview){
          const tr=body.insertRow();
          for(const key of keys)tr.insertCell().textContent=item[key]||"—";
        }
        wrap.append(grid);content.append(wrap);
      })();
    };
    box.append(line);
  }
  function draw(row){
    const box=namedNode("section","");
    box.append(namedNode("h3",row.package),namedNode("p",[t("Revision","Редакция"),row.revision,
      t("Rechecked batches","Проверено пакетов"),row.batches,t("Findings","Замечаний"),row.items].join(" · ")));
    const issued=row.history.find(e=>e.action==="technical")?.resolutions||[];
    const answers=row.proposed.length?row.proposed:issued;
    let choice;
    if(row.blocked)box.append(namedNode("p",t("Waiting for verified evidence and an independent engineering decision",
      "Ожидаются проверенные основания и независимое техническое решение")));
    for(const item of row.technical){
      const src=item.decision,after=item.after;
      const d=namedNode("details","");d.className="review-basis";
      const basis=answers.find(x=>x.id===src.ID);
      d.append(namedNode("summary",[src.ID,src["Тег"],src["Поле"],
        src["Принятое значение"]||(issued.length&&basis?basis.value:src["Состояние"])].join(" · ")));
      for(const [key,value] of Object.entries(src))d.append(namedNode("p",key+" · "+value));
      d.append(namedNode("p",[after["Номер"],t("Sheet","Лист"),after["Лист"],after["Редакция"],
        after["Свойство и единица"],after["Значение"]].join(" · ")));
      box.append(d);
      if(basis){
        box.append(namedNode("p",[t("Vendor reply","Ответ поставщика"),basis.id,basis.supplier,basis.request,
          basis.vendor,basis.row,basis.equipment,basis.document,t("Page","Лист"),basis.page,basis.value,
          basis.sha256,basis.release].join(" · ")));
        if(row.next==="technical"){
          const desc=t("Enter the confirmed serial number","Введите подтверждённый заводской номер");
          choice=wfInput("",desc);
          box.append(wfField(desc,choice));
        }
      }
    }
    for(const name of Object.keys(row.files))showRegister(box,row,name);
    for(const e of row.history)box.append(namedNode("p",[labels[e.action],e.actor,e.at,e.id].join(" · ")));
    box.append(regButton(t("Save decision history","Сохранить историю решений"),()=>regSave(row.package,row)));
    if(row.next){
      const text=t("I checked this edition and its grounds","Проверены редакция и основания");
      const confirm=wfInput("",text,"checkbox");
      box.append(wfField(text,confirm),regButton(labels[row.next],async()=>{
        if(!confirm.checked){confirm.focus();return;}
        if(choice&&choice.value!==row.proposed[0].value){
          notice.textContent=t("Serial number differs from the verified reply","Номер не совпадает с проверенным ответом");
          choice.focus();return;
        }
        const extra=row.next==="technical"?{choice:choice?.value||""}:{};
        const result=await call(row.next,{ref:row.ref,target:row.target,parent:row.parent,...extra});
        await load();
        notice.textContent=t("Recorded","Сохранено")+" · "+labels[row.next]+" · "+result.id;
      }));
    }
    if(row.export)box.append(regButton(t("Download authorized package","Сохранить разрешённый комплект"),async()=>{
      const res=await auditRequest("/api/assigned/followup",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({action:"export",ref:row.ref,target:row.target})});
      if(!res.ok)throw new Error("REQUEST_FAILED");
      wfDownloadBlob(await res.blob(),row.package+".zip");
    }));
    list.append(box);
  }
  async function load(){
    const n=++turn,rows=await call("catalog");
    if(n!==turn||!panel.isConnected)return;
    list.replaceChildren();
    for(const row of rows)draw(row);
    if(!rows.length)list.append(namedNode("p",t("No verified registers assigned","Проверенные реестры пока не назначены")));
  }
  panel.append(regButton(t("Refresh registers","Обновить реестры"),load),notice,list);
  panel.ontoggle=()=>{if(panel.open)action(load)();};
  return panel;
}
