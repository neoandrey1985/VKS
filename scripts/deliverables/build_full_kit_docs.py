# -*- coding: utf-8 -*-
"""Generate the complementary documentation kit for «Управление стримами и командами».

Produces (repo root):
  • Быстрый_старт_Управление_стримами_и_командами.docx
  • Runbook_эксплуатации_Управление_стримами_и_командами.docx
  • Матрица_ролей_и_прав_Управление_стримами_и_командами.docx
  • Импорт_и_экспорт_данных_Управление_стримами_и_командами.docx
  • API_справочник_Управление_стримами_и_командами.docx
  • Сценарий_обучения_Управление_стримами_и_командами.docx
  • Release_Notes_Управление_стримами_и_командами.docx
  • docs/Шпаргалка_клавиш_и_разделов.md

Reads APP_VERSION / CHANGELOG / TOUR from frontend/index.html.

Usage: python scripts/deliverables/build_full_kit_docs.py
Deps: python-docx
"""
from __future__ import annotations

import pathlib
import re
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

ROOT = pathlib.Path(__file__).resolve().parents[2]
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
VER = re.search(r"const APP_VERSION='([^']+)'", HTML).group(1)
APP_DATE = re.search(r"const APP_DATE='([^']+)'", HTML).group(1)
TODAY = date.today().isoformat()
APP = "Управление стримами и командами"
SFX = "Управление_стримами_и_командами"


def _set_run_font(run, size=11, bold=False, color=None):
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def new_doc(title: str, subtitle: str) -> Document:
    doc = Document()
    sect = doc.sections[0]
    sect.top_margin = sect.bottom_margin = Pt(56)
    sect.left_margin = sect.right_margin = Pt(64)
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")

    p = doc.add_paragraph()
    r = p.add_run(title)
    _set_run_font(r, 22, True, (45, 91, 227))

    p = doc.add_paragraph()
    r = p.add_run(subtitle)
    _set_run_font(r, 11, False, (90, 107, 130))

    p = doc.add_paragraph()
    r = p.add_run(f"Версия приложения {VER} · дата документа {APP_DATE or TODAY}")
    _set_run_font(r, 10, False, (90, 107, 130))
    doc.add_paragraph()
    return doc


def h(doc, text, level=1):
    p = doc.add_paragraph()
    r = p.add_run(text)
    _set_run_font(r, 16 if level == 1 else 13, True, (14, 20, 28) if level == 1 else (45, 91, 227))
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(4)


def para(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    _set_run_font(r, 11)
    p.paragraph_format.space_after = Pt(4)


def bullets(doc, items):
    for it in items:
        p = doc.add_paragraph(style="List Bullet")
        r = p.add_run(it)
        _set_run_font(r, 11)


def table(doc, headers, rows):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = "Table Grid"
    for i, name in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        r = cell.paragraphs[0].add_run(name)
        _set_run_font(r, 10, True, (255, 255, 255))
        shading = cell._element.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "2D5BE3")
        shd.set(qn("w:val"), "clear")
        shading.append(shd)
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            cell = t.rows[ri + 1].cells[ci]
            cell.text = ""
            r = cell.paragraphs[0].add_run(str(val))
            _set_run_font(r, 10)
    doc.add_paragraph()


def save(doc: Document, name: str) -> pathlib.Path:
    path = ROOT / name
    doc.save(path)
    print("wrote", path.name, path.stat().st_size, "bytes")
    return path


def parse_changelog():
    m = re.search(r"const CHANGELOG=\[(.*?)\n\];", HTML, re.S)
    if not m:
        return []
    body = m.group(1)
    out = []
    for block in re.finditer(
        r"\{v:'([^']+)',date:'([^']+)',items:\[(.*?)\]\}", body, re.S
    ):
        items = re.findall(r"'((?:\\'|[^'])*)'", block.group(3))
        out.append({"v": block.group(1), "date": block.group(2), "items": items})
    return out


