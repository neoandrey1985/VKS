# -*- coding: utf-8 -*-
"""v2.15.0: База знаний команды (wiki) — пространства, дерево, версии, связи, live-блоки.
Обновляет тексты документов/презентации и версию; миграция V15 в админ-гайде и инструкции.
Снимок: capture_shots.py --only wiki → build/shots/wiki.jpg.
Идемпотентно. Запуск: python scripts/deliverables/release_v215_wiki.py"""
import copy, glob, os, pathlib, re, docx
from docx.shared import Inches
from docx.text.paragraph import Paragraph
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

os.chdir(pathlib.Path(__file__).resolve().parents[2])
SH = pathlib.Path("build/shots")
P = "Управление_стримами_и_командами"
OLDV, NEWV = "2.14.0", "2.15.0"
OLDDATE, NEWDATE = "27.11.2026", "07.12.2026"

REPL = [
    ("Интеграция со всеми продуктами Atlassian: Jira, Jira Service Management, Jira Product Discovery, Confluence, Compass, Bitbucket, Trello, Opsgenie, Statuspage и Bamboo.",
     "Интеграция со всеми продуктами Atlassian: Jira, Jira Service Management, Jira Product Discovery, Confluence, Compass, Bitbucket, Trello, Opsgenie, Statuspage и Bamboo. Внутри приложения — раздел «База знаний» (wiki) как лёгкий аналог Confluence для каждой команды."),
    ("Базы данных: streams (основная, схема и сид применяются Flyway из Java-сервиса — миграции V1–V14 и платформенные V1–V4)",
     "Базы данных: streams (основная, схема и сид применяются Flyway из Java-сервиса — миграции V1–V15 и платформенные V1–V4)"),
    ("При старте Flyway применит миграции V1…V14 и платформенные V1…V4.",
     "При старте Flyway применит миграции V1…V15 и платформенные V1…V4."),
    ("миграции V1–V14 и платформенные V1–V4",
     "миграции V1–V15 и платформенные V1–V4"),
    ("V1…V14", "V1…V15"),
    ("V1–V14", "V1–V15"),
    ("V14 (tasks.baseline — базовый план); затем платформенные",
     "V14 (tasks.baseline — базовый план), V15 (wiki_spaces / wiki_pages — база знаний команды); затем платформенные"),
]

H = "База знаний (wiki)"
UG = (H,
      "Раздел «База знаний» — вики команды: пространства, дерево страниц, Markdown, версии, связи с бэклогом и live-блоки метрик. Данные хранятся в схеме текущей команды (как бэклог и доски).",
      ["Пространства (spaces) с видимостью team / editors / admin; страницы образуют дерево через parentId.",
       "Черновик / опубликовано / архив; история версий (до 20 снимков) с восстановлением.",
       "Связи [[task:T-01]], decision / release / sprint ведут в соответствующие разделы приложения.",
       "Live-блоки wiki-live: sprint-kpis, risks-open, portfolio-rag, release-scope, task-table; «Snapshot live» фиксирует текст для аудита.",
       "В меню командного уровня хаб «Знания» открывает wiki; пустая команда стартует без демо-страниц."],
      [("wiki.jpg", "База знаний: пространство, дерево страниц и live-блоки")])
DESC = (H,
        "У каждой команды своя вики: пространства → дерево страниц → Markdown с версиями, связями на бэклог и live-блоками метрик (лёгкий аналог Confluence, без полного клона).")
ADMIN_NOTE = ("Миграция V15 — база знаний",
              "Flyway V15 добавляет таблицы wiki_spaces и wiki_pages (дерево страниц, labels/links/history в JSON) в public и в схему каждой команды. Коллекции wikiSpaces и wikiPages входят в GET/PUT /api/state.")
SLIDE_TITLE = "База знаний (wiki)"
SLIDE_BODY = [
    "•  Spaces → дерево Markdown-страниц команды.",
    "•  Версии, связи с бэклогом ([[task:…]]).",
    "•  Live-блоки sprint-kpis / risks / portfolio.",
    "•  Snapshot live — снимок для аудита.",
]
ANCHOR_SLIDE = "Портфель"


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
        if OLDV not in raw and OLDDATE not in raw:
            continue
        touched = False
        for r in p.runs:
            if OLDV in r.text or OLDDATE in r.text:
                r.text = r.text.replace(OLDV, NEWV).replace(OLDDATE, NEWDATE); touched = True
        if OLDV in p.text or OLDDATE in p.text:
            set_par(p, p.text.replace(OLDV, NEWV).replace(OLDDATE, NEWDATE)); touched = True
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
    if n: print("UG replace:", n, a[:50])
st = "уже есть"
for cand in ("18. Портфель", "Портфель", "18. Реестр извлечённых уроков", "FAQ"):
    try:
        if add_section(d, cand, UG, 6.3):
            st = f"добавлен после «{cand}»"; break
    except StopIteration:
        continue
d.save(fn); print(fn[:58], "раздел:", st)

