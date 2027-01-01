"""Local training checks for project records from the EPC register.

The owner supplies the frozen register, the extracted sheets and the supply
tables. A result is a comparison, never a decision by a contractor or owner.
"""
from hashlib import sha256
import re

from .assignments import dumps, require

# Only the addressed extract is registered as a readable source. The complete
# commercial proposal and the supplier's other records stay with their owner.
RECIPIENTS = {
    "R18": "07.05 07.11",
    "R19": "03.03 03.08 07.12 08.02 08.05 09.03 09.09 10.07",
    "R20": "07.07 07.10 08.04 08.06 08.07 08.08 08.09 10.09",
    "R21": "09.01 09.02 09.10",
    "R22": "10.03 10.05 10.08 10.11",
    "R23": "04.12 06.01 06.11 09.08 11.08",
    "R24": "09.05 10.04 10.10 12.11",
    "R06": "04.04 04.06 09.04 09.06",
    "R09": "04.03 04.07 04.09 04.11 07.08",
    "R10": "04.02 04.05 04.10 07.09",
    "R12": "08.10 09.11",
    "R13": "10.12",
    "R03": "09.12 12.07",
}


def check_route(area, role, detail):
    code = detail.get("exchange")
    require(area["status"] == "issued" and area["revision"] == "00"
            and area["object_type"] == "epc" and area["module"] == "M01"
            and area["organization"] == "V01" and area["contract"] == area["project"] + "-CT-01"
            and area["package"] == area["project"] + "-PK-M01"
            and code in RECIPIENTS.get(role, "").split()
            and area["object_id"] == area["project"] + "-EPC-" + code.replace(".", "")
            and set(detail) == {"exchange", "recipient", "document", "page", "tag", "fragment", "source"}
            and re.fullmatch("[a-f0-9]{64}", detail["source"]))
    if code != "04.03":
        require(not re.search(r"₽|\b(?:руб\w*|цен[аыуеой]|стоимост\w*|price|cost)\b", detail["fragment"], re.I))


def check_source(db, area, details, delivery, logical_id, scope):
    target = db.execute("SELECT role FROM web_account WHERE name=? AND scope=?",
                        (details.get("recipient"), scope)).fetchone()
    require(target)
    check_route(area, target["role"], details)
    raw = dumps(dict(schema="edwall.audit.epc/1", training=True, area=area, details=details)).encode()
    row = db.execute("""SELECT b.bytes, b.sha FROM membership m JOIN source s ON s.id=m.source_id
                      JOIN original b ON b.id=s.blob_id WHERE m.delivery_id=? AND m.logical_id=?""",
                     (delivery, logical_id)).fetchone()
    require(row and raw == row[0] and sha256(raw).hexdigest() == row[1])


def index_rows(rows):
    result = {r["Строка"]: r for r in rows}
    require(len(result) == len(rows))
    return result


def compare_assets(project, assets, export):
    """Keep individual conflicts out of the trial comparison without dropping siblings."""
    left, right = index_rows(assets), index_rows(export)
    require(left and right.keys() <= left.keys())
    result = []
    for line, asset in left.items():
        require(line.startswith(project + "-S") and asset["Актив"].startswith(project + "-"))
        if line not in right:
            result.append(dict(line=line, original=asset["Актив"], candidate=None,
                               differences=["missing"], status="absent"))
            continue
        other = right[line]
        require(other["Актив"].startswith(project + "-"))
        differences = [key for key, value in asset.items()
                       if str(value) != str(other.get("Период ТО" if key == "ТО, мес." else key, ""))]
        result.append(dict(line=line, original=asset["Актив"], candidate=other["Актив"],
                           differences=differences, status="hold" if differences else "trial"))
    return result


def reconcile(project, fields, supply, obligations, assets, export):
    """Cross-check a single training position. Stop on missing or contradictory evidence."""
    try:
        return _reconcile(project, fields, supply, obligations, assets, export)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
        raise PermissionError("Incomplete EPC evidence") from exc


