"use strict";

// The selected receipt supplies the same registration identifier as the manual form.
// The server still checks origin, employee, scope, membership and revision on bind.
function receiptFields(panel, out, manual) {
  const tr=wfText, ownerForm=namedNode("form"), controls=namedNode("div");
  ownerForm.className="fields";
  const refresh=regButton(tr("Load registered deliveries","Загрузить зарегистрированные поставки"),actionList);
  const pick=wfSelect([],tr("Registered delivery","Зарегистрированная поставка"));
  const source=wfSelect([],tr("Source table","Таблица источника"));
  const label=namedNode("p"), submit=namedNode("button",tr("Bind selected source","Привязать выбранный источник"));
  const author=wfInput("",tr("Author account","Учётная запись автора"));
  author.required=true;
  let available=[], generation=0;
  const names=[
    ["organization","Organization","Организация"],["contract","Contract","Договор"],
    ["discipline","Discipline","Раздел"],["module","Module","Модуль"],["package","Package","Комплект"],
    ["revision","Revision","Редакция"],["status","Status","Статус"],
    ["object_type","Record type","Тип записи"],["object_id","Record number","Номер записи"],
  ];
  const optional=[
    ["tag","Tag","Тег"],["source","Reference","Источник значения"],["fragment","Basis","Основание"],
    ["asOf","Cutoff date","Дата среза"],["journal","History delivery number","Номер поставки с историей"],
    ["page","Page","Лист"],["document","Document","Документ"],["order","Order","Заказ"],
    ["equipment","Equipment","Изделие"],["issued","Issue date","Дата выдачи"],
  ];
  const fields=new Map();
  function add(target, list, required) {
    for(const [name,en,ru] of list){
      const title=tr(en,ru);
      const input=wfInput("",title,name==="journal"?"number":"text");
      input.required=required;
      if(name==="journal"){input.min="1";input.step="1";}
      fields.set(name,input);
      target.append(wfField(title,input));
    }
  }
  const more=namedNode("details");
  more.append(namedNode("summary",tr("Evidence and dates","Основания и даты")));
  controls.append(wfField(author.placeholder,author));
  add(controls,names,true);add(more,optional,false);controls.append(more,submit);
  function selected() {
    const row=available.find(r=>r.event.id===pick.value);
    source.replaceChildren(...(row?.sources||[]).map(name=>new Option(name,name)));
    label.textContent=row?[session.project,row.event.actor,row.event.revision,row.event.sha256].join(" · "):"";
    controls.hidden=!row;
    submit.disabled=!row;
    author.value="";
    for(const input of fields.values())input.value="";
  }
  pick.onchange=selected;
  async function actionList(){
    const key=++generation;
    const result=await api("assigned/intake",{action:"receipts"});
    if(!panel.isConnected || key!==generation)return;
    available=result.receipts;
    pick.replaceChildren(new Option(tr("Choose delivery","Выберите поставку"),""),
      ...available.map(({event:e})=>new Option("#"+e.delivery+" · "+e.adapter+" · "+e.actor,e.id)));
    selected();
    out.textContent=tr("Available deliveries","Доступные поставки")+" · "+available.length;
  }
  ownerForm.onsubmit=action(async()=>{
    const row=available.find(r=>r.event.id===pick.value);
    if(!row || !row.sources.includes(source.value))return;
    const area={project:session.project}, details={};
    for(const [key] of names)area[key]=fields.get(key).value.trim();
    for(const [key] of optional){
      const value=fields.get(key).value.trim();
      if(value)details[key]=key==="journal"?Number(value):value;
    }
    const result=await api("assigned/intake",{action:"bind",delivery:row.event.delivery,source:source.value,
      author:author.value.trim(),parent:row.event.id,area,details});
    if(!panel.isConnected)return;
    out.textContent=tr("Bound source","Источник привязан")+" · "+area.object_id+" · "+result.ref;
    pick.value="";selected();
  });
  submit.type="submit";submit.className="primary";
  ownerForm.append(refresh,wfField(pick.getAttribute("aria-label"),pick),label,
    wfField(source.getAttribute("aria-label"),source),controls);
  const advanced=namedNode("details");
  advanced.append(namedNode("summary",tr("Manual binding with JSON","Ручная привязка через JSON")),manual);
  panel.append(ownerForm,advanced,out);selected();
}

function correspondenceFields(form, actionMenu, parent, extra, reason) {
  const tr=wfText;
  function options(kind, title) {
    const rows=assignedRows.filter(r=>r.fields.object_type===kind);
    const box=wfSelect([["",tr("Choose a record","Выберите запись")],
      ...rows.map(({ref,fields})=>[ref,fields.id+" · "+fields.revision])],title);
    form.append(wfField(title,box));
    return box;
  }
  const delivery=options("submission",tr("Submitted package","Предъявленный комплект"));
  const technical=options("technical",tr("Technical basis","Техническое основание"));
  function change(){
    const op=actionMenu.value;
    delivery.required=["issue","answer","supplement"].includes(op);
    technical.required=op==="issue";
    for(const menu of [delivery,technical]){
      menu.parentElement.hidden=!menu.required;
      menu.disabled=!menu.required;
    }
    extra.value=delivery.required?delivery.value+(technical.required?","+technical.value:""):"";
  }
  delivery.onchange=technical.onchange=actionMenu.onchange=change;
  reason.parentElement.hidden=extra.parentElement.hidden=true;
  parent.placeholder=tr("Use Fill latest event","Нажмите «Подставить последнее событие»");
  change();
}
