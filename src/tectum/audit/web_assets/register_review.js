"use strict";
function regAction(action,fields={}){
    return api("assigned/register-review",{action,...fields});
}
function regButton(text,work){
    const b=namedNode("button",text);
    b.type="button";b.onclick=action(work);return b;
}
function regStatus(){
    const status=namedNode("p","");status.setAttribute("role","status");return status;
}
function regPanel(title){
    const p=namedNode("details","");p.className="panel";
    p.append(namedNode("summary",title));return p;
}
function regSave(name,value){
    wfDownloadBlob(new Blob([JSON.stringify(value)],{type:"application/json"}),name+".json");
}
function inspectionQueue(){
    const t=wfText,panel=regPanel(t("Project delivery","Поставка по проекту")),status=regStatus();
    const main=namedNode("div","");let turn=0;
    async function load(){
        const n=++turn,rows=await regAction("list");
        if(n!==turn||!panel.isConnected)return;
        main.replaceChildren();
        for(const row of rows){
            const delivery=row.delivery,box=namedNode("section","");
            box.append(namedNode("h3",t("Delivery","Поставка")+" № "+delivery));
            if(row.event){
                box.append(namedNode("p",[row.event.project,row.event.actor,row.event.at,row.event.id].join(" · ")),
                    namedNode("p",[t("Files","Файлы"),row.count,t("Documents","Документы"),row.documents].join(" · ")),
                    namedNode("p",row.sha256));
                if(session.role==="R05"&&!row.bound){
                    box.append(namedNode("p",t("Allow the IM specialist who registered the files to check this delivery.",
                        "Разрешить эксперту IM, зарегистрировавшему файлы, выполнить проверку поставки.")),
                        regButton(t("Approve inspection","Согласовать проверку"),async()=>{
                            const r=await regAction("bind",{delivery});
                            status.textContent=t("Pending assignment","Ожидается назначение")+" · "+r.id;await load();
                        }));
                }
            }
            if(row.routes){
                box.append(namedNode("h3",[t("Recipients and issuers","Адресаты и проверяющие"),row.routes.length,
                    t("Findings","Замечания"),row.total].join(" · ")),namedNode("p",row.digest));
                const entries=regPanel(t("Review routing list","Проверить маршруты"));
                for(const r of row.routes)entries.append(namedNode("p",[r.batch,r.issuer,"→",r.recipient,r.count].join(" · ")));
                box.append(entries);
                if(row.manager)box.append(namedNode("p",[t("Approved","Согласовано"),row.manager,row.decision].join(" · ")));
                if(row.application)box.append(namedNode("p",[t("Applied","Применено"),row.application.actor,row.application.count,
                    row.application.at,row.application.id].join(" · ")));
                const op=session.role==="R05"&&!row.approved?"consent":
                    session.role==="R17"&&row.approved&&!row.applied?"activate":null;
                if(op){
                    box.append(namedNode("p",t("Reviewers may issue the listed findings. Authors can only read their own returns after issue.",
                        "Проверяющие могут выдать перечисленные замечания. Авторы видят только свои возвраты после выдачи.")));
                    const verify=wfInput("",t("I checked all recipients","Все получатели проверены"),"checkbox");
                    box.append(wfField(verify.placeholder,verify));
                    box.append(regButton(op==="consent"?t("Approve routing","Согласовать маршруты"):t("Apply routing","Применить маршруты"),async()=>{
                        if(!verify.checked){verify.focus();return;}
                        const result=await regAction(op,{delivery,digest:row.digest,decision:row.decision});
                        status.textContent=[t("Assignments","Назначения"),result.count,result.id].join(" · ");
                        await load();
                    }));
                }
            }
            main.append(box);
        }
    }
    if(session.role==="R03"){
        const file=wfInput("",t("Original delivery ZIP","Исходная поставка ZIP"),"file");file.accept=".zip";
        panel.append(namedNode("p",t("Choose the original registers, reference masks, drawings, CAD specification, IFC and seven DS tables in one archive.",
          "Выберите архив с исходными реестрами, масками, чертежами, спецификацией САПР, IFC и семью таблицами DS.")),
          wfField(file.placeholder,file),regButton(t("Register project delivery","Зарегистрировать поставку проекта"),async()=>{
              if(!file.files[0]){file.focus();return;}
              status.textContent=t("Checking files…","Идёт проверка файлов…");
              try{
                  const result=await regAction("intake",{file:await wfReadBase64(file.files[0])});
                  status.textContent=t("Registered","Зарегистрировано")+" · "+result.event.id;
                  file.value="";await load();
              }catch(e){
                  status.textContent=t("Check the project, inventory and source files.","Проверьте проект, состав и исходные файлы.");
                  throw e;
              }
          }));
    }
    panel.append(regButton(t("Refresh delivery","Обновить поставку"),load),status,main);
    panel.ontoggle=()=>{if(panel.open)action(load)();};
    return panel;
}
function inspectionResults(ref){
    const t=wfText,host=namedNode("section",""),status=regStatus(),body=namedNode("div","");
    host.append(regButton(t("Run register inspection","Проверить реестры"),async()=>{
        body.replaceChildren();status.textContent=t("Inspecting source documents…","Идёт сверка с документами…");
        try{
            const report=await api("assigned/inspect",{ref});
            if(!host.isConnected)return;
            status.textContent=[t("Findings","Замечания"),report.count,t("Documents","Документы"),report.documents,
                t("Sheets","Листы"),report.pages,t("Unresolved","Не определено"),report.unresolved.length].join(" · ");
            body.append(namedNode("p",[report.actor,report.at,report.project,t("Model records","Записи модели"),report.modelCount].join(" · ")));
            for(const [name,n] of Object.entries(report.rules))body.append(namedNode("p",name+" · "+n));
            const batches=regPanel(t("Addressed findings","Адресные замечания"));
            for(const batch of report.batches)batches.append(namedNode("p",[batch.batch,employeeTitle(batch.issuer),"→",employeeTitle(batch.recipient),batch.items.length].join(" · ")));
            body.append(batches,regButton(t("Save inspection report","Сохранить отчёт о проверке"),()=>regSave(report.project+"-inspection",report)));
            body.append(inspectionSources(report));
            if(!report.unresolved.length&&report.batches.length){
                const message=regStatus();
                const offer=regButton(t("Send routing for approval","Передать маршруты на согласование"),async()=>{
                    const result=await regAction("propose",{ref});
                    message.textContent=[t("Routing submitted","Маршруты переданы"),result.count,result.total,result.digest].join(" · ");
                    offer.remove();
                });
                body.append(offer,message);
            }
        }catch(e){
            status.textContent=t("Inspection failed. Check access and document references.","Проверка не выполнена. Проверьте доступ и ссылки на документы.");
            throw e;
        }
    }),status,body);
    return host;
}
function findingMailbox(){
    const t=wfText,panel=regPanel(t("Findings and receipts","Замечания и получение"));
    const body=namedNode("div",""),status=regStatus();let turn=0;
    async function load(){
        const n=++turn,rows=await regAction("mail");
        if(n!==turn||!panel.isConnected)return;
        body.replaceChildren();
        if(!rows.length){body.append(namedNode("p",t("No findings","Замечаний нет")));return;}
        const own=rows.filter(r=>r.issuer===session.name&&!r.sent);
        const received=rows.filter(r=>r.recipient===session.name&&r.sent&&!r.receipt);
        const group=(name,items)=>[name,items.length,t("Findings","Замечания"),items.reduce((n,r)=>n+r.count,0)].join(" · ");
        body.append(namedNode("h3",group(t("Packages","Комплекты"),rows)),
            regButton(t("Save findings register","Сохранить реестр замечаний"),()=>regSave(session.name+"-findings",rows)));
        for(const [op,batch,title] of [["issue",own,t("Issue selected findings","Выдать выбранные замечания")],
                                     ["receive",received,t("Confirm receipt","Подтвердить получение")]]){
            if(!batch.length)continue;
            const marked=new Map(),count=namedNode("p","");
            const refresh=()=>{count.textContent=group(t("Selected","Выбрано"),[...marked.values()].filter(x=>x.check.checked).map(x=>x.row));};
            const all=wfInput("",t("Select all displayed packages","Выбрать все показанные комплекты"),"checkbox");
            all.onchange=()=>{for(const x of marked.values())x.check.checked=all.checked;refresh();};
            body.append(wfField(all.placeholder,all),count);
            for(const row of batch){
                const check=wfInput("",row.batch,"checkbox");
                check.onchange=()=>{all.checked=false;refresh();};
                marked.set(row.batch,{check,row});body.append(wfField([row.batch,row.issuer,"→",row.recipient,row.count].join(" · "),check));
            }
            refresh();
            body.append(regButton(title,async()=>{
                const selected=[...marked.values()].filter(x=>x.check.checked).map(x=>x.row);
                if(!selected.length){all.focus();return;}
                const events=await regAction(op,{selection:selected.map(x=>({batch:x.batch,sha256:x.sha256,parent:x.sent?.id||null}))});
                status.textContent=[op==="issue"?t("Issued","Выдано"):t("Received","Получено"),events.length].join(" · ");
                await load();
            }));
        }
        for(const row of rows){
            const item=regPanel([row.batch,row.issuer,"→",row.recipient,row.count].join(" · "));
            const detail=namedNode("div","");
            item.append(namedNode("p","SHA-256 · "+row.sha256),detail);
            for(const e of [row.sent,row.receipt])if(e)item.append(namedNode("p",[e.actor,e.action==="issue"?t("Issued","Выдано"):t("Received","Получено"),e.at,t("Receipt reference","Номер квитанции")+" "+e.id].join(" · ")));
            item.ontoggle=()=>{
                detail.replaceChildren();
                if(item.open)for(const f of row.issues)detail.append(namedNode("p",
                  [f.id,f.object,f.rule,f.field,f.observed,"→",f.expected,f.source,f.location].join(" · ")));
            };
            body.append(item);
        }
    }
    panel.append(regButton(t("Refresh findings","Обновить замечания"),load),status,body);
    panel.ontoggle=()=>{if(panel.open)action(load)();};
    return panel;
}
