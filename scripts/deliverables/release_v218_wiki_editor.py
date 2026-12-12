# -*- coding: utf-8 -*-
"""v2.18.0: База знаний — Confluence-лента WYSIWYG (стиль/списки/вставка/таблица),
live-виджеты в правке, исходник Markdown. Обновляет тексты документов/презентации и версию.
Снимок: capture_shots.py --only wiki → build/shots/wiki.jpg.
Идемпотентно. Запуск: python scripts/deliverables/release_v218_wiki_editor.py"""
import copy, glob, os, pathlib, re, docx
from docx.shared import Inches
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

os.chdir(pathlib.Path(__file__).resolve().parents[2])
SH = pathlib.Path("build/shots")
P = "Управление_стримами_и_командами"
# bump from last published docs set (2.15.0) through interim editor releases
OLD_VERS = ("2.17.0", "2.16.0", "2.15.0")
NEWV = "2.18.0"
OLDDATES = ("07.12.2026", "27.11.2026")
NEWDATE = "07.12.2026"

REPL = [
    ("Раздел «База знаний» — вики команды: пространства, дерево страниц, Markdown, версии, связи с бэклогом и live-блоки метрик. Данные хранятся в схеме текущей команды (как бэклог и доски).",
     "Раздел «База знаний» — вики команды: пространства, дерево страниц, WYSIWYG-редактор с Confluence-лентой, версии, связи с бэклогом и live-блоки метрик. Данные хранятся в схеме текущей команды (как бэклог и доски)."),
    ("У каждой команды своя вики: пространства → дерево страниц → Markdown с версиями, связями на бэклог и live-блоками метрик (лёгкий аналог Confluence, без полного клона).",
     "У каждой команды своя вики: пространства → дерево страниц → WYSIWYG с Confluence-лентой; хранение Markdown с версиями, связями на бэклог и live-блоками (лёгкий аналог Confluence)."),
    ("Пространства (spaces) с видимостью team / editors / admin; страницы образуют дерево через parentId.",
     "Пространства (spaces) с видимостью team / editors / admin; страницы образуют дерево через parentId."),
    ("Черновик / опубликовано / архив; история версий (до 20 снимков) с восстановлением.",
     "Черновик / опубликовано / архив; история версий (до 20 снимков) с восстановлением."),
    ("Связи [[task:T-01]], decision / release / sprint ведут в соответствующие разделы приложения.",
     "Связи [[task:T-01]], decision / release / sprint ведут в соответствующие разделы; в правке вставляются с ленты «Связь»."),
    ("Live-блоки wiki-live: sprint-kpis, risks-open, portfolio-rag, release-scope, task-table; «Snapshot live» фиксирует текст для аудита.",
     "Live-блоки wiki-live в режиме правки — виджеты с превью метрик; «Snapshot live» фиксирует текст для аудита."),
    ("В меню командного уровня хаб «Знания» открывает wiki; пустая команда стартует без демо-страниц.",
     "Лента редактора (одна строка, как в Confluence): стиль текста, формат, списки, цвет, вставка (чекбокс, изображение, @, emoji, колонки, live-блоки), таблица с выбором строк×столбцов, undo/redo, исходник Markdown, закрепление панели."),
]

# Extra bullets if old short list still present without editor line
EXTRA_UG = [
    "Режим правки — WYSIWYG (contenteditable); кнопка «+ → Исходник» открывает Markdown; сохранение снова пишет Markdown в body.",
    "Таблица вставляется сеткой до 8×8; undo/redo и переход к истории версий — с ленты.",
]

H = "База знаний (wiki)"
H_ED = "Редактор Базы знаний (лента Confluence)"
UG_ED = (H_ED,
         "С v2.18.0 правка страниц — через эргономичную однострочную ленту в духе Confluence: выпадающие меню стиля и вставки, live-виджеты и переключение в исходник Markdown.",
         [
             "Стиль (H1–H3 / абзац), формат (жирный / курсив / …), списки, выравнивание, цвет текста и выделения.",
             "Вставка: чекбокс, изображение по URL, упоминание @, emoji, две колонки, вложение-ссылка, live-блоки, таблица с сеткой размера.",
             "Связь с бэклогом, undo/redo, переход к истории версий, Snapshot live, закрепление панели при прокрутке.",
             "Хранение по-прежнему Markdown в wiki_pages.body (схема команды); live-блоки сериализуются как ```wiki-live```.",
         ],
         [("wiki.jpg", "База знаний: Confluence-лента и live-виджеты")])
