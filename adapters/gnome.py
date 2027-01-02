#!/usr/bin/env python3
# adapters/gnome.py — GNOME Wayland через GNOME Shell расширение Mintland.
#
# GNOME/Mutter не поддерживает wlr-layer-shell. Расширение Mintland
# (native/gnome/extension) запускает themehost как Wayland-клиент
# (Meta.WaylandClient), опускает его окно под окно иконок DING и пишет
# в ~/.cache/mintland/gnome-pause.json флаги паузы по мониторам.
#
# Здесь — платформенный адаптер: обычное (не layer-shell) прозрачное окно
# на весь монитор, иконки из gvfs-метаданных DING (metadata::nautilus-icon-position),
# пауза из файла, который пишет расширение.

import json
import os
import time
from pathlib import Path

from .base import DesktopAdapter
from .icons_gnome import GnomeIcons
from .wayland import WaylandPlatform


class GnomeDesktop(DesktopAdapter):
    id = "gnome"
    label = "GNOME (Desktop Icons NG)"
    icon_process = "gnome-shell"
    supports_toggle_icons = False
    supports_button_hole = False
    full_integration = True

    def __init__(self):
        self.icons = GnomeIcons()

    def collect_icons(self):
        try:
            return self.icons.collect()
        except Exception:
            return []

    def restore_icons(self, host):
        return None


class GnomePlatform(WaylandPlatform):
    backend = "wayland"
    supports_front_layer = False

    def __init__(self):
        super().__init__(GnomeDesktop())
        self.compositor = "gnome"
        self.is_cinnamon = False
        self._pause_path = Path(
            os.environ.get("MINTLAND_GNOME_PAUSE") or
            ((Path(os.environ.get("XDG_CACHE_HOME") or
                   (Path.home() / ".cache")) / "mintland") /
             "gnome-pause.json"))
        self._pause_cache = None
        self._pause_mtime = 0.0

    def prepare_window(self, host):
        idx = getattr(host, "index", 0)
        try:
            host.win.set_title("Mintland Desktop %d" % (idx + 1))
        except Exception:
            pass
        host.win.set_accept_focus(False)
        host.win.set_focus_on_map(False)
        # Расширение GNOME Shell получит это окно через Meta.WaylandClient,
        # развернёт на мониторе и опустит под иконки DING.
        try:
            host.win.maximize()
        except Exception:
            pass

    def configure_geometry(self, host, monitor, geom):
        host.scale = max(1, int(monitor.get_scale_factor())) if monitor else 1
        if geom is not None:
            try:
                host.win.set_default_size(geom.width, geom.height)
            except Exception:
                pass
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

    def after_show_post_events(self, host, gdkwin):
        # Сцена кликопрозрачна: клики/ПКМ/перетаскивание уходят к иконкам DING.
        host._set_layer_input()

    def on_layer_ready(self, layer):
        try:
            layer._log("layer-ready compositor=gnome (extension-managed window)")
        except Exception:
            pass

    def apply_desktop_input(self, host):
        return None

    def should_pause(self, host):
        try:
            st = self._pause_path.stat()
            if st.st_mtime != self._pause_mtime:
                self._pause_mtime = st.st_mtime
                data = json.loads(self._pause_path.read_text(encoding="utf-8"))
                self._pause_cache = data
        except Exception:
            self._pause_cache = None
        data = self._pause_cache
        if not isinstance(data, dict):
            return False
        flags = data.get("pause")
        idx = getattr(host, "index", 0)
        if isinstance(flags, list):
            if 0 <= idx < len(flags):
                return bool(flags[idx])
            return False
        if isinstance(flags, dict):
            return bool(flags.get(str(idx), flags.get(idx, False)))
        return False
