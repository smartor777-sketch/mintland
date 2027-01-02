# Mintland: X11 and Wayland universality — work plan

> **Document:** stages of making Mintland universal for Debian and other Linux distributions.  
> **Date:** 01.01.2027.  
> **Status:** stages 1–4 complete (X11 adapters, local checks, VM tests on Debian 13, v0.7.0 release); v0.8.0 finishes the native XFCE/MATE/KDE integrations (including the KDE plugin and Mint/Ubuntu patches); Wayland stage 5 started in v0.19.0: generic wlroots adapter (sway/labwc/river/wayfire/Hyprland) with Nemo; the KDE plugin already works in X11/Wayland; v0.20.0 adds an experimental GNOME Shell extension (tested in a Debian 13 / GNOME 48.7 VM).
> **Related:** continuation of [`WAYLAND.md`](WAYLAND.md) after the v0.6.1 release; the current Cinnamon/X11 and Cinnamon/Wayland path is preserved as one of the adapters.

## 0. Stage order

The order is fixed:

1. **X11 adapters** in code.
2. **Code correctness checks** locally, without a VM.
3. **Test build in a VM** with several Debian X11 environments.
4. **Version bump, README update, release and push** to the public and private repositories.
5. **Only after that — Wayland variants** (KDE Plasma, GNOME, wlroots, etc.).

Wayland adapters are not mixed into the X11 stage.

## 1. Principles

- **The core does not know about the DE.** `themehost.py` owns WebKit, themes, the `icons/pause/settings` protocol and `control.json`; everything environment-specific lives in adapters.
- **Detect capabilities, not the WM/DE name.** Probe the display (X11/Wayland), EWMH, `wlr-layer-shell`, D-Bus services, the desktop manager process, and icon position sources.
- **Three operating levels:**
  1. `full` — scene under the icons + auto-pause;
  2. `wallpaper-only` — scene as animated wallpaper without icons/pause;
  3. `unsupported` — a clear log entry and user-facing message.
- **No Cinnamon regressions.** The existing Cinnamon/X11 and Cinnamon/Wayland paths become adapters with the same behaviour.
- **No `gsettings`/`dconf`** — the [`SAFETY.md`](SAFETY.md) contract remains.
- **Minimal mandatory CLI dependencies.** `xprop`, `xwininfo`, `wmctrl` are replaced by ctypes/Xlib/Gio where possible; CLI tools remain a fallback.

## 2. Stage 1 — X11 adapters

### 2.1. Structure

```text
themehost.py          — core: WebKit, themes, protocol, control.json
adapters/
  __init__.py         — detect_backend / make_platform
  selection.py        — GTK-free backend/desktop selection (CLI for scripts)
  base.py             — Platform, DesktopAdapter, covers_desktop_rect
  x11lib.py           — EWMH/geometry/XShape via ctypes libX11
  x11.py              — X11Platform
  wayland.py          — WaylandPlatform (Cinnamon/Nemo)
  order_nemo.py       — Nemo/Caja: remap, input hole, hide icons
  order_generic.py    — generic/wallpaper-only X11 desktops
  icons_nemo.py       — Nemo (former iconsource.py)
  icons_caja.py       — MATE/Caja
  icons_xfce.py       — XFCE/xfdesktop
  icons_pcmanfm.py    — LXQt/pcmanfm-qt
  icons_none.py       — no icons (wallpaper-only)
  gio_desktop.py      — shared gio/desktop-metadata parser for Nemo/Caja
  (Wayland layer-shell remains in layershell.py)
```

Adapters are selected via `--backend auto|x11|wayland` and `--desktop auto|nemo|caja|xfce|pcmanfm-qt|none` (also `MINTLAND_DESKTOP`); the choice is written to `wall.log`.

### 2.2. X11 surface

- `_NET_WM_WINDOW_TYPE_DESKTOP` window + RGBA visual transparency, without hard coupling to Muffin.
- Generic stacking: the scene stays below the icon layer; `deskwall` and Nemo remapping remain only in `order_nemo.py`.
- If a desktop manager draws opaque wallpaper above the scene — use wallpaper-only mode or document the transparency setting for that DE.
- Verify the generic X11 path works without `deskwall` on XFCE/MATE/KDE X11; `deskwall` must not be required for the generic X11 path.

### 2.3. EWMH adapter

- Active window: `_NET_ACTIVE_WINDOW`.
- States: `_NET_WM_STATE` (maximized/fullscreen/hidden) and window types.
- Work area: `_NET_WORKAREA` + Gdk fallback.
- Auto-pause: the active window covers ≥ 92% of the monitor; skip DESKTOP/DOCK/menus/tooltips/notifications.
- Works without Cinnamon services and without `cinnamon-list-windows`.

### 2.4. Icon sources

- **Nemo** — the current `iconsource.py`: gio metadata + `desktop-metadata`; also fix `XDG_DESKTOP_DIR` instead of hardcoded `~/Рабочий стол`.
- **Caja** — the same gio/GVFS approach for MATE; verify metadata attribute names and config.
- **Xfdesktop** — read positions from XFCE configuration; verify whether transparent xfdesktop background is required.
- **Pcmanfm-qt** — separate adapter if LXQt is included.
- **Plasma X11 / GNOME X11** — wallpaper-only is acceptable for the first stage; full integration belongs to the Wayland/plugin stage.
- **No provider** — `icons_none`: the scene runs as wallpaper and themes receive an empty icon list.

