# Нативные интеграции Mintland для XFCE, MATE и KDE

Цель — не зависеть от Nemo на X11: сцена должна жить под штатными иконками
рабочего стола конкретного окружения.

## Что проверено

Тесты — в QEMU/KVM VM (Debian 13.8 с установленными XFCE/MATE/KDE Plasma и
пакетами, собранными из исходников соответствующих версий).

| Компонент | Тип | Результат |
|---|---|---|
| KDE Plasma 6.3.6 (X11) | нативный плагин обоев (`WallpaperItem` + QtWebEngine) | ✅ плагин рисует `night.html` и `pixelroom.html` под иконками Plasma; тема/параметры/язык применяются на лету; позиции иконок и авто-пауза работают; настройки плагина открываются |
| XFCE / xfdesktop 4.20.1 (Debian 13; Mint 27 `4.20.1-1ubuntu3+mint27`; Ubuntu 26.04) | патч `xfdesktop-4.20-transparent-background.patch` | ✅ сцена под штатными иконками xfdesktop, панель и меню работают; после `wall-off.sh` обои восстанавливаются |
| XFCE / xfdesktop 4.18.1 (Ubuntu 24.04 / Mint 22 `4.18.1-1build3`) | патч `xfdesktop-4.18-transparent-background.patch` | ✅ собрано и проверено в VM: сцена под иконками, после `wall-off.sh` обои восстанавливаются |
| MATE / Caja 1.26.4 (Debian 13; Mint 27 `1.26.4+mint1+mint27`) | патч `caja-1.26-transparent-background.patch` | ✅ сцена под иконками Caja; после `wall-off.sh` обои восстанавливаются |
| MATE / Caja 1.26.0 (Ubuntu 24.04 / Mint 22 `1.26.0-1ubuntu1`) | тот же патч `caja-1.26-transparent-background.patch` | ✅ собрано и проверено в VM: сцена под иконками, после `wall-off.sh` обои восстанавливаются |

## Протокол для патчей XFCE/MATE

У xfdesktop и Caja нет API плагинов для фона рабочего стола: они рисуют обои
и иконки в одном непрозрачном окне. Патч делает окно рабочего стола RGBA
(при включённом композиторе) и прозрачным, пока активен слой Mintland:

1. `themehost.py` при старте X11-слоя ставит на корневое окно свойство
   `_MINTLAND_LAYER` (см. `adapters/x11lib.py: set_layer_property`), при
   остановке удаляет его.
2. Патченный xfdesktop/Caja при старте выставляет на корневое окно
   свойство-возможность `_MINTLAND_DESKTOP_TRANSPARENT`.
3. Патченный менеджер раз в 250 мс проверяет `_MINTLAND_LAYER`; пока оно
   есть — очищает фон в прозрачный цвет и оставляет только иконки; когда
   свойство снято — снова рисует обычные обои.
4. `wall-on.sh`/`start-layer.sh` проверяют `_MINTLAND_DESKTOP_TRANSPARENT`:
   если xfdesktop/Caja не патчен, запуск Mintland отклоняется с подсказкой
   (или можно использовать Nemo).

### Сборка патча xfdesktop

Подходит любой из патчей:
`xfdesktop-4.20-transparent-background.patch` для 4.20.x (Debian 13, Mint 27 /
Ubuntu 26.04) или `xfdesktop-4.18-transparent-background.patch` для 4.18.x
(Ubuntu 24.04 / Mint 22).

```bash
sudo apt-get install build-essential debhelper devscripts
sudo apt-get build-dep -y xfdesktop4
cd /tmp && apt-get source xfdesktop4
cd xfdesktop4-*            # версия из вашего дистрибутива
patch -p1 < /path/to/native/xfce/xfdesktop-4.20-transparent-background.patch
# для 4.18.x:
# patch -p1 < /path/to/native/xfce/xfdesktop-4.18-transparent-background.patch
dpkg-buildpackage -b -us -uc
sudo apt install ../xfdesktop4_*.deb ../xfdesktop4-data_*.deb
```

