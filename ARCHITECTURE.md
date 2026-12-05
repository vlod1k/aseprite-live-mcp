# Aseprite MCP — предлагаемая архитектура

Статус: пользователь утвердил переход к Phase 1. Ниже целевая архитектура; фактические ограничения MVP перечислены в README.md. Основание: [технический аудит](RESEARCH.md).

## Цель и варианты

Агент Codex создаёт и улучшает игровые спрайты в открытом Aseprite, получает изображения результата и экспортирует воспроизводимые ресурсы без отдельной LLM внутри сервера.

| Подход | Выгода | Цена |
| --- | --- | --- |
| Глубокий fork giangdvdotdev | Быстрее первая live-связь; существующий Lua и Python | Перестройка Undo, безопасности, схем, SDK v1 и модульности |
| Расширить MalloyTheDev | Богатое файловое ядро и операции | Live bridge и семантику несохранённых документов всё равно создавать |
| Модульное ядро + выборочное MIT-переиспользование — рекомендация | Единый безопасный live-контракт; алгоритмы можно адаптировать отдельно | Потребуется больше начальной работы над протоколом и интеграцией |

Рекомендуется третий вариант. Это рекомендация автора аудита, а не согласованное решение. Локальный stdio MCP и WS — основной путь. Batch допускается для диагностики и отдельной offline-задачи над копией; автоматической подмены live-операций файловыми не будет.

## Компоненты и поток запроса

```text
Codex / стандартный MCP-клиент
              ↕ stdio
MCP adapter → Pydantic schemas → application services
                                  ├─ graphics / animation
                                  ├─ feedback / analysis
                                  ├─ file policy / staging
                                  └─ BridgeClient + одна очередь
                                            ↕ WS 127.0.0.1
                                  Lua extension в Aseprite
                                  allowlist → validate → transaction
```

MCP adapter отвечает только за протокол, tool annotations, структурированные ошибки и ImageContent. Application services координируют сценарии. Чистые graphics/analysis алгоритмы тестируются без редактора. Lua — единственный владелец изменений GUI-документов. Дорогой анализ выполняется Python над зафиксированным снимком.

Минимальные зависимости: Python 3.12+, официальный `mcp` SDK v2, Pydantic, `websockets`, Pillow. NumPy добавляется на этапе анализа, если замеры обоснуют; OpenCV пока не нужен. Dev: pytest, pytest-asyncio, Ruff; uv.lock фиксирует проверенные версии. До установки не назначать выдуманные номера последних релизов.

## Жизненный цикл и подключение

Codex запускает сервер по stdio. Сервер открывает фиксированный loopback listener. Установленное Lua-расширение подключается при старте Aseprite и переподключается с ограниченным backoff; при exit закрывает WS/Timer и снимает event handlers. Запускать отдельный daemon при каждом старте не требуется.

Первый релиз: один Python MCP-процесс и один экземпляр Aseprite. Второй клиент получает понятную ошибку занятого порта; второй editor не вытесняет первый. Multi-client broker — отдельное расширение, не скрытое обещание MVP. Закрытие MCP оставляет редактор и документы открытыми.

Установщик генерирует случайный 256-битный токен в файле с доступом текущего пользователя, выдаёт расширению конфигурацию endpoint/token/workspace. Для MVP — shared-token handshake первым JSON-сообщением клиента, до регистрации сессии и разрешения команд; сервер сравнивает токен constant-time. Lua API не обещает произвольные HTTP headers. Токен не передавать в URL, логах или результатах MCP. Это аутентификация клиента bridge, без криптографического доказательства подлинности сервера: процесс того же пользователя, занявший порт заранее, остаётся за пределами модели защиты MVP. До создания токена сервер проверяет конфликт порта; mutual-auth transport — отдельная будущая работа, без самодельной криптографии в Lua.

WS listener отклоняет неразрешённые Origin, ограничивает размер сообщений, время handshake и число подключений. Loopback не защищает от другого процесса с правами того же пользователя; такую изоляцию не обещаем. Разрешения самого Aseprite на сеть/файлы могут потребовать первого ручного подтверждения, это проверяется до обещания полностью автоматического старта.

## Контракт bridge и согласованность

Текущий private protocol2: `protocol`, `client_id`, `sequence`, `session_id`, `id`, `operation`, `target`, `revision`, `args`, `expires_at`. Ответ: `id`, `ok`, `result` либо строковый `error`; revision внутри document/result. JSON, без Lua eval/load/execute и строк произвольных команд Aseprite.

Handshake объявляет версии Aseprite/API/bridge, session_id и capabilities. Несовместимый protocol major отклоняется. Target включает sprite ID сессии, layer handle и номер кадра. Названия слоёв не являются уникальными идентификаторами. После структурных изменений кадров возвращается обновлённое описание; Frame wrapper не хранится между запросами.

