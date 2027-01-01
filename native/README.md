# Нативные интеграции Mintland для XFCE, MATE и KDE

Цель — не зависеть от Nemo на X11: сцена должна жить под штатными иконками
рабочего стола конкретного окружения.

## Что уже сделано и проверено (01.01.2027)

Проверено на Debian 13.8 в QEMU/KVM (скриншоты и логи —
`/home/alex/vm/mintland/`).

| Компонент | Тип | Результат на Debian 13.8 |
|---|---|---|
| XFCE 4.20 / xfdesktop 4.20.1 | патч к xfdesktop | ✅ сцена под штатными иконками xfdesktop, панель и меню работают; после `wall-off.sh` обои восстанавливаются |
| MATE 1.26 / Caja 1.26.4 | патч к Caja | ✅ сцена под штатными иконками Caja; после `wall-off.sh` обои восстанавливаются |
| KDE Plasma 6.3.6 | нативный плагин обоев Plasma (`WallpaperItem` + QtWebEngine) | ✅ плагин загружается в plasmashell, сцена видна под иконками Plasma (в VM проверено на `night.html`; WebGL-темы в VM упираются в программный QtWebEngine) |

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

### Сборка патча xfdesktop (Debian 13)

```bash
sudo apt-get install build-essential debhelper devscripts
sudo apt-get build-dep -y xfdesktop4
cd /tmp && apt-get source xfdesktop4
cd xfdesktop4-4.20.1
patch -p1 < /path/to/native/xfce/xfdesktop-4.20-transparent-background.patch
dpkg-buildpackage -b -us -uc
sudo apt install ../xfdesktop4_4.20.1-1_amd64.deb
```

### Сборка патча Caja (Debian 13)

```bash
sudo apt-get build-dep -y caja
cd /tmp && apt-get source caja
cd caja-1.26.4
patch -p1 < /path/to/native/mate/caja-1.26-transparent-background.patch
dpkg-buildpackage -b -us -uc
sudo apt install ../caja_1.26.4-1_amd64.deb
```

Патчи написаны под версии Debian 13 (`xfdesktop 4.20.1`, `Caja 1.26.4`).
Для Linux Mint/Ubuntu версии могут отличаться — нужен форвард-порт или
отправка патчей в upstream (идея полезна самим DE: прозрачный фон рабочего
стола при включённом композиторе).

## KDE Plasma: плагин обоев

Файлы: `native/kde/org.mintland.wallpaper/`.

```bash
sudo apt install qml6-module-qtwebengine
mkdir -p ~/.local/share/plasma/wallpapers
cp -r native/kde/org.mintland.wallpaper ~/.local/share/plasma/wallpapers/
systemctl --user restart plasma-plasmashell.service
# выбрать Mintland в Настройках рабочего стола → Обои,
# либо прописать wallpaperplugin=org.mintland.wallpaper в
# ~/.config/plasma-org.kde.plasma.desktop-appletsrc (секция [Containments][1])
```

Сейчас прототип загружает `file:///usr/share/mintland/prototype/flat.html?wallpaper=1`
(в VM для проверки использовался `night.html`, т.к. QtWebEngine в QEMU без
GPU блокирует WebGL2). Следующие шаги для KDE-плагина:

- настройка темы/параметров через конфигурацию Plasma (сейчас URL зашит в QML);
- передача позиций иконок Plasma в сцену (для реакций тем на иконки);
- авто-пауза через KWin/D-Bus;
- упаковка плагина в отдельный `.deb`/KPackage.

## Ограничения прототипов

- Патчи XFCE/MATE требуют композитора (xfwm4/Marco с compositing; в Debian 13
  включён по умолчанию).
- KDE-плагин проверен в VM только с canvas2D-темой (`night.html`);
  WebGL-темы требуют нормального GPU или настройки QtWebEngine.
- Авто-пауза и кнопка «показать/скрыть иконки» для xfdesktop/Caja используют
  тот же `X11WindowDesktop`-адаптер, что и Nemo; для KDE-плагина это ещё
  предстоит реализовать.
