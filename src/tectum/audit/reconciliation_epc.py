"""Reconcile equipment numbers without changing the registered position, document or model."""
from collections import Counter
import re

from .assignments import require


def unique(rows, field):
    result = {row[field]: row for row in rows}
    require(len(result) == len(rows) and all(result))
    return result


def procurement(pages):
    found = {}
    for document, sheets in pages.items():
        if "2111" not in document or not document.startswith("05_Procurement/"):
            continue
        for page, text in enumerate(sheets, 1):
            for m in re.finditer(r"(\S+)\s+(EQ-\d{6})\s+", text):
                tag, number = m.groups()
                require(number not in found)
                found[number] = dict(tag=tag, document=document, page=page,
                                     fragment=text[m.start():m.end()+76])
    return found


def check_installation(project, tags, equipment, links, model, pages):
    """Produce a separate proposal from two agreeing sources. Other conflicts stay open."""
    facts = unique([dict(r["attributes"], tag=r["tag"], guid=r["elementId"])
                    for r in model["objects"]], "RecordId")
    docs = procurement(pages)
    registered = unique(tags, "Тег")
    installed = unique(equipment, "Тег")
    unique(equipment, "ID")
    unique(links, "ID связи")
    counts = Counter(r["Изделие"] for r in equipment)
    fixed_eq, fixed_links = [dict(row) for row in equipment], [dict(row) for row in links]
    proposed = unique(fixed_eq, "Тег")
    issues, changes = [], []
    for i, link in enumerate(fixed_links, 2):
        require(link["Проект"] == project and link["ID связи"].startswith(project+"-"))
        src, dst = link["Откуда"], link["Куда"]
        reasons = []
        if src not in registered:
            reasons.append("source-not-registered")
        if link["Вид связи"] == "Установлено":
            eq = installed.get(src)
            if eq is None:
                reasons.append("equipment-missing")
            else:
                key = eq["ID"]
                require(key.startswith(project+"-"))
                fact = facts.get(key)
                if not fact:
                    reasons.append("model-unavailable")
                else:
                    if eq["Класс"] != fact["EquipmentClassId"]:
                        reasons.append("equipment-class")
                    if src in registered and registered[src]["Класс"] != fact["ClassId"]:
                        reasons.append("position-class")
                    if counts[dst] > 1:
                        reasons.append("ambiguous-equipment")
                    if dst != eq["Изделие"]:
                        reasons.append("wrong-endpoint")
                    number = fact["Equipment"]
                    if number != dst or number != eq["Изделие"]:
                        proof = docs.get(number)
                        if (proof and src in registered and registered[src]["ID"] == key
                                and fact["tag"] == proof["tag"] == src and fact["Module"] == link["Модуль"]
                                and not {"equipment-class", "position-class"}.intersection(reasons)):
                            changes.append(dict(id=key, link=link["ID связи"], tag=src,
                                               originalEquipment=eq["Изделие"], originalTarget=dst,
                                               corrected=number, guid=fact["guid"], proof=proof))
                            proposed[src]["Изделие"] = link["Куда"] = number
                        else:
                            reasons.append("insufficient-proof")
        elif dst not in registered:
            reasons.append("target-not-registered")
        if reasons:
            issues.append(dict(row=i, id=link["ID связи"], kind=link["Вид связи"],
                               source=src, target=dst, reasons=reasons))
    return fixed_eq, fixed_links, issues, changes


def check_single(project, identifier, number, tag, equipment, links):
    """Recheck both directions, including a second outbound edge for the same source."""
    require(identifier.startswith(project+"-"))
    eq = [r for r in equipment if r["ID"] == identifier or r["Тег"] == tag or r["Изделие"] == number]
    selected = [r for r in links if r["Вид связи"] == "Установлено"
                and (r["Откуда"] == tag or r["Куда"] == number)]
    require(len(eq) == len(selected) == 1 and selected[0]["Проект"] == project
            and eq[0]["ID"] == identifier and eq[0]["Тег"] == selected[0]["Откуда"] == tag
            and eq[0]["Изделие"] == selected[0]["Куда"] == number)
    return selected[0]["ID связи"]

def check_resubmission(request, expected, passport, duplicate_check):
    """Scope the supplier's new claim to one composite key. Never edit a historical issue."""
    require(request.keys() == {"schema", "training", "project", "issue", "declarant", "edition",
                               "ds", "rows", "status", "grantsAccess", "scope"})
    require(request["schema"] == "EW08-V01-recheck-1" and request["training"] is True
            and request["grantsAccess"] is False and request["scope"] == "one_position_only"
            and request["status"] == "submitted_for_review")
    require(all(request[k] == expected[k] for k in ("project", "issue", "ds", "edition", "declarant")))
    require(type(request["rows"]) is list and len(request["rows"]) == 1)
    claim = request["rows"][0]
    require(isinstance(claim, dict) and type(claim.get("page")) is int and claim == expected["row"])
    tokens = passport.split()
    require(all(claim[k] in tokens for k in ("objectId", "equipment", "tag", "serial", "order", "delivery",
                                            "contract", "model", "equipmentClass")))
    require(duplicate_check["equipment"] == duplicate_check["links"] == 1
            and duplicate_check["duplicateRefused"] is True and duplicate_check["repeatDelta"] == 0)
    return claim