Одна очередь исполнения на редактор; короткие операции выполняются без yield в одной транзакции. Контекст target проверяется перед изменением, а не берётся из случайно активной вкладки. Bridge ведёт revision по изменениям sprite и структурным событиям; для операций, не покрытых событиями конкретной версии, проверяет fingerprint метаданных/целевых cels. `expected_revision` не совпадает — `STATE_CONFLICT`, агент перечитывает состояние. Точная полнота событий — интеграционный gate, а не свойство стандартного API.

Request ID сохраняется с digest аргументов и результатом в ограниченном session-кеше. Повтор того же ID с другим payload отклоняется. До 256 результатов, TTL 10 минут — начальные настройки. Если ответ потерян, запросить статус того же ID. После перезапуска editor/session истёкший ID не переисполнять автоматически.

Timeout не означает откат: уже начавшийся Lua-вызов нельзя безопасно прервать из Python. Истёкшие в очереди запросы не начинать; после неизвестного результата вернуть `OUTCOME_UNKNOWN` и требовать сверки состояния. Не обещать exactly-once между перезапусками. Retry автоматически допустим для чтения и подтверждённо не начатых операций.

## Рисование, batch и Undo

Координаты холста с 0, кадры с 1, прямоугольники `(x,y,width,height)` с полуоткрытой границей, цвет `#RRGGBBAA`. API инструмента использует целые миллисекунды; bridge переводит в секунды. По умолчанию RGB, alpha=0 — прозрачность. Indexed/grayscale сначала только явно поддержанные операции с отдельными тестами; неподдержанные режимы отклонять до мутации.

Компактный `draw_grid`: массив строк + legend, точка — прозрачный пиксель; отдельный `transparent_mode=skip|replace` определяет пропуск или стирание. `draw_runs`: строки/отрезки RLE; `batch_draw`: discriminated union операций. Невалидная операция отклоняет весь batch, без молчаливого пропуска.

Вся последовательность batch валидируется до изменения. Рисование идёт в detached Image-копии, учитывая cel.position; область cel расширяется при необходимости. Затем `cel.image = newImage` и позиция назначаются внутри одной `app.transaction(label, fn)`. Не менять исходный cel прямым drawPixel. Linked cels: текущая версия отклоняет пиксельное изменение до мутации; detach/edit-all режим не предоставляется. Ошибка внутри transaction пробрасывается до rollback, pcall оборачивает transaction снаружи.

Одна транзакция относится к одному документу. Batch не включает open/close/save/export/undo, файловые действия и UI-dialog команды. Эти операции не имеют общей атомарности с пикселями. Preview и filesystem failure после успешного редактирования возвращают статус mutation отдельно, чтобы агент не повторил рисунок.

Начальные лимиты, подлежащие замерам: холст до 2048×2048 и 4 млн пикселей; до 256 кадров; batch до 512 операций, 262144 развёрнутых пикселей и 4 MiB JSON. Дополнительно бюджет суммарных bytes cels/snapshots 256 MiB на запрос; один preview до 16 MiB PNG и 2048 по стороне. Учитывать произведения размеров и глубину групп/JSON. Длительные задачи делить на явные batch с checkpoints, не притворяться одной транзакцией.

Высокоуровневые outline, symmetry, masks, ordered dithering, palette ramps, shading и pattern компилируются в те же проверенные растровые операции. Решение о свете, композиции и движении остаётся агенту.

## Предлагаемая поверхность MCP

Сначала небольшой явный каталог; объединение — внутри узких семейств со строгим enum и схемами, без универсального eval-инструмента.

| Семейство | MVP / дальнейшее расширение |
| --- | --- |
| Связь / state | ping, get_editor_state, list_open_sprites, get_active_sprite, set_active_sprite |
| Документы | create/open/save/close_sprite; resize_canvas/resize_sprite позже |
| Рисование | draw_grid, draw_pixels, batch_draw с pixel/line/rectangle/ellipse/erase; затем polygon/path/fill/pattern/RLE |
| Слои / палитры | list/create и update_layer; затем duplicate/delete/merge/reorder, palette get/set/remap/reduce |
| Выделения | select_region/clear_selection и transform_region с явным target/mask; copy/paste хранят серверный clipboard, не системный |
| Анимация | list/create/duplicate/delete_frame, duration, active frame, tags, contact sheet, loop preview |
| Feedback | canvas/region/layer preview, get_pixel_data, compare_frames/versions, analyze_sprite/palette/silhouette/contrast |
| Экспорт | PNG/GIF/sprite sheet; tileset и Unity asset bundle после подтверждения API |
| История | undo/redo, checkpoints, restore, change summary |

Только реализованные инструменты регистрируются. Неподдержанные возможности не рекламировать как работающие. Каталог целевых инструментов из задания покрывается этими семействами по этапам PLAN.md.

## Превью и технический анализ

Lua рендерит явный кадр через `Image:drawSprite`. Получение отдельного слоя/группы проверяется на копии документа с нужной видимостью, чтобы не менять пользовательский документ. Файл пишет только в server-owned staging под разрешённым workspace; Python проверяет размер/PNG, читает и строит nearest-neighbor превью с alpha, checkerboard или контрастным фоном. При timeout путь не переиспользуется и не удаляется без доказательства завершения writer. Конец другой editor session и TTL сами по себе такого доказательства не дают. Managed lease сохраняет исходные client/session/request; очистка cache-proven completed или finished jobs ограничена whitelist собственных файлов, без recursive traversal.

