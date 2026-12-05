# Aseprite MCP — план реализации

Дата: 4 декабря 2026. Статус: Phase 1 в реализации; архитектура утверждена пользователем. Выполненные проверки и ограничения фиксируются в docs/PHASE1.md и README.md.

Это последовательность проверяемых результатов; точный план изменений по файлам уточняется перед соответствующим этапом. Обязательные входы: [ARCHITECTURE.md](ARCHITECTURE.md), [RESEARCH.md](RESEARCH.md), исходное задание пользователя.

## Phase 0 — Research

- [x] Изучить четыре MCP, лицензии и официальные API через web/Context7.
- [x] Проверить Aseprite 1.3.18.6 / API 41 реальным batch probe, Codex CLI и uv.
- [x] Записать варианты архитектуры, ограничения и рекомендуемый путь.
- [x] Создать PLAN.md, ARCHITECTURE.md и AGENTS.md.
- [x] Проверить проектирование независимым рецензентом: блокирующих замечаний нет.
- [x] Получить утверждение пользователя перед масштабной разработкой: «переходим к phase 1».

Не закрыто: свежие upstream SHA, working Python, live bridge и Codex image roundtrip. Это явно перенесённые проверки, не выполненная интеграция.

## Phase 1 — Core MVP

Базовый MVP реализован: автоматические tests, реальный GUI smoke и Codex CLI ImageContent проверены. См. docs/PHASE1.md. Ограничения текущей версии (включая отсутствие долговременного request journal и aggregate quotas) перечислены в README; их нельзя считать выполненной release-hardening функциональностью.

1. Создать Git-репозиторий и Python package; установить Python 3.12+, uv environment. Выбрать конкретный MCP SDK v2 release, зафиксировать lock. Проверить import, stdio initialize/list_tools/call_tool.
2. Получить upstream SHA, лицензии и минимальные тесты отобранных компонентов. Зафиксировать provenance до переноса; не импортировать целые проекты ради нескольких функций.
3. Реализовать протокол, strict Pydantic validation и error codes; очередь, limits, timeout, request status, session cache. Unit/protocol тесты до подключения GUI.
4. Создать Lua extension init/exit, конфигурацию, handshake/auth и capability negotiation. Проверить загрузку при запуске GUI и запуск обоих концов в любом порядке. Не обходить разрешения редактора.
5. Реализовать ping/state/list/set active, create/open/save/close. Проверить пустую Home вкладку, несколько документов, modified close, недоступные и запрещённые пути.
6. Реализовать draw_pixels, draw_grid и минимальный batch primitive set; clone/assign cel.image. Проверить растровые координаты, cel offset, alpha, пустой cel, rollback, undo и redo.
7. Рендерить явный кадр в PNG, вернуть MCP ImageContent и локальный файл; nearest-neighbor. Проверить различие кадра 1 и 2 и отсутствие мутаций от preview.
8. Реальный smoke test из установленного Codex: создать тестовый спрайт, нарисовать метки, увидеть PNG, исправить участок, Undo/Redo, сохранить новым именем, открыть результат и сравнить пиксели.

**Gate:** успешны unit + реальный MCP protocol + Lua в реальном Aseprite + live GUI smoke + Codex image recognition. Без последнего можно сообщить о готовности транспортного MVP, но нельзя закрывать критерий визуального агента. Реальный GUI-тест не заменяется batch или mock.

## Phase 2 — Advanced Drawing

**Статус:** функциональный gate выполнен для документированной поверхности и лимитов. 30 тестов прошли; отдельный GUI MCP smoke — 28 вызовов, с попиксельной проверкой Undo/Redo, rollback и сохранением активного документа. Реализация и ограничения: README.md и docs/PHASE2.md.

1. Расширить batch: RLE/ranges, polygon/path, flood fill, erase/replace/stamp/pattern; strict schema для каждого вида. Ошибка в середине откатывает всё.
2. Ввести полноценные layer handles: groups, create/delete/rename/duplicate/merge/reorder, visibility/opacity/blend. Проверить locked/reference/tilemap и nested groups.
3. Palette get/set/extract/generate/remap/reduce. Сначала RGB; затем indexed/grayscale с тестами transparency и чтения индексов, без RGBA packing в indexed.
4. Selection/masks/copy/paste/flip/rotate/scale/mirror; различать перемещение маски и содержимого. Явная политика clipping и nearest-neighbor.
5. Graphics algorithms: outline, symmetry, ordered dithering, ограниченные ramps, lighting/shading, tiling и clusters. Оценить перенос существующих MIT-алгоритмов прежде новой реализации.

