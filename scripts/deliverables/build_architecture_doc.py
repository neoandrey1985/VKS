# -*- coding: utf-8 -*-
"""Архитектура_приложения.docx — только то, что нужно «Конференциям ВКС».

Схемы: overall / microservices (arch_assets) + диаграмма таблиц конференций.
Каталог планирования (бэклог, Kanban, wiki, …) в документ не входит.

Usage: python3 scripts/deliverables/build_architecture_doc.py
Deps: playwright, pillow, python-docx
"""
from __future__ import annotations

import glob
import html
import pathlib
import re

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[2]
ASSETS = pathlib.Path(__file__).resolve().parent / "arch_assets"
MIGR_DIR = ROOT / "backend-java" / "src" / "main" / "resources" / "db" / "migration"
PLAT_DIR = MIGR_DIR.parent / "platform"
BUILD = ROOT / "build" / "arch"
BUILD.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "Архитектура_приложения.docx"
VER = re.search(
    r"const APP_VERSION='([^']+)'",
    (ROOT / "frontend" / "index.html").read_text(encoding="utf-8"),
).group(1)

# Только таблицы, которые относятся к конференциям / входу / изоляции команд
VKS_TABLES = {
    "app_meta": ("Система", "Версия состояния для GET/PUT /api/state"),
    "app_users": ("Система", "Учётки: локальный или доменный вход, роль, привязка к участнику"),
    "app_sessions": ("Система", "Сессии авторизации"),
    "meetings": ("Конференции", "Ритуалы команды: провайдер, ссылка, ведущий, записи, extra (повестка/пароль/вебинар)"),
    "conf_rooms": ("Конференции", "Сохранённые и мгновенные (4 часа) комнаты команды"),
    "conf_prefs": ("Конференции", "Личные настройки входа: микрофон, камера, фон"),
    "org_streams": ("Изоляция", "Потоки для группировки команд (изоляция данных комнат)"),
    "org_teams": ("Изоляция", "Команды; schema_name — схема БД команды"),
    "org_memberships": ("Изоляция", "Роли пользователя в команде / потоке (VIEWER / EDITOR)"),
}
DOMAIN_ORDER = ["Система", "Конференции", "Изоляция"]
DOMAIN_STYLE = {
    "Система": ("#E4EBFB", "#2D5BE3"),
    "Конференции": ("#FBF3E0", "#C98A00"),
    "Изоляция": ("#EAF6F0", "#1F9D6B"),
}


def parse_migrations(d=MIGR_DIR):
    files = sorted(
        glob.glob(str(d / "V*.sql")),
        key=lambda f: int(re.match(r"V(\d+)", pathlib.Path(f).name).group(1)),
    )
    tables, order, migr = {}, [], []
    for f in files:
        name_v = re.match(r"(V\d+)", pathlib.Path(f).name).group(1)
        sql = open(f, encoding="utf-8").read()
        migr.append(name_v)
        for m in re.finditer(r"CREATE TABLE IF NOT EXISTS\s+(\w+)\s*\((.*?)\);", sql, re.S | re.I):
            cols = []
            for line in m.group(2).split("\n"):
                line = line.strip().rstrip(",")
                mm = re.match(r"(\w+)\s+[A-Za-z]", line)
                if mm and mm.group(1).upper() not in ("PRIMARY", "CONSTRAINT", "UNIQUE", "FOREIGN"):
                    cols.append(mm.group(1))
            tables[m.group(1)] = cols
            if m.group(1) not in order:
                order.append(m.group(1))
        for m in re.finditer(r"ALTER TABLE\s+(\w+)\s+ADD COLUMN IF NOT EXISTS\s+(\w+)", sql, re.I):
            if m.group(1) in tables:
                tables[m.group(1)].append(m.group(2))
    return order, tables, migr