Для Mint/Ubuntu с включёнными исходниками (`deb-src`) то же самое работает
после `apt-get source xfdesktop4` (пакеты Mint 27 и Ubuntu 24.04 проверены
сборкой и запуском в VM).

### Сборка патча Caja

Один патч `caja-1.26-transparent-background.patch` применяется и к Caja
1.26.0 (Ubuntu 24.04 / Mint 22), и к 1.26.4 (Debian 13, Mint 27).

```bash
sudo apt-get build-dep -y caja
cd /tmp && apt-get source caja
cd caja-1.26.*
patch -p1 < /path/to/native/mate/caja-1.26-transparent-background.patch
dpkg-buildpackage -b -us -uc
sudo apt install ../caja_*.deb ../caja-common_*.deb ../libcaja-extension1_*.deb
```

## KDE Plasma: плагин обоев

Файлы:

- `native/kde/org.mintland.wallpaper/` — KPackage-плагин Plasma 6:
  `metadata.json`, `contents/ui/main.qml`, `contents/ui/config.qml`,
  `contents/config/main.xml`;
- `native/kde/mintland-kde-helper.py` — поставщик JSON-состояния для QML
  (тема/параметры/язык из `~/.config/mintland/settings.json`, позиции
  иконок Plasma, рабочая область).

Пакет `.deb` уже ставит плагин в
`/usr/share/plasma/wallpapers/org.mintland.wallpaper` и helper в
`/usr/lib/mintland/mintland-kde-helper.py`. После установки выберите
**Mintland** в «Настройках рабочего стола и обоев» Plasma (или пропишите
`wallpaperplugin=org.mintland.wallpaper` в секции `[Containments][1]` файла
`~/.config/plasma-org.kde.plasma.desktop-appletsrc`).

Для Plasma 6 нужен QML-модуль QtWebEngine (`qml6-module-qtwebengine` в
Debian/Ubuntu/Mint; в пакете Mintland он в `Suggests`). Плагин использует
штатные модули `org.kde.plasma.plasma5support` и `org.kde.taskmanager`,
входящие в `plasma-workspace`.

Ручная установка из репозитория (если пакет не ставился):

```bash
sudo apt install qml6-module-qtwebengine
sudo mkdir -p /usr/share/plasma/wallpapers /usr/lib/mintland
sudo cp -r native/kde/org.mintland.wallpaper /usr/share/plasma/wallpapers/
sudo cp native/kde/mintland-kde-helper.py /usr/lib/mintland/
sudo cp -r adapters /usr/lib/mintland/
sudo chmod 755 /usr/lib/mintland/mintland-kde-helper.py
systemctl --user restart plasma-plasmashell.service
```

Что умеет плагин:

- **Тема, параметры и язык** читаются из `~/.config/mintland/settings.json`
  (его ведёт приложение Mintland) и подхватываются на лету: переключение
  темы перезагружает страницу, изменение ползунков приходит сообщением
  `settings`, язык — `lang`. В настройках плагина Plasma есть пояснение и
  кнопка «Open Mintland settings…».
- **Позиции иконок Plasma:** helper читает `positions=` из
  `plasma-org.kde.plasma.desktop-appletsrc` (`[Containments][N][General]`,
  `sortMode=-1`). Если ручных позиций ещё нет (свежий стол или сортировка),
  раскладывает иконки по штатной сетке Folder View с учётом `iconSize`,
  `labelWidth`, `textLines` и `arrangement`. Учитываются `scale`/HiDPI и
  `workarea` (без панели; через `_NET_WORKAREA`, иначе весь экран).
