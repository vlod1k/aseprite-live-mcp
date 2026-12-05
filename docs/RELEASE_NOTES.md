# 0.1.0 — локальный release candidate

5 декабря 2026. MIT для собственного кода; Aseprite в поставку не входит.

- Self-contained wheel: Python сервер, allowlisted Lua extension и отдельный pixel-art skill.
- Windows installer: discovery через реестр/Steam/explicit path, uv runtime, зависимости с hashes, отдельная запись Codex.
- Ownership manifest, проверка изменённых файлов и неразрушающее удаление. Assets/checkpoints сохраняются.
- Doctor: локальные проверки по умолчанию, opt-in GUI handshake и настоящий PNG.
- CI workflow Windows/Linux × Python 3.12/3.14; native GUI job запускается вручную на подготовленном лицензированном runner.
- Knight demo из установленного runtime: 64×64, walk8/attack6, три итерации и Unity PNG/JSON.

Проверенный native baseline: Windows, Aseprite1.3.18.6/API41, Python3.14.9, MCP SDK2.3.0. Другие Aseprite builds не сертифицированы. Python3.12 заявлен и включён в CI, но локально исполнялся3.14.9; hosted CI пока не запускался.

Известные ограничения: один stdio клиент/один редактор; нет произвольного Lua/shell tool; OUTCOME_UNKNOWN требует исследования, а не повтора. Unity importer не поставляется; проверены rects/pivots/timing, импорт в движок не выполнялся. Checkpoints не восстанавливают Undo history. GUI permission prompts пользователь разрешает в самом Aseprite. После обновления нужно сохранить свою работу, перезапустить Aseprite и открыть новый чат Codex.

Прерванный bootstrap до первого runtime inventory сохраняется и требует проверки или нового StateDirectory. Изменённый runtime автоматически не исполняется и не удаляется. uv cache и install logs сохраняются вне удаляемого runtime. Установка одновременно из нескольких процессов в одни и те же каталоги не поддерживается.

Артефакты и checksums собираются локально `scripts/build-release.ps1`; публикация в GitHub/PyPI не выполнялась. Подробные доказательства и ограничения — [PHASE7.md](PHASE7.md).