def parse_tour():
    tour = []
    for mm in re.finditer(
        r"\{v:'([^']+)'(?:,shot:'([^']+)')?,h:'([^']*)',p:'((?:\\'|[^'])*)',d:(\d+)\}",
        HTML,
    ):
        tour.append(
            {
                "v": mm.group(1),
                "h": mm.group(3),
                "p": mm.group(4).replace("\\'", "'"),
                "d": int(mm.group(5)),
            }
        )
    return tour


def build_quick_start():
    doc = new_doc(
        "Быстрый старт",
        f"Первый час и первый спринт в приложении «{APP}»",
    )
    h(doc, "За 5 минут")
    bullets(
        doc,
        [
            "Откройте http://localhost:8090 (после docker compose up --build; в Cloud VM при необходимости — с docker-compose.host.yml).",
            "Если включена серверная авторизация — войдите локально или через домен (логин, user@domain или DOMAIN\\user). При настроенном Kerberos доступна кнопка «Войти через Windows». Иначе выберите роль в меню пользователя: для работы нужен «Редактор» или «Администратор».",
            "В шапке выберите стрим и команду — у каждой команды свои данные (ключ streamapp:<id>, на сервере — схема + заголовок X-Team-Id).",
            "Стартовая страница по умолчанию — «Мой день»; при желании смените в «Мой профиль».",
            "Пройдите встроенный тур «Обзор» или скачайте видео-обзор в разделе Support.",
        ],
    )
    h(doc, "Первый час — чеклист")
    bullets(
        doc,
        [
            "Оргструктура: проверьте стримы и команды (раздел «Стримы и команды» / мастер «Новый стрим»).",
            "Команда управления стрима: лидер, ИТ-лидер, архитектор, ПМ — в карточке стрима или через /api/org/memberships.",
            "Параметры команды: дата старта, число спринтов, focus factor, цель проекта.",
            "Бэклог команды: эпики/истории или мастер «＋ → Новый проект».",
            "Приоритизация: RICE или WSJF — Must/Should на ближайший спринт.",
            "Цель спринта и Kanban/доска текущей команды.",
            "Уровень стрима: дашборд стрима, Гант стрима, PI board — сводки по командам.",
            "База знаний: «＋ Пространство» (с домашней страницей) и «＋ Страница»; при необходимости удаление ✕.",
            "Экспорт: сразу JSON-бэкап текущей команды (меню → Данные).",
        ],
    )
    h(doc, "Первый спринт — ритм")
    table(
        doc,
        ["Когда", "Что сделать в приложении"],
        [
            ["Планирование", "Бэклог команды → оценка → цель спринта → загрузка"],
            ["Ежедневно", "«Мой день», Daily, импедименты, доска/Kanban"],
            ["Стрим", "Дашборд стрима, зависимости, цели PI и уверенность 1–5, SoS / ROAM"],
            ["Середина", "Груминг, риски, scope-лог, wiki-страницы"],
            ["Обзор / демо", "Вердикт спринт-ревью и принятые задачи, System Demo стрима, релиз/вехи, PPTX"],
            ["Ретро", "Ретроспектива → action items → в бэклог"],
        ],
    )
    h(doc, "Чего не делать в первый день")
    bullets(
        doc,
        [
            "Не нажимайте «Сброс» без экспорта JSON — данные команды вернутся к демо-набору.",
            "Не работайте под «Просмотр», если нужно сохранять изменения.",
            "Не путайте данные команд: переключение только через switcher стрима/команды.",
            "Не правьте одновременно одно state с двух браузеров без учёта 409 (см. Runbook).",
        ],
    )
    h(doc, "Куда смотреть дальше")
    bullets(
        doc,
        [
            "Полное «Руководство пользователя» и иллюстрированное описание — в Support.",
            "Права ролей и назначений стрим/команда — «Матрица ролей и прав».",
            "Данные и Jira — «Импорт и экспорт данных».",
            "Обучение — «Сценарий обучения» (60–90 мин).",
        ],
    )
    return save(doc, f"Быстрый_старт_{SFX}.docx")


