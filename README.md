# Aseprite Live MCP — Phase 1

Python MCP-сервер управляет открытым Aseprite через локальное Lua-расширение. Внутренней LLM и телеметрии нет.

## Состояние

Реализованы stdio MCP, аутентифицированный loopback WebSocket, состояние документов, создание/открытие, активация, безопасное сохранение новой копии, RGB-рисование, PNG ImageContent, Undo/Redo. Работает один клиент с одним редактором. Это MVP, не реализация всех этапов PLAN.md.

Испытано на Windows, Aseprite 1.3.18.6 / API 41, Python 3.14.9, MCP SDK 2.3.0. Зависимости зафиксированы в uv.lock.

## Установка

Из корня проекта в PowerShell:

```powershell
uv --cache-dir .uv-cache sync
.\scripts\install.ps1
```

Установщик копирует собственное расширение в `%APPDATA%\Aseprite\extensions\aseprite-live-mcp`, ограничивает ACL файлов с токеном текущим пользователем и добавляет `aseprite_live` через `codex mcp add`. После обновления расширения нужен перезапуск Aseprite. Сохраните свою работу до перезапуска. В Codex откройте новый чат для обнаружения новых MCP-инструментов.

В этой рабочей установке использован порт **9879**. Для повторной установки с той же конфигурацией:

```powershell
.\scripts\install.ps1 -Port 9879
```

Сервер запускается клиентом по stdio; вручную держать Python-процесс не нужно. Если нет Aseprite-соединения, `ping` возвращает `connected=false`. Не запускайте одновременно smoke script и клиент на одном порту.

Для другого MCP-клиента: command — абсолютный путь `.venv\Scripts\python.exe`, args — `-m aseprite_mcp.server`; env `PYTHONPATH` — абсолютная папка `src`, `ASEPRITE_MCP_ROOT` — разрешённая папка ресурсов, `ASEPRITE_MCP_PORT` — порт, совпадающий с extension/config.lua. JSON `mcpServers` и Codex TOML — разные клиентские форматы.

## Инструменты и использование

`ping`, `request_status`, `get_editor_state`, `create_sprite`, `set_active_sprite`, `open_sprite`, `close_sprite`, `save_sprite`, `draw_pixels`, `draw_grid`, `batch_draw`, `get_canvas_preview`, `undo`, `redo`.

Сначала читать state. `sprite_id` — непрозрачный числовой handle текущего MCP-процесса и editor session, не нативный Sprite.id. Для изменения передать `expected_revision`; взять новую revision из результата. После перезапуска редактора перечитать state. Имена слоёв не служат ID; MVP использует индекс корневого растрового слоя и номер кадра с 1.

`draw_grid`: строки символов + legend вида `{"r":"#ff0000ff"}`. Точка пропускает пиксель; `replace_transparent=true` стирает. Цвета всегда `#RRGGBBAA`. `batch_draw`: pixel, line, rectangle, ellipse, erase; операции применяются одним Undo. Координаты с 0; выход за холст отклоняется целиком.

Сохранение **всегда создаёт новую копию**, не меняет filename/modified flag открытого документа. Поэтому `close_sprite` может отказать даже после save-copy; сохранённый результат уже находится на диске. Функции discard/overwrite намеренно отсутствуют. Пользовательские файлы не перезаписываются.

При `OUTCOME_UNKNOWN` не повторять рисунок: `request_status` показывает неизвестные и недавние запросы. До разрешения неизвестного запроса новые мутации блокируются; чтение state доступно. Сервер не обещает exactly-once после перезапуска процесса.

## Проверки

```powershell
$env:PYTHONPATH = "$PWD\src"
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\ruff.exe check src tests scripts
.venv\Scripts\ruff.exe format --check src tests scripts
```

На машине с ограничением loopback sandbox сетевые тесты нужно запускать с доступом к localhost. Тесты Python охватывают raster validation, файловые пути, no-clobber, настоящий WS handshake/reconnect/timeout, stale session и реальный stdio MCP. Lua-тест запускает установленный Aseprite **batch** и проверяет Undo/Redo, prevalidation, cel offset, off-canvas preservation, opacity revision и отказ linked-cel.

