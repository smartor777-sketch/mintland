// Mintland GNOME Shell extension (experimental, GNOME 45+).
//
// GNOME/Mutter не поддерживает wlr-layer-shell. Расширение запускает
// mintland-gnome-host.py через Meta.WaylandClient (как DING запускает свой
// Gtk-процесс), переводит окна сцены в режим «обоев под иконками DING»
// (максимизирует на мониторе, опускает вниз, скрывает из списка окон и
// обзора) и пишет флаги авто-паузы по мониторам в кэш Mintland.
//
// Включение сцены: файл ~/.cache/mintland/gnome-on (его создаёт wall-on.sh);
// выключение — файл удаляется wall-off.sh. Расширение само следит за файлом
// и запускает/останавливает процесс.

import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const CACHE_DIR = GLib.build_filenamev([GLib.get_user_cache_dir(), 'mintland']);
const MARKER_FILE = GLib.build_filenamev([CACHE_DIR, 'gnome-on']);
const PAUSE_FILE = GLib.build_filenamev([CACHE_DIR, 'gnome-pause.json']);
const HOST_CANDIDATES = [
    GLib.getenv('MINTLAND_GNOME_HOST'),
    '/usr/lib/mintland/mintland-gnome-host.py',
].filter(p => !!p);

function fileExists(path) {
    return GLib.file_test(path, GLib.FileTest.EXISTS);
}

function hostPath() {
    for (const p of HOST_CANDIDATES) {
        if (fileExists(p))
            return p;
    }
    return null;
}

class MintlandClient {
    constructor() {
        this._subprocess = null;
        this._waylandClient = null;
        this._launcher = null;
        this.processRunning = false;
    }

    spawn() {
        const host = hostPath();
        if (!host)
            return false;
        try {
            const launcher = new Gio.SubprocessLauncher({
                flags: Gio.SubprocessFlags.STDOUT_SILENCE |
                       Gio.SubprocessFlags.STDERR_SILENCE,
            });
            try {
                this._waylandClient = Meta.WaylandClient.new(launcher);
            } catch (e) {
                this._waylandClient = Meta.WaylandClient.new(global.context, launcher);
            }
            const argv = ['/usr/bin/python3', host];
            this._subprocess = this._waylandClient.spawnv(global.display, argv);
            if (launcher.close)
                launcher.close();
            this._launcher = null;
            if (!this._subprocess) {
                this._waylandClient = null;
                return false;
            }
            this.processRunning = true;
            const proc = this._subprocess;
            proc.wait_async(null, (obj, res) => {
                try {
                    obj.wait_finish(res);
                } catch (e) {
                    // ignore
                }
                if (this._subprocess === proc) {
                    this._subprocess = null;
                    this._waylandClient = null;
                    this.processRunning = false;
                }
            });
            return true;
        } catch (e) {
            console.error(`Mintland: cannot launch host: ${e.message}`);
            try {
                if (this._launcher)
                    this._launcher.close();
            } catch (_) {}
            this._launcher = null;
            this._waylandClient = null;
            this._subprocess = null;
            this.processRunning = false;
            return false;
        }
    }

    owns_window(window) {
        if (!this._waylandClient || !this.processRunning)
            return false;
        try {
            return this._waylandClient.owns_window(window);
        } catch (e) {
            return false;
        }
    }

    hide_from_window_list(window) {
        if (!this._waylandClient || !this.processRunning)
            return;
        try {
            this._waylandClient.hide_from_window_list(window);
        } catch (e) {
            // ignore
        }
    }

    stop() {
        const proc = this._subprocess;
        this._subprocess = null;
        this._waylandClient = null;
        this.processRunning = false;
        if (!proc)
            return;
        try {
            const id = proc.get_identifier();
            if (id)
                GLib.spawn_command_line_sync(`kill -TERM ${id}`);
        } catch (e) {
            // ignore
        }
        GLib.timeout_add(GLib.PRIORITY_DEFAULT, 400, () => {
            try {
                proc.force_exit();
            } catch (e) {
                // already exited
            }
            return GLib.SOURCE_REMOVE;
        });
    }
}

