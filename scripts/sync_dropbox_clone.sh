#!/usr/bin/env bash
# Sync Dropbox git clone to origin/main (binaries + frontend/docs).
set -euo pipefail
cd "$(dirname "$0")/.."
git fetch origin
git checkout main
git reset --hard origin/main
echo "HEAD=$(git rev-parse --short HEAD)"
rg -o "APP_VERSION='[^']+'" frontend/index.html | head -1
ls -la frontend/docs/*.{docx,pptx,mp4} 2>/dev/null | awk '{print $5,$9}'
echo "Done. Rebuild: docker compose up -d --build"
