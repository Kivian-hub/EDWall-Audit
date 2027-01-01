"""Create a local two-page brief from an existing authorised risk export."""
import base64
from collections import Counter
from datetime import date
from html import escape as h
from hashlib import sha256


def risk_brief(view, project, cutoff, image, record, audience):
    rows = list(view["result"]["sources"].values())
    end = date.fromisoformat(cutoff)
    if not rows or not all(r["Вопрос"].startswith(project + "-") for r in rows):
        raise ValueError("PROJECT_MISMATCH")
    if not image.startswith(b"\x89PNG\r\n\x1a\n") or len(image) > 10_000_000:
        raise ValueError("INVALID_PNG")
    filtered = [r for r in rows if date.fromisoformat(r["Открыт"]) <= end]
    if len({r["Вопрос"] for r in filtered}) != len(filtered):
        raise ValueError("DUPLICATE_RISK")
    item, = [r for r in filtered if r["Вопрос"] == record]
    issued = [r for r in filtered if r["Дата решения"] and date.fromisoformat(r["Дата решения"]) <= end]
    selected = item in issued
    periods = Counter(r["Открыт"][:7] for r in filtered)
    if len(periods) > 6:
        raise ValueError("SELECT_SHORTER_PERIOD")
    chart = '<svg xmlns="http://www.w3.org/2000/svg" width="635" height="265" viewBox="0 0 635 265">'
    for i, (period, count) in enumerate(sorted(periods.items())):
        top = 10 + i * 245 / len(periods)
        width = 405 * count / max(periods.values())
        chart += (f'<rect x="124" y="{top}" width="{width}" height="30" rx="3" fill="#167669"/>'
                  f'<g fill="#123942" font-family="Arial" font-size="21"><text y="{top+23}" x="0">{period}</text>'
                  f'<text x="{width+142}" y="{top+23}">{count}</text></g>')
    chart += "</svg>"
    header = f'<header>EDWall Audit　/　{h(project)}　　 {end:%d.%m.%Y} <b>R05　→　{h(audience)}</b></header>'
    source = h(item["source"]) + " · " + h(item["locator"])
    png = base64.b64encode(image).decode()
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<title>{h(project)} · Риски инженерных данных</title>
<style>@page{{size:1280px 720px;margin:0}} *{{box-sizing:border-box}}
body{{margin:0;background:#dbe5e5;color:#103644;font:22px/1.35 Arial;print-color-adjust:exact}}
article{{width:1280px;height:720px;padding:44px 60px;background:#fff;position:relative}}
article+article{{break-before:page}} header,footer{{display:flex;justify-content:space-between}}
header{{border-bottom:2px solid #12685c;padding-bottom:15px;font-size:20px}}
footer{{position:absolute;bottom:34px;width:1160px;font-size:17px;color:#466269}}
h1{{font-size:47px;margin:33px 0 22px}} h2{{font-size:25px;margin:0 0 24px}}
main{{display:grid;grid-template-columns:650px auto;gap:50px}}
strong{{display:block;font-size:71px;line-height:1;color:#176b60;margin:0 0 8px}}
img{{width:635px;height:363px;object-fit:contain;background:#f4f6f6}}a{{color:#006254}}
p{{margin:0 0 19px}}aside{{background:#eef6f4;padding:23px 30px;border-left:5px solid #168273}}
small{{font-size:16px}}@media screen{{article{{margin:20px auto}}}}</style>
<article id="top">{header}<h1>Риски инженерных данных</h1>
<main><div><h2>Новые вопросы по месяцам</h2>{chart}
<p><a href="#source">Разобрать {h(record)}　→</a></p></div>
<aside><strong>{len(filtered)}</strong><p>вопросов в выборке</p>
<strong>{len(issued)}</strong><p>решений на дату среза</p>
<p>Дата решения не подтверждает устранение замечания.</p></aside></main>
<footer><span>Согласованная выборка · {h(item["source"])} · SHA-256 {h(view["sha256"][:16])}…</span><span>1 / 2</span></footer></article>
<article id="source">{header}<h1>{h(record)}　/　{h(item["Пакет"])}</h1>
<main><div><img src="data:image/png;base64,{png}" alt="Обзор модуля"><br>
<small>Module-01.png · Обзор модуля · SHA-256 {sha256(image).hexdigest()[:16]}…</small></div>
<div><h2>Ответственный и срок</h2><p>{h(item["Исполнитель"])}　·　{h(item["Срок"])}</p>
<p>Передано на рассмотрение {h(item["Эскалация"])}<br>Вопрос открыт {h(item["Открыт"])}</p>
<aside>{h(item["Мера"]) if selected else "Решение ожидается"}<br>
{h(item["Дата решения"]) if selected else ""}</aside>
<p>Источник · {source}</p></div></main>
<footer><a href="#top">← К сводке</a><span>2 / 2</span></footer></article></html>""", chart

