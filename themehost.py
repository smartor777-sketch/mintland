#!/usr/bin/env python3
# themehost.py — хост темы Mintland на Linux Mint (Cinnamon/X11 и Wayland).
#
# Слой: WebKit рисует выбранную тему (flat.html / meadow.html). Тема и
# параметры читаются из control.json (run/ в репозитории, ~/.cache/mintland/
# в установленном пакете), который пишет switcher.py.
#
# Платформенный слой вынесен в adapters/: X11 (EWMH, Nemo/Caja/XFCE/LXQt) и
# Wayland (Cinnamon/Nemo), выбор адаптера — adapters/__init__.py.
# X11: окно типа DESKTOP; nemo-desktop стартует ДО слоя и рисует иконки поверх.
# Wayland: gtk-layer-shell (libgtk-layer-shell через ctypes), слой BOTTOM;
# nemo-desktop перезапускается ПОСЛЕ поднятия слоя, чтобы его поверхность
# оказалась выше сцены (см. adapters/wayland.py и docs/WAYLAND.md).

import argparse
import atexit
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

from adapters import detect_backend, make_platform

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

class Layer:
    """Одно окно-слой на один монитор (X11 — по окну на монитор)."""

    def __init__(self, host, monitor, index=0):
        self.host = host
        self.monitor = monitor
        self.index = index
        self.geom = monitor.get_geometry() if monitor is not None else None
        self.win = None
        self.view = None
        self.xid = None
        self.scale = 1          # физ. пиксели на логический пиксель GDK
        self.zoom = 1.0         # пользовательский масштаб слоя для монитора
        self.ready = False
        self.mapped = False
        self.is_front = False
        self.paused = False
        self.button_rect = None
        self.last_icons = None
        self.icons_timer = None
        self.icon_rects = []
        self._monitor_rect = None

    def _log(self, msg):
        self.host._log(msg)

    def _gdk_monitor(self):
        return self.monitor

    def monitor_rect(self):
        """Прямоугольник монитора в физических пикселях (с кэшем)."""
        if self._monitor_rect is not None:
            return self._monitor_rect
        if self.host.platform is None:
            return None
        rect = self.host.platform.monitor_rect(self)
        if rect is None and self.monitor is not None:
            g = self.monitor.get_geometry()
            s = self.scale or 1
            rect = (g.x * s, g.y * s, g.width * s, g.height * s)
        if rect is not None:
            self._monitor_rect = rect
        return rect

    def _set_layer_input(self):
        self.host._set_layer_input(self)

    def _toggle_icons(self):
        self.host._toggle_icons()

    def is_own_window(self, win):
        return self.host._is_own_window(win)


