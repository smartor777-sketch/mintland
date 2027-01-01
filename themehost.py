#!/usr/bin/env python3
# themehost.py — хост темы Mintland на Linux Mint (Cinnamon/X11 и Wayland).
#
# Слой: WebKit рисует выбранную тему (flat.html / meadow.html). Тема и
# параметры читаются из control.json (run/ в репозитории, ~/.cache/mintland/
# в установленном пакете), который пишет switcher.py.
#
# X11: окно типа DESKTOP; nemo-desktop стартует ДО слоя и рисует иконки поверх.
# Wayland: gtk-layer-shell (libgtk-layer-shell через ctypes), слой BOTTOM;
# nemo-desktop перезапускается ПОСЛЕ поднятия слоя, чтобы его поверхность
# оказалась выше сцены (см. _setup_wayland_layer и docs/WAYLAND.md).

import argparse
import atexit
import ctypes
import ctypes.util
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gtk, Gdk, GLib, WebKit2

import iconsource

HERE = Path(__file__).resolve().parent
MARKER = "mintland-wall"


def _runtime_dir():
    """Каталог рабочего состояния (control.json, wall.log).

    В репозитории это run/, в установленном пакете — ~/.cache/mintland:
    /usr/lib/mintland доступен только для чтения.
    """
    env = os.environ.get("MINTLAND_RUNTIME")
    if env:
        return Path(env)
    if os.access(HERE, os.W_OK):
        return HERE / "run"
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "mintland"


RUNTIME = _runtime_dir()

SHIM_JS = """
(function () {
    if (window.__mintland) return;
    const listeners = [];
    window.chrome = { webview: {
        addEventListener: function (type, cb) { listeners.push(cb); },
        postMessage: function (msg) {
            try { window.webkit.messageHandlers.mintland.postMessage(String(msg)); }
            catch (e) {}
        }
    }};
    window.__mintlandRecv = function (json) {
        for (const cb of listeners) cb({ data: json });
    };
})();
"""

_HOST = None


def _term(signum, frame):
    global _HOST
    if _HOST is not None:
        try:
            _HOST._cleanup()
        except Exception:
            pass
    sys.exit(0)


def cairo_empty_region():
    import cairo
    return cairo.Region()


def detect_backend(requested="auto"):
    """Определить платформенный бэкенд: x11 или wayland.

    Смотрим на реальный GDK display, а не только на переменные окружения:
    под Wayland GTK может выбрать X11 (XWayland), если Wayland недоступен.
    """
    if requested in ("x11", "wayland"):
        return requested
    display = Gdk.Display.get_default()
    kind = type(display).__name__ if display is not None else ""
    if "Wayland" in kind:
        return "wayland"
    if not kind and os.environ.get("XDG_SESSION_TYPE") == "wayland":
        return "wayland"
    return "x11"


def _int_prop(text, key):
    """Число из строки вывода xwininfo вида '  Absolute upper-left X:  0'."""
    for line in text.splitlines():
        if line.strip().startswith(key):
            parts = line.split(":", 1)
            if len(parts) == 2:
                try:
                    return int(parts[1].strip())
                except ValueError:
                    return None
    return None


class _XRectangle(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]


def _xlibs():
    """Прототипы Xlib/Xext для input shape (цифры как в X.h / shape.h)."""
    x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
    xext = ctypes.CDLL(ctypes.util.find_library("Xext"))
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x11.XDefaultRootWindow.restype = ctypes.c_ulong
    x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x11.XUnmapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XTranslateCoordinates.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
        ctypes.c_int, ctypes.c_int,
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong)]
    x11.XTranslateCoordinates.restype = ctypes.c_int
    x11.XGetGeometry.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_uint),
        ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
        ctypes.POINTER(ctypes.c_uint)]
    x11.XGetGeometry.restype = ctypes.c_int
    xext.XShapeCombineRectangles.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
        ctypes.c_int, ctypes.c_int,
        ctypes.POINTER(_XRectangle), ctypes.c_int,
        ctypes.c_int, ctypes.c_int]
    xext.XShapeCombineRectangles.restype = None
    return x11, xext


def _shape_rects(x11, xext, disp, xid, rects):
    """Заменить Input-область окна списком прямоугольников (x, y, w, h)."""
    arr = (_XRectangle * max(1, len(rects)))(
        *[_XRectangle(int(x), int(y), int(w), int(h)) for x, y, w, h in rects])
    # ShapeInput = 2, ShapeSet = 0, Unsorted = 0 (X11/extensions/shape.h).
    xext.XShapeCombineRectangles(disp, xid, 2, 0, 0,
                                 arr if rects else None, len(rects), 0, 0)
    x11.XSync(disp, 0)


def _complement_rects(w, h, hole):
    """Прямоугольники окна w×h без «дырки» hole = (l, t, r, b)."""
    x1 = max(0, min(w, int(hole[0])))
    y1 = max(0, min(h, int(hole[1])))
    x2 = max(0, min(w, int(hole[2])))
    y2 = max(0, min(h, int(hole[3])))
    if x1 >= x2 or y1 >= y2:
        return [(0, 0, w, h)]
    rects = []
    if y1 > 0:
        rects.append((0, 0, w, y1))
    if y2 < h:
        rects.append((0, y2, w, h - y2))
    if x1 > 0:
        rects.append((0, y1, x1, y2 - y1))
    if x2 < w:
        rects.append((x2, y1, w - x2, y2 - y1))
    return rects



