"""Index literal tags across registered drawings and revision-controlled data sheets."""
import re
from collections import defaultdict

TOKEN = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9_-]+")


def drawing_index(documents, pages, design):
    tags = {o["tag"]: o["id"] for o in design["objects"]}
    hits = defaultdict(list)
    for doc, texts in zip(documents, pages, strict=True):
        if doc["Название"].startswith(("Рабочая ведомость", "Исполнительная ведомость")):
            continue
        for page, text in enumerate(texts, 1):
            if not isinstance(text, str):
                continue
            for tag in sorted(set(TOKEN.findall(text)) & tags.keys()):
                hits[tags[tag]].append(dict(number=doc["Номер"], revision=doc["Редакция"],
                                            title=doc["Название"], source=doc["Файл"], page=page, tag=tag))
    return dict(hits)
