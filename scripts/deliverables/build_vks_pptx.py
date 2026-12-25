# -*- coding: utf-8 -*-
"""Презентация «Конференции ВКС» в том же оформлении, что у «Управления стримами» / «Планирования».

Берёт шаблон слайдов из Презентация_приложения.pptx «Управления стримами»
(титул, концепция, слайд со скриншотом, итог), заполняет текстом и снимками
build/shots/*.jpg и build/arch/*.jpg, удаляет лишние слайды.

Перед запуском:
  python3 scripts/deliverables/capture_vks_shots.py
  python3 scripts/deliverables/build_architecture_doc.py   # даёт build/arch/*.jpg

Usage: python3 scripts/deliverables/build_vks_pptx.py
Deps: python-pptx
"""
from __future__ import annotations

import copy
import pathlib
import re
import shutil

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

ROOT = pathlib.Path(__file__).resolve().parents[2]
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
VER = re.search(r"const APP_VERSION='([^']+)'", HTML).group(1)
DECK = ROOT / "Презентация_приложения.pptx"
_STREAMS_CANDIDATES = [
    ROOT.parent / "Upravlenie-streamami" / "Презентация_приложения.pptx",
    pathlib.Path("/agent/repos/Upravlenie-streamami/Презентация_приложения.pptx"),
]
STREAMS_DECK = next((p for p in _STREAMS_CANDIDATES if p.exists()), _STREAMS_CANDIDATES[0])
SH = ROOT / "build" / "shots"
ARCH = ROOT / "build" / "arch"