def db_svg(names):
    groups = {d: [] for d in DOMAIN_ORDER}
    for t in names:
        dom = VKS_TABLES.get(t, ("Система", ""))[0]
        groups.setdefault(dom, []).append(t)
    xs = [120, 780, 1440]
    W = 520
    s = [
        '<svg width="2160" height="1215" viewBox="0 0 2160 1215" xmlns="http://www.w3.org/2000/svg">',
        '<rect width="2160" height="1215" fill="#FFFFFF"/>',
        '<text x="80" y="76" font-size="46" font-weight="700" fill="#16202E" font-family="Segoe UI,Arial">Таблицы конференций · БД vks</text>',
        '<text x="80" y="118" font-size="25" fill="#5A6B82" font-family="Segoe UI,Arial">'
        "Комнаты, настройки входа и изоляция по командам. Состояние — GET/PUT /api/state (X-Team-Id).</text>",
    ]
    y0 = 200
    for col, dom in enumerate(DOMAIN_ORDER):
        x = xs[col]
        bg, stroke = DOMAIN_STYLE[dom]
        tbls = groups.get(dom, [])
        h = 80 + max(len(tbls), 1) * 40 + 24
        s.append(
            '<rect x="%d" y="%d" width="%d" height="%d" rx="14" fill="%s" stroke="%s" stroke-width="2"/>'
            % (x, y0, W, h, bg, stroke)
        )
        s.append(
            '<text x="%d" y="%d" font-size="26" font-weight="700" fill="#16202E" font-family="Segoe UI,Arial">%s</text>'
            % (x + 22, y0 + 42, html.escape(dom))
        )
        for i, t in enumerate(tbls):
            s.append(
                '<text x="%d" y="%d" font-size="22" fill="#16202E" font-family="Consolas,monospace">• %s</text>'
                % (x + 26, y0 + 88 + i * 40, t)
            )
    s.append(
        '<rect x="120" y="980" width="1920" height="140" rx="16" fill="#F2F5FA" stroke="#DCE3EC" stroke-width="2"/>'
    )
    s.append(
        '<text x="1080" y="1035" text-anchor="middle" font-size="24" font-weight="700" fill="#16202E" font-family="Segoe UI,Arial">'
        "Миграции конференций: V17 meetings · V18 conf_rooms / conf_prefs · V19 extra (повестка, пароль, вебинар)</text>"
    )
    s.append(
        '<text x="1080" y="1080" text-anchor="middle" font-size="22" fill="#5A6B82" font-family="Segoe UI,Arial">'
        "Изоляция: первая команда — public, остальные — team_&lt;id&gt;; платформа org_* в public</text>"
    )
    s.append("</svg>")
    return "".join(s)


def render(svg, out_jpg):
    htmlp = BUILD / (out_jpg.stem + ".html")
    htmlp.write_text(
        "<!doctype html><html><head><meta charset=\"utf-8\"><style>html,body{margin:0}"
        "body{width:2160px;height:1215px;background:#fff}</style></head><body>" + svg + "</body></html>",
        encoding="utf-8",
    )
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 2160, "height": 1215}, device_scale_factor=1)
        pg = ctx.new_page()
        pg.goto(htmlp.as_uri())
        pg.wait_for_timeout(350)
        raw = BUILD / (out_jpg.stem + "_raw.png")
        pg.screenshot(path=str(raw))
        ctx.close()
        b.close()
    im = Image.open(raw).convert("RGB")
    if im.size != (2160, 1215):
        im = im.resize((2160, 1215))
    im.save(out_jpg, quality=90)
    raw.unlink()


def img(doc, path, w=6.61):
    if path.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(path), width=Inches(w))


def tbl(doc, headers, rows):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    for i, h in enumerate(headers):
        t.rows[0].cells[i].text = ""
        r = t.rows[0].cells[i].paragraphs[0].add_run(h)
        r.bold = True
    for row in rows:
        c = t.add_row().cells
        for i, v in enumerate(row):
            c[i].text = str(v)


