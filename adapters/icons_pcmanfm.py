#!/usr/bin/env python3
# adapters/icons_pcmanfm.py — иконки рабочего стола LXQt/Pcmanfm-qt.
#
# Pcmanfm-qt хранит desktop-items-*.conf в
# ~/.config/pcmanfm-qt/lxqt/ (или ~/.config/pcmanfm-qt/default/).
# Парсер поддерживает позиции x/y в пикселях и col/row с сеткой; формат
# проверяется на живой VM с LXQt (этап 3 плана).

import os
import re
from pathlib import Path


class PcmanfmIcons:
    id = "pcmanfm-qt"

    def __init__(self, config_dir=None, grid=(96, 88), env=None):
        env = os.environ if env is None else env
        if config_dir is None:
            cfg = Path(env.get("XDG_CONFIG_HOME") or
                       (Path.home() / ".config"))
            config_dir = cfg / "pcmanfm-qt"
        self.config_dir = Path(config_dir)
        self.grid = grid

    def _config_files(self):
        result = []
        for sub in ("lxqt", "default", "."):
            base = self.config_dir / sub if sub != "." else self.config_dir
            try:
                if base.is_dir():
                    result.extend(sorted(base.glob("desktop-items-*.conf")))
            except OSError:
                pass
        # убрать дубли, сохранить порядок
        seen = set()
        unique = []
        for p in result:
            rp = str(p)
            if rp not in seen:
                seen.add(rp)
                unique.append(p)
        return unique

    def parse_file(self, path):
        items = []
        cur = {}
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return items

        def flush():
            nonlocal cur
            if cur:
                items.append(cur)
                cur = {}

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
            cur[key.strip().lower()] = value.strip()
        flush()
        return items

    @staticmethod
    def _to_int(value):
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            return None

    def collect(self):
        gw, gh = self.grid
        rects = []
        for path in self._config_files():
            for item in self.parse_file(path):
                x = self._to_int(item.get("x"))
                y = self._to_int(item.get("y"))
                if x is None or y is None:
                    col = self._to_int(item.get("col", item.get("column")))
                    row = self._to_int(item.get("row"))
                    if col is not None and row is not None:
                        x, y = col * gw, row * gh
                if x is None or y is None or x < 0 or y < 0:
                    continue
                rects.append([x, y, x + gw, y + gh])
        return rects
