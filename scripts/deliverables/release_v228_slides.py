# -*- coding: utf-8 -*-
"""Слайд «Раздел «Конференции»»: права участников и реакции.

Слайд «Итог» не меняется — там общий обзор без номеров версий.
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("rel224", ROOT / "release_v224_slides.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

base.SUB = "Звук, видео, фон, права участников и реакции."
base.BODY = [
    "•  Настройки: «Звук», «Видео», «Фон на встрече», «Права участников» и «Реакции». В комнате то же меню.",
    "•  Права участников: микрофон, камера, экран, чат, рука и реакции — на все комнаты команды.",
    "•  32 реакции на кнопке смайла. Звук реакции включается в настройках.",
    "•  Свой снимок и готовые комнаты. «Присоединиться» открывает комнату в новой вкладке.",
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
