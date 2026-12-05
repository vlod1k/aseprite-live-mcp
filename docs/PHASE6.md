# Phase 6 — оптимизация и устойчивость

5 декабря 2026. Функциональный gate выполнен с ограничениями измерений ниже. Phase 7 clean-install/release gate отдельно и не объявляется выполненным.

## Результат и измерения

Windows 11 build26300, AMD Ryzen5 5600 (6 cores/12 logical), RAM34234892288 bytes, Aseprite1.3.18.6/API41, Python3.14.9, MCP SDK2.3.0. Полные p50/p95, число samples/calls, SDK JSON bytes, RSS/private commit и cumulative peak — [performance.json](../benchmarks/phase6/performance.json).

Настоящий SDK stdio → WebSocket → отдельный GUI-профиль `ASEPRITE_USER_FOLDER`; batch не заменял live-запросы. После каждого случая проверены пиксели двух углов. Значения — p95 командного roundtrip, миллисекунды:

| Размер | grid | RLE | raw pixels | rectangle batch |
| --- | ---: | ---: | ---: | ---: |
|32×32|31.19|46.83|57.46|61.99|
|64×64|36.28|47.54|157.45|145.21|
|256×256|83.56|91.76|2187.61|2193.97|
|1024×1024|1507.69|1561.96|35059.23|34414.06|

Финальные ping/state p95 —32.29/31.32ms; preview64 uncached/cached —58.06/31.70ms. Цели <200/<200/<500/<1000ms для ping/state/preview64/grid64 достигнуты на этой машине. Старт нового stdio-сервера до первого connected ping включает reconnect редактора: финальный warm-profile cold-start p50/p95 сохранён отдельно в JSON; это не холодная загрузка ОС/редактора.

Для64×64 —20 измеренных samples после warmup. Для остальных —3, кроме raw/batch1024: один измеренный sample после warmup. Его p50=p95 — одно наблюдение, без статистической гарантии.1024×1024 —16 явных tile256×256,16 вызовов/Undo steps на обновление. Это не одна транзакция мегапикселя. Auxiliary preflight state reads, подготовка аргументов, invalidation draws, warmup и сбор memory/bytes исключены из командной latency. `preflight_state_calls`/`revision_refreshes` включают warmup, `calls`/JSON bytes — только измеренные команды. Точные model tokens и network framing bytes не измерялись.

До оптимизации grid/RLE разворачивались Python в массив каждого пикселя. Теперь компактные rows/runs доходят до Lua; цвета кодируются нативно, рисование идёт в detached Image, присвоение cel.image — внутри одной transaction. Raw и mixed batch сохраняют прежний путь. Сравнение legacy grid64 (HEAD9a7e59a drawing tools + исправленный transport) с финальным —149.44→36.28ms p95, около4.1×. Полная дооптимизационная матрица не завершена: ранние измерения признаны недействительными после обнаружения пустых native JSON arrays; сохранён корректный контроль grid64 и полная16-case итоговая матрица. Это явно ограничивает before/after выводы.

Пик RSS редактора в большом прогоне —733.9MiB с открытыми документами и Undo.256MiB — бюджет отдельных операций, не общий предел GUI/Undo. Grid/RLE ограничены262144 pixels/call, mixed batch512 operations, WS4MiB, JSON depth32, native queue64 и4MiB суммарного входного wire payload. Суммарная Lua allocator memory не измерялась; wire-byte quota не равна её размеру.

## Исправления

- Protocol2: client stream, monotonic sequence, deadline, exact canonical payload comparison, pending/cache dedup.256 результатов/16MiB/600s на обоих концах. Evicted/expired IDs не исполняются снова в том же stream.
- Retired client IDs не открываются повторно:256 tombstones на editor session, без вытеснения. После лимита новые streams отвергаются; нужен плановый restart редактора. Exactly-once между перезапусками не обещается.
- Один native WebSocket на жизнь plugin, один connect, встроенный autoreconnect. Lua Timer не запускает конкурирующие reconnect. До welcome исполнение приостановлено; busy guard предотвращает повторный вход через native UI loop. После exit старые callbacks игнорируются.
- До handshake допускается отбросить максимум4 старых buffered replies за3s. Они не аутентифицируют клиента и не закрывают unknown requests. Token/Origin/response shape остаются проверяемыми.
- Cancellation после отправки сохраняет request_id/unknown guard; corrupt cached status не снимает неизвестность; duplicate response не заменяет первый результат. После editor restart старые handles отвергаются, прежние unknown записываются исторически и не повторяются.
- Native JSON arrays требуют `ipairs`; objects — `pairs`; null имеет nil length. Установленный API подтверждён probes и wire→pixel regression. Все ранние Phase6 drawing timings до исправления исключены.