class StatsCollector:
    """Лёгкий сбор системных метрик из /proc и /sys (без внешних зависимостей)."""
    def __init__(self):
        self._prev_cpu = None
        self._prev_net = None
        self._prev_disk = None

    def _cpu(self):
        try:
            parts = Path('/proc/stat').read_text().splitlines()[0].split()
            vals = [int(x) for x in parts[1:]]
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            total = sum(vals)
            pct = 0.0
            if self._prev_cpu:
                dt = total - self._prev_cpu[0]
                di = idle - self._prev_cpu[1]
                if dt > 0:
                    pct = max(0.0, min(100.0, (dt - di) * 100.0 / dt))
            self._prev_cpu = (total, idle)
        except Exception:
            pct = 0.0
        freq = 0.0
        try:
            freqs = []
            for fp in Path('/sys/devices/system/cpu').glob('cpu[0-9]*/cpufreq/scaling_cur_freq'):
                freqs.append(int(fp.read_text().strip()))
            if freqs:
                freq = max(freqs) / 1000000.0
        except Exception:
            pass
        temp = self._temp()
        return {'pct': round(pct, 1), 'ghz': round(freq, 2), 'temp': temp}

    def _temp(self):
        for name in ('coretemp', 'k10temp', 'zenpower', 'cpu_thermal'):
            for hw in Path('/sys/class/hwmon').glob('hwmon*'):
                try:
                    n = (hw / 'name').read_text().strip()
                except Exception:
                    continue
                if n == name:
                    for t in hw.glob('temp*_input'):
                        try:
                            v = int(t.read_text().strip())
                            return round(v / 1000.0, 1) if v > 1000 else float(v)
                        except Exception:
                            pass
        try:
            for tz in Path('/sys/class/thermal').glob('thermal_zone*'):
                ttype = (tz / 'type').read_text().strip().lower()
                if 'cpu' in ttype or 'pkg' in ttype or 'x86' in ttype:
                    v = int((tz / 'temp').read_text().strip())
                    return round(v / 1000.0, 1) if v > 1000 else float(v)
        except Exception:
            pass
        return None

    def _ram(self):
        info = {}
        try:
            for line in Path('/proc/meminfo').read_text().splitlines():
                k, _, rest = line.partition(':')
                info[k.strip()] = int(rest.strip().split()[0])  # kB
        except Exception:
            return {'used_gib': 0.0, 'total_gib': 0.0, 'pct': 0.0, 'swap_gib': 0.0}
        total = info.get('MemTotal', 0)
        avail = info.get('MemAvailable', info.get('MemFree', 0))
        used = max(0, total - avail)
        swap_used = max(0, info.get('SwapTotal', 0) - info.get('SwapFree', 0))
        pct = (used * 100.0 / total) if total else 0.0
        return {'used_gib': round(used / 1048576, 1), 'total_gib': round(total / 1048576, 1), 'pct': round(pct, 1), 'swap_gib': round(swap_used / 1048576, 1)}

    def _disk(self):
        try:
            st = os.statvfs('/')
            total = st.f_blocks * st.f_frsize
            free = st.f_bavail * st.f_frsize
            used = max(0, total - free)
            pct = (used * 100.0 / total) if total else 0.0
        except Exception:
            total = used = pct = 0
        read_mb = write_mb = 0.0
        try:
            now = time.monotonic()
            rsec = wsec = 0
            for line in Path('/proc/diskstats').read_text().splitlines():
                p = line.split()
                if len(p) < 14:
                    continue
                name = p[2]
                if name.startswith(('loop', 'ram', 'sr')):
                    continue
                if name.startswith('nvme'):
                    if 'p' in name[4:]:
                        continue
                elif name.startswith(('sd', 'vd', 'hd')):
                    if name[-1].isdigit():
                        continue
                else:
                    continue
                rsec += int(p[5]); wsec += int(p[9])
            if self._prev_disk:
                dt = max(0.001, now - self._prev_disk[0])
                read_mb = max(0, (rsec - self._prev_disk[1]) * 512 / 1048576 / dt)
                write_mb = max(0, (wsec - self._prev_disk[2]) * 512 / 1048576 / dt)
            self._prev_disk = (now, rsec, wsec)
        except Exception:
            pass
        return {'used_gib': round(used / (1024**3), 1), 'total_gib': round(total / (1024**3), 1), 'pct': round(pct, 1), 'read_mb': round(read_mb, 1), 'write_mb': round(write_mb, 1)}

    def _net(self):
        rx = tx = 0
        try:
            for line in Path('/proc/net/dev').read_text().splitlines()[2:]:
                if ':' not in line:
                    continue
                iface, rest = line.split(':', 1)
                if iface.strip() == 'lo':
                    continue
                parts = rest.split()
                if len(parts) >= 16:
                    rx += int(parts[0]); tx += int(parts[8])
        except Exception:
            pass
        now = time.monotonic()
        down = up = 0.0
        if self._prev_net:
            dt = max(0.001, now - self._prev_net[0])
            down = max(0, (rx - self._prev_net[1]) / dt)
            up = max(0, (tx - self._prev_net[2]) / dt)
        self._prev_net = (now, rx, tx)
        return {'down_kbs': round(down / 1024, 1), 'up_kbs': round(up / 1024, 1)}

    def _battery(self):
        try:
            base = Path('/sys/class/power_supply')
            for bp in base.iterdir():
                t = (bp / 'type').read_text().strip().lower()
                if t != 'battery':
                    continue
                cap = int(float((bp / 'capacity').read_text().strip()))
                status = (bp / 'status').read_text().strip().lower()
                return {'pct': cap, 'status': status}
        except Exception:
            pass
        return None

    def _uptime(self):
        try:
            sec = int(float(Path('/proc/uptime').read_text().split()[0]))
            h = sec // 3600
            m = (sec % 3600) // 60
            return f"{h}h {m:02d}m" if h else f"{m} min"
        except Exception:
            return ''

    def snapshot(self):
        return {
            'cpu': self._cpu(),
            'ram': self._ram(),
            'disk': self._disk(),
            'net': self._net(),
            'battery': self._battery(),
            'uptime': self._uptime(),
        }

