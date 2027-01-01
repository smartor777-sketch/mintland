#!/usr/bin/env python3
# layershell.py — минимальная обёртка над libgtk-layer-shell через ctypes.
#
# Нужна, чтобы не требовать пакет gir1.2-gtklayershell-0.1: сама библиотека
# (libgtk-layer-shell.so.0) уже стоит в системе, потому что от неё зависит
# nemo-desktop на Wayland. В версии 0.10 функции переименованы из
# gtk_layer_shell_* в gtk_layer_*, поэтому поддерживаем оба префикса.

import ctypes
import ctypes.util


# Значения enum из gtk-layer-shell (публичный API, не менялись при
# переименовании функций).
LAYER_BACKGROUND = 0
LAYER_BOTTOM = 1
LAYER_TOP = 2
LAYER_OVERLAY = 3

EDGE_LEFT = 0
EDGE_RIGHT = 1
EDGE_TOP = 2
EDGE_BOTTOM = 3

KEYBOARD_NONE = 0
KEYBOARD_EXCLUSIVE = 1
KEYBOARD_ON_DEMAND = 2


class LayerShellError(RuntimeError):
    pass


class LayerShell:
    def __init__(self):
        name = ctypes.util.find_library("gtk-layer-shell")
        if not name:
            name = "libgtk-layer-shell.so.0"
        try:
            self.lib = ctypes.CDLL(name)
        except OSError as e:
            raise LayerShellError("не найдена libgtk-layer-shell: %s" % e)

        # 0.10+: gtk_layer_*; более старые сборки: gtk_layer_shell_*.
        prefix = "gtk_layer" if hasattr(self.lib, "gtk_layer_init_for_window") \
            else "gtk_layer_shell"
        self._prefix = prefix

        got = self._sym("is_supported")
        got.restype = ctypes.c_int
        got.argtypes = []

        self._sym("init_for_window").argtypes = [ctypes.c_void_p]

        self._sym("set_layer").argtypes = [ctypes.c_void_p, ctypes.c_int]

        self._sym("set_namespace").argtypes = [ctypes.c_void_p, ctypes.c_char_p]

        self._sym("set_exclusive_zone").argtypes = [ctypes.c_void_p, ctypes.c_int]

        self._sym("set_keyboard_mode").argtypes = [ctypes.c_void_p, ctypes.c_int]

        self._sym("set_anchor").argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int]

        self._sym("set_margin").argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int]

        self._sym("set_monitor").argtypes = [ctypes.c_void_p, ctypes.c_void_p]

    def _sym(self, name):
        full = "%s_%s" % (self._prefix, name)
        try:
            return getattr(self.lib, full)
        except AttributeError:
            raise LayerShellError("в libgtk-layer-shell нет символа %s" % full)

    def is_supported(self):
        return bool(self._sym("is_supported")())

    @staticmethod
    def _ptr(obj):
        # PyGObject отдаёт адрес GObject через hash(); это тот же указатель,
        # который нужен C-функциям gtk_layer_*.
        return ctypes.c_void_p(hash(obj))

    def init_for_window(self, window):
        self._sym("init_for_window")(self._ptr(window))

    def set_layer(self, window, layer):
        self._sym("set_layer")(self._ptr(window), int(layer))

    def set_namespace(self, window, namespace):
        self._sym("set_namespace")(self._ptr(window),
                                   str(namespace).encode("utf-8"))

    def set_exclusive_zone(self, window, zone):
        self._sym("set_exclusive_zone")(self._ptr(window), int(zone))

    def set_keyboard_mode(self, window, mode):
        self._sym("set_keyboard_mode")(self._ptr(window), int(mode))

    def set_anchor(self, window, edge, anchored):
        self._sym("set_anchor")(self._ptr(window), int(edge),
                                1 if anchored else 0)

    def set_margin(self, window, edge, margin):
        self._sym("set_margin")(self._ptr(window), int(edge), int(margin))

    def set_monitor(self, window, monitor):
        self._sym("set_monitor")(self._ptr(window), self._ptr(monitor))
