# Aseprite Live MCP

Локальный stdio MCP-сервер управляет открытым Aseprite через аутентифицированное Lua WebSocket-расширение. Реализованы live-редактирование, анимация, визуальная обратная связь, checkpoints и отдельный художественный skill. Phase7 добавляет self-contained пакет, installer, doctor и uninstall. Проверки релиза — [docs/PHASE7.md](docs/PHASE7.md), изменения — [release notes](docs/RELEASE_NOTES.md). Внутренней LLM и телеметрии нет. Собственный код — MIT; Aseprite не входит в поставку.

## Установка

Проверено: Windows, Aseprite 1.3.18.6 / API 41, Python 3.14.9, MCP SDK 2.3.0. Нужны законно установленный Aseprite, [uv](https://docs.astral.sh/uv/getting-started/installation/) и native Codex CLI в PATH (для регистрации). Python3.14.9 устанавливает uv. Python3.12+ заявлен, локально проверена3.14.9; hosted CI пока не запускался.

```powershell
.\scripts\install.ps1 -Port 9896
.\scripts\doctor.ps1
# С открытым Aseprite: handshake/state и PNG активного документа
.\scripts\doctor.ps1 -Live -Preview -Timeout 30
# Удалить только принадлежащие установке компоненты и runtime
.\scripts\uninstall.ps1
```

Команды выполняются из корня checkout или распакованного Windows zip. Zip использует вложенный wheel; checkout собирает его через uv. Runtime/manifest по умолчанию в `%LOCALAPPDATA%\aseprite-live-mcp`, assets в его `assets`, extension в `%APPDATA%\Aseprite\extensions\aseprite-live-mcp`, skill в `~/.agents/skills/aseprite-pixel-art`. Installer ограничивает ACL token/config текущим пользователем и регистрирует только `aseprite_live`. После установки сохраните свою работу и перезапустите Aseprite; запросы доступа разрешите в самом редакторе. Для обнаружения tools откройте новый чат Codex.

Python запускается клиентом по stdio, отдельный daemon не нужен. Поддерживается один клиент и один редактор; не запускайте smoke/doctor Live одновременно с клиентом на том же порту. Существующая checkout-установка предыдущих фаз использовала `.runtime/assets` и порт9896; installer откажется затирать не принадлежащий manifest target. Для неё сохраняйте прежние пути или используйте отдельный профиль. Не запускайте несколько install в одни каталоги одновременно.

Пути/порт задаются `-Workspace 'C:\Art\Assets' -StateDirectory 'C:\Tools\AsepriteMCP' -AsepriteUserDirectory 'C:\Art\AsepriteProfile' -Port 9917`. Исполняемый файл: `-AsepriteExe 'C:\Program Files (x86)\Steam\steamapps\common\Aseprite\Aseprite.exe'`; без него используются registry/Steam libraryfolders. Custom profile должен использоваться и при запуске редактора: `$env:ASEPRITE_USER_FOLDER='C:\Art\AsepriteProfile'`. `-NoRegister` и `-NoSkill` подходят для первой установки; при переустановке нельзя молча отказаться от уже управляемых компонентов — сначала uninstall.

Doctor без Live проверяет локальную конфигурацию/ресурсы/версии/доступ/CLI, не создаёт token и не меняет документы. GUI/PNG тогда not_run. Uninstall сохраняет assets, checkpoints, token в workspace и изменённые/посторонние файлы; partial требует проверки отчёта. Изменённый runtime автоматически не исполняется и не удаляется. uv cache/logs сохраняются. Не удаляйте assets ради исправления установки.

Ошибки: `PORT_IN_USE` — освободите порт собственного клиента или выберите другой с переустановкой config; `UNMANAGED_INSTALL_DESTINATION`/`MODIFIED_OWNED_FILE` — проверьте существующие файлы/backup, автоматическая перезапись запрещена; `REGISTRATION_NOT_OWNED` — изменённая запись Codex сохранена; `No authenticated GUI handshake` — проверьте профиль, перезапуск Aseprite и его native prompt. `OUTCOME_UNKNOWN` не означает rollback и не разрешает повтор рисунка.

Для другого MCP-клиента установите с `-NoRegister`, затем настройте stdio `command` на `<StateDirectory>\runtime\Scripts\python.exe`, `args` на `["-m","aseprite_mcp.server"]`, `env` на `ASEPRITE_MCP_ROOT=<Workspace>` и `ASEPRITE_MCP_PORT=9896`. Токен клиенту передавать не нужно. Ручная установка пакета в собственный venv: `uv pip install --python <python.exe> --require-hashes -r requirements.lock`, затем `uv pip install --python <python.exe> --no-deps <wheel>` и `<python.exe> -m aseprite_mcp.install install --workspace <assets> --profile <profile> --manifest <install.json> --no-register --no-skill`. Для удаления используйте тот же manifest; PowerShell управляет runtime только если он создан им.

Локальная сборка: `scripts/build-release.ps1 -OutputDirectory dist/release-0.1.0`. Проверяйте SHA256SUMS перед передачей архива. Публичная публикация в GitHub/PyPI отдельно не выполняется.

Клиентские форматы JSON mcpServers и Codex TOML различаются; используйте stdio command/args/env из install manifest и руководство конкретного клиента.

## Инструменты и адресация

| Инструменты | Назначение |
| --- | --- |
| ping, request_status, get_editor_state | Связь, восстановление ответа и текущее состояние |
| get_staging_status, cleanup_staging | Квоты private staging и очистка только завершённых jobs |
| create/open/set_active/close/save_sprite | Документы и сохранение новой копии |
| draw_pixels, draw_grid, batch_draw, draw_texture | Компактное рисование и текстуры |
| edit_sprite | Транзакционные операции со слоями, пикселями, палитрами и выделениями |
| get_canvas_preview, get_pixel_data | MCP PNG ImageContent и точные RGBA-пиксели cel |
| get_palette, extract_palette, generate_palette_ramp | Палитры, статистика цветов и генерация RGBA ramp |
| undo, redo | История целевого документа |
| get_animation, edit_animation, set_active_frame | Кадры, миллисекунды, linked cels, теги и направления |
| get_contact_sheet, compare_frames | Подписанный обзор и точная RGBA-разница кадров |
| export_animation | Новая папка с PNG sequence / GIF / sheet / Unity bundle / native tileset |
| analyze_sprite, detect_visual_issues | Наблюдаемые метрики и явно эвристические кандидаты дефектов |
| create/list/restore/compare_checkpoints | Версии, целостность, selection sidecar и восстановление новым документом |

Сначала читать state. `sprite_id` — handle MCP-процесса и editor session, не нативный Sprite.id. Для изменения нужен `expected_revision`; новую revision берите из результата. После перезапуска клиента/редактора перечитайте state. State возвращает дерево `layers`, вложенные `children` и `layer_id` UUID. UUID адресует слой при переименовании и перестановке. Старый `layer` — индекс корневого слоя — сохранён; после структурных изменений перечитывайте индексы. Кадры с 1, координаты с 0, прямоугольники x/y/width/height.

## Художественный skill и примеры (Phase 5)

Skill: [skills/aseprite-pixel-art/SKILL.md](skills/aseprite-pixel-art/SKILL.md). Проектный AGENTS.md направляет художественные задачи к нему; installer также может установить bundled skill в отдельный каталог. Craft/workflows/checklist/evidence вынесены в references. MCP остаётся детерминированным редактором; художественные решения принимает подключённый агент. Релизный повтор knight workflow из установленного пакета — [examples/phase7/knight](examples/phase7/knight).

Семь реальных испытаний: sword32, knight64, walk8, attack6, dungeon16tiles, ten items, fire8. У каждого сохранены черновик и **три содержательных прохода после просмотра фактических MCP изображений**, editable sources и экспорты. [Галерея и файлы](examples/phase5/iron-ember/README.md), [отчёт/метрики](docs/PHASE5.md), [журнал21 улучшения](docs/phase5-iterations.json). Всего344 настоящих MCP calls; JSON bytes и latencies измерены, model tokens unavailable. Никакого offline PNG renderer вместо MCP не использовалось.

Итоговый knight/source.aseprite содержит15 кадров с idle/walk/attack tags. Unity bundle сохраняет64×64 и pivot(0.5,0.09375); engine import/playback не проверялись. Оценки читаемости/палитры/целостности — субъективные3–4/5 с основаниями и оставшимися недостатками. Phase6 perf/stability выполнена:91 tests,100 WS fake-editor cycles и10 native GUI cycles; детали и ограничения — docs/PHASE6.md.

## Визуальная обратная связь (Phase 4)

`get_canvas_preview` сохраняет прежние frame/scale и добавляет layer_id (слой или группа), crop={x,y,width,height}, background=alpha/checker/contrast и optional expected_revision. Координаты crop — от верхнего левого угла холста. Изолированное превью сохраняет source visibility, blend modes и opacity; остальные ветви скрываются только на временной копии. Для копии действует консервативный лимит native image allocations 256MiB. Скрытый слой остаётся скрытым.

PNG по path полностью совпадает с ImageContent, включая масштаб и подложку. Cache key включает session handle, revision, frame, layer_id, crop, background и scale. Изменения пикселей, палитры, visibility, selection, Undo/Redo меняют revision; выбор другого frame даёт другой ключ. response.cache_hit сообщает использование кэша. В `.visual-cache` удерживается до 32 собственных PNG / 64MiB, старые удаляются по времени использования; после restart ключи пересоздаются, файлы остаются доступны до retention. Старые `.previews` от contact sheet/Phase 3 в эту квоту не входят.

`analyze_sprite` возвращает наблюдения: RGBA histogram (32 частых цвета), alpha coverage, threshold silhouette bbox/centroid/perimeter, 4-connected components и exact-RGBA clusters (64 крупнейших). Контраст считается между RGB top32 свотчей по sRGB luminance без alpha compositing; это не оценка доступности или художественного качества. Максимум 262144 анализируемых пикселя; используйте crop. Координаты результата локальны к crop; source.crop показывает смещение на холсте.

`detect_visual_issues` возвращает **кандидаты**, а не подтверждённые ошибки: компоненты/цветовые кластеры по 1..2 пикселя и совпадающие ступенчатые границы соседних цветовых runs. Намеренные блики, текстуры, частицы и геометрия тоже могут попасть в список. До 128 кандидатов с bounds/координатами, caveat и low confidence; пропуски возможны. Инструмент ничего не исправляет автоматически.

## Checkpoints и version diff

`create_checkpoint(sprite_id,expected_revision)` записывает новый atomic bundle в `.checkpoints`: document.aseprite, preview.png захваченного кадра, selection.json с точной маской и metadata.json (schema, timestamp, source state/revision, frame/layer path, animation/palettes, SHA-256 файлов, сведения восстановления). Исходный документ сохраняет filename/modified/Undo. Если source не активен, frame/layer context явно помечен default_first_frame_layer (1-й кадр/1-й root layer).

Retention глобальна для workspace: **8 checkpoints / 128MiB**, старые валидные bundles удаляются первыми; ответ содержит evicted IDs. Слишком большой новый checkpoint не вытесняет прежние. `list_checkpoints` работает после restart и показывает quota/recovery errors. Невалидные bundles сохраняются и блокируют создание новых до восстановления целостности; не удаляйте пользовательские assets ради очистки. Удаление выполняется только для проверенных собственных каталогов внутри `.checkpoints`, symlinks/junctions отвергаются.

`restore_checkpoint(checkpoint_id)` проверяет hashes/schema/selection и открывает **новый несохранённый sprite**, восстанавливая маску и захваченный frame/layer context. История Undo не восстанавливается. Текущий пользовательский документ не заменяется и не закрывается. Только собственный промежуточный документ закрывается; при неизвестном исходе staging сохраняется для выяснения результата. Завершившиеся bridge errors очищают staging новых Phase 4 операций.

`compare_checkpoints(a,b)` сравнивает PNG **захваченных кадров** и отдельные geometry/layers/animation/palettes/selection/context metadata. Возвращает ImageContent и change summary, включая номера сравниваемых кадров. Прочие кадры попиксельно не сравниваются; file_bytes_differ не считается доказательством видимого изменения. Размер union diff — до 1M пикселей.

## Анимация и экспорт (Phase 3)

`edit_animation(sprite_id, expected_revision, operations)` объединяет 1..128 операций в один Undo. `create_frame(frame)` вставляет пустой кадр перед указанным индексом (count+1 — в конец); `duplicate_frame(frame)` копирует исходный кадр сразу после него; `delete_frame(frame)` не допускает удаления последнего кадра. `set_duration(frame,duration_ms)` принимает 1..65535 мс. После вставки/удаления используйте новый список frames из ответа: постоянные frame handles не обещаются.

`set_tag(name,from_frame,to_frame,direction,repeats)` создаёт или обновляет единственный тег с этим именем. `delete_tag(name)` удаляет его. Направления: forward, reverse, ping_pong, ping_pong_reverse. Диапазоны включительные, с 1. Дубликаты имён тегов отклоняются как неоднозначные. Изменения тегов участвуют в revision.

`get_animation` возвращает длительности, теги и связи cels. Структурные операции отклоняют заблокированные слои; пиксельная запись в linked cel остаётся запрещена. `set_active_frame` явно активирует документ и кадр; `get_canvas_preview(frame=...)` читает переданный кадр независимо от активного.

`get_contact_sheet` показывает подписи кадр/мс и шахматную подложку. `compare_frames` возвращает ImageContent и точные changed_pixels/alpha_changed_pixels/bounds; RGB под alpha=0 не считается видимой разницей. Это сравнение пикселей, не оценка качества движения.

Пример экспорта: `export_animation(sprite_id, expected_revision, path="exports/walk-v1", format="unity", tag="walk", columns=4)`. path — **новая папка** внутри workspace. Все файлы публикуются одним rename каталога без перезаписи; атомарные bundles поддерживаются на Windows. Форматы: png (последовательность), gif, sprite_sheet, unity (sheet.png + manifest.json), tileset (sheet.png + aseprite.json через native ExportSpriteSheet).

Без tag можно передать from_frame/to_frame и direction. Manifest хранит исходные номера/длительности, loop_range, последовательность playback и теги. Sheet не обрезает кадры, сохраняет пустые и прозрачные области. rect использует верхнее левое начало, unity_rect — нижнее левое. pivot_x/y по умолчанию 0.5/0.5, нормализован от нижнего левого угла; Unity importer не поставляется и импорт в движок не проверен.

GIF имеет порог alpha=128, до 255 видимых цветов на кадр и длительности, округлённые вниз до 10 мс (минимум 10). Manifest сохраняет исходные длительности и фактическую последовательность gif_durations_ms. Одинаковые соседние GIF-кадры могут объединяться кодировщиком. gif_loops=0 означает бесконечный цикл, n — n дополнительных повторов. Этот параметр задаётся явно и не вычисляется из нестандартной семантики Aseprite tag.repeats; исходное repeats сохраняется в manifest.

Tileset: поддержан один tileset, связанный с tilemap-слоем (возможны несколько слоёв того же tileset). Несколько разных связанных наборов, frame/tag options и превышение бюджета отклоняются. Native export подтверждён batch-тестом; GUI gate покрывает остальные четыре формата.

Снимки и sheet ограничены 16M пикселей, кадры — 256, сравнение — 1M пикселей, contact scale — 1..8. При OUTCOME_UNKNOWN staging сохраняется для выяснения результата; private staging имеет admission32 jobs/512MiB reserved-or-observed bytes; get_staging_status/cleanup_staging сохраняют unknown/foreign/legacy файлы. Это не общая квота всех экспортов и не OS hard quota.

## Рисование и цвета

Цвета — `#RRGGBBAA`. `draw_grid` принимает строки и legend вроде `{"r":"#ff0000ff"}`. Точка пропускает пиксель; `replace_transparent=true` стирает. Выход за холст отклоняет весь запрос. `batch_draw` поддерживает pixel, line, rectangle, ellipse, erase, polygon, path, runs. Polygon/path: points в координатах холста; runs: `[x,y,length]`.

`draw_texture`: checker, brick, gradient, Bayer dither строго из переданной палитры. Все drawing tools поддерживают `layer_id` и `respect_selection`. При respect_selection изменяются только выбранные пиксели; пустое выделение не означает весь холст.

`create_sprite` поддерживает color_mode=rgb/indexed/grayscale и необязательную palette. Indexed получает прозрачный/чёрный/белый default; индекс 0 custom-палитры должен быть прозрачным. Запись indexed выбирает ближайшую видимую RGBA-запись; alpha=0 — transparentColor. Grayscale использует яркость и alpha. Упакованный RGBA не записывается как индекс.

## edit_sprite

operations — типизированный массив из 1..128 операций. Изменения документа объединяются в одну транзакцию/Undo. Ошибка откатывает документ, выделение и приватный clipboard; прежний активный документ восстанавливается. Нет выполнения Lua или произвольного app.command.

| kind | Поля и поведение |
| --- | --- |
| create_layer / create_group | name, необязательный parent_id или корневой parent |
| update_layer | layer_id/layer, name, opacity, visible, stack_index, parent_id/parent, blend |
| delete_layer / duplicate_layer | layer_id/layer; duplicate допускает name и рекурсивно копирует группу |
| merge_down | Сливает обычные соседние растровые слои одной группы через официальный MergeDownLayer |
| set_palette | colors; меняет свотчи, не remap индексов. Не допускает потерю используемых indexed-индексов |
| remap_colors | mapping: точные RGBA source→destination по всем cels; shared image обрабатывается один раз |
| reduce_colors | colors: nearest-RGBA сокращение всего документа до заданной палитры с сохранением прозрачности |
| select / deselect | Прямоугольник или очистка выделения |
| select_mask / move_selection | rows из x/точек, x/y — начало маски; dx/dy — новая позиция начала маски, без перемещения пикселей |
| copy / paste | copy: исходный прямоугольник; paste: x/y. Clipboard — неизменяемый внутренний RGBA-снимок |
| move / scale | Исходный прямоугольник; dx/dy — destination (по умолчанию исходная позиция); scale: target_width/target_height |
| transform | mode: flip_horizontal/flip_vertical/rotate_cw/rotate_ccw; поворот 90° меняет ширину/высоту |
| flood_fill | Компонента от верхнего левого угла переданного прямоугольника, внутри его границ |
| replace_color | source_color и color в прямоугольнике; точное source-сопоставление |
| outline | color; внешний 4-связный контур прозрачных пикселей внутри области |
| shade | colors от тёмного к светлому, direction=left/right/up/down — сторона света; только непрозрачные пиксели |
| mirror | axis=horizontal/vertical; копирует левую/верхнюю половину на противоположную |

Пиксельные операции используют layer_id/layer и frame (default 1). Scale — nearest-neighbor; destination целиком помещается на холсте. Move/scale очищают исходную область и размещают снимок, сохраняя исходные off-canvas пиксели cel. Paste заменяет пиксели прямоугольника, включая прозрачные; отверстия маски clipboard оставляют destination неизменным.

respect_selection для copy/move/scale/transform захватывает исходную маску и переносит её с содержимым. Для paste/draw/fill/replace/outline/shade/mirror маска ограничивает destination. Глобальные remap/reduce не принимают этот флаг. Selection — UI-состояние: восстанавливается при неуспешном пакете, но собственный Undo выделения не обещается.

Учитываются заблокированные предки/потомки. Reference/tilemap/background отвергаются как цели растрового редактирования. Background можно читать/копировать; opaque indexed background учитывается при декодировании. Linked cels отвергаются для локального редактирования; глобальный remap обрабатывает их shared image один раз. Group opacity/blend не подменяются выдуманным API.

## Палитры, превью и сохранение

extract_palette считает частоты хранимых цветов по всем cels, включая скрытые слои, сортирует по частоте и hex; truncated сообщает об усечении. Это не палитра composited canvas и не k-means. generate_palette_ramp интерполирует RGBA endpoints. Для indexed reduce_colors transparentColor должен указывать на прозрачную запись новой палитры. Палитры с изменениями по кадрам отклоняются.

get_pixel_data — raw RGBA строки cel с учётом позиции, без opacity/blend композиции. get_canvas_preview — composited PNG, nearest-neighbor увеличение и постоянный локальный PNG-путь. Доставка ImageContent до Codex CLI проверена; визуальное распознавание моделью остаётся ошибочным.

save_sprite создаёт новую копию, не меняет filename/modified flag открытого документа. close_sprite может отказать даже после save-copy; сохранённый результат уже находится на диске. Функции discard/overwrite отсутствуют.

При OUTCOME_UNKNOWN не повторяйте рисунок: request_status получает ответ из bounded Lua cache без повторного исполнения. До разрешения неизвестного запроса новые мутации блокируются; чтение state доступно. Если кеш утратил ответ, статус остаётся неизвестным. Exactly-once между перезапусками не обещается.

## Phase 6: performance и recovery

Private bridge protocol2 требует обновлённых Python и Lua частей; публичные MCP-инструменты сохранены, добавлены staging status/cleanup. Расширение обновлено на прежнем9896; сохраните свою работу и перезапустите Aseprite, затем откройте новый чат Codex для нового tool list.

На проверенной машине p95: ping32ms, state31ms, grid64 36ms, preview64 uncached58ms. Grid/RLE1024 — около1.5s, raw/rectangle batch —34–35s на16 отдельных256² вызовов/Undo steps. Raw/batch1024 имеют лишь один measured sample; это исследовательский замер. Полная16-case матрица с p50/p95/bytes/memory и ограничениями — [docs/PHASE6.md](docs/PHASE6.md). Total editor/Undo memory не ограничена256MiB.

`STATE_CONFLICT` остаётся консервативным: перечитайте актуальный state перед новой командой. При `OUTCOME_UNKNOWN` повторять мутацию нельзя. Не удаляйте staging возможного writer; cleanup удаляет unknown job только при доказанном завершении из cache той же editor session. Cache miss/expiry/другая session сохраняют неопределённость. Новые native профили могут запросить разрешения loopback/файлов в GUI; timeout не подтверждает rollback.100 циклов проверены с stateful fake editor через реальный WS,10 — с настоящим GUI; это разные доказательства.

## Проверки

```powershell
$env:PYTHONPATH = "$PWD\src"
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\ruff.exe check src tests scripts
.venv\Scripts\ruff.exe format --check src tests scripts
```

На машине с ограничением loopback sandbox сетевые тесты запускаются с разрешённым localhost. Тесты разделяют unit, настоящий WS peer, stdio MCP и настоящий Aseprite batch; batch не выдаётся за GUI. Последний полный прогон:91 passed, skipped0; Ruff clean.

Отдельные GUI smoke tests создают собственные документы/файлы:

```powershell
$env:ASEPRITE_MCP_PORT = '9896'
.venv\Scripts\python.exe scripts\live_smoke.py
.venv\Scripts\python.exe scripts\phase2_smoke.py
.venv\Scripts\python.exe scripts\phase3_smoke.py
.venv\Scripts\python.exe scripts\phase4_smoke.py
```

Phase 2 GUI smoke выполнен на 28 MCP-вызовах: nested UUID layers, copy/paste/scale, masks, selected move, rectangular rotation, outline/shade, Undo/Redo с попиксельным readback, rollback ошибочного edit, indexed paste, palette reduction, preview и save. Изменение неактивного документа не переключило пользовательскую вкладку. Тестовые файлы — .runtime/assets, последнее превью — .runtime/phase2-preview.png.

Phase 3 GUI smoke: 22 успешных MCP-вызова и две отрицательные проверки; восемь различных кадров, тег, длительности, выбранный preview, contact sheet/diff, GIF, PNG sequence, sheet, Unity manifest и save. Результат — .runtime/phase3-result.json, preview — .runtime/phase3-contact.png.

Phase 4 GUI smoke: финальный run 42 calls (включая ожидание подключения), cache invalidation после frame/palette/visibility/Undo, isolated crop/contrast, метрики и явно эвристические кандидаты, captured-frame checkpoint diff и restore отдельным документом с точной selection mask. Результат — .runtime/phase4-result.json. Первоначальный timeout не был автоматически повторён; его причина не установлена, crash не подтвердился.

## Границы текущей версии

- Холст 2048×2048; 512 primitives / 262144 развёрнутых пикселей; 128 document edits; 4 MiB WS JSON. Консервативный бюджет image/snapshot allocations на batch — 256 MiB.
- Регионы/маски — 262144 пикселя; palette extract/reduce — 1M суммарных хранимых пикселей. Preview до 2048 по стороне, scale 1..16.
- Редукция — ближайшая RGBA-палитра, shading — управляемая ramp. Художественные решения принимает агент.
- Lua/Python response cache —256 результатов/16MiB/600s, без durable journal. Native queue64/4MiB input; JSON input depth32. До256 client streams/editor lifetime; retired client не возобновляется, при исчерпании нужен плановый restart редактора. Общая квота открытых документов/Undo, multi-client broker, uninstall/doctor и release packaging — последующие этапы.
- Loopback и токен защищают от случайных клиентов; враждебный процесс того же пользователя/подмена сервера вне модели защиты.
- Ручное удаление: codex mcp remove aseprite_live, затем убрать только своё расширение. Пользовательские assets не удалять.

Архитектура: ARCHITECTURE.md, дорожная карта: PLAN.md, журналы: docs/PHASE1.md, docs/PHASE2.md, docs/PHASE3.md и docs/PHASE4.md. Код написан заново; чужой код не включён.