class ThemeHost:
    # Сколько ждать после последнего изменения раскладки, прежде чем слать
    # её сцене. 700 мс — как у Wololand: достаточно, чтобы отсечь
    # промежуточные кадры перетаскивания, и незаметно при обычных правках.
    # Слой полян пересобирается за 2–6 мс, поэтому дебаунс можно держать
    # коротким: поляна следует за иконкой почти сразу, а не через 0.7 с.
    ICONS_DEBOUNCE_MS = 120

    def __init__(self, html_path: Path, control_path: Path = None,
                 backend: str = "auto"):
        self.html_path = html_path
        self.control_path = control_path or (RUNTIME / "control.json")
        self._requested_backend = backend
        self.backend = None
        self._layer_shell = None
        self._ready_written = False
        self.theme_id = None
        self.params = {}
        self.control_seq = None
        self.win = None
        self.view = None
        self.xid = None
        self.last_icons = None
        self._icons_timer = None
        self._monitor_rect = None
        self._nemo_alive = True
        self._nemo_misses = 0
        self._nemo_notified = False
        self.started_at = time.time()
        self.paused = False
        self.scale = 1
        # Кнопка темы «показать/скрыть иконки»: прямоугольник в физ. пикселях
        # и признак, что окно nemo-desktop сейчас скрыто.
        self.button_rect = None
        self.icons_hidden = False
        self._icon_rects = []
        self._nemo_xid_cache = None
        self._cleaned = False
        # Язык подписей темы: из control.json (его пишет switcher.py),
        # иначе — сохранённый выбор в ~/.config/mintland/lang или системная
        # локаль (как в switcher.detect_lang).
        self.lang = self._default_lang()
        # Подпроцессы (xprop/gio/xwininfo) нельзя запускать в
        # главном потоке GTK: пока они работают, WebKit не рисует
        # кадр, и вся анимация замирает одновременно.
        self._busy = set()
        self.stats = StatsCollector()
        self._last_stats_json = None
        self._read_initial_control()
        atexit.register(self._cleanup)

    @staticmethod
    def _default_lang():
        try:
            saved = (Path.home() / ".config" / "mintland" / "lang").read_text(
                encoding="utf-8").strip()
            if saved in ("ru", "en"):
                return saved
        except Exception:
            pass
        loc = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES")
               or os.environ.get("LANG") or "").lower()
        return "ru" if loc.startswith("ru") else "en"

    def _read_initial_control(self):
        """До создания окна: выбрать тему/параметры из control.json."""
        try:
            data = json.loads(self.control_path.read_text(encoding="utf-8"))
        except Exception:
            return
        html = data.get("html")
        if html:
            p = Path(html)
            if p.is_file():
                self.html_path = p
        self.theme_id = data.get("theme")
        params = data.get("params")
        if isinstance(params, dict):
            self.params = params
        if data.get("lang") in ("ru", "en"):
            self.lang = data.get("lang")
        self.control_seq = data.get("seq")
        self._log("control init: theme=%s html=%s" % (self.theme_id, self.html_path.name))

    def build_window(self):
        self.backend = detect_backend(self._requested_backend)
        self._log("backend=%s" % self.backend)
        self.win = Gtk.Window(title=MARKER)
        self.win.set_decorated(False)
        self.win.set_accept_focus(False)
        self.win.set_focus_on_map(False)
        if self.backend == "wayland":
            self._setup_wayland_layer()
        else:
            # Тип DESKTOP кладёт окно в META_LAYER_BOTTOM — поверх системных
            # обоев, но под иконками. Другие типы (NORMAL, UTILITY) уходят ниже
            # обоев, и сцены не видно.
            #
            # Побочный эффект: nemo-desktop при СТАРТЕ ищет любое окно с типом
            # DESKTOP и, найдя, отказывается вести рабочий стол
            # («Desktop already managed by another application»). Поэтому Nemo
            # обязан быть запущен и уже владеть рабочим столом ДО нашего слоя.
            # Это обеспечивают wall-on.sh и wall-off.sh — см. docs/SAFETY.md.
            self.win.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
            self.win.set_skip_taskbar_hint(True)
            self.win.set_skip_pager_hint(True)
            # ВАЖНО: keep_below НЕ ставим.
            #
            # set_keep_below(True) выставляет _NET_WM_STATE_BELOW, а Muffin
            # раскладывает окна по слоям так (src/meta/common.h):
            #     META_LAYER_DESKTOP = 0   ← сюда попадает тип DESKTOP (иконки Nemo)
            #     META_LAYER_BOTTOM  = 1   ← сюда попадает флаг BELOW (наша сцена)
            # То есть с BELOW сцена оказывается ВЫШЕ иконок и закрывает их.
            # Без флага окно типа DESKTOP попадает в тот же слой, что и Nemo,
            # и порядок внутри слоя Muffin выставляет сам — иконки сверху.

        screen = Gdk.Screen.get_default()
        rgba_visual = screen.get_rgba_visual() if screen else None
        if rgba_visual is not None:
            self.win.set_visual(rgba_visual)
            self.win.set_app_paintable(True)

        self.view = WebKit2.WebView()
        # Тема грузится с file:// и подтягивает PNG-ассеты (пальмы, мальчик,
        # котёнок). Без этого WebKit может запретить доступ к соседним файлам.
        try:
            ws = self.view.get_settings()
            ws.set_allow_file_access_from_file_urls(True)
        except Exception:
            pass
        self.view.set_hexpand(True)
        self.view.set_vexpand(True)
        rgba = Gdk.RGBA(0, 0, 0, 0)
        try:
            self.view.set_background_color(rgba)
        except Exception:
            pass
        self.view.connect("load-failed", self._on_load_failed)
        self.view.connect("load-changed", self._on_load_changed)
        self.win.add(self.view)

        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        geom = monitor.get_geometry() if monitor is not None else None
        if self.backend == "wayland":
            # Размер задаёт композитор по якорям; move() на Wayland не работает.
            # scale — целый коэффициент GDK (на этой машине 2): в нём измеряются
            # физические пиксели протокола icons/workarea. WebKit devicePixelRatio
            # на Wayland совпадает с ним.
            self.scale = max(1, int(monitor.get_scale_factor())) if monitor else 1
        else:
            if geom is not None:
                self.win.set_default_size(geom.width, geom.height)
                self.win.move(geom.x, geom.y)
            self.scale = self._detect_scale(geom.width) if geom else 1

        self.win.connect("map-event", self._on_map_event)
        self.win.show_all()

        gdkwin = self.win.get_window()
        if self.backend == "x11" and gdkwin is not None:
            try:
                gdkwin.lower()
            except Exception:
                pass

        while Gtk.events_pending():
            Gtk.main_iteration()

        if gdkwin is not None:
            try:
                gdkwin.input_shape_combine_region(cairo_empty_region(), 0, 0)
            except Exception as e:
                self._log("layer-shape: %s" % e)
            if self.backend == "x11":
                try:
                    self.xid = gdkwin.get_xid()
                    self._log("xid=0x%x" % self.xid)
                except Exception as e:
                    self._log("xid err: %s" % e)
                    self.xid = None

        # Порядок слоёв X11 исправляется не здесь, а в on_page_message (по
        # сообщению 'ready'): к этому моменту Nemo уже владеет рабочим
        # столом, а наша сцена готова к показу. Если сделать это раньше,
        # Muffin ещё ничего не разложил и пересчёт ничего не даст.

        # Позиции иконок меняются только при перетаскивании — 2 с достаточно.
        # Пауза проверяется раз в секунду, без лишних подпроцессов xprop.
        GLib.timeout_add(2000, self.poll_icons)
        GLib.timeout_add(1000, self.poll_pause)
        GLib.timeout_add(500, self.poll_control)
        GLib.timeout_add(2000, self.poll_stats)
        GLib.timeout_add_seconds(600, self._health)
        GLib.timeout_add_seconds(5, self._check_nemo)

    def _setup_wayland_layer(self):
        """Настроить окно как wlr-layer-shell поверхность (до show_all).

        Слой BOTTOM, а не BACKGROUND: на Cinnamon 6.8.7 / Muffin 6.8.9
        фоновый демон (cinnamon-background-daemon) перекрывает любую
        BACKGROUND-поверхность, и сцену не видно. В BOTTOM сцена видна,
        но оказывается поверх nemo-desktop (он тоже BOTTOM). Поэтому
        wall-on.sh после появления слоя перезапускает nemo-desktop — его
        новая поверхность создаётся позже и ложится выше сцены, иконки
        остаются видны и кликабельны.
        """
        try:
            import layershell
        except Exception as e:
            raise RuntimeError("Wayland: не удалось загрузить layershell.py: %s" % e)
        try:
            ls = layershell.LayerShell()
        except Exception as e:
            raise RuntimeError("Wayland: %s" % e)
        if not ls.is_supported():
            raise RuntimeError(
                "Wayland: композитор не поддерживает wlr-layer-shell "
                "(нужен Muffin 6.7.5+ с Cinnamon 6.8+)")
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        ls.init_for_window(self.win)
        ls.set_layer(self.win, layershell.LAYER_BOTTOM)
        ls.set_namespace(self.win, MARKER)
        ls.set_keyboard_mode(self.win, layershell.KEYBOARD_NONE)
        ls.set_exclusive_zone(self.win, -1)
        for edge in (layershell.EDGE_LEFT, layershell.EDGE_RIGHT,
                     layershell.EDGE_TOP, layershell.EDGE_BOTTOM):
            ls.set_anchor(self.win, edge, True)
        if monitor is not None:
            ls.set_monitor(self.win, monitor)
        self._layer_shell = ls
        self._log("layer=bottom namespace=%s" % MARKER)

    def _on_map_event(self, *_args):
        """Отметить готовность слоя (run/ready) для wall-on.sh."""
        if not self._ready_written:
            self._ready_written = True
            try:
                RUNTIME.mkdir(parents=True, exist_ok=True)
                (RUNTIME / "ready").write_text(
                    self.backend or "1", encoding="utf-8")
            except Exception as e:
                self._log("ready: %s" % e)
        return False

    def _gdk_monitor(self):
        try:
            display = Gdk.Display.get_default()
            if display is None:
                return None
            return display.get_primary_monitor() or display.get_monitor(0)
        except Exception:
            return None

    @staticmethod
    def _detect_scale(logical_w: int) -> int:
        try:
            out = subprocess.run(["xrandr", "--listmonitors"], capture_output=True,
                                 text=True, timeout=5).stdout
            for line in out.splitlines()[1:]:
                if "*" not in line:
                    continue
                for tok in line.split():
                    if tok[0:1].isdigit() and "x" in tok:
                        phys_w = int(tok.split("x")[0].split("/")[0])
                        if logical_w > 0:
                            return max(1, round(phys_w / logical_w))
        except Exception:
            pass
        return 1

    def _restack_layer(self):
        """Поставить окно nemo-desktop выше нашей сцены.

        Почему не через XRaiseWindow / deskwall -u: XQueryTree и EWMH-стек
        показывают правильный порядок, но Muffin держит собственный стек
        окон (MetaStack) и внутри META_LAYER_DESKTOP раскладывает их
        по-своему. Оба окна — DESKTOP-типа, и наш слой может оказаться выше.

        Что реально работает (проверено замерами, 4 из 4 попыток):
        короткий unmap/map окна Nemo. Muffin считает это новым появлением
        окна и кладёт его выше нашего слоя. Сцена и иконки видны
        одновременно.

        Делается через libX11: из GTK чужое окно не remap-нуть.
        На Wayland не нужно: порядок задаёт композитор, а Nemo
        перезапускается после появления слоя в wall-on.sh.
        """
        if self.backend == "wayland":
            return False
        self._remap_nemo()
        return False

    def _find_nemo_window(self, refresh=False):
        """XID окна рабочего стола Nemo (по WM_CLASS, а не по заголовку)."""
        if self.backend == "wayland":
            return None
        if not refresh and self._nemo_xid_cache:
            return self._nemo_xid_cache
        try:
            out = subprocess.run(
                ["wmctrl", "-lx"], capture_output=True, text=True, timeout=3).stdout
            for line in out.splitlines():
                parts = line.split(None, 4)
                if len(parts) >= 3 and parts[2] == "nemo-desktop.Nemo-desktop":
                    self._nemo_xid_cache = int(parts[0], 16)
                    return self._nemo_xid_cache
        except Exception:
            pass
        self._nemo_xid_cache = None
        return None

    def _remap_nemo(self):
        """Коротко скрыть и показать окно рабочего стола Nemo.

        Делается через libX11 (ctypes), без внешних утилит: xdotool в
        системе может быть не установлен, а libX11 есть всегда — на нём
        работает сам GTK.
        """
        if self.backend == "wayland":
            return False
        try:
            xid = self._find_nemo_window(refresh=True)
            if not xid:
                return False
            x11, _xext = _xlibs()
            display = x11.XOpenDisplay(None)
            if not display:
                return False
            try:
                x11.XUnmapWindow(display, xid)
                x11.XSync(display, 0)
                time.sleep(0.35)
                x11.XMapWindow(display, xid)
                x11.XSync(display, 0)
            finally:
                x11.XCloseDisplay(display)
            return True
        except Exception:
            return False

    # --- Кнопка «показать/скрыть иконки» ---------------------------------
    #
    # Сцена лежит под окном nemo-desktop, а её Input-область пуста — клики
    # проходят к иконкам. Для кнопки делаем в окне слоя Input-область ровно
    # по её прямоугольнику, а в окне Nemo вырезаем этот же прямоугольник из
    # Input-области (ShapeInput «дыркой»): визуально иконки не меняются,
    # но клик по кнопке проваливается сквозь Nemo в наш слой.
    #
    # Скрыть иконки — убрать окно nemo-desktop с экрана (XUnmapWindow),
    # показать — вернуть (XMapWindow). Сам процесс Nemo жив, окно и позиции
    # иконок сохраняются; следующий map возвращает его выше слоя.

    def _set_layer_input(self):
        """Input-область слоя: только прямоугольник кнопки (или пусто).

        Делается через GDK, а не «сырым» XShape: GTK держит собственную
        копию input-региона и при перерисовках/смене состояния может
        перезаписать форму, выставленную в обход GDK. Координаты GDK
        ждёт в логических пикселях и сам умножает их на масштаб окна.
        """
        try:
            gdkwin = self.win.get_window()
        except Exception:
            gdkwin = None
        if gdkwin is None:
            return
        try:
            import cairo
            if self.backend == "wayland":
                # На Wayland сцена лежит под nemo-desktop: его поверхность
                # выше и забирает клики. «Дырку» в чужом окне (Nemo) сделать
                # нельзя, поэтому Input-область сцены всегда пустая.
                reg = cairo.Region()
            else:
                rects = []
                if self.button_rect:
                    l, t, r, b = self.button_rect
                    if r > l and b > t:
                        rects = [(l, t, r, b)]
                if rects:
                    l, t, r, b = rects[0]
                    sf = gdkwin.get_scale_factor() or 1
                    reg = cairo.Region(cairo.RectangleInt(
                        round(l / sf), round(t / sf),
                        max(1, round((r - l) / sf)), max(1, round((b - t) / sf))))
                else:
                    reg = cairo.Region()
            gdkwin.input_shape_combine_region(reg, 0, 0)
        except Exception as e:
            self._log("layer-shape: %s" % e)

    def _apply_nemo_input(self):
        """Input-область Nemo: всё окно, кроме «дырки» под кнопкой."""
        if self.backend == "wayland":
            return
        xid = self._find_nemo_window()
        if not xid:
            return
        try:
            x11, xext = _xlibs()
            display = x11.XOpenDisplay(None)
            if not display:
                return
            try:
                root = x11.XDefaultRootWindow(display)
                rret = ctypes.c_ulong()
                gx, gy = ctypes.c_int(), ctypes.c_int()
                gw, gh = ctypes.c_uint(), ctypes.c_uint()
                bw, depth = ctypes.c_uint(), ctypes.c_uint()
                if not x11.XGetGeometry(display, xid, ctypes.byref(rret),
                                        ctypes.byref(gx), ctypes.byref(gy),
                                        ctypes.byref(gw), ctypes.byref(gh),
                                        ctypes.byref(bw), ctypes.byref(depth)):
                    return
                w, h = int(gw.value), int(gh.value)
                if w <= 0 or h <= 0:
                    return
                if self.button_rect and self.xid:
                    l, t, r, b = self.button_rect
                    lx, ly = ctypes.c_int(), ctypes.c_int()
                    child = ctypes.c_ulong()
                    x11.XTranslateCoordinates(display, self.xid, root, 0, 0,
                                              ctypes.byref(lx), ctypes.byref(ly),
                                              ctypes.byref(child))
                    nx, ny = ctypes.c_int(), ctypes.c_int()
                    x11.XTranslateCoordinates(display, root, xid,
                                              lx.value + int(l), ly.value + int(t),
                                              ctypes.byref(nx), ctypes.byref(ny),
                                              ctypes.byref(child))
                    hole = (nx.value, ny.value,
                            nx.value + (int(r) - int(l)),
                            ny.value + (int(b) - int(t)))
                    rects = _complement_rects(w, h, hole)
                else:
                    rects = [(0, 0, w, h)]
                _shape_rects(x11, xext, display, xid, rects)
            finally:
                x11.XCloseDisplay(display)
        except Exception as e:
            self._log("nemo-shape: %s" % e)

    def _apply_button_shapes(self):
        self._set_layer_input()
        if self.backend != "wayland":
            self._apply_nemo_input()

    def _set_button_rect(self, rect):
        if not (isinstance(rect, (list, tuple)) and len(rect) == 4):
            return
        try:
            l, t, r, b = [int(v) for v in rect]
        except (TypeError, ValueError):
            return
        if r <= l or b <= t:
            return
        mon = self.monitor_rect()
        if mon:
            mw, mh = mon[2], mon[3]
            l = max(0, min(mw - 1, l))
            t = max(0, min(mh - 1, t))
            r = max(l + 1, min(mw, r))
            b = max(t + 1, min(mh, b))
        rect = [l, t, r, b]
        if rect == self.button_rect:
            return
        self.button_rect = rect
        self._log("button rect: %s" % rect)
        self._apply_button_shapes()

    def _restore_icons(self):
        """Вернуть скрытое окно Nemo на место (если оно было скрыто)."""
        if not self.icons_hidden:
            return
        if self.backend == "wayland":
            self.icons_hidden = False
            return
        try:
            xid = self._find_nemo_window()
            if xid:
                x11, _xext = _xlibs()
                display = x11.XOpenDisplay(None)
                if display:
                    try:
                        x11.XMapWindow(display, xid)
                        x11.XSync(display, 0)
                    finally:
                        x11.XCloseDisplay(display)
        except Exception as e:
            self._log("restore-icons: %s" % e)
        self.icons_hidden = False

    def _reset_icons_ui(self):
        """Сбросить кнопку/иконки при смене темы или выходе."""
        self.button_rect = None
        self._icon_rects = []
        self._restore_icons()
        self._apply_button_shapes()

    def _toggle_icons(self):
        if self.backend == "wayland":
            # Скрыть чужое окно nemo-desktop на Wayland нельзя, а кнопка
            # сцены находится под ним и кликов не получает.
            self._log("toggle-icons: на Wayland недоступно")
            return
        if self.icons_hidden:
            self._restore_icons()
        else:
            xid = self._find_nemo_window()
            if not xid:
                return
            try:
                x11, _xext = _xlibs()
                display = x11.XOpenDisplay(None)
                if not display:
                    return
                try:
                    x11.XUnmapWindow(display, xid)
                    x11.XSync(display, 0)
                finally:
                    x11.XCloseDisplay(display)
                self.icons_hidden = True
            except Exception as e:
                self._log("toggle-icons: %s" % e)
                return
        self._log("icons: %s" % ("hidden" if self.icons_hidden else "shown"))
        self._send_icons_state(force=True)
        self._apply_button_shapes()

    def _workarea(self):
        """Рабочая область монитора в координатах окна слоя (физ. пиксели)."""
        mon = self.monitor_rect()
        if not mon:
            return None
        mx, my, mw, mh = mon
        l, t, w, h = mx, my, mw, mh
        if self.backend == "wayland":
            # Gdk на Wayland отдаёт рабочую область в логических пикселях;
            # переводим в физические тем же self.scale, что и иконки.
            m = self._gdk_monitor()
            if m is not None:
                wa = m.get_workarea()
                s = self.scale or 1
                if wa.width > 0 and wa.height > 0:
                    l, t, w, h = wa.x * s, wa.y * s, wa.width * s, wa.height * s
            # На Cinnamon Gdk workarea часто равна всему экрану (панель не
            # вычитается), а _NET_WORKAREA от Muffin — уже без панели.
            # Берём её, только если размеры похожи на физические пиксели
            # монитора (XWayland при другом масштабе может вернуть логические).
            try:
                out = subprocess.run(["xprop", "-root", "_NET_WORKAREA"],
                                     capture_output=True, text=True, timeout=3).stdout
                if "=" in out:
                    vals = [int(v.strip()) for v in out.split("=", 1)[1].split(",")
                            if v.strip()]
                    if (len(vals) >= 4 and vals[2] > 0 and vals[3] > 0
                            and vals[2] >= mw * 0.8 and vals[2] <= mw * 1.05
                            and vals[3] >= mh * 0.5 and vals[3] <= mh * 1.05):
                        l, t, w, h = vals[0], vals[1], vals[2], vals[3]
            except Exception:
                pass
        else:
            try:
                out = subprocess.run(["xprop", "-root", "_NET_WORKAREA"],
                                     capture_output=True, text=True, timeout=3).stdout
                if "=" in out:
                    vals = [int(v.strip()) for v in out.split("=", 1)[1].split(",")
                            if v.strip()]
                    if len(vals) >= 4 and vals[2] > 0 and vals[3] > 0:
                        l, t, w, h = vals[0], vals[1], vals[2], vals[3]
            except Exception:
                pass
        x1 = max(mx, l)
        y1 = max(my, t)
        x2 = min(mx + mw, l + w)
        y2 = min(my + mh, t + h)
        if x2 <= x1 or y2 <= y1:
            return [0, 0, mw, mh]
        return [x1 - mx, y1 - my, x2 - x1, y2 - y1]

    def send_workarea(self):
        wa = self._workarea()
        if wa:
            self.send(json.dumps({"t": "workarea", "v": wa}, separators=(",", ":")))

    def send_lang(self):
        self.send(json.dumps({"t": "lang", "v": self.lang}, separators=(",", ":")))

    def _cleanup(self):
        if self._cleaned:
            return
        self._cleaned = True
        try:
            self._reset_icons_ui()
        except Exception:
            pass

    def start(self):
        ucm = self.view.get_user_content_manager()
        ucm.add_script(WebKit2.UserScript(
            SHIM_JS,
            WebKit2.UserContentInjectedFrames.ALL_FRAMES,
            WebKit2.UserScriptInjectionTime.START,
            None,
            None,
        ))
        ucm.register_script_message_handler("mintland")
        ucm.connect("script-message-received::mintland", self.on_page_message)

        self._load_uri()

    def _load_uri(self):
        # Новая страница начинает с чистого листа: иконки Nemo возвращаем
        # на место, кнопку и её Input-область сбрасываем.
        try:
            self._reset_icons_ui()
        except Exception:
            pass
        # Версия по mtime: WebKit кэширует file:// и после правки темы
        # показывал старую страницу. Считаем максимум по самой странице
        # и по её скриптам — иначе обновлённый engine.js не подхватывался.
        try:
            ver = int(self.html_path.stat().st_mtime)
        except OSError:
            ver = 0
        try:
            for extra in self.html_path.parent.glob("*.js"):
                ver = max(ver, int(extra.stat().st_mtime))
            for extra in self.html_path.parent.glob("*/*.js"):
                ver = max(ver, int(extra.stat().st_mtime))
            # ES-модули тем (например, pixelroom/*.mjs и pixelroom/engine/*.mjs)
            for extra in self.html_path.parent.rglob("*.mjs"):
                ver = max(ver, int(extra.stat().st_mtime))
        except OSError:
            pass

        # Отключаем дисковый кэш: обои читаются с локального диска,
        # кэш только мешает обновлениям (особенно ES-модулям).
        try:
            ctx = self.view.get_context()
            # WebKitGTK 6+ / some 4.1 builds: set_cache_model on WebsiteDataManager
            dm = ctx.get_website_data_manager() if hasattr(ctx, 'get_website_data_manager') else None
            if dm and hasattr(WebKit2, 'CacheModel') and hasattr(dm, 'set_cache_model'):
                dm.set_cache_model(WebKit2.CacheModel.DOCUMENT_VIEWER)
        except Exception:
            pass
        try:
            self.view.get_settings().set_cache_model(
                WebKit2.CacheModel.DOCUMENT_VIEWER)
        except Exception:
            pass

        uri = "file://" + str(self.html_path) + "?wallpaper=1&v=" + str(ver)
        self._log("loading " + uri)
        self.view.load_uri(uri)

    def on_page_message(self, ucm, js_result):
        text = ""
        try:
            jv = js_result.get_js_value() if hasattr(js_result, "get_js_value") else None
            if jv is not None and hasattr(jv, "to_string"):
                text = jv.to_string()
        except Exception:
            pass
        text = (text or "").strip()
        self._log("page-msg: " + text[:60])
        if text == "ready":
            self.send_settings()
            self.send_lang()
            self.send_workarea()
            self.last_icons = None
            self.poll_icons(immediate=True)
            # Первая раскладка нужна сразу: сцена стартует с пустым полем
            # и дорисовывает берег только через морфинг.
            self.send_icons_now()
            self.poll_pause()
            # После map Muffin может положить наш DESKTOP-слой выше nemo.
            # Один короткий remap окна Nemo ставит его на место (см.
            # _restack_layer). Больше одного раза не нужно: каждый remap
            # заставляет иконки мигнуть, а один — незаметен.
            self._restack_layer()
            # После remap возвращаем «дырку» под кнопкой (если она уже есть).
            self._apply_button_shapes()
            return
        # Необязательные сообщения тем (JSON-строкой): кнопка пиксельной
        # комнаты и переключатель иконок.
        try:
            msg = json.loads(text)
        except Exception:
            return
        if not isinstance(msg, dict):
            return
        if msg.get("t") == "button":
            self._set_button_rect(msg.get("r"))
        elif msg.get("t") == "toggle-icons":
            self._toggle_icons()

    def _run_bg(self, key, fn):
        """Выполнить блокирующую работу в фоне и вернуть результат в GTK."""
        if key in self._busy:
            return False
        self._busy.add(key)

        def work():
            try:
                result = fn()
            except Exception:
                result = None
            GLib.idle_add(self._bg_done, key, result)

        threading.Thread(target=work, daemon=True).start()
        return True

    def _bg_done(self, key, result):
        self._busy.discard(key)
        if result is None:
            return False
        cb = getattr(self, "_bg_" + key, None)
        if cb is not None:
            cb(result)
        return False

    def poll_icons(self, immediate=False):
        if immediate:
            try:
                self._apply_icons(iconsource.collect())
            except Exception:
                pass
            return True
        self._run_bg("icons", iconsource.collect)
        return True

    def _bg_icons(self, rects):
        self._apply_icons(rects)

    def _icons_payload(self):
        vis = not self.icons_hidden
        # Прямоугольники отдаём и при скрытых иконках: по ним тема
        # держит кнопку «показать/скрыть иконки» в свободном месте.
        return json.dumps({
            "t": "icons",
            "vis": vis,
            "r": self._icon_rects,
            "s": self.scale,
        }, separators=(",", ":"))

    def _send_icons_state(self, force=False):
        payload = self._icons_payload()
        if not force and payload == self.last_icons:
            return
        self.last_icons = payload
        self.send(payload)

    def _apply_icons(self, rects):
        self._icon_rects = [[round(l * self.scale), round(t * self.scale),
                             round(r * self.scale), round(b * self.scale)]
                            for l, t, r, b in rects]
        payload = self._icons_payload()
        if payload == self.last_icons:
            return
        self.last_icons = payload
        # Дебаунс: при перетаскивании иконки раскладка меняется десятки раз
        # подряд, а пересчёт поля в сцене стоит ~30 мс. Ждём, пока движение
        # прекратится, и отправляем один итоговый набор.
        if self._icons_timer is not None:
            GLib.source_remove(self._icons_timer)
        self._icons_timer = GLib.timeout_add(self.ICONS_DEBOUNCE_MS,
                                              self._flush_icons)

    def _flush_icons(self):
        self._icons_timer = None
        if self.last_icons:
            self.send(self.last_icons)
        return False

    def send_icons_now(self):
        """Отправить раскладку немедленно — без дебаунса."""
        if self._icons_timer is not None:
            GLib.source_remove(self._icons_timer)
            self._icons_timer = None
        if self.last_icons:
            self.send(self.last_icons)

    def poll_control(self):
        """Живое применение темы/параметров из control.json."""
        try:
            data = json.loads(self.control_path.read_text(encoding="utf-8"))
        except Exception:
            return True
        seq = data.get("seq")
        if seq == self.control_seq:
            return True
        self.control_seq = seq
        self.theme_id = data.get("theme", self.theme_id)
        params = data.get("params")
        if isinstance(params, dict):
            self.params = params
        lang = data.get("lang")
        if lang in ("ru", "en") and lang != self.lang:
            self.lang = lang
            self.send_lang()

        html = data.get("html")
        if html:
            p = Path(html)
            if p.is_file() and p.resolve() != self.html_path.resolve():
                self.html_path = p
                self.last_icons = None
                self._log("control: switch theme=%s html=%s" % (self.theme_id, p.name))
                self._load_uri()
                return True

        self._log("control: apply settings theme=%s" % self.theme_id)
        self.send_settings()
        return True

    def send_settings(self):
        if not self.params:
            return
        self.send(json.dumps({"t": "settings", "v": self.params}, separators=(",", ":")))

    def poll_pause(self):
        self._run_bg("pause", self._should_pause)
        return True

    def poll_stats(self):
        try:
            snap = self.stats.snapshot()
            payload = json.dumps({"t": "stats", "v": snap}, separators=(",", ":"))
            if payload != self._last_stats_json:
                self._last_stats_json = payload
                self.send(payload)
        except Exception:
            pass
        return True

    def _bg_pause(self, should):
        if should != self.paused:
            self.paused = should
            self._log("pause=%s" % ("1" if should else "0"))
            self.send(json.dumps({"t": "pause", "v": should}, separators=(",", ":")))

    def _should_pause(self) -> bool:
        if self.backend == "wayland":
            return self._should_pause_wayland()
        try:
            out = subprocess.run(["xprop", "-root", "_NET_ACTIVE_WINDOW"],
                                 capture_output=True, text=True, timeout=3).stdout
            m = None
            for tok in out.split():
                if tok.startswith("0x"):
                    m = tok
                    break
            if not m or m in ("0x0",):
                return False
            if self.xid and m.lower() == hex(self.xid).lower():
                return False
            # один вызов xprop вместо двух: тип и состояние окна
            props = subprocess.run(["xprop", "-id", m, "_NET_WM_WINDOW_TYPE", "_NET_WM_STATE"],
                                   capture_output=True, text=True, timeout=3).stdout.lower()
            if any(k in props for k in ("desktop", "dock", "notification", "tooltip", "menu")):
                return False
            if "_net_wm_state_hidden" in props:
                return False
            maximized = ("_net_wm_state_maximized_horz" in props and "_net_wm_state_maximized_vert" in props)
            fullscreen = "_net_wm_state_fullscreen" in props
            if maximized or fullscreen:
                return True
            # Окно может закрыть рабочий стол и без maximized/fullscreen —
            # просто растянуто почти на весь экран. Считаем площадь
            # перекрытия: 92% (как у Wololand) оставляет запас на панель,
            # док и тени рамки.
            return self._covers_desktop(m)
        except Exception:
            return False

    @staticmethod
    def _list_windows_wayland():
        """Список окон Cinnamon/Muffin: D-Bus, при ошибке — CLI."""
        try:
            from gi.repository import Gio
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            res = bus.call_sync(
                "org.cinnamon.Muffin.Debug",
                "/org/cinnamon/Muffin/Debug",
                "org.cinnamon.Muffin.Debug",
                "ListWindows",
                None,
                GLib.VariantType.new("(aa{sv})"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            windows, = res.unpack()
            if isinstance(windows, list):
                return windows
        except Exception:
            pass
        try:
            out = subprocess.run(["cinnamon-list-windows", "--json"],
                                 capture_output=True, text=True, timeout=3).stdout
            data = json.loads(out)
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def _should_pause_wayland(self) -> bool:
        """Пауза, если активное окно перекрывает рабочий стол (>= 92%).

        На Wayland xprop/xwininfo видят только XWayland-окна, поэтому
        берём список окон у Cinnamon/Muffin. Типы из MetaWindowType:
        0 NORMAL, 1 DESKTOP, 2 DOCK, 3 DIALOG, 4 MODAL_DIALOG, 5 TOOLBAR,
        6 MENU, 7 UTILITY, 8 SPLASHSCREEN, 9 DROPDOWN_MENU, 10 POPUP_MENU,
        11 TOOLTIP, 12 NOTIFICATION, 13 COMBO, 14 DND, 15 OVERRIDE_REDIRECT.
        """
        skip_types = {1, 2, 6, 9, 10, 11, 12, 15}
        for win in self._list_windows_wayland():
            if not win.get("focused"):
                continue
            if win.get("hidden") or win.get("mapped") is False:
                return False
            if win.get("override-redirect"):
                return False
            try:
                wtype = int(win.get("window-type", 0))
            except (TypeError, ValueError):
                wtype = 0
            if wtype in skip_types:
                return False
            rect = win.get("frame-rect")
            if not isinstance(rect, (list, tuple)) or len(rect) < 4:
                return False
            return self._covers_desktop_rect(rect)
        return False

    def _covers_desktop_rect(self, rect) -> bool:
        """Закрывает ли окно монитор хотя бы на 92% (rect — логические px)."""
        try:
            s = self.scale if self.backend == "wayland" else 1
            gx, gy, gw, gh = [float(v) * s for v in rect[:4]]
            if gw <= 0 or gh <= 0:
                return False
            mon = self.monitor_rect()
            if mon is None:
                return False
            mx, my, mw, mh = mon
            ox = max(0.0, min(gx + gw, mx + mw) - max(gx, mx))
            oy = max(0.0, min(gy + gh, my + mh) - max(gy, my))
            area = float(mw * mh)
            if area <= 0:
                return False
            return (ox * oy) * 100 >= area * 92
        except Exception:
            return False

    def _covers_desktop(self, win_id: str) -> bool:
        """Закрывает ли окно рабочий стол хотя бы на 92%."""
        try:
            info = subprocess.run(["xwininfo", "-id", win_id],
                                  capture_output=True, text=True, timeout=3).stdout
            gx = _int_prop(info, "Absolute upper-left X")
            gy = _int_prop(info, "Absolute upper-left Y")
            gw = _int_prop(info, "Width")
            gh = _int_prop(info, "Height")
            if None in (gx, gy, gw, gh) or gw <= 0 or gh <= 0:
                return False
            mon = self.monitor_rect()
            if mon is None:
                return False
            mx, my, mw, mh = mon
            # Перекрытие окна с монитором.
            ox = max(0, min(gx + gw, mx + mw) - max(gx, mx))
            oy = max(0, min(gy + gh, my + mh) - max(gy, my))
            area = float(mw * mh)
            if area <= 0:
                return False
            return (ox * oy) * 100 >= area * 92
        except Exception:
            return False

    def monitor_rect(self):
        """Прямоугольник основного монитора в физических пикселях."""
        if self._monitor_rect is not None:
            return self._monitor_rect
        if self.backend == "wayland":
            m = self._gdk_monitor()
            if m is not None:
                g = m.get_geometry()
                s = self.scale or 1
                self._monitor_rect = (g.x * s, g.y * s, g.width * s, g.height * s)
                return self._monitor_rect
            return None
        try:
            out = subprocess.run(["xrandr", "--listmonitors"],
                                 capture_output=True, text=True, timeout=5).stdout
            for line in out.splitlines()[1:]:
                if "*" not in line:
                    continue
                # Формат: " 0: +*eDP-1 2560/344x1440/193+0+0  eDP-1"
                for tok in line.split():
                    # Геометрия в xrandr: "2560/344x1440/193+0+0", где
                    # 2560 — ширина в пикселях, 1440 — высота, дальше
                    # миллиметры и смещение.
                    if tok.count("/") < 2 or tok.count("+") < 2:
                        continue
                    parts = tok.split("+")
                    segs = parts[0].split("/")
                    try:
                        w = int(segs[0])
                        h = int(segs[1].split("x")[1])
                        ox, oy = int(parts[1]), int(parts[2])
                    except (IndexError, ValueError):
                        continue
                    self._monitor_rect = (ox, oy, w, h)
                    return self._monitor_rect
        except Exception:
            pass
        return None

    def _check_nemo(self):
        """Следить за живостью nemo-desktop.

        Если он упадёт при работающем слое, сцена останется, а иконок
        не будет — пользователь увидит обои без ярлыков и не поймёт
        причину. Сообщаем один раз.
        """
        self._run_bg("nemo", self._nemo_alive_now)
        return True

    @staticmethod
    def _nemo_alive_now():
        try:
            return subprocess.run(["pgrep", "-x", "nemo-desktop"],
                                  capture_output=True, timeout=3).returncode == 0
        except Exception:
            return None

    def _bg_nemo(self, alive):
        if alive is None:
            return
        if alive == self._nemo_alive:
            if alive:
                self._nemo_misses = 0
            return
        if alive:
            self._nemo_alive = True
            self._nemo_misses = 0
            self._log("nemo-desktop снова работает")
            return
        # Не паникуем с первого же опроса: на Wayland wall-on.sh
        # перезапускает Nemo после появления слоя, и он может отсутствовать
        # пару секунд.
        self._nemo_misses += 1
        if self._nemo_misses < 2:
            return
        self._nemo_alive = False
        self._log("ВНИМАНИЕ: nemo-desktop пропал — иконки не рисуются")
        self._notify_once()

    def _notify_once(self):
        if self._nemo_notified:
            return
        self._nemo_notified = True
        try:
            subprocess.run(
                ["notify-send", "-a", "Mintland",
                 "Mintland: иконки рабочего стола недоступны",
                 "Процесс nemo-desktop не запущен. Перезапустите его "
                 "или выключите и включите слой."],
                capture_output=True, timeout=5)
        except Exception:
            pass

    def send(self, json_str: str):
        try:
            self.view.run_javascript("__mintlandRecv('%s')" % json_str.replace("'", "\\'"))
        except Exception:
            pass

    def _log(self, msg):
        path = RUNTIME / "wall.log"
        try:
            # Лог не должен расти без предела: при долгой работе он
            # занимает место и мешает читать свежие сообщения.
            if path.exists() and path.stat().st_size > 256 * 1024:
                path.unlink()
        except Exception:
            pass
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(str(path), "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except Exception:
            print(msg, file=sys.stderr)

    def _health(self):
        """Раз в 10 минут: сколько памяти занято и как долго работает слой."""
        rss_mb = 0.0
        try:
            with open("/proc/self/status", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        rss_mb = int(line.split()[1]) / 1024.0
                        break
        except Exception:
            pass
        uptime = int(time.time() - self.started_at)
        self._log("health: rss %.0f МБ, аптайм %d:%02d" % (
            rss_mb, uptime // 60, uptime % 60))

    def _on_load_failed(self, webview, event, uri, error):
        self._log("load-failed: %s %s" % (uri, error))

    def _on_load_changed(self, webview, event):
        self._log("load-changed: %s" % event)


def main():
    global _HOST
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", default=str(HERE / "prototype" / "flat.html"))
    ap.add_argument("--control", default=str(RUNTIME / "control.json"),
                    help="JSON с выбранной темой и параметрами")
    ap.add_argument("--marker", default=MARKER, help="маркер для pgrep (ярлыки)")
    ap.add_argument("--backend", choices=("auto", "x11", "wayland"),
                    default="auto", help="платформенный бэкенд (по умолчанию auto)")
    args = ap.parse_args()

    try:
        _HOST = ThemeHost(Path(args.html), Path(args.control),
                          backend=args.backend)
        signal.signal(signal.SIGTERM, _term)
        signal.signal(signal.SIGINT, _term)
        _HOST.build_window()
    except Exception as e:
        print("themehost: ошибка запуска: %s" % e, file=sys.stderr)
        return 1
    _HOST.start()

    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