- **Авто-пауза:** вычисляется в QML по модели окон Plasma
  (`org.kde.taskmanager`, `activeTask`): полноэкранное/развёрнутое окно или
  окно, перекрывающее ≥ 92% экрана, ставит сцену на паузу; работает без
  KWin-скриптов и D-Bus-демона. Проверено на X11 в VM; Wayland использует
  тот же путь `TasksModel` (отдельно в VM не проверялся).
- **Примечание:** кнопка «показать/скрыть иконки» тем (например, в
  «Пиксельной комнате») в KDE не управляет иконками Plasma — ими владеет
  plasmashell; сообщения `toggle-icons` плагин игнорирует.
- **Wayland-VM (Debian 13, Plasma 6.3.6):** плагин проверен и в Wayland-сессии
  (`night.html`, `pixelroom.html`, позиции иконок Folder View, авто-пауза
  `pause=1/0` через `org.kde.taskmanager`). В QEMU с virtio-vga для KWin
  Wayland нужны `KWIN_DRM_USE_MODIFIERS=0` и
  `KWIN_DRM_DISABLE_TRIPLE_BUFFERING=1`.

Проверено в VM Debian 13.8 / Plasma 6.3.6 (X11): загрузка `night.html` и
`pixelroom.html`, смена темы и параметров на лету, передача позиций иконок
(включая автосетку и ручные позиции), пауза при полноэкранном окне
(сцена замирает), `workarea` 1280×760 при панели 40 px, страница настроек
плагина. WebGL-темы (например, «Пляж») в QEMU без GPU упираются в
блокировку WebGL2 в QtWebEngine; на машине с нормальным GPU они работают.

## Ограничения нативных интеграций

- Патчи XFCE/MATE требуют композитора (xfwm4/Marco с compositing; в Debian 13
  и Mint включён по умолчанию). Проверка идёт по свойству `_MINTLAND_LAYER`
  на корневом окне X11.
- KDE-плагин требует Plasma 6 и `qml6-module-qtwebengine`; проверен в VM на
  X11 и Wayland. В QEMU без GPU QtWebEngine блокирует WebGL2 — проверяйте WebGL-темы
  на реальном GPU.
- Авто-пауза и кнопка «показать/скрыть иконки» для xfdesktop/Caja используют
  тот же `X11WindowDesktop`-адаптер, что и Nemo; в KDE авто-пауза своя (через
  `org.kde.taskmanager`), а кнопка иконок недоступна (иконками управляет
  Plasma).
- На X11 несколько мониторов проверены в VM (два RandR-монитора) на
  патченных xfdesktop и Caja: по слою на монитор, отдельные workarea и
  авто-пауза, обои восстанавливаются после `wall-off.sh`; для Caja
  проверены иконки на втором мониторе. KDE-плагин и динамическое
  подключение мониторов на лету отдельно не проверялись.

## native/wayland — универсальный wlroots-помощник

В `native/wayland/` лежит вендоренный протокол
`wlr-foreign-toplevel-management-unstable-v1` (MIT, wlr-protocols) и
`mintland-wlr-toplevel.c` — helper для авто-паузы на wlroots-композиторах
(labwc, river, wayfire и др.), где нет `swaymsg`/`hyprctl`. Пакет собирает
его в `/usr/lib/mintland/bin/mintland-wlr-toplevel`; для сборки из исходников
нужен `libwayland-dev` (см. `native/wayland/README.md`). На Cinnamon он не
используется (там окна берутся из `org.cinnamon.Muffin.Debug.ListWindows`).


## native/gnome — расширение GNOME Shell (экспериментально)

`native/gnome/extension/mintland@smartor777.github.io` — расширение GNOME
Shell 45+ (проверено на Debian 13 / GNOME 48.7 Wayland с Desktop Icons NG
48.1). Пакет ставит его в `/usr/share/gnome-shell/extensions/`; пользователь
включает расширение **Mintland** в приложении «Расширения». Подробности,
архитектура и ограничения — в [`gnome/README.md`](gnome/README.md).
