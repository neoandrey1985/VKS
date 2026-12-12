# -*- coding: utf-8 -*-
"""Свой фон и расширенные настройки конференций (v2.26.0).

Текст предыдущих разделов не удаляет. Повторный запуск обновляет штамп.
"""
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = "Управление_стримами_и_командами"
HEAD = "Фон на встрече (v2.26.0)"
STAMP = "Управление стримами и командами PRO · v2.26.0 · 11.12.2026"
SHORT = "v2.26.0 · 11.12.2026"
SHOT = ROOT / "build" / "shots" / "conferences.png"

BODY = [
    "В разделе «Конференции» меню «Настройки» разложено на «Звук», «Видео» и «Фон на встрече». В комнате то же меню: «Ещё → Настройки».",
    "Фонов больше: кухня, кафе, домашние и рабочие комнаты, переговорные, растения, город за окном и два узора. «Без фона» и «Размытие» остаются.",
    "Кнопка «+» загружает свой снимок. Он уменьшается и хранится только в этом браузере, не в данных команды. Крестик на плитке убирает его.",
    "Картинки комнат свои, не файлы Яндекс Телемоста. Набор повторяет типы помещений: кухня, офис, переговорная, растения.",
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
        doc.save(path)
        print(fn, "stamp", stamped, "section added")


if __name__ == "__main__":
    main()
