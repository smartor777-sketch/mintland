# Mintland: универсальность X11 и Wayland — план работ

> **Документ:** этапы универсализации Mintland для Debian и других дистрибутивов Linux.  
> **Дата:** 01.01.2027.  
> **Статус:** этапы 1–4 выполнены (X11-адаптеры, локальные проверки, VM-тесты на Debian 13, релиз v0.7.0); в v0.8.0 доведены нативные интеграции XFCE/MATE/KDE (включая KDE-плагин и патчи для Mint/Ubuntu); полноценный этап 5 для Wayland (GNOME, wlroots, KDE Wayland VM) не начат.
> **Связь:** продолжение [`WAYLAND.md`](WAYLAND.md) после релиза v0.6.1; текущий Cinnamon/X11 и Cinnamon/Wayland-путь сохраняется как один из адаптеров.

## 0. Порядок этапов

Порядок фиксирован:

1. **X11-адаптеры** в коде.
2. **Проверка правильности кода** локально, без VM.
3. **Тестовая сборка в VM** с разными X11-окружениями Debian.
4. **Обновление версии, README, релиз и push** в публичный и приватный репозитории.
5. **Только после этого — варианты для Wayland** (KDE Plasma, GNOME, wlroots и т. д.).

Wayland-адаптеры не смешиваются с этапом X11.

## 1. Принципы

- **Ядро не знает про DE.** `themehost.py` отвечает за WebKit, темы, протокол `icons/pause/settings` и `control.json`; всё окружение — в адаптерах.
- **Определять возможности, а не имя WM/DE.** Проверяем display (X11/Wayland), наличие EWMH, `wlr-layer-shell`, D-Bus-сервисов, процесса менеджера рабочего стола, источника позиций иконок.
- **Три уровня работы:**
  1. `full` — сцена под иконками + авто-пауза;
  2. `wallpaper-only` — сцена как анимированные обои без иконок/паузы;
  3. `unsupported` — понятная запись в лог и сообщение пользователю.
- **Без регрессий Cinnamon.** Текущие Cinnamon/X11 и Cinnamon/Wayland-ветки становятся адаптерами с прежним поведением.
- **Никаких `gsettings`/`dconf`** — контракт [`SAFETY.md`](SAFETY.md) сохраняется.
- **Минимум обязательных CLI-зависимостей.** `xprop`, `xwininfo`, `wmctrl` по возможности заменяются ctypes/Xlib/Gio; CLI остаются fallback'ом.

## 2. Этап 1 — адаптеры X11

### 2.1. Структура

```text
themehost.py          — ядро: WebKit, темы, протокол, control.json
adapters/
  __init__.py         — detect_backend / make_platform
  selection.py        — выбор backend/desktop без GTK (CLI для скриптов)
  base.py             — Platform, DesktopAdapter, covers_desktop_rect
  x11lib.py           — EWMH/геометрия/XShape через ctypes libX11
  x11.py              — X11Platform
  wayland.py          — WaylandPlatform (Cinnamon/Nemo)
  order_nemo.py       — Nemo/Caja: remap, input-hole, скрытие иконок
  order_generic.py    — общие/wallpaper-only адаптеры X11
  icons_nemo.py       — Nemo (бывший iconsource.py)
  icons_caja.py       — MATE/Caja
  icons_xfce.py       — XFCE/xfdesktop
  icons_pcmanfm.py    — LXQt/pcmanfm-qt
  icons_none.py       — без иконок (wallpaper-only)
  gio_desktop.py      — общий gio/desktop-metadata парсер Nemo/Caja
  (Wayland layer-shell остаётся в layershell.py)
```

Адаптеры выбираются через `--backend auto|x11|wayland` и `--desktop auto|nemo|caja|xfce|pcmanfm-qt|none` (а также `MINTLAND_DESKTOP`); выбор пишется в `wall.log`.

### 2.2. Поверхность X11

