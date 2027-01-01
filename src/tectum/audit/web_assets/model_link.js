"use strict";
function selectedModelFacts(){
  const t=wfText,panel=regPanel(t("Model properties","Свойства модели")),list=namedNode("div",""),status=regStatus();
  const caption=t("Model facts from 3D","Сведения о модели из 3D"),input=wfInput("",caption,"file");
  input.accept=".json";
  const call=body=>api("assigned/model-link",body);
  async function load(){
    const rows=await call({action:"list"});
    list.replaceChildren();
    for(const row of rows){
      const box=namedNode("details",""),fact=row.fact;
      box.append(namedNode("summary",[row.revision,fact.tag,row.record,row.manifest].join(" · ")));
      box.append(namedNode("p",[row.actor,row.at,fact.elementId,row.source].join(" · ")),
        namedNode("p",t("Candidate only. No transfer to Handover.","Кандидат. Передачи в Handover нет.")));
      for(const [k,v] of Object.entries(fact.attributes))box.append(namedNode("p",k+" · "+(v||"—")));
      for(const x of row.links)box.append(namedNode("p",[x.document,x.documentRevision,t("Sheet","Лист"),x.page,x.documentSha256].join(" · ")));
      box.append(regButton(t("Save comparison","Сохранить сверку"),()=>regSave(row.record,row)));
      if(row.release&&row.links.length)box.append(regButton(t("Save links for 3D","Сохранить связи для 3D"),()=>regSave(row.record+"-links",row.links)));
      list.append(box);
    }
  }
  panel.append(wfField(caption,input),regButton(t("Compare with IFC","Сверить с IFC"),async()=>{
    if(!input.files[0]){input.focus();return;}
    status.textContent=t("Comparing…","Идёт сверка…");
    try{
      const packet=JSON.parse(await input.files[0].text());
      const result=await call({action:"inspect",packet});
      await load();
      status.textContent=t("Compared","Сверено")+" · "+result.manifest;
    }catch(err){
      status.textContent=t("Comparison refused","Сверка отклонена");
      throw err;
    }
  }),status,list);
  panel.ontoggle=()=>{if(panel.open) action(load)();};
  return panel;
}
