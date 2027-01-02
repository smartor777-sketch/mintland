#!/usr/bin/env python3
# adapters/gio_desktop.py — общий провайдер иконок для Nemo и Caja.
#
# Оба файловых менеджера хранят позиции иконок в gvfs-метаданных
# (metadata::<prefix>-icon-position) и в конфиге desktop-metadata;
# различаются префиксом и путём к конфигу.

import configparser
import os
import re
import subprocess
import time
from pathlib import Path


def xdg_desktop_dir(env=None):
    """Каталог рабочего стола из XDG_DESKTOP_DIR (с разумными fallback)."""
    env = os.environ if env is None else env
    home = Path(env.get("HOME") or str(Path.home()))
    cfg_home = Path(env.get("XDG_CONFIG_HOME") or (home / ".config"))
    cfg = cfg_home / "user-dirs.dirs"
    try:
        for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("XDG_DESKTOP_DIR="):
                continue
            raw = line.split("=", 1)[1].strip().strip('"')
            raw = raw.replace("$HOME", str(home)).replace("${HOME}", str(home))
            if raw:
                return Path(raw)
    except OSError:
        pass
    for name in ("Desktop", "Рабочий стол"):
        candidate = home / name
        if candidate.is_dir():
            return candidate
    return home / "Desktop"


_MOUNTED_CACHE = (0.0, set())


def _mounted_volume_names():
    """Имена томов, которые сейчас реально смонтированы (нижний регистр)."""
    global _MOUNTED_CACHE
    now = time.monotonic()
    if _MOUNTED_CACHE[0] and now - _MOUNTED_CACHE[0] < 10.0:
        return set(_MOUNTED_CACHE[1])
    names = set()
    try:
        out = subprocess.run(["gio", "mount", "-l"], capture_output=True,
                             text=True, timeout=10).stdout
    except Exception:
        out = ""
    for line in out.splitlines():
        if line.startswith("Mount(") or line.strip().startswith("Volume("):
            if ":" in line:
                tail = line.split(":", 1)[1]
                if "->" in tail:
                    names.add(tail.split("->")[0].strip().lower())
    for base in (Path("/media") / os.environ.get("USER", ""),
                 Path("/run/media") / os.environ.get("USER", "")):
        try:
            for p in base.iterdir():
                names.add(p.name.lower())
        except OSError:
            pass
    _MOUNTED_CACHE = (now, set(names))
    return names


def volume_is_present(section, mounted):
    """Есть ли том из раздела [Том …] среди смонтированных."""
    low = section.lower()
    if "volume" not in low:
        return True
    display = section.split(".volume")[0].strip("[]")
    tokens = re.sub(r"^(?:том|volume)\s+", "", display, flags=re.I).strip().lower()
    if not tokens:
        return False
    for name in mounted:
        if tokens in name or name in tokens:
            return True
    return False


def _x11_monitor_rects():
    """Мониторы X11 [(x, y, w, h), ...] из xrandr (fallback без хоста)."""
    try:
        out = subprocess.run(
            ["xrandr", "--listmonitors"], capture_output=True, text=True,
            timeout=5).stdout
    except Exception:
        return []
    rects = []
    for line in out.splitlines()[1:]:
        for tok in line.split():
            if tok.count("/") < 2 or tok.count("+") < 2:
                continue
            parts = tok.split("+")
            segs = parts[0].split("/")
            try:
                w = int(segs[0])
                h = int(segs[1].split("x")[1])
                ox, oy = int(parts[1]), int(parts[2])
            except (IndexError, ValueError):
                continue
            rects.append((ox, oy, w, h))
            break
    return rects


def gio_positions(paths, attr="metadata::nemo-icon-position"):
    """{path: (x, y)} из gio info; файлы без позиции отсутствуют."""
    result = {}
    for path, x, y, _mon in gio_icon_metadata(paths, attr=attr):
        result[path] = (x, y)
    return result


def _gio_icon_metadata_cli(paths, attr, monitor_attr):
    if not paths:
        return []
    cmd = ["gio", "info", "-a", attr + "," + monitor_attr] + [
        str(p) for p in paths]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=10).stdout
    except Exception:
        return []
    result = []
    cur = None
    cur_pos = None
    cur_mon = 0
    attr_re = re.escape(attr) + r":\s*(-?\d+)\s*,\s*(-?\d+)"
    mon_re = re.escape(monitor_attr) + r":\s*(\d+)\s*$"

    def flush():
        if cur is not None and cur_pos is not None:
            result.append((cur, cur_pos[0], cur_pos[1], cur_mon))

    for line in out.splitlines():
        m_uri = re.match(r"^(?:uri|URI):\s*file://(.+)$", line)
        if m_uri:
            flush()
            from urllib.parse import unquote
            cur = Path("/" + unquote(m_uri.group(1)))
            cur_pos = None
            cur_mon = 0
            continue
        if cur is None:
            continue
        m_pos = re.search(attr_re, line)
        if m_pos:
            cur_pos = (int(m_pos.group(1)), int(m_pos.group(2)))
            continue
        m_mon = re.search(mon_re, line)
        if m_mon:
            cur_mon = int(m_mon.group(1))
    flush()
    return result