# --- описания ---
for fn, pics in ((f"Иллюстрированное_описание_{P}.docx", True), (f"Описание_{P}.docx", False)):
    d = docx.Document(fn)
    for a, b in REPL:
        replace_in(d, a, b)
    if not any(p.style.name.startswith("Heading") and p.text.strip() == H for p in d.paragraphs):
        inserted = False
        for cand in ("Портфель", "Kanban: порядок колонок", "FAQ — частые вопросы"):
            try:
                anchor = next_heading(d, heading(d, cand))
                put_before(anchor, d.add_paragraph(H, style="Heading 2"))
                put_before(anchor, d.add_paragraph(DESC[1]))
                if pics:
                    add_pic(d, anchor, "wiki.jpg", H, 6.61)
                inserted = True; break
            except StopIteration:
                continue
        st = "добавлен" if inserted else "не найден якорь"
    else:
        st = "уже есть"
    d.save(fn); print(fn[:58], "раздел:", st)

# --- руководство администратора ---
fn = f"Руководство_администратора_{P}.docx"
d = docx.Document(fn)
for a, b in REPL:
    replace_in(d, a, b)
if not any(ADMIN_NOTE[0] in p.text for p in d.paragraphs):
    try:
        anchor = next_heading(d, heading(d, "7. Структура базы данных", "Heading 1"))
    except StopIteration:
        heads = [p for p in d.paragraphs if p.style.name.startswith("Heading")]
        anchor = heads[-1] if heads else None
    if anchor is not None:
        put_before(anchor, d.add_paragraph(ADMIN_NOTE[0], style="Heading 2"))
        put_before(anchor, d.add_paragraph(ADMIN_NOTE[1]))
        print(fn[:58], "V15: добавлена")
    else:
        d.add_paragraph(ADMIN_NOTE[0], style="Heading 2")
        d.add_paragraph(ADMIN_NOTE[1])
        print(fn[:58], "V15: в конец")
else:
    print(fn[:58], "V15: уже есть")
d.save(fn)

# --- инструкция по развёртыванию ---
fn = f"Инструкция_по_развёртыванию_{P}.docx"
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


def title_of(s):
    t = texts(s)
    return t[1].text_frame.text.strip() if len(t) > 1 else (t[0].text_frame.text.strip() if t else "")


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


def clone_slide(prs, src):
    blank = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[0]
    slide = prs.slides.add_slide(blank)
    for shp in src.shapes:
        el = copy.deepcopy(shp.element); slide.shapes._spTree.insert_element_before(el, "p:extLst")
    return slide


def set_shape_text(slide, idx, text):
    shapes = [s for s in slide.shapes if s.has_text_frame]
    if idx < len(shapes):
        tf = shapes[idx].text_frame
        if tf.paragraphs:
            if tf.paragraphs[0].runs: tf.paragraphs[0].runs[0].text = text
            else: tf.paragraphs[0].text = text


DECK = "Презентация_приложения.pptx"
prs = Presentation(DECK)
# bump version strings on slides
for s in prs.slides:
    for shp in s.shapes:
        if not shp.has_text_frame: continue
        for p in shp.text_frame.paragraphs:
            for r in p.runs:
                if OLDV in r.text: r.text = r.text.replace(OLDV, NEWV)
                if OLDDATE in r.text: r.text = r.text.replace(OLDDATE, NEWDATE)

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


existing = next((x for x in prs.slides if has_title(x, SLIDE_TITLE)), None)
if existing is None:
    src = next((x for x in prs.slides if has_title(x, "Портфель") or has_title(x, "Kanban")), None)
    src = src or prs.slides[min(3, len(prs.slides) - 1)]
    try:
        icon, tsh, ssh, bsh, psh = parts(src)
        slide = clone_slide(prs, src)
        icon2, tsh2, ssh2, bsh2, psh2 = parts(slide)
        for shp, txt in ((tsh2, SLIDE_TITLE), (ssh2, "Пространства, дерево, версии и live-блоки.")):
            for r in shp.text_frame.paragraphs[0].runs: r.text = ""
            if shp.text_frame.paragraphs[0].runs: shp.text_frame.paragraphs[0].runs[0].text = txt
            else: shp.text_frame.paragraphs[0].text = txt
        set_paras(bsh2, SLIDE_BODY)
        if (SH / "wiki.jpg").exists():
            replace_pics(slide, SH / "wiki.jpg")
        # держать перед слайдом «Итог»
        sldIdLst = prs.slides._sldIdLst
        entries = list(sldIdLst)
        itog = next((i for i, s in enumerate(prs.slides) if has_title(s, "Итог")), None)
        wiki_i = len(prs.slides) - 1
        if itog is not None and wiki_i > itog:
            wiki_e = entries[wiki_i]; sldIdLst.remove(wiki_e); sldIdLst.insert(itog, wiki_e)
        print(DECK, "добавлен слайд:", SLIDE_TITLE)
    except Exception as e:
        print("! pptx clone failed:", e)
else:
    try:
        icon, tsh, ssh, bsh, psh = parts(existing)
        set_paras(bsh, SLIDE_BODY)
    except Exception as e:
        print("! pptx body skip:", e)
    if (SH / "wiki.jpg").exists():
        n = replace_pics(existing, SH / "wiki.jpg")
        print(DECK, "обновлён слайд:", SLIDE_TITLE, "pics:", n)
    else:
        print(DECK, "слайд уже есть:", SLIDE_TITLE)
prs.save(DECK); print(DECK, "слайдов:", len(prs.slides))
print("done", NEWV)