def build_runbook():
    doc = new_doc(
        "Runbook эксплуатации",
        "Обновление, бэкап, типовые сбои docker/nginx/API, конфликт 409 и мультитенантность",
    )
    h(doc, "Стек")
    para(
        doc,
        "Сервисы docker compose: db (PostgreSQL 16, том pgdata), api (Spring Boot), "
        "analytics (FastAPI), web (nginx + SPA). Внешняя точка входа — http://localhost:8090. "
        "В Cloud Agent VM при проблемах bridge: docker compose -f docker-compose.yml -f docker-compose.host.yml up -d --build.",
    )
    h(doc, "Доменный вход")
    bullets(
        doc,
        [
            "Выключен, пока пусты LDAP_URL и KERBEROS_KEYTAB. Включение: AUTH_LOCAL_USERS, LDAP_URL, LDAP_BASE_DN, LDAP_DOMAIN, LDAP_BIND_DN/PASSWORD, LDAP_GROUP_ADMIN/EDITOR/VIEWER, LDAP_DEFAULT_ROLE.",
            "Kerberos/SPNEGO: KERBEROS_SPN и KERBEROS_KEYTAB (файл в контейнер api). nginx проксирует Authorization и отдаёт WWW-Authenticate.",
            "JIT: первая успешная проверка создаёт app_users с auth_provider=LDAP или KERBEROS. Роль из групп обновляется при каждом входе.",
            "Назначения стрим/команда администратор задаёт в «Ролях»; группы домена их не заменяют.",
            "Смена пароля доменной учётки — только в Active Directory (в приложении ответ domain_account).",
        ],
    )
    h(doc, "Мультитенантность")
    bullets(
        doc,
        [
            "Платформенные таблицы (org_streams, org_teams, org_memberships, app_users) — схема public, миграции db/platform.",
            "Данные первой команды (t1) — public; остальных — team_<id> (те же Flyway db/migration).",
            "Запросы команды несут X-Team-Id (или ?team=); доска — /ws/board?team=.",
            "Документ стрима: /api/org/streams/{id}/doc (локально streamapp:stream:<id>).",
        ],
    )
    h(doc, "Обновление версии")
    bullets(
        doc,
        [
            "git pull (или scripts/sync_dropbox_clone.ps1 / .sh в Dropbox-клоне).",
            "docker compose up -d --build (или с docker-compose.host.yml).",
            "Проверить APP_VERSION в сайдбаре и health api/analytics.",
        ],
    )
    h(doc, "Резервная копия и восстановление")
    bullets(
        doc,
        [
            "Прикладной бэкап команды: меню → Данные → «Экспорт в JSON» (текущий team state).",
            "Восстановление JSON: администратор → «Импорт из JSON» в контексте нужной команды.",
            "Бэкап БД: docker compose exec -T db pg_dump -U planirovanie planirovanie > backup.sql",
            "Том Docker pgdata не удаляйте при обычном down без -v.",
        ],
    )
    h(doc, "Конфликт 409 (version_conflict)")
    para(
        doc,
        "PUT /api/state требует baseVersion в контексте X-Team-Id. Если другой клиент уже сохранил "
        "новую версию этой команды, сервер отвечает 409. UI подтягивает свежий state; повторите правку. "
        "Не делайте «слепой» повтор PUT со старым baseVersion.",
    )
    h(doc, "Логи и диагностика")
    bullets(
        doc,
        [
            "docker compose logs -f api | analytics | web | db",
            "Индикатор синхронизации в шапке: сеть/401 — проверьте вход и nginx proxy.",
            "ANALYTICS_AUTH_ENABLED=true — те же Bearer-токены, что у Java API.",
            "Ошибка доступа к команде: проверьте membership / роль стрима (effectiveRole).",
        ],
    )
    h(doc, "Типовые поломки")
    table(
        doc,
        ["Симптом", "Что проверить"],
        [
            ["Белый экран / старая версия UI", "Пересборка web, Ctrl+F5, APP_VERSION"],
            ["401 на /api/state", "Войти заново; токен. Домен: LDAP_URL и группы; Windows-вход — keytab и SPN"],
            ["Доменный пользователь не входит", "Логин без домена или user@domain; LDAP_BIND_*; группа → роль; default-role"],
            ["403 на запись / чужая команда", "Роль VIEWER или нет membership на team/stream"],
            ["Пустая новая команда", "Ожидаемо: migrate() не сидит демо без T-01"],
            ["Jira/Slack «не настроена»", "JIRA_* / SLACK_* у api"],
            ["db unhealthy", "docker compose ps; DB_PASSWORD согласован"],
        ],
    )
    return save(doc, f"Runbook_эксплуатации_{SFX}.docx")


