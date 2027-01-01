"use strict";
function controlError(code, ru=document.documentElement.lang==="ru") {
  const t=(en,russian)=>ru?russian:en, meaning={
    MASK:t("Invalid designation format","Неверный формат обозначения"),
    RANGE:t("Outside the allocated range","Номер вне выделенного диапазона"),
    DUPLICATE:t("Duplicate designation","Повтор обозначения"),
    RECIPIENT:t("Number assigned to another supplier","Номер выделен другому поставщику"),
    PBS:t("Check breakdown structure","Проверьте структуру объекта"),
    DN:t("Invalid nominal diameter","Недопустимый номинальный диаметр"),
    code:t("Class code mismatch","Код класса не совпадает"),
    unit:t("Unit mismatch","Единица измерения не совпадает"),
    revision:t("Check effective edition","Проверьте версию на дату документа")};
  return Object.hasOwn(meaning,code)?meaning[code]:code;
}