Случай `STATE_CONFLICT` на больших raw updates сохранён как консервативный отказ. Наблюдался image.version0→1 при том же image ID; отдельный полный readback1024² содержал ровно ожидаемый цвет. Причина native bump не установлена. Production revision check не ослаблен. Финальный harness читает свежие preconditions перед каждой новой tile-командой; отклонённые команды не посылаются повторно. Длительные native permission dialogs также могут дать timeout/unknown: сначала подтвердить доступ в GUI, затем выяснять request status.

## Staging

Save, preview, animation snapshot/tileset, checkpoint/restore используют `.staging/managed/j-<uuid>` с persisted lease. Admission:32 jobs/512MiB reserved-or-observed bytes; preview16MiB, animation/tileset80MiB, save/restore/checkpoint256MiB reservation. Это контроль допуска, не OS hard quota для уже пишущего native файла. После завершения свои файлы удаляются; unknown/cancelled writer сохраняется.

`get_staging_status` показывает jobs/invalid/quota. `cleanup_staging` удаляет только finished jobs либо запись, чьё завершение доказано response cache той же editor session и исходного client ID. Cache miss/expiry, другая session, local lease после crash и подозрительные файлы сохраняются и могут блокировать новый admission. Старые `.staging` вне managed не очищаются. Нет age-only удаления неизвестного writer, recursive cleanup или обхода symlink/junction. Против полностью враждебного процесса того же пользователя остаётся общая Windows filesystem race-модель из ARCHITECTURE.md.

## Доказательства

- **91 passed, skipped0:** полный pytest unit/protocol/real WebSocket/native Aseprite batch suite. Ruff check/format выполнены отдельно. Symlink privilege доступна; Windows junction и8-thread no-clobber race действительно выполнены.
- **100 циклов:** настоящий WS + stateful fake editor, commit→disconnect→cached recovery, без double commit/pending leak. Это не100 native editor cycles.
- **10 финальных native GUI cycles:** [native-faults.json](../benchmarks/phase6/native-faults.json), один созданный слой на потерянный ответ, cached recovery, нулевые pending/unresolved. Unknown-save lease удалён только после cache proof. Реальный restart собственного PID: новый session, stale handle rejected, прежний unknown исторически сохранён без replay.
- **GUI MCP filesystem smoke:** [gui-smoke.json](../benchmarks/phase6/gui-smoke.json): inactive target/foreign tab preservation, Undo/stale rejection, PNG preview, новое сохранение, checkpoint/restore, two-frame sheet, jobs0/invalid0 после завершения. Время native permission dialogs включено в smoke, не в perf; harness timeout45s только для этой настройки, production default10s. Разрешения подтверждены штатным UI по видам доступа, без full-trust/INI bypass.
- **Native batch:** RGB/grayscale/indexed с transparent index2, Unicode, отрицательный origin со skipped dots, cel offset, selection, linked/locked guards, Undo/Redo, invalid late input без частичной мутации; queue expiry/TTL/eviction/reentrant execution/retired streams.
- **WS/security:** до отправки/после commit/cancellation, delayed/duplicate/corrupt replies, invalid/deep/oversized JSON, token/Origin и второй peer. Expiry/очередь проверены native batch с управляемыми часами, не длительным600s ожиданием в GUI.
- **Независимое ревью:** исправлен Important replay после A→B→A; дополнительный busy guard и benchmark preflight пересмотрены. Оставшихся confirmed Critical/Important/Minor нет. Рецензент не запускал GUI; его restricted test attempt прерван и не считается passing evidence.

Не проверены:100 native reconnect cycles, долгий soak/утечки за часы, точный process peak внутри каждой операции, hostile same-user OS races, полная legacy performance matrix, clean-install/uninstall/doctor, Unity Editor import и повторный Codex vision workflow после Phase6. Последние release/integration проверки относятся к Phase7; прежний Phase5 vision/art gate не выдаётся за повторный Phase6 vision test.

## Источники и повторение

Изменения оригинальные; чужой код не переносился. Поведение сверялось с [официальным WebSocket API](https://github.com/aseprite/api/blob/main/api/websocket.md), Context7 и native probes. Изоляция соответствует [ASEPRITE_USER_FOLDER](https://aseprite.org/docs/preferences-folder); память — [GetProcessMemoryInfo](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo).

`scripts/phase6_bench.py --label <новое-имя> --port <свободный> --samples 5` создаёт собственный GUI-профиль. Сначала разрешить loopback/файловые операции в native UI; не включать это ожидание в perf. Не запускать одновременно с другим клиентом на том же порту. Private editor logs/config/tokens остаются в gitignored `.runtime`; опубликованы только очищенные метрики. Новый label обязателен для нового профиля. `phase6_native_faults.py` с `--restart` допустим только для принадлежащего этому harness профиля/PID.

Расширение обновлено в AppData с прежними root/token/port9896, hashes сверены. Глобальный пользовательский редактор не перезапускался. Для применения: сохранить свою работу, перезапустить Aseprite и открыть новый чат Codex для обновлённого набора tools. Чистая установка/пакетирование остаются Phase7.
