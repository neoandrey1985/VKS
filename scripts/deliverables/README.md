# Генерация деливераблов «Конференции ВКС»

**Обязательно при каждом изменении, которое видит пользователь или поднимает `APP_VERSION`.**
Комплект — только про конференции (`*_Конференции_ВКС.docx` + презентация). Материалы
«Управления стримами» в Support не кладём.

```bash
python3 scripts/deliverables/capture_vks_shots.py
python3 scripts/deliverables/build_architecture_doc.py
python3 scripts/deliverables/build_vks_docs.py
python3 scripts/deliverables/build_vks_pptx.py
python3 scripts/deliverables/sync_served_docs.py
```

Снимки → `build/shots/`; схемы → `build/arch/` и `Архитектура_приложения.docx`.
Презентация клонирует оформление слайдов из «Управления стримами» (иконка, текст слева, скриншот справа).
Унаследованные скрипты форка (capture_stream_shots и т.п.) для текущего UI VKS не нужны.

## Зависимости (один раз)

```bash
pip install playwright python-docx python-pptx pillow imageio imageio-ffmpeg numpy
python -m playwright install chromium
```

## Переиспользуемые скрипты (в этой папке)

| Скрипт | Что делает | Запуск |
|---|---|---|
| `capture_shots.py` | Скриншот каждого раздела из `NAV` → `build/shots/<id>.jpg` (2160×1215). | `python scripts/deliverables/capture_shots.py` |
| `build_video.py` | Видео-обзор `Обзор_приложения.mp4` по массиву `TOUR` (кадры + подписи + H.264). Шаг с полем `shot` снимается с демо-сценой из словаря `SCENES` (так в видео два кадра доски: шаблоны/живые данные и сессии/схемы); встроенный тур поле `shot` игнорирует и доску пользователя не меняет. | `python scripts/deliverables/build_video.py` |
| `gen_xlsx.py` | `Управление_стримами_и_командами.xlsx` через встроенный экспорт приложения. | `python scripts/deliverables/gen_xlsx.py` |
| `build_architecture_doc.py` | `Архитектура_приложения.docx`: общая архитектура, микросервисы и БД. Каталог таблиц и диаграмма БД строятся парсингом миграций `V*.sql` (новые таблицы подхватываются сами). Рисунки — `arch_assets/*.svg`. | `python scripts/deliverables/build_architecture_doc.py` |
| `build_test_docs.py` | `Тестовая документация/Тестовая_документация_..._PRO.docx`: тест-план, тестовые сценарии и тест-кейсы. Кейсы парсятся из реальных тестов — `run_e2e.py` (`case('…')` + разделы `NAV`), backend `@Test`, `analytics-python/tests/*` — поэтому не устаревают. | `python scripts/deliverables/build_test_docs.py` |
| `build_full_kit_docs.py` | Доп. комплект внедрения: быстрый старт, runbook, матрица ролей (стрим/команда), импорт/экспорт, API-справочник, сценарий обучения (таймкоды TOUR), Release Notes из CHANGELOG, markdown-шпаргалка `docs/Шпаргалка_клавиш_и_разделов.md`. | `python scripts/deliverables/build_full_kit_docs.py` |

`capture_shots.py` поддерживает `--only id1,id2`, чтобы переснять только новые разделы.

**Доска** (отдельный блок из 6 слайдов): `capture_board_shots.py` снимает демо-сцены
(`board`, `board_ergo`, `board_tpl`, `board_sess`, `board2`), затем `release_board_slides.py`
обновляет обзорный слайд «Доска — интерактивный бесконечный холст» и пять слайдов за ним
(эргономика, шаблоны, живые данные, сессии, схемы). Оба скрипта идемпотентны — запускайте
их при каждом изменении доски.

## Снимки и демо-данные «Управления стримами и командами»

Все генераторы снимков и видео поднимают в браузере сборки одну и ту же демо-оргструктуру
`stream_demo.DEMO_JS` (2 стрима, 7 команд, фичи с историями, цели PI, зависимости, ROAM, Scrum of Scrums,
System Demo) — данные пользователя не трогаются.

