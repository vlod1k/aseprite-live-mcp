# Aseprite Live MCP

**Создавайте и дорабатывайте pixel art вместе с AI-агентом — прямо в Aseprite.**

Aseprite Live MCP подключает Codex и другие MCP-клиенты к открытому редактору. Агент рисует на слоях, собирает анимацию, получает PNG-превью и вносит правки по результату. Вы видите изменения в Aseprite и можете отменить их через Undo.

**Windows · Live editing · Animation · PNG feedback · MIT**

[Скачать v0.1.0](https://github.com/vlod1k/aseprite-live-mcp/releases/tag/v0.1.0) · [Быстрый старт](#быстрый-старт) · [Примеры](#создано-через-mcp) · [Инструменты](docs/TOOLS.md)

> Версия 0.1.0 — release candidate. Проверенный редактор: Aseprite 1.3.18.6 / API 41 на Windows. Aseprite приобретается и устанавливается отдельно.

## Создано через MCP

| Ходьба · 8 кадров | Атака · 6 кадров | Огонь · 8 кадров |
| :---: | :---: | :---: |
| ![Рыцарь: ходьба](examples/phase5/iron-ember/walk/animation.gif) | ![Рыцарь: атака](examples/phase5/iron-ember/attack/animation.gif) | ![Анимация огня](examples/phase5/iron-ember/fire/animation.gif) |

Эти примеры созданы в настоящем Aseprite через MCP. Для каждого сохранены редактируемый исходник, черновик, три прохода улучшений и экспорт.

![Рыцарь 64×64: финальные кадры idle, walk и attack](examples/phase7/knight/pass-3-contact.png)

[Галерея семи примеров](examples/phase5/iron-ember/README.md) · [Демо из установленного пакета](examples/phase7/knight/README.md) · [Исходник рыцаря](examples/phase7/knight/pass-3.aseprite) · [Unity sheet и manifest](examples/phase7/knight/unity)

## Что умеет

| Возможность | Что можно сделать |
| --- | --- |
| Рисование | Пиксели, символьные сетки, линии, фигуры, полигоны, заливка, текстуры и дизеринг |
| Слои и выделения | Вложенные группы, копирование и слияние слоёв, маски, copy/paste, отражение и nearest-neighbor масштабирование |
| Палитры | Чтение и извлечение цветов, градиентные ramps, замена и сокращение палитры; RGB, grayscale и indexed с одной общей палитрой |
| Анимация | Кадры, длительности, теги, contact sheets и сравнение кадров |
| Визуальная обратная связь | PNG-превью холста, слоя или области; чтение пикселей, метрики силуэта и кандидаты визуальных дефектов |
| Экспорт | PNG sequence, GIF, sprite sheet, Unity PNG/JSON bundle и ограниченный native tileset export |
| История | Транзакционные изменения, Undo/Redo, checkpoints и восстановление в новый документ |

В комплект входит отдельный [pixel-art skill](skills/aseprite-pixel-art/SKILL.md): палитра, силуэт, свет, анимация и цикл «посмотреть → исправить → экспортировать». Художественные решения принимает подключённый агент. В сервере нет встроенной LLM, отдельных платных AI-вызовов или телеметрии.

## Быстрый старт

### 1. Подготовьте окружение

- Windows с установленным **Aseprite**. Проверена версия **1.3.18.6 / API 41**.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) в `PATH` — установщик использует его для Python и зависимостей.
- **Codex CLI** в `PATH` — для автоматической регистрации MCP. Для другого клиента доступен режим `-NoRegister`.

### 2. Установите