### 2.5. Scripts and dependencies

- `wall-on.sh`, `wall-off.sh`, `start-layer.sh`: drop the mandatory `*Cinnamon*` check; allow any EWMH WM for X11.
- `nemo-desktop` is not a mandatory dependency for all setups; check it only when the Nemo adapter is selected.
- `wall-off.sh` restarts Nemo only in the Nemo adapter; otherwise it must not touch other processes.
- `debian/control`: move `nemo`, `wmctrl`, `x11-utils` to `Recommends`/`Suggests` (or runtime checks); keep GTK/WebKit/Python mandatory.
- The “show/hide icons” button is available only where the adapter controls the icon window (Nemo/Caja-like); otherwise hidden/disabled.

### 2.6. Stage 1 acceptance criteria

- Cinnamon/X11 and Cinnamon/Wayland work as before.
- On X11 the right adapter is selected without using the WM name; a clear fallback exists when no adapter matches.
- No hard dependency on Cinnamon/Nemo/`deskwall`/`wmctrl`.
- The code builds and passes the local checks from stage 2.

## 3. Stage 2 — code correctness checks (local, no VM)

- `python3 -m py_compile`, `bash -n`, `git diff --check`.
- Adapter unit tests (stdlib `unittest` or pytest):
  - backend/desktop selection from capabilities;
  - icon parsers with fixtures (Nemo, Caja, Xfce);
  - EWMH coverage/pause calculations on sample data;
  - workarea and scale handling;
  - fallback chains.
- Smoke tests on the current machine:
  - Cinnamon/X11 — on/off, icons, pause, theme switch;
  - Cinnamon/Wayland — regression of the current path.
- Check that `wall.log` has no adapter-selection errors; verify there are no `gsettings`/`dconf` calls.

## 4. Stage 3 — test build in a VM

### 4.1. Preparation

- Install QEMU/KVM and virt-manager/virt-install (KVM is available on the current machine, the tools are not installed yet).
- Build the `.deb` locally; install that exact package in every VM.

### 4.2. X11 test matrix (Debian)

1. Debian + XFCE (Xfwm4, xfdesktop) — X11.
2. Debian + MATE (Marco, Caja) — X11.
3. Debian + Cinnamon (Muffin, Nemo) — X11 regression.
4. Debian + KDE Plasma (KWin X11, plasmashell) — at least wallpaper-only or full adapter.
5. Debian + LXQt (Openbox, pcmanfm-qt) — if available.

The Cinnamon Wayland regression (6.8+/Muffin 6.7.5+) is checked separately on the current machine or in a VM.

### 4.3. Checks in each VM

- Scene visible under the icons (or wallpaper-only if intended for that DE).
- Icons clickable, drag & drop works, panel is not covered.
- Moving an icon updates the scene.
- Auto-pause: maximized/fullscreen window → pause; minimize → resume.
- `workarea` accounts for the panel; scale and icon coordinates match.
- Live theme switch; `wall-on` → `wall-off` → `wall-on` cycle.
- No errors in `wall.log`; no foreign processes killed; Nemo/icons not broken.
- Save screenshots and logs in a test report.

## 5. Stage 4 — release and publication

Only after stages 2–3 pass:

1. Bump the version in `debian/changelog` (the next release after 0.6.1, e.g. 0.7.0), update `debian/control` if needed.
2. Rewrite/update `README.md` and `README.en.md`: supported DE matrix, operating levels, limitations, release links.
3. Update `docs/UNIVERSAL.md`, `docs/en/UNIVERSAL.md`, and if needed `docs/WAYLAND.md` / `docs/SAFETY.md`.
4. Build `.deb` and `.sha256`, verify package contents.
5. Commit, merge into `main`, tag, push to the **public** (`origin`) and **private** (`private`) repositories.
6. Publish GitHub Releases with `.deb` and `.sha256` in both repositories; update repository descriptions.
7. Update the locally installed package and verify the installed version.

## 6. Stage 5 — Wayland variants (only after the X11 release)

Out of scope for the current stage; the direction is fixed so that the work is not mixed:

- **Cinnamon** — the current adapter (`BOTTOM` layer-shell + Nemo restart) is preserved.
- **Generic wlroots path** (Sway, labwc, river, Wayfire): `wlr-layer-shell` + `wlr-foreign-toplevel-management` for pause; icon source — Nemo/pcmanfm-qt if they work as layer-shell clients.
- **KDE Plasma Wayland**: Plasma wallpaper plugin (QML/WebEngine) or a dedicated adapter; auto-pause via KWin D-Bus; icons through Plasma rather than reading appletsrc.
- **GNOME Wayland**: GNOME Shell extension; `wlr-layer-shell` is absent, so without an extension only an explicit fallback/refusal.
- **Fallback for others**: wallpaper-only without auto-pause; manual pause; scaling and multi-monitor as separate tasks.
- The Wayland stage needs its own VM matrix: Debian KDE Wayland, GNOME Wayland, Sway/labwc, Cinnamon 6.8+; version bump/README/release follow the same scheme as for X11.

