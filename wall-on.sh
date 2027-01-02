#!/usr/bin/env bash
# wall-on.sh — включить слой живых обоев Mintland.
# Контракт — docs/SAFETY.md: без gsettings/dconf, только свои процессы.

set -u
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"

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
PIDF="$RUN/wall.pid"
LOG="$RUN/wall.log"
GNOMERUN="${XDG_CACHE_HOME:-$HOME/.cache}/mintland"

say() { notify-send -a Mintland "Mintland" "$1" 2>/dev/null || true; }

# Бэкенд: X11 или Wayland. Если XDG_SESSION_TYPE не задан, смотрим на
# WAYLAND_DISPLAY (актуально при ручном запуске из терминала).
SESSION_TYPE="${XDG_SESSION_TYPE:-}"
if [ -z "$SESSION_TYPE" ]; then
    if [ -n "${WAYLAND_DISPLAY:-}" ]; then SESSION_TYPE=wayland; else SESSION_TYPE=x11; fi
fi
case "$SESSION_TYPE" in
    x11) BACKEND=x11 ;;
    wayland) BACKEND=wayland ;;
    *)
        say "Нужна X11- или Wayland-сессия (сейчас: ${SESSION_TYPE:-?})."
        exit 1
        ;;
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

if [ "$BACKEND" = x11 ]; then
    case "$DESKTOP" in
        nemo|xfce|caja) ;;
        *)
            say "Mintland на X11 работает через Nemo или патченные xfdesktop/Caja (сейчас: $DESKTOP). Для XFCE/MATE установите нативный патч из native/ или запустите nemo-desktop."
            exit 1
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
        say "Установлен непропатченный $DESKTOP: для прозрачного фона нужен патч из native/ (или запустите nemo-desktop)."
        exit 1
    fi
fi

# 0. Очистка возможного зависшего состояния (осиротевшие окна от предыдущего запуска)
#    Исключаем текущий процесс, чтобы не убить самого себя при тестировании из терминала.
#    Сначала снимаем gnome-on: иначе расширение GNOME Shell успеет перезапустить
#    themehost между kill и удалением маркера, а мы затем сотрём его ready.
rm -f "$GNOMERUN/gnome-on" "$GNOMERUN/ready" 2>/dev/null || true
for pid in /proc/[0-9]*; do
  p=$(basename "$pid")
  [ "$p" = "$$" ] && continue
  [ "$p" = "$PPID" ] && continue
  [ -r "$pid/cmdline" ] || continue
  cmd=$(tr '\0' ' ' < "$pid/cmdline" 2>/dev/null)
  case "$cmd" in
    *"mintland/themehost.py"*) kill "$p" 2>/dev/null ;;
  esac
done
for p in $(pgrep -x deskwall); do
  [ "$p" = "$$" ] && continue
  kill "$p" 2>/dev/null
done
sleep 0.5
rm -f "$PIDF"
rm -f "$RUN/ready"
rm -f "$RUN/nemo-ready"

# 2. Окружение: Wayland — Cinnamon или wlroots-композитор с Nemo и
#    wlr-layer-shell; на X11 подходит любой EWMH-WM (Linux), адаптер
#    рабочего стола выбирается отдельно.
if [ "$BACKEND" = wayland ] && [ "$DESKTOP" != nemo ] && [ "$DESKTOP" != gnome ]; then
    case "${XDG_CURRENT_DESKTOP:-}" in
        *KDE*|*kde*|*Plasma*|*plasma*)
            say "Wayland: в KDE Plasma включите нативный плагин обоев Mintland (Настройки обоев → Mintland) или запустите Nemo как менеджер иконок с MINTLAND_DESKTOP=nemo."
            ;;
        *GNOME*|*gnome*|*Ubuntu*|*ubuntu*)
            say "Wayland: GNOME не поддерживает wlr-layer-shell, поэтому Mintland там не работает (нужен X11 или расширение GNOME Shell)."
            ;;
        *)
            say "Wayland: Mintland работает через Nemo на Cinnamon и wlroots-композиторах (sway, labwc, river, wayfire, Hyprland). Установите/запустите nemo-desktop или задайте MINTLAND_DESKTOP=nemo."
            ;;
    esac
    exit 1
