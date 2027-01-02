#!/usr/bin/env python3
# adapters/wayland_windows.py — окна для авто-паузы на Wayland.
#
# Единый формат окна (как у Cinnamon/Muffin ListWindows):
#   focused, hidden, mapped, override-redirect, window-type,
#   frame-rect: [x, y, w, h] в логических пикселях,
#   + необязательные maximized/fullscreen и outputs (имена выходов).
#
# Провайдеры:
#   - Cinnamon/Muffin — D-Bus ListWindows / cinnamon-list-windows (в wayland.py);
#   - Sway — `swaymsg -t get_tree -r` (геометрия и фокус);
#   - Hyprland — `hyprctl -j clients` + `hyprctl -j activewindow` (геометрия);
#   - прочие wlroots (labwc, river, wayfire, ...) — helper
#     `mintland-wlr-toplevel` через zwlr_foreign_toplevel_management_v1
#     (состояния activated/maximized/fullscreen/minimized, без геометрии).

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

_FOREIGN_UNSUPPORTED = False
_FOREIGN_CACHE = {"ts": 0.0, "windows": [], "outputs": []}


def detect_compositor(env=None):
    """Определить композитор/рабочий стол Wayland по окружению."""
    env = os.environ if env is None else env
    # XDG_CURRENT_DESKTOP — основной источник; DESKTOP_SESSION/XDG_SESSION_DESKTOP
    # берём только если он пуст (иначе вложенный композитор в чужой сессии
    # унаследует имя внешнего рабочего стола).
    current = (env.get("XDG_CURRENT_DESKTOP") or "").strip()
    if current:
        names = current.lower()
    else:
        names = " ".join([
            (env.get("XDG_SESSION_DESKTOP") or ""),
            (env.get("DESKTOP_SESSION") or ""),
        ]).lower()
    if "cinnamon" in names or "x-cinnamon" in names:
        return "cinnamon"
    if "hyprland" in names or env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if "sway" in names or env.get("SWAYSOCK"):
        return "sway"
    if "labwc" in names:
        return "labwc"
    if "wayfire" in names or env.get("WAYFIRE_SOCKET"):
        return "wayfire"
    if "river" in names:
        return "river"
    if "kde" in names or "plasma" in names:
        return "kwin"
    if "gnome" in names or "ubuntu" in names:
        return "gnome"
    return "unknown"


def is_wlroots_compositor(comp):
    return comp in ("sway", "hyprland", "labwc", "wayfire", "river")


def _run_json(cmd, timeout=2.0, env=None):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=timeout, env=env).stdout
        return json.loads(out)
    except Exception:
        return None


def _sway_rect(rect):
    if not isinstance(rect, dict):
        return None
    try:
        return [int(rect["x"]), int(rect["y"]),
                int(rect["width"]), int(rect["height"])]
    except Exception:
        return None


def _sway_windows(env=None):
    """Окна Sway из дерева IPC. Координаты rect — в логическом layout."""
    data = _run_json(["swaymsg", "-t", "get_tree"], timeout=2.5, env=env)
    if not isinstance(data, dict):
        return []
    result = []

    def walk(node, hidden_in_scratch=False):
        if not isinstance(node, dict):
            return
        name = node.get("name")
        ntype = node.get("type")
        in_scratch = hidden_in_scratch or (ntype == "workspace" and
                                           name == "__i3_scratch")
        is_window = (ntype == "con" and
                     (node.get("app_id") is not None or
                      node.get("shell") in ("xdg_shell", "xwayland")))
        if is_window:
            rect = _sway_rect(node.get("rect"))
            wtype = (node.get("window_type") or "normal")
            skip = wtype not in ("normal", None, "")
            result.append({
                "focused": bool(node.get("focused")),
                "hidden": (bool(in_scratch) or
                           node.get("visible") is False),
                "mapped": True,
                "override-redirect": False,
                "window-type": 15 if skip else 0,
                "frame-rect": rect,
                "fullscreen": int(node.get("fullscreen_mode") or 0) != 0,
                "maximized": False,
                "app_id": node.get("app_id") or "",
                "title": name or "",
            })
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, in_scratch)

    walk(data)
    return result


