"""Local, bounded lookup for server review refusals. No project data or request text."""

import argparse
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
import re
from secrets import randbelow
import sqlite3


LIMIT = 1000
REFERENCE = re.compile(r"[0-9]{6}-[0-9]{6}-[0-9]{6}")
STEPS = {
    "open": ("Open a review", "Открытие согласования"),
    "send": ("Submit for review", "Передача на согласование"),
    "decide": ("Record a decision", "Сохранение решения"),
    "source": ("Download the original", "Загрузка оригинала"),
    "report": ("Download supporting records", "Выгрузка подтверждений"),
    "issue": ("Download agreed data", "Выгрузка согласованных данных"),
}
REASONS = {
    "access": ("Sign in again and check permissions.", "Войдите заново и проверьте права."),
    "size": ("Check the input size.", "Проверьте объём входных данных."),
    "revision": ("Check the requirements and source revision.", "Проверьте требования и редакцию источника."),
    "decision": ("Check the selection, review status and reason.", "Проверьте выбор строк, статус и обоснование."),
    "file": ("Check the requirements and observation files.", "Проверьте файлы требований и наблюдений."),
    "failed": ("Refresh and retry.", "Обновите страницу и повторите попытку."),
}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS web_review_refusal (
        reference TEXT NOT NULL UNIQUE, recorded_at TEXT NOT NULL,
        step TEXT NOT NULL, reason TEXT NOT NULL
    )""")


def classify(method, route, status, error, *, proof=False):
    if route == "/api/e16":
        step = "send" if method == "POST" else "open"
    else:
        match = re.fullmatch(r"/api/e16/[a-f0-9]{64}(?:/(review|archive|original/[0-9]{1,4}))?", route)
        action = match[1] if match else None
        if action == "review" and method == "POST":
            step = "decide"
        elif action == "archive" and method == "GET":
            step = "issue"
        elif action and action.startswith("original/") and method == "GET":
            step = "source"
        elif match and not action and proof and method == "GET":
            step = "report"
        else:
            step = "open"
    if status in (401, 403):
        return step, "access"
    if status == 413 or error in ("INPUT_LIMIT", "E16_OBSERVATION_LIMIT"):
        return step, "size"
    if error in ("DIGEST_MISMATCH", "E04_DIGEST_MISMATCH", "SCOPE_MISMATCH", "E16_REVISION_CONFLICT",
                 "E16_PARENT_MISMATCH", "E16_INPUT_SCOPE_OR_COMPLETENESS"):
        return step, "revision"
    if status < 500 and step in ("send", "decide"):
        return step, "file" if step == "send" else "decision"
    return step, "failed"


def record(database, step, reason):
    """Only advertise a reference after commit. Never replace an earlier refusal."""
    if step not in STEPS or reason not in REASONS:
        raise ValueError("Unknown support category")
    # A locked or missing database must not hide the original refusal.
    uri = Path(database).resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.25)) as db, db:
        timestamp = datetime.now(UTC).isoformat(timespec="seconds")
        for _ in range(4):
            reference = "-".join(f"{randbelow(10**6):06}" for _ in range(3))
            inserted = db.execute("INSERT INTO web_review_refusal VALUES (?,?,?,?) ON CONFLICT(reference) DO NOTHING",
                                  (reference, timestamp, step, reason))
            if inserted.rowcount:
                db.execute("""DELETE FROM web_review_refusal WHERE rowid <= (
                    SELECT rowid FROM web_review_refusal ORDER BY rowid DESC LIMIT 1 OFFSET ?
                )""", (LIMIT,))
                return reference
    return None


def lookup(database, reference, *, russian=False):
    if not REFERENCE.fullmatch(reference):
        return None
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        row = db.execute("SELECT recorded_at, step, reason FROM web_review_refusal WHERE reference=?",
                         (reference,)).fetchone()
    if row is None:
        return None
    # Never echo an arbitrary value even from a damaged database.
    stamp, step, reason = row
    if (step not in STEPS or reason not in REASONS or not isinstance(stamp, str)
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+00:00", stamp)):
        raise ValueError("Invalid support record")
    return " · ".join((reference, stamp, STEPS[step][russian], REASONS[reason][russian]))


def main():
    parser = argparse.ArgumentParser(description="Find a refusal in a local Audit Server database.")
    parser.add_argument("database", type=Path)
    parser.add_argument("reference")
    parser.add_argument("--ru", action="store_true", help="Показать ответ на русском языке")
    args = parser.parse_args()
    try:
        result = lookup(args.database, args.reference, russian=args.ru)
    except (sqlite3.Error, OSError, ValueError):
        parser.exit(2, ("Не удалось прочитать журнал. Проверьте базу и права доступа.\n" if args.ru else
                        "Cannot read the journal. Check the database and permissions.\n"))
    if not result:
        parser.exit(1, ("Запись не найдена. Проверьте номер и выбранную базу.\n" if args.ru else
                        "No matching entry. Check the reference and selected database.\n"))
    print(result)


if __name__ == "__main__":
    main()
