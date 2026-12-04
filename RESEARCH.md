# Aseprite MCP — технический аудит

Дата: 4 декабря 2026. Статус: исследование для выбора архитектуры, до разработки.

## Границы достоверности

Изучены публичные README, лицензии, доступные исходники и документация через web и Context7. Чужие серверы не устанавливались и их тесты здесь не запускались. Оценка надёжности ниже — сравнительная инженерная оценка по доступным материалам, а не сертификация.

GitHub API из shell недоступен по DNS; web показывает часть страниц из кеша. Поэтому даты истории обозначают последние **видимые** коммиты, а не гарантированное состояние HEAD на дату аудита. До заимствования кода нужно получить конкретный SHA, повторно проверить лицензию этого дерева и запустить его тесты. Код пока не скопирован.

## Проверка локального окружения

| Проверка | Результат |
| --- | --- |
| Рабочая папка | Пустая; `git status --short` сообщает, что Git-репозитория нет |
| Aseprite | `C:\Program Files (x86)\Steam\steamapps\common\Aseprite\Aseprite.exe` |
| Версия Aseprite | `--version`: `Aseprite 1.3.18.6-x64`; ProductVersion: `1,3,18,6` |
| Lua API | Реальный диагностический batch-запуск: `api_version=41` |
| Возможности Lua | `WebSocket`, `Timer`, `json.encode`, `json.decode`: `function` |
| GUI | Диагностика выполнена с `--batch`, `ui=false`; подключение к открытому GUI не проверено |
| Codex | `codex-cli 0.166.0`; версию оболочки desktop отдельно установить не удалось |
| uv | `uv 0.13.7 (316c827e0 2026-11-03 x86_64-pc-windows-msvc)` |
| Python | `python` указывает на недоступный WindowsApps alias; `py -0p`: `No installed Pythons found!` |
| uv Python | Перечисление не завершилось из-за повторных отказов записи в кеш; наличие управляемого uv Python не установлено |

Диагностика Aseprite создала только временный Lua-файл, напечатала сведения API и удалила временные файлы. Код завершения Aseprite: 0. Документы и пользовательские изображения не открывались и не изменялись. Результат:

```json
{"api_version":41,"json_decode":"function","json_encode":"function","timer":"function","ui":false,"version":"1.3.18.6","websocket":"function"}
```

Повторная проверка версии (команда реально выполнена):

```powershell
& 'C:\Program Files (x86)\Steam\steamapps\common\Aseprite\Aseprite.exe' --version
codex --version
uv --version
py -0p
```

## Проверка существующих MCP