## 7. Stage 3 results — VM tests (01.01.2027)

Test bench: QEMU/KVM, Debian 13.8 (trixie), Xorg, locally built test `.deb`
(version 0.6.1 with the `feature/universal-x11` changes); screenshots and logs
are in `/home/alex/vm/mintland/` on the development machine.

| Environment | Result | Finding |
|---|---|---|
| Debian 13.8 + Cinnamon 6.4.10 + Nemo (X11) | ✅ full | Scene under icons, icons clickable; `backend=x11 desktop=nemo mode=full`, `xid` present. |
| Debian 13.8 + XFCE 4.20 + xfdesktop | ❌ full impossible | xfdesktop draws wallpaper and icons in one opaque depth-24 window. The scene above covers icons; below it is hidden. `color-style=transparent`/`image-style=none` do not make the X11 window transparent. |
| Debian 13.8 + MATE 1.26 + Caja | ❌ full impossible | Same cause: the depth-24 `desktop_window.Caja` window draws background and icons together. |
| Debian 13.8 + KDE Plasma X11 (plasmashell) | ❌ full impossible | plasmashell draws the Plasma wallpaper and icons in one window. KDE needs a Plasma wallpaper plugin (stage 5). |
| Debian 13.8 + XFCE 4.20 + **Nemo instead of xfdesktop** | ✅ full | xfdesktop disabled, `nemo-desktop` running; auto-detection chose `nemo`; scene under icons. Auto-pause tested with a fullscreen GTK window: `pause=1` → `pause=0`. |
| Linux Mint Cinnamon 6.8.7 / Muffin 6.8.9, Wayland (host) | ✅ regression passed | `wall-on.sh` → `ready=wayland`, scene under icons; `wall-off.sh` stops the layer cleanly. |

### Fixes from the VM tests

- Added `python3-gi-cairo` to `debian/control`: without it Debian failed in
  `gdk_window.input_shape_combine_region` with
  `could not find foreign type Region`.
- `adapters/icons_xfce.py`: Xfce 4.20 stores positions in `icons.screen0*.yaml`
  (not only old `.rc`); YAML parsing added. Empirical grid on Debian 13 /
  Xfce 4.20: step 108×108, icon rectangle 88×75, origin (16, 40).
- **X11 architecture decision:** full Mintland on X11 requires Nemo as the icon
  manager (as in Cinnamon). Native xfdesktop/Caja/plasmashell provide no
  separate transparent icon layer. Therefore:
  - `detect_desktop` still recognises those environments (for logs/future
    adapters), but their adapters are marked `supported = False`;
  - `wall-on.sh`/`start-layer.sh`/`X11Platform` refuse to start when
    `backend=x11` and `desktop != nemo`, with a clear message, instead of
    covering icons with the scene;
  - the working generic X11 path is any EWMH WM + Nemo (`nemo-desktop`) as the
    icon manager; the DE's native icon manager must be disabled.

### Remaining for stage 4 and later

- Stage 4: bump the version, rewrite README (including the X11 matrix and the
  Nemo requirement on X11), build the `.deb`, push to the public and private
  repositories, publish the release.
- Stage 5 (Wayland): KDE Plasma (wallpaper plugin), GNOME (extension), wlroots
  variants; optionally native X11 plugins for XFCE/MATE/KDE instead of Nemo.

## 8. Native XFCE/MATE/KDE integrations (02.01.2027, v0.8.0)

Native integrations without Nemo are finished and verified in VMs
(see `native/README.md`):

- **XFCE / xfdesktop:** `native/xfce/xfdesktop-4.20-transparent-background.patch`
  (4.20.x) and `native/xfce/xfdesktop-4.18-transparent-background.patch`
  (4.18.x) make the xfdesktop window RGBA and transparent while the root
  property `_MINTLAND_LAYER` is set (written by `themehost.py`). Verified on
  Debian 13 (xfdesktop 4.20.1), Mint 27 (`4.20.1-1ubuntu3+mint27`) and Ubuntu
  24.04 (`4.18.1-1build3`): scene under native icons, wallpaper restored after
  `wall-off.sh`.
- **MATE / Caja:** `native/mate/caja-1.26-transparent-background.patch` applies
  to Caja 1.26.0 and 1.26.4. Verified on Debian 13 and Mint 27
  (`1.26.4+mint1+mint27`) and Ubuntu 24.04 (`1.26.0-1ubuntu1`): scene under
  Caja icons, wallpaper restored after `wall-off.sh`.
