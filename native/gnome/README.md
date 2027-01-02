# native/gnome — экспериментальное расширение GNOME Shell

GNOME/Mutter не поддерживает `wlr-layer-shell`, поэтому на GNOME Wayland
Mintland работает через небольшое расширение GNOME Shell (GNOME 45+,
проверено на Debian 13 / GNOME Shell 48.7 с Desktop Icons NG 48.1).

## Как включить

1. Установите пакет Mintland (`/usr/share/gnome-shell/extensions/mintland@smartor777.github.io`
   и `/usr/lib/mintland/mintland-gnome-host.py` ставятся пакетом).
2. Включите расширение **Mintland** в приложении «Расширения» (пакет
   `gnome-shell-extension-prefs`; в Debian он не всегда установлен по
   умолчанию) или командой
   `gnome-extensions enable mintland@smartor777.github.io` (это делает
   пользователь; сам Mintland не вызывает gsettings/dconf).
3. Включите слой в переключателе Mintland (кнопка «Включить слой»). `wall-on.sh`
   создаёт маркер `~/.cache/mintland/gnome-on`; расширение запускает
   `mintland-gnome-host.py` → `themehost.py` через `Meta.WaylandClient`.
   `wall-off.sh` удаляет маркер, и расширение останавливает процесс.

## Как это устроено

- **Окно сцены.** `themehost.py` с `--desktop gnome` использует
  `adapters/gnome.py` (`GnomePlatform`): обычное прозрачное окно на монитор,
  без layer-shell. Расширение получает его через `Meta.WaylandClient`,
  максимизирует, ставит на каждый монитор, скрывает из списка окон и обзора
  и опускает под окно иконок DING (`Desktop Icons N`), но выше фона GNOME.
  Пустая input-область окна пропускает клики/правый клик/перетаскивание к
  иконкам DING.
- **Иконки.** `adapters/icons_gnome.py` читает
  `metadata::nautilus-icon-position` (координаты DING), а для файлов без
  сохранённой позиции и виртуальных Home/Trash использует ту же сетку DING
  (120×106 + отступы, рабочая область без верхней панели). Расширение пишет
  `workareas` в `gnome-pause.json`.
- **Авто-пауза.** Расширение следит за фокусом/геометрией активного окна и
  пишет в `~/.cache/mintland/gnome-pause.json` флаги `pause` по мониторам
  (≥ 92% монитора или maximized/fullscreen). `GnomePlatform.should_pause`
  читает их.
- **Ограничения эксперимента:** передний слой (`front.html`) и кнопка
  «показать/скрыть иконки» на GNOME отключены; расширение работает только в
  Wayland-сеансе GNOME; при отключённом/несовместимом DING иконки не
  адаптируются. Клик-сквозь сцену обеспечивается пустой input-областью.
- **Проверено в VM:** Debian 13, GNOME Shell 48.7 Wayland, DING 48.1
  (1280×800): сцена night/forest видна под иконками, переключение темы на
  лету, полноэкранное окно → `pause=1`, закрытие → `pause=0`,
  `wall-on.sh` → `wall-off.sh` → `wall-on.sh` останавливает и снова
  запускает процесс через расширение.