Скачайте **`aseprite-live-mcp-0.1.0-windows.zip`** из [релиза v0.1.0](https://github.com/vlod1k/aseprite-live-mcp/releases/tag/v0.1.0), распакуйте и откройте PowerShell в папке архива:

```powershell
.\scripts\install.ps1
.\scripts\doctor.ps1
```

Установщик создаст отдельный Python runtime, установит Lua-расширение и skill, затем зарегистрирует MCP-сервер `aseprite_live` в Codex. Python вручную устанавливать не требуется. Для проверки загруженных файлов в релизе есть `SHA256SUMS`.

Те же команды работают из checkout репозитория: установщик соберёт wheel через uv.

### 3. Откройте редактор и начните работу

Сохраните свою работу и перезапустите Aseprite. Разрешите сетевой и файловый доступ расширению, если редактор покажет запрос. Откройте новый чат Codex, чтобы он обнаружил инструменты `aseprite_live`.

Например:

> Создай спрайт меча 32×32 с ограниченной палитрой. Покажи увеличенное превью, улучши читаемость силуэта и сохрани исходник и PNG под новыми именами.

> Создай рыцаря 64×64 с анимацией ходьбы из восьми кадров. После просмотра contact sheet исправь позы и тайминг, затем экспортируй sprite sheet с JSON.

> Проанализируй активный спрайт, покажи возможные одиночные пиксели и проблемы контраста. Перед исправлениями создай checkpoint.

## Как это работает

```text
Codex / MCP-клиент
        ↕ stdio
Python MCP-сервер
        ↕ аутентифицированный WebSocket · 127.0.0.1
Lua-расширение → открытый документ Aseprite
        ↳ PNG-превью → агент → следующий проход правок
```

Клиент сам запускает Python-процесс. Lua меняет документ в редакторе; live-запросы не подменяются файловым batch-редактированием. Набор операций рисования или редактирования выполняется в одной транзакции документа и соответствует одному шагу Undo.

Перед изменениями агент читает состояние и передаёт `sprite_id` с `expected_revision`. Если документ уже изменился, сервер отклоняет устаревший запрос. Сохранение создаёт **новую копию**, а восстановление checkpoint открывает **новый документ**.

## Настройка и диагностика

По умолчанию используется порт **9896**. Компоненты установки хранятся отдельно от проекта:

| Компонент | Путь по умолчанию |
| --- | --- |
| Runtime и manifest | `%LOCALAPPDATA%\aseprite-live-mcp` |
| Рабочие изображения и checkpoints | `%LOCALAPPDATA%\aseprite-live-mcp\assets` |
| Расширение Aseprite | `%APPDATA%\Aseprite\extensions\aseprite-live-mcp` |
| Художественный skill | `%USERPROFILE%\.agents\skills\aseprite-pixel-art` |

Для своей папки изображений или другого порта:

```powershell
.\scripts\install.ps1 -Workspace 'C:\Art\Assets' -Port 9917
```

<details>
<summary>Путь к Aseprite, отдельный профиль и другой MCP-клиент</summary>

Если автоматический поиск через реестр и Steam не нашёл редактор, передайте `-AsepriteExe`:

```powershell
.\scripts\install.ps1 -AsepriteExe 'C:\Program Files (x86)\Steam\steamapps\common\Aseprite\Aseprite.exe'
```

`-StateDirectory` выбирает каталог runtime/manifest; передавайте тот же путь в `doctor.ps1` и `uninstall.ps1`. `-AsepriteUserDirectory` выбирает профиль редактора. Для такого профиля при запуске Aseprite также задайте `ASEPRITE_USER_FOLDER` с этим путём.

Для другого MCP-клиента установите с `-NoRegister` и настройте stdio:

```json
{
  "command": "C:\\Users\\YOUR_USER\\AppData\\Local\\aseprite-live-mcp\\runtime\\Scripts\\python.exe",
  "args": ["-m", "aseprite_mcp.server"],
  "env": {
    "ASEPRITE_MCP_ROOT": "C:\\Users\\YOUR_USER\\AppData\\Local\\aseprite-live-mcp\\assets",
    "ASEPRITE_MCP_PORT": "9896"
  }
}
```

Замените `YOUR_USER` и пути на свои. Это поля подключения, а не полный конфиг конкретного клиента. Токен передавать клиенту не нужно. `-NoSkill` отключает установку skill. При переустановке сначала удалите прежнюю управляемую установку, если хотите отказаться от уже зарегистрированного компонента.

</details>

Локальная диагностика не меняет документы. Для проверки GUI-соединения и PNG активного документа:

```powershell
.\scripts\doctor.ps1 -Live -Preview -Timeout 30
```

Live-диагностика запускает собственный MCP-процесс: сначала остановите другой клиент на этом порту. Поддерживается один клиент и один редактор на порт.

| Проблема | Что проверить |
| --- | --- |
| `PORT_IN_USE` | Другой MCP-процесс занимает порт; остановите его или переустановите с другим портом |
| `No authenticated GUI handshake` | Aseprite перезапущен, выбран нужный профиль, запросы доступа разрешены |
| `STATE_CONFLICT` | Перечитайте состояние документа перед следующей правкой |
| `OUTCOME_UNKNOWN` | Проверьте `request_status` и состояние; автоматически повторять изменение нельзя |
| `MODIFIED_OWNED_FILE` / `UNMANAGED_INSTALL_DESTINATION` | Проверьте существующие файлы: установщик сохраняет изменённые и посторонние компоненты |
| `REGISTRATION_NOT_OWNED` | Запись Codex изменена вне установщика; проверьте её перед обновлением |

Удаление:

```powershell
.\scripts\uninstall.ps1
```

Удаляются только подтверждённые компоненты установки. Изображения, checkpoints, токен в workspace и изменённые или посторонние файлы сохраняются. Если удаление завершилось частично, проверьте отчёт.

## Ограничения

- Windows — проверенная платформа установки. Требуется Python 3.12+; локальные испытания выполнены на 3.14.9. Проверенный MCP SDK — 2.3.0. Поддержка других сборок Aseprite отдельно не подтверждена.
- Растровое редактирование не поддерживает reference, tilemap и background layers как цели. Локальная запись в linked cels отклоняется; палитры, меняющиеся по кадрам, не поддерживаются.
- Холст — до 2048×2048; пакет рисования — до 512 примитивов и 262144 развёрнутых пикселей; пакет document edits — до 128 операций. Остальные лимиты приведены в [справочнике](docs/TOOLS.md).
- Save-copy сохраняет исходные filename и modified flag: открытый документ может оставаться несохранённым. Перезапись и автоматический discard не предоставляются. Checkpoints не восстанавливают историю Undo.
- Анализ возвращает измерения и кандидатов дефектов. Намеренные блики, текстуры и частицы тоже могут попасть в список; художественное качество оценивает агент.
- Unity bundle содержит PNG и JSON с кадрами, тегами, длительностями и pivot. Unity importer не поставляется; импорт в движок не проверен.
- При потере ответа timeout не доказывает rollback. Кеш результатов ограничен; exactly-once между перезапусками не обещается. Loopback и токен не изолируют сервер от враждебного процесса того же пользователя.

## Разработка и документация

```powershell
uv sync --locked
uv run --locked ruff check src tests scripts
uv run --locked ruff format --check src tests scripts
uv run --locked pytest -q -ra
```

Тесты разделяют unit, stdio MCP, WebSocket peer и настоящий Aseprite batch. GUI-сценарии и Codex vision проверяются отдельно. Зафиксированный полный прогон release candidate: **117 passed**; детали и непроверенные сценарии — в [отчёте Phase 7](docs/PHASE7.md). Результат hosted CI проверяйте во вкладке [Actions](https://github.com/vlod1k/aseprite-live-mcp/actions).

Локальная сборка wheel, sdist, Windows ZIP и контрольных сумм в новую папку:

```powershell
.\scripts\build-release.ps1 -OutputDirectory dist\my-release
```

| Документ | Содержание |
| --- | --- |
| [Инструменты](docs/TOOLS.md) | Аргументы, адресация, транзакции, цвета, экспорт и восстановление |
| [Pixel-art skill](skills/aseprite-pixel-art/SKILL.md) | Художественный workflow для подключённого агента |
| [Release notes](docs/RELEASE_NOTES.md) | Состав версии 0.1.0 и ограничения |
| [Проверки релиза](docs/PHASE7.md) | Установка, GUI, Codex vision, удаление и повторная установка |
| [Архитектура](ARCHITECTURE.md) | Протокол, безопасность и работа с документами |

## Лицензия

Собственный код проекта распространяется по [MIT](LICENSE). Сведения о зависимостях и источниках — [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Aseprite не входит в поставку и распространяется на условиях своей лицензии.