- **KDE Plasma 6 (wallpaper plugin):** `native/kde/org.mintland.wallpaper`
  (`WallpaperItem` + `QtWebEngine`) and `mintland-kde-helper.py` are installed
  by the package into `/usr/share/plasma/wallpapers/` and `/usr/lib/mintland/`.
  The plugin reads theme/parameters/language from `settings.json` live, passes
  Plasma icon positions (manual `positions=` and the default Folder View grid),
  workarea and scale, and computes auto-pause through `org.kde.taskmanager`.
  Verified in a Debian 13.8 / Plasma 6.3.6 X11 VM: `night.html` and
  `pixelroom.html`, live theme/parameter changes, icon positions, pause on a
  covering fullscreen window (scene freezes), and the plugin settings page.
  WebGL themes are blocklisted by QtWebEngine in QEMU without a GPU; the
  Wayland auto-pause path uses the same TaskManager model but was not tested
  separately in a VM.

Still open: upstreaming the xfdesktop/Caja patches, KDE plugin testing in a
Wayland VM, and Wayland/KDE multi-monitor support. xfdesktop/Caja reuse the
common `X11WindowDesktop` adapter (ordering, input hole, hiding icons); in KDE
Plasma icons are owned by plasmashell, so the themes' hide-icons button is
inactive.

## 9. X11: multiple monitors (02.01.2027, v0.10.0)

`themehost.py` now has a `Layer` class: on X11 it creates a separate `DESKTOP`
window and `WebView` for every monitor from `Gdk.Display.get_n_monitors()`
(RandR/Xinerama), each with its own `scale`, `workarea`, auto-pause and button
rectangle. Settings/language/stats are broadcast to all layers; icons are
collected once and filtered/translated into each monitor's local coordinates;
for Nemo/Caja input holes are cut for all monitors' buttons
(`complement_rects_many`). A maximized/fullscreen window pauses only the monitor
it covers (80% threshold); the other monitors keep animating.

Verified in a QEMU/KVM Debian 13 Xorg VM with two virtual 640×800 RandR
monitors on one 1280×800 screen (`xrandr --setmonitor`):

- **MATE / Caja (patched):** two `mintland-wall` layers (640×800+0+0 and
  +640+0) showing independent scenes; icons on both monitors (moved an icon to
  `metadata::caja-icon-position=700,100`); the Beach theme builds its island
  around the right-monitor icon; each monitor's `workarea` respects the top
  panel; `pixelroom` draws its button and scene on both monitors; clicking the
  right-monitor button hides/shows icons; a fullscreen window on the right
  monitor logs `pause[m1]=1` (left stays active), on the left `pause[m0]=1`.
- **XFCE / xfdesktop 4.20.1 (patched):** two layers with independent scenes,
  icons and panel work; after `wall-off.sh` wallpapers are restored on both
  monitors.
- **Single-monitor regression (MATE/Caja):** one 1280×800 layer, icons, theme,
  live theme switch and auto-pause `pause=1` → `pause=0`.

Limitations: dynamic monitor hotplug/layout changes at runtime are not handled
yet (restart the layer); the Wayland backend and KDE plugin still create a
single primary-monitor layer; xfdesktop icon positions on the second monitor
were not verified separately (layers and wallpaper restore were).

### Monitors with different resolutions and the pointer

When monitors are top-aligned and have different heights (for example, a
1920×1080 laptop and a 3840×2160 external display), the X11 virtual desktop is
stepped: to the left of the external monitor there is no screen below y=1080.
The pointer in the lower part of the tall monitor therefore stops at `x=1920`
and cannot cross to the short monitor; crossing works only in the overlapping
upper part. This is X11 layout geometry, not Mintland or a theme (verified on a
live X11 desktop: at `y=900` the pointer crosses to the first monitor, at
`y=1314` it stops at `x=1920`). To allow crossing at any height, give both
monitors the same logical height (same resolution or scale) or change their
arrangement. On an X11 multi-monitor desktop Nemo creates one desktop window
per monitor, so `X11WindowDesktop` finds, hides/restores, remaps and cuts input
holes in all of them (`find_xids`), preserving input shape/cached xids even
when hidden windows leave `_NET_CLIENT_LIST`.


## 10. X11: icons on the second monitor and layer scaling (02.01.2027, v0.11.0)

Nemo/Caja store an icon position relative to its monitor
(`metadata::<prefix>-icon-position`) and the monitor index (`metadata::monitor`);
the same `monitor=` field exists for virtual icons (Trash, volumes) in
`desktop-metadata`. `adapters/gio_desktop.py` now reads the monitor index and
adds the monitor offset from the Gdk layout (the host passes it via
`set_monitor_rects`; without a host it falls back to
`xrandr --listmonitors`). Without this, an icon dragged to the second monitor
was reported in first-monitor coordinates and the scene on the second monitor
did not redraw. Verified on live X11 (eDP-1 1920×1080 + HDMI-1 3840×2160):
the `opera.desktop` icon with `monitor=1, 76,38` lands in the second layer,
not the first.

The switcher now has a “Layer scale per monitor” section (100–200%): values
are stored in `settings.json` and `control.json` (`monitor_scale` by monitor
index), and `themehost.py` applies them with `WebKit.WebView.set_zoom_level()`
per layer and accounts for them in the `icons` message (`s = scale × zoom`),
so icon rectangles stay in the scaled scene's coordinates. Pixel room is not
scaled (it has its own size calculation). Themes
`flat/meadow/forest/night/paper` render their canvas at physical resolution
with `dpr` up to 2, so the enlarged scene stays crisp. Verified on live X11:
on HDMI-1 at 200% the Old map scene is enlarged and icon islands match; when
switching to Pixel room zoom returns to 1, and switching back restores 2.


