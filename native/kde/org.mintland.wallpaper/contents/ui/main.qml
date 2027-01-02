// native/kde/org.mintland.wallpaper — нативный плагин обоев Plasma.
//
// Plasma сам рисует иконки рабочего стола поверх этого WallpaperItem,
// поэтому Nemo не нужен. Данные (тема, параметры, позиции иконок,
// workarea) поставляет mintland-kde-helper.py через
// Plasma5Support.DataSource (engine "executable").
//
// Настройки темы берутся из ~/.config/mintland/settings.json — меняются
// в штатном переключателе Mintland и подхватываются плагином на лету.
// Авто-пауза считается здесь же по модели окон Plasma (org.kde.taskmanager):
// она работает одинаково в X11 и Wayland.

import QtQuick
import QtQuick.Window
import QtWebEngine
import org.kde.plasma.plasmoid 2.0
import org.kde.plasma.plasma5support as P5
import org.kde.taskmanager as TaskManager

WallpaperItem {
    id: root

    readonly property string helperPath: "/usr/lib/mintland/mintland-kde-helper.py"
    readonly property int screenW: Screen.width > 0 ? Screen.width : width
    readonly property int screenH: Screen.height > 0 ? Screen.height : height
    readonly property real screenScale: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
    readonly property int screenVX: Screen.virtualX
    readonly property int screenVY: Screen.virtualY
    readonly property int screenIndex: {
        let screens = Qt.application.screens || [];
        for (let i = 0; i < screens.length; ++i) {
            if (screens[i].name === Screen.name &&
                    screens[i].virtualX === Screen.virtualX &&
                    screens[i].virtualY === Screen.virtualY)
                return i;
        }
        return 0;
    }
    readonly property string helperCommand: "python3 " + root.helperPath +
        " " + root.screenW + " " + root.screenH + " " + root.screenScale +
        " " + root.screenVX + " " + root.screenVY + " " + root.screenIndex

    property var info: null
    property bool pageReady: false
    property bool autoPaused: false
    property string sceneUrl: ""
    property var sent: ({})

    function parseInfo(data) {
        if (!data) return null
        var raw = data.stdout
        if (raw === undefined) raw = data["stdout"]
        if (!raw) return null
        try {
            return JSON.parse(String(raw).trim())
        } catch (e) {
            console.warn("Mintland wallpaper: helper parse error", e)
            return null
        }
    }

    function handleInfo(data) {
        var next = parseInfo(data)
        if (!next || !next.html_path) return
        var wasUrl = root.sceneUrl
        var url = encodeURI("file://" + next.html_path + "?wallpaper=1")
        root.info = next
        if (url !== wasUrl) {
            root.sceneUrl = url
            root.pageReady = false
            root.sent = ({})
            return
        }
        root.sendAll()
    }

    function sendMsg(key, obj) {
        if (!root.pageReady || !root.info) return
        var s = JSON.stringify(obj)
        if (root.sent[key] === s) return
        root.sent[key] = s
        view.runJavaScript("window.__mintlandRecv(" + JSON.stringify(s) + ")")
    }

    function sendAll() {
        if (!root.pageReady || !root.info) return
        var info = root.info
        var scale = info.scale || 1
        var icons = (info.icons || []).map(function(r) {
            return [Math.round(r[0] * scale), Math.round(r[1] * scale),
                    Math.round(r[2] * scale), Math.round(r[3] * scale)]
        })
        sendMsg("settings", {t: "settings", v: info.params || {}})
        sendMsg("lang", {t: "lang", v: info.lang || "en"})
        sendMsg("workarea", {t: "workarea", v: info.workarea || []})
        sendMsg("icons", {t: "icons", vis: true, r: icons, s: scale})
        sendMsg("pause", {t: "pause", v: root.autoPaused})
    }

    function computePaused() {
        if (!taskModel.activeTask || !taskModel.activeTask.valid)
            return false
        var idx = taskModel.activeTask
        if (!taskModel.data(idx, TaskManager.AbstractTasksModel.IsWindow))
            return false
        if (taskModel.data(idx, TaskManager.AbstractTasksModel.IsMinimized) ||
                taskModel.data(idx, TaskManager.AbstractTasksModel.IsHidden))
            return false
        if (taskModel.data(idx, TaskManager.AbstractTasksModel.IsFullScreen) ||
                taskModel.data(idx, TaskManager.AbstractTasksModel.IsMaximized))
            return true
        var g = taskModel.data(idx, TaskManager.AbstractTasksModel.Geometry)
        if (!g || g.width <= 0 || g.height <= 0)
            return false
        var mx = root.screenVX, my = root.screenVY
        var mw = root.screenW, mh = root.screenH
        if (mw <= 0 || mh <= 0)
            return false
        var ox = Math.max(0, Math.min(g.x + g.width, mx + mw) - Math.max(g.x, mx))
        var oy = Math.max(0, Math.min(g.y + g.height, my + mh) - Math.max(g.y, my))
        return (ox * oy) * 100 >= (mw * mh) * 92
    }

    function updatePause() {
        var now = computePaused()
        if (now === root.autoPaused)
            return
        root.autoPaused = now
        console.log("Mintland wallpaper: pause=" + (now ? "1" : "0"))
        root.sendMsg("pause", {t: "pause", v: now})
    }

    function onPageMessage(text) {
        if (text === "ready") {
            root.pageReady = true
            root.sent = ({})
            root.sendAll()
            return
        }
        // button / toggle-icons: на KDE иконки рисует plasmashell,
        // поэтому скрытие иконок из плагина не выполняется.
    }

    P5.DataSource {
        id: helper
        engine: "executable"
        connectedSources: [root.helperCommand]
        interval: 2000
        onNewData: function(sourceName, data) {
            root.handleInfo(data)
        }
    }

    TaskManager.TasksModel {
        id: taskModel
        screenGeometry: Qt.rect(root.screenVX, root.screenVY,
                                root.screenW, root.screenH)
        sortMode: TaskManager.TasksModel.SortDisabled
        groupMode: TaskManager.TasksModel.GroupDisabled
        filterByVirtualDesktop: true
        filterByActivity: true
        filterByScreen: true
        filterHidden: false
        separateLaunchers: false
        onActiveTaskChanged: root.updatePause()
        onDataChanged: root.updatePause()
        onCountChanged: root.updatePause()
    }

    // Страховка на случай, если модель окон не прислала dataChanged
    // (например, при смене состояния максимизации во время анимации).
    Timer {
        interval: 500
        repeat: true
        running: true
        onTriggered: root.updatePause()
    }

    WebEngineView {
        id: view
        anchors.fill: parent
        url: root.sceneUrl

        settings.localContentCanAccessFileUrls: true
        settings.localContentCanAccessRemoteUrls: true
        settings.javascriptCanAccessClipboard: false

        onJavaScriptConsoleMessage: function(level, message, lineNumber, sourceID) {
            if (message && message.indexOf("MINTLAND_MSG:") === 0) {
                root.onPageMessage(message.substring(13))
            }
        }
        onLoadingChanged: function(loadRequest) {
            if (loadRequest.status === WebEngineView.LoadFailedStatus) {
                console.warn("Mintland wallpaper: load failed",
                             loadRequest.errorString, loadRequest.url)
            }
        }
    }
}