def _hyprland_windows(env=None):
    clients = _run_json(["hyprctl", "-j", "clients"], timeout=2.5, env=env)
    active = _run_json(["hyprctl", "-j", "activewindow"],
                       timeout=2.5, env=env)
    if not isinstance(clients, list):
        return []
    active_addr = None
    if isinstance(active, dict):
        active_addr = active.get("address")
    result = []
    for c in clients:
        if not isinstance(c, dict):
            continue
        at = c.get("at") or [0, 0]
        size = c.get("size") or [0, 0]
        try:
            rect = [int(at[0]), int(at[1]), int(size[0]), int(size[1])]
        except Exception:
            rect = None
        cls = (c.get("class") or c.get("initialClass") or "")
        title = c.get("title") or ""
        fs = int(c.get("fullscreen") or 0)
        # Служебные/скрытые окна Hyprland пропускаем как типы-исключения.
        skip = cls in ("hyprland-layer-shell",)
        addr = c.get("address")
        result.append({
            "focused": bool(addr and active_addr == addr),
            "hidden": bool(c.get("hidden", False) or
                           c.get("mapped") is False),
            "mapped": c.get("mapped", True) is not False,
            "override-redirect": False,
            "window-type": 15 if skip else 0,
            "frame-rect": rect,
            "fullscreen": fs != 0,
            "maximized": False,
            "app_id": cls,
            "title": title,
        })
    return result


def _wlr_toplevel_binary():
    candidates = []
    envbin = os.environ.get("MINTLAND_WLR_TOPLEVEL")
    if envbin:
        candidates.append(Path(envbin))
    here = Path(__file__).resolve().parent.parent
    candidates.append(here / "bin" / "mintland-wlr-toplevel")
    candidates.append(Path("/usr/lib/mintland/bin/mintland-wlr-toplevel"))
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return shutil.which("mintland-wlr-toplevel")


def _foreign_state(env=None):
    """Окна и выходы wlroots-композитора через mintland-wlr-toplevel.

    Один вызов helper'а даёт и zwlr_foreign_toplevel (окна), и wl_output
    (имена/логическая геометрия выходов) для привязки паузы к монитору.
    Результат кешируется на 0.8 с, чтобы не запускать helper на каждый
    вызов should_pause/проверку кнопок.
    """
    global _FOREIGN_UNSUPPORTED
    empty = {"windows": [], "outputs": []}
    if _FOREIGN_UNSUPPORTED:
        return empty
    now = time.monotonic()
    if _FOREIGN_CACHE["windows"] or _FOREIGN_CACHE["outputs"]:
        if now - _FOREIGN_CACHE["ts"] < 0.8:
            return _FOREIGN_CACHE
    helper = _wlr_toplevel_binary()
    if not helper:
        _FOREIGN_UNSUPPORTED = True
        return empty
    try:
        proc = subprocess.run([helper], capture_output=True, text=True,
                              timeout=2.0, env=env)
    except Exception:
        return empty
    if proc.returncode == 3:
        _FOREIGN_UNSUPPORTED = True
        return empty
    if proc.returncode != 0:
        return empty
    try:
        data = json.loads(proc.stdout)
    except Exception:
        return empty
    windows = []
    outputs = []
    if isinstance(data, dict):
        windows = data.get("windows")
        outputs = data.get("outputs")
        if not isinstance(windows, list):
            windows = []
        if not isinstance(outputs, list):
            outputs = []
    elif isinstance(data, list):
        windows = data
    _FOREIGN_CACHE.update({"ts": now, "windows": windows,
                           "outputs": outputs})
    return _FOREIGN_CACHE


def wayland_outputs(env=None):
    """Выходы wlroots-композитора: [{name,x,y,width,height}] (лог. px)."""
    state = _foreign_state(env)
    return [o for o in state.get("outputs", []) if isinstance(o, dict)]


def _foreign_toplevel_windows(env=None):
    """Универсальный wlroots-провайдер через zwlr_foreign_toplevel."""
    state = _foreign_state(env)
    result = []
    for item in state.get("windows", []):
        if not isinstance(item, dict):
            continue
        states = set(item.get("states") or [])
        result.append({
            "focused": "activated" in states,
            "hidden": "minimized" in states,
            "mapped": "minimized" not in states,
            "override-redirect": False,
            "window-type": 0,
            "frame-rect": None,
            "fullscreen": "fullscreen" in states,
            "maximized": "maximized" in states,
            "outputs": list(item.get("outputs") or []),
            "app_id": item.get("app_id") or "",
            "title": item.get("title") or "",
        })
    return result


def list_windows(compositor, env=None):
    """Вернуть окна для авто-паузы (пустой список, если провайдера нет)."""
    env = os.environ if env is None else env
    if compositor == "sway":
        return _sway_windows(env)
    if compositor == "hyprland":
        return _hyprland_windows(env)
    if compositor in ("labwc", "wayfire", "river", "unknown", "kwin"):
        return _foreign_toplevel_windows(env)
    return []


def reset_cache():
    """Сбросить кэш неподдерживаемого протокола (для тестов)."""
    global _FOREIGN_UNSUPPORTED
    _FOREIGN_UNSUPPORTED = False
    _FOREIGN_CACHE.update({"ts": 0.0, "windows": [], "outputs": []})
_FOREIGN_CACHE = {"ts": 0.0, "windows": [], "outputs": []}
