# Phase 3 — анимация и экспорт

Дата: 4 декабря 2026. Реализация в текущем рабочем дереве; Phase 4 не входит в этот этап.

## Контракт

- Кадры: список, вставка пустого, копирование после исходного, удаление, активный кадр, длительность в миллисекундах. Frame wrappers разрешаются заново после каждой операции; клиент перечитывает 1-based индексы из результата. Максимум 256 кадров, 128 операций на один Undo.
- Теги: создание/обновление/удаление, диапазон, четыре направления и repeats. Теги включены в fingerprint revision. Неоднозначные имена отклоняются.
- Readback: выбранный кадр, labelled contact sheet на checker, точная RGBA-разница с прозрачностью, список linked cels.
- Экспорт: revision-pinned live RGBA snapshot, затем PNG sequence / GIF / sheet / Unity PNG+JSON. Native tileset через документированный ExportSpriteSheet. Никакой batch-подмены live-запросов.
- Новые каталоги публикуются целиком через no-clobber rename на Windows. Исходный документ и его filename/modified не изменяются экспортом. Unity rects переведены в bottom-left, размеры кадра постоянны, pivot нормализован и явно описан. Импорт в Unity не проверен.

## Проверки

Первый RED: новые тесты вернули UNKNOWN_OPERATION и ModuleNotFoundError. После реализации два теста прошли; затем покрытие расширено до семи тестов Phase 3.

Реальный Aseprite batch: кадры/теги/durations, один Undo, rollback пакета, last-frame guard, сдвиг индексов, копирование не первого кадра, inactive target, неверный активный кадр, заблокированные слои, linked cels, восемь отличающихся RGBA PNG, native tileset и явные отказы для неподдержанных наборов. Pure Python: GIF durations/прозрачность/direction, sheet/Unity coordinates/pivot, no-clobber bundle, RGBA-diff, валидация схемы. Stdio protocol: обнаружение шести новых tools и отказ неполной операции.

GUI smoke `scripts/phase3_smoke.py`: настоящий SDK Client → stdio server → WS → открытый Aseprite; создаёт только свой sprite 16×16, восемь различимых кадров с 80..150 мс и тегом bounce. Проверяет выбранный preview при другом активном кадре, contact sheet, diff, четыре формата, восемь разных crop в sheet 64×32, GIF timings/loop/alpha, отказ перезаписи, rollback и сохранение новой .aseprite-копии. Успешный запуск на порту 9895: 22 успешных вызова и 2 отрицательные проверки, exit 0. Протокол результата: `.runtime/phase3-result.json`; contact: `.runtime/phase3-contact.png`.

GUI выявил числовую особенность Lua JSON: индекс 1.0 образовывал файл `1.0.png`, тогда как Python ожидал `1.png`. Regression с явными float-интегралами воспроизвёл ошибку (RED); `%d.png` дал GREEN и сквозной GUI gate прошёл.

Дополнительное укрепление: предел duration 65535 мс; tileset export проверяет наличие результата и ограничивает размер, неподвязанные и несколько разных связанных tileset отклоняются до команды. Соответствующие тесты сначала RED, затем GREEN.

## Ограничения и решения

- Адресация кадров — обновляемые индексы, без обещания постоянных handles. Повторный запрос с устаревшей revision не мутирует документ.
- GIF: порог alpha 128, квантование 255 видимых цветов, tick 10 мс/min10; manifest сохраняет original timing. gif_loops задаётся независимо от tag.repeats; Aseprite repeats сохраняется как source metadata.
- Ping-pong playback — один период без повторения крайних кадров на стыках; source tags сохранены отдельно. PNG/sheet хранят каждый исходный кадр один раз, порядок проигрывания задаёт manifest.
- Native tileset испытан batch, GUI smoke использует PNG/GIF/sheet/Unity. Создание/рисование tilemap не добавлялось.
- Atomic directory publication пока только Windows; неизвестный исход запроса сохраняет staging. Автоматическая квота/retention остаётся будущей работой.
- Художественная walk-cycle, Unity import и повторный Codex vision не заявляются: это последующие отдельные испытания.

## Итоговое ревью и verification

Свежий независимый reviewer прочитал diff и новые модули, запустил шесть исходных Phase 3 tests и дополнительные реальные batch probes. Найдено одно Important: изменения tile images и привязки layer.tileset не меняли revision, что позволяло экспорт по устаревшей версии. Исправление включает tileset count/name/baseIndex, tile image identity/version/dimensions и binding слоя в fingerprint.

Final: fixed tileset revision bypass — `test_tileset_edits_and_binding_invalidate_revision` RED→GREEN; проверены transactional tile pixels, Undo, binding и отказ stale export до записи. Full suite **37/37**, Ruff check clean. Единственная fix pass; повторное ревью вместо тестов не запускалось.

Final: minor (deferred): definite bridge errors (STATE_CONFLICT, неверный диапазон) тоже оставляют приватные staging-каталоги; cleanup начинается после успешного bridge.call. Пользовательские файлы не затрагиваются, но каталоги накапливаются. Автоматическая очистка и quota остаются последующими этапами. При неизвестном исходе staging намеренно сохраняется.

Final: Ruling: GUI behavior — собственный настоящий GUI smoke покрывает gate; независимый reviewer GUI не запускал. Стоимость ошибочного решения: остаётся риск непокрытого GUI-сценария.

Final: Ruling: installed extension — собственная установка и smoke проверяют окончательные Lua-файлы/регистрацию. Reviewer установку не менял. Стоимость ошибки: несовпадение рабочей копии с установленным расширением; финальная установка и повторный smoke снижают этот риск.

Final: Ruling: Unity importing — не заявляется, importer не входит в этап; проверены PNG/JSON, размеры, rect origins и pivot. Стоимость ошибки: bundle может потребовать адаптации при интеграции с конкретным Unity importer.

Final: Ruling: Windows filesystem race resistance — проверены no-clobber publication и исходный Windows rename; стресс-тест враждебной гонки файловой системы не выполнялся. Доверенный workspace и процесс того же пользователя остаются моделью текущей версии; стоимость ошибки — непокрытая гонка при внешнем изменении путей.

Источники подтверждённых API: [Sprite/frame/tag](https://github.com/aseprite/api/blob/main/api/sprite.md), [Tag](https://github.com/aseprite/api/blob/main/api/tag.md), [ExportSpriteSheet](https://github.com/aseprite/api/blob/main/api/command/ExportSpriteSheet.md), [Tile.image](https://github.com/aseprite/api/blob/main/api/tile.md). Чужой код не переносился.
