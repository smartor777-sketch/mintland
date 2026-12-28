# Mintland on Linux Mint (Cinnamon/X11)

*[Русская версия](README.md)*

Inspired by [Deskland](https://github.com/BLEZZ0102/Deskland) and [Animated-Pixel-Wallpaper](https://github.com/NetWiis/Animated-Pixel-Wallpaper-), Mintland brings adaptive animated wallpaper to Linux Mint (Cinnamon / X11): the scene reacts to the positions of your desktop icons.

**Status:** functional version **v0.6.0** — nature, map and pixel-art themes
(including **Pixel room**); icons stay clickable, on/off works repeatedly,
auto-pause, a graphical theme switcher.
Switcher includes theme categories (Nature/Maps/Pixel art), appearance mode
(System/Light/Dark), an About dialog, and single-instance activation (launching
again raises the existing window). The window title shows the package version.

Measured on an ASUS Vivobook X1502ZA laptop (Intel Core i7-12700H, 14 cores /
20 threads, 2560×1440): an active scene takes **~65% of one core, i.e. ~3.2% of
total CPU**; paused — **~0.5% of one core, i.e. ~0.02% of total**. This does not
mean "the CPU is 65% busy": roughly one core out of twenty is occupied.

**Requires:** Cinnamon/X11 and Nemo; Wayland and other desktop environments are
not supported.

**Wayland:** not supported yet. The engineering plan for the port (layer-shell,
`nemo-desktop` in `BOTTOM`, auto-pause via `cinnamon-list-windows`, risks and
tests) — see [`docs/en/WAYLAND.md`](docs/en/WAYLAND.md).

---

## What it looks like

**Control panel** — the **Mintland** entry in the applications menu:
---
![Mintland control panel](docs/switcher-en-v060.png)
---
**Themes** — animated previews (GIF):

| Beach | Meadow | Night | Forest | Old map | Pixel room |
|---|---|---|---|---|---|
| ![Beach](docs/theme-beach.gif) | ![Meadow](docs/theme-meadow.gif) | ![Night](docs/theme-night.gif) | ![Forest](docs/theme-forest.gif) | ![Old map](docs/theme-worldmap.gif) | ![Pixel room](docs/theme-pixelroom.gif) |

*The previews are recorded from these same scenes; on the Deskland website the
top block is a live WebGL iframe, not a video file.*

## What works

- The `flat.html` scene (beach) is drawn **under** the Nemo desktop icons.
- Icons stay visible and clickable (`nemo-desktop` is raised above the layer).
- Icon positions are read from gvfs metadata (`gio`) plus `desktop-metadata`
  (Computer, Trash, volumes) — the scene flows around them.
- Auto-pause when a window is maximised or fullscreen (EWMH) → <1% of one core:
  while paused the `requestAnimationFrame` loop stops rather than skipping
  frames.
- `switcher.py` is the single control point: theme selection, turning the layer
  on and off, sliders for animation parameters. Changes apply live.
- The Meadow theme has a boy with a kite and a black kitten: PNG sprites live in
  `prototype/assets/` and are loaded into the scene (WebKit is allowed `file://`
  access for this).
- The **Pixel room** theme (`prototype/pixelroom.html`) is a 480×270 pixel-art
  room with a cat, a clock and a figurine shelf; behind the big window there is
  a procedural landscape with live Open-Meteo weather and time of day. Frames
  are re-rendered only when the weather or hour changes and played at 6 FPS.
  A pixel-art sign button in the bottom-right ("Icons: ON" / "Icons: OFF";
  Russian: "Иконки: ВКЛ/ОТКЛ") shows and hides the desktop icons.
  The scene engine is ported from Animated-Pixel-Wallpaper (MIT).
- The **Old map** theme (`prototype/paper.html`) is drawn with canvas 2D:
  parchment, mountains, forests, fields, castles, roads, rivers, lakes, ships,
  a lighthouse, a witch's hut and birds. Moving an icon **rebuilds the whole
  map**: icon positions affect object placement, so the world and the baked
  scene are generated again, but only after the icon stops, not on every frame.
- Lakes form one river chain with no dead-end tributaries. A town is created
  only when the whole castle sprite fits, so roads never end at an empty spot.
  Lakes keep a little more clearance from the bottom edge, where the panel
  with the Start button sits.
- One entry in the applications menu — **Mintland**. Everything is controlled
  from the app. There is no tray icon yet; the state is visible in
  the scene and in the working log (`run/wall.log` in the repository,
  `~/.cache/mintland/wall.log` in an installed package).
- The Dark Mode applet is untouched (no `gsettings`/`dconf` calls).

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│ root window (X11)                                           │
│  ├─ csd-background: system wallpaper                        │
│  ├─ themehost.py: DESKTOP window + keep_below               │
│  │     └─ WebKit: flat.html?wallpaper=1 (the scene)         │
│  └─ nemo-desktop: icons (raised above the layer via -u)     │
└─────────────────────────────────────────────────────────────┘
```

- `themehost.py`: GTK3 + WebKit2 4.1. A window with type `DESKTOP` and
  `keep_below` drops into the desktop layer below normal windows; WebKit draws
  the scene. After launch, `deskwall -u` raises the `nemo-desktop` window, so the
  icons end up above the scene and stay clickable. The Mintland protocol: the
  host sends `{t:'icons', vis, r:[[l,t,r,b],...]}` and `{t:'pause', v}`; the
  page also understands `settings`/`reset` and reports `ready`. Preview capture
  uses `?freeze=1` and the `__inject` / `__renderAt` hooks. Icon and window
  polling runs in background threads so GTK and WebKit do not stall.
  Scripts are loaded with `?v=...` so updates are not stuck in the cache.
- `deskwall.c` → `bin/deskwall` (built locally): an X11 utility. Only `-u` is
  used now — raise `nemo-desktop` above the layer. The other modes are kept as
  experiments: `-r 0xWINID` (restack a window below nemo), `--` (fork a command
  with the WID substituted), `--create` (an empty DESKTOP container);
  `themehost.py` does not use them.
- `iconsource.py`: icon rectangles from `gio metadata::nemo-icon-position` plus
  virtual icons from `~/.config/nemo/desktop-metadata`, grid
  `desktop-grid-adjust`.
- `start-layer.sh`: launches the host (WebKit hardware acceleration).
- `prototype/paper.html`: the Old map page; receives icon rectangles in
  physical pixels and divides them by `devicePixelRatio` for the engine.
- `prototype/paper/engine.js`: the canvas map engine: lakes, mountains, rivers,
  castles, roads, bridges, objects, scene baking and a full map rebuild when
  icons change.
- `prototype/paper/themes.js`: the map palette and object sprite sets.
- `switcher.py`: the GTK3 switcher. Keeps the choice in
  `~/.config/mintland/settings.json` and writes `control.json` in the working
  directory (`run/` in the repository, `~/.cache/mintland/` in an installed
  package); `themehost.py` reads the control file, switches the HTML theme and sends
  `settings` to the page.
- `wall-on.sh` / `wall-off.sh`: service scripts that start and stop the layer;
  `switcher.py` calls them (you can also run them by hand). `wall-on.sh` stops
  any old `themehost` before starting (no duplicate is left) and raises nemo once
  the layer window appears; `wall-off.sh` removes the layer and restarts
  `nemo-desktop` so the icons are guaranteed to come back.

## Performance (exact measurements)

**On units.** Every percentage "per core" below is the load of **one logical
core**, not of the whole processor. That is how `top`/`htop` report a single
process by default. To get a share of the whole machine, divide by the number of
threads (20 here). So "65%" means "~0.65 of one core out of 20", not "the CPU is
65% busy".

Method: the sum of `utime+stime` for `themehost.py` and its children
(`WebKitWebProcess`, `WebKitNetworkProcess`) from `/proc/<pid>/stat` over a
12–15 second window; one core = 100%. Test machine: **ASUS Vivobook X1502ZA
laptop, Intel Core i7-12700H (14 cores / 20 threads), 16 GB RAM, Linux Mint
Cinnamon/X11, 2560×1440, flat.html theme, 30 fps**.

| Theme | Scene active (one core) | Share of all CPU (20 threads) | Paused (one core) |
|---|---:|---:|---:|
| Beach (`flat.html`, WebGL) | **~65%** | **~3.2%** | ~0.5% |
| Night (`night.html`, canvas 2D) | **~50%** | **~2.5%** | ~0.4% |

For the Old map the stages are measured separately: a full world rebuild takes
~124 ms, baking the map ~9 ms, a frame ~0 ms, and rebuilding the icon mask
~11 ms. The full rebuild is triggered after an icon stops moving, not on every
drag frame. In a normal frame only ships, birds and carts move over the
ready scene.

For comparison: the old "12–20%" figures from the first measurements are also
percentages of one core, i.e. 0.6–1.0% of total load. The new numbers are higher
per core because the scene is now rendered through hardware GL rather than
software.

What accounts for the difference, and what is already optimised:

- while paused `requestAnimationFrame` is no longer scheduled — WebKit does not
  wake the compositor 30 times a second;
- icon positions are polled every 2 s, pause state every 1 s; the type and state
  of the active window are read with a single `xprop` call instead of two;
- the active scene is a full-screen WebGL surface at 2560×1440 and 30 fps
  (`cap30`), so about two thirds of a core go into rasterisation and compositing;
- in the Night theme the aurora is drawn into a reduced buffer and refreshed
  about 7 times a second, and the scene is not rendered at physical pixel
  density — that brought the frame down from ~12 to ~2.5 ms (measurement:
  `tools/bench-theme.py`).

Software rendering (`LIBGL_ALWAYS_SOFTWARE=1`) turned out **worse** on this
machine: ~200% of one core even while paused. Hardware GL through Mesa is the
workable option.

## Files

| File | Purpose |
|---|---|
| `deskwall.c` | C utility: `-u` raises nemo above the layer; `-r`, `--`, `--create` are experimental |
| `iconsource.py` | Icon positions: `gio` + `desktop-metadata`, grid `desktop-grid-adjust` |
| `themehost.py` | GTK3+WebKit2 host: DESKTOP window, WebKit, `icons`/`pause`/`settings` protocol |
| `switcher.py` | GTK3 theme and parameter switcher, layer on/off |
| `prototype/` | Themes and assets: `flat.html` (beach), `meadow.html` (meadow), `night.html` (night), `paper.html` (Old map), `themes.json`, `assets/`, `thumbs/` |
| `prototype/paper/engine.js` | Old map engine: water, castles, roads, objects, scene baking |
| `prototype/paper/themes.js` | Map palette and object sprites |
| `prototype/paper.html` | Map page with the Mintland protocol and preview hooks |
| `start-layer.sh` | Launches the host (default theme `flat.html`; selection in `switcher.py`) |
| `wall-on.sh` / `wall-off.sh` | Service start/stop (called by `switcher.py`); restarts nemo after removing the layer |
| `README.md` | The Russian documentation (the only `.md` in the root) |
| `README.en.md` | This file |
| `tools/` | GIF preview capture, theme contract check, icon grid frame |
| `docs/` | All other documentation, animated previews and the panel screenshot |
| `docs/THEMES.md` | Theme contract and how to add a new one |
| `docs/WAYLAND.md` | Wayland port plan: layer-shell, risks, tests, estimate |
| `docs/WOLOLAND.md` | Analysis of another project (Wololand): what to adopt and what not |
| `docs/IMPROVEMENTS.md` | Concrete improvements from that analysis, with measurements and order of work |
| `docs/PAPER.md` | The idea of object themes ("a map on paper"): engine, art, stages |
| `docs/OCCLUSION.md` | How Cinnamon and Muffin stack windows: layers, order, why icons end up under the scene |
| `docs/SAFETY.md` | Safety contract (Dark Mode, kill policy) |
| `docs/en/` | English translations of the documents above |
| `LICENSE` | Full text of GNU GPL v3.0 |
| `NOTICE` | Deskland attribution and trademark notice |
| `.gitignore` | Excludes `bin/`, `run/`, `__pycache__` |

**Not in the repository:** `bin/deskwall` is a locally built binary (`bin/` is
in `.gitignore`). In an installed package the menu entry and icon live in
`/usr/share/applications` and `/usr/share/icons`; they are not in the
repository. `control.json` (in `run/` or `~/.cache/mintland/`) and
`~/.config/mintland/settings.json` are the app's working files and are not
committed. Build instructions are below.

## Launching the app

- installed package: **Mintland** in the applications menu → `/usr/bin/mintland` →
  `switcher.py`;
- on first launch the installed version also creates a **Mintland** shortcut on
  the desktop;
- from the repository: `python3 switcher.py`.

`wall-on.sh` / `wall-off.sh` are the service scripts the app calls when the
buttons are pressed.

## The Mintland app

Launch: **Mintland** in the applications menu, or `python3 switcher.py`.

- cards for the ready themes from `prototype/themes.json` (Beach, Meadow, Night,
  Forest, Old map, Pixel room) with animated GIF previews;
- **Turn layer on** / **Turn layer off** buttons;
- parameter sliders for the selected theme: palms, kayaks, gulls, clouds,
  characters, aurora, mist;
- changes go straight to the running `themehost.py` through `control.json`;
- the selection and parameters are saved in `~/.config/mintland/settings.json`;
- if the layer is off, the selected theme applies the next time it is turned on;
- in the Meadow theme the boy and the kitten are toggled under "Characters";
- in the Night theme — aurora, meteors, moon and mist;
- in the Forest theme — trees of seven kinds on grass drawn with strokes; your
  icons sit in clearings, and trees that ended up under an icon sink into the
  ground and grow back;
- in the Pixel room theme — weather city, window view (landscapes and 34
  engine locations), weather override (auto/clear/cloudy/rain/snow…) and the
  halo around icons; weather comes from Open-Meteo, with a calm daytime scene
  as the offline fallback;
- in the Old map theme — density, forests, castles and roads, carts, icon
  clearance (4–70 px) and birds; all six sliders fit without scrolling, and the
  window title shows the package version;
- the interface language switch is in the status row: Russian (the development
  language) and English. The choice is stored in `~/.config/mintland/lang`;
  without a saved choice the language comes from `LANG`.

Themes with status `locked` in `themes.json` (Maldives, City and so on) are not
available in this build — they have no HTML pages.

How to add your own theme — see [`docs/en/THEMES.md`](docs/en/THEMES.md). What
could be improved and in what order — [`docs/en/IMPROVEMENTS.md`](docs/en/IMPROVEMENTS.md).

## Releases

The current release is **[v0.4.1](https://github.com/smartor777-sketch/mintland/releases/tag/v0.4.1)**.
Its Assets contain `mintland_0.4.1_amd64.deb` and the checksum file.

## Safety (Dark Mode)

The Dark Mode applet owns the dconf keys (including the wallpaper
`picture-uri`). Mintland scripts **never** call `gsettings`/`dconf`.

Kill policy: only our own processes are killed (`themehost` and old `deskwall`
processes); `wall-off.sh` additionally and deliberately restarts `nemo-desktop`
after removing the layer — that brings the icons back and does not touch Dark
Mode (icon positions live in gvfs metadata).

## Building

```bash
# 1. Build deskwall (bin/ is in .gitignore, the binary is not committed)
mkdir -p bin
cc -O2 -Wall deskwall.c -lX11 -lXext -o bin/deskwall

# 2. Dependencies (Debian/Ubuntu/Mint):
#    sudo apt install python3-gi python3-cairo python3-pil gir1.2-gtk-3.0 \
#         gir1.2-webkit2-4.1 libglib2.0-bin libnotify-bin \
#         x11-utils x11-xserver-utils wmctrl webp-pixbuf-loader nemo
#    For building: gcc libx11-dev libxext-dev
#    mpv/xwinwrap are not used.
```

### .deb package

```bash
sudo apt install debhelper devscripts lintian
dpkg-buildpackage -us -uc -b
sudo apt install ../mintland_0.4.1_amd64.deb
```

The package installs the code into `/usr/lib/mintland`, themes and previews into
`/usr/share/mintland`, and a menu entry. In an installed package the working
files (`control.json`, `wall.log`, `wall.pid`) live in `~/.cache/mintland/`
rather than next to the code, because `/usr/lib/mintland` is read-only.

## Roadmap

- [x] Step 1: layer under the icons (deskwall) — verified
- [x] Step 2: icon positions from gio → JSON
- [x] Step 3: Electron/WebKit skeleton with flat.html
- [x] Step 4: pause (EWMH) — verified, <1% of one core with a maximised window
- [x] Step 5: icons above the scene and clickable; on/off/on cycle — verified
- [x] Step 6: graphical theme switcher (Beach/Meadow/Night), on/off and parameters — MVP
- [x] Step 7: theme contract, check tools and preview capture (`THEMES.md`, `tools/`)
- [x] Step 8: Old map canvas theme and the `.deb` package 0.4.1
- [ ] Step 9: autostart and tray
- [ ] Step 10: front click-through layer (a bonus above the icons)

## Known limitations

- It currently works in an X11 session. The Wayland port plan is in
  [`docs/en/WAYLAND.md`](docs/en/WAYLAND.md).
- Primary monitor only.
- `nemo-desktop` must be running **before** the layer; otherwise Nemo refuses the
  desktop role ("Desktop already managed by another application").
- After turning the layer off, `wall-off.sh` restarts `nemo-desktop` — this
  brings the icons back and prepares a clean start for the next time.
- WebKit runs through Mesa hardware acceleration (WebGL2). Software rendering
  (`LIBGL_ALWAYS_SOFTWARE=1` + `WEBKIT_DISABLE_COMPOSITING_MODE=1`) is not
  recommended: on this machine it gave ~200% of one core even while paused.
- An active scene noticeably loads **one core** (~65%); on a 20-thread machine
  that is ~3% of total CPU, not 65% of the whole processor. On battery it makes
  sense to keep a window maximised — auto-pause kicks in (~0.5% of one core,
  ~0.02% of total).
- `switcher.py` shows only themes with status `ready` and an existing HTML page;
  `locked` Deskland themes are not available in this build.
- Theme previews need the WebP loader for GdkPixbuf (`webp-pixbuf-loader`);
  without it the cards show a fallback icon, but switching still works.

## Licence

Mintland is distributed under **GNU GPL v3.0**; the full text is in
[`LICENSE`](LICENSE). The Deskland code and assets (the original) are GPL-3.0;
the `prototype/` directory is a derivative work, so the project as a whole stays
GPL-3.0. Attribution and the trademark notice are in [`NOTICE`](NOTICE).

The name "Deskland" and the original icon are not licensed as trademarks — this
project uses its own name, "Mintland".