| Скрипт | Что делает |
|---|---|
| `capture_shots.py` | все разделы `NAV` → `build/shots/<id>.jpg` (с демо-стримом) |
| `capture_stream_shots.py` | уровень стрима и оргструктура → `build/shots/s_*.jpg` (обзор, графики, канбан, PI, ROAM, SoS, System Demo) |
| `capture_special_shots.py` | окно входа, пользователи и журнал (на подменённых ответах сервера), помощник, фрагменты разделов, отчёт |
| `capture_board_shots.py` | кадры доски |
| `refresh_images.py` | заменяет снимки во всех `.docx` и в презентации свежими: картинка опознаётся по хэшу (`shot_hashes.json`) |
| `release_v23_streams.py` | главы о стримах и командах в руководствах и описаниях, замены продукта/портов/БД (идемпотентно) |
| `release_v23_slides.py` | слайды уровня стрима, титульный и итоговый слайды (идемпотентно) |
| `release_v212_hgplus.py` | «Гант по иерархии»: масштаб, фильтры, планирование, экспорт; «Гант стрима»; миграция V14 в руководстве администратора и инструкции, слайды, версия (идемпотентно) |
| `release_v213_hglight.py` | «Гант по иерархии»: режимы вида, одна строка инструментов, показатели строкой, легенда по кнопке, фокус, плотность, PPTX по эпикам; PPTX «Ганта стрима» (кадры `s_hglight`, `s_hgfocus`, `s_hgmenu`). Миграций нет. | `python scripts/deliverables/release_v213_hglight.py` |
| `release_v214_kanban_cols.py` | Kanban: перетаскивание колонок для смены порядка (админ); версия 2.14.0 в документах и слайд «Kanban-доски по направлениям» (кадр `kanban.jpg`). Миграций нет. | `python scripts/deliverables/release_v214_kanban_cols.py` |
| `release_v215_wiki.py` | База знаний команды (wiki): пространства, дерево, версии, связи, live-блоки; миграция V15 в админ-гайде и инструкции; версия 2.15.0; слайд и кадр `wiki.jpg`. | `python scripts/deliverables/release_v215_wiki.py` |
| `release_v218_wiki_editor.py` | База знаний: Confluence-лента WYSIWYG, live-виджеты в правке, исходник Markdown, таблица с сеткой размера; версия 2.18.0; обновление слайда и кадра `wiki.jpg`. | `python scripts/deliverables/release_v218_wiki_editor.py` |
| `release_v211_links.py` | раздел «Зависимости на «Ганте по иерархии»» (⇄ межкомандные зависимости), уточнение 17.10, описания, слайд, версия (идемпотентно) |
| `release_v210_stages.py` | раздел «Метки этапов» (и группировка историй под фичами стрима) в руководстве и описаниях, миграция V13 в руководстве администратора и инструкции, слайд, версия (идемпотентно) |
| `release_v29_hgantt.py` | раздел «Гант по иерархии» в руководстве и описаниях, слайд после «Диаграммы Ганта», версия (идемпотентно) |
| `release_v28_profile.py` | глава 23 «Мой профиль», актуальная шапка в главах 1, 2, 14, 17.1, 17.2, 22.1, эндпоинты профиля и миграция V4 в руководстве администратора, миграции в инструкции (идемпотентно) |
| `release_v27_roles.py` | команда управления стрима (лидер, ИТ-лидер, архитектор, ПМ) в руководствах и описаниях, замена RTE, версия (идемпотентно) |
| `release_v26_ux.py` | глава 22 «Навигация, «Мой день» и быстрые действия», раздел «Мой день» в описаниях, версия (идемпотентно) |
| `release_v25_maturity.py` | раздел «Зрелость стрима» в руководствах и описаниях, API голосования, версия (идемпотентно) |
| `release_v24_dashboard.py` | раздел «Дашборд стрима» (вместо «Обзора стрима») в руководстве и описаниях, версия (идемпотентно) |

> **Обязательно при каждом поднятии `APP_VERSION`:** полный пересъём (`capture_shots.py` без `--only` + stream/special/board) → `refresh_images.py` → `build_video.py` → `sync_served_docs.py`. Нельзя обновлять текст документов, оставляя в презентации и видео старые скриншоты.

Полный цикл обновления комплекта:

```bash
python scripts/deliverables/capture_shots.py
python scripts/deliverables/capture_stream_shots.py
python scripts/deliverables/capture_special_shots.py
python scripts/deliverables/capture_board_shots.py
python scripts/deliverables/release_v23_streams.py      # или скрипт следующего релиза
python scripts/deliverables/release_v24_dashboard.py
python scripts/deliverables/release_v25_maturity.py
python scripts/deliverables/release_v26_ux.py
python scripts/deliverables/release_v27_roles.py
python scripts/deliverables/release_v28_profile.py
python scripts/deliverables/release_v29_hgantt.py
python scripts/deliverables/release_v210_stages.py
python scripts/deliverables/release_v211_links.py
python scripts/deliverables/release_v212_hgplus.py
python scripts/deliverables/release_v213_hglight.py
python scripts/deliverables/release_v214_kanban_cols.py
python scripts/deliverables/release_v215_wiki.py
python scripts/deliverables/release_v218_wiki_editor.py
python scripts/deliverables/release_v23_slides.py
python scripts/deliverables/refresh_images.py           # все снимки в docx/pptx → свежие
python scripts/deliverables/gen_xlsx.py
python scripts/deliverables/build_video.py
python scripts/deliverables/build_architecture_doc.py
python scripts/deliverables/build_test_docs.py
python scripts/deliverables/sync_served_docs.py
```

