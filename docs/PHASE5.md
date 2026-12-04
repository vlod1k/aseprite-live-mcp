# Phase 5 — художественный skill и семь испытаний

Дата: 5 декабря 2026. Run: **iron-ember**. Задачи Phase5 выполнены в live Aseprite1.3.18.6 через штатный MCP SDK2.3.0 → stdio → loopback WS. Внутренней LLM нет. Phase6 не выполнялась.

## Skill

[skills/aseprite-pixel-art/SKILL.md](../skills/aseprite-pixel-art/SKILL.md) содержит рабочий цикл brief → palette → silhouette → forms/light → actual preview → correction → export. Craft, workflows, checklist и benchmark evidence вынесены в четыре references. Содержание не вставлялось в MCP tool descriptions. Проектный AGENTS.md направляет художественные задачи к skill; глобальная установка skill не выполнялась.

Применены skill-creator и writing-skills. В baseline без skill агент уже отверг статичную позу со сдвигами, blanket AA, trimmed sheet и scale/rename вместо улучшений. Наблюдаемые пропуски были в количественном evidence: calls/elapsed/bytes, различие bytes/tokens, явные1–5 art scores. Не утверждается, что baseline не знал основ рисования. После skill forward-сценарий включил telemetry/token-unavailable и реальные passes; затем явные scores дополнительно подчеркнуты в entrypoint. Штатный quick_validate.py: passed; PyYAML использовался временно через uv, lock проекта не менялся.

## Артефакты и происхождение

Сохранён полный пример: [examples/phase5/iron-ember](../examples/phase5/iron-ember). Для каждого испытания: четыре `.aseprite`/PNG состояния (draft0 + passes1–3), metrics каждого pass, final editable source, native1× PNG и game bundle. Анимации дополнительно имеют GIF. Dungeon имеет настоящие MCP clipboard-сборки exact3×3 repeat, mixed3×3 и room с corners/door/pillars. Общий комплект:128 data/artifact файлов плюс README (129 файлов), примерно2.35MB.

`scripts/phase5_art.py` авторит конкретные bounded tool arguments — shapes/lines/polygons. Он не создаёт PNG. `phase5_trials.py` выполняет отдельный проход через реальный MCP, сохраняя изображения/исходники и trace; каждый проход был просмотрен до выбора следующего. `phase5_finalize.py` собирает tagged knight, выполняет exports и clipboard maps; PIL используется только для чтения/измерения нативных результатов. `phase5_package.py` копирует нативные файлы byte-for-byte, сверяя hashes; не перерисовывает их.

Журнал каждого наблюдения/изменения/результата: [phase5-iterations.json](phase5-iterations.json), копия также находится в примере. Это21 содержательная итерация после семи черновиков. Увеличение, rename и изменения отчёта не засчитывались. Previews имеют четыре разных hashes для каждого trial; для воспроизводимости сохранены соответствующие исходники и tool arguments.

## Технические результаты и художественная оценка

Scores — субъективные, 1..5, с пояснениями в журнале; не автоматическая оценка качества. R/P/C = читаемость / палитра / целостность. Palette counts берутся из фактических пикселей, а не из256 default RGB palette slots.

| Trial | Результат | R/P/C | Оставшиеся недостатки |
| --- | --- | --- | --- |
| Sword32 | Силуэт, blade planes/fullers, gold guard, leather grip; 4pass states | 4/4/4 | Узкий клинок, тонкие детали рукояти при1× |
| Knight64 | Источник15frames: idle1, walk2..9, attack10..15; единство материалов | 4/4/3 | Приземистая стойка, геометричные плечи/грудь |
| Walk8 | 8distinct RGBA frames, contact/down/pass/up, ground bottom58; intentional±1px torso bob | 3/4/3 | Guarded march: руки мало противоходят; world-motion foot sliding не проверен |
| Attack6 | 6distinct frames; anticipation/impact/follow-through/recovery,60ms impact | 3/4/3 | Слабая ротация корпуса; часть клинка скрыта шлемом при замахе |
| Dungeon16tiles | 16×16 tiles in64×64 raster sheet; compatible floor borders,3×3 maps +128×96 room | 3/4/3 | Кладка регулярна, повторяемость на большой площади всё ещё видна |
| Items10 | 10different alpha silhouettes in20×20 cells, общий масштаб/свет/role palette | 4/4/4 | Трава обобщённая, ключ/топор тоньше остальных объектов |
| Fire8 | 8distinct shape/core states,4visible colors, anchored base, deliberate sparks | 4/4/3 | Стилизованные треугольные языки; real-time gameplay не сертифицирован |

Таким образом, workflows и evidence завершены, но ассеты не объявляются безупречным production art. Качественная временная оценка использовала contact sheets/соседние кадры и декодированные GIF timings; live gameplay/Unity playback не проверялись.

## Экспорт рыцаря и тайминг

Основной source: `examples/phase5/iron-ember/knight/source.aseprite`. Bundle: `knight/bundle/sheet.png` и `manifest.json`. Каждый кадр64×64, trimming отсутствует, top-left rect и bottom-left unity_rect проверены относительно texture_height. Pivot общий: normalized bottom-left **(0.5,0.09375)**, то есть опора на границе пикселей(32,58) в исходном top-left canvas. Источник содержит15 разных RGBA кадров.

Tags: idle1..1, walk2..9 (repeats0), attack10..15 (repeats1). Separate walk:110/85/90/95/110/85/90/95ms, attack:100/160/80/60/90/180ms, fire:80/70/80/90/80/70/80/90ms. GIF округляет85/95 до80/90ms; source/manifest сохраняют исходные значения. Attack GIF циклически повторяется для просмотра и не является проверкой one-shot поведения в движке. Unity import/playback — **not run**.

