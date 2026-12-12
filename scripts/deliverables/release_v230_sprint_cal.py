# -*- coding: utf-8 -*-
"""v2.30.0: календарь спринтов Q1–Q4 × C1–C6 + полный регресс автотестов.

Штамп версии во всех .docx продукта, разделы в руководствах/описаниях,
запись в Release Notes. Идемпотентно.
Запуск: python scripts/deliverables/release_v230_sprint_cal.py
"""
import glob
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = "Управление_стримами_и_командами"
HEAD = "Календарь спринтов Q×C и регресс 2.30.0"
BODY = [
    "Спринты живут в стабильном календаре: год → кварталы Q1–Q4, в каждом квартале слоты C1–C6; C6 — обычный спринт плюс окно Innovation & Planning (I&P). Подпись слота: Q3.C3-2026.",
    "В данных хранятся id слотов (не порядковые 1…N). При загрузке старые номера мигрируют в id. В «Параметрах» — таблица календаря (квартал, слот, I&P, даты).",
    "Автоматизации идут по календарю: авто-набор спринта, перенос незавершённых в следующий слот, CFD, программная доска PI, EDA, бюджет, техдолг, Гант (резерв и фильтр), Монте-Карло P50/P85, помощник («спринт 4» или «Q3.C4-2026»).",
    "Релизы задаются диапазоном слотов; состав и уверенность считают попадание задач по порядку слотов. Уровень стрима (PI / Program Board) сопоставляет слоты команды с итерациями PI.",
    "Автотесты: smoke каждого раздела NAV, поведенческая проверка всех разделов, авто-набор/carryover/календарь, Java MockMvc и Python analytics — полный регресс `make test`.",
]
NARRATIVE = {
    f"Руководство_пользователя_{P}.docx",
    f"Описание_{P}.docx",
    f"Иллюстрированное_описание_{P}.docx",
}
ADMIN = {
    f"Руководство_администратора_{P}.docx",
    f"Инструкция_по_развёртыванию_{P}.docx",
}
PREV = ("2.29.1", "2.29.0", "2.28.0")
CUR = "2.30.0"


def set_text(p, text):
    if p.runs:
        p.runs[0].text = text
        for r in p.runs[1:]:
            r.text = ""
    else:
        p.add_run(text)


def bump_stamp(doc):
    n = 0
    for p in doc.paragraphs[:12]:
        t = p.text
        for old in PREV:
            if old in t and ("v" + old in t or "Версия" in t or "версия" in t or t.strip().startswith("v")):
                set_text(p, t.replace(old, CUR))
                n += 1
                break
            if t.startswith("Версия приложения " + old) or t.startswith("v" + old):
                set_text(p, t.replace(old, CUR))
                n += 1
                break
    return n


def version_all_text(doc):
    n = 0
    for p in doc.paragraphs:
        t = p.text
        if not t:
            continue
        nt = t
        for old in PREV:
            if old in nt:
                nt = nt.replace(old, CUR)
        if nt != t:
            set_text(p, nt)
            n += 1
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    t = p.text
                    if not t:
                        continue
                    nt = t
                    for old in PREV:
                        if old in nt:
                            nt = nt.replace(old, CUR)
                    if nt != t:
                        set_text(p, nt)
                        n += 1
    return n


def add_section(doc):
    if any(p.text.strip() == HEAD for p in doc.paragraphs):
        return False
    doc.add_paragraph(HEAD, style="Heading 1")
    for line in BODY:
        doc.add_paragraph(line, style="List Bullet")
    return True


def add_admin_note(doc):
    marker = "Календарь спринтов (платформа данных команды)"
    if any(marker in (p.text or "") for p in doc.paragraphs):
        return False
    doc.add_paragraph(marker, style="Heading 2")
    for line in BODY[:3]:
        doc.add_paragraph(line, style="List Bullet")
    doc.add_paragraph(
        "Поле `params.sprints` после миграции равно длине `sprintCal`. Схема команды (public / team_<id>) "
        "не меняется: календарь — часть JSON-состояния команды, не отдельная таблица.",
        style="List Bullet",
    )
    return True


def add_release_notes(doc):
    if any(p.text.startswith("v2.30.0") for p in doc.paragraphs):
        return False
    anchor = next((p for p in doc.paragraphs if p.text.startswith("v2.29.") or p.text.startswith("v2.28.")), None)
    if anchor is None:
        return add_section(doc)
    anchor.insert_paragraph_before("v2.30.0 · 2026-12-11").style = anchor.style
    for line in reversed(BODY):
        anchor.insert_paragraph_before(line, style="List Bullet")
    return True


def main():
    files = sorted({Path(p).name for p in glob.glob(str(ROOT / f"*_{P}.docx"))})
    files += sorted({Path(p).name for p in glob.glob(str(ROOT / "Тестовая документация" / f"*_{P}*.docx"))})
    if (ROOT / "Архитектура_приложения.docx").exists():
        files.append("Архитектура_приложения.docx")
    for fn in files:
        path = ROOT / fn if not fn.startswith("Тестовая") else ROOT / "Тестовая документация" / Path(fn).name
        if not path.exists():
            # glob already gave basename under Тестовая документация
            alt = ROOT / "Тестовая документация" / Path(fn).name
            path = alt if alt.exists() else ROOT / fn
        if not path.exists():
            print("skip missing", fn)
            continue
        doc = docx.Document(path)
        stamped = bump_stamp(doc)
        replaced = version_all_text(doc)
        added = False
        if Path(fn).name.startswith("Release_Notes") or path.name.startswith("Release_Notes"):
            added = add_release_notes(doc)
        elif path.name in NARRATIVE:
            added = add_section(doc)
        elif path.name in ADMIN:
            added = add_admin_note(doc)
        if stamped or replaced or added:
            doc.save(path)
        print(f"{path.name[:58]:58s} stamp={stamped} repl={replaced} section={added}")


if __name__ == "__main__":
    main()
