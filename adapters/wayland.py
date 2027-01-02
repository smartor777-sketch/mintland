#!/usr/bin/env python3
# adapters/wayland.py — Wayland-адаптер Mintland.
#
# Сцена рисуется через wlr-layer-shell, иконки — Nemo (gvfs-метаданные).
# Cinnamon 6.8+ / Muffin 6.7.5+: сцена в BOTTOM, Nemo перезапускается после
# появления сцены, авто-пауза — org.cinnamon.Muffin.Debug.ListWindows,
# скрытие иконок — org.Cinnamon.Eval.
# Другие wlroots-композиторы (sway, labwc, river, wayfire, Hyprland):
# сцена в BACKGROUND (Nemo в BOTTOM остаётся выше), передний слой — BOTTOM
# после Nemo; авто-пауза — провайдеры из wayland_windows.py; Cinnamon Eval
# не используется. KDE Plasma использует нативный плагин, GNOME не
# поддерживает wlr-layer-shell.

import json
import os
import subprocess
import threading
import time

from .base import DesktopAdapter, Platform, covers_desktop_rect
from .icons_nemo import NemoIcons
from .wayland_windows import (detect_compositor, list_windows,
                              wayland_outputs)


class WaylandNemoDesktop(DesktopAdapter):
    id = "nemo"
    label = "Nemo (Wayland)"
    icon_process = "nemo-desktop"
    supports_toggle_icons = False
    supports_button_hole = False
    full_integration = True

    def __init__(self):
        self.icons = NemoIcons()

    def collect_icons(self):
        try:
            return self.icons.collect()
        except Exception:
            return []

    def restore_icons(self, host):
        return None