## 11. Wayland: multiple monitors (02.01.2027, v0.12.0)

`ThemeHost` now creates one `Layer` per monitor for the Wayland backend too:
a separate `Gtk.Window` + `WebView` bound to its Gdk monitor through
`gtk-layer-shell set_monitor()`, with its own `scale`, icons, workarea,
auto-pause and layer scale. `run/ready` is written only after all layers are
mapped. On Wayland the show/hide icons button gets a separate transparent
OVERLAY surface per monitor; it is hidden while the layer is paused or a
normal window overlaps the button, and restored when the desktop is free.

Wayland workarea: `Gdk.Monitor.get_workarea()` returns the whole monitor on
Cinnamon without subtracting the panel, so the adapter reads per-monitor
workareas from the XWayland root property `_GTK_WORKAREAS_D0`
(`adapters/x11lib.py: get_workareas()`), matches logical/physical coordinates
and falls back to Gdk.

Verified live on Cinnamon Wayland with two monitors (eDP-1 1920×1080 +
HDMI-1, logically 1920×1080):

- two `mintland-wall` layers with separate scenes; on both monitors Nemo icons
  and the theme's clouds around them are visible;
- live layer scale change on the second monitor (zoom 200% → 100%) redraws the
  scene at the new scale;
- per-monitor auto-pause: a maximized window on monitor 0 sets
  `pause[m0]=1` (monitor 1 keeps animating), after moving it to monitor 1
  `pause[m1]=1` and `pause[m0]=0`;
- Pixel room: buttons on both monitors; on the panel-equipped monitor the
  button stays above the panel (`y=940` at height 1080), on the other at the
  bottom edge (`y=980`); OVERLAY surfaces are created with correct global
  rectangles (`[1455,940,445,80]` and `[3375,980,445,80]`) and hidden when a
  normal window overlaps the button;
- hiding/showing Nemo icons through `org.Cinnamon.Eval` works on both
  monitors;
- X11 regression checked on the same machine (two layers, icons, scale).

Limitations: Wayland fractional scaling (125%/150%) and monitors with
different integer scales were not tested separately; monitor hotplug still
needs a layer restart; the KDE plugin still uses the primary monitor.


## 12. Wayland: fractional and mixed scaling (02.01.2027, v0.13.0)

On Wayland GTK3/WebKit use the integer `Gdk.Monitor.get_scale_factor()` (for
125% and 150% GDK reports 2), and that remains the protocol scale for
`icons`/`workarea`/buttons. But XWayland stores `_GTK_WORKAREAS_D0` in its own
global scale — the maximum integer scale among monitors. `WaylandPlatform.
workarea()` therefore converts the workarea from XWayland coordinates into the
layer's coordinates (`scale / xwayland_scale`), so the Pixel room button again
respects the panel on a monitor whose scale is below the global one (e.g. 100%
next to 200%). Switcher monitor labels on Wayland take the physical resolution
and system scale from `org.cinnamon.Muffin.DisplayConfig.GetCurrentState`
instead of `xrandr` under XWayland (where coordinates are scaled).

Verified live on Cinnamon Wayland (Muffin DisplayConfig temporary method; the
original 100%/100% configuration was restored):

- **eDP-1 125% + HDMI-1 200%**: GDK scale 2 on both, logical sizes 1536×864
  and 960×540; scene and icons on both monitors; Pixel room buttons: eDP
  above the panel (`y=744` logical, protocol `y=1488`), HDMI at the edge
  (`y=500` logical); OVERLAY rectangles `[1164,744,356,64]` and
  `[2310,500,178,32]`.
- **eDP-1 125% + HDMI-1 100%**: GDK scale 2 and 1; XWayland uses global scale
  2, HDMI layer scale 1; HDMI workarea is converted correctly, buttons above
  the panel on eDP and at the edge on HDMI; switcher labels: “eDP-1 ·
  1920×1080 · 125%”, “HDMI-1 · 1920×1080”.
- **eDP-1 150% + HDMI-1 100%**: eDP logical 1280×720; button above the panel
  (`overlay (1001,620,267,48)`); label “eDP-1 · 1920×1080 · 150%”.
- **Mixed 100% + 200%** (eDP-1 scale 1, HDMI-1 scale 2): auto-pause flips
  between `pause[m0]`/`pause[m1]` when moving a window; OVERLAY buttons exist
  on both monitors and are hidden under a window or while paused.


## 13. Monitor hotplug and layout changes (02.01.2027, v0.14.0)

`ThemeHost` rebuilds layers without restarting the process:

- subscribes to `Gdk.Display::monitor-added`, `monitor-removed` and
  `Gdk.Monitor::invalidate`;
- once a second compares the `(x, y, width, height, scale_factor)` signature of
  all monitors (`poll_monitors`) — on Wayland layout/scale changes do not
  always emit a Gdk signal;
