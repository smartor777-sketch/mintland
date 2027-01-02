#!/usr/bin/env python3
# adapters/__init__.py — выбор и создание платформенных адаптеров Mintland.

import os

from .selection import (detect_backend_env, detect_desktop,
                        running_process_names)
from .base import Platform, DesktopAdapter, GenericDesktop

__all__ = ["detect_backend", "detect_desktop", "detect_backend_env",
           "make_platform", "Platform", "DesktopAdapter", "GenericDesktop"]


def detect_backend(requested="auto"):
    """Определить платформенный бэкенд: x11 или wayland.

    Смотрим на реальный GDK display, а не только на переменные окружения:
    под Wayland GTK может выбрать X11 (XWayland), если Wayland недоступен.
    """
    if requested in ("x11", "wayland"):
        return requested
    try:
        import gi
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        kind = type(display).__name__ if display is not None else ""
        if "Wayland" in kind:
            return "wayland"
        if not kind and detect_backend_env() == "wayland":
            return "wayland"
    except Exception:
        if detect_backend_env() == "wayland":
            return "wayland"
    return "x11"


def make_platform(backend, requested_desktop="auto"):
    """Создать Platform для backend с выбранным адаптером рабочего стола."""
    if backend == "wayland":
        from .wayland_windows import detect_compositor
        if detect_compositor() == "gnome":
            from .gnome import GnomePlatform
            return GnomePlatform()
        from .wayland import WaylandPlatform
        return WaylandPlatform()
    if backend != "x11":
        raise ValueError("неизвестный backend: %s" % backend)

    if (requested_desktop or "auto") == "auto":
        requested_desktop = os.environ.get("MINTLAND_DESKTOP", "auto")
    desktop_id = detect_desktop("x11", requested_desktop)
    if desktop_id == "nemo":
        from .order_nemo import make_nemo_desktop
        from .x11 import X11Platform
        return X11Platform(make_nemo_desktop())
    if desktop_id == "caja":
        from .order_nemo import make_caja_desktop
        from .x11 import X11Platform
        return X11Platform(make_caja_desktop())
    if desktop_id == "xfce":
        from .order_nemo import make_xfce_desktop
        from .x11 import X11Platform
        return X11Platform(make_xfce_desktop())
    from .order_generic import make_generic_desktop
    from .x11 import X11Platform
    return X11Platform(make_generic_desktop(desktop_id))