| Проект | Архитектура и полезные части | Ограничения для нашей задачи | Лицензия / актуальность |
| --- | --- | --- | --- |
| [giangdvdotdev](https://github.com/giangdvdotdev/aseprite-mcp) | Python stdio + WebSocket + Lua в GUI. Ближайшее соответствие live-редактированию; чтение холста как MCP PNG, операции рисования и кадров | Нет аутентификации, произвольные пути записи; сервер и bridge крупными файлами. Нужны строгие схемы, файловая политика и переработка Undo | [MIT](https://github.com/giangdvdotdev/aseprite-mcp/blob/main/LICENSE); pyproject 0.6.0; видимая история до 31.07.2026, кеш |
| [MalloyTheDev](https://github.com/MalloyTheDev/aseprite-mcp) | Python, batch + генерируемый Lua; развитые операции, анализ, разделённое core; полезен как источник алгоритмов и тестовых сценариев | Batch работает с сохранёнными файлами, не с несохранённым состоянием GUI. Большой каталог инструментов требует отбора | [MIT](https://github.com/MalloyTheDev/aseprite-mcp/blob/main/LICENSE); pyproject 0.11.0; история в кеше до 14.06.2026 отстаёт от других страниц |
| [Vollkorn-Games](https://github.com/Vollkorn-Games/aseprite-mcp) | TypeScript/Node, batch Lua; символьная матрица и PNG-превью полезны как образец интерфейса | Нет live GUI; перенос TS-ядра в Python не даёт прямой выгоды. Ошибки подпроцесса требуют дополнительной проверки | [MIT](https://github.com/Vollkorn-Games/aseprite-mcp/blob/main/LICENSE); видимая история до 01.03.2026, кеш |
| [Ydarn](https://github.com/Ydarn/aseprite-mcp) | Python stdio + CLI/Lua; workspace policy, резервные копии, отключённый по умолчанию trusted Lua | Экспериментальный файловый workflow; не управляет открытым документом. Часть исходников через web недоступна | [MIT](https://github.com/Ydarn/aseprite-mcp/blob/main/LICENSE); pyproject 0.1.0; дату последнего коммита подтвердить не удалось |

### Что обнаружено непосредственно в коде

В [server.py giangdvdotdev](https://github.com/giangdvdotdev/aseprite-mcp/blob/main/src/aseprite_mcp/server.py) есть корреляция UUID, 10-секундный timeout, единственное WS-соединение и возврат ImageContent через временный PNG. Handshake только логируется; аутентификация отсутствует. Один процесс содержит MCP и WS, поэтому несколько клиентов на одном фиксированном порту конфликтуют. Это хороший прототип транспорта, но недостаточная основа безопасности и управления сессиями.

В [main.lua giangdvdotdev](https://github.com/giangdvdotdev/aseprite-mcp/blob/main/plugin/main.lua) пакет рисует прямо в `cel.image:drawPixel`, внутри транзакции. Согласно [Image API](https://github.com/aseprite/api/blob/main/api/image.md#imagedrawpixel), сам `drawPixel` не создаёт Undo. Следовательно, одна обёртка transaction не обеспечивает требуемую историю для этих изменений; это статически выявленный риск, не воспроизведённый нами дефект upstream. Также RGBA packing в batch нельзя без проверки переносить на indexed/grayscale.

В [runner.py MalloyTheDev](https://github.com/MalloyTheDev/aseprite-mcp/blob/main/src/aseprite_mcp/core/runner.py) реализованы сериализация конфликтующих файловых запусков, ограниченное чтение вывода и обработка подпроцессов. В [paths.py](https://github.com/MalloyTheDev/aseprite-mcp/blob/main/src/aseprite_mcp/core/paths.py) есть запрет перезаписи по умолчанию и проверка шаблонов экспорта. Это кандидаты на адаптацию после проверки SHA и тестов; файловые блокировки не заменяют очередь операций GUI. [CI](https://github.com/MalloyTheDev/aseprite-mcp/blob/main/.github/workflows/ci.yml) содержит Python matrix; наличие конфигурации не доказывает текущий зелёный статус или GUI-интеграцию.

В [executor Vollkorn](https://github.com/Vollkorn-Games/aseprite-mcp/blob/main/src/aseprite-executor.ts) используется `execFile`, без shell-интерполяции. В просмотренном вызове нет явного timeout; catch может вернуть stdout/stderr после ошибки процесса. При переиспользовании интерфейса нужно обязательно отличать аварийное завершение от успеха.

### Вывод о надёжности и переиспользовании

По зрелости файлового ядра и защитным механизмам наиболее убедителен MalloyTheDev; по соответствию live-сценарию — giangdvdotdev. Без собственных запусков нельзя честно назвать какой-либо из них наиболее надёжным в эксплуатации Windows GUI.

Предложение: собственное модульное ядро, выборочная адаптация MIT-компонентов, без объединения четырёх серверов. До адаптации составлять реестр `проект → SHA → файл → лицензия → изменения → тест`. Сохранять copyright и текст разрешения в THIRD_PARTY_NOTICES. Лицензия API-документации не является лицензией бинарного редактора Aseprite; редактор в дистрибутив не включать.

Нет подтверждения, что какой-либо один исследованный проект покрывает всю комбинацию: live GUI + аутентификация + ограниченные пути + корректный Undo для batch + защита от устаревшего состояния + восстановление после потери ответа + проверенный визуальный цикл Codex. Многие отдельные художественные функции уже существуют; изобретать их заново без оценки переносимости не нужно.

## Проверка официального Aseprite API

| Компонент | Реальный API / способ | Ограничение |
| --- | --- | --- |
| Связь | [WebSocket](https://github.com/aseprite/api/blob/main/api/websocket.md): клиент, `connect`, `sendText`, события, reconnect | WS listener должен находиться в Python; Lua не является WS-сервером |
| Жизненный цикл | [Plugin](https://github.com/aseprite/api/blob/main/api/plugin.md): `init(plugin)`, `exit(plugin)`; Timer | Автозапуск, разрешения и повторное открытие GUI нужно проверить на 1.3.18.6 |
| Состояние | [app](https://github.com/aseprite/api/blob/main/api/app.md): sprites, sprite, frame, layer, version, apiVersion, events | Нет готового универсального редакторского revision; его ведёт bridge |
| Документы | [Sprite](https://github.com/aseprite/api/blob/main/api/sprite.md): создание, размеры, saveAs/saveCopyAs, close, кадры/слои/теги | API-объекты и ID не считать постоянными после перезапуска |
| Пиксели / превью | Image clone, drawPixel, bytes, drawSprite, saveAs | Учитывать позицию cel, rowStride и color mode; явный номер кадра |
| Undo | [Cel.image](https://github.com/aseprite/api/blob/main/api/cel.md#celimage) присваивание; app.transaction | Пиксели менять на копии, затем присваивать; внешние файловые записи transaction не откатывает |
| Слои | [Layer](https://github.com/aseprite/api/blob/main/api/layer.md): parent, stackIndex, visibility, opacity, blendMode | Группы и tilemap не эквивалентны обычным растровым слоям |
| Выделение | [Selection](https://github.com/aseprite/api/blob/main/api/selection.md): select/add/subtract/contains/origin | `origin` перемещает границу, а не пиксели; контент трансформировать отдельно |
| Анимация | [Frame](https://github.com/aseprite/api/blob/main/api/frame.md), [Tag](https://github.com/aseprite/api/blob/main/api/tag.md) | Кадры с 1; duration в секундах; после вставки нельзя полагаться на старый Frame wrapper |
| Экспорт | [ExportSpriteSheet](https://github.com/aseprite/api/blob/main/api/command/ExportSpriteSheet.md), Image PNG, копия документа для GIF | PNG+JSON не публикуются одной атомарной файловой операцией; нужен staging-каталог |
| Палитры | [Palette](https://github.com/aseprite/api/blob/main/api/palette.md), Sprite:setPalette | Изменение палитры и remap индексов — разные операции |
| Анализ | Собственные алгоритмы Python над снимком | Banding и stray pixels — эвристики; не автоматическое суждение о качестве |

[Changes.md](https://github.com/aseprite/api/blob/main/Changes.md) показывает различия API между версиями. Handshake должен объявлять реальные capabilities. Для первой поддержки предлагается проверенная установленная версия 1.3.18.6; более старые версии не обещать без тестовой матрицы.

## Проверка MCP SDK и изображений в Codex

Context7: `/aseprite/api` и `/modelcontextprotocol/python-sdk`; результаты сверены с официальными исходниками. Текущий [README SDK](https://github.com/modelcontextprotocol/python-sdk) использует v2 `from mcp.server import MCPServer`. Выбор: официальный SDK v2 с фиксацией конкретного релиза и lock после первого smoke test; FastMCP как отдельную зависимость не добавлять. Старые примеры v1 нельзя смешивать с v2. SDK и [API-документация Aseprite](https://github.com/aseprite/api/blob/main/LICENSE.txt) имеют MIT.

В [исходниках Codex](https://github.com/openai/codex/blob/main/codex-rs/core/src/mcp_tool_call.rs) `sanitize_mcp_tool_result_for_model` сохраняет image-блоки для модели с image modality и заменяет их текстом при отсутствии поддержки. Это подтверждает поддержку на уровне текущего исходного кода; это не end-to-end доказательство для установленного CLI 0.166.0 и конкретной desktop-сессии. [Документация MCP](https://developers.openai.com/codex/mcp) и локальный `codex mcp add --help` подтверждают stdio-регистрацию.

Обязательный gate Phase 1: реальный MCP PNG с различимыми цветными метками → установленный Codex → модель правильно считывает метки. До этого статус `Codex ImageContent: source-confirmed, runtime-unverified`. Всегда сохранять PNG в разрешённой папке и возвращать путь; GIF loop отдавать файлом, для визуального анализа возвращать PNG contact sheet.

## Неопределённости перед реализацией

1. Получить актуальные SHA и проверить выбранные компоненты upstream вне веб-кеша.
2. Установить рабочий Python 3.12+ после утверждения, uv cache разместить в разрешённой папке.
3. Испытать GUI extension init/exit, запросы разрешений, callbacks и Undo/Redo на настоящем Aseprite.
4. Проверить ImageContent через установленный Codex, не заменяя его тестом SDK-клиента.
5. Проверить сохранение через staging, исходное имя/modified flag и ошибки Windows locks.

Эти пункты не мешают согласовать направление, но блокируют заявление о готовом работающем MCP.
