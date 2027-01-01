// native/kde/org.mintland.wallpaper — нативный плагин обоев Plasma.
//
// Plasma сам рисует иконки рабочего стола поверх этого WallpaperItem,
// поэтому Nemo не нужен: сцена живёт внутри plasmashell.
// Прототип: фиксированная тема flat.html из установленного пакета.
// Следующий шаг — настройки темы/параметров через configuration.

import QtQuick
import QtWebEngine
import org.kde.plasma.plasmoid 2.0

WallpaperItem {
    id: root

    readonly property string sceneUrl:
        "file:///usr/share/mintland/prototype/flat.html?wallpaper=1"

    WebEngineView {
        id: view
        anchors.fill: parent
        url: root.sceneUrl

        settings.localContentCanAccessFileUrls: true
        settings.localContentCanAccessRemoteUrls: false
        settings.javascriptCanAccessClipboard: false

        onLoadingChanged: function(loadRequest) {
            if (loadRequest.status === WebEngineView.LoadFailedStatus) {
                console.warn("Mintland wallpaper: load failed", loadRequest.errorString, loadRequest.url)
            }
        }
    }
}
