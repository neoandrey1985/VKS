# -*- coding: utf-8 -*-
"""Обновляет слайд «Раздел «Конференции»» под v2.25.0.

Тот же слайд, что в v2.24.0: новый текст и снимок.
Слайд «Итог» не меняется: там общий обзор без номеров версий.
Затем: python scripts/deliverables/sync_served_docs.py
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rel224", ROOT / "release_v224_slides.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.SUB = "v2.25.0 · новая вкладка, повестка, пароль, вебинар, опросы и сессионные залы."
base.BODY = [
    "•  «Присоединиться» открывает ?meet= в новой вкладке. У команды своя комната, у PI — одна на стрим.",
    "•  Повестка авто или вручную. План встречи: время, участники, заметка.",
    "•  Пароль, вебинар, зал ожидания, соведущий. Гость входит по ссылке с командой.",
    "•  Реакции, закреп, опросы в протокол, сессионные залы, расшифровка и чат.",
]
def main():
    prs = base.Presentation(str(base.DECK))
    existing = next((s for s in prs.slides if base.title_equals(s, base.TITLE)), None)
    if existing is None:
        raise SystemExit("slide missing: " + base.TITLE)
    pics = base.fill(existing)
    base.move_before_closing(prs)
    # Title-slide version line, if the deck carries one.
    for slide in prs.slides:
        for sh in slide.shapes:
            if not sh.has_text_frame:
                continue
            raw = sh.text_frame.text
            if "v2.24.0" in raw and ("PRO" in raw or raw.strip().startswith("v2.")):
                base.set_text(sh, raw.replace("v2.24.0", "v2.25.0"))
    prs.save(str(base.DECK))
    print("updated", base.TITLE, "picture", pics, "slides", len(prs.slides))


if __name__ == "__main__":
    main()
