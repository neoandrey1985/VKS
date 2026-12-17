# -*- coding: utf-8 -*-
"""Минимальная презентация «Конференции ВКС» (без слайдов планирования стримов)."""
from __future__ import annotations

import pathlib
import re

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = pathlib.Path(__file__).resolve().parents[2]
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
VER = re.search(r"const APP_VERSION='([^']+)'", HTML).group(1)
OUT = ROOT / "Презентация_приложения.pptx"


def add_title(slide, text, top=1.8):
    box = slide.shapes.add_textbox(Inches(0.7), Inches(top), Inches(12), Inches(1.2))
    tf = box.text_frame
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(36)
    p.font.bold = True
    p.font.color.rgb = RGBColor(0x16, 0x20, 0x2E)
    p.alignment = PP_ALIGN.LEFT


def add_body(slide, lines, top=3.2):
    box = slide.shapes.add_textbox(Inches(0.7), Inches(top), Inches(12), Inches(3.5))
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.size = Pt(20)
        p.font.color.rgb = RGBColor(0x2A, 0x36, 0x48)
        p.space_after = Pt(8)


def main():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    s = prs.slides.add_slide(blank)
    add_title(s, "Конференции ВКС")
    add_body(
        s,
        [
            f"Версия {VER}",
            "Отдельное приложение видеокомнат · http://localhost:8092",
            "Медиа LiveKit 7893/tcp и 7894/udp · база vks",
        ],
        top=3.1,
    )

    s = prs.slides.add_slide(blank)
    add_title(s, "Меню приложения", top=0.6)
    add_body(
        s,
        [
            "ВКС — раздел «Конференции»",
            "Аккаунт — «Мой профиль»",
            "Без планирования спринта и без блока «Данные» в UI",
        ],
        top=2.0,
    )

    s = prs.slides.add_slide(blank)
    add_title(s, "Комнаты и встреча", top=0.6)
    add_body(
        s,
        [
            "Ритуалы, сохранённые и мгновенные комнаты",
            "Лобби: камера, микрофон, фон, устройства",
            "В комнате: галерея/спикер, чат, реакции, экран, запись",
            "Настройки: звук, видео, фон, права участников, 32 реакции",
        ],
        top=1.8,
    )

    s = prs.slides.add_slide(blank)
    add_title(s, "Развёртывание", top=0.6)
    add_body(
        s,
        [
            "docker compose up --build → :8092",
            "Windows: Dropbox\\VKS\\scripts\\update_windows.ps1",
            "admin + APP_ADMIN_PASSWORD; -ResetAdmin при утере пароля",
        ],
        top=2.0,
    )

    prs.save(OUT)
    print("wrote", OUT.name, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