- Окно `_NET_WM_WINDOW_TYPE_DESKTOP` + прозрачность (RGBA visual), без жёсткой привязки к Muffin.
- Общий stacking: сцена ниже слоя иконок; `deskwall` и remap Nemo остаются только в `order_nemo.py`.
- Если менеджер рабочего стола рисует непрозрачные обои поверх сцены — wallpaper-only режим или документированная настройка прозрачности для конкретного DE.
- Проверить работу без `deskwall` на XFCE/MATE/KDE X11; `deskwall` не должен быть обязательным для общего X11-пути.

### 2.3. EWMH-адаптер

- Активное окно: `_NET_ACTIVE_WINDOW`.
- Состояния: `_NET_WM_STATE` (maximized/fullscreen/hidden), типы окон.
- Рабочая область: `_NET_WORKAREA` + Gdk fallback.
- Авто-пауза: активное окно перекрывает монитор ≥ 92%; пропуск DESKTOP/DOCK/меню/тултипов/уведомлений.
- Работает без Cinnamon-сервисов и без `cinnamon-list-windows`.

### 2.4. Источники иконок

- **Nemo** — текущий `iconsource.py`: gio-метаданные + `desktop-metadata`; заодно исправить `XDG_DESKTOP_DIR` вместо жёсткого `~/Рабочий стол`.
- **Caja** — тот же подход gio/GVFS для MATE; сверить имена метаданных и конфиг.
- **Xfdesktop** — чтение позиций из конфигурации XFCE; проверить, нужна ли прозрачность фона xfdesktop.
- **Pcmanfm-qt** — отдельный адаптер, если берём LXQt.
- **Plasma X11 / GNOME X11** — на первом этапе допустим wallpaper-only; полноценная интеграция уходит в Wayland/плагинный этап.
- **Нет провайдера** — `icons_none`: сцена работает как обои, тема получает пустой список иконок.

### 2.5. Скрипты и зависимости

- `wall-on.sh`, `wall-off.sh`, `start-layer.sh`: убрать обязательную проверку `*Cinnamon*`; для X11 разрешить любой EWMH-WM.
- `nemo-desktop` — не обязательная зависимость для всех; проверять только если выбран Nemo-адаптер.
- `wall-off.sh` перезапускает Nemo только в Nemo-адаптере; для остальных — не трогает чужие процессы.
- `debian/control`: `nemo`, `wmctrl`, `x11-utils` — в `Recommends`/`Suggests` (или проверять наличие в рантайме); обязательными оставить GTK/WebKit/Python.
- Кнопка «показать/скрыть иконки»: доступна только там, где адаптер умеет управлять окном иконок (Nemo/Caja-подобные); иначе скрыта/неактивна.

### 2.6. Критерии готовности этапа 1

- Cinnamon/X11 и Cinnamon/Wayland работают как раньше.
- На X11 выбирается нужный адаптер без имени WM; при отсутствии адаптера — понятный Fallback.
- Нет жёсткой зависимости от Cinnamon/Nemo/`deskwall`/`wmctrl`.
- Код собирается и проходит локальные проверки этапа 2.

## 3. Этап 2 — проверка правильности кода (локально, без VM)

- `python3 -m py_compile`, `bash -n`, `git diff --check`.
- Юнит-тесты адаптеров (stdlib `unittest` или pytest):
  - выбор backend/desktop по возможностям;
  - парсеры иконок с фикстурами (Nemo, Caja, Xfce);
  - EWMH-расчёт перекрытия/паузы на тестовых данных;
  - работа с workarea и масштабом;
  - fallback-цепочки.
- Smoke-тесты на текущей машине:
  - Cinnamon/X11 — включение/выключение, иконки, пауза, смена темы;
  - Cinnamon/Wayland — регрессия текущего пути.
- Проверка, что в `wall.log` нет ошибок выбора адаптера; проверить отсутствие вызовов `gsettings`/`dconf`.

## 4. Этап 3 — тестовая сборка в VM

### 4.1. Подготовка

- Поставить QEMU/KVM и virt-manager/virt-install (на текущей машине KVM есть, инструменты пока не установлены).
- Собрать `.deb` локально; в каждой VM ставить именно его.

