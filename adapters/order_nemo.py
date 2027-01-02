#!/usr/bin/env python3
# adapters/order_nemo.py — окно рабочего стола Nemo/Caja на X11.
#
# Nemo (и родственная Caja) рисует иконки в отдельном окне типа DESKTOP.
# На X11 нужны:
#   * remap окна после появления сцены, чтобы иконки оказались выше;
#   * «дырка» в input-регионе окна иконок под кнопку темы;
#   * unmap/map для кнопки «показать/скрыть иконки».
# Всё это вынесено из themehost.py в адаптер.

import time

from .base import DesktopAdapter
from .x11lib import X11Connection, complement_rects_many


class X11WindowDesktop(DesktopAdapter):
    def __init__(self, desktop_id, label, icons, icon_process, class_tokens):
        self.id = desktop_id
        self.label = label
        self.icons = icons
        self.icon_process = icon_process
        self.class_tokens = tuple(class_tokens)
        self.supports_toggle_icons = True
        self.supports_button_hole = True
        self.full_integration = True
        self._xid_cache = None

    def collect_icons(self):
        try:
            return self.icons.collect()
        except Exception:
            return []

    def find_xid(self, refresh=False):
        if not refresh and self._xid_cache:
            return self._xid_cache
        xid = None
        try:
            with X11Connection() as c:
                xid = c.find_window_by_class(self.class_tokens)
        except Exception:
            xid = None
        self._xid_cache = xid
        return xid

    def restack(self, host):
        """Коротко скрыть и показать окно иконок, чтобы Muffin положил его выше."""
        xid = self.find_xid(refresh=True)
        if not xid:
            return False
        try:
            with X11Connection() as c:
                c.remap_window(xid, delay=0.35)
            return True
        except Exception:
            return False

    def apply_input_holes(self, host):
        """Input-область окна иконок: всё окно, кроме кнопок всех слоёв."""
        layers = list(getattr(host, "layers", None) or [])
        if not layers:
            layers = [host]
        xid = self.find_xid()
        if not xid:
            return
        try:
            with X11Connection() as c:
                geom = c.geometry(xid)
                if not geom:
                    return
                nx, ny, nw, nh = geom
                holes = []
                for layer in layers:
                    if not getattr(layer, "button_rect", None):
                        continue
                    layer_xid = getattr(layer, "xid", None)
                    if not layer_xid:
                        continue
                    hgeom = c.geometry(layer_xid)
                    if not hgeom:
                        continue
                    hx, hy = hgeom[0], hgeom[1]
                    l, t, r, b = layer.button_rect
                    # координаты «дырки» относительно окна иконок
                    holes.append((hx + int(l) - nx, hy + int(t) - ny,
                                  hx + int(r) - nx, hy + int(b) - ny))
                rects = complement_rects_many(nw, nh, holes)
                c.shape_input_rects(xid, rects)
        except Exception as e:
            host._log("nemo-shape: %s" % e)

    def apply_input_hole(self, host):
        return self.apply_input_holes(host)

    def hide_icons(self, host):
        xid = self.find_xid()
        if not xid:
            return False
        try:
            with X11Connection() as c:
                c.unmap_window(xid)
            return True
        except Exception as e:
            host._log("hide-icons: %s" % e)
            return False

    def restore_icons(self, host):
        xid = self.find_xid()
        if not xid:
            return False
        try:
            with X11Connection() as c:
                c.map_window(xid)
            return True
        except Exception as e:
            host._log("restore-icons: %s" % e)
            return False


def make_nemo_desktop():
    from .icons_nemo import NemoIcons
    return X11WindowDesktop(
        "nemo", "Nemo (Cinnamon/X11)", NemoIcons(),
        "nemo-desktop", ("nemo-desktop",))


def make_caja_desktop():
    from .icons_caja import CajaIcons
    return X11WindowDesktop(
        "caja", "Caja (MATE/X11, патченный прозрачный фон)", CajaIcons(),
        "caja", ("desktop_window",))


def make_xfce_desktop():
    from .icons_xfce import XfceIcons
    return X11WindowDesktop(
        "xfce", "XFCE/xfdesktop (X11, патченный прозрачный фон)", XfceIcons(),
        "xfdesktop", ("xfdesktop",))
