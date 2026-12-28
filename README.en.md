# Mintland — live wallpaper for Linux Mint (Cinnamon/X11)

*[Русская версия](README.md)*

**Mintland** draws an animated scene underneath the Nemo desktop icons. The scene reacts to icon positions, while the icons stay visible and clickable.

Inspired by [Deskland](https://github.com/BLEZZ0102/Deskland) and [Animated-Pixel-Wallpaper](https://github.com/NetWiis/Animated-Pixel-Wallpaper-).

**Version v0.6.0.** Six themes — Beach, Meadow, Night, Forest, Old map and Pixel room — with a graphical switcher: theme categories, live settings, and Russian/English UI.

**Requires:** Linux Mint (Cinnamon/X11) and Nemo. Wayland and other desktop environments are not supported yet — see the port plan in [`docs/en/WAYLAND.md`](docs/en/WAYLAND.md).

## What it looks like

**Control panel** — the **Mintland** entry in the applications menu:

![Mintland control panel](docs/switcher-en.png)

**Switcher sections:**

| Nature | Maps |
|---|---|
| ![Nature section](docs/switcher-en-nature.png) | ![Maps section](docs/switcher-en-maps.png) |
| **Pixel art** | |
| ![Pixel art section](docs/switcher-en-pixelart.png) | Each section shows theme cards and the settings of the selected theme: for Pixel room these are weather and view, icon glow and system screens. |

**Themes** — animated previews (GIF):

| Beach | Meadow | Night | Forest | Old map | Pixel room |
|---|---|---|---|---|---|
| ![Beach](docs/theme-beach.gif) | ![Meadow](docs/theme-meadow.gif) | ![Night](docs/theme-night.gif) | ![Forest](docs/theme-forest.gif) | ![Old map](docs/theme-worldmap.gif) | ![Pixel room](docs/theme-pixelroom.gif) |

- **Beach** — a WebGL scene: water, shore, palms, kayaks and gulls; parameters are adjusted with sliders.
- **Meadow** — clouds, a boy with a kite and a black kitten (PNG sprites).
- **Night** — starry sky, aurora, meteors, moon, mist and fireflies; icons sit in a soft halo.
- **Forest** — trees on grass; clearings stay around the icons, and trees under icons sink into the ground and grow back.
- **Old map** — canvas 2D: parchment, mountains, forests, castles, roads, rivers, lakes, ships, a lighthouse and birds. The map rebuilds after an icon stops moving, not on every frame.
- **Pixel room** — described below.

## Pixel room

A cosy 480×270 pixel-art room: a cat on the desk, a clock on the shelf, a shelf of figurines, plants and a lamp. Behind the big window there is a procedural landscape with time of day and real weather; the big monitor and the laptop screen show live system stats.

**Settings in the switcher:**

- **Weather & view:** forecast city (auto by IP or from a list), city and temperature label on the window, window view (25 scenes: countryside, sea, beach, mountains, cities, railway station, airport, desert, etc.), weather override or auto, and room lighting (Auto / Day / Sunset / Night / Rainy night).
- **Icons:** size and brightness of the warm glow around icons. The pixel button in the bottom-right corner (“Icons: ON/OFF”; Russian: “Иконки: ВКЛ/ОТКЛ”) hides and shows desktop icons.
- **System stats:** what to show on the monitor and on the laptop — nothing, CPU, RAM/ZRAM, Disk, Network, or Temperatures / battery / uptime.

Weather and temperature come from Open-Meteo (no API key). The scene is recalculated only when the view, weather, hour or lighting changes; 12 animation frames play at 6 FPS and are cached, and are not rendered while paused. Without a network connection, the scene uses local time and a random view/weather. The scene engine is ported from Animated-Pixel-Wallpaper (MIT), see [`NOTICE`](NOTICE).

**Screenshots with different settings** (rendered by the real theme; temperatures are from Open-Meteo at capture time):

| Day · Kyoto | Sunset · Paris |
|---|---|
| ![Pixel room: day, Kyoto](docs/pixelroom-day.png) | ![Pixel room: sunset, Paris](docs/pixelroom-sunset.png) |
| **Night · Seoul** | **Morning · fog · Berlin** |
| ![Pixel room: night, Seoul](docs/pixelroom-night.png) | ![Pixel room: morning, fog, Berlin](docs/pixelroom-fog.png) |
| **Rain · London** | **Snow · mountains · Moscow** |
| ![Pixel room: rain, London](docs/pixelroom-rain.png) | ![Pixel room: snow, mountains, Moscow](docs/pixelroom-snow.png) |

The screenshots show different weather, times of day, room lighting, glow settings and screen modes: CPU, RAM, Disk, Network and Temperatures / battery.

## The app

Launch: **Mintland** in the applications menu (`/usr/bin/mintland` → `switcher.py`) or `python3 switcher.py` from the repository. On first launch the installed version creates a **Mintland** shortcut on the desktop.

- Theme cards with animated GIF previews, grouped by **Nature / Maps / Pixel art**.
- **Turn layer on** / **Turn layer off** buttons.
- Settings for the selected theme are applied live through `control.json` and saved in `~/.config/mintland/settings.json`; if the layer is off, the theme applies the next time it is turned on.
- Appearance mode (System / Light / Dark), an About dialog, single-instance activation (launching again raises the existing window); the package version is shown in the window title.
- Interface language: Russian / English (in the status row; stored in `~/.config/mintland/lang`, otherwise taken from `LANG`).
- No tray or autostart yet: the state is visible in the scene and in the working log (`run/wall.log` in the repository, `~/.cache/mintland/wall.log` in an installed package).

## Performance

Measured on an ASUS Vivobook X1502ZA laptop (Intel Core i7-12700H, 14 cores / 20 threads, 16 GB RAM, Linux Mint Cinnamon/X11, 2560×1440):

| Theme | Active scene | Paused |
|---|---:|---:|
| Beach (`flat.html`, WebGL) | ~65% of one core (~3.2% of total CPU) | ~0.5% of one core (~0.02%) |
| Night (`night.html`, canvas 2D) | ~50% of one core (~2.5% of total CPU) | ~0.4% of one core (~0.02%) |

“65%” is the load on **one logical core** out of 20, not the whole processor: that is how `top`/`htop` report a single process. While paused the `requestAnimationFrame` loop stops rather than skipping frames; icon positions are polled every 2 s and the active window state every 1 s. For Old map: a full rebuild takes ~124 ms, baking ~9 ms, rebuilding the icon mask ~11 ms; the rebuild starts after an icon stops moving, and a normal frame only animates ships, birds and carts. Pixel room plays 12 frames of 480×270 at 6 FPS from a cache and recalculates the scene only when the view, weather, hour or lighting changes.

The scene uses hardware GL through Mesa. Software rendering (`LIBGL_ALWAYS_SOFTWARE=1`) gave ~200% of one core even while paused on this machine — better keep it off.

## Installation

The ready package is in [Releases v0.6.0](https://github.com/smartor777-sketch/mintland/releases/tag/v0.6.0): `mintland_0.6.0_amd64.deb`.

```bash
sudo apt install ./mintland_0.6.0_amd64.deb
```

The package installs the code into `/usr/lib/mintland`, themes and previews into `/usr/share/mintland`, and a menu entry. Working files (`control.json`, `wall.log`, `wall.pid`) live in `~/.cache/mintland/`.

**Dependencies** (Debian/Ubuntu/Mint):

```bash
sudo apt install python3-gi python3-cairo python3-pil gir1.2-gtk-3.0 \
  gir1.2-webkit2-4.1 libglib2.0-bin libnotify-bin \
  x11-utils x11-xserver-utils wmctrl webp-pixbuf-loader nemo
```

Building `deskwall` needs `gcc libx11-dev libxext-dev`.

## Building from source

```bash
mkdir -p bin
cc -O2 -Wall deskwall.c -lX11 -lXext -o bin/deskwall
python3 switcher.py
```

`bin/` is in `.gitignore`: `deskwall` is built locally (the installed package already includes the binary). Building the `.deb`:

```bash
sudo apt install debhelper devscripts lintian
dpkg-buildpackage -us -uc -b
sudo apt install ../mintland_*_amd64.deb
```

## Safety (Dark Mode)

The Dark Mode applet owns the dconf keys (including the `picture-uri` wallpaper). Mintland **never** calls `gsettings`/`dconf`. Only our own processes are killed (`themehost` and old `deskwall`); after removing the layer `wall-off.sh` deliberately restarts `nemo-desktop` so icons are guaranteed to come back (icon positions live in gvfs metadata and are not touched). The safety contract is in [`docs/en/SAFETY.md`](docs/en/SAFETY.md).

## Limitations

- Works in an X11 session; the Wayland port plan is in [`docs/en/WAYLAND.md`](docs/en/WAYLAND.md).
- Primary monitor only.
- `nemo-desktop` must be running **before** the layer; `wall-off.sh` restarts `nemo-desktop` after the layer is turned off.
- An active scene noticeably loads **one core** (~65%); on a 20-thread machine that is ~3% of total CPU. On battery it makes sense to keep a window maximised so auto-pause kicks in (~0.5% of one core).
- `switcher.py` only shows themes with status `ready`; `locked` Deskland themes (Maldives, City, etc.) are not available in this build.
- GIF theme previews need the WebP loader for GdkPixbuf (`webp-pixbuf-loader`); without it the cards show a fallback icon, but switching still works.

## Files and documentation

- `switcher.py` — control window; `themehost.py` — layer and WebKit; `iconsource.py` — icon positions from `gio` + `desktop-metadata`; `deskwall.c` — X11 helper (`-u` raises `nemo-desktop` above the layer).
- `prototype/` — themes, assets and previews; `tools/` — GIF capture, theme contract check, icon grid frame.
- `wall-on.sh` / `wall-off.sh` — start and stop the layer (called by `switcher.py`).
- `docs/`: [`THEMES.md`](docs/en/THEMES.md) — how to add a theme, [`WAYLAND.md`](docs/en/WAYLAND.md) — port plan, [`IMPROVEMENTS.md`](docs/en/IMPROVEMENTS.md) — ideas and measurements, [`SAFETY.md`](docs/en/SAFETY.md) — safety contract, [`WOLOLAND.md`](docs/en/WOLOLAND.md) — analysis of another project, [`PAPER.md`](docs/en/PAPER.md) — object theme engine, [`OCCLUSION.md`](docs/en/OCCLUSION.md) — Cinnamon/Muffin layers. Russian originals are in [`docs/`](docs/). Index — [`docs/en/README.md`](docs/en/README.md).
- [`NOTICE`](NOTICE) — Deskland and Animated-Pixel-Wallpaper attribution, the list of GPL files and the trademark notice; [`LICENSE`](LICENSE) — MIT; [`LICENSE.GPL-3.0`](LICENSE.GPL-3.0) — GPL-3.0 for Deskland-derived files.

## Roadmap

Done: layer under icons, reading icon positions, themes, auto-pause, switcher, Old map, Pixel room, `.deb` package (v0.6.0).

Next:

- autostart and tray;
- front click-through layer (a bonus above the icons);
- Wayland port ([`docs/en/WAYLAND.md`](docs/en/WAYLAND.md)).

## Licence

Mintland's own code, documentation and original assets are licensed under the **MIT License** — [`LICENSE`](LICENSE). Theme files and assets taken from or adapted from Deskland remain under **GPL-3.0** — [`LICENSE.GPL-3.0`](LICENSE.GPL-3.0); the exact list and attribution are in [`NOTICE`](NOTICE). This is not only images: the GPL-3.0 part also includes `prototype/flat.html`, `meadow.html`, `beach-palms.js`, `meadow-boy.js`, `meadow-cat.js`, `themes.json` and `serve.mjs`. The other themes (`night.html`, `forest.html`, `paper.html`, `paper/`) are MIT.

The Pixel room engine is ported from Animated-Pixel-Wallpaper (MIT). Because the repository and package contain GPL-3.0 files, distributing the whole build must comply with GPL-3.0 for those files; the MIT parts remain available under MIT. The Deskland name and icon are not used as trademarks — the project uses its own name, “Mintland”.
