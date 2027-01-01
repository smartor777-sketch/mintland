// Настройки плагина обоев Mintland.
// Тема, параметры и язык хранятся в приложении Mintland
// (~/.config/mintland/settings.json) и применяются плагином на лету,
// поэтому здесь — пояснение и кнопка запуска приложения.

import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components 3.0 as PlasmaComponents3
import org.kde.plasma.plasma5support as P5

Kirigami.FormLayout {
    id: root

    twinFormLayouts: parentLayout

    PlasmaComponents3.Label {
        Layout.maximumWidth: Kirigami.Units.gridUnit * 28
        wrapMode: Text.Wrap
        text: i18n("The theme, its parameters and the interface language are configured in the Mintland app. Changes are applied to the wallpaper immediately.")
    }

    PlasmaComponents3.Button {
        text: i18n("Open Mintland settings…")
        icon.name: "configure"
        onClicked: {
            launcher.connectedSources = ["mintland"]
            launcherReset.restart()
        }
    }

    P5.DataSource {
        id: launcher
        engine: "executable"
    }

    Timer {
        id: launcherReset
        interval: 1000
        onTriggered: launcher.connectedSources = []
    }
}
