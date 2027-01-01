"use strict";
function inspectionSources(report) {
  const t=wfText, panel=regPanel(t("Original registers and sheets","Исходные реестры и листы"));
  const output=namedNode("div",""), query=namedNode("input"), status=regStatus();
  const totals=namedNode("div","");
  const labels={
    Tags:t("Tag register","Реестр тегов"),Equipment:t("Equipment register","Реестр изделий"),
    AsBuilt:t("As-built document","Исполнительная документация"),scan:t("Scanned document","Скан документа"),
    source:t("Source","Источник"),field:t("Field","Поле"),location:t("Location","Место в документе"),
    expected:t("Expected","Ожидалось"),observed:t("In document","В документе"),object:t("Object","Объект"),
    id:t("Finding number","Номер замечания"),rule:t("Check","Проверка"),sha256:"SHA-256"
  };
  const titleOf=key=>Object.hasOwn(labels,key)?labels[key]:key;
  let sequence=0;
  const get=async params=>{
    const result=await api("assigned/inspection-source",{ref:report.ref,...params});
    if(!panel.isConnected || result.project!==report.project || result.ref!==report.ref ||
       result.inspection!==report.at)throw Error();
    return result;
  };
  const check=regButton(t("Count by code","Состав по кодам"),async()=>{
    const summary=await get({});
    totals.replaceChildren();
    for(const group of ["Tags","Equipment"]){
      totals.append(namedNode("h3",titleOf(group)+" · "+summary.counts[group]));
      for(const [code,r] of Object.entries(summary[group])){
        totals.append(namedNode("p",code+" · "+r.records+" · "+r.filled+" / "+r.applicable+
          " · "+t("4 of 8","4 из 8")+" · "+r.half));
      }
    }
    totals.append(namedNode("h3",t("Links","Связи")+" · "+summary.counts.Links));
    for(const [name,n] of Object.entries(summary.relations))totals.append(namedNode("p",name+" · "+n));
    totals.append(regButton(t("Download counts","Скачать состав"),()=>regSave(report.project+"-counts",summary)));
  });
  query.type="search";query.maxLength=128;
  const label=namedNode("label",t("ID, tag or equipment","ID, тег или изделие"));
  query.setAttribute("aria-label",label.textContent);label.append(query);
  const find=regButton(t("Find original","Найти исходную запись"),async()=>{
    const current=++sequence;
    output.replaceChildren();status.textContent="";
    const result=await get({query:query.value.trim()});
    if(current!==sequence)return;
    status.textContent=t("Matches","Совпадения")+" · "+result.matches;
    if(result.matches!==1){
      for(const row of result.choices){
        output.append(regButton([row.id,row.tag,row.module].join(" · "),()=>{
          query.value=row.id;
          find.click();
        }));
      }
      return;
    }
    const graph=namedNode("div","");
    output.append(namedNode("h3",result.key));
    const sources=namedNode("div","");
    sources.className="actions";
    if(result.candidate)output.append(namedNode("p",t("Missing from register","Нет в реестре")+" · "+result.candidate));
    for(const kind of [...Object.keys(result.sources),...result.drawings.keys()]){
      const entry=result.drawings[kind];
      const caption=entry?[entry.number,entry.revision,entry.page].join(" · "):titleOf(kind);
      const source=regButton(t("Open sheet","Открыть лист")+" · "+caption,async()=>{
        const ticket=++sequence;
        graph.replaceChildren();
        status.textContent=t("Checking document…","Сверка документа…");
        try{
          const data=await get({key:result.key,kind});
          if(ticket!==sequence)return;
          const view=await originalPage(report,data,result,kind);
          if(!graph.isConnected || ticket!==sequence)return;
          graph.append(view);
          status.textContent=t("Verified PDF","PDF проверен")+" · "+caption;
          view.focus();
        }catch(error){
          if(ticket===sequence)status.textContent=t("Check the original and your assignment.","Проверьте оригинал и назначение.");
          throw error;
        }
      });
      sources.append(source);
    }
    sources.append(regButton(t("Save position","Сохранить позицию"),()=>regSave(result.key,result)));
    output.append(sources,graph);
    for(const [title,rows] of [[t("Original rows","Исходные строки"),result.records],["RDL",result.rules],
      [t("Relations","Связи"),result.links],[t("Ambiguous references","Неоднозначные ссылки"),result.ambiguous],
      [t("Findings","Замечания"),result.issues]]){
      const details=regPanel(title+" · "+rows.length);
      for(const row of rows)details.append(namedNode("p",Object.entries(row).map(([k,v])=>titleOf(k)+" · "+(v==null||v===""?"—":v)).join(" · ")));
      output.append(details);
    }
  });
  query.oninput=()=>{sequence++;output.replaceChildren();status.textContent="";};
  query.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();find.click();}};
  panel.append(check,totals,label,find,status,output);
  return panel;
}

