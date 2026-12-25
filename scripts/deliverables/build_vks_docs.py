# -*- coding: utf-8 -*-
"""Комплект документации «Конференции ВКС» (только то, что относится к приложению).

Пишет в корень репозитория файлы *_Конференции_ВКС.docx и docs/Шпаргалка_….md.
Устаревшие файлы *_Управление_стримами* не создаёт — их удаляет sync/ручная чистка.

Usage: python3 scripts/deliverables/build_vks_docs.py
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
from docx.shared import Inches, Pt, RGBColor

ROOT = pathlib.Path(__file__).resolve().parents[2]
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
VER = re.search(r"const APP_VERSION='([^']+)'", HTML).group(1)
APP_DATE = re.search(r"const APP_DATE='([^']+)'", HTML).group(1)
TODAY = date.today().isoformat()
APP = "Конференции ВКС"
SFX = "Конференции_ВКС"
PORT = "8092"
MEDIA = "7893/tcp и 7894/udp; TURN 7895/udp и релей 7896–7903/udp публикует docker-compose.turn.yml"
SHOTS = ROOT / "build" / "shots"
ARCH = ROOT / "build" / "arch"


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


def pic(doc: Document, name: str, width: float = 6.2) -> bool:
    """Вставить снимок из build/shots или build/arch, если файл есть."""
    for base in (SHOTS, ARCH):
        path = base / name
        if path.exists():
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(str(path), width=Inches(width))
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = cap.add_run(path.stem.replace("_", " "))
            _set_run_font(r, 9, False, (90, 107, 130))
            return True
    print("MISSING picture:", name)
    return False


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


def build_quick_start():
    doc = new_doc("Быстрый старт", f"Первый вход в «{APP}»")
    h(doc, "За 5 минут")
    bullets(
        doc,
        [
            f"Откройте http://localhost:{PORT} (после docker compose up --build).",
            "Войдите как admin (пароль из .env → APP_ADMIN_PASSWORD; на Windows задаёт update_windows.ps1). Новый пользователь на окне входа нажимает «Зарегистрироваться»: имя, почта и пароль. Войти можно после подтверждения администратора.",
            "Меню: «ВКС → Конференции», «ВКС → Доска», «Аккаунт → Мой профиль» и «Справка» (FAQ, Support и «Журнал событий»).",
            "В «Конференциях» создайте сохранённую или мгновенную комнату, нажмите «Присоединиться» или «Войти как гость».",
            "В лобби проверьте камеру, уровень микрофона, «Проверить микрофон», фон и аватар — «Войти» открывает комнату.",
        ],
    )
    h(doc, "Первый час")
    bullets(
        doc,
        [
            "Настройки встречи: звук, видео, фон, права участников, реакции.",
            "Гостевая ссылка на карточке комнаты; срок ссылки задаётся в политиках. Повестка только вручную; пароль и вебинар — в политиках.",
            "В комнате: субтитры, связь, рисунок поверх видео, доска встречи, отметки повестки и действия, личные сообщения, проверка связи, звук системы при демонстрации экрана. Запись спрашивает, куда сохранить: на сервер, на этот компьютер или туда и туда.",
            "Ведущий включает «Транскрипция» и «Протокол» в меню «Ещё». После выхода на карточке комнаты вкладки «Транскрипт», «Протокол» и «Запись» — каждую можно открыть и скачать.",
            "Виртуальный фон: сетка в лобби или «Ещё → Настройки → Фон на встрече»; свой фон хранится в браузере.",
            "Аватар: готовый персонаж или свой файл .vrm из VRoid Studio. Камера считывает лицо, в комнату уходит персонаж. Файл остаётся в этом браузере. «Экономия CPU» возвращает обычную камеру.",
            "Профиль: аватар, мои комнаты, настройки встречи, тема, плотность, стартовая страница, пароль.",
        ],
    )
    h(doc, "Windows (Dropbox)")
    bullets(
        doc,
        [
            r'Клон: C:\Users\Андрей\Dropbox\VKS',
            r'Установка/обновление: powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Dropbox\VKS\scripts\update_windows.ps1"',
            "Если забыт пароль admin: тот же скрипт с -ResetAdmin (пересоздаёт том БД).",
        ],
    )
    h(doc, "Чего не делать")
    bullets(
        doc,
        [
            "Не закрывать порты LiveKit " + MEDIA + " — без них медиа не пойдёт.",
            "Не ждать фона без камеры: фон применяется к видеопотоку камеры.",
            "Не удалять том Docker pgdata без нужды — вместе с ним пропадут учётки и комнаты.",
        ],
    )
    return save(doc, f"Быстрый_старт_{SFX}.docx")


def build_user_guide():
    doc = new_doc("Руководство пользователя", f"Разделы и комнаты приложения «{APP}»")
    h(doc, "Назначение")
    para(
        doc,
        f"«{APP}» — видеокомнаты: сохранённые и мгновенные встречи, гостевой вход, аватар и ассистент в чате. "
        f"Адрес http://localhost:{PORT}, медиа LiveKit {MEDIA}, данные браузера под ключом vksapp:.",
    )
    h(doc, "Меню")
    bullets(
        doc,
        [
            "ВКС → Конференции — комнаты, настройки звука/видео/фона/прав/реакций.",
            "ВКС → Доска — бесконечный холст команды: стикеры, шаблоны и схемы.",
            "Аккаунт → Мой профиль — аватар, комнаты, настройки встречи, тема, пароль.",
            "Окно входа — «Зарегистрироваться»: имя, почта и пароль. Заявка ждёт администратора.",
            "Справка → FAQ — частые вопросы о комнатах, входе, встрече и профиле.",
            "Справка → Support — руководства, презентация и остальные документы комплекта.",
            "Справка → Журнал событий — история изменений; полный журнал сервера видит администратор.",
        ],
    )
    h(doc, "Раздел «Конференции»")
    bullets(
        doc,
        [
            "Вкладки: комнаты и настройки.",
            "Сохранённые комнаты и мгновенные (на 4 часа) — без карточек ритуалов планирования.",
            "«Присоединиться», «Войти как гость» и «Гостевая ссылка» (?guest=1). Гость указывает имя один раз — браузер его запоминает. Срок гостевой ссылки можно ограничить в политиках комнаты.",
            "На карточке: расписание, приглашение, файл календаря, история встреч и записи. После встречи блок «Итоги встречи» открывает вкладки «Транскрипт», «Протокол» и «Запись». Кнопка «Записи на сервере» подтягивает файлы, уже сохранённые у команды.",
            "За час до начала приложение напоминает о встрече.",
            "Настройки: звук, видео, фон на встрече, аватар, права участников, реакции (32 шт.).",
        ],
    )
    pic(doc, "conferences.jpg")
    h(doc, "Лобби и комната")
    bullets(
        doc,
        [
            "Лобби открывается компактным окном: слева предпросмотр камеры, уровень микрофона и основные переключатели; справа фон, аватар и устройства. «Проверить связь», E2EE, масштаб и прочие редкие пункты — в «Дополнительно». После «Войти» комната разворачивается на весь экран.",
            "Аватар: готовые персонажи Мира, Кен, Лина и Рен или свой файл .vrm из VRoid Studio. Камера остаётся включённой и считывает лицо, в комнату уходит персонаж. Файл хранится только в этом браузере. Кнопка «Аватар» у камеры открывает ту же вкладку. «Экономия CPU» возвращает обычную камеру.",
            "В комнате: субтитры поверх видео, индикатор связи, оболочка в теме приложения, таймер и повестка с отметками, действия, рисунок поверх видео, доска встречи, личный чат, журнал входа, галерея или спикер, опросы, сессионные залы, транскрипт в панели.",
            "Сверху справа в окне встречи: ◐ (тема) и значки окна — минус сворачивает, два квадрата восстанавливают или разворачивают, крестик закрывает. Подсказка появляется при наведении. Свёрнутое окно остаётся на связи; два квадрата возвращают размер.",
            "В чате строка сообщения занимает всю ширину панели — текст видно целиком.",
            "«Транскрипция» и «Протокол» включает ведущий. Пока они идут, в шапке комнаты видна отметка. Браузеры участников пишут черновик с именами. Если запись сохранена на сервере, локальная модель ВКС заменяет черновик полной расшифровкой и оставляет имена.",
            "На узком экране лобби и сцена подстраиваются под телефон; приложение можно установить как PWA.",
            "Клавиши: M — микрофон, V — камера, H — рука, пробел — сказать (push-to-talk). «Скрыть меня» убирает свою плитку.",
            "Ведущий/соведущий: права участников на них не распространяются; можно впускать из ожидания, вести повестку и выключить всем микрофоны.",
            "Фон: при выборе пластина видна сразу; сегментация MediaPipe уточняет силуэт.",
        ],
    )
    pic(doc, "lobby.jpg")
    pic(doc, "conf_bg.jpg")
    h(doc, "Мой профиль")
    bullets(
        doc,
        [
            "Аватар, тема оформления, плотность интерфейса, стартовая страница.",
            "При серверном входе — смена локального пароля (доменный пароль меняется только в каталоге).",
        ],
    )
    pic(doc, "profile.jpg")
    h(doc, "Доска")
    para(doc, "Раздел «Доска» — бесконечный холст команды. В комнате кнопка «Доска встречи» открывает отдельный холст этой встречи; «К видео» возвращает к плиткам.")
    pic(doc, "board.jpg")
    h(doc, "Справка")
    bullets(
        doc,
        [
            "FAQ — ответы на частые вопросы: комнаты, гость, окно встречи, чат, профиль и роли.",
            "Support — скачивание руководств, презентации и остальных файлов комплекта. Ссылка на FAQ есть в том же разделе.",
            "Журнал событий — история изменений приложения. Полный журнал сервера (вход, изменения, действия) доступен администратору.",
        ],
    )
    pic(doc, "faq.jpg")
    pic(doc, "support.jpg")
    pic(doc, "audit.jpg")
    return save(doc, f"Руководство_пользователя_{SFX}.docx")


def build_short():
    doc = new_doc("Краткое описание", f"Обзор возможностей «{APP}»")
    para(
        doc,
        f"Веб-приложение видеокомнат на стеке Java + PostgreSQL + nginx + LiveKit. "
        f"UI — один SPA. Вход: http://localhost:{PORT}.",
    )
    h(doc, "Возможности")
    bullets(
        doc,
        [
            "Сохранённые и мгновенные комнаты; гостевой вход и ссылка.",
            "Расписание, приглашение, история встреч, вкладки транскрипта, протокола и записи.",
            "Транскрипт в панели встречи; после выхода — вкладки транскрипта, протокола и записи на карточке.",
            "Доска команды в меню и отдельная доска встречи в комнате.",
            "Галерея, спикер, таймер, повестка на сцене, очередь рук, чат, реакции, экран, запись.",
            "Фон (встроенный и свой), шумоподавление, права участников.",
            "Профиль пользователя и роли VIEWER / EDITOR / ADMIN.",
            "Регистрация с окна входа: заявка по имени, почте и паролю, вход после подтверждения администратора.",
            "Справка: FAQ, Support и «Журнал событий» — история изменений и полный журнал для администратора.",
        ],
    )
    pic(doc, "conferences.jpg", 5.8)
    return save(doc, f"Описание_{SFX}.docx")


def build_illustrated():
    """Иллюстрированное описание: текст + скриншоты экранов ВКС."""
    doc = new_doc("Иллюстрированное описание", f"Скриншоты и сценарии «{APP}»")
    para(
        doc,
        f"Ключевые экраны «{APP}» v{VER}: вход, список комнат, лобби, фон, права участников, профиль и схемы стека.",
    )
    h(doc, "Вход")
    para(doc, "Окно входа на сервер: локальный admin или домен (LDAP / Windows). Кнопка «Зарегистрироваться» открывает заявку: имя, почта и пароль. «Продолжить офлайн» есть только при открытии с localhost.")
    pic(doc, "login.jpg")
    para(doc, "Форма регистрации. После отправки заявка ждёт администратора; гостевой вход в комнату учётной записи не требует.")
    pic(doc, "register.jpg")
    h(doc, "Конференции")
    para(doc, "Сохранённые и мгновенные комнаты; расписание, приглашение, история и вкладки итогов: транскрипт, протокол и запись; кнопки гостя и гостевой ссылки.")
    pic(doc, "conferences.jpg")
    h(doc, "Лобби")
    para(doc, "Перед входом в комнату: предпросмотр, устройства и сетка фонов; для гостя — поле имени.")
    pic(doc, "lobby.jpg")
    h(doc, "Комната")
    para(doc, "Оболочка встречи в теме приложения, таймер и текущий пункт повестки на сцене, очередь рук, скрытие своего видео, транскрипт в панели и доска встречи.")
    pic(doc, "room.jpg")
    h(doc, "Фон на встрече")
    para(doc, "Встроенные пластины и загрузка своего снимка; пластина видна сразу при выборе.")
    pic(doc, "conf_bg.jpg")
    h(doc, "Права участников")
    para(doc, "Микрофон, камера, экран, чат, рука и реакции — одни права на комнаты команды.")
    pic(doc, "conf_rights.jpg")
    h(doc, "Мой профиль")
    para(doc, "Аватар, мои комнаты, настройки встречи, тема, плотность, стартовая страница и пароль.")
    pic(doc, "profile.jpg")
    h(doc, "Доска")
    para(doc, "Холст команды в меню. Из комнаты открывается доска этой встречи.")
    pic(doc, "board.jpg")
    h(doc, "Справка")
    para(doc, "FAQ отвечает на частые вопросы. Support отдаёт руководства, презентацию и остальные документы комплекта. Журнал событий показывает историю изменений; полный журнал сервера видит администратор.")
    pic(doc, "faq.jpg")
    pic(doc, "support.jpg")
    pic(doc, "audit.jpg")
    h(doc, "Архитектура")
    para(doc, "Общая схема стека и микросервисы docker-compose (подробнее — Архитектура_приложения.docx).")
    pic(doc, "architecture.jpg")
    pic(doc, "micro.jpg")
    pic(doc, "db.jpg")
    return save(doc, f"Иллюстрированное_описание_{SFX}.docx")


def build_deploy():
    doc = new_doc("Инструкция по развёртыванию", f"Docker Compose для «{APP}»")
    h(doc, "Требования")
    bullets(doc, ["Docker + Docker Compose", "Открыты порты " + PORT + " (HTTP) и " + MEDIA])
    h(doc, "Запуск")
    bullets(
        doc,
        [
            "Скопируйте .env.example → .env; задайте APP_ADMIN_PASSWORD и при необходимости DB_PASSWORD.",
            "make up   # или docker compose up -d --build",
            f"Откройте http://localhost:{PORT} и войдите как admin.",
            "Windows: scripts/update_windows.ps1 из клона Dropbox\\VKS.",
        ],
    )
    h(doc, "Сервисы")
    table(
        doc,
        ["Сервис", "Роль"],
        [
            ["web", f"nginx + SPA, порт {PORT}"],
            ["api", "Spring Boot REST, LiveKit-токены"],
            ["db", "PostgreSQL, БД vks"],
            ["livekit", "Сигналинг /rtc, медиа " + MEDIA],
        ],
    )
    h(doc, "Проверка")
    bullets(
        doc,
        [
            f"В сайдбаре версия = {VER}.",
            "GET /api/health через тот же хост.",
            "Создать комнату → присоединиться → камера/микрофон.",
        ],
    )
    return save(doc, f"Инструкция_по_развёртыванию_{SFX}.docx")


def build_runbook():
    doc = new_doc("Runbook эксплуатации", f"Обновление и типовые сбои «{APP}»")
    h(doc, "Обновление")
    bullets(
        doc,
        [
            "git pull / sync_dropbox_clone.ps1",
            "docker compose up -d --build",
            "Проверить APP_VERSION и вход admin.",
        ],
    )
    h(doc, "Бэкап")
    bullets(
        doc,
        [
            "Том Docker pgdata — не удалять без нужды (down -v стирает БД).",
            "pg_dump из сервиса db при необходимости.",
            "Личные фоны и meetPrefs — в localStorage браузера (vksapp:).",
        ],
    )
    h(doc, "Типовые поломки")
    table(
        doc,
        ["Симптом", "Что проверить"],
        [
            ["Старая версия UI", "Пересборка web, Ctrl+F5"],
            ["Неверный логин admin", "APP_ADMIN_PASSWORD; -ResetAdmin"],
            ["Нет видео/звука", "Порты LiveKit " + MEDIA + "; разрешения браузера"],
            ["Фон не виден", "Камера включена; после обновления — soft-mask + MIME .mjs/.wasm"],
            ["Dropbox лочит .env", "update_windows.ps1 пишет через %TEMP% с повторами"],
        ],
    )
    return save(doc, f"Runbook_эксплуатации_{SFX}.docx")


def build_roles():
    doc = new_doc("Матрица ролей и прав", f"Роли в «{APP}»")
    para(
        doc,
        "UI: viewer / editor / admin. На сервере: VIEWER / EDITOR / ADMIN. "
        "Права участников комнаты (микрофон, камера, экран, чат, рука, реакции) настраиваются отдельно "
        "и не ограничивают ведущего и соведущего.",
    )
    table(
        doc,
        ["Действие", "Просмотр", "Редактор", "Администратор"],
        [
            ["Вход в комнаты / личные настройки встречи", "Да", "Да", "Да"],
            ["Создание и правка комнат", "Нет", "Да", "Да"],
            ["Права участников / политика комнаты", "Нет", "Да", "Да"],
            ["Пользователи, заявки на регистрацию и аудит", "Нет", "Нет", "Да"],
            ["Свой профиль / локальный пароль", "Да", "Да", "Да"],
        ],
    )
    return save(doc, f"Матрица_ролей_и_прав_{SFX}.docx")


def build_api():
    doc = new_doc("API-справочник", f"Основные эндпоинты «{APP}»")
    h(doc, "Авторизация")
    bullets(
        doc,
        [
            "POST /api/auth/login — локальный вход (логин или почта)",
            "POST /api/auth/register — заявка: имя, почта, пароль; учётка неактивна до подтверждения",
            "GET /api/auth/me, PUT /api/auth/me, PUT /api/auth/me/password",
            "Домен: LDAP / Kerberos (см. .env.example)",
        ],
    )
    h(doc, "Встречи")
    bullets(
        doc,
        [
            "GET /api/meetings/token?ritual=…|room=… — JWT LiveKit (host=1 для ведущего)",
            "Записи: каталог MEETINGS_RECORDINGS_DIR у api. Рядом лежат файлы транскрипта и протокола.",
            "GET/POST /api/meetings/notes — транскрипт и протокол встречи; GET /api/meetings/notes/{name}",
            "POST /api/meetings/transcribe — черновик браузера, затем локальная модель по записи на сервере",
        ],
    )
    h(doc, "Состояние и команды")
    bullets(
        doc,
        [
            "GET/PUT /api/state с заголовком X-Team-Id (контекст команды); доска команды — board, доски встреч — roomBoards",
            "WebSocket /ws/board?team=…&board=… — совместная доска; пустой board — холст команды, иначе доска встречи",
            "GET/POST /api/org/… — команды и роли (изоляция данных комнат)",
        ],
    )
    para(doc, "Сигналинг LiveKit проксируется nginx как /rtc; медиа — порты " + MEDIA + ".")
    return save(doc, f"API_справочник_{SFX}.docx")


def build_training():
    doc = new_doc("Сценарий обучения", f"Тренинг 45–60 мин по «{APP}»")
    table(
        doc,
        ["Минуты", "Тема"],
        [
            ["0–5", "Назначение и адрес http://localhost:" + PORT],
            ["5–15", "Вход, профиль, тема и стартовая страница"],
            ["15–30", "Комнаты: создать, расписание, приглашение, повестка, присоединиться"],
            ["30–45", "Лобби: устройства, фон; комната: чат, транскрипция, протокол, доска встречи, запись"],
            ["45–55", "Права участников и роль ведущего"],
            ["55–60", "Справка: FAQ, документы Support и журнал событий"],
        ],
    )
    return save(doc, f"Сценарий_обучения_{SFX}.docx")


def build_release_notes():
    doc = new_doc("Release Notes", f"История изменений «{APP}»")
    # Только линейка продукта «Конференции ВКС» (1.x), без наследия планирования.
    entries = [e for e in parse_changelog() if e["v"].startswith("1.")][:20]
    for entry in entries:
        h(doc, f"v{entry['v']} · {entry['date']}", level=2)
        bullets(doc, entry["items"])
    return save(doc, f"Release_Notes_{SFX}.docx")


def build_cheat_sheet():
    path = ROOT / "docs" / "Шпаргалка_клавиш_и_разделов.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = f"""# Шпаргалка — {APP} v{VER}