### 4.2. Матрица X11-тестов (Debian)

1. Debian + XFCE (Xfwm4, xfdesktop) — X11.
2. Debian + MATE (Marco, Caja) — X11.
3. Debian + Cinnamon (Muffin, Nemo) — регрессия X11.
4. Debian + KDE Plasma (KWin X11, plasmashell) — проверить хотя бы wallpaper-only/полный адаптер.
5. При наличии — Debian + LXQt (Openbox, pcmanfm-qt).

Wayland-регрессия Cinnamon (6.8+/Muffin 6.7.5+) проверяется отдельно на текущей машине или в VM.

### 4.3. Что проверять в каждой VM

- Сцена видна под иконками (или wallpaper-only, если так задумано для DE).
- Иконки кликабельны, drag&drop работает, панель не перекрыта.
- Перетаскивание иконки обновляет сцену.
- Авто-пауза: развёрнутое/полноэкранное окно → пауза; сворачивание → возобновление.
- `workarea` учитывает панель; масштаб и координаты иконок совпадают.
- Смена темы на лету; цикл `wall-on` → `wall-off` → `wall-on`.
- В `wall.log` нет ошибок; чужие процессы не убиваются; Nemo/иконки не ломаются.
- Зафиксировать скриншоты и логи в отчёте о тестировании.

## 5. Этап 4 — релиз и публикация

Только после прохождения этапов 2–3:

1. Поднять версию в `debian/changelog` (следующий релиз после 0.6.1, например 0.7.0), обновить `debian/control` при необходимости.
2. Переписать/обновить `README.md` и `README.en.md`: матрица поддерживаемых DE, уровни работы, ограничения, ссылки на релиз.
3. Обновить `docs/UNIVERSAL.md`, `docs/en/UNIVERSAL.md`, при необходимости `docs/WAYLAND.md` и `docs/SAFETY.md`.
4. Собрать `.deb` и `.sha256`, проверить содержимое пакета.
5. Закоммитить, влить в `main`, поставить тег, запушить в **публичный** (`origin`) и **приватный** (`private`) репозитории.
6. Опубликовать GitHub Release с `.deb` и `.sha256` в обоих репозиториях; обновить описания репозиториев.
7. Обновить локально установленный пакет и проверить установленную версию.

## 6. Этап 5 — варианты для Wayland (только после релиза X11-этапа)

Не входит в текущий этап; фиксируем направление, чтобы не смешивать работы:

- **Cinnamon** — текущий адаптер (layer-shell `BOTTOM` + перезапуск Nemo) сохраняется.
- **Общий wlroots-путь** (Sway, labwc, river, Wayfire): `wlr-layer-shell` + `wlr-foreign-toplevel-management` для паузы; источник иконок — Nemo/pcmanfm-qt, если они работают layer-shell-клиентами.
- **KDE Plasma Wayland**: плагин обоев Plasma (QML/WebEngine) или отдельный адаптер; авто-пауза через KWin D-Bus; иконки — через Plasma, а не чтение appletsrc.
- **GNOME Wayland**: GNOME Shell extension; `wlr-layer-shell` отсутствует, поэтому без расширения — только явный fallback/отказ.
- **Fallback для остальных**: wallpaper-only без авто-паузы; ручная пауза; масштабирование и мультимонитор — отдельными задачами.
- Для Wayland-этапа понадобится своя матрица VM: Debian KDE Wayland, GNOME Wayland, Sway/labwc, Cinnamon 6.8+; обновление версии/README/релиз — по той же схеме, что и для X11.

## 7. Результаты этапа 3 — VM-тесты (01.01.2027)

Стенд: QEMU/KVM, Debian 13.8 (trixie), Xorg, собранный локально тестовый `.deb`
(версия 0.6.1 с изменениями ветки `feature/universal-x11`); скриншоты и логи —
в `/home/alex/vm/mintland/` на рабочей машине.

