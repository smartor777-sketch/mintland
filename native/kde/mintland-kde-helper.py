#!/usr/bin/env python3
# native/kde/mintland-kde-helper.py — поставщик данных для Plasma-плагина Mintland.
#
# Плагин обоев Plasma (QML) вызывает этот скрипт через DataSource engine
# "executable" и получает одну JSON-строку:
#   theme/html_path/params/lang — из ~/.config/mintland/settings.json и
#                                <data>/prototype/themes.json;
#   icons — прямоугольники иконок Plasma (позиции из appletsrc либо
#           штатная сетка Folder View, если позиции ещё не менялись);
#   workarea — рабочая область монитора (без панели);
#   scale — масштаб экрана.
# Авто-пауза вычисляется в QML через TaskManager (работает и в X11, и в
# Wayland), поэтому здесь её нет. Никаких gsettings/dconf; только чтение
# файлов и EWMH (_NET_WORKAREA) для рабочей области.

import json
import os
import subprocess
import sys
from pathlib import Path


def data_dir():
    env = os.environ.get("MINTLAND_DATA")
    if env and Path(env).is_dir():
        return Path(env)
    here = Path(__file__).resolve()
    for cand in (here.parent, here.parent.parent, here.parent.parent.parent):
        if (cand / "prototype" / "themes.json").is_file():
            return cand
    for cand in (Path("/usr/share/mintland"),
                 Path.home() / ".local/share/mintland"):
        if (cand / "prototype" / "themes.json").is_file():
            return cand
    return Path("/usr/share/mintland")


THEME_ORDER = {"beach": 0, "meadow": 1, "night": 2, "forest": 3,
               "worldmap": 4, "pixelroom": 5}

# Как в switcher.py: подобрано для CPU-стоимости (в themes.json у пляжа
# 4 пальмы, 2 каяка и 3 чайки).
DEFAULT_OVERRIDES = {
    "beach": {"palms": 2, "kayaks": 1, "birds": 1},
}


def load_themes(base):
    try:
        data = json.loads((base / "prototype" / "themes.json").read_text(
            encoding="utf-8"))
    except Exception:
        return []
    themes = [t for t in data.get("themes", [])
              if t.get("status") == "ready" and t.get("page")]
    themes.sort(key=lambda t: THEME_ORDER.get(t.get("id", ""), 99))
    return themes


def theme_defaults(theme):
    out = {}
    for group in theme.get("groups", []):
        for p in group.get("params", []):
            out[p["key"]] = p.get("default")
    if theme.get("variants"):
        out["variant"] = (theme.get("defaultVariant")
                          or theme["variants"][0]["id"])
    out.update(DEFAULT_OVERRIDES.get(theme.get("id", ""), {}))
    return out


def read_theme_state(base):
    themes = load_themes(base)
    if not themes:
        return None
    by_id = {t["id"]: t for t in themes}
    state = {
        "theme": themes[0]["id"],
        "params": {t["id"]: theme_defaults(t) for t in themes},
    }
    try:
        saved = json.loads((Path.home() / ".config" / "mintland" /
                            "settings.json").read_text(encoding="utf-8"))
    except Exception:
        saved = {}
    tid = saved.get("theme")
    if tid in state["params"]:
        state["theme"] = tid
    for theme_id, vals in (saved.get("params") or {}).items():
        if theme_id in state["params"] and isinstance(vals, dict):
            for key, value in vals.items():
                if key in state["params"][theme_id]:
                    state["params"][theme_id][key] = value
    theme = by_id[state["theme"]]
    lang = "en"
    try:
        used = (Path.home() / ".config" / "mintland" / "lang").read_text(
            encoding="utf-8").strip()
        if used in ("ru", "en"):
            lang = used
        else:
            loc = (os.environ.get("LC_ALL")
                   or os.environ.get("LC_MESSAGES")
                   or os.environ.get("LANG") or "").lower()
            lang = "ru" if loc.startswith("ru") else "en"
    except Exception:
        loc = (os.environ.get("LANG") or "").lower()
        lang = "ru" if loc.startswith("ru") else "en"
    return {
        "theme": state["theme"],
        "html_path": str((base / "prototype" / theme["page"]).resolve()),
        "params": state["params"][state["theme"]],
        "lang": lang,
    }


def read_plasma_config():
    """Вернуть словарь section -> {key: value} из plasma appletsrc."""
    path = (Path.home() / ".config" /
            "plasma-org.kde.plasma.desktop-appletsrc")
    sections = {}
    cur = None
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return sections
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            cur = line[1:-1]
            sections.setdefault(cur, {})
            continue
        if cur is not None and "=" in line:
            key, value = line.split("=", 1)
            sections[cur][key.strip()] = value.strip()
    return sections


def xdg_desktop_dir():
    home = Path(os.environ.get("HOME") or str(Path.home()))
    cfg_home = Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config"))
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