**Gate:** image fixtures сравниваются попиксельно, batch Undo/Redo в GUI, full rollback при ошибке, не меняется выбранный пользователем чужой документ, одно действие = один ожидаемый Undo step.

## Phase 3 — Animation

Gate выполнен: 37 tests, реальный GUI smoke восьми кадров, независимое ревью и regression fix tileset revision. Проверки, решения и ограничения — `docs/PHASE3.md`.

1. Frames list/create/duplicate/delete/active/duration; ms↔seconds, индексация с 1, обновление handles после вставки.
2. Tags и направления; loop range и timing в export manifest.
3. Contact sheet с кадрами/временами, GIF loop artifact, compare_frames с прозрачностью.
4. PNG/GIF/animation/sprite sheet exports через staging; tileset export через подтверждённый ExportSpriteSheet API.
5. Unity asset bundle: PNG + JSON manifest с rects/tags/durations/pivot; проверить координатное начало и стабильность размеров. Не обещать Unity import без испытания.

**Gate:** 8 различающихся кадров экспортируются с верными длительностями/тегами; preview читает выбранный кадр; linked cels, удаление последнего кадра и неверные диапазоны обрабатываются явно.

## Phase 4 — Visual Intelligence

Gate выполнен: 58 tests, два успешных GUI runs (финальный42 calls), независимое ревью и RED→GREEN recovery JSON-shape fix. Подробности и ограничения — `docs/PHASE4.md`.

1. Crop/layer/group preview, alpha/checker/contrast background; persistent PNG fallback и cache invalidation.
2. Analyze sprite/palette/silhouette/contrast, component/cluster metrics. Строго ограничивать image sizes и память.
3. Detect stray pixels/banding как кандидаты с координатами; без автоматического уничтожения бликов и текстур.
4. Version diff, change summary и checkpoints. Restore в новый документ; selection sidecar, quota, retention, recovery metadata.

**Gate:** искусственные fixtures с известными дефектами и намеренными одиночными бликами; отчёт различает наблюдение/эвристику. Изменение кадра, палитры, visibility и undo сбрасывает нужный preview cache.

## Phase 5 — Artistic Skill и практические испытания

Gate выполнен: семь native MCP workflows,344 calls,28 pass states,21 содержательная правка, tagged knight15frames и Unity manifest.65 tests, skill validation passed, независимое ревью без findings. Доказательства/честные оценки — `docs/PHASE5.md`, файлы — `examples/phase5/iron-ember`.

1. Создать отдельный `skills/aseprite-pixel-art/SKILL.md`, применив skill-creator/writing-skills. Skill не включается целиком в tool descriptions.
2. В SKILL.md: цикл brief→palette→silhouette→forms→light→preview→correction→export. Детали craft и workflows вынести в references, загружать по задаче.
3. Покрыть композицию, силуэт, hue shifting, кластеры, AA/dithering, свет, перспективу, изометрию, пропорции, анимационные опоры и стиль. Антипаттерны из задания — отдельный checklist.
4. Workflows: персонаж, оружие, предмет, иконка, тайлсет, окружение, эффект, анимация.
5. Создать через настоящий MCP семь испытаний ниже; не рисовать итоговые PNG сторонним генератором в обход Aseprite MCP.

| Испытание | Проверка |
| --- | --- |
| Меч 32×32 | Силуэт в 1×, материал, диагонали и согласованный свет |
| Рыцарь 64×64 | Пропорции, читаемые броня/оружие, ограниченная общая палитра |
| Ходьба 8 кадров | Фазы контакта, опорная линия, отсутствие непреднамеренного дрожания |
| Атака | Подготовка/удар/возврат, дуга оружия, последовательный pivot |
| Каменное подземелье | Seam test 3×3, углы/стыки, отсутствие заметной повторяемости |
| 10 предметов | Различимость в 1×, единый масштаб, палитра и свет |
| Огонь | Силуэт, тайминг и замыкание цикла без механического сдвига копии |

Для каждого результата: исходный `.aseprite`, экспорты, previews до/после, MCP trace без секретов, число calls, elapsed time, input/output bytes, tool JSON size, палитра и честная визуальная оценка. JSON bytes не выдавать за точное число model tokens; tokens брать из клиента при наличии, иначе отмечать unavailable.

Минимум три содержательные **итерации улучшения после черновика для каждого испытания**: зафиксировать обнаруженный недостаток, конкретное изменение и результат на изображении. Не засчитывать увеличение масштаба превью или переименование файла как художественное улучшение. Шкала 1–5 с основаниями по читаемости/палитре/целостности; отдельно технические измерения и субъективная оценка. Не заявлять, что все дефекты устранены.

