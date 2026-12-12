# -*- coding: utf-8 -*-
"""Дописать в повествовательные документы раздел v2.22.0 и обновить штамп версии."""
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = "Управление_стримами_и_командами"
HEAD = "Практики потока и приёмки (v2.22.0)"
STAMP = "Управление стримами и командами PRO · v2.22.0 · 08.12.2026"

BODY = [
    "Приёмка инкремента живёт в «Демо спринта»: одно решение на спринт (Принят / Принят с доработками / Не принят) и список принятых ID. Статус «Готово» в бэклоге готовность к показу не заменяет.",
    "Если у команды есть вердикт по спринту, повестка System Demo берёт только принятые истории этого спринта. Без вердикта по-прежнему берутся истории в статусе «Готово». Итог ревью виден на экране System Demo.",
    "Уверенность в PI (оценка 1–5) ставится на существующих целях PI стрима. Среднее показывается рядом с предсказуемостью по бизнес-ценности.",
    "Класс обслуживания задачи — Стандарт, Фикс. дата, Срочно или Нематериальное. «Срочно» не входит в WIP колонки. У колонки Kanban есть политика входа и выхода. В аналитике SLE: 85% задач класса завершаются за N дней по датам «в работу» и «готово».",
    "Ворота этапа на иерархическом Ганте: Открыты / Условно / Пройдены и критерий выхода DoD, Демо или Релиз. Отдельного журнала ворот нет.",
    "Класс ROAM ставится в реестре рисков команды и виден в существующем ROAM стрима. Второй реестр не создаётся.",
    "«Прослеживаемость» — единственный новый раздел меню. Таблица только для чтения: эпик → работа → релиз → дефект → решение.",
]

FILES = [
    f"Руководство_пользователя_{P}.docx",
    f"Описание_{P}.docx",
    f"Иллюстрированное_описание_{P}.docx",
    f"Руководство_администратора_{P}.docx",
    f"Инструкция_по_развёртыванию_{P}.docx",
]


def bump_stamp(doc):
    n = 0
    for p in doc.paragraphs[:6]:
        if p.text.startswith("v2.") or "PRO · v2." in p.text:
            for r in p.runs:
                r.text = ""
            if p.runs:
                p.runs[0].text = STAMP if "PRO" in p.text or p.text.startswith("Управление") else "v2.22.0 · 08.12.2026"
            else:
                p.text = STAMP
            n += 1
    return n


def main():
    for fn in FILES:
        path = ROOT / fn
        doc = docx.Document(path)
        stamped = bump_stamp(doc)
        if any(p.text.strip() == HEAD for p in doc.paragraphs):
            doc.save(path)
            print(fn, "stamp", stamped, "section already present")
            continue
        doc.add_paragraph(HEAD, style="Heading 1")
        for line in BODY:
            doc.add_paragraph(line, style="List Bullet")
        if "администратора" in fn or "развёртыванию" in fn:
            doc.add_paragraph(
                "Данные команды: миграция V16 (tasks.cos, tasks.gates, boards.policy, risks.roam, таблица sprint_reviews) применяется Flyway и к public, и к схеме каждой команды. Голоса уверенности PI лежат в документе стрима, не в таблице команды.",
                style="List Bullet",
            )
        doc.save(path)
        print(fn, "stamp", stamped, "section added")


if __name__ == "__main__":
    main()
