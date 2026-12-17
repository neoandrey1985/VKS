# -*- coding: utf-8 -*-
"""Copy Support deliverables from repo root into frontend/docs/.

Only conference kit files (see SUPPORT_DOCS in frontend/index.html).
Also removes leftover «Управление_стримами» copies from frontend/docs/.

Usage: python3 scripts/deliverables/sync_served_docs.py
"""
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEST = ROOT / "frontend" / "docs"
DEST.mkdir(parents=True, exist_ok=True)

SERVED = [
    "Быстрый_старт_Конференции_ВКС.docx",
    "Руководство_пользователя_Конференции_ВКС.docx",
    "Описание_Конференции_ВКС.docx",
    "Иллюстрированное_описание_Конференции_ВКС.docx",
    "Инструкция_по_развёртыванию_Конференции_ВКС.docx",
    "Runbook_эксплуатации_Конференции_ВКС.docx",
    "Матрица_ролей_и_прав_Конференции_ВКС.docx",
    "API_справочник_Конференции_ВКС.docx",
    "Сценарий_обучения_Конференции_ВКС.docx",
    "Release_Notes_Конференции_ВКС.docx",
    "Презентация_приложения.pptx",
]

for f in SERVED:
    src = ROOT / f
    if not src.exists():
        print("MISSING in root:", f)
        continue
    shutil.copyfile(src, DEST / f)
    print("synced:", f, src.stat().st_size, "bytes")

# Drop streams leftovers from the served folder
for p in DEST.iterdir():
    if not p.is_file():
        continue
    name = p.name
    if "Управление_стримами" in name or name.endswith(".mp4") or name.endswith(".xlsx"):
        p.unlink()
        print("removed leftover:", name)

print("done ->", DEST)
