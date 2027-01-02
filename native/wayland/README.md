# native/wayland — универсальный источник окон для wlroots

`wlr-foreign-toplevel-management-unstable-v1.xml` взят из
[wlr-protocols](https://github.com/swaywm/wlr-protocols) (MIT, Ilia Bozhinov).
Сгенерированные `wlr-foreign-toplevel-client-protocol.h` и
`wlr-foreign-toplevel-protocol.c` созданы `wayland-scanner`.

`mintland-wlr-toplevel.c` — маленький helper, который через
`zwlr_foreign_toplevel_management_v1` печатает JSON-объект
`{"windows":[...],"outputs":[...]}`: окна с состояниями
`activated/maximized/fullscreen/minimized` и именами выходов, а также выходы
с логической геометрией (`wl_output` + `zxdg_output_manager_v1`, вендоренный
`xdg-output-unstable-v1`). Он используется адаптером
`adapters/wayland_windows.py` для авто-паузы на labwc, river, wayfire и других
wlroots-композиторах, где нет композитор-специфичного CLI (для Sway и
Hyprland используются `swaymsg`/`hyprctl`, они отдают геометрию окон).
Протокол не передаёт геометрию окна, поэтому generic-путь ставит паузу по
состояниям maximized/fullscreen и привязывает её к выходу активного окна
(пауза только на этом мониторе; если выходы/геометрия недоступны — на всех),
а на Sway/Hyprland — ещё и по перекрытию ≥92% конкретного монитора.

Сборка (пакет делает это сам через `debian/rules`):

```bash
cc -O2 -Wall native/wayland/mintland-wlr-toplevel.c \
   native/wayland/wlr-foreign-toplevel-protocol.c \
   native/wayland/xdg-output-protocol.c \
   $(pkg-config --cflags --libs wayland-client) -o bin/mintland-wlr-toplevel
```

Для сборки нужен `libwayland-dev` (wayland-scanner — только если
перегенерировать протокол из XML).