## Горячие действия

| Действие | Где |
|---|---|
| Палитра команд | `Ctrl/⌘+K` |
| Светлая / тёмная тема | Кнопка ◐ в шапке и в окне встречи; лобби и комната следуют той же теме |
| Плотность / стартовая страница | Меню пользователя → Эргономика (и «Мой профиль») |
| Роль / вход | Меню пользователя; домен — окно входа |
| Регистрация | Окно входа → «Зарегистрироваться»: имя, почта, пароль; вход после подтверждения администратора |
| Раздел «Конференции» | Комнаты; расписание, приглашение, история, вкладки транскрипта, протокола и записи |
| Раздел «Доска» | Холст команды; в комнате — «Доска встречи» |
| В комнате: микрофон / камера / рука | `M` / `V` / `H` |
| В комнате: сказать | Удерживать `Пробел` (push-to-talk) |
| В комнате: субтитры / крупный текст / рисунок / доска встречи | Кнопки в «Ещё» |
| В комнате: транскрипция и протокол | «Ещё» → «Транскрипция» и «Протокол»; файлы — вкладки на карточке комнаты |
| В комнате: запись | «Ещё» → «Запись»; сервер, этот компьютер или оба места |
| В комнате: личное сообщение | Чат → выбрать участника |
| В комнате: свернуть / восстановить / закрыть окно | Значки сверху справа: минус, два квадрата, крестик |
| В комнате: написать в чат | Строка сообщения на всю ширину панели |
| Лобби: проверить связь | «Дополнительно» → «Проверить связь» |
| Аватар вместо камеры | Лобби или кнопка «Аватар» у камеры; свой файл .vrm остаётся в браузере |
| Справка: FAQ | Меню «Справка → FAQ» |
| Документы | Меню «Справка → Support» |
| Журнал событий | Меню «Справка → Журнал событий» |

