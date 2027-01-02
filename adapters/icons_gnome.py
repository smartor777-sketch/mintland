#!/usr/bin/env python3
# adapters/icons_gnome.py — иконки рабочего стола GNOME (Desktop Icons NG / DING).
#
# DING хранит позиции файлов в gvfs-метаданных `metadata::nautilus-icon-position`
# как глобальные логические координаты (x,y) левого верхнего угла ячейки.
# Сетка DING: cell = 120x106 (standard) + 4px отступ; колонки/строки считаются
# от размеров монитора. Для файлов без сохранённой позиции (до первого
# размещения DING) и для виртуальных Home/Trash используем ту же сетку.

import json
import os
from pathlib import Path

from .gio_desktop import xdg_desktop_dir, gio_positions

# DING standard: ICON_WIDTH=120, ICON_HEIGHT=106, elementSpacing=2 (x2 = 4)
CELL_W = 120
CELL_H = 106
CELL_GAP = 4


class GnomeIcons:
    id = "gnome"
    icon_process = "gnome-shell"

    def __init__(self, desktop_dir_path=None, env=None):
        self.env = env
        self.desktop_dir = Path(desktop_dir_path or xdg_desktop_dir(env))
        self.monitor_rects = None

    def set_monitor_rects(self, rects):
        self.monitor_rects = [tuple(r[:4]) for r in (rects or [])]

    def _monitors(self):
        if self.monitor_rects:
            return list(self.monitor_rects)
        return [(0, 0, 1920, 1080)]

    def _workareas(self):
        """Рабочие области из файла расширения (с учётом панели GNOME)."""
        path = os.environ.get("MINTLAND_GNOME_PAUSE") or str(
            (Path(os.environ.get("XDG_CACHE_HOME") or
                  (Path.home() / ".cache")) / "mintland" /
             "gnome-pause.json"))
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            areas = data.get("workareas") or []
            out = []
            for a in areas:
                if isinstance(a, (list, tuple)) and len(a) >= 4:
                    out.append(tuple(int(v) for v in a[:4]))
            return out
        except Exception:
            return []

    def _grid_areas(self):
        """[(area_x, area_y, width, height)] — сетка DING по рабочим областям."""
        monitors = self._monitors()
        work = self._workareas()
        out = []
        for i, m in enumerate(monitors):
            if i < len(work):
                out.append(work[i])
            else:
                out.append((m[0], m[1], m[2], m[3]))
        return out

    @staticmethod
    def _grid(area):
        x, y, w, h = area
        cols = max(1, int(w // (CELL_W + 2 * CELL_GAP)))
        rows = max(1, int(h // (CELL_H + 2 * CELL_GAP)))
        ew = int(w // cols)
        eh = int(h // rows)
        return x, y, cols, rows, ew, eh

    def collect(self):
        monitors = self._monitors()
        areas = self._grid_areas()
        try:
            files = sorted(
                (p for p in self.desktop_dir.iterdir()
                 if not p.name.startswith(".")),
                key=lambda p: p.name.lower())
        except OSError:
            files = []

        positions = {}
        try:
            positions = gio_positions(
                files, attr="metadata::nautilus-icon-position")
        except Exception:
            positions = {}

        def monitor_for(x, y):
            for i, m in enumerate(monitors):
                mx, my, mw, mh = m
                if mx <= x < mx + mw and my <= y < my + mh:
                    return i
            if not monitors:
                return 0
            def dist(i):
                mx, my, mw, mh = monitors[i]
                dx = 0 if mx <= x < mx + mw else min(abs(x - mx),
                                                     abs(x - (mx + mw)))
                dy = 0 if my <= y < my + mh else min(abs(y - my),
                                                     abs(y - (my + mh)))
                return dx * dx + dy * dy
            return min(range(len(monitors)), key=dist)

        occupied = {}
        rects = []
        for path in files:
            pos = positions.get(path)
            if not pos:
                continue
            x, y = pos
            mi = monitor_for(x, y)
            ax, ay, cols, rows, ew, eh = self._grid(areas[mi])
            col = max(0, min(cols - 1, int((x - ax) // max(1, ew))))
            row = max(0, min(rows - 1, int((y - ay) // max(1, eh))))
            occupied.setdefault(mi, set()).add((col, row))
            rects.append([int(x), int(y),
                          int(x + max(1, ew - CELL_GAP)),
                          int(y + max(1, eh - CELL_GAP))])

        # Файлы без сохранённых координат распределяем по свободным ячейкам
        # (колонками сверху вниз, как DING при стартовом угле top-left).
        missing = [p for p in files if p not in positions]
        # Свободные ячейки; сначала первые две на основном мониторе под Home/Trash.
        free_cells = []
        for mi, area in enumerate(areas):
            ax, ay, cols, rows, ew, eh = self._grid(area)
            occ = occupied.setdefault(mi, set())
            for col in range(cols):
                for row in range(rows):
                    if (col, row) in occ:
                        continue
                    if mi == 0 and (col, row) in ((0, 0), (0, 1)):
                        continue
                    free_cells.append((mi, col, row))
        # Home/Trash на основном мониторе (если ячейки не заняты файлами)
        if areas:
            ax, ay, cols, rows, ew, eh = self._grid(areas[0])
            occ = occupied.setdefault(0, set())
            for col, row in ((0, 0), (0, 1)):
                if row < rows and (col, row) not in occ:
                    x = ax + col * ew + 2
                    y = ay + row * eh + 2
                    rects.append([x, y, x + max(1, ew - CELL_GAP),
                                  y + max(1, eh - CELL_GAP)])
                    occ.add((col, row))
        for idx, _path in enumerate(missing):
            if idx >= len(free_cells):
                break
            mi, col, row = free_cells[idx]
            ax, ay, cols, rows, ew, eh = self._grid(areas[mi])
            x = ax + col * ew + 2
            y = ay + row * eh + 2
            rects.append([x, y, x + max(1, ew - CELL_GAP),
                          y + max(1, eh - CELL_GAP)])
        return rects
