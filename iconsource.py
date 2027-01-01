#!/usr/bin/env python3
# iconsource.py — совместимая обёртка над adapters.icons_nemo.
#
# Основной код провайдеров иконок живёт в adapters/ (icons_nemo, icons_caja,
# icons_xfce, icons_pcmanfm, icons_none). Этот модуль оставлен для старых
# скриптов/документации, которые вызывают iconsource.collect() напрямую.

from adapters.icons_nemo import NemoIcons


def collect():
    """Прямоугольники иконок Nemo в логических пикселях."""
    return NemoIcons().collect()


if __name__ == "__main__":
    import json
    print(json.dumps(collect()))