TITLE = (
    "Конференции ВКС",
    "Видеокомнаты: свои встречи, гостевой вход, аватар и ассистент в чате. "
    "http://localhost:8092 · LiveKit 7893/tcp, 7894/udp, TURN 7895/udp · база vks.",
)
CONCEPT = (
    "🎥",
    "Комнаты, лобби и встреча в одном месте",
    [
        "Меню: «ВКС → Конференции», «ВКС → Доска», «Аккаунт → Мой профиль», «Администрирование → Заявки на регистрацию», «Пользователи» и «Справка».",
        "Сохранённые и мгновенные комнаты; гость по кнопке или ссылке; "
        "в комнате — галерея или спикер, чат с AI, реакции, экран и запись.",
    ],
    "Стек: nginx · Java · LiveKit · PostgreSQL. Данные браузера — ключ vksapp:.",
)
FEATURES = [
    (
        "🎥",
        "Раздел «Конференции»",
        "Комнаты команды и настройки встречи.",
        "conferences.jpg",
        [
            "•  Сверху вход по ссылке или коду. Сохранённые и мгновенные комнаты; список — только свои.",
            "•  На карточке «Присоединиться» и «Пригласить». Гость и гостевая ссылка — в «Управление комнатой».",
            "•  Ближайшие встречи и история — отдельные списки. Напоминание за час.",
            "•  Вкладки настроек: звук, видео, встреча, фон, аватар, тема, права, реакции, приложение.",
            "•  Установка на компьютер и телефон: Chrome/Edge или «На экран „Домой“».",
            "•  Микрофон, динамик и тест динамика — без входа в комнату.",
            "•  Звук входа и выхода, скрытие своего видео и участников без камеры.",
            "•  Вид галерея или спикер, субтитры при входе, место записи по умолчанию.",
            "•  Повестка только вручную; пароль и вебинар — в политиках.",
            "•  Расписание, приглашение, история и записи.",
            "•  После выхода вкладки: транскрипт, протокол и запись.",
            "•  Расшифровка — GigaAM v3 на сервере; протокол — по этой расшифровке.",
        ],
    ),
    (
        "🎛",
        "Управление встречей",
        "Таймер, повестка, очередь рук и клавиши.",
        "room.jpg",
        [
            "•  На сцене — время встречи и текущий пункт повестки.",
            "•  Очередь рук с номерами; «Скрыть меня» убирает свою плитку.",
            "•  Клавиши M / V / H; пробел — сказать. Памятка клавиш видна над плитками.",
            "•  Ведущий видит полосу: выключить всем микрофоны, комната ожидания, сессии.",
            "•  Субтитры, связь, транскрипция GigaAM, протокол, доска встречи и личный чат.",
            "•  Запись: на сервер, на этот компьютер или туда и туда.",
            "•  Сверху окна: ◐ тема и значки минус, два квадрата, крестик.",
            "•  Строка чата на всю ширину панели.",
            "•  Таймер работает в любой комнате; блокеры планирования убраны.",
        ],
    ),
    (
        "🚪",
        "Лобби перед входом",
        "Камера, микрофон, фон, аватар и устройства.",
        "lobby.jpg",
        [
            "•  Компактное окно: камера слева, фон и устройства справа.",
            "•  Микрофон и камера при входе, зеркало, шумоподавление.",
            "•  Уровень микрофона и «Проверить микрофон»; тест динамика.",
            "•  Редкие пункты — в «Дополнительно»: связь, E2EE, масштаб.",
            "•  Гость указывает имя один раз. «Войти» открывает комнату на весь экран.",
            "•  Лобби следует светлой или тёмной теме приложения.",
            "•  Аватар: готовый персонаж или свой .vrm. Камера читает лицо, в комнату уходит персонаж.",
        ],
    ),
    (
        "🖼",
        "Фон на встрече",
        "Встроенные пластины и свой снимок.",
        "conf_bg.jpg",
        [
            "•  Кухня, кафе, офисы, переговорные, растения, город и узоры.",
            "•  «+» загружает свой снимок — только в этом браузере.",
            "•  То же меню в лобби и в комнате (Ещё → Настройки).",
            "•  Панели «Ещё» и реакций открываются над кнопками комнаты, по одной.",
            "•  До готовности маски MediaPipe — мягкий силуэт, пластина не пропадает.",
        ],
    ),
    (
        "🧩",
        "Доска",
        "Холст команды и отдельная доска встречи.",
        "board.jpg",
        [
            "•  Меню «Доска»: стикеры, шаблоны, схемы, совместная работа. Кнопки «Данные» нет.",
            "•  В комнате «Ещё → Доска встречи» открывает холст этой встречи.",
            "•  «К видео» возвращает к плиткам, доска встречи сохраняется отдельно.",
            "•  Участники комнаты видят правки друг друга.",
        ],
    ),
    (
        "👤",
        "Мой профиль",
        "Аватар, комнаты и настройки встречи.",
        "profile.jpg",
        [
            "•  Аватар (фото или цвет) на плитке в комнате без камеры.",
            "•  Мои комнаты, гостевой вход и ссылка; дефолты мик/камера.",
            "•  Тема, плотность, стартовая страница и смена пароля.",
            "•  Блоки планирования (задачи/время/стримы) убраны.",
        ],
    ),
    (
        "📝",
        "Заявки на регистрацию",
        "Администратор подтверждает вход с окна регистрации.",
        "regs.jpg",
        [
            "•  Раздел виден только администратору: меню «Администрирование».",
            "•  В списке имя, почта и логин заявки.",
            "•  Роль и «Подтвердить» открывают вход; «Отклонить» удаляет заявку.",
            "•  После подтверждения учётка появляется в разделе «Пользователи».",
        ],
    ),
    (
        "👥",
        "Пользователи",
        "Администратор меняет права уже зарегистрированной учётки.",
        "users.jpg",
        [
            "•  Раздел виден только администратору: меню «Администрирование».",
            "•  В списке имя, логин, почта и текущая общая роль.",
            "•  Роль Просмотр, Редактор или Администратор меняется сразу.",
            "•  Можно отключить вход, задать пароль или удалить учётку.",
        ],
    ),
    (
        "❓",
        "Справка",
        "FAQ, документы Support и журнал событий.",
        "faq.jpg",
        [
            "•  Меню «Справка»: FAQ, Support и «Журнал событий».",
            "•  FAQ — частые вопросы о комнатах, госте, встрече и профиле.",
            "•  Support — руководства, презентация и остальные файлы комплекта. Развёртывание, runbook, матрица ролей и API — только администратору.",
            "•  Журнал событий — история изменений; полный журнал сервера видит администратор.",
            "•  Окно входа: «Зарегистрироваться» — имя, почта и пароль; вход после подтверждения администратора.",
            "•  Администратор: меню «Администрирование → Заявки на регистрацию», роль и «Подтвердить».",
            "•  Позже роль меняется в «Администрирование → Пользователи».",
        ],
    ),
    (
        "🏗",
        "Архитектура стека",
        "nginx · Java · LiveKit · PostgreSQL · :8092.",
        "architecture.jpg",
        [
            "•  Публичный HTTP :8092; сигналинг LiveKit через /rtc.",
            "•  Медиа 7893/tcp и 7894/udp, TURN 7895/udp.",
            "•  БД vks, схема на команду, токены комнат в api.",
            "•  Диаграммы — в «Архитектура_приложения.docx».",
        ],
    ),
    (
        "🚀",
        "Развёртывание",
        "Docker Compose и Windows Dropbox-клон.",
        "login.jpg",
        [
            "•  make up → http://localhost:8092, вход admin. Регистрация — заявка, вход после подтверждения.",
            "•  APP_ADMIN_PASSWORD в .env; -ResetAdmin при утере пароля.",
            "•  Windows: Dropbox\\VKS\\scripts\\update_windows.ps1.",
            "•  Документы и презентация — в «Справка → Support».",
        ],
    ),
]
SUMMARY = (
    "Конференции ВКС — свои комнаты, гость, аватар и ассистент в чате.",
    [
        "•  Меню: Конференции, Доска, Мой профиль и Справка",
        "•  Гостевой вход, лобби, фон, права и 32 реакции",
        "•  LiveKit 7893/7894 и TURN 7895, UI :8092, БД vks",
        "•  FAQ, документы и журнал событий в разделе «Справка»",
    ],
    "github.com/neoandrey1985/VKS",
)


