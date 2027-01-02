#!/usr/bin/env python3
# adapters/x11lib.py — минимальный доступ к X11/EWMH через ctypes.
#
# Заменяет xprop/xwininfo/wmctrl для платформенного слоя: активное окно,
# типы/состояния, геометрия, _NET_WORKAREA, список клиентов, WM_CLASS,
# XShape (input-регион). Каждая операция открывает своё соединение с X
# (вызовы идут из фоновых потоков themehost, общий Display не потокобезопасен).

import ctypes
import ctypes.util
import time


# Константы X11 (X.h / Xatom.h).
XA_ATOM = 4
XA_CARDINAL = 6
XA_STRING = 31
XA_WINDOW = 33
ANY_PROPERTY_TYPE = 0
SUCCESS = 0

# Shape (X11/extensions/shape.h).
SHAPE_INPUT = 2
SHAPE_SET = 0
SHAPE_UNSORTED = 0


class X11Unavailable(RuntimeError):
    pass


class _XRectangle(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]


_LIBS = None


def _load_libs():
    global _LIBS
    if _LIBS is not None:
        return _LIBS
    name = ctypes.util.find_library("X11") or "libX11.so.6"
    try:
        x11 = ctypes.CDLL(name)
    except OSError as e:
        raise X11Unavailable("libX11 не найдена: %s" % e)

    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XCloseDisplay.restype = ctypes.c_int
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x11.XDefaultRootWindow.restype = ctypes.c_ulong
    x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x11.XInternAtom.restype = ctypes.c_ulong
    x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x11.XGetWindowProperty.restype = ctypes.c_int
    x11.XGetWindowProperty.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
        ctypes.c_long, ctypes.c_long, ctypes.c_int, ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_void_p)]
    x11.XFree.restype = ctypes.c_int
    x11.XFree.argtypes = [ctypes.c_void_p]
    x11.XGetGeometry.restype = ctypes.c_int
    x11.XGetGeometry.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_uint),
        ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint),
        ctypes.POINTER(ctypes.c_uint)]
    x11.XTranslateCoordinates.restype = ctypes.c_int
    x11.XTranslateCoordinates.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
        ctypes.c_int, ctypes.c_int,
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong)]
    x11.XSync.restype = ctypes.c_int
    x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x11.XChangeProperty.restype = ctypes.c_int
    x11.XChangeProperty.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
        ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    x11.XDeleteProperty.restype = ctypes.c_int
    x11.XDeleteProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                    ctypes.c_ulong]
    x11.XUnmapWindow.restype = ctypes.c_int
    x11.XUnmapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XMapWindow.restype = ctypes.c_int
    x11.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]

    xext = None
    name_ext = ctypes.util.find_library("Xext") or "libXext.so.6"
    try:
        xext = ctypes.CDLL(name_ext)
        xext.XShapeCombineRectangles.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
            ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(_XRectangle), ctypes.c_int,
            ctypes.c_int, ctypes.c_int]
        xext.XShapeCombineRectangles.restype = None
    except OSError:
        xext = None

    _LIBS = (x11, xext)
    return _LIBS


def complement_rects(w, h, hole):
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


def complement_rects_many(w, h, holes):
    """Прямоугольники окна w×h без нескольких «дырок» (l, t, r, b)."""
    clipped = []
    for hole in holes or ():
        x1 = max(0, min(w, int(hole[0])))
        y1 = max(0, min(h, int(hole[1])))
        x2 = max(0, min(w, int(hole[2])))
        y2 = max(0, min(h, int(hole[3])))
        if x1 < x2 and y1 < y2:
            clipped.append((x1, y1, x2, y2))
    if not clipped:
        return [(0, 0, w, h)]
    if len(clipped) == 1:
        return complement_rects(w, h, clipped[0])
    xs = {0, w}
    ys = {0, h}
    for x1, y1, x2, y2 in clipped:
        xs.update((x1, x2))
        ys.update((y1, y2))
    xs = sorted(xs)
    ys = sorted(ys)
    rects = []
    for yi in range(len(ys) - 1):
        y1, y2 = ys[yi], ys[yi + 1]
        if y2 <= y1:
            continue
        cy = (y1 + y2) / 2.0
        for xi in range(len(xs) - 1):
            x1, x2 = xs[xi], xs[xi + 1]
            if x2 <= x1:
                continue
            cx = (x1 + x2) / 2.0
            if any(hx1 < cx < hx2 and hy1 < cy < hy2
                   for hx1, hy1, hx2, hy2 in clipped):
                continue
            rects.append((x1, y1, x2 - x1, y2 - y1))
    return rects