def gio_icon_metadata(paths, attr="metadata::nemo-icon-position",
                      monitor_attr="metadata::monitor"):
    """[(path, x, y, monitor)] из gvfs-метаданных.

    Использует Gio.File.query_info() напрямую (без запуска процесса
    gio info на каждый опрос); CLI оставлен как fallback.
    """
    if not paths:
        return []
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
    except Exception:
        return _gio_icon_metadata_cli(paths, attr, monitor_attr)
    attrs = attr + "," + monitor_attr
    attr_re = re.compile(r"\s*(-?\d+)\s*,\s*(-?\d+)")
    result = []
    for path in paths:
        try:
            info = Gio.File.new_for_path(str(path)).query_info(
                attrs, Gio.FileQueryInfoFlags.NONE, None)
        except Exception:
            continue
        pos = info.get_attribute_as_string(attr) or ""
        m = attr_re.match(pos)
        if not m:
            continue
        mon_raw = info.get_attribute_as_string(monitor_attr) or "0"
        try:
            mon = int(str(mon_raw).strip())
        except (TypeError, ValueError):
            mon = 0
        result.append((Path(str(path)), int(m.group(1)), int(m.group(2)), mon))
    return result

def grid_size_from_metadata(meta_path, default=(82, 75)):
    try:
        text = Path(meta_path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return default
    m = re.search(r"desktop-grid-adjust=(\d+);(\d+)", text)
    if not m:
        return default
    return int(m.group(1)), int(m.group(2))


def virtual_icons_from_metadata(meta_path, prefix="nemo", mounted=None):
    """[{name, x, y}] виртуальных иконок (Корзина, Компьютер, тома)."""
    result = []
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cp.read(str(meta_path), encoding="utf-8")
    except Exception:
        return result
    if mounted is None:
        mounted = _mounted_volume_names()
    pos_key = "%s-icon-position" % prefix
    for section in cp.sections():
        if section.startswith("desktop-"):
            continue
        pos = cp.get(section, pos_key, fallback=None)
        if not pos:
            continue
        if not volume_is_present(section, mounted):
            continue
        m = re.match(r"\s*(\d+)\s*,\s*(\d+)", pos)
        if not m:
            continue
        name = section.split(".volume")[0].strip("[]")
        mon = cp.get(section, "monitor", fallback="")
        if not mon:
            mon = cp.get(section, "%s-monitor" % prefix, fallback="0")
        try:
            monitor = int(str(mon).strip())
        except (TypeError, ValueError):
            monitor = 0
        result.append({"name": name,
                       "x": int(m.group(1)), "y": int(m.group(2)),
                       "monitor": monitor})
    return result


class GioDesktopIcons:
    """Провайдер иконок Nemo/Caja: gio-позиции + виртуальные иконки."""

    def __init__(self, id="nemo", prefix="nemo", metadata_path=None,
                 desktop_dir_path=None, default_grid=(82, 75), env=None):
        self.id = id
        self.prefix = prefix
        self.env = env
        self.metadata_path = Path(
            metadata_path or
            (Path(os.environ.get("XDG_CONFIG_HOME") or
                  (Path.home() / ".config")) / prefix / "desktop-metadata"))
        self.desktop_dir = Path(
            desktop_dir_path or xdg_desktop_dir(env))
        self.default_grid = default_grid
        # Геометрия мониторов в логических пикселях (индекс → (x,y,w,h)).
        # Хост заполняет её из Gdk перед первым опросом иконок; без хоста
        # используем xrandr. Позиции Nemo/Caja хранятся относительно своего
        # монитора, поэтому для слоя нужен глобальный сдвиг.
        self.monitor_rects = None

    def set_monitor_rects(self, rects):
        self.monitor_rects = [tuple(r[:4]) for r in (rects or [])]

    def _monitors(self):
        if self.monitor_rects:
            return self.monitor_rects
        return _x11_monitor_rects()

    def _grid_size(self):
        return grid_size_from_metadata(self.metadata_path, self.default_grid)

    def collect(self):
        grid_w, grid_h = self._grid_size()
        monitors = self._monitors()

        def offset(monitor):
            try:
                idx = int(monitor)
            except (TypeError, ValueError):
                idx = 0
            if not monitors:
                return 0, 0
            if 0 <= idx < len(monitors):
                return monitors[idx][0], monitors[idx][1]
            # Иконка осталась на отключённом мониторе. Nemo с
            # show-orphaned-desktop-icons=false её не рисует; не показываем
            # и призрачный прямоугольник на первом мониторе.
            return None

        rects = []
        files = []
        try:
            if self.desktop_dir.is_dir():
                files = [p for p in self.desktop_dir.iterdir()
                         if not p.name.startswith(".")]
        except OSError:
            files = []
        attr = "metadata::%s-icon-position" % self.prefix
        for path, x, y, mon in sorted(
                gio_icon_metadata(files, attr=attr), key=lambda e: e[0]):
            off = offset(mon)
            if off is None:
                continue
            ox, oy = off
            gx, gy = x + ox, y + oy
            rects.append([gx, gy, gx + grid_w, gy + grid_h])
        for v in virtual_icons_from_metadata(
                self.metadata_path, prefix=self.prefix):
            off = offset(v.get("monitor", 0))
            if off is None:
                continue
            ox, oy = off
            gx, gy = v["x"] + ox, v["y"] + oy
            rects.append([gx, gy, gx + grid_w, gy + grid_h])
        return rects
