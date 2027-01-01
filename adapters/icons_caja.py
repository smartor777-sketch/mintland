#!/usr/bin/env python3
# adapters/icons_caja.py — иконки рабочего стола Caja (MATE).
#
# Caja — форк Nautilus/Nemo, позиции хранит в gvfs-метаданных
# metadata::caja-icon-position и в ~/.config/caja/desktop-metadata.

from .gio_desktop import GioDesktopIcons


class CajaIcons(GioDesktopIcons):
    id = "caja"

    def __init__(self, **kwargs):
        kwargs.setdefault("prefix", "caja")
        kwargs.setdefault("id", "caja")
        super().__init__(**kwargs)