def main():
    order, tables, migr = parse_migrations()
    porder, ptables, pmigr = parse_migrations(PLAT_DIR)
    for f in sorted(glob.glob(str(PLAT_DIR / "V*.sql"))):
        for m in re.finditer(
            r"ALTER TABLE\s+(\w+)\s+ADD COLUMN IF NOT EXISTS\s+(\w+)",
            open(f, encoding="utf-8").read(),
            re.I,
        ):
            if m.group(1) in tables and m.group(2) not in tables[m.group(1)]:
                tables[m.group(1)].append(m.group(2))
    tables.update(ptables)

    vks_order = [t for t in (order + porder) if t in VKS_TABLES]
    for t in VKS_TABLES:
        if t not in vks_order and t in tables:
            vks_order.append(t)

    render((ASSETS / "overall.svg").read_text(encoding="utf-8"), BUILD / "architecture.jpg")
    render((ASSETS / "microservices.svg").read_text(encoding="utf-8"), BUILD / "micro.jpg")
    render(db_svg(vks_order), BUILD / "db.jpg")

    doc = docx.Document()
    for s in doc.sections:
        s.left_margin = s.right_margin = Inches(1.0)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)

    doc.add_heading("Архитектура приложения", level=0)
    doc.add_paragraph().add_run("Конференции ВКС · v" + VER).italic = True
    doc.add_paragraph(
        "Стек видеокомнат: SPA + Java API + LiveKit + PostgreSQL (БД vks), разворачивается через docker-compose. "
        "Публичный вход — http://localhost:8092."
    )

    doc.add_heading("1. Общая архитектура", level=1)
    doc.add_paragraph(
        "nginx (:8092) раздаёт SPA и проксирует /api и сигналинг LiveKit (/rtc). "
        "Токены комнат выдаёт Java API; медиа идёт на 7893/tcp и 7894/udp, запасной TURN — 7895/udp."
    )
    img(doc, BUILD / "architecture.jpg")
    doc.add_heading("Компоненты", level=2)
    tbl(
        doc,
        ["Компонент", "Технология", "Роль", "Доступ"],
        [
            ["Веб-интерфейс (SPA)", "Vanilla JS, один index.html", "Конференции, доска, профиль, справка", "через nginx :8092"],
            ["nginx (web)", "nginx", "статика, /docs, reverse-proxy, /rtc", ":8092 — публичный"],
            ["API (api)", "Java 17, Spring Boot", "auth, /api/state, токены комнат, записи, транскрипт и протокол", "внутренний"],
            ["LiveKit", "livekit-server", "видеокомнаты", "7893/tcp, 7894/udp, TURN 7895/udp"],
            ["БД (db)", "PostgreSQL 16 · vks", "комнаты, prefs, учётки, изоляция команд", "внутренний, pgdata"],
        ],
    )

    doc.add_heading("2. Архитектура микросервисов", level=1)
    doc.add_paragraph(
        "Сервисы docker-compose в одной сети. Наружу — HTTP :8092, медиа LiveKit 7893/tcp · 7894/udp и TURN 7895/udp; "
        "сигналинг через nginx /rtc."
    )
    img(doc, BUILD / "micro.jpg")
    doc.add_heading("Сервисы", level=2)
    tbl(
        doc,
        ["Сервис", "Образ / стек", "Зависит от", "Порт", "Назначение"],
        [
            ["web", "./frontend (nginx)", "api, livekit", "8092:80", "SPA, /docs, /rtc"],
            ["api", "./backend-java (Spring Boot)", "db (healthy)", "внутр.", "REST, auth, Flyway, JWT комнат"],
            ["livekit", "livekit/livekit-server", "—", "7893/tcp, 7894/udp, 7895/udp", "Видео и TURN; ключ LIVEKIT_API_KEY"],
            ["db", "postgres:16", "—", "внутр.", "БД vks, pgdata"],
            ["analytics", "FastAPI, GigaAM v3", "—", "внутр.", "Полная расшифровка записи на сервере ВКС и протокол по тексту"],
        ],
    )
    doc.add_paragraph(
        "Сервис analytics принимает запись от API и строит полный транскрипт моделью GigaAM v3. Аудио остаётся на сервере ВКС. Протокол собирается по тексту расшифровки: облачная модель получает только текст, если задан ключ."
    )

    doc.add_heading("3. База данных конференций", level=1)
    doc.add_paragraph(
        "В документе перечислены только таблицы, нужные комнатам, входу и изоляции команд. "
        "Состояние команды — GET/PUT /api/state с заголовком X-Team-Id."
    )
    img(doc, BUILD / "db.jpg")
    doc.add_heading("Миграции, важные для ВКС", level=2)
    conf_migr = [v for v in migr if v in ("V17", "V18", "V19") or v in migr[-3:]]
    # всегда показать V17–V19 если есть
    show = []
    for v in ("V17", "V18", "V19"):
        if v in migr and v not in show:
            show.append(v)
    for v in migr:
        if v not in show and v.startswith("V1") and int(v[1:]) >= 17:
            show.append(v)
    MDESC = {
        "V17": "meetings — комнаты ритуалов (провайдер, ссылка, ведущий, записи)",
        "V18": "conf_rooms и conf_prefs — сохранённые/мгновенные комнаты и настройки входа",
        "V19": "meetings.extra и conf_rooms.extra — повестка, пароль, вебинар, чат, протокол",
    }
    tbl(doc, ["Версия", "Что добавляет"], [[v, MDESC.get(v, "")] for v in show])
    doc.add_heading("Платформа изоляции", level=2)
    PDESC = {
        "V1": "org_streams, org_teams, org_memberships — команды и роли",
        "V2": "org_stream_docs — служебный документ потока (не экран планирования)",
        "V3": "org_memberships.position",
        "V4": "app_users.member_name — привязка к участнику",
        "V5": "доменный вход (auth_provider, external_dn)",
        "V6": "app_users.email — регистрация с подтверждением администратора",
    }
    tbl(doc, ["Версия платформы", "Что добавляет"], [[v, PDESC.get(v, "")] for v in pmigr])
    for line in [
        "Первая команда (t1) — схема public; остальные — team_<id>.",
        "Hibernate выбирает схему по команде запроса (TenantContext).",
        "Имя комнаты LiveKit включает id команды (или потока для общей PI-комнаты).",
    ]:
        doc.add_paragraph(line, style="List Bullet")

    doc.add_heading("Каталог таблиц ВКС", level=2)
    rows = []
    for name in vks_order:
        dom, purp = VKS_TABLES.get(name, ("—", "—"))
        cols = tables.get(name, [])
        key = ", ".join(cols[:6]) + (" …" if len(cols) > 6 else "")
        rows.append([name, dom, str(len(cols)), key, purp])
    tbl(doc, ["Таблица", "Домен", "Колонок", "Ключевые поля", "Назначение"], rows)

    doc.add_heading("4. Потоки данных", level=1)
    for line in [
        "Браузер → nginx (:8092) → SPA.",
        "SPA ↔ API: вход, профиль, GET/PUT /api/state (X-Team-Id).",
        "SPA ↔ API: GET /api/meetings/token — JWT LiveKit.",
        "SPA ↔ API: POST /api/meetings/notes и POST /api/meetings/transcribe — транскрипт и протокол встречи.",
        "SPA ↔ LiveKit: сигналинг /rtc, медиа 7893/tcp и 7894/udp, TURN 7895/udp.",
        "Записи встреч — том api (MEETINGS_RECORDINGS_DIR). Рядом лежат файлы транскрипта и протокола.",
        "API → analytics: POST /analytics/transcribe по записи на сервере, если транскрипция была включена.",
        "API → analytics: POST /analytics/protocol по тексту расшифровки. Облачная модель, если ключ задан, получает только текст.",
        "API → PostgreSQL БД vks (Flyway).",
    ]:
        doc.add_paragraph(line, style="List Bullet")
    doc.add_paragraph().add_run("Сгенерировано для «Конференции ВКС» v" + VER + ".").italic = True
    doc.save(str(OUT))
    print("saved", OUT, OUT.stat().st_size, "bytes; vks tables:", len(vks_order))


if __name__ == "__main__":
    main()
