# -*- coding: utf-8 -*-
"""Дописать в повествовательные документы раздел v2.23.0 и обновить штамп версии."""
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = "Управление_стримами_и_командами"
HEAD = "Конференции ритуалов (v2.23.0)"
STAMP = "Управление стримами и командами PRO · v2.23.0 · 08.12.2026"

BODY = [
    "На дэйли, груминге, демо спринта, ретро и PI стрима есть карточка конференции: постоянная ссылка (Телемост, Dion, Zoom или своя) либо комната «В приложении».",
    "В комнате приложения — камера, микрофон, демонстрация экрана и запись спринта. Наблюдатель подключается без камеры и микрофона. Запись сохраняется у спринта и скачивается из карточки.",
    "У каждой команды своя комната ритуала. Комната PI одна на весь стрим и хранится в документе стрима. Таймер и повестка собираются из данных этого раздела.",
    "Чтобы видео в приложении заработало, в стеке должен быть контейнер livekit. Браузер ходит в сигналинг по адресу сервера (путь /rtc) и отдаёт медиа на порты 7891/tcp и 7892/udp (7881/7882 занимает «Планирование», оба стека могут работать рядом). На Windows стек поднимается без docker-compose.host.yml.",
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
    for p in doc.paragraphs[:8]:
        if p.text.startswith("v2.") or "PRO · v2." in p.text:
            for r in p.runs:
                r.text = ""
            if p.runs:
                p.runs[0].text = STAMP if "PRO" in p.text or p.text.startswith("Управление") else "v2.23.0 · 08.12.2026"
            else:
                p.text = STAMP
            n += 1
    return n


def main():
    for fn in FILES:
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
        if "администратора" in fn or "развёртыванию" in fn:
            doc.add_paragraph(
                "Ссылки и записи команды — таблица meetings (миграция V17, схема каждой команды). Комната PI — поле meeting документа стрима. Записи файлов лежат в томе recordings и разделены по команде или стриму. Ключи LiveKit задаются LIVEKIT_API_KEY и LIVEKIT_API_SECRET и совпадают с livekit/livekit.yaml.",
                style="List Bullet",
            )
        doc.save(path)
        print(fn, "stamp", stamped, "section added")


if __name__ == "__main__":
    main()