def build_roles():
    doc = new_doc(
        "Матрица ролей и прав",
        "UI PERM, JWT VIEWER/EDITOR/ADMIN и назначения стрим/команда (effectiveRole)",
    )
    h(doc, "Уровни ролей")
    para(
        doc,
        "В UI: viewer / editor / admin. PERM.canEdit = роль ≠ viewer; PERM.canAdmin = admin. "
        "На сервере: VIEWER / EDITOR / ADMIN. Для команды действует OrgService.effectiveRole: "
        "ADMIN — всё; без назначений — общая роль на всех командах; иначе максимум из роли в команде "
        "и роли в её стриме. Участник команды без STREAM-роли видит документ стрима только на чтение.",
    )
    table(
        doc,
        ["Действие", "Просмотр", "Редактор", "Администратор"],
        [
            ["Чтение разделов команды / стрима", "Да*", "Да", "Да"],
            ["Правка бэклога, досок, wiki команды", "Нет", "Да", "Да"],
            ["Создание/удаление wiki-пространств и страниц", "Нет", "Да", "Да"],
            ["Документ стрима (SDOC) — запись", "Нет", "Да**", "Да"],
            ["Экспорт Excel / PPTX / JSON", "Да", "Да", "Да"],
            ["Импорт JSON / CSV / Jira", "Нет", "Частично", "Да"],
            ["Сброс к демо", "Нет", "Нет", "Да"],
            ["Параметры проекта", "Нет", "Нет", "Да"],
            ["Оргструктура / memberships (мутации)", "Нет", "Нет", "Да"],
            ["Пользователи /api/auth/users, аудит GET", "Нет", "Нет", "Да"],
            ["Свой профиль / локальный пароль", "Да", "Да", "Да"],
            ["Доменный пароль (LDAP/Kerberos)", "Нет — в AD", "Нет — в AD", "Нет — в AD"],
        ],
    )
    para(
        doc,
        "* Чтение команды доступно при membership или общей роли. "
        "** Запись документа стрима — при stream-role EDITOR/ADMIN (не только membership команды).",
    )
    h(doc, "Где назначать")
    bullets(
        doc,
        [
            "Локальный режим без сервера: роль в меню пользователя (коды admin/editor в параметрах).",
            "Сервер: логин → bearer. Домен (LDAP/AD и опционально Kerberos/SPNEGO) включается переменными LDAP_* / KERBEROS_*. Группы AD задают глобальную роль VIEWER/EDITOR/ADMIN. Локальный admin остаётся аварийным (AUTH_LOCAL_USERS=admin-only).",
            "Доменная учётка не меняет пароль в приложении. Назначения стрим/команда по-прежнему в org_memberships.",
            "Сервер: назначения стрим/команда — «Роли в стримах и командах» / POST /api/org/memberships.",
            "Должности команды управления стрима: position в membership (лидер, ИТ-лидер, архитектор, ПМ).",
        ],
    )
    return save(doc, f"Матрица_ролей_и_прав_{SFX}.docx")


