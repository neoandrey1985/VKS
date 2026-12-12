# -*- coding: utf-8 -*-
"""Слайд «Конференции ВКС» в Презентация_приложения.pptx (v2.23.0).

Клонирует слайд «Демо спринта», подставляет текст и снимок карточки,
ставит слайд перед «Итог». Повторный запуск обновляет уже добавленный слайд.
Снимок: build/shots/meetings-daily.png (если есть).
Затем: python scripts/deliverables/sync_served_docs.py
"""
import copy
import pathlib

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn

ROOT = pathlib.Path(__file__).resolve().parents[2]
DECK = ROOT / "Презентация_приложения.pptx"
SHOT = ROOT / "build" / "shots" / "meetings-daily.png"
TITLE = "Конференции ВКС"
SUB = "Комната на дэйли, груминге, демо, ретро и PI стрима."
BODY = [
    "•  Постоянная ссылка: Телемост, Dion, Zoom или своя — либо комната «В приложении».",
    "•  Таймер ВКС и повестка собираются из данных этого раздела.",
    "•  У каждой команды своя комната. Комната PI одна на весь стрим.",
    "•  Запись спринта хранится в карточке и скачивается оттуда.",
]
CEREMONY = [
    "•  Дэйли: что сделано вчера, план на сегодня и блокеры — по дням и участникам.",
    "•  Груминг: оценка, декомпозиция, уточнение и приоритизация (Definition of Ready).",
    "•  На дэйли, груминге, демо и ретро — карточка конференции: ссылка или комната в приложении.",
]
PI = [
    "•  Доска строится из историй фич автоматически.",
    "•  Готовые фичи — зелёные, зависимости — 🔗 на доске.",
    "•  Параметры PI: старт, число итераций, несколько PI.",
    "•  Карточка конференции PI: ссылка или комната в приложении, одна на стрим.",
]
ITOG_EXTRA = "•  Конференции ВКС: ссылка или комната в приложении, своя у команды и одна на PI"


def texts(slide):
    return [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]


def has_title(slide, title):
    return any(title in (sh.text_frame.text if sh.has_text_frame else "") for sh in slide.shapes)


def slide_index(prs, pred):
    return next(i for i, s in enumerate(prs.slides) if pred(s))


def title_equals(slide, title):
    return any(
        sh.has_text_frame and sh.text_frame.text.strip() == title
        for sh in slide.shapes
    )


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


def parts(slide):
    t = texts(slide)
    icon = next(sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and sh.has_text_frame)
    body = next(sh for sh in t if sh.text_frame.text.strip().startswith("•"))
    rest = [sh for sh in t if sh._element is not icon._element and sh._element is not body._element]
    return icon, rest[0], rest[1], body


def clone_slide(prs, src):
    dest = prs.slides.add_slide(src.slide_layout)
    for shp in list(dest.shapes):
        shp._element.getparent().remove(shp._element)
    for shp in src.shapes:
        el = copy.deepcopy(shp.element)
        dest.shapes._spTree.insert_element_before(el, "p:extLst")
        for blip in el.findall(".//" + qn("a:blip")):
            rid = blip.get(qn("r:embed"))
            if not rid:
                continue
            image = src.part.related_part(rid)
            blip.set(qn("r:embed"), dest.part.relate_to(image, RT.IMAGE))
    return dest


def put_picture(slide, path):
    pics = [sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
    if not pics or not path.exists():
        return 0
    box = pics[0].left, pics[0].top, pics[0].width, pics[0].height
    for sh in pics:
        sh._element.getparent().remove(sh._element)
    slide.shapes.add_picture(str(path), *box)
    return 1


def move_before_closing(prs):
    """Поставить слайд конференций сразу перед слайдом с заголовком «Итог»."""
    lst = prs.slides._sldIdLst
    src_i = slide_index(prs, lambda s: has_title(s, TITLE))
    dst_i = slide_index(prs, lambda s: title_equals(s, "Итог"))
    if src_i + 1 == dst_i:
        return
    el = list(lst)[src_i]
    lst.remove(el)
    # после удаления индексы правее src сдвигаются
    if src_i < dst_i:
        dst_i -= 1
    lst.insert(dst_i, el)


def fill(slide):
    icon, title, sub, body = parts(slide)
    set_text(icon, "🎥")
    set_text(title, TITLE)
    set_text(sub, SUB)
    set_paras(body, BODY)
    return put_picture(slide, SHOT)


def main():
    prs = Presentation(str(DECK))
    existing = next((s for s in prs.slides if has_title(s, TITLE)), None)
    if existing is None:
        src = next(s for s in prs.slides if has_title(s, "Демо спринта (Sprint Review)"))
        slide = clone_slide(prs, src)
        pics = fill(slide)
        print("added", TITLE, "picture", pics)
    else:
        pics = fill(existing)
        print("updated", TITLE, "picture", pics)
    move_before_closing(prs)

    ceremony = next(s for s in prs.slides if has_title(s, "Scrum-церемонии: Дэйли и Груминг"))
    set_paras(parts(ceremony)[3], CEREMONY)
    pi = next(s for s in prs.slides if has_title(s, "PI стрима: программная доска"))
    set_paras(parts(pi)[3], PI)
    itog = next(s for s in prs.slides if title_equals(s, "Итог"))
    body = next(sh for sh in texts(itog) if sh.text_frame.text.strip().startswith("•"))
    lines = [ln.strip() for ln in body.text_frame.text.splitlines() if ln.strip()]
    if not any(ln.startswith("•  Конференции ВКС") or ln.startswith("•  Конференции ритуалов") for ln in lines):
        lines.append(ITOG_EXTRA)
        set_paras(body, lines)

    prs.save(str(DECK))
    print("slides", len(prs.slides))


if __name__ == "__main__":
    main()
