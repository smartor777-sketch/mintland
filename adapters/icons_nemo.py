#!/usr/bin/env python3
# adapters/icons_nemo.py — иконки рабочего стола Nemo (Cinnamon и др.).

from .gio_desktop import GioDesktopIcons


class NemoIcons(GioDesktopIcons):
    id = "nemo"

    def __init__(self, **kwargs):
        kwargs.setdefault("prefix", "nemo")
        kwargs.setdefault("id", "nemo")
        super().__init__(**kwargs)