| Окружение | Результат | Что выяснилось |
|---|---|---|
| Debian 13.8 + Cinnamon 6.4.10 + Nemo (X11) | ✅ full | Сцена под иконками, иконки кликабельны; `backend=x11 desktop=nemo mode=full`, `xid` есть. |
| Debian 13.8 + XFCE 4.20 + xfdesktop | ❌ full невозможен | xfdesktop рисует обои и иконки в одном непрозрачном окне (depth 24). Сцена выше закрывает иконки, ниже — скрыта. `color-style=transparent`/`image-style=none` в X11 не дают прозрачности окна. |
| Debian 13.8 + MATE 1.26 + Caja | ❌ full невозможен | Та же причина: окно `desktop_window.Caja` depth 24 рисует фон и иконки вместе. |
| Debian 13.8 + KDE Plasma X11 (plasmashell) | ❌ full невозможен | plasmashell рисует обои и иконки Plasma в одном окне. Для KDE нужен плагин обоев Plasma (этап 5). |
| Debian 13.8 + XFCE 4.20 + **Nemo вместо xfdesktop** | ✅ full | Штатный xfdesktop отключён, запущен `nemo-desktop`; автоопределение выбрало `nemo`; сцена под иконками. Авто-пауза проверена полноэкранным GTK-окном: `pause=1` → `pause=0`. |
| Linux Mint Cinnamon 6.8.7 / Muffin 6.8.9, Wayland (текущая машина) | ✅ регрессия пройдена | `wall-on.sh` → `ready=wayland`, сцена под иконками; `wall-off.sh` штатно останавливает слой. |

### Исправления по итогам VM-тестов

- В `debian/control` добавлен `python3-gi-cairo`: без него на Debian
  `gdk_window.input_shape_combine_region` падал с
  `could not find foreign type Region`.
- `adapters/icons_xfce.py`: Xfce 4.20 хранит позиции в `icons.screen0*.yaml`
  (а не только в старом `.rc`); добавлен разбор YAML. Эмпирическая сетка
  Debian 13 / Xfce 4.20: шаг 108×108, прямоугольник 88×75, смещение (16, 40).
- **Решение по архитектуре X11:** полноценный Mintland на X11 требует Nemo
  в роли менеджера иконок (как в Cinnamon). Штатные xfdesktop/Caja/plasmashell
  не дают отдельного прозрачного слоя иконок. Поэтому:
  - `detect_desktop` по-прежнему определяет эти окружения (для логов/будущих
    адаптеров), но их адаптеры помечены `supported = False`;
  - `wall-on.sh`/`start-layer.sh`/`X11Platform` при `backend=x11` и
    `desktop != nemo` сразу отказываются запускаться с понятным сообщением,
    а не закрывают иконки сценой;
  - рабочий универсальный X11-путь: любой EWMH-WM + Nemo (`nemo-desktop`)
    в качестве менеджера иконок; штатный менеджер иконок DE должен быть
    отключён.

### Что осталось на этап 4 и далее

- Этап 4: поднять версию, переписать README (включая матрицу X11 и требование
  Nemo на X11), собрать `.deb`, запушить в публичный и приватный репозитории,
  опубликовать релиз.
- Этап 5 (Wayland): варианты для KDE Plasma (плагин обоев), GNOME (расширение),
  wlroots; на X11 при желании — нативные плагины для XFCE/MATE/KDE вместо
  Nemo.

## 8. Нативные интеграции XFCE/MATE/KDE (02.01.2027, v0.8.0)

Нативные интеграции без зависимости от Nemo доведены и проверены в VM
(`native/README.md`):

- **XFCE / xfdesktop:** патч `native/xfce/xfdesktop-4.20-transparent-background.patch`
  (4.20.x) и `native/xfce/xfdesktop-4.18-transparent-background.patch` (4.18.x)
  делают окно xfdesktop RGBA и прозрачным, пока на корне установлено свойство
  `_MINTLAND_LAYER` (его ставит `themehost.py`). Проверено: Debian 13
  (xfdesktop 4.20.1), Mint 27 (`4.20.1-1ubuntu3+mint27`), Ubuntu 24.04
  (`4.18.1-1build3`) — сцена под штатными иконками, после `wall-off.sh` обои
  возвращаются.
