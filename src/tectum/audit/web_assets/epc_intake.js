"use strict";
function epcIntake(){
    const panel=namedNode("details",""), notice=namedNode("p",""), rows=namedNode("div","");
    const call=(action,data={})=>api("assigned/epc-intake",{action,...data});
    const button=(label,fn)=>{
        const control=namedNode("button",label);
        control.type="button";
        control.onclick=action(async()=>{
            control.disabled=true;
            try{await fn();}
            catch(error){notice.textContent=wfText("Could not verify the source or permissions.","Проверьте источник и права.");throw error;}
            finally{control.disabled=false;}
        });
        return control;
    };
    notice.setAttribute("role","status");
    panel.className="panel";
    panel.append(namedNode("summary",wfText("EPC extracts","Выписки EPC")));
    async function load(){
        const data=await call("list");
        if(!panel.isConnected)return;
        rows.replaceChildren();
        if(!data.items){notice.textContent=wfText("No delivery","Нет поставки");return;}
        notice.textContent=[data.actor,data.items.length,data.approved||wfText("Awaiting review","На рассмотрении")].join(" · ");
        rows.append(namedNode("p",data.event),namedNode("p","SHA-256 · "+data.pin));
        for(const r of data.items){
            const line=namedNode("details","");
            line.append(namedNode("summary",r.id+" → "+r.account),namedNode("p","SHA-256 · "+r.source));
            rows.append(line);
        }
        if(!data.approved && session.role==="R05")rows.append(button(wfText("Approve recipients","Согласовать получателей"),async()=>{
            await call("approve",{pin:data.pin});await load();
        }));
    }
    if(session.role==="R03"){
        const picker=wfInput("epc-files",wfText("Source files","Исходные файлы"),"file");
        picker.multiple=true;
        const files=new Map();
        const selection=regStatus(), tools=namedNode("div","");
        const submit=button(wfText("Register extracts","Зарегистрировать выписки"),async()=>{
            const payload=Object.create(null);
            for(const [name,f] of files)payload[name]=await wfReadBase64(f);
            await call("register",{files:payload});
            clearEpcFileError();
            tools.replaceChildren(choose);selection.textContent="";files.clear();
            await load();
        });
        const choose=button(wfText("Choose sources for extracts","Выбрать исходники для выписок"),async()=>{
            const data=await call("requirements");
            if(!panel.isConnected)return;
            tools.replaceChildren(namedNode("p",wfText("Open Missing files. Add the listed files one folder at a time.",
                "Откройте список недостающих файлов. Добавьте файлы из каждой папки по очереди.")),
                ...epcPicker(picker,files,data.required,selection,submit));
        });
        tools.append(choose);
        panel.append(selection,tools);
    }
    panel.append(button(wfText("Refresh extracts","Обновить выписки"),load),notice,rows);
    return panel;
}

// A local selection is a list of links only. Never render unverified fields from the file.
function savedExtracts(){
    const panel=namedNode("details",""), list=namedNode("div",""), message=namedNode("p","");
    const picker=wfInput("saved-extract-file",wfText("Exported selection","Сохранённая выгрузка"),"file");
    const check=namedNode("button",wfText("Check saved links","Проверить ссылки"));
    panel.append(namedNode("summary",wfText("Saved EPC selection","Сохранённые выписки EPC")),picker,check,message,list);
    message.setAttribute("role","status");
    const reset=()=>{message.textContent="";list.replaceChildren();};
    picker.onchange=reset;
    check.onclick=action(async()=>{
        reset();
        const file=picker.files[0], owner=session;
        try{
            if(!file || file.size>1024*1024)throw Error();
            const entries=JSON.parse(await file.text());
            if(!Array.isArray(entries)||!entries.length||entries.length>100)throw Error();
            const ids=new Set();
            for(const item of entries){
                if(typeof item.ref!=="string" || !/^[a-f0-9]{32}$/.test(item.ref) || ids.has(item.ref))throw Error();
                ids.add(item.ref);
            }
            const checked=[];
            for(const ref of ids){
                if(!panel.isConnected||session!==owner||file!==picker.files[0])return;
                const result=await api("assigned?action=card&ref="+ref);
                if(result.length!==1||result[0].fields.object_type!=="epc"||result[0].ref!==ref)throw Error();
                checked.push(result[0].fields.id);
            }
            if(panel.isConnected&&session===owner&&file===picker.files[0]){
                message.textContent=wfText("Verified","Проверено")+" · "+checked.length;
                for(const id of checked)list.append(namedNode("p",id));
            }
        }catch{
            if(file===picker.files[0])message.textContent=wfText("Selection unavailable","Выгрузка недоступна");
        }
    });
    return panel;
}
