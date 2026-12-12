# -*- coding: utf-8 -*-
"""Знак приложения и кнопка темы в шапке (v2.27.0).

Штамп версии в начале документов. Исторические разделы v2.26 не переименовывает.
В руководстве поправляет место кнопки темы. Повторный запуск безопасен.
"""
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = "Управление_стримами_и_командами"
HEAD = "Знак приложения и тема (v2.27.0)"
BODY = [
    "В шапке слева от названия — знак приложения: рамка стрима, три команды, линия потока и шаг спринта. Тот же знак — во вкладке браузера.",
    "Кнопка «◐» снова в шапке, слева от меню пользователя. Один клик переключает светлую и тёмную тему, выбор запоминается в этом браузере.",
    "В «Моём профиле», блок «Настройки», переключатель темы остаётся.",
]
REPL = {
    "«◐ Тема» (в «Моём профиле», блок «Настройки») — переключает светлую и тёмную тему оформления. Как работает: инвертирует тему интерфейса и перерисовывает текущий экран.":
        "«◐» в шапке — переключает светлую и тёмную тему в один клик; выбор запоминается в браузере. Тот же переключатель есть в «Моём профиле», блок «Настройки». Как работает: ставит тему и перерисовывает текущий экран.",
    "Тема, плотность и стартовая страница переключаются здесь (раньше — в меню пользователя).":
        "Кнопка «◐» в шапке переключает тему и запоминает выбор. Здесь же, в «Настройках», остаются тема, плотность и стартовая страница.",
    "Меню пользователя (аватар ▾): «Мой профиль» (тема, плотность, стартовая страница, пароль), роль и вход, данные (Excel, отчёт PPTX, JSON, импорт, сброс), видеообзор, «Выйти».":
        "В шапке — знак приложения и кнопка «◐» (светлая / тёмная тема). Меню пользователя (аватар ▾): «Мой профиль» (тема, плотность, стартовая страница, пароль), роль и вход, данные (Excel, отчёт PPTX, JSON, импорт, сброс), видеообзор, «Выйти».",
    "Меню пользователя (аватар ▾): «Мой профиль» (там же тема, плотность, стартовая страница и пароль — глава 23), роль и вход, данные (Excel, отчёт PPTX, JSON, импорт, сброс), видеообзор, «Выйти».":
        "В шапке — знак приложения и кнопка «◐» (светлая / тёмная тема, выбор запоминается). Меню пользователя (аватар ▾): «Мой профиль» (там же тема, плотность, стартовая страница и пароль — глава 23), роль и вход, данные (Excel, отчёт PPTX, JSON, импорт, сброс), видеообзор, «Выйти».",
}
NARRATIVE = {
    f"Руководство_пользователя_{P}.docx",
    f"Описание_{P}.docx",
    f"Иллюстрированное_описание_{P}.docx",
    f"Руководство_администратора_{P}.docx",
    f"Инструкция_по_развёртыванию_{P}.docx",
    f"Release_Notes_{P}.docx",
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
        # «v2.26.0 · 2026-12-11» в Release Notes — заголовок прошлого выпуска, его не переписывать.
        if t.startswith("v2.26.0 · 11.12") or t.startswith("Версия приложения 2.26.0") or "PRO · v2.26.0" in t:
            set_text(p, t.replace("2.26.0", "2.27.0"))
            n += 1
    return n


def replace_known(doc):
    n = 0
    for p in doc.paragraphs:
        if p.text in REPL:
            set_text(p, REPL[p.text])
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
    if any(p.text.startswith("v2.27.0") for p in doc.paragraphs):
        return False
    anchor = next((p for p in doc.paragraphs if p.text.startswith("v2.26.0 ·")), None)
    if anchor is None:
        return add_section(doc)
    head = anchor.insert_paragraph_before("v2.27.0 · 2026-12-11")
    head.style = anchor.style
    # insert_paragraph_before inserts immediately before anchor, so insert bullets
    # in reverse by always inserting before the version heading's next sibling... 
    # After inserting the heading, bullets must sit between the heading and v2.26.
    # Insert each bullet before the old v2.26 paragraph, after the new heading.
    for line in BODY:
        b = anchor.insert_paragraph_before(line, style="List Bullet")
    return True


def main():
    files = sorted({p.name for p in ROOT.glob(f"*{P}*.docx")} | {f"Руководство_администратора_{P}.docx", f"Архитектура_приложения.docx"})
    for fn in files:
        path = ROOT / fn
        if not path.exists():
            print(fn, "missing")
            continue
        doc = docx.Document(path)
        stamped = bump_stamp(doc)
        replaced = replace_known(doc)
        added = False
        if fn in NARRATIVE:
            added = add_release_notes(doc) if fn.startswith("Release_Notes") else add_section(doc)
        doc.save(path)
        print(fn, "stamp", stamped, "replaced", replaced, "added", added)


if __name__ == "__main__":
    main()
