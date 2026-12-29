"use strict";

// A reading copy only. detail.csv and the JSON files remain interchange formats.
function reviewExport(report, lang) {
    const ru = lang === "ru";
    const columns = ru
        ? ["Исходный ключ", "Исходное значение", "После соединения", "Единица", "Найдено назначений", "Распределение", "Ячейки и строки"]
        : ["Source key", "Source value", "Joined value", "Unit", "Matching assignments", "Distribution", "Cells and rows"];
    const labels = ru
        ? {unique:"Одно назначение", allocated:"Распределено", unassigned:"Без назначения", ambiguous:"Спорно"}
        : {unique:"Single assignment", allocated:"Allocated", unassigned:"Unassigned", ambiguous:"Ambiguous"};
    const quote = value => {
        const text = String(value ?? "");
        const safe = /^\s*[=+\-@]/u.test(text) && !/^-?\d+(?:\.\d+)?$/.test(text) ? "'" + text : text;
        return '"' + safe.replaceAll('"', '""') + '"';
    };
    const line = values => values.map(quote).join(",");
    const data = [line(columns)];
    for (const row of report.reconciliation.contributions) {
        const unit = row.unit === "count" && report.profile?.profileId === "3D-Tag-counts" ? (ru ? "шт." : "items") : row.unit;
        data.push(line([row.id, row.source, row.joined, unit, row.matches,
            labels[row.distribution] ?? (ru ? "Требует проверки" : "Check manually"), row.locators.join(" · ")]));
    }
    return [ru ? "Сверка строк.csv" : "Row reconciliation.csv", "\ufeff" + data.join("\r\n") + "\r\n", "text/csv;charset=utf-8"];
}
