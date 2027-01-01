function employeeTitle(code) {
    const titles = [
        ["Designer","Проектировщик"],
        ["Standards reviewer","Нормоконтролёр"],
        ["Information management specialist","Эксперт по управлению данными"],
        ["3D specialist","Эксперт по 3D"],
        ["Information manager","Менеджер по управлению данными"],
        ["Lead engineer","Ведущий инженер"],
        ["Reference data administrator","Администратор справочников"],
        ["Project manager","Руководитель проекта"],
        ["Procurement specialist","Специалист по закупкам"],
        ["Equipment supplier","Поставщик оборудования"],
        ["Design contractor","Проектный подрядчик"],
        ["Construction specialist","Специалист строительства"],
        ["Handover coordinator","Координатор передачи"],
        ["Customer representative","Представитель заказчика"],
        ["Asset owner","Владелец активов"],
        ["Contract manager","Менеджер договоров"],
        ["System administrator","Системный администратор"],
        ["Warehouse and logistics","Склад и логистика"],
        ["Construction contractor","Подрядчик по строительно-монтажным работам"],
        ["Construction inspector","Строительный контроль"],
        ["Design supervisor","Авторский надзор"],
        ["Commissioning lead","Руководитель пусконаладочных работ"],
        ["Document controller","Специалист по документообороту"],
        ["Technical client","Технический заказчик"]
    ];
    const title = /^R\d{2}$/.test(code) && titles[Number(code.slice(1))-1];
    return title ? title[Number(document.documentElement.lang==="ru")] : code;
}
// Translate only known field names and workflow values. Never rewrite an identifier or an observation.
const assignmentTerms = (() => {
    const fields = {
        id:["Identifier","Идентификатор"],status:["Status","Статус"],revision:["Revision","Редакция"],
        document:["Document","Документ"],tag:["Tag","Тег"],package:["Package","Комплект"],
        name:["File","Файл"],equipment:["Equipment","Оборудование"],module:["Module","Модуль"],
        organization:["Organization","Организация"],contract:["Contract","Договор"],source:["Source","Источник"],
        discipline:["Discipline","Дисциплина"],page:["Page","Лист"],bytes:["Size in bytes","Размер в байтах"],
        order:["Order","Заказ"],fragment:["Excerpt","Фрагмент"],asOf:["As of","Дата среза"],
        issued:["Issued","Выдано"],object_type:["Record type","Тип записи"],sha256:["SHA-256","SHA-256"],
        attachment:["Attachment","Вложение"],correspondence:["Correspondence","Переписка"],
        position:["Position","Позиция"],dataset:["Analysis data","Данные для анализа"]
    };
    const types = {
        inspection:["Register inspection","Проверка реестров"],document:["Document","Документ"],
        passport:["Equipment passport","Паспорт изделия"],
        control_sheet:["Control sheet","Контрольная ведомость"],submission:["Submission","Представленные данные"],
        technical:["Technical decision","Техническое решение"],correction:["Correction","Исправление"],
        findings:["Findings","Замечания"],supply:["Supply","Поставка"],ds_enquiry:["Data request","Запрос данных"],
        sheet_register:["Sheet register","Реестр листов"],sheet_row:["Sheet row","Строка ведомости"],
        analysis:["Analysis","Анализ"],service:["Service record","Запись обслуживания"],
        obligation:["Obligation","Обязательство"],epc:["Handoff","Передача"],equipment:["Equipment","Оборудование"]
    };
    const states = {
        prepared:["Prepared","Подготовлено"],substantiated:["Basis confirmed","Основание подтверждено"],
        reviewed:["Reviewed","Проверено"],answered:["Answered","Ответ получен"],
        submitted:["Submitted","Передано на проверку"],received:["Received","Получено"],
        verified:["Verified","Проверено"],returned:["Returned","Возвращено"],issued:["Issued","Выпущено"],
        closed:["Closed","Закрыто"],delivered:["Delivered","Доставлено"],approved:["Approved","Утверждено"],
        accepted:["Accepted","Принято"],draft:["Draft","Черновик"],registered:["Registered","Зарегистрировано"],
        ok:["Passed","Проверка пройдена"],hold:["Needs correction","Есть замечания"],
        pending:["Pending","На рассмотрении"],rejected:["Rejected","Отклонено"],active:["Active","Действует"]
    };
    const enquiries = {
        issue:["Issue enquiry","Выдать запрос"],receive:["Receive enquiry","Получить запрос"],
        answer:["Answer enquiry","Ответить на запрос"]
    };
    const operations = {
        register:["Register","Зарегистрировать"],acknowledge:["Receive return","Получить возврат"],
        supplement:["Supplement response","Дополнить ответ"],verify:["Verify response","Сверить ответ"],
        technical:["Confirm basis","Подтвердить основание"],deliver:["Deliver","Передать"],
        match_A:["Match contractor references","Сверить ссылки подрядчика"],
        confirm:["Confirm references","Подтвердить ссылки"],send:["Notify authors","Уведомить авторов"],
        get_vendor:["Receive vendor finding","Получить замечание поставщику"],
        reply_vendor:["Reply as vendor","Ответить от имени поставщика"],
        get_site:["Receive site finding","Получить замечание по объекту"],
        reply_site:["Reply for the site","Ответить по объекту"],
        refer_A:["Send to contractor","Направить подрядчику"],get_A:["Receive referral","Получить обращение"],
        reply_A:["Reply as contractor","Ответить от имени подрядчика"],
        check_A:["Check contractor reply","Проверить ответ подрядчика"],
        read:["View","Просмотр"],card:["Open record","Открыть карточку"],search:["Search","Поиск"],
        suggest:["View suggestions","Просмотр подсказок"],count:["View totals","Просмотр итогов"],
        filter:["Filter","Отбор"],link:["Open links","Переход по ссылкам"],history:["Review history","История проверки"],
        attachment:["Open attachments","Просмотр вложений"],export:["Export","Выгрузка"],
        snapshot:["Save snapshot","Сохранить срез"],cache:["Open saved copy","Открыть сохранённую копию"],
        background:["Run background task","Фоновая обработка"],analyze:["Analyze","Анализ"],
        edit:["Edit","Редактировать"],reply:["Reply","Ответить"],review:["Review revision","Проверить редакцию"],
        close_finding:["Close finding","Закрыть замечание"],return:["Return for changes","Вернуть на исправление"],
        prepare:["Prepare","Подготовить"],reconcile:["Reconcile","Сверить"],annotate:["Add note","Добавить пометку"],
        compare:["Compare","Сравнить"],inspect:["Inspect","Проверить"],approve:["Approve revision","Утвердить редакцию"],
        release:["Issue revision","Выпустить редакцию"],technical_decision:["Make technical decision","Принять техническое решение"],
        publish_approved:["Publish approved revision","Опубликовать утверждённую редакцию"],
        issue_range:["Issue number ranges","Выдать диапазоны номеров"],request:["Request data","Запросить данные"],
        track:["Track status","Отследить статус"],submit:["Submit for review","Передать на проверку"],
        record_actual:["Record installed condition","Указать фактическое состояние"],
        check_completeness:["Check completeness","Проверить комплектность"],accept:["Accept","Принять"],
        screen_eam:["Check asset data","Проверить данные активов"],issue:["Issue finding","Выдать замечание"],
        recheck:["Recheck","Повторить проверку"],answer:["Respond to finding","Ответить на замечание"],
        release_round:["Issue review results","Выпустить результаты проверки"],publish:["Publish","Опубликовать"],
        receive:["Receive findings","Получить замечания"],accept_review:["Receive verified revision","Получить проверенную редакцию"],
        close:["Close resolved findings","Закрыть устранённые замечания"],
        receive_release:["Confirm receipt of issue","Подтвердить получение выдачи"],
        share:["Share","Открыть доступ"],withdraw:["Withdraw access","Отозвать доступ"],
        save:["Save","Сохранить"],open:["Open","Открыть"],create:["Create","Создать"]
    };
    const columns = {Row:"Строка",Revision:"Редакция",Result:"Результат",Document:"Документ",Date:"Дата",
        Code:"Код",New:"Новые",Repeated:"Повторные",Resolved:"Снятые",Reviewer:"Проверяющий",Status:"Статус",
        Sheet:"Лист",Tag:"Тег",Unit:"Единица измерения",Supplier:"Поставщик",Errors:"Ошибки",Recipient:"Получатель"};
    function term(dictionary,key){
        return Object.hasOwn(dictionary,key) ? wfText(...dictionary[key]) : key;
    }
    function value(key,x){
        if(key==="status"||key==="Status"||key==="Result")return term(states,x);
        if(key==="object_type")return term(types,x);
        if(["New","Repeated","Resolved","Errors"].includes(key)&&typeof x==="string")
            return x.split(/[,;|]\s*/).map(code=>controlError(code)).join(", ");
        return x;
    }
    const column=key=>key==="SHA256"?"SHA-256":Object.hasOwn(columns,key)?wfText(key,columns[key]):key;
    return {field:key=>term(fields,key),operation:(key,kind)=>term(kind==="ds_enquiry" && Object.hasOwn(enquiries,key) ? enquiries : operations,key),value,column};
})();
