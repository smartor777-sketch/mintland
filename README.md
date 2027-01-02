**English version:** [README.en.md](README.en.md)

# Mintland — живые обои для Linux Mint Cinnamon (X11 и Wayland)

**Mintland** рисует анимированную сцену под иконками рабочего стола. Сцена реагирует на положение иконок, а сами иконки остаются видимыми и кликабельными. В Cinnamon работает сразу: X11 (иконки Nemo) и Wayland (Cinnamon 6.8+ / Muffin 6.7.5+). На X11 также есть нативные интеграции для XFCE (патч xfdesktop), MATE (патч Caja) и KDE Plasma (плагин обоев), а также универсальный путь через Nemo на любом EWMH-WM. Тип сессии и адаптер рабочего стола определяются автоматически.

**Версия:** v0.10.0 · **Пакет:** [`mintland_0.10.0_amd64.deb`](https://github.com/smartor777-sketch/mintland/releases/tag/v0.10.0)

Проект по мотивам [Deskland](https://github.com/BLEZZ0102/Deskland) и [Animated-Pixel-Wallpaper](https://github.com/NetWiis/Animated-Pixel-Wallpaper-).

## Возможности

- Шесть анимированных тем: **Пляж, Луг, Ночь, Лес, Старая карта, Пиксельная комната**.
- Сцена лежит **под иконками рабочего стола**: иконки видны и кликабельны, а тема подсвечивает/обтекает их позиции.
- **Авто-пауза**, когда активное окно перекрывает рабочий стол (развёрнутое, полноэкранное или занимающее ≥ 92% монитора).
- **Графический переключатель**: категории тем, GIF-превью, настройки на лету, русский/английский интерфейс, режим System/Light/Dark, выбор шрифта интерфейса, single-instance.
- **Два бэкенда:** X11 (`DESKTOP`-окно, адаптеры рабочих столов) и Wayland (`wlr-layer-shell` + `nemo-desktop`), автовыбор по GDK display.
- **Нативные интеграции X11:** плагин обоев KDE Plasma (`native/kde`, ставится вместе с пакетом), патчи прозрачного фона для xfdesktop 4.20/4.18 (`native/xfce`) и Caja 1.26 (`native/mate`) — сцена работает под штатными иконками XFCE/MATE/KDE без Nemo.
- **Без `gsettings`/`dconf`**: только собственные файлы в `~/.config/mintland` и `run/`/`~/.cache/mintland`.

## Как это выглядит

**Панель управления** — пункт **Mintland** в меню приложений:

![Панель управления Mintland](docs/switcher-ru.png)

| Природа | Карты |
|---|---|
| ![Природа](docs/switcher-ru-nature.png) | ![Карты](docs/switcher-ru-maps.png) |
| **Пиксель-арт** | |
| ![Пиксель-арт](docs/switcher-ru-pixelart.png) | В каждом разделе — карточки тем и настройки выбранной темы. |

**Темы:**

| Пляж | Луг | Ночь | Лес | Старая карта | Пиксельная комната |
|---|---|---|---|---|---|
| ![Пляж](docs/theme-beach.gif) | ![Луг](docs/theme-meadow.gif) | ![Ночь](docs/theme-night.gif) | ![Лес](docs/theme-forest.gif) | ![Старая карта](docs/theme-worldmap.gif) | ![Пиксельная комната](docs/theme-pixelroom.gif) |

- **Пляж** — WebGL-сцена: вода, берег, пальмы, каяки и чайки; параметры меняются ползунками.
- **Луг** — облака, мальчик с воздушным змеем и чёрный котёнок.
- **Ночь** — звёздное небо, полярное сияние, метеоры, луна, туман и светлячки; иконки в мягком ореоле.
- **Лес** — деревья на траве; вокруг иконок остаются поляны, а деревья под иконками «уходят под землю» и вырастают заново.
- **Старая карта** — пергамент, горы, леса, замки, дороги, реки, озёра, корабли, маяк и птицы; карта пересобирается после остановки иконки, а не каждый кадр.
- **Пиксельная комната** — пиксель-арт комната с окном, погодой, временем суток и системными показателями. Подробнее ниже.

## Пиксельная комната

Уютная пиксель-арт комната 480×270: кот на столе, часы на полке, полка с фигурками, растения и лампа. За большим окном — процедурный пейзаж, время суток и настоящая погода; на большом мониторе и экране ноутбука — живые системные показатели.

**Что настраивается:**

- **Погода и вид:** город прогноза (авто по IP или из списка), подпись города и температуры, вид за окном (25 сцен), погода вручную или авто, освещение комнаты (Авто / День / Закат / Ночь / Дождливая ночь).
- **Иконки:** размер и яркость тёплого свечения вокруг иконок. Кнопка в правом нижнем углу («Иконки: ВКЛ/ОТКЛ») скрывает и показывает иконки рабочего стола (на X11).
- **Системные данные:** что показывать на мониторе и на ноутбуке — ничего, CPU, RAM/ZRAM, диск, сеть, температуры/питание/uptime.

Погода приходит из Open-Meteo (без ключа). Сцена пересчитывается только при смене вида, погоды, часа или освещения; 12 кадров анимации идут на 6 FPS и кэшируются, на паузе не считаются. Без сети рисуются локальное время и случайный вид/погода. Движок сцены портирован из Animated-Pixel-Wallpaper (MIT).

| День · Киото | Закат · Париж |
|---|---|
| ![Пиксельная комната: день, Киото](docs/pixelroom-day.png) | ![Пиксельная комната: закат, Париж](docs/pixelroom-sunset.png) |
| **Ночь · Сеул** | **Утро · туман · Берлин** |
| ![Пиксельная комната: ночь, Сеул](docs/pixelroom-night.png) | ![Пиксельная комната: утро, туман, Берлин](docs/pixelroom-fog.png) |
| **Дождь · Лондон** | **Снег · горы · Москва** |
| ![Пиксельная комната: дождь, Лондон](docs/pixelroom-rain.png) | ![Пиксельная комната: снег, горы, Москва](docs/pixelroom-snow.png) |

## Установка

Готовый пакет — в [Releases v0.10.0](https://github.com/smartor777-sketch/mintland/releases/tag/v0.10.0):

```bash
sudo apt install ./mintland_0.10.0_amd64.deb
```

Пакет ставит код в `/usr/lib/mintland`, темы и превью — в `/usr/share/mintland`, ярлык — в меню приложений, плагин обоев KDE — в `/usr/share/plasma/wallpapers/org.mintland.wallpaper`; исходники нативных интеграций и патчи — в `/usr/share/doc/mintland/native/`. Рабочие файлы (`control.json`, `wall.log`, `wall.pid`, `ready`) — в `~/.cache/mintland/`.

**Зависимости** (Debian/Ubuntu/Mint):

```bash
sudo apt install python3-gi python3-gi-cairo python3-cairo python3-pil \
  gir1.2-gtk-3.0 gir1.2-webkit2-4.1 libglib2.0-bin libnotify-bin \
  webp-pixbuf-loader
# для X11-пути через Nemo:
sudo apt install nemo libgtk-layer-shell0 x11-xserver-utils
```

Для Wayland нужен композитор с `wlr-layer-shell` (Cinnamon 6.8+ / Muffin 6.7.5+) и `libgtk-layer-shell0` — в Cinnamon 6.8 она уже установлена вместе с `nemo-desktop`; отдельный пакет `gir1.2-gtklayershell-0.1` не требуется. Для сборки `deskwall` нужны `gcc libx11-dev libxext-dev`. Для X11-пути через Nemo `nemo-desktop` должен быть запущен до слоя; на XFCE/MATE без Nemo нужны патчи из `native/` (см. [`native/README.md`](native/README.md)); для KDE Plasma нужен `qml6-module-qtwebengine` — плагин `native/kde` уже включён в пакет.

## Запуск и управление

- **Mintland** в меню приложений (`/usr/bin/mintland` → `switcher.py`) или `python3 switcher.py` из репозитория.
- **Включить/выключить слой** — кнопки в переключателе (вызывают `wall-on.sh` / `wall-off.sh`).
- Настройки темы применяются сразу через `control.json` и сохраняются в `~/.config/mintland/settings.json`; если слой выключен — применятся при следующем включении.
- Язык интерфейса — русский/английский (хранится в `~/.config/mintland/lang`, иначе берётся из `LANG`).
- Трея и автозапуска пока нет; состояние видно по сцене и в логе (`run/wall.log` в репозитории, `~/.cache/mintland/wall.log` в пакете).

### Как устроены бэкенды

**X11:** платформенный слой вынесен в `adapters/` (`X11Platform`, EWMH через ctypes `libX11`, провайдеры иконок Nemo/Caja/XFCE/Pcmanfm-qt, адаптеры порядка окон). `themehost.py` создаёт окно типа `DESKTOP` — по одному на каждый монитор X11 (RandR/Xinerama); иконки фильтруются и переводятся в координаты своего монитора, `workarea` и авто-пауза считаются отдельно по монитору. `nemo-desktop` (или патченный xfdesktop/Caja) рисует иконки поверх. `xprop`/`xwininfo`/`wmctrl` в X11-пути больше не обязательны. Подробности и матрица тестов — в [`docs/UNIVERSAL.md`](docs/UNIVERSAL.md).

**Wayland:** `themehost.py` создаёт `wlr-layer-shell`-поверхность в слое `BOTTOM` через `layershell.py` (ctypes-обёртка над `libgtk-layer-shell.so.0`). На Cinnamon 6.8 фоновая поверхность в `BACKGROUND` перекрывается фоновым демоном, поэтому после появления сцены (`run/ready`) `wall-on.sh` перезапускает `nemo-desktop` — его новая поверхность ложится выше сцены, и иконки остаются кликабельными. Кнопка «показать/скрыть иконки» работает через отдельную прозрачную OVERLAY-поверхность по прямоугольнику кнопки и `org.Cinnamon.Eval` (скрытие/показ актора окна Nemo). Авто-пауза берёт список окон через D-Bus `org.cinnamon.Muffin.Debug.ListWindows` (fallback — `cinnamon-list-windows --json`). Подробности и ограничения — в [`docs/WAYLAND.md`](docs/WAYLAND.md).

### Нативные интеграции XFCE/MATE/KDE (без Nemo)

В каталоге [`native/`](native/README.md):

- **KDE Plasma** — плагин обоев `native/kde/org.mintland.wallpaper` (`WallpaperItem` + `QtWebEngine`), уже установленный пакетом в `/usr/share/plasma/wallpapers/`; выбирается в настройках обоев Plasma. Берёт тему/параметры/язык из Mintland на лету, передаёт позиции иконок Plasma (ручные и автосетку) и сам ставит сцену на паузу через `org.kde.taskmanager`. Проверен на Debian 13 / Plasma 6.3.6 (X11 VM, canvas2D-темы).
- **XFCE** — `native/xfce/xfdesktop-4.20-transparent-background.patch` (xfdesktop 4.20.x: Debian 13, Mint 27 / Ubuntu 26.04) и `native/xfce/xfdesktop-4.18-transparent-background.patch` (4.18.x: Ubuntu 24.04 / Mint 22): xfdesktop становится прозрачным, пока активен слой Mintland.
- **MATE** — патч `native/mate/caja-1.26-transparent-background.patch`: прозрачный фон окна Caja при активном слое; проверено на Caja 1.26.4 (Debian 13, Mint 27) и 1.26.0 (Ubuntu 24.04 / Mint 22).

Патчи XFCE/MATE для Debian, Linux Mint и Ubuntu проверены сборкой и запуском в VM; инструкции — в [`native/README.md`](native/README.md).

## Сборка из исходников

```bash
mkdir -p bin
cc -O2 -Wall deskwall.c -lX11 -lXext -o bin/deskwall
python3 switcher.py
```

`bin/` в `.gitignore`: `deskwall` собирается локально (в установленном пакете бинарник уже есть). Сборка `.deb`:

```bash
sudo apt install debhelper devscripts lintian
dpkg-buildpackage -us -uc -b
sudo apt install ../mintland_*_amd64.deb
```

## Производительность

Замер на ноутбуке ASUS Vivobook X1502ZA (Intel Core i7-12700H, 14 ядер / 20 потоков, 16 ГБ RAM, Linux Mint Cinnamon/X11, 2560×1440):

| Тема | Активная сцена | Пауза |
|---|---:|---:|
| Пляж (`flat.html`, WebGL) | ~65% одного ядра (~3.2% всего CPU) | ~0.5% одного ядра (~0.02%) |
| Ночь (`night.html`, canvas 2D) | ~50% одного ядра (~2.5% всего CPU) | ~0.4% одного ядра (~0.02%) |

«65%» — загрузка **одного логического ядра** из 20, а не всего процессора. На паузе цикл `requestAnimationFrame` останавливается; позиции иконок опрашиваются раз в 2 с, активное окно — раз в 1 с. «Старая карта»: полная пересборка ~124 мс, запекание ~9 мс, перестройка маски иконок ~11 мс; в обычном кадре двигаются только корабли, птицы и повозки. «Пиксельная комната» показывает 12 кадров 480×270 на 6 FPS с кэшем.

Сцена использует аппаратный GL через Mesa. Софтверный рендер (`LIBGL_ALWAYS_SOFTWARE=1`) на этой машине дал ~200% одного ядра даже на паузе — его лучше не включать.

## Безопасность (Dark Mode)

Апплет Dark Mode владеет ключами dconf (включая обои `picture-uri`). Mintland **никогда** не вызывает `gsettings`/`dconf`. Убиваются только собственные процессы (`themehost` и старые `deskwall`); на X11 `wall-off.sh` после снятия слоя перезапускает `nemo-desktop`, чтобы иконки вернулись (позиции хранятся в gvfs-метаданных и не затрагиваются). На Wayland Nemo не перезапускается при выключении. Контракт — в [`docs/SAFETY.md`](docs/SAFETY.md).

## Ограничения

- **Cinnamon/X11 и Cinnamon/Wayland (6.8+ / Muffin 6.7.5+)** работают «из коробки».
- **На X11 без Nemo:** XFCE/MATE — только с патчами из `native/xfce`/`native/mate` (есть версии для Debian 13, Mint 27/22 и Ubuntu 26.04/24.04) либо с Nemo в роли менеджера иконок (штатный xfdesktop/Caja при этом нужно отключить). KDE Plasma — встроенный плагин `native/kde` (тема/параметры, позиции иконок, авто-пауза; кнопка «показать/скрыть иконки» тем не управляет иконками Plasma) либо Nemo. На любом EWMH-WM работает путь через Nemo.
- KDE-плагин проверен в VM на X11; Wayland-путь авто-паузы использует тот же `org.kde.taskmanager`, но отдельно в VM не проверялся. WebGL-темы в KDE в QEMU без GPU блокируются QtWebEngine.
- На X11 поддерживается несколько мониторов: на каждом свой слой-окно и сцена, свои иконки, workarea и авто-пауза (проверено в VM с двумя мониторами на XFCE и MATE). Динамическое подключение/смена раскладки мониторов на лету пока не обрабатывается — нужен перезапуск слоя. На Wayland и в KDE-плагине пока используется основной монитор.
- На Wayland (Cinnamon) кнопка «показать/скрыть иконки» работает через OVERLAY-поверхность и `org.Cinnamon.Eval` (hover-анимация кнопки не проигрывается); дробное масштабирование 125%/150% не проверялось; детали — в [`docs/WAYLAND.md`](docs/WAYLAND.md).
- На X11 с Nemo `nemo-desktop` должен быть запущен **до** слоя, а после выключения `wall-off.sh` перезапускает `nemo-desktop`. С патченными xfdesktop/Caja этого не требуется. На Wayland `wall-on.sh` перезапускает Nemo после появления сцены, чтобы его поверхность легла выше.
- Активная сцена нагружает одно ядро (~65%); на 20-поточной машине это ~3% общего CPU. Для работы от батареи держите окно развёрнутым — сработает авто-пауза (~0.5% одного ядра).
- `switcher.py` показывает только темы со статусом `ready`; темы `locked` из Deskland (Мальдивы, Город и т. д.) недоступны.
- Для GIF-превью нужен WebP-загрузчик GdkPixbuf (`webp-pixbuf-loader`).

## Файлы и документация

- `switcher.py` — окно управления; `themehost.py` — ядро слоя и WebKit (X11 и Wayland); `adapters/` — платформенный слой (X11/EWMH, Wayland, провайдеры иконок, порядок окон); `layershell.py` — Wayland layer-shell через ctypes; `iconsource.py` — совместимая обёртка над `adapters.icons_nemo`; `deskwall.c` — X11-помощник.
- `native/` — нативные интеграции: плагин KDE Plasma, патчи xfdesktop и Caja, инструкции (`native/README.md`).
- `prototype/` — темы, ассеты и превью; `tools/` — запись GIF, проверка контракта темы, кадр с сеткой иконок.
- `wall-on.sh` / `wall-off.sh` / `start-layer.sh` — запуск и остановка слоя.
- `docs/`: [`THEMES.md`](docs/THEMES.md) — как добавить тему; [`WAYLAND.md`](docs/WAYLAND.md) — план и итоги Wayland-порта; [`UNIVERSAL.md`](docs/UNIVERSAL.md) — план и результаты универсализации X11/Wayland; [`IMPROVEMENTS.md`](docs/IMPROVEMENTS.md) — идеи и замеры; [`SAFETY.md`](docs/SAFETY.md) — контракт безопасности; [`WOLOLAND.md`](docs/WOLOLAND.md) — разбор другого проекта; [`PAPER.md`](docs/PAPER.md) — движок объектных тем; [`OCCLUSION.md`](docs/OCCLUSION.md) — слои Cinnamon/Muffin. Английские переводы — в [`docs/en/`](docs/en/README.md).
- [`NOTICE`](NOTICE) — атрибуция Deskland и Animated-Pixel-Wallpaper, список GPL-файлов и trademark-оговорка; [`LICENSE`](LICENSE) — MIT; [`LICENSE.GPL-3.0`](LICENSE.GPL-3.0) — GPL-3.0 для файлов из Deskland.

## Дорожная карта

**Сделано:** слой под иконками, чтение позиций, темы, авто-пауза, переключатель, «Старая карта», «Пиксельная комната», пакет `.deb`, Wayland-бэкенд (Cinnamon 6.8+), X11-адаптеры, кнопка иконок на Wayland, нативные интеграции XFCE/MATE/KDE (KDE-плагин с темой/параметрами, позициями иконок и авто-паузой; патчи xfdesktop/Caja для Debian, Mint и Ubuntu).

**Дальше:**

- автозапуск и трей;
- передний кликопрозрачный слой;
- Wayland: мультимонитор и дробное масштабирование;
- проверка KDE-плагина в Wayland-VM и отправка патчей xfdesktop/Caja в upstream.

## Лицензия

Собственный код, документация и оригинальные ассеты Mintland распространяются под **MIT** — [`LICENSE`](LICENSE). Файлы тем и ассеты, взятые или адаптированные из Deskland, остаются под **GPL-3.0** — [`LICENSE.GPL-3.0`](LICENSE.GPL-3.0); их точный список и атрибуция — в [`NOTICE`](NOTICE). Это не только картинки: к GPL-3.0-части относятся также `prototype/flat.html`, `meadow.html`, `beach-palms.js`, `meadow-boy.js`, `meadow-cat.js`, `themes.json` и `serve.mjs`. Остальные темы (`night.html`, `forest.html`, `paper.html`, `paper/`) — MIT.

Движок «Пиксельной комнаты» портирован из Animated-Pixel-Wallpaper (MIT). Поскольку репозиторий и пакет содержат GPL-3.0-файлы, при распространении всей сборки целиком для них действуют требования GPL-3.0; MIT-части при этом остаются доступны по MIT. Имя и иконка Deskland не используются как товарный знак — у проекта своё имя «Mintland».
