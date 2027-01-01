#!/usr/bin/env python3
# adapters/icons_xfce.py — иконки рабочего стола XFCE (xfdesktop).
#
# Xfdesktop хранит позиции как row/col:
#   * Xfce 4.20+ (Debian 13): ~/.config/xfce4/desktop/icons.screen0.yaml
#       icons:
#         "/home/user/Desktop/file":
#           row: 1
#           col: 0
#   * старые Xfce: icons.screen0-<W>x<H>.rc с секциями [file] и row=/col=.
# Сетка зависит от размера иконок/темы; шаг можно переопределить
# переменной MINTLAND_XFCE_GRID="ширинаxвысота". Значения по умолчанию
# подобраны на живой VM Debian 13 + Xfce 4.20: шаг 108×108, прямоугольник
# иконки с подписью 88×75 со смещением (16, 40) от левого верхнего угла.

import os
import re
from pathlib import Path


class XfceIcons:
    id = "xfce"

    def __init__(self, config_dir=None, grid=None, rect=None, origin=None,
                 env=None):
        env = os.environ if env is None else env
        if config_dir is None:
            cfg = Path(env.get("XDG_CONFIG_HOME") or
                       (Path.home() / ".config"))
            config_dir = cfg / "xfce4" / "desktop"
        self.config_dir = Path(config_dir)
        self.grid = grid or self._parse_grid(env.get("MINTLAND_XFCE_GRID"))
        if self.grid is None:
            self.grid = (108, 108)
        self.rect = rect or (88, 75)
        self.origin = origin or (16, 40)

    @staticmethod
    def _parse_grid(value):
        if not value:
            return None
        m = re.match(r"^\s*(\d+)\s*[xX;:,]\s*(\d+)\s*$", value)
        if not m:
            return None
        return int(m.group(1)), int(m.group(2))

    def _config_file(self):
        try:
            yaml_files = [p for p in self.config_dir.glob("icons.screen0*.yaml")
                          if p.is_file()]
            rc_files = [p for p in self.config_dir.glob("icons.screen0*.rc")
                        if p.is_file()]
        except OSError:
            return None
        files = yaml_files or rc_files
        if not files:
            return None
        # На одну текущую раскладку файл один; если остались старые файлы
        # для других разрешений — берём самый свежий.
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return files[0]

    @staticmethod
    def parse_rc_file(path):
        """Старый формат .rc: список (col, row)."""
        positions = []
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return positions
        row = col = None

        def flush():
            nonlocal row, col
            if row is not None and col is not None:
                positions.append((int(col), int(row)))
            row = col = None

        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith(";"):
                continue
            if line.startswith("[") and line.endswith("]"):
                flush()
                continue
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip().lower()
            value = value.strip()
            try:
                if key == "row":
                    row = int(value)
                elif key == "col":
                    col = int(value)
            except ValueError:
                pass
        flush()
        return positions

    @staticmethod
    def parse_yaml_file(path):
        """Новый формат icons.screen0*.yaml: список (col, row).

        Простой линейный парсер без PyYAML: нам нужны только блок icons:
        и пары row/col на элемент. Несколько мониторов объединяются.
        """
        positions = []
        try:
            lines = Path(path).read_text(
                encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return positions
        in_icons = False
        icons_indent = None
        cur_row = cur_col = None

        def flush():
            nonlocal cur_row, cur_col
            if cur_row is not None and cur_col is not None:
                positions.append((int(cur_col), int(cur_row)))
            cur_row = cur_col = None

        for raw in lines:
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            line = raw.strip()
            if line == "icons:":
                flush()
                in_icons = True
                icons_indent = indent
                continue
            if in_icons and indent <= icons_indent:
                flush()
                in_icons = False
            if not in_icons:
                continue
            if line.endswith(":") and indent > icons_indent:
                # Ключ иконки (путь/URI) — начинаем новый элемент.
                flush()
                continue
            m = re.match(r"^(row|col):\s*(-?\d+)\s*$", line)
            if m:
                if m.group(1) == "row":
                    cur_row = int(m.group(2))
                else:
                    cur_col = int(m.group(2))
        flush()
        return positions

    @classmethod
    def parse_file(cls, path):
        p = Path(path)
        if p.suffix.lower() in (".yaml", ".yml"):
            return cls.parse_yaml_file(p)
        return cls.parse_rc_file(p)

    def collect(self):
        path = self._config_file()
        if path is None:
            return []
        step_w, step_h = self.grid
        rect_w, rect_h = self.rect
        off_x, off_y = self.origin
        rects = []
        for col, row in self.parse_file(path):
            px = off_x + col * step_w
            py = off_y + row * step_h
            rects.append([px, py, px + rect_w, py + rect_h])
        return rects