def build_data():
    doc = new_doc(
        "Импорт и экспорт данных",
        "JSON state команды, Excel, CSV/Jira, стрим-документ и перенос между ПК",
    )
    h(doc, "Где живут данные")
    bullets(
        doc,
        [
            "Команда в браузере: localStorage ключ streamapp:<teamId> (через stKey()).",
            "Оргструктура: streamapp:org; документ стрима: streamapp:stream:<streamId>.",
            "Сервер: PostgreSQL — /api/state с X-Team-Id; стрим — /api/org/streams/{id}/doc.",
            "Резервная копия = JSON экспорт команды и/или pg_dump (см. Runbook).",
        ],
    )
    h(doc, "JSON")
    bullets(
        doc,
        [
            "Экспорт: меню → Данные → «Экспорт в JSON» (текущая команда).",
            "Импорт: администратор → «Импорт из JSON» — заменяет state текущей команды.",
            "Импорт команды в оргструктуру: сценарий org import (JSON export команды).",
            "Перенос на другой ПК: экспорт → импорт под admin в нужном контексте команды.",
        ],
    )
    h(doc, "Excel")
    bullets(
        doc,
        [
            "«Экспорт в Excel» — книга из текущего состояния команды (бэклог с классом обслуживания, лист «Спринт-ревью», риски с классом ROAM; у стрима — лист «Уверенность PI»).",
            "Образец Управление_стримами_и_командами.xlsx — в корне и в Support.",
            "Excel — обменный формат; источник правды — JSON/БД.",
        ],
    )
    h(doc, "CSV / Jira в бэклог")
    para(doc, "«Импорт из CSV / Jira» — CSV с заголовками. Синонимы:")
    table(
        doc,
        ["Поле", "Допустимые заголовки"],
        [
            ["title", "title, summary, задача, название, name, tasks"],
            ["id", "id, key, issue key, issuekey, ключ"],
            ["assignee", "assignee, исполнитель, assigned, owner"],
            ["role", "role, роль"],
            ["type", "type, тип, issue type"],
            ["est", "est, story points, оценка, sp, estimate, points"],
            ["status", "status, статус, state"],
            ["sprint", "sprint, спринт, iteration"],
            ["dep", "dep, depends, зависит, depends on, blocks"],
        ],
    )
    h(doc, "Интеграции")
    bullets(
        doc,
        [
            "POST /api/integrations/jira/sync — статусы (JIRA_* env у api).",
            "POST /api/integrations/jira — создать issue.",
            "POST /api/integrations/atlassian/{product} — jira, jsm, confluence, bitbucket, trello, …",
            "GET /api/integrations/status; Slack — SLACK_WEBHOOK_URL или bot token.",
        ],
    )
    return save(doc, f"Импорт_и_экспорт_данных_{SFX}.docx")


