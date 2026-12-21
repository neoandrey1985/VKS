# Конференции ВКС

Приложение видеокомнат. В меню — **Конференции**, **Доска**, **Мой профиль** и **Справка**.
Порт **8092**, медиа LiveKit **7893/tcp** и **7894/udp**. TURN **7895/udp** и релей **7896–7903/udp** публикует `docker-compose.turn.yml`. На Windows страница открывается через `docker-compose.yml` без этих UDP-портов. База `vks`, ключ браузера `vksapp:`.

Стек: Java (Spring Boot), PostgreSQL, nginx, LiveKit.
UI — один SPA (`frontend/index.html`).

## Быстрый старт

```bash
cp .env.example .env   # задайте APP_ADMIN_PASSWORD
make up                # http://localhost:8092
```

Windows (клон Dropbox):

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\Dropbox\VKS\scripts\update_windows.ps1"
```

## Документация

Комплект только про это приложение (имена `*_Конференции_ВКС.docx`):

| Файл | Назначение |
|---|---|
| `Быстрый_старт_Конференции_ВКС.docx` | Первый вход |
| `Руководство_пользователя_Конференции_ВКС.docx` | Разделы и комнаты |
| `Описание_Конференции_ВКС.docx` | Краткий обзор |
| `Иллюстрированное_описание_Конференции_ВКС.docx` | Скриншоты экранов |
| `Инструкция_по_развёртыванию_Конференции_ВКС.docx` | Docker / Windows |
| `Runbook_эксплуатации_Конференции_ВКС.docx` | Обновление и сбои |
| `Матрица_ролей_и_прав_Конференции_ВКС.docx` | Роли и права комнаты |
| `API_справочник_Конференции_ВКС.docx` | Auth и токены встреч |
| `Сценарий_обучения_Конференции_ВКС.docx` | Тренинг 45–60 мин |
| `Release_Notes_Конференции_ВКС.docx` | История версий |
| `Презентация_приложения.pptx` | Слайд-обзор |
| `Руководство_администратора_Конференции_ВКС.docx` | Admin (корень, не Support) |
| `Архитектура_приложения.docx` | Стек (корень, не Support) |
| `docs/Шпаргалка_клавиш_и_разделов.md` | Краткая шпаргалка |

Раздел Support в UI отдаёт копии из `frontend/docs/` (синхрон: `python3 scripts/deliverables/sync_served_docs.py`).

Пересборка:

```bash
python3 scripts/deliverables/capture_vks_shots.py
python3 scripts/deliverables/build_architecture_doc.py
python3 scripts/deliverables/build_vks_docs.py
python3 scripts/deliverables/build_vks_pptx.py
python3 scripts/deliverables/sync_served_docs.py
```

## Команды

| Команда | Действие |
|---|---|
| `make up` | собрать и запустить стек на :8092 |
| `make test` | Java + Python + frontend e2e |
| `make down` / `make clean` | остановить / со сбросом томов |

## CI

`.github/workflows/ci.yml` — backend, analytics, e2e на каждый push/PR в `main`.