export default class MintlandExtension extends Extension {
    enable() {
        this._client = new MintlandClient();
        this._windows = new Map();
        this._lastSpawn = 0;
        this._lastPauseJson = null;
        this._visible = true;

        GLib.mkdir_with_parents(CACHE_DIR, 0o755);

        this._pollId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 300, () => {
            this._poll();
            return true;
        });
        this._pauseId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 500, () => {
            this._updatePause();
            return true;
        });
        this._mapId = global.window_manager.connect_after('map', (_wm, actor) => {
            this._onMap(actor);
        });
        this._restackId = global.display.connect('restacked', () => {
            this._fixStacking();
        });
        this._focusId = global.display.connect('notify::focus-window', () => {
            this._updatePause();
        });
        this._workspaceId = global.workspace_manager.connect(
            'active-workspace-changed', () => {
                this._syncWorkspace();
                this._updatePause();
            });
        this._monitorsId = Main.layoutManager.connect('monitors-changed', () => {
            this._fixPositions();
            this._updatePause();
        });
        this._overviewShowId = Main.overview.connect('showing', () => {
            this._setVisible(false);
        });
        this._overviewHideId = Main.overview.connect('hiding', () => {
            this._setVisible(true);
        });
        this._poll();
    }

    disable() {
        if (this._pollId) {
            GLib.source_remove(this._pollId);
            this._pollId = 0;
        }
        if (this._pauseId) {
            GLib.source_remove(this._pauseId);
            this._pauseId = 0;
        }
        for (const [owner, id] of [
            [global.window_manager, this._mapId],
            [global.display, this._restackId],
            [global.display, this._focusId],
            [global.workspace_manager, this._workspaceId],
            [Main.layoutManager, this._monitorsId],
            [Main.overview, this._overviewShowId],
            [Main.overview, this._overviewHideId],
        ]) {
            if (id) {
                try {
                    owner.disconnect(id);
                } catch (e) {
                    // ignore
                }
            }
        }
        this._mapId = this._restackId = this._focusId = 0;
        this._workspaceId = this._monitorsId = 0;
        this._overviewShowId = this._overviewHideId = 0;
        this._stopClient();
        try {
            GLib.unlink(PAUSE_FILE);
        } catch (e) {
            // ignore
        }
        this._windows.clear();
        this._client = null;
    }

    _poll() {
        if (!this._client)
            return;
        if (fileExists(MARKER_FILE)) {
            if (!this._client.processRunning) {
                const now = GLib.get_monotonic_time();
                if (now - this._lastSpawn > 1000000) {
                    this._lastSpawn = now;
                    if (this._client.spawn())
                        console.log('Mintland GNOME: host started');
                }
            }
        } else if (this._client.processRunning) {
            this._stopClient();
        }
        if (this._client.processRunning)
            this._updatePause();
        else if (this._lastPauseJson !== null) {
            this._lastPauseJson = null;
            try {
                GLib.unlink(PAUSE_FILE);
            } catch (e) {
                // ignore
            }
        }
    }

    _stopClient() {
        if (this._client)
            this._client.stop();
        this._windows.clear();
        this._lastPauseJson = null;
        try {
            GLib.unlink(PAUSE_FILE);
        } catch (e) {
            // ignore
        }
    }

    _onMap(actor) {
        if (!this._client || !this._client.processRunning)
            return;
        let window;
        try {
            window = actor.get_meta_window();
        } catch (e) {
            return;
        }
        if (!window || this._windows.has(window))
            return;
        if (!this._client.owns_window(window))
            return;
        if (window.get_window_type() !== Meta.WindowType.NORMAL)
            return;

        this._client.hide_from_window_list(window);

        let monitorIndex = window.get_monitor();
        try {
            const title = window.get_title() || '';
            const m = title.match(/^Mintland Desktop (\d+)/);
            if (m)
                monitorIndex = Math.max(0, parseInt(m[1], 10) - 1);
        } catch (e) {
            // ignore
        }
        const entry = {actor, monitorIndex};
        this._windows.set(window, entry);
        console.log(`Mintland GNOME: managed window monitor=${monitorIndex}`);

        window.connect('raised', () => {
            try {
                window.lower();
            } catch (e) {
                // ignore
            }
            this._fixStacking();
        });
        window.connect('unmanaged', () => {
            this._windows.delete(window);
        });

        try {
            window.maximize(Meta.MaximizeFlags.BOTH);
        } catch (e) {
            // ignore
        }
        this._placeWindow(window, entry);
        this._syncWorkspace();
        try {
            window.lower();
        } catch (e) {
            // ignore
        }
        this._fixStacking();
        if (!this._visible)
            this._setActorVisible(entry.actor, false);
    }

    _placeWindow(window, entry) {
        const monitors = Main.layoutManager.monitors;
        let idx = entry.monitorIndex;
        if (!(idx >= 0 && idx < monitors.length))
            idx = 0;
        const m = monitors[idx];
        if (!m)
            return;
        try {
            window.move_frame(true, m.x, m.y);
        } catch (e) {
            // ignore
        }
        try {
            window.maximize(Meta.MaximizeFlags.BOTH);
        } catch (e) {
            // ignore
        }
    }

    _fixPositions() {
        for (const [window, entry] of this._windows)
            this._placeWindow(window, entry);
        this._fixStacking();
    }

    _syncWorkspace() {
        const active = global.workspace_manager.get_active_workspace();
        if (!active)
            return;
        for (const window of this._windows.keys()) {
            try {
                if (!window.located_on_workspace(active))
                    window.change_workspace(active);
            } catch (e) {
                // ignore
            }
        }
    }

    _findDingWindows() {
        const out = [];
        try {
            for (const w of global.display.list_all_windows()) {
                const title = w.get_title() || '';
                if (title.startsWith('Desktop Icons '))
                    out.push(w);
            }
        } catch (e) {
            // ignore
        }
        return out;
    }

    _fixStacking() {
        if (!this._windows.size)
            return;
        const dings = this._findDingWindows();
        for (const window of this._windows.keys()) {
            let target = dings.length ? dings[0] : null;
            if (!target) {
                try {
                    window.lower();
                } catch (e) {
                    // ignore
                }
                continue;
            }
            try {
                const sorted = global.display.sort_windows_by_stacking(
                    [window, target]);
                if (sorted[sorted.length - 1] === window)
                    window.lower();
            } catch (e) {
                // ignore
            }
        }
    }

    _setActorVisible(actor, visible) {
        if (!actor)
            return;
        try {
            if (visible)
                actor.show();
            else
                actor.hide();
        } catch (e) {
            // ignore
        }
    }

    _setVisible(visible) {
        this._visible = visible;
        for (const entry of this._windows.values())
            this._setActorVisible(entry.actor, visible);
    }

    _updatePause() {
        if (!this._client || !this._client.processRunning)
            return;
        const monitors = Main.layoutManager.monitors || [];
        const flags = monitors.map(() => false);
        let active = null;
        try {
            active = global.display.get_focus_window();
        } catch (e) {
            active = null;
        }
        if (active && !this._windows.has(active)) {
            const type = active.get_window_type();
            if (type === Meta.WindowType.NORMAL ||
                type === Meta.WindowType.DIALOG ||
                type === Meta.WindowType.MODAL_DIALOG) {
                let r = null;
                try {
                    r = active.get_frame_rect();
                } catch (e) {
                    r = null;
                }
                if (r) {
                    let maximized = false;
                    let fullscreen = false;
                    try {
                        maximized = active.get_maximized() !== 0;
                    } catch (e) {
                        // ignore
                    }
                    try {
                        fullscreen = active.is_fullscreen();
                    } catch (e) {
                        // ignore
                    }
                    for (let i = 0; i < monitors.length; i++) {
                        const m = monitors[i];
                        const ox = Math.max(0, Math.min(r.x + r.width, m.x + m.width) -
                            Math.max(r.x, m.x));
                        const oy = Math.max(0, Math.min(r.y + r.height, m.y + m.height) -
                            Math.max(r.y, m.y));
                        if (ox * oy * 100 >= m.width * m.height * 92 ||
                            ((maximized || fullscreen) && ox > 0 && oy > 0))
                            flags[i] = true;
                    }
                }
            }
        }
        const workareas = [];
        try {
            const ws = global.workspace_manager.get_active_workspace();
            for (let i = 0; i < monitors.length; i++) {
                let wa = ws.get_work_area_for_monitor(i);
                if (wa)
                    workareas.push([wa.x, wa.y, wa.width, wa.height]);
            }
        } catch (e) {
            // ignore
        }
        const json = JSON.stringify({pause: flags, workareas});
        if (json === this._lastPauseJson)
            return;
        this._lastPauseJson = json;
        try {
            GLib.mkdir_with_parents(CACHE_DIR, 0o755);
            GLib.file_set_contents(PAUSE_FILE, json);
        } catch (e) {
            // ignore
        }
    }
}
