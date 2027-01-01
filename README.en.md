**Русская версия:** [README.md](README.md)

# Mintland — live wallpaper for Linux Mint Cinnamon (X11 and Wayland)

**Mintland** draws an animated scene underneath the Nemo desktop icons. The scene reacts to icon positions, while the icons stay visible and clickable. It works on Cinnamon/X11 and Cinnamon/Wayland (Cinnamon 6.8+ / Muffin 6.7.5+); the session backend is detected automatically.

**Version:** v0.6.1 · **Package:** [`mintland_0.6.1_amd64.deb`](https://github.com/smartor777-sketch/mintland/releases/tag/v0.6.1)

Inspired by [Deskland](https://github.com/BLEZZ0102/Deskland) and [Animated-Pixel-Wallpaper](https://github.com/NetWiis/Animated-Pixel-Wallpaper-).

## Features

- Six animated themes: **Beach, Meadow, Night, Forest, Old map, Pixel room**.
- The scene sits **under the Nemo icons**: icons remain visible and clickable, and the theme highlights/wraps around their positions.
- **Auto-pause** when the active window covers the desktop (maximized, fullscreen or covering ≥ 92% of the monitor).
- **Graphical switcher**: theme categories, animated GIF previews, live settings, Russian/English UI, System/Light/Dark appearance, single-instance activation.
- **Two backends:** X11 (`DESKTOP` window + `deskwall`) and Wayland (`wlr-layer-shell` + `nemo-desktop`), selected automatically from the GDK display.
- **No `gsettings`/`dconf` calls**: only its own files in `~/.config/mintland` and `run/`/`~/.cache/mintland`.

## Screenshots

**Control panel** — the **Mintland** entry in the applications menu:

![Mintland control panel](docs/switcher-en.png)

| Nature | Maps |
|---|---|
| ![Nature](docs/switcher-en-nature.png) | ![Maps](docs/switcher-en-maps.png) |
| **Pixel art** | |
| ![Pixel art](docs/switcher-en-pixelart.png) | Each section shows theme cards and the settings of the selected theme. |

**Themes:**

| Beach | Meadow | Night | Forest | Old map | Pixel room |
|---|---|---|---|---|---|
| ![Beach](docs/theme-beach.gif) | ![Meadow](docs/theme-meadow.gif) | ![Night](docs/theme-night.gif) | ![Forest](docs/theme-forest.gif) | ![Old map](docs/theme-worldmap.gif) | ![Pixel room](docs/theme-pixelroom.gif) |

- **Beach** — WebGL scene: water, shore, palms, kayaks and seagulls; parameters are adjusted with sliders.
- **Meadow** — clouds, a boy with a kite and a black kitten.
- **Night** — starry sky, aurora, meteors, moon, mist and fireflies; icons get a soft glow.
- **Forest** — trees on grass; clearings remain around icons, and trees under icons sink into the ground and grow back.
- **Old map** — parchment, mountains, forests, castles, roads, rivers, lakes, ships, a lighthouse and birds; the map is rebuilt after an icon stops moving, not every frame.
- **Pixel room** — a pixel-art room with a window, weather, time of day and system readings. More below.

## Pixel room

A cozy 480×270 pixel-art room: a cat on the desk, a clock on the shelf, figurines, plants and a lamp. Outside the big window — a procedural landscape, time of day and real weather; on the large monitor and laptop screen — live system readings.

**What can be configured:**

- **Weather and view:** forecast city (auto by IP or from the list), city/temperature caption, view outside (25 scenes), manual or auto weather, room lighting (Auto / Day / Sunset / Night / Rainy night).
- **Icons:** size and brightness of the warm glow around icons. The bottom-right button (“Icons: ON/OFF”) shows and hides desktop icons (on X11).
- **System data:** what to show on the monitor and laptop — nothing, CPU, RAM/ZRAM, disk, network, temperatures/power/uptime.

Weather comes from Open-Meteo (no API key). The scene is recomputed only when the view, weather, hour or lighting changes; 12 animation frames run at 6 FPS and are cached, and are not computed while paused. Without network it draws local time and a random view/weather. The scene engine is ported from Animated-Pixel-Wallpaper (MIT).

| Day · Kyoto | Sunset · Paris |
|---|---|
| ![Pixel room: day, Kyoto](docs/pixelroom-day.png) | ![Pixel room: sunset, Paris](docs/pixelroom-sunset.png) |
| **Night · Seoul** | **Morning · fog · Berlin** |
| ![Pixel room: night, Seoul](docs/pixelroom-night.png) | ![Pixel room: morning, fog, Berlin](docs/pixelroom-fog.png) |
| **Rain · London** | **Snow · mountains · Moscow** |
| ![Pixel room: rain, London](docs/pixelroom-rain.png) | ![Pixel room: snow, mountains, Moscow](docs/pixelroom-snow.png) |

## Installation

Ready package: [Releases v0.6.1](https://github.com/smartor777-sketch/mintland/releases/tag/v0.6.1):

```bash
sudo apt install ./mintland_0.6.1_amd64.deb
```

The package installs code into `/usr/lib/mintland`, themes and previews into `/usr/share/mintland`, and the menu entry. Runtime files (`control.json`, `wall.log`, `wall.pid`, `ready`) live in `~/.cache/mintland/`.

**Dependencies** (Debian/Ubuntu/Mint):

```bash
sudo apt install python3-gi python3-cairo python3-pil gir1.2-gtk-3.0 \
  gir1.2-webkit2-4.1 libglib2.0-bin libnotify-bin \
  x11-utils x11-xserver-utils wmctrl webp-pixbuf-loader nemo
```

Wayland requires a compositor with `wlr-layer-shell` (Cinnamon 6.8+ / Muffin 6.7.5+) and `libgtk-layer-shell0`, which already comes with `nemo-desktop` on Cinnamon 6.8; the `gir1.2-gtklayershell-0.1` package is not required. Building the X11 helper `deskwall` needs `gcc libx11-dev libxext-dev`.

## Usage

- Launch **Mintland** from the applications menu (`/usr/bin/mintland` → `switcher.py`) or `python3 switcher.py` from the repository.
- **Turn the layer on/off** with the switcher buttons (`wall-on.sh` / `wall-off.sh`).
- Theme settings apply live through `control.json` and are saved to `~/.config/mintland/settings.json`; if the layer is off, they take effect on the next start.
- UI language is Russian/English (saved in `~/.config/mintland/lang`, otherwise taken from `LANG`).
- No tray or autostart yet; state is visible in the scene and in the log (`run/wall.log` in the repository, `~/.cache/mintland/wall.log` in the package).

### How the backends work

**X11:** `themehost.py` creates a `DESKTOP` window; `nemo-desktop` starts before the layer and draws icons above it. `deskwall` is the X11 helper binary. The active window and work area are read via `xprop`/`xwininfo`.

**Wayland:** `themehost.py` creates a `wlr-layer-shell` surface on the `BOTTOM` layer via `layershell.py` (a ctypes wrapper around `libgtk-layer-shell.so.0`). On Cinnamon 6.8 a `BACKGROUND` surface is covered by the background daemon, so after the scene appears (`run/ready`) `wall-on.sh` restarts `nemo-desktop`: its new surface stacks above the scene, keeping icons clickable. Auto-pause reads windows through D-Bus `org.cinnamon.Muffin.Debug.ListWindows` (fallback: `cinnamon-list-windows --json`). Details and limitations are in [`docs/en/WAYLAND.md`](docs/en/WAYLAND.md).

## Building from source

```bash
mkdir -p bin
cc -O2 -Wall deskwall.c -lX11 -lXext -o bin/deskwall
python3 switcher.py
```

`bin/` is ignored by git: `deskwall` is built locally (the installed package already contains the binary). Building the `.deb`:

```bash
sudo apt install debhelper devscripts lintian
dpkg-buildpackage -us -uc -b
sudo apt install ../mintland_*_amd64.deb
```

## Performance

Measured on an ASUS Vivobook X1502ZA laptop (Intel Core i7-12700H, 14 cores / 20 threads, 16 GB RAM, Linux Mint Cinnamon/X11, 2560×1440):

| Theme | Active scene | Paused |
|---|---:|---:|
| Beach (`flat.html`, WebGL) | ~65% of one core (~3.2% total CPU) | ~0.5% of one core (~0.02%) |
| Night (`night.html`, canvas 2D) | ~50% of one core (~2.5% total CPU) | ~0.4% of one core (~0.02%) |

“65%” is the load of **one logical core** out of 20, not the whole CPU. While paused the `requestAnimationFrame` loop stops; icon positions are polled every 2 s and the active window every 1 s. Old map: full rebuild ~124 ms, baking ~9 ms, icon mask rebuild ~11 ms; an ordinary frame only moves ships, birds and carts. Pixel room shows 12 frames of 480×270 at 6 FPS with a cache.

The scene uses hardware GL via Mesa. Software rendering (`LIBGL_ALWAYS_SOFTWARE=1`) on this machine took ~200% of one core even when paused — avoid it.

## Safety (Dark Mode)

The Dark Mode applet owns the dconf keys (including the `picture-uri` wallpaper). Mintland **never** calls `gsettings`/`dconf`. Only its own processes are killed (`themehost` and old `deskwall`); on X11 `wall-off.sh` restarts `nemo-desktop` after removing the layer so icons come back (icon positions live in gvfs metadata and are untouched). On Wayland Nemo is not restarted on stop. The contract is in [`docs/en/SAFETY.md`](docs/en/SAFETY.md).

## Limitations

- Works on Cinnamon/X11 and Cinnamon/Wayland (Cinnamon 6.8+ / Muffin 6.7.5+); other desktop environments are not supported.
- Primary monitor only.
- On Wayland the “show/hide icons” button is unavailable (Nemo is above and receives clicks); fractional scaling 125%/150% is untested; see [`docs/en/WAYLAND.md`](docs/en/WAYLAND.md).
- On X11 `nemo-desktop` must be running **before** the layer, and `wall-off.sh` restarts `nemo-desktop` after turning it off. On Wayland `wall-on.sh` restarts Nemo after the scene appears so its surface stacks above.
- An active scene loads one core (~65%); on a 20-thread machine that is ~3% total CPU. On battery keep a window maximised so auto-pause kicks in (~0.5% of one core).
- `switcher.py` only shows themes with status `ready`; `locked` Deskland themes (Maldives, City, etc.) are not available.
- GIF previews need the WebP loader for GdkPixbuf (`webp-pixbuf-loader`).

## Files and documentation

- `switcher.py` — control window; `themehost.py` — layer and WebKit (X11 and Wayland); `layershell.py` — Wayland layer-shell via ctypes; `iconsource.py` — icon positions from `gio` + `desktop-metadata`; `deskwall.c` — X11 helper.
- `prototype/` — themes, assets and previews; `tools/` — GIF capture, theme contract check, icon grid frame.
- `wall-on.sh` / `wall-off.sh` / `start-layer.sh` — start and stop the layer.
- `docs/`: [`THEMES.md`](docs/en/THEMES.md) — how to add a theme; [`WAYLAND.md`](docs/en/WAYLAND.md) — Wayland port plan and results; [`IMPROVEMENTS.md`](docs/en/IMPROVEMENTS.md) — ideas and measurements; [`SAFETY.md`](docs/en/SAFETY.md) — safety contract; [`WOLOLAND.md`](docs/en/WOLOLAND.md) — analysis of another project; [`PAPER.md`](docs/en/PAPER.md) — object theme engine; [`OCCLUSION.md`](docs/en/OCCLUSION.md) — Cinnamon/Muffin layers. Russian originals are in [`docs/`](docs/README.md).
- [`NOTICE`](NOTICE) — Deskland and Animated-Pixel-Wallpaper attribution, GPL file list and trademark notice; [`LICENSE`](LICENSE) — MIT; [`LICENSE.GPL-3.0`](LICENSE.GPL-3.0) — GPL-3.0 for Deskland-derived files.

## Roadmap

**Done:** layer under icons, icon position reading, themes, auto-pause, switcher, Old map, Pixel room, `.deb` package, Wayland backend (Cinnamon 6.8+, single-monitor MVP).

**Next:**

- autostart and tray;
- front click-through layer;
- Wayland: multi-monitor, fractional scaling, show/hide icons button.

## Licence

Mintland's own code, documentation and original assets are licensed under the **MIT License** — [`LICENSE`](LICENSE). Theme files and assets taken from or adapted from Deskland remain under **GPL-3.0** — [`LICENSE.GPL-3.0`](LICENSE.GPL-3.0); the exact list and attribution are in [`NOTICE`](NOTICE). This is not only images: the GPL-3.0 part also includes `prototype/flat.html`, `meadow.html`, `beach-palms.js`, `meadow-boy.js`, `meadow-cat.js`, `themes.json` and `serve.mjs`. The other themes (`night.html`, `forest.html`, `paper.html`, `paper/`) are MIT.

The Pixel room engine is ported from Animated-Pixel-Wallpaper (MIT). Since the repository and package contain GPL-3.0 files, distributing the whole build is subject to GPL-3.0 for those files; MIT parts remain available under MIT. The Deskland name and icon are not used as a trademark — the project has its own name, “Mintland”.
