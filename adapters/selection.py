#!/usr/bin/env python3
# adapters/selection.py — определение backend/desktop без GTK.
#
# Используется и адаптерами, и shell-скриптами (как CLI):
#   python3 adapters/selection.py x11   -> nemo|caja|xfce|pcmanfm-qt|none
#
# Принцип: определяем возможности/процессы, а не только имя WM.
# Явный выбор пользователя (--desktop / MINTLAND_DESKTOP) имеет приоритет.

import os
import sys


VALID_BACKENDS = ("x11", "wayland")
VALID_DESKTOPS = ("nemo", "caja", "xfce", "pcmanfm-qt", "gnome", "none")


def detect_backend_env(env=None):
    """X11/Wayland по переменным окружения (без GDK)."""
    env = os.environ if env is None else env
    session_type = (env.get("XDG_SESSION_TYPE") or "").strip().lower()
    if session_type in ("x11", "wayland"):
        return session_type
    if env.get("WAYLAND_DISPLAY"):
        return "wayland"
    if env.get("DISPLAY"):
        return "x11"
    return None


def running_process_names():
    """Множество имён процессов из /proc (comm), без внешних утилит."""
    names = set()
    try:
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                with open("/proc/%s/comm" % entry, encoding="utf-8",
                          errors="replace") as f:
                    names.add(f.read().strip().lower())
            except OSError:
                pass
    except OSError:
        pass
    return names


def _desktop_from_env(env):
    """Подсказка по XDG_CURRENT_DESKTOP (если процесс ещё не виден)."""
    de = (env.get("XDG_CURRENT_DESKTOP") or "").lower()
    session = (env.get("XDG_SESSION_DESKTOP") or "").lower()
    value = de + ":" + session
    if "cinnamon" in value:
        return "nemo"
    if "xfce" in value:
        return "xfce"
    if "mate" in value:
        return "caja"
    if "lxqt" in value:
        return "pcmanfm-qt"
    return None


def detect_desktop(backend, requested="auto", env=None, processes=None):
    """Выбрать адаптер рабочего стола для X11 или Wayland."""
    requested = (requested or "auto").strip().lower()
    if requested in VALID_DESKTOPS:
        return requested
    env = os.environ if env is None else env
    if processes is None:
        processes = running_process_names()
    if backend == "wayland":
        # Cinnamon и wlroots-композиторы (sway, labwc, river, wayfire,
        # Hyprland) работают через Nemo + wlr-layer-shell.
        # GNOME — через GNOME Shell расширение Mintland (Meta.WaylandClient).
        # KDE Plasma использует нативный плагин обоев, но с Nemo тоже
        # может работать как generic-путь.
        desktop = ((env.get("XDG_CURRENT_DESKTOP") or "") + ":" +
                   (env.get("XDG_SESSION_DESKTOP") or "") + ":" +
                   (env.get("DESKTOP_SESSION") or "")).lower()
        if "gnome" in desktop or "ubuntu" in desktop:
            return "gnome"
        if "kde" in desktop or "plasma" in desktop:
            if "nemo-desktop" in processes:
                return "nemo"
            return "none"
        if "nemo-desktop" in processes:
            return "nemo"
        if "cinnamon" in desktop:
            return "nemo"
        wlroots_tokens = ("sway", "labwc", "river", "wayfire", "hyprland")
        if any(tok in desktop for tok in wlroots_tokens):
            return "nemo"
        if env.get("SWAYSOCK") or env.get("HYPRLAND_INSTANCE_SIGNATURE") \
                or env.get("WAYFIRE_SOCKET"):
            return "nemo"
        return "none"
    if backend != "x11":
        return "none"
    # 1. По реально запущенному менеджеру иконок.
    if "nemo-desktop" in processes:
        return "nemo"
    if "caja" in processes:
        return "caja"
    if "xfdesktop" in processes:
        return "xfce"
    if "pcmanfm-qt" in processes:
        return "pcmanfm-qt"
    # 2. По окружению рабочего стола (процесс мог ещё не стартовать).
    guess = _desktop_from_env(env)
    if guess:
        return guess
    # 3. Универсальный режим: обои без интеграции иконок.
    return "none"


if __name__ == "__main__":
    backend = sys.argv[1] if len(sys.argv) > 1 else detect_backend_env()
    requested = os.environ.get("MINTLAND_DESKTOP", "auto")
    print(detect_desktop(backend, requested))
