# Installed-package knight demo

Создан через установленный wheel0.1.0, stdio MCP → loopback WS → GUI Aseprite1.3.18.6/API41. Исходный дизайн собственного Phase5 helper повторно выполнен через MCP; внешнего PNG renderer не было.

- [Черновик](pass-0-contact.png), [свет и позы](pass-1-contact.png), [акценты и движение](pass-2-contact.png), [финал](pass-3-contact.png).
- [Editable source](pass-3.aseprite), [Unity sheet](unity/sheet.png), [manifest](unity/manifest.json).
- [Trace без token](trace.jsonl), [измерения](measurements.json), [валидация](run.json). Пути checkout в trace заменены маркером.

15 кадров: idle1, walk2–9, attack10–15.8 различных walk frames,6 attack. Общий pivot(0.5,0.09375),64×64 rects; верхнее и нижнее начало сверены. Engine import не выполнялся.

Три правки: плоская броня/неподвижные позы→светотень и шаг; пустой щит/жёсткая атака→эмблема, акценты и движение корпуса; сливающиеся ноги→дальний тёмный силуэт, малые блики и timing. Оценки читаемости4/5,палитры4/5,целостности3/5; корпус остаётся жёстким, некоторые блики избыточны.

158 MCP calls включая ожидание подключения после перезапуска,25.48s сумма tool latency,243890 входящих/318115 исходящих SDK JSON bytes,5082B крупнейший input. Это не model tokens; token counts unavailable.