def _reconcile(project, f, supply, obligations, assets, export):
    line = supply["Строка"]
    asset = index_rows(assets)[line]
    model, serial = asset["Модель"], asset["Заводской номер"]
    require(supply["ID"].startswith(project + "-T") and supply["Тег"] == asset["Тег"]
            and supply["Изделие"] == asset["Изделие"] and supply["Поставщик"] == "V01"
            and supply["Заказ"].startswith(project + "-PO-") and serial and model)
    scoped = [r for r in obligations if r["Строка"] == line]
    require(len(scoped) == 3 and {r["Код"] for r in scoped} == {"PS", "OP", "EX"}
            and all(all(r[k] == supply[k] for k in ("Договор", "Пакет", "Поставщик")) for r in scoped))
    due = next(r["Срок"] for r in scoped if r["Код"] == "PS")
    initial = f["04.03"]["Заявленный номинал"]
    nominal = f["04.02"]["Техническая часть"]
    require(f["04.03"]["Поставщик"].startswith("V01,") and f["04.03"]["Исполнение"] == model
            and f["04.04"]["Получено"] == f["04.05"]["Ответ завода"] == initial != nominal
            and f["04.04"]["Требуется"] == f["04.05"]["Требование"] == nominal
            and f["04.05"]["Строка"] == line == f["04.09"]["Строка"]
            and f["04.06"]["Предложение"] == "Редакция 01 вместо 00"
            and f["04.06"]["Подтверждено"] == f["04.07"]["Номинал"] == nominal == f["04.10"]["Исполнение"]
            and f["04.07"]["Позиция"] == supply["ID"] and f["04.07"]["Исполнение"] == model
            and "DEV-04" in f["04.04"]["Статус"] and "DEV-04" in f["04.07"]["Отклонение"]
            and f["04.09"]["Поставщик"] == "V01" and f["04.10"]["Договор"] == supply["Договор"]
            and f["04.10"]["Пакет"] == supply["Пакет"] and due == supply["План паспорта"]
            and f["04.11"]["Паспорт в реестре"] == "План " + due.strftime("%d.%m.%Y"))
    require(f["04.11"]["Заказ"].split()[0] == f["07.05"]["Заказ"] == f["07.09"]["Заказ"] == supply["Заказ"]
            and f["07.05"]["Место 1"].startswith(model + " / " + serial + ",")
            and f["07.05"]["Место 2"].startswith("ЗИП,") and "Место 3" not in f["07.05"]
            and f["07.07"]["Недостача"] == "Ящик ЗИП" and f["07.07"]["Поступило"].startswith("Одно место,")
            and f["07.08"]["Ограничение"] == "Не выдавать строку " + line
            and f["07.09"]["Основание"] == "NCR-07" and f["07.10"]["Основное изделие"] == "Не заменялось"
            and f["07.10"]["Поступило"] == "Ящик ЗИП, одно место" and f["07.11"]["Основание"] == "NCR-07 и PL-02"
            and f["07.11"]["Заявлено / принято"] == "2 / 2 места"
            and f["07.12"]["Основание"] == "IC-07 и акт F-01" and f["08.07"]["Экземпляр"] == asset["Изделие"]
            and f["07.07"]["Маркировка"] == serial == f["07.10"]["Номер таблички"] == f["07.11"]["Табличка"]
            == f["07.12"]["Заводской номер"] == f["08.07"]["Табличка"])
    decision = f["09.06"]["Решение"]
    require(decision in {"CR-17 одобрено", "CR-17 отклонено"})
    approved = decision == "CR-17 одобрено"
    revision = "01" if approved else "00"
    base, observed = f["09.03"]["Проект X"], f["09.03"]["Осмотр X"]
    actual = observed if approved else base
    require(base != observed and base == f["09.02"]["Координата X по чертежу"] == f["09.06"]["Исходное положение"]
            == f["08.10"]["Проект X"] and observed == f["09.06"]["Рассмотрено"]
            and f["09.02"]["Линия"] == f["09.03"]["Линия"] == f["09.08"]["Линия"]
            == f["09.12"]["Линия"] == f["08.10"]["Трубопровод"] == f["08.08"]["Линия"]
            and f["09.04"]["Основание"] == "Запись АН-17" and f["09.05"]["Связь"] == "RFI-17 и АН-17"
            and f["09.07"]["Решение"] == decision == f["09.08"]["Основание"] == f["09.09"]["Статус"] == f["08.10"]["Основание"]
            and f["09.09"]["Применять"] == f["09.11"]["Лист"] == "Лист ОП-17, ред. " + revision
            and f["09.09"]["Получатель"] == f["09.10"]["Исполнитель"] == f["09.03"]["Исполнитель"]
            and actual == f["09.06"]["Действующая координата X"] == f["09.08"]["Координата в применимом листе"]
            == f["09.10"]["По повторному замеру X"] == f["09.11"]["Координата X по листу"]
            == f["09.11"]["Факт X"] == f["09.12"]["Координата X"] == f["08.10"]["Исполнительный X"])
    terminal = f["08.09"]["Клемма"].split()[0]
    require(f["10.06"]["Агрегат"] == model + ", " + serial and f["10.06"]["Случай"] == f["10.09"]["Случай"] == "DEF-10"
            and f["10.07"]["Протокол"] == f["10.09"]["Предыдущий протокол"] == "PT-10"
            and f["10.07"]["Обнаружено"] == "Маркировка " + f["10.08"]["Прежняя отметка"]
            and f["10.08"]["Прежняя отметка"] != terminal == f["10.07"]["По заданию"] == f["10.08"]["Новая отметка"]
            and f["10.09"]["Проверено"] == terminal + " совпадает с LC-201" and f["10.09"]["Объект"] == model
            and f["10.09"]["Повторный результат"].startswith("Положительный,")
            and f["10.10"]["Система"] == asset["Подсистема"] == f["08.11"]["Граница"]
            and f["10.10"]["Точка наблюдения"] == f["10.06"]["Измеренная величина"]
            and f["10.10"]["Протокол основания"] == f["10.11"]["Индивидуальный этап"] == "PT-10-R"
            and f["10.12"]["Включены"] == "PT-10, DEF-10, ответ, PT-10-R, CT-10")
    result = compare_assets(project, assets, export)
    conflict = next(r for r in result if r["line"] == line)
    require(f["12.07"]["Строка"] == f["12.10"]["Строка"] == line and conflict["differences"] == ["Актив"]
            and conflict["original"] == f["12.07"]["В исходном реестре"] == f["12.10"]["Код проекта"]
            and conflict["candidate"] == f["12.07"]["В выгрузке"] == f["12.10"]["Код назначения"])
    return dict(training=True, projectCode=project, line=line, tag=asset["Тег"], order=supply["Заказ"],
                deviation=dict(id="DEV-04", proposal={"00": initial, "01": nominal}, responseDue=f["04.05"]["Срок"],
                               obligations=[{k: str(v) for k, v in row.items()} for row in scoped]),
                logistics=dict(id="NCR-07", serial=serial, units=1, packages=2, history=["hold", "rechecked", "issued"],
                               changesH001=False),
                support=dict(id="CR-17", initial=base, observed=observed, decision=decision, revision=revision,
                             actual=actual, contractor=f["09.10"]["Исполнитель"]),
                commissioning=dict(system=asset["Подсистема"], history=["PT-10", "DEF-10", "PT-10-R", "CT-10"],
                                   original=f["10.08"]["Прежняя отметка"], corrected=terminal, startAllowed=False),
                comparison=result, externalTransfer=False, acceptance=False)

