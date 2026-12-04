# Phase 4 — Visual Intelligence

Дата: 5 декабря 2026. План: `docs/superpowers/plans/2026-12-04-phase4.md`. Пользователь утвердил переход к Phase 4; Phase 5 не выполняется.

## Реализация

`extension/visual.lua` рендерит явный кадр/crop, изолирует слой/группу на временной Sprite-копии, снимает native checkpoint и восстанавливает его новым несохранённым документом. Source visibility сохраняется; исходный Undo/selection/active state не меняются при preview. Изоляция сохраняет композицию выбранной ветви, скрывая siblings; взаимодействия blend с исключёнными ветвями ожидаемо отсутствуют.

`visual.py` хранит bounded preview cache, создаёт PNG fallback, учитывает revision и все параметры. `feedback.py` считает точные наблюдения и отдельно формирует fallible candidates. Никаких автоматических художественных исправлений или внутренних LLM. `checkpoints.py` публикует new bundles, проверяет SHA-256/selection/schema и соблюдает count/byte retention. `visual_tools.py` регистрирует MCP-интерфейс и captured-frame version diff.

Лимиты: preview 2048/side, 4M pixels; analysis 262144 pixels; diff 1M union pixels; временная native копия 256MiB по консервативной оценке; selection sidecar 262144 pixels; cache 32 собственных PNG/64MiB; checkpoints 8 bundles/128MiB. Quota не включает неизвестные staging и исторические `.previews` иных tools, что явно описано в README.

## Доказательства

- Native visual tests сначала RED (UNKNOWN_OPERATION), затем GREEN. Реальный Aseprite batch подтвердил изоляцию nested group/crop, сохранность source revision/active layer, selection/context restore новым ID, palette/visibility/Undo revision. Список палитр Aseprite оказался userdata с выбрасывающим ошибку индексом за пределами; числовой обход вместо ipairs подтвердился реальным тестом.
- Feedback fixtures сначала RED (нет модуля), затем GREEN: stray pixel отдельно от связного силуэта, намеренный белый highlight, невидимый RGB, известные ступенчатые соседние color runs, empty image, budget rejection и diff разных размеров. Все сообщения detector — heuristic_candidate с caveat, confidence low и automatic_correction=false.
- Cache/checkpoint tests сначала RED, затем GREEN: same-option cache hit, invalidation revision/frame/background, PNG equality, integrity/hash corruption, restart discovery, count/byte eviction, oversize без потери предыдущих, сохранность unmanaged files, known-error cleanup vs unknown-outcome staging.
- Real symlink regression сначала RED: alias внутри workspace мог увести load из `.checkpoints`; guard на raw symlink/junction и resolved parent дал GREEN. Правило удаления проверяет разрешённый managed directory, а не только общий workspace.
- Полный suite: **58 passed**. Ruff check/format clean. Это unit, mock service, protocol, transport и native batch; batch не выдаётся за GUI.
- GUI `scripts/phase4_smoke.py`: настоящий MCP SDK → stdio → WS → открытый Aseprite, **42 calls** (включая startup ping polling; первый успешный run — 36), exit0. Проверены cache hit, другой кадр, visibility/Undo invalidation, indexed palette/Undo invalidation; group/crop/contrast; metrics + три вида кандидатов; mask checkpoint roundtrip; diff одного пикселя; восстановление новым ID без изменения исходника и без утечки промежуточного документа; PNG на диске равен ImageContent. Результат `.runtime/phase4-result.json`, preview `.runtime/phase4-preview.png`, crop `.runtime/phase4-crop.png`.

Первый GUI запуск получил OUTCOME_UNKNOWN на preview. Признаки падения редактора не подтвердились: sandbox скрывал процесс, вне sandbox редактор был активен. Повторный полный сценарий прошёл. В логах наблюдались частые открытия WS; причина первоначального timeout не установлена, не объявлена исправленной. Ни исходный запрос к прежнему fixture, ни пользовательские изменения автоматически не повторялись.

## Семантические ограничения

- Анализ касается композита выбранного frame/crop/layer. Clusters — точное RGBA и 4-связность, не семантические объекты. Контраст RGB свотчей не композитируется с alpha и не является accessibility verdict.
- Banding detector ищет лишь определённые выровненные ступенчатые границы. Он пропускает другие паттерны, а deliberate highlights/textures может предложить как кандидаты; пользователь/агент принимает решение после просмотра.
- Auto contrast выбирает чёрный/белый фон по уменьшенной выборке; это вариант просмотра, не метрика качества.
- Checkpoint restore — новый несохранённый документ; native Undo history не сериализуется. Для inactive source context берётся frame1/root1 с явной меткой.
- Diff сравнивает captured-frame pixels и перечисленные metadata, не все кадры целиком. Hash bytes различаются также из-за невидимых/служебных данных; не делается вывода о визуальном изменении только по hash.
- Retention удаляет только собственные валидные bundles, corrupt оставляет для восстановления. Неизвестный исход сохраняет staging, общей автоматической staging quota пока нет.

## Итоговое ревью и решения

Независимый reviewer прочитал реализацию/контракты и запустил 13 targeted tests, включая native batch. Critical не выявлены. Один Important/P2: некорректная форма metadata JSON ([], null, неправильные sha256/document) вызывала AttributeError и ломала recovery inventory.

Final: fixed checkpoint metadata JSON-shape recovery — `test_corrupt_json_shapes_are_recovery_errors_not_inventory_crashes` в восьми вариантах RED→GREEN; проверяются root/nested dict, corrupt отображается в invalid, сохранён и блокирует publish с понятной recovery error. Полный suite **58/58**. Одна fix pass, повторное ревью вместо regression не запускалось.

Final: minor (deferred): `test_oversize_checkpoint_does_not_evict_existing` использует лишний preview_png ключ и проверяет более ранний отказ, а не byte quota. Тест оставлен отложенным по workflow; поведение quota отдельно подтверждено real Python probe с правильным preview.png: byte quota error, предыдущий checkpoint intact.

Final: Ruling: GUI/Undo независимый reviewer не повторял — основной агент выполнил два полных настоящих GUI runs, последний42 вызова. Стоимость ошибочного решения: остаются непокрытые GUI-сценарии, не выдаётся независимая GUI-сертификация.

Final: Ruling: первый OUTCOME_UNKNOWN / частые WS connections — первопричина не установлена и не объявлена исправленной; исходный запрос к прежнему fixture не повторялся, два последующих полных runs прошли. Стоимость: риск повторного transient timeout остаётся, нужно пользоваться request_status/state и не повторять мутацию автоматически.

Final: Ruling: fault injection, злонамеренные native-файлы и полные performance limits — reviewer не испытывал. Функциональные budgets/invalid inputs проверены, workspace-generated checkpoints проверяются hashes/schema; нагрузочное тестирование и изоляция нативного parser не заявляются. Стоимость: остаётся риск производительности или сбоя native parser на неиспытанных входах.

Локальная установка и регистрация используют порт9896. Исторические артефакты и пользовательские документы не перезаписывались. Новый GUI run создал только собственные fixtures/checkpoints. Phase 5 не запущена.

API/формулы: [Aseprite Sprite](https://github.com/aseprite/api/blob/main/api/sprite.md), [Image](https://github.com/aseprite/api/blob/main/api/image.md), [Palette](https://github.com/aseprite/api/blob/main/api/palette.md), [Pillow Image](https://pillow.readthedocs.io/en/stable/reference/Image.html), [W3C contrast explanation](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html). Код оригинальный, без переноса чужой реализации.
