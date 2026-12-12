# -*- coding: utf-8 -*-
"""Обновляет слайд «Раздел «Конференции»» под фон на встрече (v2.26.0)."""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rel224", ROOT / "release_v224_slides.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.SUB = "v2.26.0 · звук, видео и фон на встрече, в том числе свой снимок."
base.BODY = [
    "•  Настройки разложены на «Звук», «Видео» и «Фон на встрече». В комнате то же меню.",
    "•  Кухня, кафе, офисы, переговорные, растения, город за окном и узоры.",
    "•  «+» загружает свой снимок. Он остаётся только в этом браузере.",
    "•  «Присоединиться» по-прежнему открывает комнату в новой вкладке.",
]
def main():
    prs = base.Presentation(str(base.DECK))
    existing = next((s for s in prs.slides if base.title_equals(s, base.TITLE)), None)
    if existing is None:
        raise SystemExit("slide missing: " + base.TITLE)
    pics = base.fill(existing)
    base.move_before_closing(prs)
    prs.save(str(base.DECK))
    print("updated", base.TITLE, "picture", pics, "slides", len(prs.slides))


if __name__ == "__main__":
    main()