class X11Connection:
    """Одно соединение с X-сервером; контекстный менеджер."""

    def __init__(self):
        self.x11, self.xext = _load_libs()
        display = None
        try:
            import os
            display = os.environ.get("DISPLAY")
        except Exception:
            pass
        self.dpy = self.x11.XOpenDisplay(display.encode() if display else None)
        if not self.dpy:
            raise X11Unavailable("не удалось открыть X11 display")
        self.root = self.x11.XDefaultRootWindow(self.dpy)
        self._atoms = {}

    def close(self):
        if getattr(self, "dpy", None):
            try:
                self.x11.XCloseDisplay(self.dpy)
            except Exception:
                pass
            self.dpy = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def atom(self, name):
        atom = self._atoms.get(name)
        if atom is None:
            atom = self.x11.XInternAtom(self.dpy, name.encode("ascii"), 0)
            self._atoms[name] = atom
        return atom

    def _prop(self, window, name, req_type=ANY_PROPERTY_TYPE, max_items=4096):
        """Прочитать свойство; вернуть (format, value) или (None, None)."""
        atom = self.atom(name)
        actual_type = ctypes.c_ulong()
        actual_format = ctypes.c_int()
        nitems = ctypes.c_ulong()
        bytes_after = ctypes.c_ulong()
        prop = ctypes.c_void_p()
        status = self.x11.XGetWindowProperty(
            self.dpy, window, atom, 0, max_items, 0, req_type,
            ctypes.byref(actual_type), ctypes.byref(actual_format),
            ctypes.byref(nitems), ctypes.byref(bytes_after),
            ctypes.byref(prop))
        if status != SUCCESS:
            return None, None
        try:
            if not prop.value or nitems.value == 0:
                return actual_format.value, None
            fmt = actual_format.value
            count = int(nitems.value)
            if fmt == 32:
                arr = ctypes.cast(prop, ctypes.POINTER(ctypes.c_ulong))
                return 32, [int(arr[i]) for i in range(count)]
            if fmt == 16:
                arr = ctypes.cast(prop, ctypes.POINTER(ctypes.c_ushort))
                return 16, [int(arr[i]) for i in range(count)]
            data = ctypes.string_at(prop, count)
            return 8, data
        finally:
            if prop.value:
                self.x11.XFree(prop)

    # --- EWMH / свойства окон -------------------------------------------
    def active_window(self):
        _fmt, values = self._prop(self.root, "_NET_ACTIVE_WINDOW", XA_WINDOW)
        if not values:
            return 0
        return int(values[0])

    def client_list(self):
        for name in ("_NET_CLIENT_LIST_STACKING", "_NET_CLIENT_LIST"):
            _fmt, values = self._prop(self.root, name, XA_WINDOW)
            if values:
                return [int(v) for v in values]
        return []

    def wm_class(self, window):
        _fmt, data = self._prop(window, "WM_CLASS", XA_STRING, max_items=256)
        if not data:
            return []
        try:
            if isinstance(data, bytes):
                parts = data.split(b"\0")
                return [p.decode("utf-8", "replace") for p in parts if p]
        except Exception:
            pass
        return []

    def window_types(self, window):
        _fmt, values = self._prop(window, "_NET_WM_WINDOW_TYPE", XA_ATOM)
        return set(int(v) for v in (values or []))

    def window_states(self, window):
        _fmt, values = self._prop(window, "_NET_WM_STATE", XA_ATOM)
        return set(int(v) for v in (values or []))

    def geometry(self, window):
        """(abs_x, abs_y, width, height) клиентского окна в корневых координатах."""
        root_ret = ctypes.c_ulong()
        x, y = ctypes.c_int(), ctypes.c_int()
        w, h = ctypes.c_uint(), ctypes.c_uint()
        bw, depth = ctypes.c_uint(), ctypes.c_uint()
        if not self.x11.XGetGeometry(
                self.dpy, window, ctypes.byref(root_ret),
                ctypes.byref(x), ctypes.byref(y),
                ctypes.byref(w), ctypes.byref(h),
                ctypes.byref(bw), ctypes.byref(depth)):
            return None
        if w.value <= 0 or h.value <= 0:
            return None
        ax, ay = ctypes.c_int(), ctypes.c_int()
        child = ctypes.c_ulong()
        if self.x11.XTranslateCoordinates(
                self.dpy, window, self.root, 0, 0,
                ctypes.byref(ax), ctypes.byref(ay), ctypes.byref(child)):
            abs_x, abs_y = int(ax.value), int(ay.value)
        else:
            abs_x, abs_y = int(x.value), int(y.value)
        # XGetGeometry иногда возвращает координаты относительно родителя;
        # XTranslateCoordinates надёжнее для reparent-окон WM.
        return (abs_x, abs_y, int(w.value), int(h.value))

    def workarea(self):
        _fmt, values = self._prop(self.root, "_NET_WORKAREA", XA_CARDINAL)
        if values and len(values) >= 4 and values[2] > 0 and values[3] > 0:
            return (int(values[0]), int(values[1]),
                    int(values[2]), int(values[3]))
        return None

    def workareas(self):
        """Рабочие области всех мониторов: список (x, y, w, h).

        GDK пишет их в _GTK_WORKAREAS_D0 (по 4 CARDINAL на монитор);
        fallback — одиночная _NET_WORKAREA.
        """
        _fmt, values = self._prop(self.root, "_GTK_WORKAREAS_D0",
                                  XA_CARDINAL)
        result = []
        if values:
            for i in range(0, len(values) - 3, 4):
                x, y, w, h = [int(v) for v in values[i:i + 4]]
                if w > 0 and h > 0:
                    result.append((x, y, w, h))
        if result:
            return result
        wa = self.workarea()
        return [wa] if wa else []

    def set_root_property(self, name, value=b"1"):
        """Записать строковое свойство на корневое окно."""
        atom = self.atom(name)
        # XA_STRING = 31, format 8, PropModeReplace = 0
        self.x11.XChangeProperty(
            self.dpy, self.root, atom, XA_STRING, 8, 0,
            value, len(value))
        self.x11.XSync(self.dpy, 0)

    def delete_root_property(self, name):
        atom = self.atom(name)
        self.x11.XDeleteProperty(self.dpy, self.root, atom)
        self.x11.XSync(self.dpy, 0)

    def find_window_by_class(self, class_tokens):
        """Найти окно, у которого WM_CLASS содержит любой из токенов."""
        wanted = {t.lower() for t in class_tokens}
        for win in self.client_list():
            classes = {c.lower() for c in self.wm_class(win)}
            if classes & wanted:
                return win
        return None

    def window_info(self, window):
        """Нормализованное описание окна для авто-паузы."""
        types = self.window_types(window)
        states = self.window_states(window)
        skip_type_names = (
            "_NET_WM_WINDOW_TYPE_DESKTOP",
            "_NET_WM_WINDOW_TYPE_DOCK",
            "_NET_WM_WINDOW_TYPE_MENU",
            "_NET_WM_WINDOW_TYPE_DROPDOWN_MENU",
            "_NET_WM_WINDOW_TYPE_POPUP_MENU",
            "_NET_WM_WINDOW_TYPE_TOOLTIP",
            "_NET_WM_WINDOW_TYPE_NOTIFICATION",
            "_NET_WM_WINDOW_TYPE_COMBO",
            "_NET_WM_WINDOW_TYPE_DND",
        )
        skip_atoms = {self.atom(n) for n in skip_type_names}
        ignored = bool(types & skip_atoms)
        hidden = self.atom("_NET_WM_STATE_HIDDEN") in states
        max_h = self.atom("_NET_WM_STATE_MAXIMIZED_HORZ") in states
        max_v = self.atom("_NET_WM_STATE_MAXIMIZED_VERT") in states
        fullscreen = self.atom("_NET_WM_STATE_FULLSCREEN") in states
        rect = self.geometry(window)
        return {
            "window": int(window),
            "ignored": ignored,
            "hidden": hidden,
            "maximized": bool(max_h and max_v),
            "fullscreen": fullscreen,
            "rect": rect,
        }

    # --- действия с окнами ------------------------------------------------
    def unmap_window(self, window):
        self.x11.XUnmapWindow(self.dpy, window)
        self.x11.XSync(self.dpy, 0)

    def map_window(self, window):
        self.x11.XMapWindow(self.dpy, window)
        self.x11.XSync(self.dpy, 0)

    def remap_window(self, window, delay=0.35):
        self.unmap_window(window)
        time.sleep(delay)
        self.map_window(window)

    def shape_input_rects(self, window, rects):
        """Заменить Input-область окна списком (x, y, w, h)."""
        if self.xext is None:
            return False
        arr = (_XRectangle * max(1, len(rects)))(
            *[_XRectangle(int(x), int(y), int(w), int(h))
              for x, y, w, h in rects])
        self.xext.XShapeCombineRectangles(
            self.dpy, window, SHAPE_INPUT, 0, 0,
            arr if rects else None, len(rects), SHAPE_SET, SHAPE_UNSORTED)
        self.x11.XSync(self.dpy, 0)
        return True