fi
if [ "$DESKTOP" = nemo ]; then
    if ! command -v nemo-desktop >/dev/null 2>&1; then
        say "Не найден nemo-desktop. Установите Nemo: Mintland использует его иконки."
        exit 1
    fi
fi
if [ "$DESKTOP" = xfce ] && ! command -v xfdesktop >/dev/null 2>&1; then
    say "Не найден xfdesktop."
    exit 1
fi
if [ "$DESKTOP" = caja ] && ! command -v caja >/dev/null 2>&1; then
    say "Не найден caja."
    exit 1
fi

# Проверять надо не процесс, а ОКНО рабочего стола. nemo-desktop при старте
# ищет любое окно типа DESKTOP и, найдя, отказывается вести рабочий стол
# («Desktop already managed by another application»). Если процесс жив, но
# окна нет, иконок не будет никогда — сколько ни жди.
desk_window_present() {
    if [ "$BACKEND" = wayland ]; then
        case "${XDG_CURRENT_DESKTOP:-}" in
            *Cinnamon*)
                if command -v cinnamon-list-windows >/dev/null 2>&1; then
                    cinnamon-list-windows --json 2>/dev/null | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(1)
def is_nemo(w):
    if w.get("window-type") != 1 or not w.get("mapped") or w.get("hidden"):
        return False
    pid = w.get("client-pid") or w.get("pid")
    try:
        with open("/proc/%d/comm" % int(pid)) as f:
            return f.read().strip() == "nemo-desktop"
    except Exception:
        return False
sys.exit(0 if any(is_nemo(w) for w in data) else 1)
' 2>/dev/null
                    return $?
                fi
                ;;
        esac
        pgrep -x nemo-desktop >/dev/null
        return $?
    else
        # WM_CLASS не зависит от языка: ищем окно Nemo через EWMH (Xlib).
        python3 - "$DIR" <<'PY' 2>/dev/null
import sys
sys.path.insert(0, sys.argv[1])
from adapters.x11lib import window_present_by_class
sys.exit(0 if window_present_by_class(["nemo-desktop", "Nemo-desktop"]) else 1)
PY
    fi
}

# GNOME Wayland: сцену запускает GNOME Shell расширение Mintland через
# Meta.WaylandClient. Мы только выставляем маркер gnome-on и ждём ready.
if [ "$BACKEND" = wayland ] && [ "$DESKTOP" = gnome ]; then
    mkdir -p "$GNOMERUN"
    LOG="$GNOMERUN/wall.log"
    : > "$LOG"
    rm -f "$GNOMERUN/ready" "$GNOMERUN/gnome-pause.json"
    touch "$GNOMERUN/gnome-on"
    LAYER_OK=0
    for _ in $(seq 1 100); do
        if [ -f "$GNOMERUN/ready" ] && pgrep -f 'mintland/themehost\.py' >/dev/null 2>&1; then
            LAYER_OK=1
            break
        fi
        sleep 0.25
    done
    if [ "$LAYER_OK" != 1 ]; then
        rm -f "$GNOMERUN/gnome-on"
        say "Wayland/GNOME: сцена не запустилась. Включите расширение «Mintland» в приложении «Расширения» (gnome-extensions enable mintland@smartor777.github.io) и повторите — см. $LOG"
        exit 1
    fi
    echo "== $(date '+%F %T') started (GNOME Shell extension) ==" >> "$LOG"
    say "Слой включён (GNOME Shell расширение)."
    exit 0
fi

