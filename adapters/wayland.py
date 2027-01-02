#!/usr/bin/env python3
# adapters/wayland.py — Wayland-адаптер Mintland (Cinnamon 6.8+ / Muffin 6.7.5+).
#
# Пока поддерживает только связку Cinnamon + Nemo: сцена в слое BOTTOM
# через wlr-layer-shell, nemo-desktop перезапускается после появления сцены,
# авто-пауза — через org.cinnamon.Muffin.Debug.ListWindows.
# Универсальные Wayland-адаптеры (wlroots/KDE/GNOME) — отдельный этап 5.

import json
import os
import subprocess

from .base import DesktopAdapter, Platform, covers_desktop_rect
from .icons_nemo import NemoIcons


class WaylandNemoDesktop(DesktopAdapter):
    id = "nemo"
    label = "Nemo (Cinnamon/Wayland)"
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
        self._layer_shell = None
        self._button_overlay = None
        self._button_overlay_rect = None
        self._button_css = None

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
        import gi
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        ls.init_for_window(host.win)
        ls.set_layer(host.win, layershell.LAYER_BOTTOM)
        ls.set_namespace(host.win, "mintland-wall")
        ls.set_keyboard_mode(host.win, layershell.KEYBOARD_NONE)
        ls.set_exclusive_zone(host.win, -1)
        for edge in (layershell.EDGE_LEFT, layershell.EDGE_RIGHT,
                     layershell.EDGE_TOP, layershell.EDGE_BOTTOM):
            ls.set_anchor(host.win, edge, True)
        if monitor is not None:
            ls.set_monitor(host.win, monitor)
        self._layer_shell = ls
        host._log("layer=bottom namespace=mintland-wall")

    def configure_geometry(self, host, monitor, geom):
        # Размер задаёт композитор по якорям; move() на Wayland не работает.
        host.scale = max(1, int(monitor.get_scale_factor())) if monitor else 1

    def after_show_post_events(self, host, gdkwin):
        host._set_layer_input()

    def monitor_rect(self, host):
        m = host._gdk_monitor()
        if m is None:
            return None
        g = m.get_geometry()
        s = host.scale or 1
        return (g.x * s, g.y * s, g.width * s, g.height * s)

    def workarea(self, host):
        mon = host.monitor_rect()
        if not mon:
            return None
        mx, my, mw, mh = mon
        l, t, w, h = mx, my, mw, mh
        m = host._gdk_monitor()
        if m is not None:
            wa = m.get_workarea()
            s = host.scale or 1
            if wa.width > 0 and wa.height > 0:
                l, t, w, h = wa.x * s, wa.y * s, wa.width * s, wa.height * s
        # На Cinnamon Gdk workarea часто равна всему экрану (панель не
        # вычитается), а _NET_WORKAREA от Muffin — уже без панели.
        # Берём её, только если размеры похожи на физические пиксели монитора
        # (XWayland при другом масштабе может вернуть логические).
        from . import x11lib
        wa = x11lib.get_workarea()
        if wa is not None:
            ww, wh = wa[2], wa[3]
            if (ww > 0 and wh > 0
                    and ww >= mw * 0.8 and ww <= mw * 1.05
                    and wh >= mh * 0.5 and wh <= mh * 1.05):
                l, t, w, h = wa
        x1 = max(mx, l)
        y1 = max(my, t)
        x2 = min(mx + mw, l + w)
        y2 = min(my + mh, t + h)
        if x2 <= x1 or y2 <= y1:
            return [0, 0, mw, mh]
        return [x1 - mx, y1 - my, x2 - x1, y2 - y1]

    @staticmethod
    def _list_windows():
        """Список окон Cinnamon/Muffin: D-Bus, при ошибке — CLI."""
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

    def should_pause(self, host):
        skip_types = {1, 2, 6, 9, 10, 11, 12, 15}
        for win in self._list_windows():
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
            s = host.scale or 1
            phys = [float(v) * s for v in rect[:4]]
            return covers_desktop_rect(phys, host.monitor_rect())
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

    @classmethod
    def _set_nemo_visible(cls, visible):
        pid = cls._nemo_pid()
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

    def _destroy_button_overlay(self):
        if self._button_overlay is not None:
            try:
                self._button_overlay.destroy()
            except Exception:
                pass
            self._button_overlay = None
            self._button_overlay_rect = None

    def apply_desktop_input(self, host):
        layers = list(getattr(host, "layers", None) or [])
        if layers:
            self._update_button_overlay(layers[0])
        else:
            self._update_button_overlay(host)

    def _update_button_overlay(self, host):
        if host.button_rect is None or self._layer_shell is None:
            self._destroy_button_overlay()
            return
        try:
            l, t, r, b = [int(v) for v in host.button_rect]
            s = host.scale or 1
            lx = max(0, int(round(l / s)))
            ty = max(0, int(round(t / s)))
            w = max(1, int(round((r - l) / s)))
            h = max(1, int(round((b - t) / s)))
            rect = (lx, ty, w, h)
            if (self._button_overlay is not None
                    and self._button_overlay_rect == rect):
                return
            self._destroy_button_overlay()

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
            monitor = host._gdk_monitor()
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
                        host._toggle_icons()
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
            self._button_overlay = win
            self._button_overlay_rect = rect
            self._button_css = css
            host._log("button overlay: %s" % (rect,))
        except Exception as e:
            host._log("button-overlay: %s" % e)

    def cleanup(self):
        self._destroy_button_overlay()
        super().cleanup()

    def log_summary(self):
        return "backend=wayland desktop=%s (%s) mode=%s" % (
            self.desktop_id, self.desktop.label, self.mode)