# --- Функции-обёртки для вызовов из адаптеров/тестов ----------------------

def get_active_window_info():
    """Информация об активном окне или None."""
    try:
        with X11Connection() as c:
            win = c.active_window()
            if not win:
                return None
            return c.window_info(win)
    except Exception:
        return None


def get_workarea():
    try:
        with X11Connection() as c:
            return c.workarea()
    except Exception:
        return None


def get_workareas():
    try:
        with X11Connection() as c:
            return c.workareas()
    except Exception:
        return []


def find_window_by_class(class_tokens):
    try:
        with X11Connection() as c:
            return c.find_window_by_class(class_tokens)
    except Exception:
        return None


def window_present_by_class(class_tokens):
    return bool(find_window_by_class(class_tokens))


LAYER_ROOT_PROPERTY = "_MINTLAND_LAYER"


DESKTOP_CAPABILITY_PROPERTY = "_MINTLAND_DESKTOP_TRANSPARENT"


def root_property_present(name):
    try:
        with X11Connection() as c:
            _fmt, data = c._prop(c.root, name)
            return bool(data)
    except Exception:
        return False


def set_layer_property(active=True):
    """Сообщить патченным xfdesktop/Caja, что слой Mintland активен."""
    try:
        with X11Connection() as c:
            if active:
                c.set_root_property(LAYER_ROOT_PROPERTY, b"1")
            else:
                c.delete_root_property(LAYER_ROOT_PROPERTY)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    # Небольшая диагностика для скриптов: код 0, если окно с классом найдено.
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--present":
        sys.exit(0 if window_present_by_class(sys.argv[2:]) else 1)
    print(get_active_window_info())
    print(get_workarea())