Соседние pixel deltas, включая loop join, записаны в evidence.json. Разница last→first не равна нулю и сама по себе не доказывает плавность. Отдельно проверены число различимых кадров, ground bounds и game rect/pivot.

## Метрики и trace

Фактический [evidence.json](../examples/phase5/iron-ember/evidence.json), [trace.jsonl](../examples/phase5/iron-ember/trace.jsonl), [iterations.json](../examples/phase5/iron-ember/iterations.json). Всего344 calls, включая setup/polling/discovery. В trace нет image base64, токенов bridge и чужих editor document records; изображения представлены byte counts/SHA-256. Абсолютный workspace заменён на `<workspace>` в переносимой копии.

`input_json_bytes` — сериализованные name+arguments; `output_json_bytes` — SDK CallToolResult JSON, включая исходный base64 изображения, хотя в сохраняемой trace он заменён hashes. Это не полный wire traffic: JSON-RPC envelope/framing не учитываются. Это также **не model tokens**. Model-token accounting недоступен и отмечен unavailable.

`elapsed_call_ms` — сумма измеренных latencies соответствующих RPC; не включает принятие художественных решений и idle review. Отдельный wall span от первого trace write до final.json —792612.6774ms (около13.2минут), включает промежуточный просмотр/авторинг всех семи trials, но не подготовку skill до run. Не является персональным labor time для каждого ассета и не заменяет perf suite Phase6.

| Trial | Calls | RPC elapsed ms | Input JSON bytes | Output JSON bytes | Max input / output |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sword | 21 | 1291.36 | 6972 | 127128 | 1657 /27611 |
| Knight | 37 | 2507.60 | 89661 | 165744 | 5081 /27903 |
| Walk | 52 | 3972.56 | 129492 | 223233 | 4989 /27907 |
| Attack | 44 | 3024.38 | 97892 | 205115 | 5080 /27905 |
| Dungeon | 71 | 2383.61 | 47340 | 187972 | 13707 /27685 |
| Items | 21 | 3705.55 | 21724 | 150644 | 6966 /30305 |
| Fire | 53 | 2509.67 | 21636 | 172123 | 935 /29308 |

Остальные45 calls — setup/discovery/ping polling. Эти числа не выдаются за статистику p50/p95 или cold-start performance.

## Проверки и воспроизводимость

65 tests passed; Ruff check/format clean. Новые проверки: все28 наборов artwork tool arguments/frame bounds, корректность bytes/hash trace, path confinement run ID, transport failure trace без повторения мутации. RED→GREEN наблюдались и для harness, и для дополнительной path/error проверки. Native practical run не подменялся batch редактированием файлов. Существующий полный suite содержит отдельно native batch/protocol/transport проверки.

Повторить на **новом** run ID с установленным и открытым editor:

```powershell
$env:ASEPRITE_MCP_PORT='9896'
.venv\Scripts\python.exe scripts\phase5_trials.py --run new-run --stage 0
# Просмотреть реальные previews, выбрать/адаптировать художественные правки.
.venv\Scripts\python.exe scripts\phase5_trials.py --run new-run --stage 1
.venv\Scripts\python.exe scripts\phase5_trials.py --run new-run --stage 2
.venv\Scripts\python.exe scripts\phase5_trials.py --run new-run --stage 3
.venv\Scripts\python.exe scripts\phase5_finalize.py --run new-run
```

Новые клиенты перечитывают handles по уникальным именам слоёв; старые MCP handles не переиспользуются. Существующие pass previews/save/export paths не перезаписываются. При неизвестном исходе script останавливается; автоматического replay нет. Не запускайте одновременно другой клиент на том же port. Переупаковка существующего example отвергается.

## Итоговое независимое ревью

Свежий reviewer: Critical0 / Important0 / Minor0. Повторно запущены65 tests и Ruff Phase5 scripts. Проверены344 trace records/0errors, per-asset metrics,40preview SHA-256 против ImageContent, побайтовое совпадение исходников/bundles с native outputs, отсутствие bridge secret и корректность переносимых paths. Просмотрены все28 pass images и3×3/room. Все21 правка признаны содержательными. Forward test skill отверг recolored-circle items, shifted-copy fire, rename/scale improvements и JSON-bytes-as-tokens; включил фактический preview/correction и1–5 scores.

Всего measured input416127 / output1270511 JSON bytes; summed RPC latency20120.9539ms. Max input13707 / output30305bytes.45 setup calls учтены в total344, но не в per-asset columns. Повторное ревью и fix pass не потребовались, deferred minors отсутствуют.

Final: Ruling: independent real GUI execution не повторено reviewer — native trace/ImageContent/source hashes и собственный live SDK run приняты как evidence — стоимость ошибки: непокрытые GUI-сценарии могут остаться.

Final: Ruling: субъективная плавность при реальном воспроизведении на скорости не сертифицирована — art judgment основан на contact sheets/соседних кадрах и decoded GIF timings, не подменяется фактом distinct frames — стоимость: анимации могут требовать дальнейшей временной полировки.

Final: Ruling: Unity import/playback не выполнялись — проверены bundle geometry/tags/pivot, интеграция не обещана — стоимость: importer/game-state behavior могут потребовать адаптации.

Final: Ruling: world-motion foot sliding не проверен — это guarded in-place walk с устойчивой ground boundary; world displacement отдельно не моделировался — стоимость: при выбранной скорости перемещения возможна коррекция stance foot path.

Final: Ruling: release readiness Phase6–7 не заявляется — текущие measurements не заменяют perf/fault/reconnect/release gates — стоимость: остаются неиспытанные эксплуатационные/интеграционные сценарии.
