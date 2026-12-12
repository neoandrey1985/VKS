# -*- coding: utf-8 -*-
"""Слайд «Календарь спринтов Q×C» в Презентация_приложения.pptx (v2.30.0).

Клонирует слайд «Параметры» (или «Кварталы»), ставит перед «Итог».
Снимок: build/shots/params.jpg (или .png).
Затем: python scripts/deliverables/sync_served_docs.py
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rel224", ROOT / "release_v224_slides.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.TITLE = "Календарь спринтов Q×C"
base.SUB = "Год → Q1–Q4 × C1–C6 · C6 = I&P · подпись Q3.C3-2026."
base.BODY = [
    "•  Стабильные id слотов в данных; старые 1…N мигрируют при загрузке.",
    "•  Авто-набор, carryover, CFD, PI-доска, бюджет и Гант считают по слотам.",
    "•  Помощник: «спринт 4» или «Q3.C4-2026». Таблица календаря — в «Параметрах».",
    "•  Релизы — диапазон слотов; стрим сопоставляет слоты с итерациями PI.",
]
base.SHOT = base.ROOT / "build" / "shots" / "params.jpg"
if not base.SHOT.exists():
    base.SHOT = base.ROOT / "build" / "shots" / "params.png"


def fill(slide):
    icon, title, sub, body = base.parts(slide)
    base.set_text(icon, "🗓️")
    base.set_text(title, base.TITLE)
    base.set_text(sub, base.SUB)
    base.set_paras(body, base.BODY)
    return base.put_picture(slide, base.SHOT)


def main():
    prs = base.Presentation(str(base.DECK))
    existing = next((s for s in prs.slides if base.title_equals(s, base.TITLE)), None)
    if existing is None:
        src = next(
            (s for s in prs.slides if base.has_title(s, "Параметры")),
            next(s for s in prs.slides if base.has_title(s, "Кварталы")),
        )
        slide = base.clone_slide(prs, src)
        pics = fill(slide)
        print("added", base.TITLE, "picture", pics)
    else:
        pics = fill(existing)
        print("updated", base.TITLE, "picture", pics)
    base.move_before_closing(prs)
    prs.save(str(base.DECK))
    print("slides", len(prs.slides), "closing", base.title_equals(prs.slides[-1], "Итог"))


if __name__ == "__main__":
    main()