DESC_ED = (H_ED,
           "WYSIWYG с Confluence-лентой: одна строка инструментов, dropdowns, таблица с выбором размера, live-виджеты в правке и исходник Markdown.")
SLIDE_TITLE = "База знаний (wiki)"
SLIDE_SUB = "Confluence-лента WYSIWYG, live-виджеты, исходник."
SLIDE_BODY = [
    "•  Spaces → дерево страниц команды.",
    "•  Лента Confluence: стиль / вставка / таблица.",
    "•  Live-блоки — виджеты с превью в правке.",
    "•  Markdown + исходник; Snapshot и версии.",
]


def put_before(anchor, p):
    anchor._p.addprevious(p._p); return p


def add_pic(d, anchor, img, cap, width):
    if not (SH / img).exists():
        print("   ! нет снимка", img); return
    p = d.add_paragraph(); p.alignment = 1; p.add_run().add_picture(str(SH / img), width=Inches(width)); put_before(anchor, p)
    c = d.add_paragraph(cap); c.alignment = 1
    for r in c.runs: r.italic = True
    put_before(anchor, c)


def set_par(p, text):
    for r in p.runs[1:]: r.text = ""
    if p.runs: p.runs[0].text = text
    else: p.add_run(text)


def replace_in(d, a, b):
    n = 0
    for p in d.paragraphs:
        if a in p.text and b not in p.text:
            set_par(p, p.text.replace(a, b)); n += 1
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if a in p.text and b not in p.text:
                        set_par(p, p.text.replace(a, b)); n += 1
    return n


def version(d):
    pars = list(d.paragraphs) + [p for t in d.tables for r in t.rows for c in r.cells for p in c.paragraphs] \
        + [p for s in d.sections for hf in (s.header, s.footer) for p in hf.paragraphs]
    n = 0
    for p in pars:
        raw = p.text
        if not any(v in raw for v in OLD_VERS) and not any(dt in raw for dt in OLDDATES):
            continue
        touched = False
        for r in p.runs:
            t = r.text
            for v in OLD_VERS:
                if v in t: t = t.replace(v, NEWV); touched = True
            for dt in OLDDATES:
                if dt in t: t = t.replace(dt, NEWDATE); touched = True
            r.text = t
        if any(v in p.text for v in OLD_VERS) or any(dt in p.text for dt in OLDDATES):
            t = p.text
            for v in OLD_VERS: t = t.replace(v, NEWV)
            for dt in OLDDATES: t = t.replace(dt, NEWDATE)
            set_par(p, t); touched = True
        if touched: n += 1
    return n


def next_heading(d, i):
    return next(p for p in d.paragraphs[i + 1:] if p.style.name.startswith("Heading"))


def heading(d, text, lvl="Heading 2"):
    return next(k for k, p in enumerate(d.paragraphs) if p.style.name == lvl and p.text.strip() == text)


def add_section(d, after_title, sec, width, lvl="Heading 2"):
    title, text, bullets, pics = sec
    if any(p.text.strip() == title for p in d.paragraphs):
        return False
    try:
        anchor = next_heading(d, heading(d, after_title, lvl))
    except StopIteration:
        heads = [i for i, p in enumerate(d.paragraphs) if p.style.name.startswith("Heading 2")]
        if not heads:
            return False
        anchor = next_heading(d, heads[-1])
    put_before(anchor, d.add_paragraph(title, style="Heading 2"))
    put_before(anchor, d.add_paragraph(text))
    for b in bullets:
        put_before(anchor, d.add_paragraph(b, style="List Bullet"))
    for img, cap in pics:
        add_pic(d, anchor, img, cap, width)
    return True


# --- руководство пользователя ---
fn = f"Руководство_пользователя_{P}.docx"; d = docx.Document(fn)
for a, b in REPL:
    n = replace_in(d, a, b)
    if n: print("UG replace:", n, a[:56])
st = "уже есть"
for cand in (H, "18. Портфель", "Портфель", "FAQ"):
    try:
        if add_section(d, cand, UG_ED, 6.3):
            st = f"добавлен после «{cand}»"; break
    except StopIteration:
        continue
# ensure extra bullets under existing База знаний section if editor section not added but text short
d.save(fn); print(fn[:58], "раздел редактора:", st)

