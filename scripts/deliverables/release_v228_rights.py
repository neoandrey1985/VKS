# -*- coding: utf-8 -*-
"""Права участников и расширенные реакции (v2.28.0).

Штамп версии в начале документов. Заголовок выпуска v2.27 в Release Notes не переписывает.
Повторный запуск безопасен.
"""
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = "Управление_стримами_и_командами"
HEAD = "Права участников и реакции (v2.28.0)"
BODY = [
    "В настройках «Конференции» два новых пункта: «Права участников» и «Реакции». В комнате то же меню: «Ещё → Настройки».",
    "Права участников — микрофон, камера, экран, чат, поднятая рука и реакции. Одни права на все комнаты команды. Ведущий и соведущий этими ограничениями не связаны.",
    "Реакций 32. Тот же набор на кнопке смайла и в пункте «Реакции». Звук реакции включается отдельно.",
]
NARRATIVE = {
    f"Руководство_пользователя_{P}.docx",
    f"Описание_{P}.docx",
    f"Иллюстрированное_описание_{P}.docx",
}


def set_text(p, text):
    if p.runs:
        p.runs[0].text = text
        for r in p.runs[1:]:
            r.text = ""
    else:
        p.add_run(text)


def bump_stamp(doc):
    n = 0
    for p in doc.paragraphs[:8]:
        t = p.text
        if t.startswith("v2.27.0 · 11.12") or t.startswith("Версия приложения 2.27.0"):
            set_text(p, t.replace("2.27.0", "2.28.0"))
            n += 1
    return n


def add_section(doc):
    if any(p.text.strip() == HEAD for p in doc.paragraphs):
        return False
    doc.add_paragraph(HEAD, style="Heading 1")
    for line in BODY:
        doc.add_paragraph(line, style="List Bullet")
    return True


def add_release_notes(doc):
    if any(p.text.startswith("v2.28.0") for p in doc.paragraphs):
        return False
    anchor = next((p for p in doc.paragraphs if p.text.startswith("v2.27.0 ·")), None)
    if anchor is None:
        return add_section(doc)
    anchor.insert_paragraph_before("v2.28.0 · 2026-12-11").style = anchor.style
    for line in BODY:
        anchor.insert_paragraph_before(line, style="List Bullet")
    return True


def main():
    files = sorted(p.name for p in ROOT.glob("*.docx"))
    for fn in files:
        if fn.startswith("Архитектура"):
            continue
        path = ROOT / fn
        doc = docx.Document(path)
        stamped = bump_stamp(doc)
        added = False
        if fn.startswith("Release_Notes"):
            added = add_release_notes(doc)
        elif fn in NARRATIVE:
            added = add_section(doc)
        if stamped or added:
            doc.save(path)
        print(fn, "stamp", stamped, "section", added)


if __name__ == "__main__":
    main()
