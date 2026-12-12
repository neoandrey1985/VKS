# -*- coding: utf-8 -*-
"""Раздел «Конференции» (v2.24.0) в повествовательных документах и штамп версии.

Карточки ритуалов v2.23.0 не трогает. Повторный запуск только обновляет штамп.
"""
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = "Управление_стримами_и_командами"
HEAD = "Раздел «Конференции» (v2.24.0)"
STAMP = "Управление стримами и командами PRO · v2.24.0 · 10.12.2026"
SHORT = "v2.24.0 · 10.12.2026"
SHOT = ROOT / "build" / "shots" / "conferences.png"

BODY = [
    "Отдельный раздел меню «Конференции». Здесь те же комнаты, что кнопки на дэйли, груминге, демо, ретро и PI, и свои комнаты команды.",
    "Свою комнату можно сохранить или открыть на 4 часа. Просроченная четырёхчасовая комната исчезает. У редактора есть «Закрыть».",
    "Перед входом задаются микрофон, камера, зеркало, шумоподавление, масштаб и фон. В комнате — галерея или спикер, чат, список участников, допуск редакторов и запись.",
    "ВКС открывает ту же комнату, что церемония: у команды своя, у PI одна на стрим. Повестка и таймер остаются на экране церемонии. «Присоединиться» видно и в режиме просмотра; камеру и запись включает редактор.",
    "Медиа LiveKit — порты 7891/tcp и 7892/udp. На Windows стек поднимается без docker-compose.host.yml.",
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
                "Свои комнаты и настройки входа — таблицы conf_rooms и conf_prefs (миграция V18, схема каждой команды). Флаги записи и допуска — колонки meetings. Комната PI по-прежнему в документе стрима.",
                style="List Bullet",
            )
        doc.save(path)
        print(fn, "stamp", stamped, "section added")


if __name__ == "__main__":
    main()