def slide_by_rid(prs, idx):
    sld_id = list(prs.slides._sldIdLst)[idx]
    rid = sld_id.get(qn("r:id"))
    return prs.part.related_slide(rid)


def texts(slide):
    return [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]


def title_of(slide):
    t = texts(slide)
    if len(t) > 1 and len(t[0].text_frame.text.strip()) <= 4:
        return t[1].text_frame.text.strip()
    return t[0].text_frame.text.strip() if t else ""


def set_text(shape, text):
    tb = shape.text_frame._txBody
    ps = tb.findall(qn("a:p"))
    for p in ps[1:]:
        tb.remove(p)
    runs = ps[0].findall(qn("a:r"))
    for r in runs[1:]:
        ps[0].remove(r)
    runs[0].find(qn("a:t")).text = text


def set_paras(shape, lines):
    tb = shape.text_frame._txBody
    ps = tb.findall(qn("a:p"))
    tpl = copy.deepcopy(ps[0])
    for p in ps:
        tb.remove(p)
    for ln in lines:
        p = copy.deepcopy(tpl)
        runs = p.findall(qn("a:r"))
        for r in runs[1:]:
            p.remove(r)
        runs[0].find(qn("a:t")).text = ln
        tb.append(p)


def feature_parts(slide):
    t = texts(slide)
    icon = next(sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and sh.has_text_frame)
    body = next(sh for sh in t if sh.text_frame.text.strip().startswith("•"))
    rest = [sh for sh in t if sh._element is not icon._element and sh._element is not body._element]
    pic = next(sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE)
    return icon, rest[0], rest[1], body, pic


def put_picture(slide, pic, path: pathlib.Path):
    if not path.exists():
        print("MISSING shot:", path.name)
        return
    box = pic.left, pic.top, pic.width, pic.height
    pic._element.getparent().remove(pic._element)
    slide.shapes.add_picture(str(path), *box)


def shot_path(name: str) -> pathlib.Path:
    if name == "architecture.jpg":
        p = ARCH / "architecture.jpg"
        if p.exists():
            return p
    return SH / name


def clone_slide(prs, src):
    new = prs.slides.add_slide(src.slide_layout)
    for sh in list(new.shapes):
        sh._element.getparent().remove(sh._element)
    bg = src._element.cSld.find(qn("p:bg"))
    if bg is not None:
        new._element.cSld.insert(0, copy.deepcopy(bg))
    pic = None
    for sh in src.shapes:
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            pic = sh
            continue
        new.shapes._spTree.append(copy.deepcopy(sh._element))
    return new, pic


def delete_slide(prs, index: int):
    sld_id_lst = prs.slides._sldIdLst
    sld_id = list(sld_id_lst)[index]
    rid = sld_id.get(qn("r:id"))
    sld_id_lst.remove(sld_id)
    try:
        prs.part.drop_rel(rid)
    except Exception:
        pass


def find_title_index(prs, title: str):
    for i in range(len(list(prs.slides._sldIdLst))):
        if title_of(slide_by_rid(prs, i)) == title:
            return i
    return None


