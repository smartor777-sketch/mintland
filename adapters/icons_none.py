#!/usr/bin/env python3
# adapters/icons_none.py — заглушка провайдера иконок (wallpaper-only).


class NoneIcons:
    id = "none"

    def collect(self):
        return []