- changes are debounced for 500 ms, then old layers/WebViews are destroyed
  (including per-layer OVERLAY buttons), new ones are created for the current
  layout, the icon provider receives the new geometry, and pages reload with
  the current theme and zoom;
- after new layers are `ready` on Wayland, layer windows are raised and then
  Nemo windows are raised above them (`org.Cinnamon.Eval`) so icons remain
  above the scene. Lowering the layer windows is not used because Muffin moves
  them under the background.

Verified live on Cinnamon Wayland (Muffin DisplayConfig, the same `themehost`
PID throughout, original 100%/100% configuration restored):

- disabling HDMI-1: `monitors: rebuild 1 (1920x1080+0+0)`, one layer remains,
  page reloads;
- re-enabling HDMI-1: `monitors: rebuild 2 (...)`, two layers, Meadow scene and
  the Opera icon visible on the new monitor, icons above the scene;
- live layout/scale change (eDP-1 125% + HDMI-1 100% → 100%/100%):
  `poll_monitors` detects the change, rebuild 2 with the new geometry/scale;
  scene and icons are restored.

The X11 path uses the same shared layer-rebuild mechanism via Gdk/RandR.


## 14. Autostart and tray (02.01.2027, v0.15.0)

The switcher footer now has a “Start at login” checkbox. It writes
`~/.config/autostart/mintland-autostart.desktop` with
`Exec=/usr/bin/mintland --autostart --tray` and `X-GNOME-Autostart-Delay=3`;
clearing the checkbox removes the file. With `--autostart` the app starts the
layer via `wall-on.sh` if it is not running; `--tray` starts without a visible
window. No `gsettings`/`dconf` — only the XDG autostart file.

The tray uses `XApp.StatusIcon` (Cinnamon/Mint), with
`AyatanaAppIndicator3` as fallback. Menu: “Open Mintland”, “Turn layer
on/off”, “Start at login” check, “Quit” (stops the layer). Closing the window
hides it to the tray; launching the app again shows it via the single-instance
socket.

Verified live on Cinnamon Wayland: the `org.x.StatusIcon.mintland` tray service
registers; `--tray` starts with no visible window; sending `activate` to
`switcher.sock` shows the window with the autostart checkbox (same process);
the autostart file is created with the right `Exec` and removed when disabled.


## 15. Front click-through layer (02.01.2027, v0.16.0)

The “Front layer” option (`settings.json: front_layer`, `control.json: front`)
creates an extra transparent layer per monitor above the icons and below
normal windows. Its input region is empty, so clicks, right-click on the
desktop and icon drag-and-drop pass through to Nemo/desktop. The layer receives
the same `icons` rectangles, theme, language and pause messages; new and moved
icons are picked up automatically. The demo page `prototype/front.html` draws
sparkles around icons and drifting motes. On Wayland it is
created after Nemo restarts (`run/nemo-ready` marker) and stays in the `BOTTOM`
layer; hotplug recreates it.

Verified live on Cinnamon Wayland (eDP-1 150%, 1280×720 logical): the layer is
created with the `mintland-front` namespace; screenshots with the layer on show
sparkles around icons and motes above icons; disabling destroys
the layer; live toggling works; creating/removing a test desktop file causes no
errors.

## 16. KDE plugin in a Wayland VM (02.01.2027, v0.16.0)

VM: Debian 13, Plasma 6.3.6, Wayland session (LightDM `user-session=plasma`,
kwin_wayland + plasmashell), QEMU virtio-vga. KWin Wayland in QEMU needed
`KWIN_DRM_USE_MODIFIERS=0` and `KWIN_DRM_DISABLE_TRIPLE_BUFFERING=1` (without
them KWin failed to create a framebuffer and the screen stayed black).

Verified: `org.mintland.wallpaper` renders `night.html` under Plasma icons
(`Test1.txt` icon and panel work); switching the theme to `pixelroom.html` via
`settings.json` applies live (6 FPS room, Icons: ON button); Folder View icon
positions align with the icon; auto-pause via `org.kde.taskmanager`: a
fullscreen XWayland window (`xmessage 1280x800`) logs
`Mintland wallpaper: pause=1`, closing it logs `pause=0`. Settings restored to
`night`, VM powered off.


## 17. Performance optimization, stage 1 (02.01.2027, v0.17.0)

- **Icons without processes:** `adapters/gio_desktop.py` reads
  `metadata::<prefix>-icon-position` and `metadata::monitor` via
  `Gio.File.query_info()` directly (CLI `gio info` kept as fallback);
  `gio mount -l` is cached for 10 s. Collecting 8 icons takes ~0.6–1 ms
  instead of spawning `gio info` processes on every poll.
- **Fast response:** while at least one main layer is not paused, icon
  positions are polled every 200 ms (2 s fallback when paused); new/removed
  desktop files are detected by `Gio.FileMonitor` (desktop directory and
  `desktop-metadata`) with a 60 ms debounce. Scene debounce is reduced from
  120 ms to 80 ms.
- **Window-state cache:** the Wayland adapter caches the window list
  (`cinnamon-list-windows`/D-Bus) for 1.2 s — one request for all monitors and
  button overlay checks; the X11 adapter caches active-window info similarly.