def main():
    if not STREAMS_DECK.exists():
        raise SystemExit("template missing: " + str(STREAMS_DECK))
    shutil.copyfile(STREAMS_DECK, DECK)
    prs = Presentation(str(DECK))
    n = len(list(prs.slides._sldIdLst))
    print("template slides:", n)

    # templates
    title_slide = slide_by_rid(prs, 0)
    concept_slide = slide_by_rid(prs, 1)
    # «Дашборд» — эталон слайда со скриншотом
    feat_i = find_title_index(prs, "Дашборд")
    if feat_i is None:
        feat_i = 20
    feature_src = slide_by_rid(prs, feat_i)
    closing_i = n - 1
    closing_slide = slide_by_rid(prs, closing_i)

    # fill title
    t1 = texts(title_slide)
    set_text(t1[0], TITLE[0])
    set_text(t1[1], TITLE[1])
    # version line if present
    for sh in t1:
        raw = sh.text_frame.text
        if raw.strip().startswith("v2.") or "Обзор приложения" in raw or "PRO" in raw:
            set_text(sh, f"v{VER} · Обзор приложения")
    pics = [sh for sh in title_slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
    if pics:
        put_picture(title_slide, pics[0], shot_path("conferences.jpg"))

    # fill concept
    ct = texts(concept_slide)
    set_text(ct[0], CONCEPT[0])
    set_text(ct[1], CONCEPT[1])
    set_paras(ct[2], CONCEPT[2])
    if len(ct) > 3:
        set_text(ct[3], CONCEPT[3])

    # build feature slides at end (before we delete middle), then reorder
    keep_rids = set()
    # collect rIds of title, concept, closing for later
    ids = list(prs.slides._sldIdLst)
    keep_elements = [ids[0], ids[1], ids[closing_i]]

    feature_elements = []
    for ic, title, sub, shot, bullets in FEATURES:
        existing_i = find_title_index(prs, title)
        if existing_i is not None:
            s = slide_by_rid(prs, existing_i)
            icon, tsh, ssh, bsh, psh = feature_parts(s)
            set_text(icon, ic)
            set_text(tsh, title)
            set_text(ssh, sub)
            set_paras(bsh, bullets)
            put_picture(s, psh, shot_path(shot))
            feature_elements.append(list(prs.slides._sldIdLst)[existing_i])
        else:
            s, src_pic = clone_slide(prs, feature_src)
            path = shot_path(shot)
            if src_pic is not None and path.exists():
                s.shapes.add_picture(str(path), src_pic.left, src_pic.top, src_pic.width, src_pic.height)
            elif src_pic is not None:
                # placeholder so feature_parts finds a picture; replaced below if shot appears later
                s.shapes.add_picture(str(shot_path("conferences.jpg")), src_pic.left, src_pic.top, src_pic.width, src_pic.height)
            icon, tsh, ssh, bsh, psh = feature_parts(s)
            set_text(icon, ic)
            set_text(tsh, title)
            set_text(ssh, sub)
            set_paras(bsh, bullets)
            put_picture(s, psh, path)
            feature_elements.append(list(prs.slides._sldIdLst)[-1])
        print("slide:", title)

    # closing
    lt = texts(closing_slide)
    # first is «Итог»
    if lt and lt[0].text_frame.text.strip() != "Итог":
        set_text(lt[0], "Итог")
    body_shape = next(sh for sh in lt if sh.text_frame.text.strip().startswith("•"))
    summary_shape = next(
        sh
        for sh in lt
        if sh._element is not body_shape._element
        and sh.text_frame.text.strip() != "Итог"
        and "github.com" not in sh.text_frame.text
    )
    set_text(summary_shape, SUMMARY[0])
    set_paras(body_shape, SUMMARY[1])
    link = next((sh for sh in lt if "github.com" in sh.text_frame.text), None)
    if link is not None:
        set_text(link, SUMMARY[2])
    pics = [sh for sh in closing_slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
    if pics:
        put_picture(closing_slide, pics[0], shot_path("conferences.jpg"))

    # Rebuild sldIdLst order: title, concept, features..., closing; drop the rest
    lst = prs.slides._sldIdLst
    wanted = [keep_elements[0], keep_elements[1]] + feature_elements + [keep_elements[2]]
    # remove duplicates while preserving order
    seen = set()
    ordered = []
    for el in wanted:
        key = el.get(qn("r:id"))
        if key in seen:
            continue
        seen.add(key)
        ordered.append(el)

    # detach all, re-append wanted, drop others' relationships best-effort
    all_els = list(lst)
    for el in all_els:
        lst.remove(el)
    for el in ordered:
        lst.append(el)
    drop = [el for el in all_els if el not in ordered]
    for el in drop:
        rid = el.get(qn("r:id"))
        try:
            prs.part.drop_rel(rid)
        except Exception:
            pass

    prs.save(str(DECK))
    final_n = len(list(prs.slides._sldIdLst))
    print("wrote", DECK.name, DECK.stat().st_size, "bytes; slides", final_n, "; v" + VER)
    for i in range(final_n):
        print(i + 1, title_of(slide_by_rid(prs, i)))


if __name__ == "__main__":
    main()