def desktop_icon_names():
    """Имена элементов рабочего стола (как в каталоге ~/Desktop)."""
    desktop = xdg_desktop_dir()
    names = []
    try:
        entries = sorted(desktop.iterdir(), key=lambda p: p.name)
    except OSError:
        return names
    for path in entries:
        if path.name.startswith("."):
            continue
        names.append(path.name)
    return names


def _desktop_entry_name(raw):
    """Привести URL из positions= (desktop:/...) к имени файла."""
    from urllib.parse import unquote
    name = str(raw)
    if name.startswith("desktop:/"):
        name = name[len("desktop:/"):]
    elif name.startswith("desktop:"):
        name = name[len("desktop:"):].lstrip("/")
    elif name.startswith("file://"):
        name = Path(unquote(name[len("file://"):])).name
    else:
        name = name.rsplit("/", 1)[-1]
    return unquote(name).rstrip("/")


def _config_int(section, key, default):
    try:
        return int(section.get(key, default))
    except (TypeError, ValueError):
        return default


def _desktop_containments(sections):
    """Имена desktop-контейнеров Plasma (по одному на монитор)."""
    out = []
    for name, values in sections.items():
        if not name.startswith("Containments]["):
            continue
        rest = name[len("Containments]["):]
        if "[" in rest:
            continue
        if (values.get("location") == "0"
                and values.get("plugin") == "org.kde.plasma.folder"):
            out.append(name)

    def sort_key(name):
        try:
            return int(name[len("Containments]["):].split("]")[0])
        except (TypeError, ValueError):
            return 999999
    out.sort(key=sort_key)
    return out


def select_containment(sections, screen_index=0):
    """Выбрать containment для монитора screen_index (мультимонитор Plasma).

    Plasma хранит отдельный desktop-containment на экран (lastScreen=0,1,...);
    при одном экране или отсутствии lastScreen берём единственный/по порядку.
    """
    conts = _desktop_containments(sections)
    if not conts:
        return None
    if len(conts) == 1:
        return conts[0]
    try:
        idx = int(screen_index)
    except (TypeError, ValueError):
        idx = 0
    for name in conts:
        vals = sections.get(name, {})
        if str(vals.get("lastScreen", "")).strip() == str(idx):
            return name
    for name in conts:
        vals = sections.get(name, {})
        for key in ("screen", "monitor", "screenIndex"):
            if str(vals.get(key, "")).strip() == str(idx):
                return name
    return conts[min(max(0, idx), len(conts) - 1)]