- **Front layer:** `front.html` uses pre-rendered sparkle sprites and draws
  only sparkles around icons and drifting motes (outline frames around icons
  were removed in v0.18.1), with no per-frame gradients or `shadowBlur`, at
  20 fps.

Verified live on Cinnamon Wayland (eDP-1 150%, single monitor): the scene and
front layer load without errors, desktop file create/delete is handled, and
`NemoIcons.collect()` returns the current list.


## 18. Performance optimization, stage 2 (02.01.2027, v0.18.0)

- **`night.html`:** the static sky and aurora buffer were already cached;
  now the moon with its halo and craters is rendered once into a DPR-aware
  sprite and each frame only does a `drawImage` with a slight scale pulse.
  Per-frame moon gradients/arcs are gone.
- **`flat.html` / `meadow.html` / `forest.html`:** adaptive WebGL canvas
  resolution. `frameMs` is sampled every 20 frames (with `readPixels` to
  synchronise); if frames stay slower than 27 ms, render scale steps down (to
  55% of max), and when frames are faster than 13 ms it recovers to max.
  Preview (`WALL=false`) and `?freeze=1` are excluded; field/noise textures
  and the forest tree layer (separate canvas with its own scale) are not
  recreated.
- **`paper/worldmap`:** the world is already baked into `base` and `display`;
  the full world rebuild delay after icon movement was increased from 320 to
  500 ms while icon islands/mask still update immediately.
- Verified: JS syntax of all changed themes via `node --check`; live Cinnamon
  Wayland theme switching meadow → night → beach → meadow → forest → worldmap
  → beach without `load-failed`/errors, scene and front layer load.


## 19. Fix for starting with Old map/Pixel room and README refresh (02.01.2027, v0.18.4)

- **`switcher.py`:** after `show_all()` (on first show and when restoring the
  window from the tray) the `Gtk.Stack` reset to the first page, Nature. When
  the app started with the Old map or Pixel room theme, the tab and the
  settings heading were correct but the theme cards showed Nature. The
  selected category is now restored after `show_all()`.
- **README.md / README.en.md:** refreshed the first four control-panel
  screenshots (new interface with font family/size selector and per-monitor
  layer scale); broadened the title and introduction to Linux desktops
  (Debian, Ubuntu, Linux Mint; Cinnamon, XFCE, MATE, KDE); clarified the
  front-layer description (sparkles and motes, no outlines) and added an
  appearance/font bullet.
- **Verified:** the switcher was launched in an isolated Xvfb 1440×900 for all
  categories and both languages; theme cards match the selected category and
  the screenshots are refreshed.


## 20. Wayland stage 5, part 1: generic wlroots adapter (02.01.2027, v0.19.0)

- **`adapters/wayland.py`:** Cinnamon specifics (`BOTTOM` scene, `org.Cinnamon.Eval`
  for raising Nemo and hiding icons, Muffin windows) are enabled only when
  `XDG_CURRENT_DESKTOP` is Cinnamon. On other wlroots compositors the scene
  goes to `BACKGROUND` (Nemo in `BOTTOM` stays above without a restart), the
  front layer goes to `BOTTOM` after Nemo; `org.Cinnamon.Eval` is not called
  and the OVERLAY icon-toggle button is not created.
- **`adapters/wayland_windows.py`:** auto-pause window providers: Sway
  (`swaymsg -t get_tree` — geometry, ≥92% threshold per monitor), Hyprland
  (`hyprctl -j clients/activewindow` — geometry), other wlroots (labwc, river,
  wayfire, etc.) — the `mintland-wlr-toplevel` helper via
  `zwlr_foreign_toplevel_management_v1` (activated/maximized/fullscreen/
  minimized states, output names; the protocol has no geometry, so pause
  follows maximized/fullscreen on all monitors).
- **`native/wayland/`:** vendored `wlr-foreign-toplevel-management` protocol
  (MIT, wlr-protocols) and `mintland-wlr-toplevel.c`; `debian/rules` builds
  the helper (Build-Depends: `libwayland-dev`, `pkg-config`) and installs it
  into `/usr/lib/mintland/bin/`.
- **`adapters/selection.py` and `wall-on.sh`/`start-layer.sh`/`wall-off.sh`:**
  Wayland detection no longer requires Cinnamon only: Cinnamon and wlroots
  compositors with Nemo are supported; `MINTLAND_DESKTOP=nemo` takes priority.
  KDE Plasma gets a hint about its native wallpaper plugin, GNOME gets a clear
  message that it has no `wlr-layer-shell`. On Cinnamon Nemo is restarted
  after the scene; on wlroots a running Nemo is left alone.
- **README:** clarified that the generic Nemo path is Linux X11 with any
  EWMH-compatible WM (not BSD/HelloSystem); added the Wayland support matrix
  (Cinnamon, wlroots + Nemo, KDE plugin, GNOME unsupported) and helper build
  instructions.