## Документы и презентация (обновление по релизу)

`.docx` (описание, иллюстрированное описание, руководства пользователя и
администратора, инструкция по развёртыванию) и `.pptx` обновляются **точечно**
(`python-docx` / `python-pptx`): для нового раздела добавляется заголовок + абзац
(+ скриншот из `build/shots/` в иллюстрированных документах) и слайд в презентацию,
а строка версии поднимается до текущей `APP_VERSION`.

Шаблон такого обновления под конкретный релиз держите рядом с задачей (пример —
во временной папке сессии): он задаёт для каждого нового раздела заголовок, текст
и файл скриншота, вставляет блок перед нужным якорем и сохраняет документ. При
добавлении раздела копируйте предыдущий скрипт и меняйте только данные нового
раздела — структура вставки не меняется.

## Полный цикл после изменения приложения

```bash
# 1. скриншоты (все или только новые разделы)
python scripts/deliverables/capture_shots.py --only piboard,scope

# 2. документы и презентация — точечным скриптом релиза (см. выше)

# 3. Excel и видео — переиспользуемыми скриптами
python scripts/deliverables/gen_xlsx.py
python scripts/deliverables/build_video.py

# 4. Архитектура приложения (автогенерация из миграций) + ревью руководства администратора
python scripts/deliverables/build_architecture_doc.py   # Архитектура_приложения.docx
#   Руководство_администратора_...docx — вручную: сверить миграции (V1…Vn), число таблиц и REST API

# 4b. Тестовая документация (автогенерация из набора тестов) — папка «Тестовая документация»
python scripts/deliverables/build_test_docs.py          # Тестовая_документация_...PRO.docx

# 4c. Полный комплект внедрения (быстрый старт, runbook, роли, данные, API, обучение, RN)
python scripts/deliverables/build_full_kit_docs.py

# 5. ОБЯЗАТЕЛЬНО: синхронизировать документы для раздела «Support»
#    (приложение отдаёт их из frontend/docs/, а генераторы пишут в корень)
python scripts/deliverables/sync_served_docs.py

# 6. прогнать регрессию и запушить
make test

# 7. ОБЯЗАТЕЛЬНО: синхронизировать Dropbox C:\Users\Андрей\Dropbox\Upravlenie-streamami (/Upravlenie-streamami)
#    текст — Dropbox MCP; бинарные .docx/.pptx/.mp4/.xlsx и полный снимок — git pull в клоне

# 8. ОБЯЗАТЕЛЬНО: обновить локально развёрнутый стек до новой версии
docker compose up -d --build
# в Cloud Agent VM при сломанном bridge:
# docker compose -f docker-compose.yml -f docker-compose.host.yml up -d --build
# проверить http://localhost:8090 — APP_VERSION совпадает с релизом
```

> **Dropbox:** после каждого релиза обновляй `/Upravlenie-streamami` до той же версии, что в GitHub.
> Бинарники и `frontend/docs/` — только через git-клон (MCP их не загружает):
> `powershell -ExecutionPolicy Bypass -File .\scripts\sync_dropbox_clone.ps1`
> затем проверь размер файлов через Dropbox MCP `get_file_metadata`.
> Без этого цикл не завершён (правило владельца, см. `AGENTS.md`).

> **Локальный инстанс:** после каждого релиза пересобери и перезапусти docker-стек и проверь
> http://localhost:8090 на новый `APP_VERSION`. Без этого цикл не завершён.

> **Постоянный набор документов на обновление** (обновляются при каждом изменении приложения):
> руководство пользователя, иллюстрированное описание, описание, инструкция по развёртыванию,
> презентация, видео, Excel, комплект внедрения (`build_full_kit_docs.py`), **Архитектура_приложения.docx** (автоген),
> **Руководство_администратора_…docx** (ручная сверка миграций/таблиц/REST API) и **Тестовая документация**
> (автоген из набора тестов). Архитектура, руководство администратора и тестовая документация в Support не входят
> (корень / «Тестовая документация»); всё из `SUPPORT_DOCS` обязано лежать в `frontend/docs/`.

> **Важно:** раздел «Support» в приложении скачивает документы из `frontend/docs/`
> (список — `SUPPORT_DOCS` в `frontend/index.html`), а не из корня. После любой
> регенерации документов запускайте `sync_served_docs.py`, иначе пользователи
> скачивают устаревшие версии.

> Примечание: временная папка сессии (`scratchpad`) очищается между ходами —
> именно поэтому переиспользуемые генераторы хранятся здесь, в репозитории.

| `release_v230_sprint_cal.py` / `release_v230_slides.py` | Календарь спринтов Q×C, регресс 2.30.0, слайд и штампы версий. | `python scripts/deliverables/release_v230_sprint_cal.py` |
