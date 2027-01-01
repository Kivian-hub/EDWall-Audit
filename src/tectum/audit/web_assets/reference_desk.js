"use strict";
function referenceDesk(){
  const t=wfText,panel=regPanel(t("Sheet references","Ссылки на листы")),list=namedNode("div",""),status=regStatus();
  const call=body=>api("assigned/references",body);
  const labels={
    register:t("Register issued records","Зарегистрировать выданные данные"),
    consent:t("Approve assignments","Согласовать назначения"),apply:t("Apply assignments","Назначить проверяющих"),
    inspect:t("Compare issued documents","Сопоставить выданные документы"),
    route:t("Approve recipients","Согласовать адресатов"),distribute:t("Assign references","Назначить ссылки"),
    confirm:t("Confirm references","Подтвердить ссылки"),issue:t("Issue finding","Выдать замечание"),
    send:t("Notify authors","Направить авторам"),get_vendor:t("Receive vendor finding","Получить замечание по паспорту"),
    get_site:t("Receive site finding","Получить замечание по исполнительной документации"),
    reply_vendor:t("Issue passport amendment","Выпустить поправку к паспорту"),
    reply_site:t("Issue site amendment","Выпустить поправку к исполнительной документации"),
    track:t("Check replies","Проверить ответы"),refer_A:t("Refer to contractor","Передать подрядчику"),
    get_A:t("Receive contractor finding","Получить замечание к реестру"),
    reply_A:t("Issue register amendment","Выпустить поправку к реестру"),
    check_A:t("Verify contractor reply","Проверить ответ подрядчика"),recheck:t("Recheck references","Повторить проверку"),
    match_A:t("Match contractor references","Сверить ссылки подрядчика"),review:t("Repeat full check","Повторить полную проверку"),
    approve:t("Approve amendments","Утвердить поправки"),release:t("Authorize issue","Разрешить выдачу"),
    receive:t("Receive approved references","Получить утверждённые ссылки"),export:t("Save issued records","Сохранить выданные данные")
  };
  let serial=0;
  function draw(row){
    const box=namedNode("section",""),op=row.action;
    box.append(namedNode("h3",[row.row||row.package,row.tag||row.project].join(" · ")));
    if(row.sender)box.append(namedNode("p",row.sender+" · "+row.parent));
    if(row.count)box.append(namedNode("p",t("References","Ссылки")+" · "+row.count+" · "+t("Changed","Изменено")+" · "+row.moved));
    if(row.replies?.length)box.append(namedNode("p",t("Replies","Ответы")+" · "+row.replies.join(", ")));
    for(const item of row.items||[]){
      const mark=item.moved?t("Changed sheet","Лист изменился"):t("Same sheet","Тот же лист");
      const line=namedNode("details","");line.className="sheet-source";
      const sheet=x=>[x.document,x.revision,t("Sheet","Лист"),x.page].join(" · ");
      line.append(namedNode("summary",[mark,item.row,item.tag,sheet(item.original),"→",sheet(item.current)].join(" · ")));
      line.append(namedNode("p",[item.source,item.sourcePage||item.sourceLine,item.sourceSha256].join(" · ")));
      for(const source of [item.original,item.current])line.append(namedNode("p",[source.file,source.sha256,sheet(source)].join(" · ")));
      box.append(line);
    }
    let input;
    if(op.startsWith("reply_")){
      const title=t("Current sheets, separated by commas","Актуальные листы через запятую");
      input=wfInput("",title);box.append(wfField(title,input));
    }
    box.append(regButton(t("Save task","Сохранить задание"),()=>regSave(op,row)));
    const run=regButton(labels[op],async()=>{
      run.disabled=true;
      try{
        let result;
        if(row.kind==="admin")result=await call({action:op,id:row.id});
        else if(input){
          if(!input.value){input.focus();return;}
          result=await call({action:"respond",ref:row.ref,parent:row.parent,step:op,pages:input.value});
        }else{
          const mode=op==="inspect"?{registry:row.registry,supply:row.supply}:{parent:row.parent};
          result=await api("assigned/sheets",{ref:row.ref,action:op,...mode});
        }
        if(op==="export"){regSave(row.package+"-sheets",result);return;}
        const id=result.id||result.event?.id||result.ref;
        status.textContent=labels[op]+" · "+(result.actor||result.event?.actor||"")+" · "+id;
        output.replaceChildren(regButton(t("Save operation","Сохранить операцию"),()=>regSave(op+"-result",result)));
        await reload();
      }finally{run.disabled=false;}
    });
    box.append(run);list.append(box);
  }
  const output=namedNode("div","");
  async function reload(){
    const n=++serial,rows=await call({action:"list"});
    if(n!==serial||!panel.isConnected)return;
    list.replaceChildren();
    if(!rows.length)list.append(namedNode("p",t("No open reference tasks","Нет открытых заданий по ссылкам")));
    else for(const row of rows)draw(row);
  }
  panel.append(regButton(t("Refresh references","Обновить ссылки"),reload),status,output,list);
  panel.ontoggle=()=>{if(panel.open)action(reload)();};
  return panel;
}
