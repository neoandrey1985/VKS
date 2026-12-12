# -*- coding: utf-8 -*-
"""Слайд «Раздел «Конференции»» в Презентация_приложения.pptx (v2.24.0).

Клонирует слайд «Демо спринта», ставит новый слайд сразу перед заголовком «Итог».
Слайд «Конференции ВКС» (v2.23.0) остаётся. Повторный запуск обновляет текст.
Снимок: build/shots/conferences.png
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
SHOT = ROOT / "build" / "shots" / "conferences.png"
TITLE = "Раздел «Конференции»"
SUB = "Свои комнаты и те же ВКС, что на церемониях и PI."
BODY = [
    "•  Сохранённая комната или комната на 4 часа. У каждой команды свои.",
    "•  ВКС дэйли, груминга, демо, ретро и PI открывают ту же комнату, что кнопка в церемонии.",
    "•  В комнате: галерея или спикер, чат, участники, фон и запись.",
    "•  «Присоединиться» видно в режиме просмотра. Камеру включает редактор.",
]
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
    lst = prs.slides._sldIdLst
    src_i = slide_index(prs, lambda s: title_equals(s, TITLE))
    dst_i = slide_index(prs, lambda s: title_equals(s, "Итог"))
    if src_i + 1 == dst_i:
        return
    el = list(lst)[src_i]
    lst.remove(el)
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
    existing = next((s for s in prs.slides if title_equals(s, TITLE)), None)
    if existing is None:
        src = next(s for s in prs.slides if has_title(s, "Демо спринта (Sprint Review)"))
        slide = clone_slide(prs, src)
        pics = fill(slide)
        print("added", TITLE, "picture", pics)
    else:
        pics = fill(existing)
        print("updated", TITLE, "picture", pics)
    move_before_closing(prs)
    # «Итог» — общий обзор без номеров версий, как до 2.24. Новые выпуски туда не дописываются.
    prs.save(str(DECK))
    print("slides", len(prs.slides), "closing", title_equals(prs.slides[-1], "Итог"))


if __name__ == "__main__":
    main()