Отдельное GUI-испытание (создаёт собственные новые спрайты и файлы):

```powershell
$env:ASEPRITE_MCP_PORT = '9879'
.venv\Scripts\python.exe scripts\live_smoke.py
```

Выполнен реальный GUI→MCP цикл рисования/Undo/Redo/PNG/save/reopen с отказом stale revision и overwrite. PNG получен стандартным ImageContent через SDK-клиент, сохранён и визуально открыт агентом. Затем отдельный установленный Codex CLI 0.166.0 вызвал get_editor_state и get_canvas_preview, получил image-блок и описал зелёный блок сверху справа и синий ниже слева. Красную метку модель пропустила; поддержка изображений подтверждена, полнота художественной оценки не гарантируется. Для теста были разрешены только два читающих инструмента; глобальные approval-настройки не ослаблялись. В текущем чате новые инструменты ещё не появились — откройте новый чат.

## Ограничения MVP

## Phase 2 — первый проверенный блок

`batch_draw` дополнен `polygon`/`path` (points в координатах холста) и `runs` (каждый `[x,y,length]`). `draw_texture` создаёт checker, brick, gradient и Bayer dither строго из переданной палитры.

`edit_sprite(sprite_id, expected_revision, operations)` выполняет до 128 allowlisted операций: create_layer/create_group, update_layer (name/opacity/visible/stack_index/parent/blend), delete_layer, set_palette, select/deselect, transform, replace_color, flood_fill. Операции выполняются последовательно в одной транзакции документа; индексы корневых слоёв нужно перечитывать после структурных изменений. Внутренние слои групп пока не являются targets.

Трансформации: горизонтальное/вертикальное отражение и поворот квадратной области на 90°. `replace_color` действует в заданном прямоугольнике. `flood_fill` заполняет компоненту от его верхнего левого угла, оставаясь внутри переданного прямоугольника. Они не используют выделение как маску. Цвета — `#RRGGBBAA`. Selection — UI-состояние: восстанавливается при неуспешном пакете, но собственный Undo выделения не обещается; Undo/Redo относится к документу.

Тесты новых операций выполнены в настоящем Aseprite batch; это не отдельный GUI smoke Phase 2. Для загрузки обновлённого расширения сохраните свою работу и перезапустите Aseprite.

**Phase 2 ещё не закрыт целиком:** duplicate/merge и полноценная адресация вложенных слоёв, clipboard/copy/paste/scale, indexed/grayscale, remap/reduce/extract palette, произвольные маски, outline/shading и GUI-испытания остаются следующими задачами.

### Сохраняющиеся ограничения

- RGB и обычные редактируемые корневые слои; linked cels отвергаются, чтобы не менять соседние кадры. Indexed/grayscale, группы как targets, tilemap и новые animation tools — следующие этапы.
- Холст максимум 2048×2048; 512 операций и 262144 развёрнутых пикселей на batch; WS 4 MiB. Превью максимум 2048 по стороне и scale 1..16.
- Revision вычисляется по fingerprint изображений, cels, слоёв, длительностей и палитры. Это не полный номер всех UI-изменений (например, выделений); рисование MVP не использует выделение.
- Кеш ответов Lua ограничен 256 записями, без долговременного журнала и TTL. Строгий общий бюджет всех открытых документов и automatic cleanup/quotas ещё не реализованы.
- Loopback и токен защищают от случайных клиентов; враждебный процесс того же пользователя и подмена сервера вне модели защиты.
- Удаление пока вручную: `codex mcp remove aseprite_live`, затем убрать только папку собственного расширения. Скрипт uninstall, doctor, discovery и release packaging относятся к Phase 7.

Проектные решения: ARCHITECTURE.md, дорожная карта: PLAN.md, журнал исполнения: docs/PHASE1.md. Код написан заново; чужой код не включён.
