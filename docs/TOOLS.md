# Справочник инструментов

Подробности адресации, рисования, анимации, превью и восстановления. Установка и примеры задач — в [README](../README.md). Актуальные типы аргументов клиент получает через MCP tool discovery.

## Инструменты и адресация

| Инструменты | Назначение |
| --- | --- |
| ping, request_status, get_editor_state | Связь, восстановление ответа и текущее состояние |
| get_staging_status, cleanup_staging | Квоты private staging и очистка только завершённых jobs |
| create_sprite, open_sprite, set_active_sprite, close_sprite, save_sprite | Документы и сохранение новой копии |
| draw_pixels, draw_grid, batch_draw, draw_texture | Компактное рисование и текстуры |
| edit_sprite | Транзакционные операции со слоями, пикселями, палитрами и выделениями |
| get_canvas_preview, get_pixel_data | MCP PNG ImageContent и точные RGBA-пиксели cel |
| get_palette, extract_palette, generate_palette_ramp | Палитры, статистика цветов и генерация RGBA ramp |
| undo, redo | История целевого документа |
| get_animation, edit_animation, set_active_frame | Кадры, миллисекунды, linked cels, теги и направления |
| get_contact_sheet, compare_frames | Подписанный обзор и точная RGBA-разница кадров |
| export_animation | Новая папка с PNG sequence / GIF / sheet / Unity bundle / native tileset |
| analyze_sprite, detect_visual_issues | Наблюдаемые метрики и явно эвристические кандидаты дефектов |
| create_checkpoint, list_checkpoints, restore_checkpoint, compare_checkpoints | Версии, целостность, selection sidecar и восстановление новым документом |

Сначала читать state. `sprite_id` — handle MCP-процесса и editor session, не нативный Sprite.id. Для изменения нужен `expected_revision`; новую revision берите из результата. После перезапуска клиента/редактора перечитайте state. State возвращает дерево `layers`, вложенные `children` и `layer_id` UUID. UUID адресует слой при переименовании и перестановке. Старый `layer` — индекс корневого слоя — сохранён; после структурных изменений перечитывайте индексы. Кадры с 1, координаты с 0, прямоугольники x/y/width/height.

## Визуальная обратная связь

`get_canvas_preview` сохраняет прежние frame/scale и добавляет layer_id (слой или группа), crop={x,y,width,height}, background=alpha/checker/contrast и optional expected_revision. Координаты crop — от верхнего левого угла холста. Изолированное превью сохраняет source visibility, blend modes и opacity; остальные ветви скрываются только на временной копии. Для копии действует консервативный лимит native image allocations 256MiB. Скрытый слой остаётся скрытым.

PNG по path полностью совпадает с ImageContent, включая масштаб и подложку. Cache key включает session handle, revision, frame, layer_id, crop, background и scale. Изменения пикселей, палитры, visibility, selection, Undo/Redo меняют revision; выбор другого frame даёт другой ключ. response.cache_hit сообщает использование кэша. В `.visual-cache` удерживается до 32 собственных PNG / 64MiB, старые удаляются по времени использования; после restart ключи пересоздаются, файлы остаются доступны до retention. Старые `.previews` от contact sheet/Phase 3 в эту квоту не входят.

`analyze_sprite` возвращает наблюдения: RGBA histogram (32 частых цвета), alpha coverage, threshold silhouette bbox/centroid/perimeter, 4-connected components и exact-RGBA clusters (64 крупнейших). Контраст считается между RGB top32 свотчей по sRGB luminance без alpha compositing; это не оценка доступности или художественного качества. Максимум 262144 анализируемых пикселя; используйте crop. Координаты результата локальны к crop; source.crop показывает смещение на холсте.

`detect_visual_issues` возвращает **кандидаты**, а не подтверждённые ошибки: компоненты/цветовые кластеры по 1..2 пикселя и совпадающие ступенчатые границы соседних цветовых runs. Намеренные блики, текстуры, частицы и геометрия тоже могут попасть в список. До 128 кандидатов с bounds/координатами, caveat и low confidence; пропуски возможны. Инструмент ничего не исправляет автоматически.

## Checkpoints и version diff

`create_checkpoint(sprite_id,expected_revision)` записывает новый atomic bundle в `.checkpoints`: document.aseprite, preview.png захваченного кадра, selection.json с точной маской и metadata.json (schema, timestamp, source state/revision, frame/layer path, animation/palettes, SHA-256 файлов, сведения восстановления). Исходный документ сохраняет filename/modified/Undo. Если source не активен, frame/layer context явно помечен default_first_frame_layer (1-й кадр/1-й root layer).

Retention глобальна для workspace: **8 checkpoints / 128MiB**, старые валидные bundles удаляются первыми; ответ содержит evicted IDs. Слишком большой новый checkpoint не вытесняет прежние. `list_checkpoints` работает после restart и показывает quota/recovery errors. Невалидные bundles сохраняются и блокируют создание новых до восстановления целостности; не удаляйте пользовательские assets ради очистки. Удаление выполняется только для проверенных собственных каталогов внутри `.checkpoints`, symlinks/junctions отвергаются.

`restore_checkpoint(checkpoint_id)` проверяет hashes/schema/selection и открывает **новый несохранённый sprite**, восстанавливая маску и захваченный frame/layer context. История Undo не восстанавливается. Текущий пользовательский документ не заменяется и не закрывается. Только собственный промежуточный документ закрывается; при неизвестном исходе staging сохраняется для выяснения результата. Завершившиеся bridge errors очищают staging новых Phase 4 операций.

`compare_checkpoints(a,b)` сравнивает PNG **захваченных кадров** и отдельные geometry/layers/animation/palettes/selection/context metadata. Возвращает ImageContent и change summary, включая номера сравниваемых кадров. Прочие кадры попиксельно не сравниваются; file_bytes_differ не считается доказательством видимого изменения. Размер union diff — до 1M пикселей.

## Анимация и экспорт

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