def grid_cells(screen_w, screen_h, screen_index=0):
    """Размер ячейки и число ячеек в полосе (как FolderView.qml)."""
    sections = read_plasma_config()
    cont = select_containment(sections, screen_index)
    if cont is None:
        return None
    values = sections.get(cont, {})
    general = sections.get(cont + "][General", {})
    icon_sizes = (22, 32, 48, 64, 96, 128, 256)
    icon_size = icon_sizes[max(0, min(6, _config_int(general, "iconSize", 3)))]
    label_width = _config_int(general, "labelWidth", 1)
    text_lines = _config_int(general, "textLines", 2)
    arrangement = _config_int(general, "arrangement", 0)
    sort_mode = _config_int(general, "sortMode", 0)
    # Kirigami.Units по умолчанию (Breeze/Plasma): gridUnit=18, smallSpacing=4.
    grid_unit, small = 18, 4

    def extra_spacing(cell_size, container):
        count = container // cell_size
        if count <= 0:
            return 0
        return max(0, container - count * cell_size) // count

    icon_width = icon_size + 2 * grid_unit + 2 * small
    min_width = max(icon_width, 16 * ((label_width * 2) + 4))
    cell_w = max(1, min_width + extra_spacing(min_width, screen_w))
    icon_height = icon_size + grid_unit * text_lines + small * 3
    cell_h = max(1, icon_height + extra_spacing(icon_height, screen_h))
    if arrangement == 0:
        per_stripe = max(1, screen_w // cell_w)
    else:
        per_stripe = max(1, screen_h // cell_h)
    return {
        "values": values,
        "general": general,
        "cell_w": cell_w,
        "cell_h": cell_h,
        "per_stripe": per_stripe,
        "arrangement": arrangement,
        "sort_mode": sort_mode,
    }


def _cell_to_rect(index, arrangement, per_stripe, cell_w, cell_h):
    if arrangement == 0:
        row, col = index // per_stripe, index % per_stripe
    else:
        col, row = index // per_stripe, index % per_stripe
    x = int(round(col * cell_w))
    y = int(round(row * cell_h))
    return [x, y, int(round(x + cell_w)), int(round(y + cell_h))]


def plasma_icons(screen_w, screen_h, screen_index=0):
    """Прямоугольники иконок Plasma для текущего рабочего стола/монитора.

    Если в positions= уже есть ручные позиции (sortMode=-1), берём их;
    остальные иконки занимают первые свободные ячейки. Если positions
    пуст (свежий рабочий стол / сортировка), раскладываем все иконки по
    штатной сетке Folder View. На мультимониторе выбирается containment
    своего экрана (lastScreen/screen_index).
    """
    grid = grid_cells(screen_w, screen_h, screen_index)
    if grid is None:
        return []
    values = grid["values"]
    general = grid["general"]
    cell_w, cell_h = grid["cell_w"], grid["cell_h"]
    per_stripe = grid["per_stripe"]
    arrangement = grid["arrangement"]
    sort_mode = grid["sort_mode"]
    entries = desktop_icon_names()
    entry_names = set(entries)

    manual = {}
    if sort_mode == -1 and "positions" in general:
        try:
            posmap = json.loads(general["positions"])
        except Exception:
            posmap = {}
        if isinstance(posmap, dict):
            key = "%dx%d" % (screen_w, screen_h)
            vals = posmap.get(key)
            if not isinstance(vals, list) or len(vals) < 2:
                vals = None
            if vals:
                rest = vals[2:]
                seen = set()
                for i in range(0, len(rest) - 2, 3):
                    name = _desktop_entry_name(rest[i])
                    if name not in entry_names or name in seen:
                        continue
                    try:
                        stripe = int(rest[i + 1])
                        pos = int(rest[i + 2])
                    except (TypeError, ValueError):
                        continue
                    if stripe < 0 or pos < 0 or pos >= per_stripe:
                        continue
                    manual[name] = stripe * per_stripe + pos
                    seen.add(name)

    total = len(entries)
    if total == 0 and not manual:
        return []
    occupied = set(manual.values())
    total = max(total, len(manual))
    rects = []
    for index in sorted(occupied):
        rects.append(_cell_to_rect(index, arrangement, per_stripe,
                                   cell_w, cell_h))
    remaining = max(0, total - len(occupied))
    index = 0
    while remaining > 0:
        if index not in occupied:
            rects.append(_cell_to_rect(index, arrangement, per_stripe,
                                       cell_w, cell_h))
            remaining -= 1
        index += 1
    return rects


def _fallback_monitor():
    """Геометрия монитора, если QML не передал размеры (ручной запуск)."""
    try:
        out = subprocess.run(["xrandr", "--listmonitors"],
                             capture_output=True, text=True, timeout=3).stdout
        for line in out.splitlines()[1:]:
            if "*" not in line:
                continue
            for tok in line.split():
                if tok.count("/") < 2 or tok.count("+") < 2:
                    continue
                parts = tok.split("+")
                segs = parts[0].split("/")
                w = int(segs[0])
                h = int(segs[1].split("x")[1])
                return w, h, 1, int(parts[1]), int(parts[2])
    except Exception:
        pass
    return 1280, 800, 1, 0, 0


def parse_screen_args():
    try:
        w = int(sys.argv[1])
        h = int(sys.argv[2])
        scale = float(sys.argv[3])
        vx = int(sys.argv[4]) if len(sys.argv) > 4 else 0
        vy = int(sys.argv[5]) if len(sys.argv) > 5 else 0
        idx = int(sys.argv[6]) if len(sys.argv) > 6 else 0
        if w > 0 and h > 0 and scale > 0:
            return w, h, scale, vx, vy, idx
    except (ValueError, IndexError):
        pass
    w, h, scale, vx, vy = _fallback_monitor()
    return w, h, scale, vx, vy, 0


def workarea(screen_w, screen_h, scale, vx, vy):
    """Рабочая область без панели в физических пикселях (от угла монитора)."""
    phys_w = int(round(screen_w * scale))
    phys_h = int(round(screen_h * scale))
    full = [0, 0, phys_w, phys_h]
    here = Path(__file__).resolve().parent
    for cand in (here, here.parent, here.parent.parent,
                 Path("/usr/lib/mintland")):
        if (cand / "adapters" / "x11lib.py").is_file():
            sys.path.insert(0, str(cand))
            break
    try:
        from adapters import x11lib
        wa = x11lib.get_workarea()
    except Exception:
        wa = None
    if wa is not None:
        ww, wh = wa[2], wa[3]
        if (ww > 0 and wh > 0
                and ww >= phys_w * 0.8 and ww <= phys_w * 1.05
                and wh >= phys_h * 0.5 and wh <= phys_h * 1.05):
            x = int(round((wa[0] - vx * scale)))
            y = int(round((wa[1] - vy * scale)))
            x = max(0, min(x, phys_w - 1))
            y = max(0, min(y, phys_h - 1))
            return [x, y, min(ww, phys_w - x), min(wh, phys_h - y)]
    return full


def main():
    screen_w, screen_h, scale, vx, vy, screen_index = parse_screen_args()
    base = data_dir()
    state = read_theme_state(base) or {
        "theme": "", "html_path": "", "params": {}, "lang": "en"}
    icons = plasma_icons(screen_w, screen_h, screen_index)
    out = dict(state)
    out.update({
        "icons": icons,
        "pause": False,
        "workarea": workarea(screen_w, screen_h, scale, vx, vy),
        "scale": scale,
    })
    print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
