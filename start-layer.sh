#!/usr/bin/env bash
# start-layer.sh — запуск слоя Mintland.
# Тема по умолчанию — flat.html (пляж); выбор темы делает switcher.py.
# Скрипт вызывается из wall-on.sh.
#
# ВАЖНО (см. docs/SAFETY.md): никаких gsettings/dconf, никаких kill чужих процессов.

set -u

notify_err() {
    notify-send -u critical -a Mintland "Mintland: не запущено" "$1" 2>/dev/null || true
    exit 1
}

DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
export PATH="$DIR/bin:$PATH"

# Рабочее состояние: run/ в дереве исходников, ~/.cache/mintland в
# установленном пакете (/usr/lib/mintland только для чтения).
if [ -n "${MINTLAND_RUNTIME:-}" ]; then
    RUN="$MINTLAND_RUNTIME"
elif [ -w "$DIR" ]; then
    RUN="$DIR/run"
else
    RUN="${XDG_CACHE_HOME:-$HOME/.cache}/mintland"
fi
export MINTLAND_RUNTIME="$RUN"
mkdir -p "$RUN"

# Данные (HTML-темы, превью): рядом с кодом в репозитории или в
# /usr/share/mintland в установленном пакете.
if [ -d "$DIR/prototype" ]; then
    DATA="$DIR"
else
    DATA="${MINTLAND_DATA:-/usr/share/mintland}"
fi

command -v mpv >/dev/null || true

# Бэкенд: X11 или Wayland. Если XDG_SESSION_TYPE не задан, смотрим на
# WAYLAND_DISPLAY (актуально при ручном запуске из терминала).
SESSION_TYPE="${XDG_SESSION_TYPE:-}"
if [ -z "$SESSION_TYPE" ]; then
    if [ -n "${WAYLAND_DISPLAY:-}" ]; then SESSION_TYPE=wayland; else SESSION_TYPE=x11; fi
fi
case "$SESSION_TYPE" in
    x11) BACKEND=x11 ;;
    wayland) BACKEND=wayland ;;
    *) notify_err "Нужна X11- или Wayland-сессия (сейчас: ${SESSION_TYPE:-?})." ;;
esac
# Адаптер рабочего стола (nemo/caja/xfce/pcmanfm-qt/none). На Wayland
# поддерживаются Cinnamon и wlroots-композиторы через Nemo; на X11 —
# по процессам/окружению. Явный MINTLAND_DESKTOP имеет приоритет.
detect_desktop() {
    if [ -f "$DIR/adapters/selection.py" ]; then
        python3 "$DIR/adapters/selection.py" "$BACKEND" 2>/dev/null || true
    fi
}
DESKTOP="$(detect_desktop)"
[ -n "$DESKTOP" ] || DESKTOP=none
export MINTLAND_DESKTOP="$DESKTOP"

if [ "$BACKEND" = wayland ] && [ "$DESKTOP" = gnome ]; then
    GRUN="${XDG_CACHE_HOME:-$HOME/.cache}/mintland"
    mkdir -p "$GRUN"
    rm -f "$GRUN/ready"
    touch "$GRUN/gnome-on"
    exit 0
fi
if [ "$BACKEND" = wayland ] && [ "$DESKTOP" != nemo ]; then
    case "${XDG_CURRENT_DESKTOP:-}" in
        *KDE*|*kde*|*Plasma*|*plasma*)
            notify_err "Wayland: в KDE Plasma включите нативный плагин обоев Mintland (Настройки обоев → Mintland) или запустите Nemo с MINTLAND_DESKTOP=nemo."
            ;;
        *GNOME*|*gnome*|*Ubuntu*|*ubuntu*)
            notify_err "Wayland: GNOME не поддерживает wlr-layer-shell; включите расширение GNOME Shell Mintland."
            ;;
        *)
            notify_err "Wayland: Mintland работает через Nemo на Cinnamon и wlroots-композиторах (sway, labwc, river, wayfire, Hyprland). Установите/запустите nemo-desktop или задайте MINTLAND_DESKTOP=nemo."
            ;;
    esac
fi
if [ "$BACKEND" = x11 ]; then
    case "$DESKTOP" in
        nemo|xfce|caja) ;;
        *)
            notify_err "Mintland на X11 работает через Nemo или патченные xfdesktop/Caja (сейчас: $DESKTOP). Для XFCE/MATE установите нативный патч из native/ или запустите nemo-desktop."
            ;;
    esac
fi
if [ "$BACKEND" = x11 ] && { [ "$DESKTOP" = xfce ] || [ "$DESKTOP" = caja ]; }; then
    if ! python3 - "$DIR" <<'PY' 2>/dev/null
import sys
sys.path.insert(0, sys.argv[1])
from adapters.x11lib import root_property_present, DESKTOP_CAPABILITY_PROPERTY
sys.exit(0 if root_property_present(DESKTOP_CAPABILITY_PROPERTY) else 1)
PY
    then
        notify_err "Установлен непропатченный $DESKTOP: для прозрачного фона нужен патч из native/ (или запустите nemo-desktop)."
    fi
fi
if [ "$DESKTOP" = nemo ]; then
    command -v nemo-desktop >/dev/null 2>&1 || \
        notify_err "Не найден nemo-desktop. Установите Nemo: Mintland использует его иконки."
fi
# GDK должен использовать тот же бэкенд, что и платформенный слой
# (в сессии может присутствовать DISPLAY от XWayland).
export GDK_BACKEND="$BACKEND"
[ -f "$DIR/themehost.py" ] || notify_err "themehost.py не найден"
HTML="${DESKLAND_HTML:-$DATA/prototype/flat.html}"
[ -f "$HTML" ] || notify_err "Тема не найдена: $HTML"
rm -f "$RUN/ready"
rm -f "$RUN/nemo-ready"

# хост: X11 — окно типа DESKTOP, Wayland — layer-shell; WebKit рисует сцену.
# Используется аппаратное ускорение (WebGL2 через Mesa); софтверный рендер
# оставлен как аварийный вариант через переменные окружения WebKit.
#
# Приоритет снижен: обои не должны конкурировать с приложениями пользователя.
# nice -n 10 понижает приоритет CPU (для обычного пользователя это разрешено —
# понижать можно всегда), ionice -c3 переводит ввод-вывод в класс idle.
# Порядок важен: ionice запускает nice, а не наоборот, иначе класс I/O
# теряется.
NICE="nice -n 10"
if command -v ionice >/dev/null 2>&1; then
    NICE="ionice -c3 nice -n 10"
fi

setsid $NICE python3 "$DIR/themehost.py" \
    --html "$HTML" --control "$RUN/control.json" --marker mintland-wall \
    --backend "$BACKEND" --desktop "$DESKTOP" &
disown 2>/dev/null || true
exit 0
