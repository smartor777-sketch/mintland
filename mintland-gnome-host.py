#!/usr/bin/env python3
# mintland-gnome-host.py — запуск themehost на GNOME Wayland.
#
# Запускается GNOME Shell расширением Mintland через Meta.WaylandClient:
# расширение получает право опустить окно под иконки DING, передвинуть его
# на монитор и писать флаги авто-паузы. Здесь только выбираем пути и
# передаём управление themehost.py (exec, чтобы Wayland-клиент остался тем же
# процессом).

import os
import sys
from pathlib import Path


def data_dir(here):
    if os.environ.get("MINTLAND_DATA"):
        return Path(os.environ["MINTLAND_DATA"])
    for cand in (here, here.parent, Path("/usr/share/mintland")):
        if (cand / "prototype" / "themes.json").is_file():
            return cand
    return Path("/usr/share/mintland")


def main():
    here = Path(__file__).resolve().parent
    data = data_dir(here)
    runtime = Path(
        os.environ.get("MINTLAND_RUNTIME") or
        ((Path(os.environ.get("XDG_CACHE_HOME") or
               (Path.home() / ".cache")) / "mintland")))
    runtime.mkdir(parents=True, exist_ok=True)
    os.environ["MINTLAND_RUNTIME"] = str(runtime)
    os.environ["MINTLAND_DATA"] = str(data)
    os.environ["GDK_BACKEND"] = "wayland"
    try:
        os.nice(10)
    except Exception:
        pass
    html = data / "prototype" / "flat.html"
    themehost = here / "themehost.py"
    if not themehost.is_file():
        themehost = Path("/usr/lib/mintland/themehost.py")
    argv = [
        sys.executable, str(themehost),
        "--html", str(html),
        "--control", str(runtime / "control.json"),
        "--marker", "mintland-wall",
        "--backend", "wayland",
        "--desktop", "gnome",
    ]
    os.execv(sys.executable, argv)


if __name__ == "__main__":
    main()
