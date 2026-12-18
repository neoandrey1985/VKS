#!/usr/bin/env bash
# Upload binary deliverables to Dropbox /VKS (and frontend/docs/).
# Requires DROPBOX_ACCESS_TOKEN (Dropbox API app → Generated access token).
# Usage: DROPBOX_ACCESS_TOKEN=… ./scripts/sync_dropbox_binaries.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
TOKEN="${DROPBOX_ACCESS_TOKEN:-}"
if [[ -z "$TOKEN" ]]; then
  echo "DROPBOX_ACCESS_TOKEN is not set" >&2
  exit 1
fi

upload() {
  local local_path="$1" dropbox_path="$2"
  if [[ ! -f "$local_path" ]]; then
    echo "skip missing: $local_path"
    return 0
  fi
  local size
  size=$(wc -c <"$local_path" | tr -d ' ')
  echo "upload $local_path ($size) -> $dropbox_path"
  local arg
  arg=$(python3 -c 'import json,sys; print(json.dumps({"path":sys.argv[1],"mode":"overwrite","autorename":False,"mute":True,"strict_conflict":False}))' "$dropbox_path")
  curl -fsS -X POST https://content.dropboxapi.com/2/files/upload \
    -H "Authorization: Bearer ${TOKEN}" \
    -H "Dropbox-API-Arg: ${arg}" \
    -H "Content-Type: application/octet-stream" \
    --data-binary @"$local_path" >/dev/null
}

# Root kit + architecture + overview video
for f in \
  Быстрый_старт_Конференции_ВКС.docx \
  Руководство_пользователя_Конференции_ВКС.docx \
  Описание_Конференции_ВКС.docx \
  Иллюстрированное_описание_Конференции_ВКС.docx \
  Инструкция_по_развёртыванию_Конференции_ВКС.docx \
  Runbook_эксплуатации_Конференции_ВКС.docx \
  Матрица_ролей_и_прав_Конференции_ВКС.docx \
  API_справочник_Конференции_ВКС.docx \
  Сценарий_обучения_Конференции_ВКС.docx \
  Release_Notes_Конференции_ВКС.docx \
  Руководство_администратора_Конференции_ВКС.docx \
  Архитектура_приложения.docx \
  Презентация_приложения.pptx \
  Обзор_приложения.mp4
do
  upload "$f" "/VKS/$f"
done

# Served Support copies
if [[ -d frontend/docs ]]; then
  shopt -s nullglob
  for f in frontend/docs/*.{docx,pptx,mp4,xlsx}; do
    base=$(basename "$f")
    upload "$f" "/VKS/frontend/docs/$base"
  done
  shopt -u nullglob
fi

echo "Dropbox binary sync done."
