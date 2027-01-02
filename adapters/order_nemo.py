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

    def find_xids(self, refresh=False):
        """Все окна рабочего стола этого менеджера иконок.

        На расширенном X11-столе Nemo создаёт отдельное окно иконок на
        каждый монитор (иногда с разными размерами), поэтому одной
        находки недостаточно: скрывать, remap и вырезать input-дырки
        нужно во всех таких окнах.
        """
        if not refresh and self._xid_cache:
            return list(self._xid_cache)
        xids = []
        try:
            wanted = {t.lower() for t in self.class_tokens}
            with X11Connection() as c:
                for win in c.client_list():
                    classes = {x.lower() for x in c.wm_class(win)}
                    if not (classes & wanted):
                        continue
                    geom = c.geometry(win)
                    if not geom:
                        continue
                    # отбрасываем служебные 1x1 окна Nemo
                    if geom[2] <= 1 or geom[3] <= 1:
                        continue
                    xids.append(win)
        except Exception:
            xids = []
        # Не затираем кэш пустым результатом: скрытые окна Cinnamon
        # убирает из _NET_CLIENT_LIST, а restore_icons() должен помнить
        # их xid, чтобы вернуть иконки на место.
        if xids:
            self._xid_cache = xids
        return list(xids)

    def find_xid(self, refresh=False):
        xids = self.find_xids(refresh=refresh)
        return xids[0] if xids else None

    def restack(self, host):
        """Коротко скрыть и показать окна иконок, чтобы WM положил их выше."""
        xids = self.find_xids(refresh=True)
        if not xids:
            return False
        try:
            with X11Connection() as c:
                for xid in xids:
                    c.unmap_window(xid)
                time.sleep(0.35)
                for xid in xids:
                    c.map_window(xid)
            return True
        except Exception:
            return False

    def apply_input_holes(self, host):
        """Input-область каждого окна иконок: всё окно, кроме кнопок слоёв."""
        layers = list(getattr(host, "layers", None) or [])
        if not layers:
            layers = [host]
        xids = self.find_xids(refresh=True)
        if not xids:
            # Окна могут быть временно скрыты (unmap) — используем их
            # последние известные xid, чтобы input-форма оставалась верной.
            xids = list(self._xid_cache or [])
        if not xids:
            return
        try:
            with X11Connection() as c:
                root_holes = []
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
                    root_holes.append((hx + int(l), hy + int(t),
                                       hx + int(r), hy + int(b)))
                for xid in xids:
                    geom = c.geometry(xid)
                    if not geom:
                        continue
                    nx, ny, nw, nh = geom
                    holes = []
                    for x1, y1, x2, y2 in root_holes:
                        # координаты «дырки» относительно этого окна иконок;
                        # чужие мониторы отсекутся complement_rects_many
                        holes.append((x1 - nx, y1 - ny, x2 - nx, y2 - ny))
                    rects = complement_rects_many(nw, nh, holes)
                    c.shape_input_rects(xid, rects)
        except Exception as e:
            host._log("nemo-shape: %s" % e)

    def apply_input_hole(self, host):
        return self.apply_input_holes(host)

    def hide_icons(self, host):
        xids = self.find_xids(refresh=True)
        if not xids:
            return False
        try:
            with X11Connection() as c:
                for xid in xids:
                    c.unmap_window(xid)
            return True
        except Exception as e:
            host._log("hide-icons: %s" % e)
            return False

    def restore_icons(self, host):
        # Скрытые окна Cinnamon убирает из _NET_CLIENT_LIST, поэтому
        # сначала используем кэш xid'ов от hide_icons(); если кэша нет —
        # ищем окна заново.
        xids = self.find_xids(refresh=False)
        if not xids:
            return False
        try:
            with X11Connection() as c:
                for xid in xids:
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
