#!/usr/bin/env python3
# adapters/x11.py — платформенный адаптер X11.
#
# Поверхность: обычное окно с _NET_WM_WINDOW_TYPE_DESKTOP (без привязки к
# Muffin). EWMH-запросы (активное окно, workarea, состояния) идут через
# adapters/x11lib.py (ctypes libX11), без xprop/xwininfo/wmctrl.

import subprocess
import threading
import time

from .base import Platform, covers_desktop_rect
from . import x11lib


class X11Platform(Platform):
    backend = "x11"

    def __init__(self, desktop=None):
        super().__init__(desktop)
        self._active_cache = None
        self._active_cache_ts = 0.0
        self._active_lock = threading.Lock()

    def _active_info(self, max_age=1.2):
        with self._active_lock:
            now = time.monotonic()
            if (self._active_cache is not None and
                    now - self._active_cache_ts < max_age):
                return self._active_cache
            info = x11lib.get_active_window_info()
            self._active_cache = info
            self._active_cache_ts = now
            return info

    def prepare_window(self, host):
        if not getattr(self.desktop, "supported", True):
            reason = getattr(self.desktop, "unsupported_reason", "") or (
                "адаптер рабочего стола %s не поддерживается" % self.desktop_id)
            raise RuntimeError(reason)
        if self.desktop_id in ("xfce", "caja"):
            if not x11lib.root_property_present(
                    x11lib.DESKTOP_CAPABILITY_PROPERTY):
                raise RuntimeError(
                    "Для %s нужен патченный менеджер рабочего стола с "
                    "прозрачным фоном (см. native/xfce или native/mate) "
                    "либо запустите Nemo в роли менеджера иконок." %
                    self.desktop_id)
        # Тип DESKTOP кладёт окно в слой рабочего стола. На X11 это
        # стандартный EWMH-тип; конкретный WM сам решает порядок внутри слоя.
        # keep_below НЕ ставим: в Muffin _NET_WM_STATE_BELOW поднимает окно
        # выше иконок Nemo (см. docs/OCCLUSION.md), а в общем случае
        # DESKTOP-типа достаточно.
        import gi
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk
        host.win.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
        host.win.set_skip_taskbar_hint(True)
        host.win.set_skip_pager_hint(True)

    @staticmethod
    def _xrandr_monitors():
        """Список мониторов RandR: [(x, y, w, h), ...]."""
        result = []
        try:
            out = subprocess.run(
                ["xrandr", "--listmonitors"], capture_output=True,
                text=True, timeout=5).stdout
            for line in out.splitlines()[1:]:
                for tok in line.split():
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
                    result.append((ox, oy, w, h))
                    break
        except Exception:
            pass
        return result

    def configure_geometry(self, host, monitor, geom):
        if geom is not None:
            host.win.set_default_size(geom.width, geom.height)
            host.win.move(geom.x, geom.y)
        host.scale = self._detect_scale(
            monitor, geom.width if geom else 0,
            getattr(host, "index", 0))

    @staticmethod
    def _detect_scale(monitor, logical_w, index=0):
        try:
            monitors = X11Platform._xrandr_monitors()
            if 0 <= index < len(monitors):
                phys_w = monitors[index][2]
                if logical_w > 0:
                    return max(1, round(phys_w / logical_w))
            # fallback: первый помеченный «*» монитор
            out = subprocess.run(
                ["xrandr", "--listmonitors"], capture_output=True,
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
        if monitor is not None:
            try:
                sf = int(monitor.get_scale_factor())
                if sf > 1:
                    return sf
            except Exception:
                pass
        return 1

    def after_show_pre_events(self, host, gdkwin):
        if gdkwin is not None:
            try:
                gdkwin.lower()
            except Exception:
                pass

    def after_show_post_events(self, host, gdkwin):
        if gdkwin is not None:
            try:
                host.xid = gdkwin.get_xid()
                host._log("xid=0x%x" % host.xid)
            except Exception as e:
                host._log("xid err: %s" % e)
                host.xid = None
        host._set_layer_input()
        if getattr(host, "is_front", False):
            try:
                win = host.win.get_window() if getattr(host, "win", None) else None
                if win is not None:
                    win.raise_()
            except Exception:
                pass
        # Патченные xfdesktop/Caja становятся прозрачными, пока свойство
        # _MINTLAND_LAYER установлено на корневом окне.
        x11lib.set_layer_property(True)

    def cleanup(self):
        x11lib.set_layer_property(False)

    def monitor_rect(self, host):
        """Прямоугольник монитора этого слоя в физических пикселях."""
        monitors = self._xrandr_monitors()
        idx = getattr(host, "index", 0)
        if 0 <= idx < len(monitors):
            return monitors[idx]
        # Fallback: Gdk-монитор (логические пиксели * масштаб).
        m = host._gdk_monitor()
        if m is not None:
            g = m.get_geometry()
            s = host.scale or 1
            return (g.x * s, g.y * s, g.width * s, g.height * s)
        return None

    def workarea(self, host):
        """Рабочая область монитора в координатах окна (физ. пиксели)."""
        mon = host.monitor_rect()
        if not mon:
            return None
        mx, my, mw, mh = mon
        # На X11 GDK получает рабочую область монитора из _GTK_WORKAREAS_D*
        # (учитывает панели на каждом мониторе). Это надёжнее одиночного
        # _NET_WORKAREA, который на мультимониторе может описывать только
        # один экран.
        m = host._gdk_monitor()
        if m is not None:
            try:
                gwa = m.get_workarea()
                if gwa.width > 0 and gwa.height > 0:
                    s = host.scale or 1
                    l = int(round(gwa.x * s))
                    t = int(round(gwa.y * s))
                    w = int(round(gwa.width * s))
                    h = int(round(gwa.height * s))
                    x1 = max(mx, l)
                    y1 = max(my, t)
                    x2 = min(mx + mw, l + w)
                    y2 = min(my + mh, t + h)
                    if x2 > x1 and y2 > y1:
                        return [x1 - mx, y1 - my, x2 - x1, y2 - y1]
            except Exception:
                pass
        l, t, w, h = mx, my, mw, mh
        wa = x11lib.get_workarea()
        if wa is None:
            # Резерв, если EWMH-свойство недоступно: старый способ через xprop.
            try:
                out = subprocess.run(
                    ["xprop", "-root", "_NET_WORKAREA"],
                    capture_output=True, text=True, timeout=3).stdout
                if "=" in out:
                    vals = [int(v.strip()) for v in
                            out.split("=", 1)[1].split(",") if v.strip()]
                    if len(vals) >= 4 and vals[2] > 0 and vals[3] > 0:
                        wa = (vals[0], vals[1], vals[2], vals[3])
            except Exception:
                pass
        if wa is not None:
            l, t, w, h = wa
        x1 = max(mx, l)
        y1 = max(my, t)
        x2 = min(mx + mw, l + w)
        y2 = min(my + mh, t + h)
        if x2 <= x1 or y2 <= y1:
            return [0, 0, mw, mh]
        return [x1 - mx, y1 - my, x2 - x1, y2 - y1]

    def should_pause(self, host):
        info = self._active_info()
        if not info:
            return False
        win = info.get("window")
        is_own = getattr(host, "is_own_window", None)
        if win and is_own is not None and is_own(win):
            return False
        if info.get("ignored") or info.get("hidden"):
            return False
        rect = info.get("rect")
        mon = host.monitor_rect()
        if not rect or not mon:
            return False
        if info.get("maximized") or info.get("fullscreen"):
            # На мультимониторе развёрнутое окно должно ставить на паузу
            # только свой монитор (панель может отнимать часть высоты).
            return covers_desktop_rect(rect, mon, threshold=80.0)
        return covers_desktop_rect(rect, mon)

    def layer_input_rects(self, host):
        # Кнопка темы имеет смысл только если адаптер умеет вырезать её
        # из input-региона окна иконок (Nemo/Caja).
        if self.desktop.supports_toggle_icons and host.button_rect:
            return [tuple(host.button_rect)]
        return []

    def on_ready(self, host):
        self.desktop.restack(host)

    def apply_desktop_input(self, host):
        if self.desktop.supports_button_hole:
            holes_fn = getattr(self.desktop, "apply_input_holes", None)
            if holes_fn is not None:
                holes_fn(host)
            else:
                self.desktop.apply_input_hole(host)

    def log_summary(self):
        return "backend=x11 desktop=%s (%s) mode=%s" % (
            self.desktop_id, self.desktop.label, self.mode)
