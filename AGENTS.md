# Конференции ВКС — agent & contributor guide

Отдельное приложение видеокомнат. В меню пользователь видит конференции, доску, «Мой профиль» и «Справку» (FAQ, Support и «Журнал событий»).
Порт **8092**, медиа LiveKit **7893/tcp** и **7894/udp**. TURN **7895/udp** и релей **7896–7903/udp** публикует `docker-compose.turn.yml`. Windows-обновление поднимает только `docker-compose.yml`, чтобы страница на `:8092` открывалась, даже если Docker Desktop не занимает эти UDP-порты. База `vks`, ключ браузера `vksapp:`.
«Управление стримами» остаётся на 8090 и 7891/7892. Репозиторий: github.com/neoandrey1985/VKS.
Dropbox-клон: `C:\Users\Андрей\Dropbox\VKS` (https://www.dropbox.com/home/VKS).

Полиглот-стек:
`frontend/` (самодостаточный SPA на ванильном JS в одном `index.html`),
`backend-java/` (Spring Boot REST API + PostgreSQL, Flyway-миграции),
`analytics-python/` (FastAPI — движок метрик), `nginx` (reverse-proxy),
всё поднимается через `docker-compose.yml`.

Это **форк** «Управления кросс-функциональной командой» (`upstream` = github.com/neoandrey1985/Planirovanie,
точка ветвления — тег `fork-base`) с уровнем «Стрим → Команда»: у каждой команды свои данные.

## Стримы и команды — устройство и правила

- **Схема БД на команду.** Первая команда (`t1`) живёт в `public`, остальные — в `team_<id>`; их миграции —
  те же `db/migration` из базового проекта. Платформенные таблицы (`org_streams`, `org_teams`, `org_memberships`)
  — только в `public`, миграции в `db/platform` (своя история `platform_schema_history`). **Не клади платформенные
  таблицы в `db/migration`** и не занимай там номера версий — они приходят из upstream.
- **Контекст команды:** заголовок `X-Team-Id` (или `?team=`) у `/api/state`, `/api/tasks`, `/analytics/*`;
  доска — `/ws/board?team=`. `AuthInterceptor` проверяет доступ и ставит `TenantContext`.
- **Доступ:** ADMIN — всё; пользователь без назначений — общая роль на всех командах; иначе — максимум из роли
  в команде и роли в её стриме (`OrgService.effectiveRole`, то же в `analytics-python/app/org.py`).
- **Код форка** держи отдельно: `com.planirovanie.org`, `db/platform`, блок «Стримы и команды» в `index.html`.
  Общий код меняй минимально — так `git merge upstream/main` проходит без конфликтов.
- **Уровень стрима** (меню «Стрим»): свои данные — документ стрима (`/api/org/streams/{id}/doc`, локально
  `vksapp:stream:<id>`, в коде `SDOC`, `sdocSave()`); сводки считаются функциями команды (`compute`,
  `sprintRisk`, `sayDo`) по данным каждой команды через `withState()`. Истории фич пишутся в бэклог команды
  (`teamAddTask`), связь — `feature.links`. Роль в стриме: STREAM-назначение; участник команды — только просмотр.
- **Календарь спринтов (вариант C):** `ST.sprintCal` — слоты года Q1–Q4 × C1–C6 (C6 = спринт + I&P), id = `y*100+(q-1)*6+c`, подпись `Q3.C3-2026`.
  Миграция `ensureSprintCal` переносит старые порядковые 1…N во все sprint-поля (tasks, releases.sfrom/sto, ритуалы…).
  Порядок и диапазоны — через `scOrd`/`scInRange`/`sprintNext`; не считай даты как `(s-1)*14` от порядкового номера.
- **Фронтенд:** данные команды — ключ `stKey()` (`vksapp:<id>`), данные-«базы» команды — `tkey()`;
  не пиши `localStorage('vksapp…')` напрямую. Смена команды — только `switchTeam()`.
  Меню — `conferences`, `board`, `profile`, `faq`, `support`, `audit`. Остальные экраны в DOM не попадают в NAV.

Подводные камни:
- Hibernate выбирает схему при **открытии** сессии: не переключай `TenantContext` внутри `@Transactional`
  (`OrgService` специально без транзакции; используй `TenantContext.callAs`).
- Тесты (H2, без Flyway) создают схему команды копией `public` (`SCRIPT NODATA`); путь PostgreSQL+Flyway
  проверяет только CI-шаг «Stack smoke test» (создание команды на живом стеке).
- `migrate()` добавляет демо-эпики только при наличии демо-задачи `T-01` — пустые команды остаются пустыми.
- Миграции `db/migration` с V13 — собственные (проекты развиваются раздельно, merge из upstream не делается);
  они применяются и к public, и к схеме каждой команды (V13 — `tasks.stages`, `params.stage_roles`;
  V15 — `wiki_spaces` / `wiki_pages`, база знаний команды: пространства → дерево → версии → связи с бэклогом;
  V16 — класс обслуживания и ворота на `tasks`, политика колонок на `boards`, класс ROAM на `risks`,
  вердикты спринт-ревью в `sprint_reviews`. Уверенность в PI хранится в документе стрима, не в таблице команды;
  V17 — `meetings`: комната ритуала команды (провайдер, ссылка, ведущий, записи спринтов). Комната PI лежит
  в документе стрима. Видео в приложении — сервис `livekit` (сигналинг `/rtc`, медиа 7893/tcp и 7894/udp; 7891/7892 оставлены «Управлению стримами», 7881/7882 — «Планированию»);
  имя комнаты включает id команды или стрима;
  V18 — раздел «Конференции»: `conf_rooms` (сохранённые и четырёхчасовые комнаты команды) и `conf_prefs` (вход: микрофон, камера, фон);
  V19 — `meetings.extra` и `conf_rooms.extra`: повестка, пароль, вебинар, план, чат и протокол комнаты. Комната PI по-прежнему в документе стрима.
  ВКС дэйли/груминга/демо/ретро открывают ту же комнату команды, PI — комнату стрима).
- «Мой профиль»: привязка учётной записи к участнику — `public.app_users.member_name` (платформенная миграция V4,
 одна на все команды); `PUT /api/auth/me` и `/api/auth/me/password` доступны любой роли (свой профиль).
 Доменный вход (LDAP и опционально Kerberos) — платформенная миграция V5 (`auth_provider`, `external_dn`):
 группы каталога задают глобальную роль, назначения стрим/команда остаются в `org_memberships`, пароль доменной
 учётки в приложении не меняется.
 Регистрация с окна входа — платформенная миграция V6 (`app_users.email`): заявка создаёт неактивную учётку,
 войти можно после подтверждения администратора.

Перенос исправлений из базового проекта: `git fetch upstream && git merge upstream/main`
(или `git cherry-pick <sha>`), затем `make test`.

## Build / run

```bash
make up            # собрать и запустить весь стек на http://localhost:8092, с портами TURN
make build         # только собрать образы
docker compose -f docker-compose.yml -f docker-compose.turn.yml down
```

Локальный предпросмотр только фронтенда: `python -m http.server 4190 --directory frontend`.

## Test — регрессия по всему функционалу

Один прогон покрывает всё приложение. **Запускай перед каждым коммитом; CI гоняет то же на каждый push/PR.**

```bash
make test            # Java (Spring Boot + H2) + Python + frontend e2e — полная регрессия
make test-java       # backend:  cd backend-java && mvn -B -ntp test   (MockMvc, H2)
make test-python     # analytics: python analytics-python/tests/test_compute.py
make test-frontend   # frontend:  python tests/frontend/run_e2e.py     (Playwright, всё приложение)
```

- **Frontend e2e** — [`tests/frontend/run_e2e.py`](tests/frontend/run_e2e.py): поднимает статический сервер,
  запускает headless Chromium, проверяет метрики, EDA, экспорт Excel/PPTX (в т.ч. регресс на «битый файл»),
  Kanban, релизы, доску, миграции и права. См. [`tests/frontend/README.md`](tests/frontend/README.md).
- **Backend** запускается в песочнице только через `mvn -o test` (MockMvc); живой Tomcat/RANDOM_PORT в песочнице
  не стартует — не полагайся на него в тестах.

## Правило: новый функционал → автотесты (обязательно)

Любой PR, добавляющий или меняющий поведение, обязан обновить тесты в том же изменении:

1. **Новый раздел приложения** (пункт в `NAV` в `frontend/index.html`) покрывается **автоматически** —
   smoke-цикл в `run_e2e.py` сам обнаруживает все разделы из `NAV` и проверяет, что каждый рендерится без
   ошибок консоли. Отдельный код теста писать не нужно.
2. **Новая логика** (расчётный путь, экспорт, автоматизация, новая модель данных, серверный эндпоинт) требует
   **отдельного теста**:
   - фронтенд — добавь блок `case('<область>: <поведение>', t_fn)` в `run_e2e.py` по образцу соседних;
     проверяй форму данных и диапазоны, а не точные значения демо-данных, чтобы тест не «краснел» при смене seed;
   - backend — добавь тест в `backend-java/src/test/...` (MockMvc);
   - analytics — расширь `analytics-python/tests/`.
3. Прогони `make test`. Красный тест — блокер, чинится причина, а не тест.

Регрессия по определению покрывает весь функционал: `make test` — это и есть регрессионный набор.

## Правило: документация и презентация (обязательно)

Любой PR, который поднимает `APP_VERSION` или меняет то, что видит пользователь, в **том же изменении** обновляет комплект **только про «Конференции ВКС»**. Файлы `*_Управление_стримами*` в Support и корне не держим.

1. **Документация.** Снимки UI → схемы → docx: `capture_vks_shots.py` → `build_architecture_doc.py` → `build_vks_docs.py` → `*_Конференции_ВКС.docx` (в т.ч. иллюстрированное описание со скриншотами), шпаргалка, руководство администратора; `Архитектура_приложения.docx` со схемами. Support — без импорта/экспорта, Excel и видео планирования.
2. **Презентация.** `build_vks_pptx.py` — оформление как у «Планирования»/стримов (иконка, текст, скриншот). Затем `sync_served_docs.py`.

Цикл — [`scripts/deliverables/README.md`](scripts/deliverables/README.md). Dropbox MCP не загружает `.docx`/`.pptx`: после merge их забирает клон Windows (`update_windows.ps1` или `sync_dropbox_clone.ps1`).

## Code style / соглашения

- Фронтенд — единый `frontend/index.html` (без сборки): правь его напрямую. Разделы = группы в `NAV`,
  контейнеры `#v_<id>`, рендер через `views()`/`setView()`; вся запись данных проходит через `save()`
  (гейт `PERM.canEdit`). Версия — `APP_VERSION`, история — `CHANGELOG` (голова changelog обязана совпадать с версией; это проверяет тест).
- Помощник (чат-бот) **самообучается**: его база знаний (`buildKB()` в IIFE чата) строится на каждой загрузке
  из самого приложения — `NAV` (разделы/блоки), живые `h1`/`.lede` каждого `#v_<id>`, массив `TOUR` и `CHANGELOG`.
  Поэтому новый/переименованный раздел и изменённое описание попадают в ответы помощника **автоматически**, без
  правок бота. Чтобы раздел хорошо находился по синонимам, добавь ключевые слова в карту `AKA`; живые метрики
  раздела — отдельным `if(/regex/)` в `reply()` выше секционного фолбэка. Покрытие всех разделов из `NAV`
  проверяет e2e-тест `assistant: knows every NAV section` (через хук `window.assistantAsk`/`assistantKB`).
- После изменения приложения в том же PR обнови документацию и презентацию — правило выше.
- **Обязательно синхронизируй Dropbox** `C:\Users\Андрей\Dropbox\VKS` (облачный путь `/VKS`,
  https://www.dropbox.com/home/VKS) после каждого релиза/обновления — в том же цикле, что и документы.
  Релиз не завершён, пока Dropbox не совпадает с выпущенной версией.
  Папка — git-клон (`origin` → `github.com/neoandrey1985/VKS`). Первый раз:
  `cd C:\Users\Андрей\Dropbox && git clone https://github.com/neoandrey1985/VKS.git VKS`.
  - **Текст** (`frontend/index.html`, тесты, скрипты, `AGENTS.md`, …) — через Dropbox MCP (`delete` + `create_file`), без отдельного подтверждения.
  - **Бинарники** (`.docx`/`.pptx`/`.mp4`/`.xlsx`) и **`frontend/docs/`** — Dropbox MCP их не загружает.
    Автоматически: workflow `.github/workflows/dropbox-binaries.yml` + секрет `DROPBOX_ACCESS_TOKEN`
    (скрипт `scripts/sync_dropbox_binaries.sh`). Запасной путь на Windows:
    `powershell -ExecutionPolicy Bypass -File .\scripts\sync_dropbox_clone.ps1`
    (или `git fetch origin && git reset --hard origin/main`).
  - После sync **проверь** через Dropbox MCP `get_file_metadata`: размер
    `/VKS/frontend/docs/…` (pptx/mp4) должен совпасть с файлами в репозитории.
- **Обязательно обновляй локально развёрнутое приложение** до только что выпущенной версии в том же цикле:
  пересобери и перезапусти стек (`docker compose -f docker-compose.yml -f docker-compose.turn.yml up -d --build`), убедись что UI на
  http://localhost:8092 отдаёт новый `APP_VERSION`. Релиз не завершён, пока локальный инстанс не обновлён.
  В Cloud Agent VM, если bridge между контейнерами не работает:  
  `docker compose -f docker-compose.yml -f docker-compose.host.yml up -d --build`.
- Ветка по умолчанию — `main`; CI обязателен к прохождению до merge.