# На X11 Nemo должен владеть рабочим столом ДО появления нашего DESKTOP-окна.
if [ "$BACKEND" = x11 ] && [ "$DESKTOP" = nemo ]; then
    if ! desk_window_present; then
        if pgrep -x nemo-desktop >/dev/null; then
            # Процесс есть, но роль рабочего стола он не взял: пока наш слой
            # работал, Nemo видел чужое DESKTOP-окно. Перезапускаем.
            pkill -x nemo-desktop 2>/dev/null
            sleep 1
        fi
        setsid nohup env -u MINTLAND_RUNTIME -u MINTLAND_DATA nemo-desktop >/dev/null 2>&1 < /dev/null &
        for _ in $(seq 1 60); do
            desk_window_present && break
            sleep 0.25
        done
        if ! desk_window_present; then
            say "Рабочий стол Nemo не поднялся — иконки не рисуются. Запустите: nemo-desktop"
            exit 1
        fi
    fi
fi

# 3. Запуск слоя
: > "$LOG"
if ! bash "$DIR/start-layer.sh" >>"$LOG" 2>&1; then
    say "Скрипт запуска завершился с ошибкой — см. $LOG"
    exit 1
fi

# 4. Зафиксировать PID группы (start-layer.sh делает setsid)
PID=""
for _ in $(seq 1 40); do
    PID="$(pgrep -f 'mintland/themehost\.py' | head -1)"
    [ -n "$PID" ] && break
    sleep 0.25
done
if [ -z "$PID" ]; then
    say "Слой не поднялся — см. $LOG"
    exit 1
fi
echo "$PID" > "$PIDF"
echo "== $(date '+%F %T') started, pid $PID ==" >> "$LOG"

# 5. Дождаться map нашего окна: themehost пишет run/ready по map-event
#    (работает одинаково для X11 и Wayland, без wmctrl).
LAYER_OK=0
for _ in $(seq 1 60); do
    if [ -f "$RUN/ready" ]; then
        LAYER_OK=1
        break
    fi
    sleep 0.25
done

if [ "$LAYER_OK" != 1 ]; then
    say "Окно слоя не появилось — см. $LOG"
    exit 1
fi

# 6. Wayland: перезапускаем nemo-desktop ПОСЛЕ появления слоя.
#
#    На Cinnamon 6.8/Muffin 6.8 сцена в layer-shell BOTTOM оказывается
#    выше уже созданной поверхности Nemo. Новая поверхность Nemo,
#    созданная после нашей, ложится выше сцены — иконки снова видны
#    и кликабельны. На X11 этого делать нельзя: там Nemo обязан владеть
#    рабочим столом ДО появления нашего DESKTOP-окна (docs/SAFETY.md),
#    а generic X11-адаптеры вообще не трогают чужие процессы.
if [ "$BACKEND" = wayland ]; then
    case "${XDG_CURRENT_DESKTOP:-}" in
        *Cinnamon*)
            # Cinnamon 6.8/Muffin 6.8: сцена в BOTTOM, поэтому Nemo нужно
            # перезапустить после появления слоя, чтобы его поверхность
            # создалась позже и легла выше сцены.
            pkill -x nemo-desktop 2>/dev/null
            sleep 1
            setsid nohup env -u MINTLAND_RUNTIME -u MINTLAND_DATA nemo-desktop >/dev/null 2>&1 < /dev/null &
            ;;
        *)
            # wlroots: сцена в BACKGROUND, Nemo в BOTTOM остаётся выше.
            # Запускаем Nemo только если его ещё нет.
            if ! pgrep -x nemo-desktop >/dev/null 2>&1; then
                setsid nohup env -u MINTLAND_RUNTIME -u MINTLAND_DATA nemo-desktop >/dev/null 2>&1 < /dev/null &
            fi
            ;;
    esac
    NEMO_OK=0
    for _ in $(seq 1 80); do
        if desk_window_present; then
            NEMO_OK=1
            break
        fi
        sleep 0.25
    done
    if [ "$NEMO_OK" != 1 ]; then
        say "Слой включён, но рабочий стол Nemo не поднялся — иконок не видно. Запустите: nemo-desktop"
        exit 0
    fi
fi

touch "$RUN/nemo-ready" 2>/dev/null || true
say "Слой включён (PID $PID)."