# --- описания ---
for fn, pics in ((f"Иллюстрированное_описание_{P}.docx", True), (f"Описание_{P}.docx", False)):
    d = docx.Document(fn)
    for a, b in REPL:
        replace_in(d, a, b)
    if not any(p.style.name.startswith("Heading") and p.text.strip() == H_ED for p in d.paragraphs):
        inserted = False
        for cand in (H, "Портфель", "Kanban: порядок колонок", "FAQ — частые вопросы"):
            try:
                anchor = next_heading(d, heading(d, cand))
                put_before(anchor, d.add_paragraph(H_ED, style="Heading 2"))
                put_before(anchor, d.add_paragraph(DESC_ED[1]))
                if pics:
                    add_pic(d, anchor, "wiki.jpg", H_ED, 6.61)
                inserted = True; break
            except StopIteration:
                continue
        st = "добавлен" if inserted else "не найден якорь"
    else:
        st = "уже есть"
    d.save(fn); print(fn[:58], "раздел:", st)

# --- админ / инструкция: только версия + REPL ---
for fn in (f"Руководство_администратора_{P}.docx", f"Инструкция_по_развёртыванию_{P}.docx"):
    d = docx.Document(fn)
    n = 0
    for a, b in REPL:
        n += replace_in(d, a, b)
    d.save(fn); print(fn[:58], "замен:", n)

# --- версии во всех docx продукта ---
for fn in sorted(glob.glob(f"*_{P}.docx")) + sorted(glob.glob(f"Тестовая документация/*_{P}.docx")) + ["Архитектура_приложения.docx"]:
    if not pathlib.Path(fn).exists():
        continue
    d = docx.Document(fn); n = version(d); d.save(fn); print(f"{fn[:58]:58s} версия: {n}")


def texts(s):
    return [sh for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip()]


def set_paras(shape, lines):
    tb = shape.text_frame._txBody; ps = tb.findall(qn('a:p')); tpl = copy.deepcopy(ps[0])
    for p in ps: tb.remove(p)
    for ln in lines:
        p = copy.deepcopy(tpl); runs = p.findall(qn('a:r'))
        for r in runs[1:]: p.remove(r)
        runs[0].find(qn('a:t')).text = ln; tb.append(p)


def parts(s):
    t = texts(s)
    icon = next(sh for sh in s.shapes if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and sh.has_text_frame)
    body = next(sh for sh in t if sh.text_frame.text.strip().startswith("•"))
    rest = [sh for sh in t if sh._element is not icon._element and sh._element is not body._element]
    pic = next(sh for sh in s.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE)
    return icon, rest[0], rest[1], body, pic


def has_title(s, title):
    return any(title in (sh.text_frame.text if sh.has_text_frame else "") for sh in s.shapes)


def replace_pics(slide, img_path):
    raw = pathlib.Path(img_path).read_bytes(); n = 0
    for sh in slide.shapes:
        if sh.shape_type != MSO_SHAPE_TYPE.PICTURE:
            continue
        blip = sh._element.find('.//' + qn('a:blip'))
        if blip is None:
            continue
        rid = blip.get(qn('r:embed'))
        try:
            slide.part.related_part(rid)._blob = raw; n += 1
        except Exception:
            slide.shapes.add_picture(str(img_path), sh.left, sh.top, width=sh.width); n += 1
    return n


DECK = "Презентация_приложения.pptx"
prs = Presentation(DECK)
for s in prs.slides:
    for shp in s.shapes:
        if not shp.has_text_frame: continue
        for p in shp.text_frame.paragraphs:
            for r in p.runs:
                for v in OLD_VERS:
                    if v in r.text: r.text = r.text.replace(v, NEWV)
                for dt in OLDDATES:
                    if dt in r.text: r.text = r.text.replace(dt, NEWDATE)

existing = next((x for x in prs.slides if has_title(x, SLIDE_TITLE)), None)
if existing is not None:
    try:
        icon, tsh, ssh, bsh, psh = parts(existing)
        for r in ssh.text_frame.paragraphs[0].runs: r.text = ""
        if ssh.text_frame.paragraphs[0].runs: ssh.text_frame.paragraphs[0].runs[0].text = SLIDE_SUB
        else: ssh.text_frame.paragraphs[0].text = SLIDE_SUB
        set_paras(bsh, SLIDE_BODY)
    except Exception as e:
        print("! pptx body skip:", e)
    if (SH / "wiki.jpg").exists():
        n = replace_pics(existing, SH / "wiki.jpg")
        print(DECK, "обновлён слайд:", SLIDE_TITLE, "pics:", n)
    else:
        print(DECK, "слайд уже есть, нет wiki.jpg")
else:
    print(DECK, "! слайд База знаний не найден")
prs.save(DECK); print(DECK, "слайдов:", len(prs.slides))
print("done", NEWV)