Ответ: PNG ImageContent + короткие metadata, frame, revision, content hash, локальный путь. Кеш по session/revision/frame/render options; crop и layer также входят в ключ. Для анимации PNG contact sheet с номерами/временами и GIF файл. Не рассчитывать на анимированный ImageContent у всех клиентов.

Анализ выдаёт измерения и координаты кандидатов: opaque bounds, unique colors, coverage, связные компоненты, локальный контраст, цветовые кластеры, межкадровые diff и смещение опорных точек. Stray pixels и banding не удалять автоматически: блик/текстура могут быть намеренными. Художественное качество оценивается визуально агентом, не числом «качество=95%».

## Файлы, checkpoints и восстановление

Workspace allowlist применяется к чтению, записи и экспорту; bridge повторно проверяет разрешённые destinations. Windows: canonical parent, case-insensitive comparison, запрет UNC/device paths, ADS, symlink/junction escapes. Против полностью враждебного процесса того же пользователя защита неполна; узкая модель угроз — ошибки клиента и непроверенные параметры.

Новый файл — default. Перезапись пользовательского файла требует явно выраженного разрешения пользователя; boolean из догадки агента недостаточен. Для повторных экспортов созданных агентом файлов разрешение можно ограничить конкретным каталогом. close modified без явного discard/сохранения отклоняется.

Сохранение: Lua `saveCopyAs` в уникальный staging с правильным расширением рядом с целью, затем проверка декодирования, fsync по возможности и публикация Python. Существующая цель проверяется повторно; no-clobber publication должна исключать гонку exists→replace. Разрешённая перезапись — backup и atomic replace на том же томе. Файловые lock/antivirus failures оставляют исходник и staging с диагностикой. Имя/modified flag live-документа при таком сохранении не считаются автоматически синхронизированными: точная семантика save проверяется в Phase 1 и отражается в ответе.

Экспорт нескольких файлов: новый каталог с manifest публикуется целиком; не обещать атомарный replace PNG и JSON по отдельности. Unity: sheet + frame rects/tags/durations/pivot manifest + инструкция импорта; импорт AnimationClip в Unity не считать выполненным без отдельной Unity-интеграции.

Checkpoint — снимок `.aseprite` плюс metadata (активный кадр, слой, selection mask отдельно); quota/retention. Restore по умолчанию открывает восстановленную копию новым документом, с новым ID; не обещает восстановить Undo history или незаметно заменить текущий несохранённый документ. Change summary сравнивает два явных snapshot/revision.

## Структура репозитория после утверждения

```text
AGENTS.md  PLAN.md  ARCHITECTURE.md  RESEARCH.md  README.md
pyproject.toml  uv.lock  THIRD_PARTY_NOTICES
src/aseprite_mcp/
  server.py  config.py  errors.py
  schemas/          # MCP и bridge contracts
  services/         # документы, история, application workflows
  bridge/           # WS, session, очередь, request status
  graphics/         # raster, grid/RLE, masks, palette ops
  feedback/         # preview, diff, analysis
  animation/        # frames, tags, sheets
  storage/          # policy, atomic saves, snapshots
extension/
  package.json  main.lua
  protocol.lua  dispatch.lua  validation.lua
  operations/       # document, image, layer, palette, animation
skills/aseprite-pixel-art/
  SKILL.md
  references/       # craft и workflows по запросу
scripts/
  install.ps1  uninstall.ps1  doctor.ps1
tests/
  unit/  protocol/  bridge/  integration/  performance/
examples/  docs/  benchmarks/
```

Это проект структуры, каталоги с пустыми реализациями сейчас не создаются. Git init/commit, установка зависимостей и расширения выполняются после утверждения направления.

## Проверенные ограничения Phase6

Подробные measurements и gates — docs/PHASE6.md, benchmarks/phase6/performance.json. Queue64/4MiB wire input, max frame4MiB, input JSON depth32, response cache256/16MiB/600s; native busy guard и один автоматически переподключающийся WebSocket на plugin lifetime. До256 client IDs/editor session, retired IDs не открываются снова и tombstones не вытесняются. Durable exactly-once отсутствует.

Компактные grid/RLE передаются без pixel-array expansion; общий mixed batch сохраняет compiler path.262144pixels/call,512operations/batch, native image estimates256MiB/request. Эти пределы не ограничивают суммарный RSS редактора/Undo или память Lua allocator.1024 benchmark явно использует16 tiles256² и16 Undo steps.

Managed staging:32jobs/512MiB admission по max(reservation,observed bytes). Unknown/expired/previous-session writers, незавершённые local leases и foreign/linked content сохраняются. Это не hard disk quota и не очистка пользовательских/legacy exports.