async function originalPage(report,data,result,kind) {
  const raw=Uint8Array.from(atob(data.pdf),ch=>ch.charCodeAt(0));
  const checksum=await crypto.subtle.digest("SHA-256",raw);
  const pin=Array.from(new Uint8Array(checksum),n=>n.toString(16).padStart(2,"0")).join("");
  if(data.sha256!==pin || report.hashes[data.source]!==pin)throw Error();
  const {image,marks=[],text=""}=await EDWallReadPDF(raw,data.page);
  const page=namedNode("div",""),canvas=namedNode("canvas","");
  page.className="original-page";page.tabIndex=0;
  canvas.width=image.width;canvas.height=image.height;
  const ctx=canvas.getContext("2d");
  try{
    ctx.fillStyle="#fff";ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.drawImage(image,0,0);ctx.getImageData(0,0,1,1);
  }finally{image.close();}
  const scan=result.sources.scan;
  const needle=result.drawings[kind]?.tag || result.candidate || result.records.map(r=>r["Тег"]).filter(Boolean).find(s=>text.includes(s)) ||
    result.records.map(r=>r["Изделие"]).filter(Boolean).find(s=>text.includes(s));
  const item={page:data.page,tag:needle,kind:"exact"};
  if(kind==="scan"){
    const w=scan.serial;
    item.tag=w.text;
    item.box=[w.x/scan.width,w.y/scan.height,w.width/scan.width,w.height/scan.height];
  }else if(needle){
    const escape=s=>s.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
    const match=new RegExp("(?<![A-Za-zА-Яа-яЁё0-9_-])"+escape(needle)+"(?![A-Za-zА-Яа-яЁё0-9_-])").exec(text);
    if(match)item.offset=match.index;
  }
  page.append(namedNode("h4",data.source+" · "+wfText("Page","Лист")+" "+data.page),namedNode("p","SHA-256 · "+pin));
  function highlight(item){
    const [point]=EDWallPDF.markPage(ctx,canvas,{items:[item]},item,data.page,marks,text);
    const crop=namedNode("canvas","");crop.width=Math.min(780,canvas.width);crop.height=Math.min(195,canvas.height);
    const x=Math.max(0,Math.min(canvas.width-crop.width,Math.round(point.x-crop.width/2)));
    const y=Math.max(0,Math.min(canvas.height-crop.height,Math.round(point.y-crop.height/2)));
    crop.getContext("2d").drawImage(canvas,-x,-y);
    const desc=item.tag+" · X "+Math.round(point.x)+" · Y "+Math.round(point.y);
    crop.setAttribute("aria-label",desc);
    page.append(namedNode("p",desc),crop);
  }
  if(kind==="scan" && scan.tag){
    const w=scan.tag;
    highlight({page:data.page,kind:"exact",tag:w.text,
       box:[w.x/scan.width,w.y/scan.height,w.width/scan.width,w.height/scan.height]});
    if(w.literal!==w.text)page.append(namedNode("p",wfText("Original OCR","Исходное распознавание")+
       " · "+w.literal+" → "+w.readings.join(" / ")));
  }
  if(item.box || Number.isInteger(item.offset))highlight(item);
  else page.append(namedNode("p",wfText("No exact match. Review the original.","Точного совпадения нет. Сверьте оригинал.")));
  if(kind==="scan")page.append(namedNode("p",scan.words.map(w=>w.text).join(" ")));
  canvas.setAttribute("aria-label",data.source);
  page.append(canvas);
  return page;
}