def build_api():
    doc = new_doc(
        "API-справочник",
        "HTTP API Java (/api, /api/org) и Python-аналитика (/analytics) с контекстом команды",
    )
    h(doc, "Авторизация и контекст команды")
    bullets(
        doc,
        [
            "POST /api/auth/login {username,password} → token.",
            "Authorization: Bearer <token> на защищённых методах.",
            "Командный контекст: заголовок X-Team-Id (или ?team=) для /api/state, /api/tasks, /analytics/*.",
            "Доска: WebSocket /ws/board?team=<id>.",
            "Чтение GET — любой вошедший с доступом к команде; запись — EDITOR/ADMIN по effectiveRole.",
            "/api/org мутации — ADMIN; документ стрима — проверка stream-роли.",
        ],
    )
    h(doc, "Состояние команды")
    table(
        doc,
        ["Метод", "Путь", "Назначение"],
        [
            ["GET", "/api/state", "State + version (X-Team-Id)"],
            ["HEAD", "/api/state", "Проба бэкенда"],
            ["PUT", "/api/state", "{state, baseVersion}; 409 при конфликте"],
        ],
    )
    h(doc, "Оргструктура")
    table(
        doc,
        ["Метод", "Путь", "Назначение"],
        [
            ["GET", "/api/org", "Стримы/команды, доступные пользователю"],
            ["POST/PUT/DELETE", "/api/org/streams…", "CRUD стримов (ADMIN)"],
            ["POST/PUT/DELETE", "/api/org/teams…", "CRUD команд (ADMIN)"],
            ["POST", "/api/org/memberships", "Назначения и position"],
            ["GET/PUT", "/api/org/streams/{id}/doc", "Документ стрима (версии)"],
            ["POST", "/api/org/streams/{id}/vote", "Голос зрелости стрима"],
        ],
    )
    h(doc, "Auth и профиль")
    table(
        doc,
        ["Метод", "Путь", "Назначение"],
        [
            ["GET", "/api/auth/providers", "Какие входы включены: local / ldap / kerberos"],
            ["POST", "/api/auth/login", "Пароль; provider=auto|local|ldap"],
            ["GET/POST", "/api/auth/negotiate", "Kerberos/SPNEGO (401 + WWW-Authenticate: Negotiate)"],
            ["POST", "/api/auth/logout", "Выход"],
            ["GET/PUT", "/api/auth/me", "Профиль / привязка к участнику"],
            ["PUT", "/api/auth/me/password", "Смена локального пароля; домен → 400 domain_account"],
            ["GET/POST/PUT/DELETE", "/api/auth/users…", "Пользователи (ADMIN)"],
        ],
    )
    h(doc, "Задачи, аудит, интеграции")
    table(
        doc,
        ["Метод", "Путь", "Назначение"],
        [
            ["CRUD", "/api/tasks[/{id}]", "Ресурсный REST (SPA чаще использует /api/state)"],
            ["POST", "/api/audit/client", "Клиентское событие"],
            ["GET", "/api/audit", "Журнал (ADMIN)"],
            ["GET/POST", "/api/integrations/…", "status, slack, jira, atlassian/{product}"],
        ],
    )
    h(doc, "Конференции")
    table(
        doc,
        ["Метод", "Путь", "Назначение"],
        [
            ["GET", "/api/meetings/token", "JWT LiveKit. Без сессии — только с ?team= или X-Team-Id, роль гостя, публикация включена"],
            ["GET", "/api/meetings/recordings/…", "Запись комнаты; только вошедший пользователь своей команды"],
        ],
    )
    para(
        doc,
        "Комната команды: t-<team>-{daily|grooming|demo|retro} и t-<team>-c… для своей комнаты. "
        "PI: s-<stream>-pi. Поля повестки, плана, пароля, вебинара, чата и опросов лежат в колонке extra (V19). "
        "Комната PI хранится в документе стрима. Медиа LiveKit: 7891/tcp и 7892/udp.",
    )
    h(doc, "Аналитика")
    table(
        doc,
        ["Метод", "Путь", "Назначение"],
        [
            ["GET", "/analytics/health", "Health"],
            ["GET", "/analytics/metrics|rice|burndown|dependencies", "Метрики (Bearer + X-Team-Id)"],
        ],
    )
    return save(doc, f"API_справочник_{SFX}.docx")


def build_training():
    doc = new_doc(
        "Сценарий обучения",
        "Тренинг 60–90 минут: стримы → команды → спринт → wiki; таймкоды видео",
    )
    h(doc, "Цель тренинга")
    para(
        doc,
        "Участники умеют переключать стрим/команду, вести спринт команды, смотреть сводки стрима, "
        "создавать страницы wiki, сделать JSON-бэкап и найти документы в Support.",
    )
    h(doc, "Расписание (90 мин)")
    table(
        doc,
        ["Мин", "Блок", "Содержание"],
        [
            ["0–10", "Контекст", "Стрим→команда; роли; вход (локальный или домен); switcher"],
            ["10–25", "Навигация", "Мой день, дашборд, Ctrl/⌘+K, Support"],
            ["25–40", "Стрим", "Дашборд стрима, Гант стрима, PI, зависимости"],
            ["40–55", "Планирование команды", "Бэклог, RICE/WSJF, цель, иерархический Гант"],
            ["55–70", "Исполнение", "Доска, Kanban (класс обслуживания, WIP, политика колонок), риски и ROAM, «Мой день»"],
            ["70–80", "Wiki и отчёты", "Пространства/страницы, WYSIWYG, Excel/PPTX, JSON"],
            ["80–90", "Практика", "3 задачи + цель + wiki-страница; Q&A"],
        ],
    )
    h(doc, "Шпаргалка ведущего")
    bullets(
        doc,
        [
            "Демо-оргструктура удобна для показа сводок стрима.",
            "Для записи — роль Редактор; сброс только после предупреждения.",
            "Покажите, что две команды не делят один localStorage-ключ.",
        ],
    )
    h(doc, "Шпаргалка по интерфейсу")
    table(
        doc,
        ["Действие", "Где"],
        [
            ["Палитра команд", "Ctrl/⌘+K"],
            ["Стрим / команда", "Switcher в шапке"],
            ["Светлая / тёмная тема", "Кнопка ◐ в шапке (и в «Моём профиле»)"],
            ["Роль / вход", "Меню пользователя; домен — окно входа, «Войти через Windows»"],
            ["Создать задачу", "Шапка «＋»"],
            ["Экспорт/импорт", "Меню → Данные"],
            ["Wiki CRUD", "База знаний → «＋ Пространство» / «＋ Страница» / ✕"],
            ["Документы", "Support"],
            ["Раздел «Конференции»", "Звук, видео, фон, права участников и 32 реакции"],
        ],
    )
    h(doc, "Таймкоды видео-обзора (Обзор_приложения.mp4)")
    tour = parse_tour()
    t = 0
    rows = []
    for step in tour:
        mm, ss = divmod(int(t / 1000), 60)
        rows.append([f"{mm:02d}:{ss:02d}", step["h"]])
        t += step["d"]
    table(doc, ["Время", "Шаг"], rows)
    para(doc, f"Всего шагов: {len(tour)}. Длительность ≈ {sum(s['d'] for s in tour)/1000:.0f} с.")
    return save(doc, f"Сценарий_обучения_{SFX}.docx")