- **Verified:** nested headless labwc 0.9.3 (1280×720, Nemo Wayland): scene in
  `BACKGROUND` visible under icons, front layer created and loaded, helper
  returned windows, maximized window → `pause=1`, close → `pause=0`; nested
  Sway 1.11: provider returned `focused`, `rect` 1280×695 (≥92% coverage) and
  fullscreen 1280×720; Hyprland parser checked with mock JSON; unit checks of
  `detect_desktop` for Cinnamon, labwc, sway, Hyprland, KDE, GNOME; live
  Cinnamon Wayland regression of layer/front layer/tray/auto-pause.


## 21. Wayland stage 5, part 2: GNOME Shell extension (02.01.2027, v0.20.0)

- **`native/gnome/extension/mintland@smartor777.github.io`:** GNOME Shell 45+
  ESM extension (tested on 48.7). It launches `mintland-gnome-host.py` via
  `Meta.WaylandClient`, takes the scene windows, maximizes and places them on
  each monitor, hides them from the window list and overview, lowers them under
  DING windows (`Desktop Icons N`) and keeps the stacking order; hides the
  actors while the overview is shown. Auto-pause: from the focused window it
  computes ≥92% monitor coverage or maximized/fullscreen and writes
  `{"pause":[...],"workareas":[...]}` to `~/.cache/mintland/gnome-pause.json`.
- **`adapters/gnome.py` + `adapters/icons_gnome.py`:** `GnomePlatform` (a normal
  transparent window with an empty input region, no layer-shell,
  `supports_front_layer=False`), DING icons from `metadata::nautilus-icon-position`
  and the 120×106+4 grid over the work area (Home/Trash and files without saved
  coordinates). Front layer and icon-toggle button are disabled on GNOME.
- **`mintland-gnome-host.py`:** an `exec` wrapper for `themehost.py
  --backend wayland --desktop gnome` with `/usr/share/mintland` and
  `~/.cache/mintland` paths.
- **Scripts/selection:** `selection.py` detects GNOME Wayland as `gnome`;
  `wall-on.sh` writes the `gnome-on` marker and waits for `ready` (with a hint
  to enable the extension if it did not start); `wall-off.sh` removes the
  marker and the extension stops the process; `start-layer.sh` supports the
  marker.
- **Package:** the extension is installed into `/usr/share/gnome-shell/extensions/`,
  `mintland-gnome-host.py` into `/usr/lib/mintland/`, and Suggests gained
  `gnome-shell` and `gnome-shell-extension-desktop-icons-ng`.
- **Verified in a VM:** Debian 13 (trixie), GNOME Shell 48.7 Wayland, DING
  48.1, QEMU 1280×800. After enabling the extension (test dconf setup, not
  Mintland code) `wall-on.sh` → the extension launches the host → night/forest
  scene visible under Home/Trash/file icons, icons clickable (scene window has
  an empty input region), live theme switching works; fullscreen GTK window →
  `pause=1`, close → `pause=0`; `wall-off.sh` leaves no themehost process,
  `wall-on.sh` brings the scene back.
- **Limitations:** GNOME 45+ Wayland; the Mintland extension must be enabled
  (Extensions app / `gnome-shell-extension-prefs` or
  `gnome-extensions enable mintland@smartor777.github.io`) and DING installed; multi-monitor not tested; front layer/icon button
  disabled. Live Hyprland test and KDE/GNOME multi-monitor are next.


## 22. Wayland stage 5, part 3: multi-monitor for wlroots and the KDE plugin (03.01.2027, v0.21.0)

- **`native/wayland/`:** vendored `xdg-output-unstable-v1` (wayland-protocols);
  the `mintland-wlr-toplevel` helper prints
  `{"windows":[...],"outputs":[{"name","x","y","width","height"}]}` — `wl_output`
  + `zxdg_output_manager_v1` provide logical positions/sizes and output names.
- **`adapters/wayland_windows.py`:** shared helper state cache (windows +
  outputs) for 0.8 s; `wayland_outputs()`; `zwlr_foreign_toplevel` windows carry
  `outputs`.
- **`adapters/wayland.py`:** for generic wlroots, on a maximized/fullscreen
  active window the window outputs are matched against the layer monitor's
  logical geometry (`Gdk.Monitor.get_geometry()`); only the active window's
  monitor pauses; without output data all monitors pause (as before).
- **KDE Plasma:** `mintland-kde-helper.py` selects the screen containment by
  `lastScreen`/`screenIndex` (QML passes the index from `Qt.application.screens`
  and `Screen.name`/virtualX/Y); `grid_cells`/`plasma_icons` use that
  containment. Multi-monitor configs get their own icon positions and Folder
  View grid per screen.
- **Verified:** nested labwc 0.9.3 with two headless outputs (1280×720 each,
  `WLR_HEADLESS_OUTPUTS=2`): helper reports HEADLESS-1 (1280,0) and HEADLESS-2
  (0,0); night theme on two layers; a maximized GTK window on output 0 gives
  `pause[m0]=1` while `m1` stays active. KDE helper: a synthetic appletsrc with
  two desktop containments (`lastScreen=0/1`) and different `positions=`
  returns different rectangles for screens 0 and 1. KDE VM (Debian 13, Plasma
  6.3.6 Wayland, 1280×800): after installing 0.21.0, single-monitor plugin
  renders night under the Test1.txt icon with no plugin errors.
