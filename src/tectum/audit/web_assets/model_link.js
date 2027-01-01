"use strict";
function modelAttributeLabel(name, t) {
  const labels = {
    Area:["Area","Участок"], ClassId:["Class identifier","Идентификатор класса"],
    Code:["Code","Код"], Discipline:["Discipline","Раздел"],
    Equipment:["Equipment","Изделие"], EquipmentCode:["Equipment code","Код изделия"],
    EquipmentClassId:["Equipment class identifier","Идентификатор класса изделия"],
    Module:["Module","Модуль"], RecordId:["Record number","Номер записи"],
    System:["System","Система"], Unit:["Unit","Установка"]
  };
  if (Object.hasOwn(labels,name)) return t(...labels[name]);
  return name.replace(/^EDWall_(Properties|Equipment)\./, (_,group) =>
    (group==="Equipment" ? t("Equipment","Изделие") : t("Property","Свойство"))+" · ");
}
function modelCard(row) {
  const t=wfText, box=namedNode("details",""), fact=row.fact;
  box.className="model-card";
  const summary=namedNode("summary",[row.project,fact.tag,t("Revision","Редакция")+" "+row.revision,
    t("Record","Запись")+" "+row.record].join(" · "));
  const actions=namedNode("div","");
  actions.className="model-actions";
  actions.append(regButton(t("Save comparison","Сохранить сверку"),()=>regSave(row.record,row)));
  if(row.release&&row.links.length)actions.append(regButton(t("Save links for 3D","Сохранить связи для 3D"),()=>regSave(row.record+"-links",row.links)));
  box.append(summary,namedNode("p",t("Candidate only. No transfer to Handover.","Кандидат. Передачи в Handover нет.")),actions,
    namedNode("p",[t("Compared by","Сверку выполнил")+" "+row.actor,row.at,t("Model element","Элемент модели")+" "+fact.elementId].join(" · ")));
  const caption=t("Find a property or value","Поиск по свойствам и значениям");
  const input=wfInput("",caption,"search"),count=regStatus(),grid=namedNode("div","");
  grid.className="model-attributes";
  for(const [k,v] of Object.entries(fact.attributes)){
    grid.append(namedNode("p",modelAttributeLabel(k,t)+" · "+(v==null||v===""?"—":v)));
  }
  function filter(){
    let visible=0;
    const query=input.value.trim().toLocaleLowerCase();
    for(const item of grid.children){
      item.hidden=!item.textContent.toLocaleLowerCase().includes(query);
      if(!item.hidden)visible++;
    }
    count.textContent=t("Properties shown","Показано свойств")+" "+visible+" / "+grid.childElementCount;
    if(query)count.textContent+=t(" · The file includes all properties"," · В файл войдут все свойства");
  }
  input.oninput=filter;
  filter();
  box.append(wfField(caption,input),count,grid,namedNode("h4",t("Sources","Источники")),
    namedNode("p",t("Package manifest","Опись пакета")+" · SHA-256 · "+row.manifest),
    namedNode("p",t("Source","Источник")+" · SHA-256 · "+row.source));
  for(const x of row.links)box.append(namedNode("p",[x.document,t("Revision","Редакция"),x.documentRevision,t("Sheet","Лист"),x.page,"SHA-256",x.documentSha256].join(" · ")));
  return box;
}
function selectedModelFacts(){
  const t=wfText,panel=regPanel(t("Model properties","Свойства модели")),list=namedNode("div",""),status=regStatus();
  const caption=t("Model facts from 3D","Сведения о модели из 3D"),input=wfInput("",caption,"file");
  input.accept=".json";
  const call=body=>api("assigned/model-link",body);
  let turn=0;
  async function load(){
    const current=++turn;
    list.replaceChildren();
    const rows=await call({action:"list"});
    if(turn===current&&panel.open&&panel.isConnected)list.append(...rows.map(modelCard));
  }
  panel.append(wfField(caption,input),regButton(t("Compare with IFC","Сверить с IFC"),async()=>{
    if(!input.files[0]){input.focus();return;}
    status.textContent=t("Comparing…","Идёт сверка…");
    try{
      const source=input.files[0], current=turn;
      const packet=JSON.parse(await source.text());
      if(!panel.open||!panel.isConnected||turn!==current||input.files[0]!==source)return;
      const result=await call({action:"inspect",packet});
      if(turn!==current||!panel.open||!panel.isConnected)return;
      await load();
      status.textContent=t("Compared","Сверено")+" · SHA-256 · "+result.manifest;
    }catch(err){
      status.textContent=t("Comparison refused","Сверка отклонена");
      throw err;
    }
  }),status,list);
  panel.ontoggle=()=>{status.textContent=""; if(panel.open) action(load)(); else {turn++;list.replaceChildren();input.value="";}};
  return panel;
}
