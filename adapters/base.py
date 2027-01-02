#!/usr/bin/env python3
# adapters/base.py — общие интерфейсы платформенных адаптеров Mintland.
#
# Ядро (themehost.py) не знает про конкретный DE/WM: оно вызывает методы
# Platform и DesktopAdapter. X11-реализация — adapters/x11.py, Wayland —
# adapters/wayland.py. Выбор адаптера — adapters/selection.py.

def covers_desktop_rect(rect, monitor, threshold=92.0):
    """Перекрывает ли прямоугольник окна монитор хотя бы на threshold %.

    rect и monitor — (x, y, width, height) в одинаковых единицах
    (физические пиксели). Возвращает bool.
    """
    try:
        if rect is None or monitor is None:
            return False
        gx, gy, gw, gh = [float(v) for v in rect[:4]]
        mx, my, mw, mh = [float(v) for v in monitor[:4]]
        if gw <= 0 or gh <= 0 or mw <= 0 or mh <= 0:
            return False
        ox = max(0.0, min(gx + gw, mx + mw) - max(gx, mx))
        oy = max(0.0, min(gy + gh, my + mh) - max(gy, my))
        return (ox * oy) * 100.0 >= (mw * mh) * threshold
    except Exception:
        return False


class DesktopAdapter:
    """Интеграция с конкретным рабочим столом / менеджером иконок."""

    id = "none"
    label = "Wallpaper only"
    # Процесс, который рисует иконки (для слежения за живостью), или None.
    icon_process = None
    # Можно ли скрывать/показывать иконки (unmap/map окна рабочего стола).
    supports_toggle_icons = False
    # Можно ли вырезать «дырку» под кнопку темы в окне иконок.
    supports_button_hole = False
    # Полноценная интеграция (иконки + порядок слоёв); иначе wallpaper-only.
    full_integration = False
    # Поддерживается ли адаптер в текущей реализации (см. этап 3 VM-тестов).
    supported = True
    unsupported_reason = ""

    def collect_icons(self):
        """Список прямоугольников иконок [l,t,r,b] в логических пикселях."""
        return []

    def restack(self, host):
        """Вызывается после сообщения ready от страницы темы (X11)."""
        return None

    def apply_input_hole(self, host):
        """Вырезать область кнопки из input-региона окна иконок."""
        return None

    def hide_icons(self, host):
        """Скрыть иконки. True — получилось."""
        return False

    def restore_icons(self, host):
        """Показать ранее скрытые иконки."""
        return None


class GenericDesktop(DesktopAdapter):
    """Рабочий стол без специального управления окном иконок.

    Используется для XFCE/Xfdesktop, LXQt/Pcmanfm-qt или как fallback:
    провайдер иконок может быть, но stacking и кнопка остаются общими.
    """

    def __init__(self, desktop_id="none", label="Wallpaper only",
                 icons=None, icon_process=None, full_integration=None):
        self.id = desktop_id
        self.label = label
        self.icons = icons
        self.icon_process = icon_process
        if full_integration is None:
            full_integration = bool(icons is not None and
                                    getattr(icons, "id", "none") != "none")
        self.full_integration = bool(full_integration)

    def collect_icons(self):
        if self.icons is None:
            return []
        try:
            return self.icons.collect()
        except Exception:
            return []


class Platform:
    """Базовый платформенный адаптер (X11/Wayland)."""

    backend = ""

    def __init__(self, desktop=None):
        self.desktop = desktop or GenericDesktop()
        self.desktop_id = self.desktop.id

    @property
    def mode(self):
        return "full" if self.desktop.full_integration else "wallpaper-only"

    def prepare_window(self, host):
        """Настроить окно до show_all (тип окна, layer-shell и т. п.)."""
        return None

    def configure_geometry(self, host, monitor, geom):
        """Выставить размер/позицию/масштаб окна."""
        return None

    def after_show_pre_events(self, host, gdkwin):
        """Действия сразу после show_all, до прокачки событий GTK."""
        return None

    def after_show_post_events(self, host, gdkwin):
        """Действия после прокачки событий GTK (input shape, xid и т. п.)."""
        return None

    def monitor_rect(self, host):
        """Прямоугольник основного монитора в физических пикселях."""
        return None

    def workarea(self, host):
        """Рабочая область монитора в координатах окна (физ. пиксели)."""
        return None

    def should_pause(self, host):
        """Нужно ли поставить сцену на паузу (активное окно перекрывает стол)."""
        return False

    def layer_input_rects(self, host):
        """Прямоугольники input-региона сцены (физ. пиксели) или []."""
        return []

    def on_ready(self, host):
        """Вызывается после ready от страницы темы."""
        return None

    def on_layer_ready(self, layer):
        """Вызывается после ready каждого слоя (включая новые после hotplug)."""
        return None

    def layer_removed(self, layer):
        """Слой удаляется (hotplug/пересборка слоёв)."""
        return None

    def apply_desktop_input(self, host):
        """Применить input-регион к окну рабочего стола (если есть)."""
        return None

    def hide_icons(self, host):
        return bool(self.desktop.hide_icons(host))

    def restore_icons(self, host):
        return self.desktop.restore_icons(host)

    def collect_icons(self):
        return self.desktop.collect_icons()

    def set_monitor_rects(self, rects):
        """Передать провайдеру иконок геометрию всех мониторов (лог. px)."""
        icons = getattr(self.desktop, "icons", None)
        fn = getattr(icons, "set_monitor_rects", None)
        if fn is not None:
            try:
                fn(rects)
            except Exception:
                pass

    def icon_process(self):
        return self.desktop.icon_process

    def cleanup(self):
        return None

    def log_summary(self):
        return "backend=%s desktop=%s mode=%s" % (
            self.backend, self.desktop_id, self.mode)