## Меню

- **ВКС** — Конференции, Доска
- **Аккаунт** — Мой профиль
- **Справка** — FAQ, Support, Журнал событий

## Вход (локальный Docker)

- Пользователь: `admin`
- Пароль: `.env` → `APP_ADMIN_PASSWORD` (`update_windows.ps1` печатает локальный пароль)
- Сброс пароля на старой БД: `update_windows.ps1 -ResetAdmin`

## Роли

- **Просмотр** — чтение и личные настройки встречи
- **Редактор** — комнаты и настройки встречи
- **Администратор** — пользователи, подтверждение заявок и полный доступ
"""
    path.write_text(text, encoding="utf-8")
    print("wrote", path.relative_to(ROOT), path.stat().st_size, "bytes")
    return path


def build_admin():
    doc = new_doc("Руководство администратора", f"Развёртывание и доступ «{APP}»")
    h(doc, "Учётки")
    bullets(
        doc,
        [
            "Первый admin создаётся с APP_ADMIN_PASSWORD при старте api.",
            "AUTH_SEED_DEFAULTS=true — только для одноразового демо.",
            "Доменный вход: LDAP_* / KERBEROS_* в .env; группы задают глобальную роль.",
            "Регистрация: POST /api/auth/register создаёт неактивную учётку. В «Пользователи и роли» заявка отмечена, администратор выбирает роль и нажимает «Подтвердить».",
        ],
    )
    h(doc, "Порты и данные")
    bullets(
        doc,
        [
            f"UI :{PORT}, LiveKit {MEDIA}, БД vks, ключ браузера vksapp:.",
            "Том Docker pgdata хранит учётки и комнаты — не удалять без бэкапа.",
            "Ключи LiveKit: LIVEKIT_API_KEY / LIVEKIT_API_SECRET в .env и livekit.yaml.",
            "Записи, транскрипт и протокол лежат в MEETINGS_RECORDINGS_DIR. Полную расшифровку строит analytics (faster-whisper, кэш в томе whisper).",
        ],
    )
    return save(doc, f"Руководство_администратора_{SFX}.docx")


def main():
    paths = [
        build_quick_start(),
        build_user_guide(),
        build_short(),
        build_illustrated(),
        build_deploy(),
        build_runbook(),
        build_roles(),
        build_api(),
        build_training(),
        build_release_notes(),
        build_cheat_sheet(),
        build_admin(),
    ]
    print("done", len(paths), "artifacts; APP_VERSION", VER)
    print("architecture: run scripts/deliverables/build_architecture_doc.py separately")


if __name__ == "__main__":
    main()