class WaylandPlatform(Platform):
    backend = "wayland"

    def __init__(self, desktop=None):
        super().__init__(desktop or WaylandNemoDesktop())
        self.compositor = detect_compositor()
        self.is_cinnamon = self.compositor == "cinnamon"
        self._layer_shell = None
        self._button_overlays = {}
        self._windows_cache = None
        self._windows_cache_ts = 0.0
        self._windows_lock = threading.Lock()
        # Масштаб, в котором XWayland отдаёт координаты корня/свойств
        # (обычно максимальный целочисленный scale среди мониторов).
        self._xwayland_scale = 1

    def prepare_window(self, host):
        """Настроить окно как wlr-layer-shell поверхность (до show_all)."""
        try:
            import layershell
        except Exception as e:
            raise RuntimeError(
                "Wayland: не удалось загрузить layershell.py: %s" % e)
        try:
            ls = layershell.LayerShell()
        except Exception as e:
            raise RuntimeError("Wayland: %s" % e)
        if not ls.is_supported():
            raise RuntimeError(
                "Wayland: композитор не поддерживает wlr-layer-shell "
                "(нужен Muffin 6.7.5+ с Cinnamon 6.8+)")
        monitor = host._gdk_monitor()
        if monitor is None:
            import gi
            gi.require_version("Gdk", "3.0")
            from gi.repository import Gdk
            display = Gdk.Display.get_default()
            if display is not None:
                monitor = display.get_primary_monitor() or display.get_monitor(0)
        is_front = bool(getattr(host, "is_front", False))
        ns = "mintland-front" if is_front else "mintland-wall"
        # На Cinnamon фоновая поверхность BACKGROUND закрыта
        # cinnamon-background-daemon, поэтому сцена в BOTTOM. На остальных
        # wlroots-композиторах сцена в BACKGROUND (под Nemo), а передний
        # слой — в BOTTOM (выше Nemo, но ниже обычных окон).
        if self.is_cinnamon or is_front:
            layer = layershell.LAYER_BOTTOM
        else:
            layer = layershell.LAYER_BACKGROUND
        ls.init_for_window(host.win)
        ls.set_layer(host.win, layer)
        ls.set_namespace(host.win, ns)
        ls.set_keyboard_mode(host.win, layershell.KEYBOARD_NONE)
        ls.set_exclusive_zone(host.win, -1)
        for edge in (layershell.EDGE_LEFT, layershell.EDGE_RIGHT,
                     layershell.EDGE_TOP, layershell.EDGE_BOTTOM):
            ls.set_anchor(host.win, edge, True)
        if monitor is not None:
            ls.set_monitor(host.win, monitor)
        self._layer_shell = ls
        layer_name = "bottom" if layer == layershell.LAYER_BOTTOM else "background"
        host._log("layer=%s namespace=%s monitor=%s compositor=%s" %
                  (layer_name, ns, getattr(host, "index", 0),
                   self.compositor))

    def configure_geometry(self, host, monitor, geom):
        # Размер задаёт композитор по якорям; move() на Wayland не работает.
        host.scale = max(1, int(monitor.get_scale_factor())) if monitor else 1
        try:
            import gi
            gi.require_version("Gdk", "3.0")
            from gi.repository import Gdk
            display = Gdk.Display.get_default()
            if display is not None:
                scales = []
                for i in range(display.get_n_monitors()):
                    gm = display.get_monitor(i)
                    if gm is not None:
                        scales.append(max(1, int(gm.get_scale_factor())))
                if scales:
                    self._xwayland_scale = max(scales)
        except Exception:
            pass
        try:
            host._log("wayland layer %d: scale=%s geom=%s" % (
                getattr(host, "index", 0), host.scale,
                "?" if geom is None else "%dx%d+%d+%d" % (
                    geom.width, geom.height, geom.x, geom.y)))
        except Exception:
            pass

    def after_show_post_events(self, host, gdkwin):
        host._set_layer_input()

    def layer_removed(self, layer):
        if getattr(layer, "is_front", False):
            return
        try:
            self._destroy_button_overlay(getattr(layer, "index", 0))
        except Exception:
            pass

    def on_layer_ready(self, layer):
        """Поднять наши окна, а затем иконки Nemo над ними (Cinnamon).

        На остальных композиторах сцена в BACKGROUND, а Nemo — в BOTTOM,
        поэтому порядок не требует org.Cinnamon.Eval.
        """
        if not self.is_cinnamon:
            try:
                layer._log("layer-ready compositor=%s (generic layer order)" %
                           self.compositor)
            except Exception:
                pass
            return
        pid = os.getpid()
        nemo_pid = self._nemo_pid() or 0
        script = (
            "global.get_window_actors().forEach(function(a){"
            "var w=a.get_meta_window();"
            "if(w.get_window_type() === 1 && w.get_pid && "
            "w.get_pid() === %d){ w.raise(); }"
            "});"
            "if(%d > 0){ global.get_window_actors().forEach(function(a){"
            "var w=a.get_meta_window();"
            "if(w.get_window_type() === 1 && w.get_pid && "
            "w.get_pid() === %d){ w.raise(); }"
            "}); }" % (pid, nemo_pid, nemo_pid))
        try:
            import gi
            from gi.repository import Gio, GLib
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.call_sync(
                "org.Cinnamon", "/org/Cinnamon", "org.Cinnamon", "Eval",
                GLib.Variant("(s)", (script,)),
                GLib.VariantType.new("(bs)"),
                Gio.DBusCallFlags.NONE, 1000, None)
        except Exception:
            pass

    def monitor_rect(self, host):
        m = host._gdk_monitor()
        if m is None:
            return None
        g = m.get_geometry()
        s = host.scale or 1
        return (g.x * s, g.y * s, g.width * s, g.height * s)

    def workarea(self, host):
        """Рабочая область монитора слоя в физ. пикселях окна."""
        mon = host.monitor_rect()
        m = host._gdk_monitor()
        if not mon:
            return None
        mx, my, mw, mh = mon
        s = host.scale or 1
        g = m.get_geometry() if m is not None else None

        def clip(cand):
            if not cand:
                return None
            l, t, w, h = cand
            x1 = max(mx, l)
            y1 = max(my, t)
            x2 = min(mx + mw, l + w)
            y2 = min(my + mh, t + h)
            if x2 <= x1 or y2 <= y1:
                return None
            return (x1, y1, x2 - x1, y2 - y1)

        def score(rect):
            # Меньше площадь — панель/док отняли место; штрафуем выход за монитор.
            if rect is None:
                return None
            x, y, w, h = rect
            outside = (max(0, mx - x) + max(0, x + w - (mx + mw)) +
                       max(0, my - y) + max(0, y + h - (my + mh)))
            return (outside, w * h)

        candidates = []
        # 1. Gdk workarea (на Cinnamon Wayland часто равна всему монитору).
        if m is not None:
            gwa = m.get_workarea()
            if gwa.width > 0 and gwa.height > 0:
                rect = clip((int(round(gwa.x * s)),
                             int(round(gwa.y * s)),
                             int(round(gwa.width * s)),
                             int(round(gwa.height * s))))
                if rect:
                    candidates.append(rect)

        # 2. _GTK_WORKAREAS_D0 из XWayland/Muffin: по монитору на пару.
        #    XWayland хранит их в своём глобальном масштабе (максимальный
        #    целочисленный scale среди мониторов), а слой работает в
        #    логических пикселях монитора × host.scale. Пересчитываем.
        try:
            from . import x11lib
            wss = x11lib.get_workareas()
        except Exception:
            wss = []
        idx = getattr(host, "index", 0)
        if wss and 0 <= idx < len(wss):
            wa = wss[idx]
            xscale = self._xwayland_scale or 1
            factor = float(s) / float(xscale)
            rect = clip((int(round(wa[0] * factor)),
                         int(round(wa[1] * factor)),
                         int(round(wa[2] * factor)),
                         int(round(wa[3] * factor))))
            if rect:
                candidates.append(rect)

        if candidates:
            valid = [r for r in candidates if score(r) is not None]
            if valid:
                # сначала без выхода за монитор, затем минимальная площадь
                # (панель учитывается); full-monitor остаётся запасным.
                best = min(valid, key=lambda r: (
                    0 if score(r)[0] == 0 else 1, score(r)[1]))
                x, y, w, h = best
                return [x - mx, y - my, w, h]

        return [0, 0, mw, mh]

    def _list_windows(self):
        """Список окон: Cinnamon/Muffin или провайдер композитора."""
        if not self.is_cinnamon:
            try:
                return list_windows(self.compositor)
            except Exception:
                return []
        try:
            import gi
            from gi.repository import Gio, GLib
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
                                 capture_output=True, text=True,
                                 timeout=3).stdout
            data = json.loads(out)
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def _windows_snapshot(self, max_age=1.2):
        with self._windows_lock:
            now = time.monotonic()
            if (self._windows_cache is not None and
                    now - self._windows_cache_ts < max_age):
                return self._windows_cache
            wins = self._list_windows()
            self._windows_cache = wins
            self._windows_cache_ts = now
            return wins

    def should_pause(self, host):
        skip_types = {1, 2, 6, 9, 10, 11, 12, 15}
        for win in self._windows_snapshot():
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
            if isinstance(rect, (list, tuple)) and len(rect) >= 4:
                s = host.scale or 1
                phys = [float(v) * s for v in rect[:4]]
                if covers_desktop_rect(phys, host.monitor_rect()):
                    return True
            # Универсальный wlroots-провайдер (zwlr_foreign_toplevel) не
            # отдаёт геометрию, но сообщает maximized/fullscreen и выходы
            # (outputs). Если выходы известны и совпали с монитором слоя —
            # пауза только на мониторе активного окна; иначе — на всех.
            if win.get("fullscreen") or win.get("maximized"):
                names = win.get("outputs") or []
                if names:
                    try:
                        m = host._gdk_monitor()
                        if m is not None:
                            g = m.get_geometry()
                            want = (int(g.x), int(g.y),
                                    int(g.width), int(g.height))
                            for out in wayland_outputs():
                                try:
                                    rect = (int(out.get("x", 0)),
                                            int(out.get("y", 0)),
                                            int(out.get("width", 0)),
                                            int(out.get("height", 0)))
                                except (TypeError, ValueError):
                                    continue
                                if rect == want:
                                    return bool(out.get("name") in names)
                    except Exception:
                        pass
                return True
            return False
        return False

    def layer_input_rects(self, host):
        return []

    # --- Кнопка «показать/скрыть иконки» на Wayland ----------------------
    #
    # Сцена лежит в слое BOTTOM под nemo-desktop, поэтому клики до неё не
    # доходят. Для кнопки создаём отдельную прозрачную layer-shell поверхность
    # в слое OVERLAY ровно по прямоугольнику кнопки: она забирает клик и
    # вызывает то же действие. Иконки Nemo скрываются/показываются через
    # Cinnamon Eval (актор окна Nemo), без остановки Nemo.

    @staticmethod
    def _nemo_pid():
        try:
            for entry in os.listdir("/proc"):
                if not entry.isdigit():
                    continue
                try:
                    with open("/proc/%s/comm" % entry, encoding="utf-8",
                              errors="replace") as f:
                        if f.read().strip() == "nemo-desktop":
                            return int(entry)
                except OSError:
                    pass
        except OSError:
            pass
        return None

    def _set_nemo_visible(self, visible):
        if not self.is_cinnamon:
            return False
        pid = self._nemo_pid()
        if not pid:
            return False
        method = "show" if visible else "hide"
        script = (
            "global.get_window_actors().filter(function(a){"
            "return a.meta_window.get_window_type() === 1 && "
            "a.meta_window.get_pid() === %d;"
            "}).forEach(function(a){a.%s();});" % (pid, method))
        try:
            import gi
            from gi.repository import Gio, GLib
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            res = bus.call_sync(
                "org.Cinnamon", "/org/Cinnamon", "org.Cinnamon", "Eval",
                GLib.Variant("(s)", (script,)),
                GLib.VariantType.new("(bs)"),
                Gio.DBusCallFlags.NONE, 1000, None)
            ok, _ = res.unpack()
            return bool(ok)
        except Exception:
            return False

    def hide_icons(self, host):
        return self._set_nemo_visible(False)

    def restore_icons(self, host):
        return self._set_nemo_visible(True)

    def _destroy_button_overlay(self, index=None):
        if index is None:
            indices = list(self._button_overlays.keys())
        else:
            indices = [index]
        for idx in indices:
            item = self._button_overlays.pop(idx, None)
            if not item:
                continue
            win = item.get("win")
            if win is not None:
                try:
                    win.destroy()
                except Exception:
                    pass

    def apply_desktop_input(self, host):
        # OVERLAY-кнопка с org.Cinnamon.Eval имеет смысл только на Cinnamon;
        # на остальных композиторах не создаём мёртвую кнопку.
        if not self.is_cinnamon:
            self._destroy_button_overlay()
            return
        layers = list(getattr(host, "layers", None) or [host])
        active = set()
        windows = None
        for layer in layers:
            idx = getattr(layer, "index", 0)
            active.add(idx)
            if (getattr(layer, "button_rect", None) is not None
                    and not getattr(layer, "paused", False)):
                if windows is None:
                    windows = self._windows_snapshot()
                self._update_button_overlay(layer, idx, windows)
            else:
                self._destroy_button_overlay(idx)
        for idx in list(self._button_overlays.keys()):
            if idx not in active:
                self._destroy_button_overlay(idx)

    @staticmethod
    def _rect_overlaps(a, b, pad=0):
        return (a[0] < b[0] + b[2] + pad and a[0] + a[2] + pad > b[0] and
                a[1] < b[1] + b[3] + pad and a[1] + a[3] + pad > b[1])

    def _overlay_covered(self, layer, rect_global, windows):
        """Перекрывает ли кнопку обычное окно на этом мониторе."""
        skip_types = {1, 2, 6, 9, 10, 11, 12, 15}
        for win in windows or []:
            if win.get("hidden") or win.get("mapped") is False:
                continue
            try:
                wtype = int(win.get("window-type", 0))
            except (TypeError, ValueError):
                wtype = 0
            if wtype in skip_types:
                continue
            fr = win.get("frame-rect")
            if not isinstance(fr, (list, tuple)) or len(fr) < 4:
                continue
            if self._rect_overlaps(rect_global, fr[:4]):
                return True
        return False

    def _update_button_overlay(self, layer, index=None, windows=None):
        if index is None:
            index = getattr(layer, "index", 0)
        if windows is None:
            windows = self._windows_snapshot()
        if (getattr(layer, "button_rect", None) is None or
                getattr(layer, "paused", False) or self._layer_shell is None):
            self._destroy_button_overlay(index)
            return
        try:
            l, t, r, b = [int(v) for v in layer.button_rect]
            s = getattr(layer, "scale", 1) or 1
            lx = max(0, int(round(l / s)))
            ty = max(0, int(round(t / s)))
            w = max(1, int(round((r - l) / s)))
            h = max(1, int(round((b - t) / s)))
            rect = (lx, ty, w, h)
            # Глобальный логический прямоугольник кнопки на мониторе.
            monitor = None
            get_mon = getattr(layer, "_gdk_monitor", None)
            if get_mon is not None:
                monitor = get_mon()
            if monitor is not None:
                gm = monitor.get_geometry()
                rect_global = (gm.x + lx, gm.y + ty, w, h)
            else:
                rect_global = rect
            if self._overlay_covered(layer, rect_global, windows):
                self._destroy_button_overlay(index)
                return
            existing = self._button_overlays.get(index)
            if (existing is not None and existing.get("rect") == rect
                    and existing.get("layer") is layer):
                return
            self._destroy_button_overlay(index)

            import gi
            gi.require_version("Gtk", "3.0")
            gi.require_version("Gdk", "3.0")
            from gi.repository import Gtk, Gdk
            import layershell

            win = Gtk.Window()
            win.set_decorated(False)
            win.set_accept_focus(False)
            win.set_focus_on_map(False)
            win.set_app_paintable(True)
            screen = Gdk.Screen.get_default()
            rgba = screen.get_rgba_visual() if screen else None
            if rgba is not None:
                win.set_visual(rgba)
            win.set_default_size(w, h)
            win.set_size_request(w, h)

            css = Gtk.CssProvider()
            try:
                css.load_from_data(b"window { background-color: rgba(0,0,0,0); }")
                win.get_style_context().add_provider(
                    css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            except Exception:
                pass

            ls = self._layer_shell
            ls.init_for_window(win)
            ls.set_layer(win, layershell.LAYER_OVERLAY)
            ls.set_namespace(win, "mintland-button")
            ls.set_keyboard_mode(win, layershell.KEYBOARD_NONE)
            ls.set_exclusive_zone(win, -1)
            ls.set_anchor(win, layershell.EDGE_TOP, True)
            ls.set_anchor(win, layershell.EDGE_LEFT, True)
            ls.set_anchor(win, layershell.EDGE_RIGHT, False)
            ls.set_anchor(win, layershell.EDGE_BOTTOM, False)
            ls.set_margin(win, layershell.EDGE_LEFT, lx)
            ls.set_margin(win, layershell.EDGE_TOP, ty)
            if monitor is not None:
                ls.set_monitor(win, monitor)

            def on_draw(_widget, cr):
                try:
                    import cairo
                    cr.save()
                    cr.set_operator(cairo.OPERATOR_SOURCE)
                    cr.set_source_rgba(0, 0, 0, 0)
                    cr.paint()
                    cr.restore()
                except Exception:
                    pass
                return True

            def on_press(_widget, event):
                try:
                    if event.button == 1:
                        toggle = getattr(layer, "_toggle_icons", None)
                        if toggle is not None:
                            toggle()
                        else:
                            layer._toggle_icons()
                        return True
                except Exception:
                    pass
                return False

            win.connect("draw", on_draw)
            win.connect("button-press-event", on_press)
            win.show_all()
            gdkwin = win.get_window()
            if gdkwin is not None:
                try:
                    gdkwin.set_cursor(Gdk.Cursor.new_from_name(
                        Gdk.Display.get_default(), "pointer"))
                except Exception:
                    pass
            self._button_overlays[index] = {
                "win": win, "rect": rect, "css": css, "layer": layer,
            }
            try:
                layer._log("button overlay[%d]: %s" % (index, rect))
            except Exception:
                pass
        except Exception as e:
            try:
                layer._log("button-overlay[%d]: %s" % (index, e))
            except Exception:
                pass

    def cleanup(self):
        self._destroy_button_overlay()
        super().cleanup()

    def log_summary(self):
        return "backend=wayland desktop=%s (%s) mode=%s" % (
            self.desktop_id, self.desktop.label, self.mode)