class ThemeHost:
    # Сколько ждать после последнего изменения раскладки, прежде чем слать
    # её сцене. 700 мс — как у Wololand: достаточно, чтобы отсечь
    # промежуточные кадры перетаскивания, и незаметно при обычных правках.
    # Слой полян пересобирается за 2–6 мс, поэтому дебаунс можно держать
    # коротким: поляна следует за иконкой почти сразу, а не через 0.7 с.
    ICONS_DEBOUNCE_MS = 80

    def __init__(self, html_path: Path, control_path: Path = None,
                 backend: str = "auto", desktop: str = "auto"):
        self.html_path = html_path
        self.control_path = control_path or (RUNTIME / "control.json")
        self._requested_backend = backend
        self._requested_desktop = desktop
        self.backend = None
        self.platform = None
        self.desktop_id = "none"
        self._ready_written = False
        self.theme_id = None
        self.params = {}
        self.control_seq = None
        self.layers = []
        self._platform_ready_called = False
        self._nemo_alive = True
        self._nemo_misses = 0
        self._nemo_notified = False
        self.started_at = time.time()
        # Кнопка темы «показать/скрыть иконки»: окно nemo-desktop/иконки
        # общие для всех мониторов, поэтому состояние скрытия одно.
        self.icons_hidden = False
        self.monitor_scales = []
        self.front_enabled = False
        self.front_layers = []
        self._front_wait_t0 = None
        self._front_missing_logged = False
        self._icon_monitors = []
        self._icon_watch_paths = set()
        self._icon_watch_timer = None
        self._icon_change_recent = 0.0
        self._icon_last_rects = None
        self._layers_built = False
        self._started = False
        self._rgba_visual = None
        self._monitor_timer = None
        self._monitor_watch = []
        self._monitors_connected = False
        self._monitor_sig = None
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
        self.monitor_scales = self._parse_monitor_scales(
            data.get("monitor_scale"))
        if "front" in data:
            self.front_enabled = bool(data.get("front"))
        self.control_seq = data.get("seq")
        self._log("control init: theme=%s html=%s" % (self.theme_id, self.html_path.name))

    @staticmethod
    def _clamp_zoom(value):
        try:
            z = float(value)
        except (TypeError, ValueError):
            return 1.0
        if not (z > 0):
            return 1.0
        return max(1.0, min(3.0, z))

    @classmethod
    def _parse_monitor_scales(cls, value):
        if not isinstance(value, (list, tuple)):
            return []
        return [cls._clamp_zoom(v) for v in value]

    def _scale_for_index(self, index):
        if 0 <= index < len(self.monitor_scales):
            return self.monitor_scales[index]
        return 1.0

    def _theme_scalable(self):
        """Пиксельную комнату не масштабируем: у неё свой расчёт размера."""
        if self.html_path.name == "pixelroom.html":
            return False
        if self.theme_id == "pixelroom":
            return False
        return True

    def _layer_zoom(self, layer):
        if not self._theme_scalable():
            return 1.0
        return self._clamp_zoom(getattr(layer, "zoom", 1.0))

    def _apply_layer_zoom(self, layer):
        if layer.view is None:
            return
        zoom = self._layer_zoom(layer)
        try:
            layer.view.set_zoom_level(float(zoom))
            self._log("zoom[%d]=%s" % (layer.index, zoom))
        except Exception as e:
            self._log("zoom[%d]: %s" % (layer.index, e))

    def _current_monitors(self):
        display = Gdk.Display.get_default()
        result = []
        if display is not None:
            for i in range(display.get_n_monitors()):
                m = display.get_monitor(i)
                if m is not None:
                    result.append(m)
        return display, result

    @staticmethod
    def _monitor_signature(monitors):
        sig = []
        for m in monitors:
            try:
                g = m.get_geometry()
                sig.append((int(g.x), int(g.y), int(g.width), int(g.height),
                            int(m.get_scale_factor())))
            except Exception:
                pass
        return tuple(sig)

    def _create_layers(self, initial=False):
        display, monitors = self._current_monitors()
        all_monitors = list(monitors)
        self._monitor_sig = self._monitor_signature(all_monitors)
        if not monitors:
            monitors = [None]

        # Иконки Nemo/Caja хранятся в координатах своего монитора —
        # передаём провайдеру геометрию всех мониторов для сдвига.
        try:
            rects = []
            for m in all_monitors or monitors:
                if m is None:
                    continue
                g = m.get_geometry()
                rects.append((g.x, g.y, g.width, g.height))
            self.platform.set_monitor_rects(rects)
        except Exception as e:
            self._log("monitor-rects: %s" % e)

        self.layers = []
        for idx, monitor in enumerate(monitors):
            layer = Layer(self, monitor, idx)
            layer.zoom = self._scale_for_index(idx)
            self.layers.append(layer)
            self._create_layer_window(layer, self._rgba_visual)
        self._layers_built = True

        if initial:
            while Gtk.events_pending():
                Gtk.main_iteration()

        for layer in self.layers:
            try:
                self.platform.after_show_post_events(
                    layer, layer.win.get_window() if layer.win else None)
            except Exception as e:
                self._log("after-show[%d]: %s" % (layer.index, e))

        # Следим за изменением геометрии/масштаба уже существующих мониторов.
        for mon, hid in list(getattr(self, "_monitor_watch", [])):
            try:
                mon.disconnect(hid)
            except Exception:
                pass
        self._monitor_watch = []
        for mon in all_monitors:
            try:
                hid = mon.connect("invalidate", self._on_monitor_changed)
                self._monitor_watch.append((mon, hid))
            except Exception:
                pass

    def _watch_display_monitors(self):
        if self._monitors_connected:
            return
        display = Gdk.Display.get_default()
        if display is None:
            return
        try:
            display.connect("monitor-added", self._on_monitor_changed)
            display.connect("monitor-removed", self._on_monitor_changed)
            self._monitors_connected = True
        except Exception as e:
            self._log("monitor-signals: %s" % e)

    def poll_monitors(self):
        """Страховка от hotplug/смены масштаба: Wayland не всегда шлёт signal."""
        if self._cleaned or self.platform is None:
            return True
        _display, monitors = self._current_monitors()
        sig = self._monitor_signature(monitors)
        if sig != self._monitor_sig and self._monitor_timer is None:
            self._on_monitor_changed()
        return True

    def _on_monitor_changed(self, *_args):
        if self._cleaned:
            return
        if self._monitor_timer is not None:
            try:
                GLib.source_remove(self._monitor_timer)
            except Exception:
                pass
        # Хотплаг/смена раскладки приходят серией сигналов — собираем их
        # в один перезапуск слоёв.
        self._monitor_timer = GLib.timeout_add(
            500, self._rebuild_layers_timeout)

    def _destroy_front_layers(self):
        old = list(self.front_layers)
        self.front_layers = []
        if old:
            self._log("front: destroy %d layers" % len(old))
        for layer in old:
            if layer.icons_timer is not None:
                try:
                    GLib.source_remove(layer.icons_timer)
                except Exception:
                    pass
                layer.icons_timer = None
            try:
                self.platform.layer_removed(layer)
            except Exception:
                pass
            try:
                if layer.view is not None:
                    layer.view.stop_loading()
            except Exception:
                pass
            try:
                if layer.win is not None:
                    layer.win.destroy()
            except Exception:
                pass

    def _front_page_path(self):
        if not self.front_enabled:
            return None
        base = self.html_path.parent
        if self.theme_id:
            cand = base / ("front-%s.html" % self.theme_id)
            if cand.is_file():
                return cand
        cand = base / "front.html"
        return cand if cand.is_file() else None

    def _create_front_layers(self):
        if self.front_layers or not self.front_enabled or not self.layers:
            return
        path = self._front_page_path()
        if path is None:
            if not self._front_missing_logged:
                self._front_missing_logged = True
                self._log("front: no front page in %s" % self.html_path.parent)
            return
        self._front_missing_logged = False
        created = []
        for main in list(self.layers):
            front = Layer(self, main.monitor, main.index)
            front.is_front = True
            front.zoom = self._scale_for_index(front.index)
            created.append(front)
            self.front_layers.append(front)
            self._create_layer_window(front, self._rgba_visual)
        for front in created:
            try:
                self.platform.after_show_post_events(
                    front, front.win.get_window() if front.win else None)
            except Exception as e:
                self._log("front after-show[%d]: %s" % (front.index, e))
            try:
                self._attach_layer_page(front, front=True)
            except Exception as e:
                self._log("front attach[%d]: %s" % (front.index, e))
        self._log("front: created %d layers" % len(created))

    def poll_front(self):
        if self._cleaned:
            return True
        if not getattr(self.platform, "supports_front_layer", True):
            if self.front_layers:
                self._destroy_front_layers()
            self._front_wait_t0 = None
            return True
        if not self.front_enabled:
            if self.front_layers:
                self._destroy_front_layers()
            self._front_wait_t0 = None
            return True
        if self.front_layers:
            return True
        if not self.layers or not all(l.ready for l in self.layers):
            self._front_wait_t0 = None
            return True
        if self._front_wait_t0 is None:
            self._front_wait_t0 = time.monotonic()
        marker = (RUNTIME / "nemo-ready").is_file()
        if not marker and time.monotonic() - self._front_wait_t0 < 8.0:
            return True
        if not marker:
            self._log("front: nemo-ready marker missing, creating anyway")
        self._front_wait_t0 = None
        self._create_front_layers()
        return True

    def _teardown_layers(self):
        self._destroy_front_layers()
        old = list(self.layers)
        self.layers = []
        self._layers_built = False
        self._platform_ready_called = False
        for mon, hid in list(self._monitor_watch):
            try:
                mon.disconnect(hid)
            except Exception:
                pass
        self._monitor_watch = []
        for layer in old:
            if layer.icons_timer is not None:
                try:
                    GLib.source_remove(layer.icons_timer)
                except Exception:
                    pass
                layer.icons_timer = None
            try:
                self.platform.layer_removed(layer)
            except Exception:
                pass
            try:
                if layer.view is not None:
                    layer.view.stop_loading()
            except Exception:
                pass
            try:
                if layer.win is not None:
                    layer.win.destroy()
            except Exception:
                pass

    def _rebuild_layers_timeout(self):
        self._monitor_timer = None
        self._rebuild_layers()
        return False

    def _rebuild_layers(self):
        if self._cleaned or self.platform is None:
            return
        try:
            _display, monitors = self._current_monitors()
            desc = ", ".join(
                "%dx%d+%d+%d" % (
                    m.get_geometry().width, m.get_geometry().height,
                    m.get_geometry().x, m.get_geometry().y)
                for m in monitors) or "none"
            self._log("monitors: rebuild %d (%s)" % (len(monitors), desc))
            self._teardown_layers()
            self._create_layers(initial=False)
            if self._started:
                for layer in list(self.layers):
                    self._attach_layer_page(layer)
        except Exception as e:
            self._log("monitor-rebuild: %s" % e)

    def _setup_icon_monitors(self):
        """Событийное обновление списка файлов рабочего стола.

        Позиции иконок Nemo хранит в gvfs-метаданных в памяти демона (на
        диск они попадают с задержкой), поэтому их изменения ловятся быстрым
        опросом через Gio; здесь же следим за каталогом рабочего стола и
        desktop-metadata, чтобы новые/удалённые файлы подхватывались сразу.
        """
        if self._icon_monitors:
            return
        try:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio
        except Exception:
            return
        def add_monitor(path, is_dir):
            try:
                key = str(path)
                if key in self._icon_watch_paths:
                    return
                self._icon_watch_paths.add(key)
                obj = Gio.File.new_for_path(key)
                if is_dir:
                    mon = obj.monitor_directory(
                        Gio.FileMonitorFlags.WATCH_MOVES, None)
                else:
                    mon = obj.monitor_file(Gio.FileMonitorFlags.NONE, None)
                mon.connect("changed", self._on_icon_meta_changed)
                self._icon_monitors.append(mon)
            except Exception:
                pass
        icons = getattr(getattr(self.platform, "desktop", None),
                        "icons", None)
        if icons is not None:
            dd = getattr(icons, "desktop_dir", None)
            if dd and Path(dd).is_dir():
                add_monitor(dd, True)
            mp = getattr(icons, "metadata_path", None)
            if mp and Path(mp).is_file():
                add_monitor(mp, False)
        else:
            for mp in (
                Path.home() / ".config" / "nemo" / "desktop-metadata",
                Path.home() / ".config" / "caja" / "desktop-metadata",
            ):
                if mp.is_file():
                    add_monitor(mp, False)

    def _on_icon_meta_changed(self, monitor, file, other, event_type,
                              *_args):
        try:
            base = file.get_basename() if file is not None else ""
        except Exception:
            base = ""
        if base.startswith("."):
            return
        self._icon_change_recent = time.monotonic()
        if self._icon_watch_timer is not None:
            try:
                GLib.source_remove(self._icon_watch_timer)
            except Exception:
                pass
        self._icon_watch_timer = GLib.timeout_add(
            60, self._icon_watch_timeout)

    def _icon_watch_timeout(self):
        self._icon_watch_timer = None
        self.poll_icons()
        return False

    def poll_icons_fast(self):
        """Быстрый опрос через Gio, пока виден рабочий стол.

        Gio query_info занимает <1 мс на иконку и не запускает процессов,
        поэтому на видимом мониторе можно опрашивать каждые 200 мс; на паузе
        (окно перекрыло монитор) остаётся только резервный опрос раз в 2 с.
        """
        if self._cleaned or not self.layers:
            return True
        visible = any(
            l.ready and not getattr(l, "paused", False)
            for l in self.layers)
        if visible:
            self.poll_icons()
        return True

    def build_window(self):
        self.backend = detect_backend(self._requested_backend)
        self.platform = make_platform(self.backend, self._requested_desktop)
        self.desktop_id = self.platform.desktop_id
        self._log(self.platform.log_summary())

        screen = Gdk.Screen.get_default()
        self._rgba_visual = screen.get_rgba_visual() if screen else None
        self._create_layers(initial=True)
        self._watch_display_monitors()
        self._setup_icon_monitors()

        # Порядок слоёв и «дырка» под кнопку применяются после ready от
        # страницы темы (см. on_page_message), когда сцена уже загружена.

        # Позиции иконок меняются только при перетаскивании — 2 с достаточно.
        # Пауза проверяется раз в секунду, в фоновом потоке.
        GLib.timeout_add(2000, self.poll_icons)
        GLib.timeout_add(200, self.poll_icons_fast)
        GLib.timeout_add(1000, self.poll_pause)
        GLib.timeout_add(1000, self.poll_monitors)
        GLib.timeout_add(500, self.poll_front)
        GLib.timeout_add(500, self.poll_control)
        GLib.timeout_add(2000, self.poll_stats)
        GLib.timeout_add_seconds(600, self._health)
        GLib.timeout_add_seconds(5, self._check_nemo)

    def _create_layer_window(self, layer, rgba_visual):
        layer.win = Gtk.Window(title=MARKER)
        layer.win.set_decorated(False)
        layer.win.set_accept_focus(False)
        layer.win.set_focus_on_map(False)
        self.platform.prepare_window(layer)

        if rgba_visual is not None:
            layer.win.set_visual(rgba_visual)
            layer.win.set_app_paintable(True)

        layer.view = WebKit2.WebView()
        # Тема грузится с file:// и подтягивает PNG-ассеты (пальмы, мальчик,
        # котёнок). Без этого WebKit может запретить доступ к соседним файлам.
        try:
            ws = layer.view.get_settings()
            ws.set_allow_file_access_from_file_urls(True)
        except Exception:
            pass
        layer.view.set_hexpand(True)
        layer.view.set_vexpand(True)
        rgba = Gdk.RGBA(0, 0, 0, 0)
        try:
            layer.view.set_background_color(rgba)
        except Exception:
            pass
        layer.view.connect("load-failed", self._on_load_failed)
        layer.view.connect("load-changed", self._on_load_changed)
        layer.win.add(layer.view)

        monitor = layer.monitor
        geom = monitor.get_geometry() if monitor is not None else None
        self.platform.configure_geometry(layer, monitor, geom)
        if geom is not None:
            self._log("layer %d: monitor %dx%d+%d+%d" % (
                layer.index, geom.width, geom.height, geom.x, geom.y))
        else:
            self._log("layer %d: monitor unknown" % layer.index)

        layer.win.connect(
            "map-event", lambda *_a, l=layer: self._on_map_event(l, *_a))
        layer.win.show_all()
        gdkwin = layer.win.get_window()
        self.platform.after_show_pre_events(layer, gdkwin)

    def _on_map_event(self, layer, *_args):
        """Отметить готовность слоя (run/ready) для wall-on.sh.

        Пишем маркер только когда замаплены все слои-мониторы, иначе на
        Wayland wall-on.sh перезапустит Nemo до появления части поверхностей.
        """
        if layer is not None:
            layer.mapped = True
            if getattr(layer, "is_front", False):
                return False
        if self._ready_written:
            return False
        if (not self._layers_built or not self.layers or
                not all(getattr(l, "mapped", False) for l in self.layers)):
            return False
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

    def _is_own_window(self, win):
        try:
            win = int(win)
        except (TypeError, ValueError):
            return False
        return any(layer.xid and int(layer.xid) == win
                   for layer in self.layers)

    def _set_layer_input(self, layer):
        """Input-область слоя: прямоугольники, которые разрешил платформенный
        адаптер (для Nemo/Caja — только кнопка темы; для Wayland/обоев — пусто).

        Делается через GDK, а не «сырым» XShape: GTK держит собственную
        копию input-региона и при перерисовках/смене состояния может
        перезаписать форму, выставленную в обход GDK. Координаты GDK
        ждёт в логических пикселях и сам умножает их на масштаб окна.
        """
        try:
            gdkwin = layer.win.get_window() if layer.win else None
        except Exception:
            gdkwin = None
        if gdkwin is None:
            return
        try:
            import cairo
            rects = (self.platform.layer_input_rects(layer)
                     if self.platform else [])
            reg = cairo.Region()
            if rects:
                sf = gdkwin.get_scale_factor() or 1
                for l, t, r, b in rects:
                    if r > l and b > t:
                        reg.union(cairo.RectangleInt(
                            round(l / sf), round(t / sf),
                            max(1, round((r - l) / sf)),
                            max(1, round((b - t) / sf))))
            gdkwin.input_shape_combine_region(reg, 0, 0)
        except Exception as e:
            self._log("layer-shape: %s" % e)

    def _apply_button_shapes(self):
        for layer in list(self.layers):
            self._set_layer_input(layer)
        try:
            self.platform.apply_desktop_input(self)
        except Exception as e:
            self._log("desktop-shape: %s" % e)

    def _set_button_rect(self, layer, rect):
        if not (isinstance(rect, (list, tuple)) and len(rect) == 4):
            return
        try:
            l, t, r, b = [int(v) for v in rect]
        except (TypeError, ValueError):
            return
        if r <= l or b <= t:
            return
        mon = layer.monitor_rect()
        if mon:
            mw, mh = mon[2], mon[3]
            l = max(0, min(mw - 1, l))
            t = max(0, min(mh - 1, t))
            r = max(l + 1, min(mw, r))
            b = max(t + 1, min(mh, b))
        rect = [l, t, r, b]
        if rect == layer.button_rect:
            return
        layer.button_rect = rect
        self._log("button rect: %s" % rect)
        self._apply_button_shapes()

    def _restore_icons(self):
        """Вернуть скрытые иконки на место (если адаптер это умеет)."""
        if not self.icons_hidden:
            return
        try:
            result = self.platform.restore_icons(self)
            # Адаптеры возвращают False при ошибке; None (Wayland) считаем успехом.
            if result is False:
                self._log("restore-icons: не удалось вернуть иконки")
                return
        except Exception as e:
            self._log("restore-icons: %s" % e)
            return
        self.icons_hidden = False

    def _reset_icons_ui(self, layer=None):
        """Сбросить кнопку/иконки при смене темы или выходе."""
        targets = [layer] if layer is not None else list(self.layers)
        for target in targets:
            target.button_rect = None
            target.icon_rects = []
            target.last_icons = None
        self._restore_icons()
        self._apply_button_shapes()

    def _toggle_icons(self):
        if self.icons_hidden:
            self._restore_icons()
        else:
            ok = False
            try:
                ok = bool(self.platform.hide_icons(self))
            except Exception as e:
                self._log("toggle-icons: %s" % e)
                return
            if not ok:
                self._log("toggle-icons: недоступно для desktop=%s" % self.desktop_id)
                return
            self.icons_hidden = True
        self._log("icons: %s" % ("hidden" if self.icons_hidden else "shown"))
        for layer in list(self.layers) + list(self.front_layers):
            self._send_icons_state(layer, force=True)
        self._apply_button_shapes()

    def _workarea(self, layer):
        """Рабочая область монитора в координатах окна слоя (физ. пиксели)."""
        if self.platform is None:
            return None
        return self.platform.workarea(layer)

    def send_workarea(self, layer=None):
        targets = [layer] if layer is not None else list(self.layers)
        for target in targets:
            wa = self._workarea(target)
            if wa:
                self.send(json.dumps({"t": "workarea", "v": wa},
                                     separators=(",", ":")), target)

    def send_lang(self, layer=None):
        self.send(json.dumps({"t": "lang", "v": self.lang}, separators=(",", ":")),
                  layer)

    def _cleanup(self):
        if self._cleaned:
            return
        self._cleaned = True
        try:
            self._destroy_front_layers()
        except Exception:
            pass
        if self._icon_watch_timer is not None:
            try:
                GLib.source_remove(self._icon_watch_timer)
            except Exception:
                pass
            self._icon_watch_timer = None
        for mon in self._icon_monitors:
            try:
                mon.cancel()
            except Exception:
                pass
        self._icon_monitors = []
        if self._monitor_timer is not None:
            try:
                GLib.source_remove(self._monitor_timer)
            except Exception:
                pass
            self._monitor_timer = None
        try:
            self._reset_icons_ui()
        except Exception:
            pass
        try:
            if self.platform is not None:
                self.platform.cleanup()
        except Exception:
            pass

    def _attach_layer_page(self, layer, front=False):
        layer.is_front = bool(front)
        ucm = layer.view.get_user_content_manager()
        ucm.add_script(WebKit2.UserScript(
            SHIM_JS,
            WebKit2.UserContentInjectedFrames.ALL_FRAMES,
            WebKit2.UserScriptInjectionTime.START,
            None,
            None,
        ))
        ucm.register_script_message_handler("mintland")
        ucm.connect(
            "script-message-received::mintland",
            lambda ucm_, js_result, l=layer: self.on_page_message(
                l, ucm_, js_result))
        self._load_uri(layer)

    def start(self):
        self._started = True
        for layer in list(self.layers):
            self._attach_layer_page(layer)

    def _load_uri(self, layer):
        is_front = bool(getattr(layer, "is_front", False))
        layer.ready = False
        layer.last_icons = None
        if is_front:
            page = self._front_page_path()
            if page is None:
                return
            self._apply_layer_zoom(layer)
        else:
            # Новая страница начинает с чистого листа: иконки Nemo возвращаем
            # на место, кнопку и её Input-область сбрасываем.
            try:
                self._reset_icons_ui(layer)
            except Exception:
                pass
            self._apply_layer_zoom(layer)
            page = self.html_path
        # Версия по mtime: WebKit кэширует file:// и после правки темы
        # показывал старую страницу. Считаем максимум по самой странице
        # и по её скриптам — иначе обновлённый engine.js не подхватывался.
        try:
            ver = int(page.stat().st_mtime)
        except OSError:
            ver = 0
        try:
            for extra in page.parent.glob("*.js"):
                ver = max(ver, int(extra.stat().st_mtime))
            for extra in page.parent.glob("*/*.js"):
                ver = max(ver, int(extra.stat().st_mtime))
            # ES-модули тем (например, pixelroom/*.mjs и pixelroom/engine/*.mjs)
            for extra in page.parent.rglob("*.mjs"):
                ver = max(ver, int(extra.stat().st_mtime))
        except OSError:
            pass

        # Отключаем дисковый кэш: обои читаются с локального диска,
        # кэш только мешает обновлениям (особенно ES-модулям).
        try:
            ctx = layer.view.get_context()
            # WebKitGTK 6+ / some 4.1 builds: set_cache_model on WebsiteDataManager
            dm = ctx.get_website_data_manager() if hasattr(ctx, 'get_website_data_manager') else None
            if dm and hasattr(WebKit2, 'CacheModel') and hasattr(dm, 'set_cache_model'):
                dm.set_cache_model(WebKit2.CacheModel.DOCUMENT_VIEWER)
        except Exception:
            pass
        try:
            layer.view.get_settings().set_cache_model(
                WebKit2.CacheModel.DOCUMENT_VIEWER)
        except Exception:
            pass

        uri = ("file://" + str(page) + "?wallpaper=1&v=" + str(ver) +
               ("&front=1" if is_front else ""))
        self._log(("loading front " if is_front else "loading ") + uri)
        layer.view.load_uri(uri)

    def on_page_message(self, layer, ucm, js_result):
        text = ""
        try:
            jv = js_result.get_js_value() if hasattr(js_result, "get_js_value") else None
            if jv is not None and hasattr(jv, "to_string"):
                text = jv.to_string()
        except Exception:
            pass
        text = (text or "").strip()
        self._log("page-msg: " + text[:60])
        if getattr(layer, "is_front", False):
            if text != "ready":
                return
            layer.ready = True
            self.send_lang(layer)
            self.send(json.dumps({"t": "theme", "v": self.theme_id or ""},
                                 separators=(",", ":")), layer)
            main = next((l for l in self.layers if l.index == layer.index), None)
            should = bool(main.paused) if main is not None else False
            layer.paused = should
            self.send(json.dumps({"t": "pause", "v": should},
                                 separators=(",", ":")), layer)
            layer.last_icons = None
            self.poll_icons(immediate=True)
            self.send_icons_now(layer)
            return
        if text == "ready":
            layer.ready = True
            self.send_settings(layer=layer)
            self.send_lang(layer)
            self.send_workarea(layer)
            layer.last_icons = None
            self.poll_icons(immediate=True)
            # Первая раскладка нужна сразу: сцена стартует с пустым полем
            # и дорисовывает берег только через морфинг.
            self.send_icons_now(layer)
            self.poll_pause()
            # Адаптер рабочего стола сам решает, нужно ли после появления
            # сцены поправить порядок окон (Nemo/Caja на X11) или ничего
            # не делать (Wayland, generic X11).
            if not self._platform_ready_called:
                self._platform_ready_called = True
                try:
                    self.platform.on_ready(layer)
                except Exception as e:
                    self._log("platform-ready: %s" % e)
            # После возможного remap возвращаем «дырку» под кнопкой.
            self._apply_button_shapes()
            try:
                self.platform.on_layer_ready(layer)
            except Exception as e:
                self._log("layer-ready[%d]: %s" % (layer.index, e))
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
            self._set_button_rect(layer, msg.get("r"))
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

    def _icons_ready(self, rects):
        try:
            sig = [list(r) for r in rects]
            if sig != self._icon_last_rects:
                self._icon_last_rects = sig
                self._icon_change_recent = time.monotonic()
        except Exception:
            pass
        self._apply_icons(rects)

    def poll_icons(self, immediate=False):
        if immediate:
            try:
                self._icons_ready(self.platform.collect_icons())
            except Exception:
                pass
            return True
        self._run_bg("icons", self.platform.collect_icons)
        return True

    def _bg_icons(self, rects):
        self._icons_ready(rects)

    def _icons_for_layer(self, layer, rects):
        """Иконки в координатах окна слоя (физ. пиксели этого монитора)."""
        origin_x = origin_y = 0
        mw = mh = None
        if layer.monitor is not None:
            g = layer.monitor.get_geometry()
            origin_x, origin_y = g.x, g.y
            mw, mh = g.width, g.height
        scale = layer.scale or 1
        out = []
        for l, t, r, b in rects:
            if mw is not None:
                x1 = max(float(l), float(origin_x))
                y1 = max(float(t), float(origin_y))
                x2 = min(float(r), float(origin_x + mw))
                y2 = min(float(b), float(origin_y + mh))
                if x2 <= x1 or y2 <= y1:
                    continue
                l, t, r, b = x1 - origin_x, y1 - origin_y, x2 - origin_x, y2 - origin_y
            out.append([round(l * scale), round(t * scale),
                        round(r * scale), round(b * scale)])
        return out

    def _icons_payload(self, layer):
        vis = not self.icons_hidden
        # Прямоугольники отдаём и при скрытых иконках: по ним тема
        # держит кнопку «показать/скрыть иконки» в свободном месте.
        # s — сколько физических пикселей приходится на CSS-пиксель темы:
        # масштаб GDK, умноженный на пользовательский zoom монитора.
        zoom = self._layer_zoom(layer)
        s = (layer.scale or 1) * zoom
        if abs(s - round(s)) < 1e-6:
            s = int(round(s))
        else:
            s = round(s, 4)
        return json.dumps({
            "t": "icons",
            "vis": vis,
            "r": layer.icon_rects,
            "s": s,
        }, separators=(",", ":"))

    def _send_icons_state(self, layer, force=False):
        payload = self._icons_payload(layer)
        if not force and payload == layer.last_icons:
            return
        layer.last_icons = payload
        self.send(payload, layer)

    def _apply_icons(self, rects):
        for layer in list(self.layers) + list(self.front_layers):
            if not layer.ready:
                continue
            layer.icon_rects = self._icons_for_layer(layer, rects)
            payload = self._icons_payload(layer)
            if payload == layer.last_icons:
                continue
            layer.last_icons = payload
            # Дебаунс: при перетаскивании иконки раскладка меняется десятки раз
            # подряд, а пересчёт поля в сцене стоит ~30 мс. Ждём, пока движение
            # прекратится, и отправляем один итоговый набор.
            if layer.icons_timer is not None:
                GLib.source_remove(layer.icons_timer)
            layer.icons_timer = GLib.timeout_add(
                self.ICONS_DEBOUNCE_MS, self._flush_icons, layer)

    def _flush_icons(self, layer):
        layer.icons_timer = None
        if layer.last_icons:
            self.send(layer.last_icons, layer)
        return False

    def send_icons_now(self, layer=None):
        """Отправить раскладку немедленно — без дебаунса."""
        targets = ([layer] if layer is not None
                   else list(self.layers) + list(self.front_layers))
        for target in targets:
            if target.icons_timer is not None:
                GLib.source_remove(target.icons_timer)
                target.icons_timer = None
            if target.last_icons:
                self.send(target.last_icons, target)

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

        if "front" in data:
            new_front = bool(data.get("front"))
            if new_front != self.front_enabled:
                self.front_enabled = new_front
                self._front_wait_t0 = None
                self._front_missing_logged = False
                self._log("control: front=%s" % new_front)
                if not new_front:
                    self._destroy_front_layers()

        if "monitor_scale" in data:
            new_scales = self._parse_monitor_scales(data.get("monitor_scale"))
            if new_scales != self.monitor_scales:
                self.monitor_scales = new_scales
                changed = False
                for layer in list(self.layers):
                    old_eff = self._layer_zoom(layer)
                    layer.zoom = self._scale_for_index(layer.index)
                    new_eff = self._layer_zoom(layer)
                    if abs(new_eff - old_eff) > 1e-6:
                        changed = True
                        self._apply_layer_zoom(layer)
                        layer.last_icons = None
                        if layer.ready:
                            self._send_icons_state(layer, force=True)
                if changed:
                    self._log("control: monitor scale=%s" % self.monitor_scales)

        html = data.get("html")
        if html:
            p = Path(html)
            if p.is_file() and p.resolve() != self.html_path.resolve():
                self.html_path = p
                self._log("control: switch theme=%s html=%s" % (self.theme_id, p.name))
                for layer in list(self.layers):
                    layer.last_icons = None
                    self._load_uri(layer)
                for layer in list(self.front_layers):
                    layer.last_icons = None
                    self._load_uri(layer)
                self._front_missing_logged = False
                return True

        self._log("control: apply settings theme=%s" % self.theme_id)
        self.send_settings()
        return True

    def send_settings(self, layer=None):
        if not self.params:
            return
        self.send(json.dumps({"t": "settings", "v": self.params},
                             separators=(",", ":")), layer)

    def poll_pause(self):
        layers = list(self.layers)
        if not layers:
            return True
        self._run_bg("pause", lambda: [self._should_pause(l) for l in layers])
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

    def _bg_pause(self, results):
        if isinstance(results, bool):
            results = [results]
        if not isinstance(results, list):
            return
        changed = False
        for layer, should in zip(self.layers, results):
            if not layer.ready:
                continue
            should = bool(should)
            if should != layer.paused:
                layer.paused = should
                changed = True
                if len(self.layers) > 1:
                    self._log("pause[m%d]=%s" % (
                        layer.index, "1" if should else "0"))
                else:
                    self._log("pause=%s" % ("1" if should else "0"))
                self.send(json.dumps({"t": "pause", "v": should},
                                     separators=(",", ":")), layer)
        main_by_index = {l.index: l for l in self.layers}
        for front in list(self.front_layers):
            if not front.ready:
                continue
            main = main_by_index.get(front.index)
            should = bool(main.paused) if main is not None else False
            if should != front.paused:
                front.paused = should
                self.send(json.dumps({"t": "pause", "v": should},
                                     separators=(",", ":")), front)
        if (changed or
                getattr(self.platform, "backend", "") == "wayland"):
            # На Wayland прозрачная кнопка-OVERLAY не должна висеть поверх
            # обычных окон на этом мониторе; проверяем это и при каждом
            # опросе паузы, чтобы кнопка возвращалась после сворачивания окна.
            try:
                self._apply_button_shapes()
            except Exception:
                pass

    def _should_pause(self, layer) -> bool:
        if self.platform is None:
            return False
        try:
            return bool(self.platform.should_pause(layer))
        except Exception:
            return False

    def monitor_rect(self):
        """Прямоугольник первого монитора в физических пикселях."""
        if not self.layers:
            return None
        return self.layers[0].monitor_rect()

    def _check_nemo(self):
        """Следить за живостью процесса иконок выбранного адаптера.

        Если он упадёт при работающем слое, сцена останется, а иконок
        не будет — пользователь увидит обои без ярлыков и не поймёт
        причину. Сообщаем один раз.
        """
        if self.platform is None:
            return True
        proc = self.platform.icon_process()
        if not proc:
            return True
        self._run_bg("nemo", lambda: self._process_alive(proc))
        return True

    @staticmethod
    def _process_alive(name):
        """Есть ли процесс с comm == name (без pgrep, по /proc)."""
        try:
            wanted = str(name).lower()
            for entry in os.listdir("/proc"):
                if not entry.isdigit():
                    continue
                try:
                    with open("/proc/%s/comm" % entry, encoding="utf-8",
                              errors="replace") as f:
                        if f.read().strip().lower() == wanted:
                            return True
                except OSError:
                    pass
            return False
        except Exception:
            return None

    def _bg_nemo(self, alive):
        if alive is None:
            return
        proc = self.platform.icon_process() if self.platform else "иконки"
        if alive == self._nemo_alive:
            if alive:
                self._nemo_misses = 0
            return
        if alive:
            self._nemo_alive = True
            self._nemo_misses = 0
            self._log("%s снова работает" % proc)
            return
        # Не паникуем с первого же опроса: на Wayland wall-on.sh
        # перезапускает Nemo после появления слоя, и он может отсутствовать
        # пару секунд.
        self._nemo_misses += 1
        if self._nemo_misses < 2:
            return
        self._nemo_alive = False
        self._log("ВНИМАНИЕ: %s пропал — иконки не рисуются" % proc)
        self._notify_once()

    def _notify_once(self):
        if self._nemo_notified:
            return
        self._nemo_notified = True
        proc = self.platform.icon_process() if self.platform else "nemo-desktop"
        try:
            subprocess.run(
                ["notify-send", "-a", "Mintland",
                 "Mintland: иконки рабочего стола недоступны",
                 "Процесс %s не запущен. Перезапустите его "
                 "или выключите и включите слой." % proc],
                capture_output=True, timeout=5)
        except Exception:
            pass

    def send(self, json_str: str, layer=None):
        targets = ([layer] if layer is not None
                   else list(self.layers) + list(self.front_layers))
        js = "__mintlandRecv('%s')" % json_str.replace("'", "\\'")
        for target in targets:
            if not getattr(target, "ready", False):
                continue
            try:
                target.view.run_javascript(js)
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
    ap.add_argument("--desktop",
                    choices=("auto", "nemo", "caja", "xfce", "pcmanfm-qt", "gnome", "none"),
                    default="auto", help="адаптер рабочего стола (по умолчанию auto)")
    args = ap.parse_args()

    try:
        _HOST = ThemeHost(Path(args.html), Path(args.control),
                          backend=args.backend, desktop=args.desktop)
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
