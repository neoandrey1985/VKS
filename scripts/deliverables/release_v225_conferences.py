# -*- coding: utf-8 -*-
"""Паритет раздела «Конференции» с «Планированием» (v2.25.0).

Текст v2.24.0 не удаляет. Повторный запуск обновляет штамп и не дублирует раздел.
"""
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = "Управление_стримами_и_командами"
HEAD = "Конференции как в «Планировании» (v2.25.0)"
STAMP = "Управление стримами и командами PRO · v2.25.0 · 10.12.2026"
SHORT = "v2.25.0 · 10.12.2026"
SHOT = ROOT / "build" / "shots" / "conferences.png"

BODY = [
    "«Присоединиться» открывает комнату в новой вкладке: ссылка ?meet= и #meet/, в адресе есть команда.",
    "Повестка собирается сама из задач спринта, целей и блокеров или пишется вручную. У комнаты есть план: время, кто нужен, заметка.",
    "Политика комнаты: пароль, вебинар (говорит только ведущий), зал ожидания и допуск, соведущий, запись.",
    "В комнате: реакции, закреп до четырёх участников, опросы с переносом в протокол, сессионные залы, расшифровка речи, чат с задачей в бэклог.",
    "Гость заходит по ссылке без учётки, если в ссылке названа команда. Наблюдатель по-прежнему без камеры. Комната команды своя, комната PI одна на стрим.",
]


def bump_stamp(doc):
    n = 0
    for p in doc.paragraphs[:8]:
        if p.text.startswith("v2.") or "PRO · v2." in p.text:
            for r in p.runs:
                r.text = ""
            if p.runs:
                p.runs[0].text = STAMP if "PRO" in p.text or p.text.startswith("Управление") else SHORT
            else:
                p.text = STAMP
            n += 1
    return n


def main():
    files = [
        f"Руководство_пользователя_{P}.docx",
        f"Описание_{P}.docx",
        f"Иллюстрированное_описание_{P}.docx",
        f"Руководство_администратора_{P}.docx",
        f"Инструкция_по_развёртыванию_{P}.docx",
    ]
    for fn in files:
        path = ROOT / fn
        if not path.exists():
            print(fn, "missing")
            continue
        doc = docx.Document(path)
        stamped = bump_stamp(doc)
        if any(p.text.strip() == HEAD for p in doc.paragraphs):
            doc.save(path)
            print(fn, "stamp", stamped, "section already present")
            continue
        doc.add_paragraph(HEAD, style="Heading 1")
        for line in BODY:
            doc.add_paragraph(line, style="List Bullet")
        if "Иллюстрированное" in fn and SHOT.exists():
            doc.add_picture(str(SHOT), width=docx.shared.Cm(16))
        if "администратора" in fn or "развёртыванию" in fn:
            doc.add_paragraph(
                "Повестка, план, пароль, вебинар, чат и опросы — колонка extra (VARCHAR 16000, миграция V19) у meetings и conf_rooms. Комната PI остаётся в документе стрима. Гостевой GET /api/meetings/token без команды отвечает 404.",
                style="List Bullet",
            )
        doc.save(path)
        print(fn, "stamp", stamped, "section added")


if __name__ == "__main__":
    main()