**Gate:** все семь настоящих MCP workflows завершены, журнал трёх улучшений каждого проверен, рыцарь экспортирован с walk/attack tags и пригодным Unity manifest.

## Phase 6 — Optimization и устойчивость

Функциональный gate выполнен:91 passed,100 reconnect cycles с stateful fake editor по реальному WS и10 native GUI cycles, editor restart/stale handles/unknown recovery,16-case performance matrix с pixel readback. Предварительные warm p95 цели достигнуты. Ограничения samples, неполной legacy baseline и консервативного image.version conflict явно сохранены в docs/PHASE6.md; это не Phase7 release readiness.

1. Замерить grid/RLE/raw pixels и batch на 32/64/256/1024; warm/cold start отдельно. Предварительные цели: ping/state p95 <200 ms, 64×64 preview p95 <500 ms, один 64×64 grid p95 <1 s на этой машине. Это цели, не текущие результаты.
2. Записать p50/p95, memory, bytes, calls; оптимизировать только измеренные узкие места. Установить проверенные лимиты из ARCHITECTURE.md.
3. Испытать отключение до отправки, в очереди, после commit до ответа; delayed/duplicate replies, editor restart, сервер restart и expired request cache. Никакого повторного рисования при `OUTCOME_UNKNOWN`.
4. Проверить interleaving с пользовательским рисованием, сменой вкладок и Undo; stale revision отказывается менять документ.
5. Проверить токен/Origin/limits/invalid JSON, неверные пути, junction/symlink/ADS/UNC и no-clobber race. Проверить ограниченную уборку staging.

**Gate:** 100 циклов reconnect без ошибочного повторного изменения и потерянных pending futures; corrupt input не меняет документы; отчёт perf содержит реальные measurements и конфигурацию машины.

## Phase 7 — Release

Функциональный gate локального release candidate выполнен:117 tests, self-contained wheel/sdist/Windows zip, isolated clean install→GUI/PNG→knight15frames с тремя правками→fresh Codex CLI vision→uninstall/reinstall, сохранение assets/sentinel и независимое ревью после recovery fixes. Доказательства — docs/PHASE7.md. Hosted CI, Unity Editor import и desktop Codex restart не выполнялись; публичная публикация отдельно не разрешалась.

1. PowerShell install: discovery через реестр, Steam libraryfolders и explicit override; Python через uv; зависимости из lock; package extension; конфигурация token/root; Codex registration. Проверять занятый порт и не менять чужой config целиком.
2. Doctor: версии, GUI handshake, protocol compatibility, разрешения, путь workspace, проверка PNG; режим только чтения по умолчанию.
3. Uninstall по install manifest: убрать только своё расширение/config entry и environment. Пользовательские assets/checkpoints не удалять по умолчанию.
4. README: проверенные Windows-команды install/uninstall/manual/Codex/other clients, запуск и ошибки, границы filesystem, поддерживаемые версии, roadmap без фиктивных готовых tools.
5. CI: unit/protocol/fake transport на стандартных runners; реальные Aseprite batch/GUI suites на машине с законно установленным редактором. В отчёте всегда отдельно passed/skipped/not run. Закреплённые версии и provenance notices.
6. Чистая установка, перезапуск Codex и Aseprite, полный knight workflow, удаление и повторная установка. Демо и release notes с известными ограничениями.

**Gate:** выполнен пользовательский критерий knight 64×64 + walk/attack + визуальные исправления + Unity sheet; восстановление/безопасность и clean-install проверены. Только после этого заявлять release readiness.

## Порядок тестирования

Unit: raster/grid/RLE, palettes, schemas, storage policy, analysis fixtures.
Protocol: initialize/list_tools/call_tool, content/error shape, stdio cleanliness, image bytes, cancellation.
Bridge: чистый Lua protocol/validation отдельно; настоящий Aseprite — API, rollback, Undo, cel offset, color modes, frame mutations.
Integration: SDK client → stdio → WS → настоящий GUI → preview/save/reopen; Codex runtime vision отдельно.
Performance/recovery: отдельные opt-in suite с real editor, измерениями и fault injection.

Команды вида `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` будут включены в README только после создания проекта и реального выполнения. Сейчас package отсутствует, эти проверки не запускались.

## Решение для утверждения

Утвердить предложенное модульное ядро с выборочным MIT-переиспользованием и ограничением первого релиза одним клиентом/одним редактором; начать с Phase 1 и её интеграционных gates. Установка расширения и MCP относится к последующей реализации. Перезапись существующих пользовательских изображений этим утверждением не разрешается.