- **MATE / Caja:** патч `native/mate/caja-1.26-transparent-background.patch`
  применяется к Caja 1.26.0 и 1.26.4. Проверено: Debian 13 и Mint 27
  (`1.26.4+mint1+mint27`), Ubuntu 24.04 (`1.26.0-1ubuntu1`) — сцена под
  иконками Caja, после `wall-off.sh` обои возвращаются.
- **KDE Plasma 6 (плагин обоев):** `native/kde/org.mintland.wallpaper`
  (`WallpaperItem` + `QtWebEngine`) и `mintland-kde-helper.py` ставятся
  пакетом в `/usr/share/plasma/wallpapers/` и `/usr/lib/mintland/`. Плагин
  читает тему/параметры/язык из `settings.json` на лету, передаёт позиции
  иконок Plasma (ручные `positions=` и автосетку Folder View), workarea и
  масштаб, а авто-паузу считает через `org.kde.taskmanager`. Проверено в VM
  Debian 13.8 / Plasma 6.3.6 (X11): `night.html` и `pixelroom.html`, смена
  темы/параметров на лету, позиции иконок, пауза при полноэкранном окне
  (сцена замирает), страница настроек плагина. WebGL-темы в QEMU без GPU
  блокируются QtWebEngine; Wayland-путь авто-паузы использует ту же модель
  окон, но отдельно в VM не проверялся.

Остаются upstream-патчи для xfdesktop/Caja, проверка KDE-плагина в Wayland-VM
и мультимониторность Wayland/KDE. xfdesktop/Caja используют общий
`X11WindowDesktop`-адаптер (порядок, input-hole, скрытие иконок); в KDE
иконками управляет Plasma, поэтому кнопка скрытия иконок тем не задействована.

## 9. X11: несколько мониторов (02.01.2027, v0.10.0)

В `themehost.py` введён слой `Layer`: на X11 создаётся отдельное окно
`DESKTOP` и отдельный `WebView` на каждый монитор из
`Gdk.Display.get_n_monitors()` (RandR/Xinerama), с собственными `scale`,
`workarea`, авто-паузой и прямоугольником кнопки. Настройки/язык/статистика
рассылаются всем слоям; иконки собираются один раз и фильтруются/смещаются
в локальные координаты каждого монитора; для Nemo/Caja вырезаются «дырки»
под кнопки всех мониторов (`complement_rects_many`). Развёрнутое/полноэкранное
окно ставит на паузу только перекрытый монитор (порог 80%), остальные
продолжают анимацию.

Проверено в QEMU/KVM VM (Debian 13, Xorg) с двумя виртуальными
RandR-мониторами 640×800 на одном экране 1280×800 (`xrandr --setmonitor`):

- **MATE / Caja (патченный):** два слоя `mintland-wall` (640×800+0+0 и
  +640+0) с разными сценами; иконки на левом и правом мониторах (проверено
  переносом иконки в `metadata::caja-icon-position=700,100`); островок темы
  «Пляж» строится вокруг иконки правого монитора; `workarea` каждого монитора
  учитывает верхнюю панель; `pixelroom` рисует кнопку и сцену на обоих
  мониторах; клик по кнопке правого монитора скрывает/показывает иконки;
  полноэкранное окно на правом мониторе даёт `pause[m1]=1` (левый остаётся
  активным), на левом — `pause[m0]=1`.
- **XFCE / xfdesktop 4.20.1 (патченный):** два слоя с разными сценами,
  иконки и панель работают; после `wall-off.sh` обои восстанавливаются на
  обоих мониторах.
- **Регрессия одного монитора (MATE/Caja):** один слой 1280×800, иконки,
  тема, смена темы на лету, авто-пауза `pause=1` → `pause=0`.

Ограничения: динамическое подключение/смена раскладки мониторов на лету не
обрабатывается (нужен перезапуск слоя); Wayland-бэкенд и KDE-плагин пока
создают один слой на основном мониторе; положение иконок xfdesktop на втором
мониторе отдельно не проверялось (слои и обои проверены).