def build_release_notes():
    doc = new_doc(
        "Release Notes",
        "История изменений для пользователей и администраторов (из CHANGELOG приложения)",
    )
    h(doc, "Как читать")
    para(
        doc,
        "Ниже — выпуски из встроенного CHANGELOG. Актуальная версия — голова списка. "
        "Полный текст также в UI (история изменений).",
    )
    for entry in parse_changelog()[:25]:
        h(doc, f"v{entry['v']} · {entry['date']}", level=2)
        bullets(doc, entry["items"] or ["—"])
    return save(doc, f"Release_Notes_{SFX}.docx")


def build_cheatsheet_md():
    tour = parse_tour()
    t = 0
    lines = [
        f"# Шпаргалка — {APP} v{VER}",
        "",
        "## Горячие действия",
        "",
        "| Действие | Где |",
        "|---|---|",
        "| Палитра команд | `Ctrl/⌘+K` |",
        "| Стрим / команда | Switcher в шапке |",
        "| Светлая / тёмная тема | Кнопка ◐ в шапке (и в «Моём профиле») |",
        "| Роль / вход | Меню пользователя; домен — окно входа |",
        "| Быстрое создание | Шапка **＋** |",
        "| JSON / Excel / CSV | Меню → Данные |",
        "| Wiki пространство/страница | База знаний |",
        "| Документы | Support |",
        "| Раздел «Конференции» | Звук, видео, фон, права участников и 32 реакции |",
        "",
        "## Роли",
        "",
        "- **Просмотр** — чтение (+ личные настройки).",
        "- **Редактор** — правка данных команды / wiki; запись стрима при stream-роли.",
        "- **Администратор** — импорт JSON, сброс, параметры, org, пользователи, аудит.",
        "- Доступ к команде = effectiveRole (команда ∪ стрим); без назначений — общая роль.",
        "- Домен (LDAP/Kerberos): группы AD задают глобальную роль; назначения стрим/команда отдельно; пароль домена в приложении не меняется.",
        "",
        "## Таймкоды видео-обзора",
        "",
        "| Время | Шаг |",
        "|---|---|",
    ]
    for step in tour:
        mm, ss = divmod(int(t / 1000), 60)
        lines.append(f"| {mm:02d}:{ss:02d} | {step['h']} |")
        t += step["d"]
    lines.append("")
    path = ROOT / "docs" / "Шпаргалка_клавиш_и_разделов.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", path.relative_to(ROOT), path.stat().st_size, "bytes")
    return path


def main():
    paths = [
        build_quick_start(),
        build_runbook(),
        build_roles(),
        build_data(),
        build_api(),
        build_training(),
        build_release_notes(),
        build_cheatsheet_md(),
    ]
    print("done", len(paths), "artifacts; APP_VERSION", VER)


if __name__ == "__main__":
    main()
