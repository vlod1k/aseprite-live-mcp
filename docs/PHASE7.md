# Phase 7 — Release

Статус: функциональный gate локального release candidate выполнен. Дата:5 декабря2026. Публичная публикация и hosted CI не выполнялись.

## Поставка и установка

`scripts/build-release.ps1` создаёт wheel, sdist, Windows zip и SHA256SUMS в указанном output directory. Zip содержит wheel, requirements.lock, install/doctor/uninstall/runtime scripts, MIT/third-party notices, руководства и knight demo. Extension и skill встроены в wheel, config.lua создаётся только при установке. Бинарник Aseprite, token, private profile и runtime не распространяются. Полная история предыдущих фаз/документация находится в sdist/checkout; не все старые README ссылки входят в компактный Windows zip.

Installer выбирает explicit executable, затем registry/Steam libraries; проверяет native API41, Timer/WebSocket и занятость loopback-порта. Python устанавливается uv; runtime deps берутся из requirements.lock с hashes. Только одна управляемая запись `aseprite_live` меняется через native Codex CLI, без переписывания всего config.toml. Изменённые/посторонние extension/skill/config entry сохраняются с отказом или partial report.

Manifest содержит UUID владения, пути и SHA256 файлов, но не token. ACL token/config ограничивается текущим пользователем до записи секрета. Runtime inventory сверяется перед запуском/обновлением; cleanup после завершения Python удаляет лишь совпадающие inventoried files и известные пустые каталоги. Никакого recursive delete assets.

## Выполненные проверки

| Уровень | Результат |
| --- | --- |
| Unit/protocol/fake transport/native batch | 117 passed,30.07s, Windows/Python3.14.9; полный финальный запуск Phase7 |
| Статическая проверка | Ruff check clean,57 Python files format clean |
| Wheel/sdist | Allowlist Lua/skill/license, отсутствие private config/runtime/editor binary; импорт ресурсов из clean venv вне checkout |
| Реальная установка | Отдельные state/runtime/profile/skill/CODEX_HOME,31 pinned runtime dependencies; посторонняя MCP-запись сохранена |
| Doctor local | Passed из site-packages установленного runtime; конфигурация/версии/ACL-compatible access/resource hashes/CLI registration |
| Doctor live | Passed: Aseprite1.3.18.6/API41, protocol2, GUI state и настоящий PNG4×4 |
| Knight live workflow | Draft+3 correction passes через installed stdio→WS→GUI; исходники и previews сохранены |
| Unity artifact | 15 frames64×64,8 различных walk/6 attack,3 tags, точные duration_ms, rect origin и постоянный pivot0.5/0.09375 |
| Uninstall/reinstall | Реально удалены extension/skill/entry/3219 runtime files; assets сохранены, затем установка из Windows zip и doctor passed; SHA256 assets и unrelated Codex sentinel сохранены |
| Fresh Codex CLI vision | Exit0; get_editor_state+get_canvas_preview,2069B ImageContent; модель описала броню, красный щит с золотой эмблемой и меч,64×64/15frames |
| Независимое ревью | Четыре ownership/recovery finding исправлены RED→GREEN; финальное повторное ревью без Important findings |
| Hosted CI | Not run; workflow только подготовлен локально |
| Unity Editor import | Not run; importer не поставляется |
| Desktop Codex restart | Not run: текущий чат не закрывался; отдельный CLI smoke учитывается отдельно |

Обычный doctor не меняет документы и не создаёт token/assets. Он запускает capability batch probe во временном отдельном профиле. PNG-cache/staging создаётся только с явными `--live --preview`; default passed относится к локальным проверкам, GUI/PNG помечены not_run.

Свежий CLI запуск использовал существующую авторизацию пользователя и override-конфигурацию только этого процесса; глобальный config.toml не менялся, credentials не копировались. Доставка/ответ и SDK tool names сохранены в [codex-vision.json](../examples/phase7/knight/codex-vision.json). CLI usage:106462 input tokens,92672 cached,255 output; это отдельный vision smoke с большим tool context, а не цена художественного workflow.

Ревью исправило: точное сравнение прежней регистрации вместо широкой эвристики владения; запрет молча терять владение при opt-out reinstall; journal старых/новых hashes ресурсов; journal прежней регистрации при прерванной смене порта. Изменённые пользователем bytes/entries не принимаются за принадлежащие установке. Дополнительно повреждённые manifest shapes дают INVALID_INSTALL_MANIFEST.

## Художественная проверка

Исходный дизайн и tool arguments — собственные Phase5 helpers, повторно исполненные через настоящий MCP установленного пакета. Внешняя генерация итоговых PNG не использовалась.

1. Draft: броня плоская, позы одинаковые. Pass1 добавляет холодную светотень шлема/нагрудника, контакт/подъём стоп и позы меча. На contact sheet движение различается, материал читается лучше.
2. Pass1: щит пустой, корпус почти статичен, переход удара резок. Pass2 добавляет эмблему, навершие шлема, покачивание корпуса и arc cue атаки. Рыцарь получает акценты и подготовку/удар/возврат.
3. Pass2: ноги сливаются по тону, детали спорят с массами. Pass3 затемняет дальнюю ногу, расставляет малые блики/клёпки и дорабатывает дугу; задаёт walk/attack timing/tags. Передняя нога читается лучше, сохраняется общая ограниченная палитра.

Визуальная оценка финала: читаемость4/5, палитра4/5, целостность3/5. Это компактный программно воспроизводимый demo, а не production-ready character pack: поза корпуса жёсткая, щит слабо перекрывает руку, возможны лишние единичные блики. Метрики — наблюдения, не художественный вердикт. JSON bytes не приравниваются к model tokens (tokens unavailable).

Во время возобновления после паузы startup state был прочитан до открытия файла: мутации не отправлялись, затем источник подтверждён в GUI и stage продолжен. По ошибке одновременно оказались два собственных тестовых экземпляра; bridge отвергал дополнительное подключение. Оба PID подтверждены по executable+own startup и остановлены после экспорта. Пользовательские окна не завершались.

## Ограничения и источники

Локально проверена Windows3.14.9; Linux/Python3.12 и hosted CI ещё требуют удалённого запуска. macOS installer не поставляется. Один редактор/клиент на порт; параллельные install в один target не поддержаны. Новый desktop chat/tool discovery после перезапуска пользователем отдельно не подтверждались.

Packaging API сверены с Context7 `/pypa/hatch`, `/astral-sh/uv` и [uv package guide](https://docs.astral.sh/uv/guides/package/), [Hatch build configuration](https://hatch.pypa.io/latest/config/build/). Codex CLI registration сверена с [официальным MCP руководством](https://developers.openai.com/codex/mcp) и фактическими add/get/remove в private CODEX_HOME. MIT выбрана пользователем; чужой код в Phase7 не переносился. CI action SHA и provenance — THIRD_PARTY_NOTICES.md.
