#!/usr/bin/env python3
"""Mintland — графический переключатель тем и параметров анимации.

Возможности:
  - выбор темы (Beach / Meadow) с превью;
  - включение и выключение слоя;
  - живая настройка параметров темы (пальмы, каяки, чайки, облака, персонажи);
  - сохранение в ~/.config/mintland/settings.json;
  - передача изменений работающему themehost.py через control.json
    (run/ в репозитории, ~/.cache/mintland/ в установленном пакете).

Никаких gsettings/dconf — только свои файлы и скрипты (см. docs/SAFETY.md).
"""

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, Pango

HERE = Path(__file__).resolve().parent


def app_version():
    """Версия пакета: из debian/changelog в дереве исходников или из dpkg.

    В заголовке окна номер версии нужен, чтобы по скриншоту было видно,
    какая сборка у пользователя. Тихо возвращаем None, если узнать нельзя.
    """
    try:
        import gzip
        import re
        text = ""
        # Дерево исходников: debian/changelog рядом с кодом.
        local = HERE / "debian" / "changelog"
        if local.is_file():
            text = local.read_text(encoding="utf-8", errors="replace")
        else:
            # Установленный пакет: /usr/share/doc/mintland/changelog.gz
            for doc in (Path("/usr/share/doc/mintland/changelog.gz"),
                        HERE.parent / "share" / "doc" / "mintland" / "changelog.gz"):
                if doc.is_file():
                    text = gzip.decompress(doc.read_bytes()).decode("utf-8", "replace")
                    break
        m = re.search(r"^mintland \(([^)]+)\)", text, re.M)
        if m:
            return m.group(1)
    except Exception:
        pass
    try:
        import subprocess
        out = subprocess.run(["dpkg-query", "-W", "-f=${Version}", "mintland"],
                             capture_output=True, text=True, timeout=3).stdout
        if out.strip():
            return out.strip()
    except Exception:
        pass
    return None


def _data_dir():
    """Каталог с темами и превью.

    В дереве исходников это сам репозиторий; в установленном пакете —
    /usr/share/mintland (см. debian/install).
    """
    env = os.environ.get("MINTLAND_DATA")
    if env:
        return Path(env)
    if (HERE / "prototype").is_dir():
        return HERE
    return Path("/usr/share/mintland")


def _runtime_dir():
    """Каталог рабочего состояния: control.json, wall.pid, wall.log.

    В дереве исходников остаётся run/ (так удобнее для отладки). В
    установленном пакете /usr/lib/mintland только для чтения, поэтому
    состояние уходит в ~/.cache/mintland.
    """
    env = os.environ.get("MINTLAND_RUNTIME")
    if env:
        return Path(env)
    if os.access(HERE, os.W_OK):
        return HERE / "run"
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "mintland"


DATA = _data_dir()
PROTO = DATA / "prototype"
RUN = _runtime_dir()
CONFIG_DIR = Path.home() / ".config" / "mintland"
SETTINGS = CONFIG_DIR / "settings.json"
CONTROL = RUN / "control.json"
PIDFILE = RUN / "wall.pid"
THEMES_JSON = PROTO / "themes.json"


def script_env():
    """Окружение для wall-on.sh / wall-off.sh.

    Скрипты должны писать состояние туда же, куда и панель, независимо от
    того, запущены они из репозитория или из установленного пакета.
    """
    env = os.environ.copy()
    env["MINTLAND_RUNTIME"] = str(RUN)
    env["MINTLAND_DATA"] = str(DATA)
    return env


def ensure_desktop_shortcut():
    """Положить ярлык Mintland на рабочий стол (один раз).

    Нужен именно файл .desktop в каталоге рабочего стола, а не ссылка на
    /usr/share/applications: Nemo показывает на рабочем столе только такие
    файлы. Копируем установленный ярлык, чтобы описание и иконка совпадали
    с меню приложений.

    Отметка в ~/.config/mintland/desktop-shortcut не даёт создать ярлык
    повторно: если пользователь его удалил или переименовал, при следующем
    запуске мы не навязываем его снова.
    """
    marker = CONFIG_DIR / "desktop-shortcut"
    if marker.exists():
        return

    try:
        desktop = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP)
    except Exception:
        desktop = None
    if not desktop:
        return
    target = Path(desktop) / "Mintland.desktop"
    if target.exists():
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("created\n", encoding="utf-8")
        except Exception:
            pass
        return

    source = Path("/usr/share/applications/mintland.desktop")
    if source.is_file():
        try:
            text = source.read_text(encoding="utf-8")
        except Exception:
            return
    else:
        # Запасной вариант для запуска из дерева исходников.
        text = """[Desktop Entry]
Type=Application
Name=Mintland
Comment=Animated clickable desktop wallpaper for Cinnamon
Comment[ru]=Живые обои с кликабельными иконками для Cinnamon
Exec=mintland
Icon=mintland
Terminal=false
Categories=Settings;DesktopSettings;
OnlyShowIn=X-Cinnamon;
StartupNotify=true
StartupWMClass=Mintland
"""
    try:
        target.write_text(text, encoding="utf-8")
        target.chmod(0o755)
    except Exception:
        return

    # Nemo в некоторых версиях требует отметку «доверенный ярлык».
    # metadata::trusted — это gvfs-метаданные, не gsettings/dconf.
    try:
        subprocess.run(
            ["gio", "set", str(target), "metadata::trusted", "true"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except Exception:
        pass

    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("created\n", encoding="utf-8")
    except Exception:
        pass


AUTOSTART_DIR = (Path(os.environ.get("XDG_CONFIG_HOME") or
                       (Path.home() / ".config")) / "autostart")
AUTOSTART_FILE = AUTOSTART_DIR / "mintland-autostart.desktop"


def _desktop_quote(value):
    value = str(value)
    need = False
    for ch in value:
        if ch in ' \t\n"\'\\><~|&;$*()':
            need = True
            break
    if not need:
        return value
    return '"' + (value.replace("\\", "\\\\").replace('"', '\\"')
                  .replace("`", "\\`").replace("$", "\\$")) + '"'


def autostart_enabled():
    try:
        return AUTOSTART_FILE.is_file()
    except OSError:
        return False


def _autostart_exec_line():
    launcher = Path("/usr/bin/mintland")
    if launcher.is_file() and HERE == Path("/usr/lib/mintland"):
        return "/usr/bin/mintland --autostart --tray"
    return "%s %s --autostart --tray" % (
        _desktop_quote(sys.executable),
        _desktop_quote(str(HERE / "switcher.py")))


def set_autostart(enabled):
    try:
        if enabled:
            AUTOSTART_DIR.mkdir(parents=True, exist_ok=True)
            text = (
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Mintland\n"
                "Comment=Start the Mintland live wallpaper layer\n"
                "Comment[ru]=Запуск слоя живых обоев Mintland\n"
                "Exec=%s\n"
                "Icon=mintland\n"
                "Terminal=false\n"
                "NoDisplay=true\n"
                "X-GNOME-Autostart-enabled=true\n"
                "X-GNOME-Autostart-Delay=3\n"
            ) % _autostart_exec_line()
            tmp = AUTOSTART_FILE.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.chmod(0o644)
            os.replace(tmp, AUTOSTART_FILE)
        else:
            try:
                AUTOSTART_FILE.unlink()
            except FileNotFoundError:
                pass
        return True
    except Exception:
        return False


THEME_INFO = {
    "beach": {
        "name": "Пляж",
        "desc": "Песок, вода, пальмы, каяки и чайки.",
        "thumb": "docs/theme-beach.gif",
    },
    "meadow": {
        "name": "Луг",
        "desc": "Облака, мальчик с воздушным змеем и чёрный котёнок.",
        "thumb": "docs/theme-meadow.gif",
    },
    "night": {
        "name": "Ночь",
        "desc": "Звёздное небо, полярное сияние и туман; иконки в мягком ореоле.",
        "thumb": "docs/theme-night.gif",
    },
    "forest": {
        "name": "Лес",
        "desc": "Плоские деревья на траве; вокруг иконок — пустые поляны.",
        "thumb": "docs/theme-forest.gif",
    },
    "worldmap": {
        "name": "Старая карта",
        "desc": "Плотная рисованная карта: замки, леса, горы, реки и озёра.",
        "thumb": "docs/theme-worldmap.gif",
    },
    "pixelroom": {
        "name": "Пиксельная комната",
        "desc": "Пиксель-арт комната с видом на улицу: погода, время суток и кот на столе.",
        "thumb": "docs/theme-pixelroom.gif",
    },
}

GROUP_LABELS = {
    "beach": ["Берег", "Вода", "Элементы"],
    "meadow": ["Вокруг иконок", "Облака", "Персонажи"],
    "night": ["Иконки", "Небо", "Туман", "Воздух"],
    "forest": ["Лес"],
    "worldmap": ["Карта"],
    "pixelroom": ["Погода и вид", "Иконки"],
}

PARAM_LABELS = {
    "beach": {
        "sigma": "Расстояние до берега",
        "warp": "Извилистость берега",
        "shoal": "Прозрачная отмель",
        "shallow": "Ширина мелководья",
        "palms": "Кокосовые пальмы",
        "kayaks": "Каяки",
        "birds": "Чайки",
    },
    "meadow": {
        "sigma": "Облако вокруг иконок",
        "cover": "Облака на лугу",
        "flow": "Скорость движения",
        "showBoy": "Мальчик с воздушным змеем",
        "showCat": "Чёрный котёнок",
    },
    "night": {
        "halo": "Свечение вокруг иконок",
        "aurora": "Полярное сияние",
        "shoot": "Метеоры",
        "moon": "Луна",
        "mist": "Плотность тумана",
        "fireflies": "Светлячки",
    },
    "forest": {
        "trees": "Деревья",
        "glade": "Поляна",
    },
    "worldmap": {
        "density": "Плотность",
        "forest": "Леса",
        "roads": "Замки и дороги",
        "units": "Повозки",
        "island": "Отступ вокруг иконок",
        "birds": "Птицы",
    },
    "pixelroom": {
        "city": "Город для погоды",
        "citylabel": "Показывать город и температуру",
        "place": "Вид за окном",
        "weather": "Погода за окном",
        "room": "Освещение комнаты",
        "halo": "Размер свечения",
        "halobright": "Яркость свечения",
        "monitor": "Монитор (экран)",
        "laptop": "Ноутбук (экран)",
    },
}

# Наши подобранные значения по умолчанию (в themes.json у Beach 4 пальмы,
# 2 каяка и 3 чайки — это заметно дороже по CPU).
DEFAULT_OVERRIDES = {
    "beach": {"palms": 2, "kayaks": 1, "birds": 1},
}

THEME_ORDER = {"beach": 0, "meadow": 1, "night": 2, "forest": 3, "worldmap": 4, "pixelroom": 5}

# Разделы в переключателе: группируют темы по кнопкам сверху.
THEME_CATEGORIES = [
    {"id": "nature", "name_ru": "Природа", "name_en": "Nature"},
    {"id": "maps", "name_ru": "Карты", "name_en": "Maps"},
    {"id": "pixelart", "name_ru": "Пиксель-арт", "name_en": "Pixel art"},
]
THEME_CATEGORY = {
    "meadow": "nature", "night": "nature", "beach": "nature",
    "beach-turquoise": "nature", "lake": "nature", "sky": "nature",
    "ocean": "nature", "forest": "nature", "pinkforest": "nature",
    "lotus": "nature",
    "map": "maps", "citymap": "maps", "worldmap": "maps", "nauticalmap": "maps",
    "pixelroom": "pixelart",
}

# Единицы только латиницей/по-русски. Счётчики (пальмы, каяки, чайки)
# показываем без единиц: число и так понятно.
UNIT_LABELS = {
    "beach": {"sigma": "px", "shoal": "px", "shallow": "px"},
    "meadow": {"sigma": "px"},
    "night": {"halo": "px", "shoot": "шт", "fireflies": "шт"},
    "forest": {"trees": "шт", "glade": "px"},
    "worldmap": {"units": "шт", "birds": "шт"},
    "pixelroom": {"halo": "px"},
}


# ---------------------------------------------------------------------------
# Язык интерфейса
# ---------------------------------------------------------------------------
# Русский — основной язык разработки, английский — перевод и язык по
# умолчанию для всех локалей, кроме русской. Строки собраны в одном месте,
# а не разбросаны по вызовам: иначе при добавлении языка приходится искать
# их по всему файлу.
#
# Названия тем и подписи параметров берутся из themes.json, где лежит
# русский текст; английский — в UI["en"]["themes"] ниже.

UI = {
    "ru": {
        "app_title": "Mintland",
        "checking": "Проверка…",
        "layer_on": "Включить слой",
        "layer_off": "Выключить слой",
        "themes": "Тема",
        "params": "Параметры",
        "params_of": "Параметры темы «%s»",
        "params_fallback": "Параметры",
        "variant": "Вариант",
        "reset": "Сбросить тему",
        "saved": "Сохранено",
        "note": "Слой продолжает работать после закрытия окна.",
        "starting": "Запуск слоя…",
        "stopping": "Остановка слоя…",
        "on": "Слой включён",
        "off": "Слой выключен",
        "language": "Язык",
        "lang_auto": "Как в системе",
        "appearance": "Вид",
        "appearance_system": "Как в системе",
        "appearance_light": "Светлый вид",
        "appearance_dark": "Тёмный вид",
        "font": "Шрифт",
        "font_tooltip": "Шрифт интерфейса программы",
        "font_reset": "Системный шрифт",
        "monitor_scale": "Масштаб слоёв на мониторах",
        "monitor_scale_hint": "Масштабирует элементы живых тем на этом мониторе (кроме Пиксельной комнаты). Применяется сразу.",
        "monitor_name": "Монитор %d",
        "autostart": "Запускать при входе",
        "autostart_tooltip": "Запускать слой и значок в трее при входе в систему",
        "front_layer": "Передний слой",
        "front_layer_tooltip": "Эффекты поверх иконок; клики и правый клик проходят к рабочему столу",
        "tray_open": "Открыть Mintland",
        "tray_layer_on": "Включить слой",
        "tray_layer_off": "Выключить слой",
        "tray_autostart": "Запускать при входе",
        "tray_quit": "Выход",
        "about": "О программе",
        "about_comments": (
            "Живые обои для Linux-десктопов (Debian, Ubuntu, Linux Mint; X11 и Wayland)\n\n"
            "• Шесть анимированных тем: Пляж, Луг, Ночь, Лес, Старая карта, Пиксельная комната\n"
            "• Сцена под иконками: иконки остаются видимыми и кликабельными\n"
            "• Авто-пауза, мультимонитор, масштаб слоёв, дробное масштабирование Wayland и hotplug мониторов\n"
            "• Передний кликопрозрачный слой, автозапуск и трей, живой переключатель тем\n"
            "• Нативные интеграции XFCE, MATE и KDE; совместимость с Nemo\n\n"
            "Собственный код — MIT; файлы Deskland — GPL-3.0 (см. NOTICE)."
        ),
        "about_license": (
            "Собственный код Mintland распространяется под лицензией MIT.\n"
            "Файлы, производные от Deskland, — под GPL-3.0 (полный список в NOTICE)."
        ),
        "themes_en": {},
    },
    "en": {
        "app_title": "Mintland",
        "checking": "Checking…",
        "layer_on": "Turn layer on",
        "layer_off": "Turn layer off",
        "themes": "Theme",
        "params": "Settings",
        "params_of": "Settings for “%s”",
        "params_fallback": "Settings",
        "variant": "Variant",
        "reset": "Reset theme",
        "saved": "Saved",
        "note": "The layer keeps running after you close this window.",
        "starting": "Starting layer…",
        "stopping": "Stopping layer…",
        "on": "Layer is on",
        "off": "Layer is off",
        "language": "Language",
        "lang_auto": "System default",
        "appearance": "Appearance",
        "appearance_system": "System",
        "appearance_light": "Light view",
        "appearance_dark": "Dark view",
        "font": "Font",
        "font_tooltip": "Interface font of the program",
        "font_reset": "System font",
        "monitor_scale": "Layer scale per monitor",
        "monitor_scale_hint": "Scales live theme elements on this monitor (except Pixel room). Applied immediately.",
        "monitor_name": "Monitor %d",
        "autostart": "Start at login",
        "autostart_tooltip": "Start the layer and tray icon when logging in",
        "front_layer": "Front layer",
        "front_layer_tooltip": "Effects above icons; clicks and right-click pass through to the desktop",
        "tray_open": "Open Mintland",
        "tray_layer_on": "Turn layer on",
        "tray_layer_off": "Turn layer off",
        "tray_autostart": "Start at login",
        "tray_quit": "Quit",
        "about": "About",
        "about_comments": (
            "Live wallpaper for Linux desktops (Debian, Ubuntu, Linux Mint; X11 and Wayland)\n\n"
            "• Six animated themes: Beach, Meadow, Night, Forest, Old map, Pixel room\n"
            "• Scene under desktop icons: icons stay visible and clickable\n"
            "• Auto-pause, multi-monitor, layer scaling, Wayland fractional scaling and monitor hotplug\n"
            "• Front click-through layer, autostart and tray, live theme switcher\n"
            "• Native XFCE, MATE and KDE integrations; Nemo support\n\n"
            "Mintland's own code is MIT; Deskland-derived files are GPL-3.0 (see NOTICE)."
        ),
        "about_license": (
            "Mintland's own code is licensed under MIT.\n"
            "Files derived from Deskland are licensed under GPL-3.0 (see NOTICE for the full list)."
        ),
        # Английские названия тем, описания и подписи параметров.
        # Русские лежат в themes.json — он остаётся источником истины.
        "themes_en": {
            "beach": {
                "name": "Beach",
                "desc": "Sand, water, palms, kayaks and gulls.",
                "groups": ["Shore", "Water", "Elements"],
                "params": {
                    "sigma": "Distance to shore", "warp": "Winding shore",
                    "shoal": "Clear shallows", "shallow": "Shallow sea",
                    "palms": "Coconut palms", "kayaks": "Kayaks", "birds": "Gulls",
                },
                "variants": {"beach": "Day"},
            },
            "meadow": {
                "name": "Meadow",
                "desc": "Clouds, a boy with a kite, and a black kitten.",
                "groups": ["Around icons", "Clouds", "Characters"],
                "params": {
                    "sigma": "Cloud around icons", "cover": "Clouds over the meadow",
                    "flow": "Drift speed", "showBoy": "Boy with a kite",
                    "showCat": "Black kitten",
                },
                "variants": {"meadow": "Summer"},
            },
            "night": {
                "name": "Night",
                "desc": "A starry sky with aurora and mist; icons sit in a soft halo.",
                "groups": ["Icons", "Sky", "Mist", "Air"],
                "params": {
                    "halo": "Halo around icons", "aurora": "Aurora",
                    "shoot": "Shooting stars", "moon": "Moon", "mist": "Mist density",
                    "fireflies": "Fireflies",
                },
                "variants": {"polar": "Polar", "fireflies": "Fireflies"},
            },
            "forest": {
                "name": "Forest",
                "desc": "Flat trees on grass; your icons sit in clearings.",
                "groups": ["Forest", "Ground"],
                "params": {
                    "trees": "Trees",
                    "glade": "Clearing",
                },
                "variants": {"forest": "Forest"},
            },
            "worldmap": {
                "name": "Old map",
                "desc": "A dense hand-drawn map: castles, forests, mountains, rivers and lakes.",
                "groups": ["Map"],
                "params": {
                    "density": "Density", "forest": "Forests",
                    "roads": "Castles and roads", "units": "Carts",
                    "island": "Icon clearance",
                    "birds": "Birds",
                },
                "variants": {"worldmap": "Old map"},
            },
            "pixelroom": {
                "name": "Pixel room",
                "desc": "A cosy pixel-art room with a big window: real weather and time of day outside, warm glow around icons.",
                "groups": ["Weather & view", "Icons", "System stats"],
                "params": {
                    "city": "Weather city",
                    "citylabel": "Show city and temperature",
                    "place": "Window view",
                    "weather": "Weather outside",
                    "room": "Room lighting",
                    "halo": "Glow size",
                    "halobright": "Glow brightness",
                    "monitor": "Monitor screen",
                    "laptop": "Laptop screen",
                },
                "options": {
                    "city": ["My city (auto)", "Moscow", "Saint Petersburg", "Minsk", "Almaty", "Paris", "London", "Berlin", "Rome", "Istanbul", "New York", "Tokyo", "Seoul", "Kyoto", "Dubai", "Sydney"],
                    "place": ["Auto", "Countryside", "Sea", "Beach", "Mountains", "Big city", "Railway station", "Airport", "Stadium", "Desert", "Jungle", "Moscow", "Paris", "London", "New York", "Tokyo", "Kyoto", "Seoul", "Rome", "Venice", "Istanbul", "Dubai", "Sydney", "San Francisco", "Rio de Janeiro", "Berlin", "Random"],
                    "weather": ["Auto (forecast)", "Clear", "Partly cloudy", "Overcast", "Fog", "Rain", "Thunderstorm", "Snow", "Wind", "Random"],
                    "room": ["Auto", "Day", "Sunset", "Night", "Rainy night"],
                    "monitor": ["Off", "CPU", "RAM", "Disk", "Network", "Temps / battery"],
                    "laptop": ["Off", "CPU", "RAM", "Disk", "Network", "Temps / battery"],
                },
            },
        },
    },
}

SETTINGS_LANG = CONFIG_DIR / "lang"


def detect_lang():
    """Язык интерфейса: сохранённый выбор, иначе английский по умолчанию."""
    try:
        saved = SETTINGS_LANG.read_text(encoding="utf-8").strip()
        if saved in UI:
            return saved
    except Exception:
        pass
    return "en"


def load_registry():
    data = json.loads(THEMES_JSON.read_text(encoding="utf-8"))
    themes = [t for t in data.get("themes", [])
              if t.get("status") == "ready" and t.get("page")]
    themes.sort(key=lambda t: THEME_ORDER.get(t.get("id", ""), 99))
    return themes


def theme_defaults(theme):
    out = {}
    for group in theme.get("groups", []):
        for p in group.get("params", []):
            out[p["key"]] = p.get("default")
    # Вариант темы (см. variants в themes.json): обычная строка среди
    # параметров, но страница понимает её особо — переключает сразу
    # небо, холмы и набор значений.
    if theme.get("variants"):
        out["variant"] = theme.get("defaultVariant") or theme["variants"][0]["id"]
    out.update(DEFAULT_OVERRIDES.get(theme.get("id", ""), {}))
    return out


def parse_font_desc(font):
    """Разобрать строку шрифта GTK/Pango, вернуть FontDescription или None."""
    if not font:
        return None
    try:
        desc = Pango.FontDescription.from_string(str(font))
        if desc.get_family() and desc.get_size() > 0:
            return desc
    except Exception:
        pass
    return None


def load_state(themes):
    state = {
        "version": 1,
        "theme": themes[0]["id"] if themes else "beach",
        "ui_mode": "system",
        "font": "",
        "monitor_scale": [],
        "front_layer": False,
        "params": {t["id"]: theme_defaults(t) for t in themes},
    }
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return state
    tid = data.get("theme")
    if tid in state["params"]:
        state["theme"] = tid
    ui_mode = data.get("ui_mode")
    if ui_mode in ("system", "light", "dark"):
        state["ui_mode"] = ui_mode
    font = data.get("font")
    if isinstance(font, str) and font.strip() and parse_font_desc(font.strip()):
        state["font"] = font.strip()
    if isinstance(data.get("front_layer"), bool):
        state["front_layer"] = data["front_layer"]
    scales = data.get("monitor_scale")
    if isinstance(scales, list):
        cleaned = []
        for value in scales:
            try:
                z = float(value)
            except (TypeError, ValueError):
                z = 1.0
            if not (z > 0):
                z = 1.0
            cleaned.append(max(1.0, min(3.0, z)))
        state["monitor_scale"] = cleaned
    saved = data.get("params")
    if isinstance(saved, dict):
        for theme_id, vals in saved.items():
            if theme_id in state["params"] and isinstance(vals, dict):
                for key, value in vals.items():
                    if key in state["params"][theme_id]:
                        state["params"][theme_id][key] = value
    return state


def save_state(state):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, SETTINGS)


def write_control(state, theme_id, themes, lang=None):
    theme = next((t for t in themes if t["id"] == theme_id), None)
    if theme is None:
        return
    params = dict(state["params"].get(theme_id, {}))
    data = {
        "seq": time.time_ns(),
        "theme": theme_id,
        "html": str((PROTO / theme["page"]).resolve()),
        "params": params,
        "monitor_scale": list(state.get("monitor_scale") or []),
        "front": bool(state.get("front_layer", False)),
        "lang": lang if lang in UI else detect_lang(),
    }
    RUN.mkdir(parents=True, exist_ok=True)
    tmp = CONTROL.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, CONTROL)


MONITOR_SCALE_OPTIONS = (1.0, 1.25, 1.5, 1.75, 2.0)


def _muffin_display_monitors():
    """Логические мониторы Muffin: {(x, y): {name, pw, ph, scale}}."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync(
            "org.cinnamon.Muffin.DisplayConfig",
            "/org/cinnamon/Muffin/DisplayConfig",
            "org.cinnamon.Muffin.DisplayConfig",
            "GetCurrentState", None,
            GLib.VariantType.new(
                "(ua((ssss)a(siiddada{sv})a{sv})"
                "a(iiduba(ssss)a{sv})a{sv})"),
            Gio.DBusCallFlags.NONE, 500, None)
        _serial, monitors, logical, _props = res.unpack()
        current = {}
        for spec, modes, _mprops in monitors:
            for mode in modes:
                if isinstance(mode[-1], dict) and mode[-1].get("is-current"):
                    current[spec[0]] = (mode[1], mode[2])
                    break
        result = {}
        for lm in logical:
            x, y, scale, _transform, _primary, mons, _lmprops = lm
            if not mons:
                continue
            conn = mons[0][0]
            pw, ph = current.get(conn, (0, 0))
            result[(x, y)] = {
                "name": conn, "pw": pw, "ph": ph, "scale": scale,
            }
        return result
    except Exception:
        return {}


def detect_monitors_for_ui():
    """Мониторы в порядке Gdk с именами разъёмов из xrandr (если есть)."""
    monitors = []
    try:
        display = Gdk.Display.get_default()
        if display is not None:
            for i in range(display.get_n_monitors()):
                m = display.get_monitor(i)
                if m is None:
                    continue
                g = m.get_geometry()
                monitors.append({
                    "x": g.x, "y": g.y, "w": g.width, "h": g.height,
                    "name": "",
                })
    except Exception:
        monitors = []
    xrandr = []
    try:
        out = subprocess.run(["xrandr", "--listmonitors"], capture_output=True,
                             text=True, timeout=3).stdout
        for line in out.splitlines()[1:]:
            toks = line.split()
            if len(toks) < 3:
                continue
            name = toks[-1]
            geom = None
            for tok in toks:
                if tok.count("/") < 2 or tok.count("+") < 2:
                    continue
                try:
                    parts = tok.split("+")
                    segs = parts[0].split("/")
                    w = int(segs[0])
                    h = int(segs[1].split("x")[1])
                    ox, oy = int(parts[1]), int(parts[2])
                    geom = (ox, oy, w, h)
                except (IndexError, ValueError):
                    geom = None
                break
            if geom is not None:
                xrandr.append({"name": name, "x": geom[0], "y": geom[1],
                               "w": geom[2], "h": geom[3]})
    except Exception:
        xrandr = []
    for i, mon in enumerate(monitors):
        match = None
        for entry in xrandr:
            if (entry["x"], entry["y"], entry["w"], entry["h"]) == (
                    mon["x"], mon["y"], mon["w"], mon["h"]):
                match = entry
                break
        if match is None and len(xrandr) == len(monitors):
            match = xrandr[i]
        if match is not None:
            mon["name"] = match["name"]
    # На Wayland физическое разрешение и системный масштаб монитора знает
    # Muffin DisplayConfig (xrandr под XWayland даёт не физические пиксели).
    dc = _muffin_display_monitors()
    for mon in monitors:
        info = dc.get((mon["x"], mon["y"]))
        if not info:
            continue
        if info.get("name") and not mon.get("name"):
            mon["name"] = info["name"]
        if info.get("pw") and info.get("ph"):
            mon["w"], mon["h"] = info["pw"], info["ph"]
        if info.get("scale"):
            mon["system_scale"] = info["scale"]
    return monitors


def _is_themehost_cmdline(raw):
    for part in raw.split(b"\0"):
        if part.endswith(b"/themehost.py") or part == b"themehost.py":
            return True
    return False


def _any_themehost_pid():
    """Найти themehost.py, даже если он запущен из другого runtime (run/ vs ~/.cache)."""
    try:
        entries = os.listdir("/proc")
    except OSError:
        return None
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            raw = Path("/proc/%s/cmdline" % entry).read_bytes()
        except OSError:
            continue
        if _is_themehost_cmdline(raw):
            return int(entry)
    return None


def is_running():
    try:
        pid = int(PIDFILE.read_text(encoding="utf-8").strip())
    except Exception:
        pid = None
    if pid is not None:
        try:
            cmd = Path("/proc/%d/cmdline" % pid).read_bytes().replace(b"\0", b" ").decode(errors="replace")
            if "themehost.py" in cmd:
                return True
        except Exception:
            pass
    # PID-файл может лежать в другом runtime (например, слой запущен из
    # репозитория, а переключатель — из установленного пакета, или наоборот).
    return _any_themehost_pid() is not None


class AnimatedThumb(Gtk.DrawingArea):
    """Анимированный GIF-превью, вписанный в заданный размер."""

    def __init__(self, path, width, height):
        super().__init__()
        self.width = width
        self.height = height
        self.path = None
        self.anim = None
        self.iter = None
        self.scaled = None
        self.timer = None
        self.set_size_request(width, height)
        self.connect("draw", self._on_draw)
        self.connect("destroy", self._on_destroy)
        self.load(path)
        self.timer = GLib.timeout_add(100, self._tick)

    def load(self, path):
        """Подменить превью, не пересоздавая виджет.

        Нужно для вариантов темы: одна карточка, но у каждого варианта
        своя анимация. Пересоздавать виджет пришлось бы вместе с
        раскладкой, а так меняется только источник кадров.
        """
        path = Path(path)
        if self.path == path:
            return
        self.path = path
        self.anim = GdkPixbuf.PixbufAnimation.new_from_file(str(path))
        self.iter = self.anim.get_iter(None)
        self.scaled = None
        self.queue_draw()

    def _tick(self):
        if self.iter is None:
            return True
        changed = self.iter.advance(None)
        if not changed:
            self.iter = self.anim.get_iter(None)
            changed = True
        if changed:
            self.scaled = None
            self.queue_draw()
        return True

    def _on_draw(self, _widget, cr):
        if self.scaled is None:
            pb = self.iter.get_pixbuf()
            self.scaled = pb.scale_simple(self.width, self.height,
                                          GdkPixbuf.InterpType.BILINEAR)
        Gdk.cairo_set_source_pixbuf(cr, self.scaled, 0, 0)
        cr.paint()
        return False

    def _on_destroy(self, _widget):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None


def t(lang, key):
    """Одна надпись интерфейса."""
    return UI.get(lang, UI["en"]).get(key, UI["en"].get(key, key))


def theme_text(lang, tid, field, default=None):
    """Название, описание или подписи темы на выбранном языке.

    Русский текст — в themes.json, английский — в UI["en"]["themes_en"].
    Если перевода нет, возвращаем русский: пустая карточка хуже, чем
    карточка с непереведённым названием.
    """
    if lang != "ru":
        tr = UI["en"]["themes_en"].get(tid, {})
        if field in tr:
            return tr[field]
    return default


def param_text(lang, tid, key, default):
    """Подпись параметра: русская из themes.json, английская из словаря."""
    if lang != "ru":
        tr = UI["en"]["themes_en"].get(tid, {}).get("params", {})
        if key in tr:
            return tr[key]
    return default


def group_text(lang, tid, gi, default):
    if lang != "ru":
        tr = UI["en"]["themes_en"].get(tid, {}).get("groups", [])
        if gi < len(tr):
            return tr[gi]
    return default


def variant_text(lang, tid, vid, default):
    if lang != "ru":
        tr = UI["en"]["themes_en"].get(tid, {}).get("variants", {})
        if vid in tr:
            return tr[vid]
    return default


def fmt_value(p, value, theme_id, lang="en"):
    fmt = p.get("format")
    if fmt == "percent":
        return "%d%%" % round(float(value) * 100)
    if fmt == "times":
        return "×%.2f" % float(value)
    step = p.get("step", 1)
    if isinstance(step, (int, float)) and float(step).is_integer():
        text = str(int(round(float(value))))
    else:
        text = "%.2f" % float(value)
    unit = UNIT_LABELS.get(theme_id, {}).get(p["key"])
    if unit is None:
        unit = p.get("unit") or ""
        if any("\u4e00" <= ch <= "\u9fff" for ch in unit):
            unit = ""
    # Счётчики в английском идут без единицы: «1 pcs» неверно, а «1 pc»
    # ради одного слова не стоит формы множественного числа. В русском
    # единицу тоже не показываем — см. комментарий у UNIT_LABELS.
    if lang == "en" and unit == "шт":
        unit = ""
    return (text + " " + unit) if unit else text


class Switcher(Gtk.Window):
    def __init__(self, themes, tray_mode=False, autostart_layer=False):
        version = app_version()
        title = "Mintland v" + version if version else "Mintland"
        super().__init__(title=title)
        try:
            GLib.set_prgname("mintland")
            GLib.set_application_name("Mintland")
        except Exception:
            pass
        try:
            self.set_wmclass("mintland", "Mintland")
        except Exception:
            pass
        self.lang = detect_lang()
        self._start_hidden = bool(tray_mode)
        self._autostart_layer = bool(autostart_layer)
        self._updating_autostart = False
        self._tray_icon = None
        self._tray_indicator = None
        self._tray_menu = None
        self._tray_items = {}
        self.themes = themes
        self.theme_by_id = {t["id"]: t for t in themes}
        self.state = load_state(themes)
        self.theme_id = self.state["theme"]
        self.monitors = detect_monitors_for_ui()
        scales = self.state.setdefault("monitor_scale", [])
        while len(scales) < len(self.monitors):
            scales.append(1.0)
        self.cards = {}
        self.thumbs = {}
        self.value_labels = {}
        self._save_timer = None
        self._busy_until = 0.0
        self._updating = False
        self._updating_font_btn = False

        self.set_default_size(1160, 636)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_border_width(12)
        self.set_icon_name("mintland")
        self.connect("delete-event", self._on_delete_event)
        self.connect("destroy", Gtk.main_quit)

        self._install_css()
        self._build_ui()
        self._select_theme(self.theme_id, initial=True)
        self._persist_now()
        self._init_tray()
        GLib.timeout_add(1000, self._refresh_status)
        self._refresh_status()
        if not self._start_hidden:
            self.show_all()
            # show_all() сбрасывает Gtk.Stack на первую страницу — возвращаем
            # раздел выбранной темы (иначе при старте со «Старой картой» или
            # «Пиксельной комнатой» показывались бы карточки «Природы»).
            self._set_category(self.active_category)
        else:
            self.hide()
        if self._autostart_layer:
            GLib.timeout_add(300, self._autostart_start_layer)

    # ---------- внешний вид ----------

    def _install_css(self):
        settings = Gtk.Settings.get_default()
        try:
            self._system_prefers_dark = bool(
                settings.get_property("gtk-application-prefer-dark-theme"))
        except Exception:
            self._system_prefers_dark = False
        self._css_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self._css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        # Следим за системной темой, чтобы режим "Как в системе" обновлялся.
        try:
            settings.connect("notify::gtk-application-prefer-dark-theme", self._on_system_theme_changed)
            settings.connect("notify::gtk-theme-name", self._on_system_theme_changed)
        except Exception:
            pass
        self._apply_appearance()

    def _on_system_theme_changed(self, *_args):
        if getattr(self, "_applying_appearance", False):
            return
        mode = self.state.get("ui_mode", "system")
        # В ручных режимах тоже пере-применяем, чтобы системное переключение
        # не перетягивало вид программы.
        if mode in ("system", "light", "dark"):
            self._apply_appearance()

    def _apply_appearance(self):
        if getattr(self, "_applying_appearance", False):
            return
        self._applying_appearance = True
        try:
            self._apply_appearance_inner()
        finally:
            self._applying_appearance = False

    def _font_css(self):
        """CSS для выбранного в программе шрифта (пусто — системный)."""
        desc = parse_font_desc(self.state.get("font"))
        if desc is None:
            return ""
        decls = []
        family = desc.get_family()
        if family:
            family = family.replace("\\", "\\\\").replace('"', '\\"')
            decls.append('font-family: "%s";' % family)
        size = desc.get_size() / float(Pango.SCALE)
        if size > 0:
            size_txt = ("%.2f" % size).rstrip("0").rstrip(".")
            decls.append("font-size: %spt;" % size_txt)
        if desc.get_style() in (Pango.Style.ITALIC, Pango.Style.OBLIQUE):
            decls.append("font-style: italic;")
        if int(desc.get_weight()) >= 600:
            decls.append("font-weight: bold;")
        return "* { " + " ".join(decls) + " }"

    def _apply_appearance_inner(self):
        mode = self.state.get("ui_mode", "system")
        settings = Gtk.Settings.get_default()
        if mode == "dark":
            settings.set_property("gtk-application-prefer-dark-theme", True)
            cream = ""
            tab_bg = "#3a3a3a"
            tab_dot = "alpha(#9a9a9a, 0.35)"
            tab_border = "#6a6a6a"
            tab_fg = "#e6e6e6"
        elif mode == "light":
            settings.set_property("gtk-application-prefer-dark-theme", False)
            cream = """
            window { background-color: #fbf6ea; color: #2b2b2b; }
            label, button, combobox, combobox * , entry, entry * { color: #2b2b2b; }
            .hint { color: #5a5a5a; }
            tooltip.background {
                background-color: #fbf6ea;
                color: #2b2b2b;
                border: 1px solid #b58a6a;
                border-radius: 8px;
            }
            tooltip label { color: #2b2b2b; }
            """
            tab_bg = "#f3e8dd"
            tab_dot = "alpha(#b88a6a, 0.45)"
            tab_border = "#b58a6a"
            tab_fg = "#3a2a1f"
        else:
            # system: не трогаем prefer-dark-theme, только читаем
            try:
                prefers_dark = bool(settings.get_property("gtk-application-prefer-dark-theme"))
            except Exception:
                prefers_dark = getattr(self, "_system_prefers_dark", False)
            try:
                theme_name = (settings.get_property("gtk-theme-name") or "").lower()
                if "dark" in theme_name:
                    prefers_dark = True
            except Exception:
                pass
            cream = ""
            if prefers_dark:
                tab_bg = "#3a3a3a"
                tab_dot = "alpha(#9a9a9a, 0.35)"
                tab_border = "#6a6a6a"
                tab_fg = "#e6e6e6"
            else:
                tab_bg = "#f3e8dd"
                tab_dot = "alpha(#b88a6a, 0.45)"
                tab_border = "#b58a6a"
                tab_fg = "#3a2a1f"
        font_css = self._font_css()
        prefix = (font_css + "\n" + cream) if font_css else cream
        css = """
        %s
        .tab-button {
            padding: 6px 10px;
            border-radius: 8px;
            border: 1px solid %s;
            background-color: %s;
            color: %s;
            background-image: radial-gradient(%s 0.8px, transparent 0.8px);
            background-size: 6px 6px;
        }
        .tab-button.active {
            font-weight: bold;
            background-color: alpha(#3584e4, 0.18);
            background-image: none;
            border-color: #3584e4;
        }
        .on-button { background: #c9f2c9; color: #1f5a2a; border-color: #9fd89f; }
        .on-button:hover { background: #b9eab9; }
        .off-button { background: #f7d6de; color: #7a2e43; border-color: #e8b7c5; }
        .off-button:hover { background: #f2c8d3; }
        .theme-card {
            padding: 8px;
            border: 1px solid #8b6a4f;
            border-radius: 12px;
            background-image: none;
            box-shadow: none;
        }
        .theme-card:hover { background-color: alpha(currentColor, 0.06); }
        .theme-card.selected {
            border-color: #3584e4;
            background-color: alpha(#3584e4, 0.12);
        }
        .group-title { font-weight: bold; margin-top: 6px; }
        .param-label { font-size: 92%%; }
        .value-label { font-feature-settings: "tnum"; }
        .hint { font-size: 85%%; opacity: 0.7; }
        """ % (prefix, tab_border, tab_bg, tab_fg, tab_dot)
        self._css_provider.load_from_data(css.encode("utf-8"))

    def _build_ui(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.add(outer)

        # верхняя строка: кнопки справа, статус под ними
        status_row = Gtk.Box(spacing=8)
        left_spacer = Gtk.Label(label="")
        status_row.pack_start(left_spacer, True, True, 0)

        right_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        btn_row = Gtk.Box(spacing=8)

        self.lang_btn = Gtk.ComboBoxText()
        self.lang_btn.append("ru", "Русский")
        self.lang_btn.append("en", "English")
        self.lang_btn.set_active_id(self.lang)
        self.lang_btn.set_tooltip_text(t(self.lang, "language"))
        self.lang_btn.connect("changed", self._on_lang)
        btn_row.pack_start(self.lang_btn, False, False, 0)

        self.mode_btn = Gtk.ComboBoxText()
        self.mode_btn.append("system", t(self.lang, "appearance_system"))
        self.mode_btn.append("light", t(self.lang, "appearance_light"))
        self.mode_btn.append("dark", t(self.lang, "appearance_dark"))
        self.mode_btn.set_active_id(self.state.get("ui_mode", "system"))
        self.mode_btn.set_tooltip_text(t(self.lang, "appearance"))
        self.mode_btn.connect("changed", self._on_ui_mode)
        btn_row.pack_start(self.mode_btn, False, False, 0)

        self.font_btn = Gtk.FontButton()
        self.font_btn.set_use_font(False)
        self.font_btn.set_use_size(True)
        self.font_btn.set_title(t(self.lang, "font"))
        self.font_btn.set_tooltip_text(t(self.lang, "font_tooltip"))
        self._set_font_button_font(self.state.get("font"))
        self.font_btn.connect("font-set", self._on_font_set)
        self.font_btn.connect("notify::font", self._on_font_set)
        btn_row.pack_start(self.font_btn, False, False, 0)

        self.font_reset_btn = Gtk.Button(label="↺")
        self.font_reset_btn.set_tooltip_text(t(self.lang, "font_reset"))
        self.font_reset_btn.connect("clicked", self._on_font_reset)
        btn_row.pack_start(self.font_reset_btn, False, False, 0)

        self.start_btn = Gtk.Button(label=t(self.lang, "layer_on"))
        self.stop_btn = Gtk.Button(label=t(self.lang, "layer_off"))
        self.start_btn.get_style_context().add_class("on-button")
        self.stop_btn.get_style_context().add_class("off-button")
        self.start_btn.connect("clicked", self._on_start)
        self.stop_btn.connect("clicked", self._on_stop)
        btn_row.pack_start(self.start_btn, False, False, 0)
        btn_row.pack_start(self.stop_btn, False, False, 0)

        self.about_btn = Gtk.Button(label=t(self.lang, "about"))
        self.about_btn.connect("clicked", self._on_about)
        btn_row.pack_start(self.about_btn, False, False, 0)

        right_box.pack_start(btn_row, False, False, 0)

        self.status_label = Gtk.Label(label=t(self.lang, "checking"))
        self.status_label.set_xalign(1)
        self.status_label.get_style_context().add_class("hint")
        right_box.pack_start(self.status_label, False, False, 0)

        status_row.pack_end(right_box, False, False, 0)
        outer.pack_start(status_row, False, False, 0)

        # карточки тем
        self.theme_title = Gtk.Label(label=t(self.lang, "themes"))
        self.theme_title.set_xalign(0)
        self.theme_title.get_style_context().add_class("group-title")
        outer.pack_start(self.theme_title, False, False, 0)

        # Разделы тем: кнопки сверху переключают каталог (как подразделы в LinFix).
        self.active_category = THEME_CATEGORY.get(self.theme_id, "nature")
        self.category_buttons = {}
        cat_row = Gtk.Box(spacing=6)
        cat_row.set_homogeneous(True)
        outer.pack_start(cat_row, False, False, 0)

        self.theme_stack = Gtk.Stack()
        self.theme_stack.set_homogeneous(False)
        outer.pack_start(self.theme_stack, False, False, 0)

        for cat in THEME_CATEGORIES:
            label = cat["name_ru"] if self.lang == "ru" else cat["name_en"]
            btn = Gtk.Button(label=label)
            btn.get_style_context().add_class("tab-button")
            btn.connect("clicked", lambda _b, cid=cat["id"]: self._set_category(cid))
            self.category_buttons[cat["id"]] = btn
            cat_row.pack_start(btn, True, True, 0)

            row = Gtk.FlowBox()
            row.set_selection_mode(Gtk.SelectionMode.NONE)
            row.set_max_children_per_line(8)
            row.set_min_children_per_line(1)
            row.set_column_spacing(8)
            row.set_row_spacing(8)
            row.set_homogeneous(False)
            self.theme_stack.add_named(row, cat["id"])

        for theme in self.themes:
            cat_id = THEME_CATEGORY.get(theme["id"], "nature")
            page = self.theme_stack.get_child_by_name(cat_id) or self.theme_stack.get_child_by_name("nature")
            page.add(self._make_theme_card(theme))

        self._set_category(self.active_category)

        self.scale_title = None
        self.monitor_combos = {}
        self.monitor_labels = {}
        if self.monitors:
            self.scale_title = Gtk.Label(label=t(self.lang, "monitor_scale"))
            self.scale_title.set_xalign(0)
            self.scale_title.get_style_context().add_class("group-title")
            outer.pack_start(self.scale_title, False, False, 0)
            scale_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            for idx, mon in enumerate(self.monitors):
                row = Gtk.Box(spacing=8)
                label = Gtk.Label(label=self._monitor_label(idx))
                label.set_xalign(0)
                label.set_size_request(260, -1)
                label.get_style_context().add_class("param-label")
                combo = Gtk.ComboBoxText()
                for val in MONITOR_SCALE_OPTIONS:
                    combo.append(str(val), "%d%%" % int(round(val * 100)))
                cur = 1.0
                if idx < len(self.state["monitor_scale"]):
                    cur = float(self.state["monitor_scale"][idx])
                nearest = min(MONITOR_SCALE_OPTIONS,
                              key=lambda v: abs(v - cur))
                combo.set_active_id(str(nearest))
                combo.set_tooltip_text(t(self.lang, "monitor_scale_hint"))
                combo.connect("changed",
                              lambda c, i=idx: self._on_monitor_scale(c, i))
                row.pack_start(label, False, False, 0)
                row.pack_end(combo, False, False, 0)
                scale_box.pack_start(row, False, False, 0)
                self.monitor_labels[idx] = label
                self.monitor_combos[idx] = combo
            outer.pack_start(scale_box, False, False, 0)

        outer.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)

        # параметры
        self.settings_title = Gtk.Label(label=t(self.lang, "params"))
        self.settings_title.set_xalign(0)
        self.settings_title.get_style_context().add_class("group-title")
        outer.pack_start(self.settings_title, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_overlay_scrolling(False)
        scroll.set_vexpand(True)
        self.settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.settings_box.set_margin_end(8)
        scroll.add(self.settings_box)
        outer.pack_start(scroll, True, True, 0)

        footer = Gtk.Box(spacing=8)
        self.reset_btn = Gtk.Button(label=t(self.lang, "reset"))
        self.reset_btn.connect("clicked", self._on_reset)
        footer.pack_start(self.reset_btn, False, False, 0)
        self.autostart_check = Gtk.CheckButton(label=t(self.lang, "autostart"))
        self.autostart_check.set_tooltip_text(t(self.lang, "autostart_tooltip"))
        self.autostart_check.set_active(autostart_enabled())
        self.autostart_check.connect("toggled", self._on_autostart_toggled)
        footer.pack_start(self.autostart_check, False, False, 0)
        self.front_check = Gtk.CheckButton(label=t(self.lang, "front_layer"))
        self.front_check.set_tooltip_text(t(self.lang, "front_layer_tooltip"))
        self.front_check.set_active(bool(self.state.get("front_layer", False)))
        self.front_check.connect("toggled", self._on_front_toggled)
        footer.pack_start(self.front_check, False, False, 0)
        self.saved_label = Gtk.Label(label="")
        self.saved_label.set_xalign(1)
        footer.pack_end(self.saved_label, True, True, 0)
        outer.pack_start(footer, False, False, 0)

        # Подпись внизу тоже переводится: держим ссылку на неё.
        self.note_label = Gtk.Label(label=t(self.lang, "note"))
        self.note_label.set_xalign(0)
        self.note_label.get_style_context().add_class("hint")
        outer.pack_start(self.note_label, False, False, 0)

        self._update_font_reset()
        self._set_category(self.active_category)

    def _monitor_label(self, idx):
        mon = self.monitors[idx]
        name = mon.get("name") or (t(self.lang, "monitor_name") % (idx + 1))
        label = "%s · %d×%d" % (name, mon.get("w", 0), mon.get("h", 0))
        scale = mon.get("system_scale")
        try:
            if scale and abs(float(scale) - 1.0) > 0.01:
                label += " · %d%%" % int(round(float(scale) * 100))
        except (TypeError, ValueError):
            pass
        return label

    def _on_monitor_scale(self, combo, idx):
        if self._updating:
            return
        try:
            value = float(combo.get_active_id())
        except (TypeError, ValueError):
            return
        scales = self.state.setdefault("monitor_scale", [])
        while len(scales) <= idx:
            scales.append(1.0)
        if abs(float(scales[idx]) - value) < 1e-6:
            return
        scales[idx] = value
        self._schedule_persist()

    def _set_category(self, cat_id):
        if cat_id not in self.category_buttons:
            cat_id = "nature"
        self.active_category = cat_id
        if hasattr(self, "theme_stack"):
            self.theme_stack.set_visible_child_name(cat_id)
        for cid, btn in self.category_buttons.items():
            ctx = btn.get_style_context()
            if cid == cat_id:
                ctx.add_class("active")
            else:
                ctx.remove_class("active")

    def _make_theme_card(self, theme):
        tid = theme["id"]
        info = THEME_INFO.get(tid, {})
        card = Gtk.Button()
        card.set_relief(Gtk.ReliefStyle.NONE)
        card.get_style_context().add_class("theme-card")
        card.set_tooltip_text(theme_text(self.lang, tid, "desc", info.get("desc", "")))
        card.set_hexpand(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        thumb = self._make_thumb(tid)
        thumb.set_halign(Gtk.Align.CENTER)
        self.thumbs[tid] = thumb
        box.pack_start(thumb, True, False, 0)
        name = Gtk.Label(label=theme_text(self.lang, tid, "name", info.get("name", tid)))
        name.set_xalign(0.5)
        box.pack_start(name, False, False, 0)
        desc = Gtk.Label(label=theme_text(self.lang, tid, "desc", info.get("desc", "")))
        desc.set_xalign(0.5)
        desc.set_line_wrap(True)
        desc.set_max_width_chars(22)
        desc.get_style_context().add_class("hint")
        desc.set_lines(2)
        desc.set_ellipsize(3)
        box.pack_start(desc, False, False, 0)
        card.add(box)
        card.connect("clicked", lambda _b, t=tid: self._select_theme(t))
        self.cards[tid] = card
        return card

    def _thumb_path(self, tid, variant=None):
        """Файл превью для темы и её варианта.

        У варианта может быть своё превью (поле `thumb` в записи варианта,
        путь от корня репозитория). Нет своего — берём превью темы.
        """
        theme = self.theme_by_id.get(tid) or {}
        if variant:
            for v in theme.get("variants", []):
                if v["id"] == variant and v.get("thumb"):
                    return DATA / v["thumb"]
        info = THEME_INFO.get(tid, {})
        return DATA / info.get("thumb", "prototype/thumbs/%s.webp" % tid)

    def _make_thumb(self, tid):
        info = THEME_INFO.get(tid, {})
        width, height = 168, 70
        path = self._thumb_path(tid, self.state["params"].get(tid, {}).get("variant"))
        try:
            return AnimatedThumb(path, width, height)
        except Exception:
            try:
                # Запасной вариант — статичное превью из Deskland.
                pb = GdkPixbuf.Pixbuf.new_from_file(
                    str(PROTO / "thumbs" / ("%s.webp" % tid)))
                pb = pb.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
                img = Gtk.Image.new_from_pixbuf(pb)
            except Exception:
                img = Gtk.Image.new_from_icon_name(
                    "preferences-desktop-wallpaper", Gtk.IconSize.DIALOG)
        img.set_size_request(width, height)
        return img

    # ---------- выбор темы и параметры ----------

    def _select_theme(self, tid, initial=False):
        if tid not in self.theme_by_id:
            return
        self.theme_id = tid
        self.state["theme"] = tid
        # Показываем раздел выбранной темы.
        want_cat = THEME_CATEGORY.get(tid, "nature")
        if hasattr(self, "category_buttons") and want_cat != self.active_category:
            self._set_category(want_cat)
        for card_id, card in self.cards.items():
            ctx = card.get_style_context()
            if card_id == tid:
                ctx.add_class("selected")
            else:
                ctx.remove_class("selected")
        info = THEME_INFO.get(tid, {})
        name = theme_text(self.lang, tid, "name", info.get("name", tid))
        self.settings_title.set_text(t(self.lang, "params_of") % name)
        self._rebuild_settings()
        if not initial:
            self._schedule_persist()

    def _rebuild_settings(self):
        # При destroy/show_all GTK может дёргать value-changed у старых
        # слайдеров — не даём этому перезаписать сохранённые параметры.
        self._updating = True
        try:
            for child in self.settings_box.get_children():
                child.destroy()
            self.value_labels.clear()
            theme = self.theme_by_id[self.theme_id]
            group_labels = GROUP_LABELS.get(self.theme_id, [])
            if theme.get("variants"):
                self.settings_box.pack_start(self._make_variant_row(theme), False, False, 0)
            current = self.state["params"][self.theme_id].get("variant")
            for gi, group in enumerate(theme.get("groups", [])):
                # Группа может состоять целиком из параметров другого
                # варианта — тогда заголовок тоже не нужен.
                shown = [p for p in group.get("params", [])
                         if self._param_applies(p, current)]
                if not shown:
                    continue
                glabel = group_labels[gi] if gi < len(group_labels) else t(self.lang, "params")
                title = Gtk.Label(label=group_text(self.lang, self.theme_id, gi, glabel))
                title.set_xalign(0)
                title.get_style_context().add_class("group-title")
                self.settings_box.pack_start(title, False, False, 0)
                for p in shown:
                    row = self._make_param_row(p)
                    if row is not None:
                        self.settings_box.pack_start(row, False, False, 0)
            self.settings_box.show_all()
        finally:
            self._updating = False

    def _make_variant_row(self, theme):
        """Переключатель вариантов темы: сегментированные кнопки.

        Вариант — это не отдельная карточка в списке тем, а подвид внутри
        неё. Так список не растёт, а пользователь видит, что перед ним одна
        тема в двух видах, а не две похожие темы.
        """
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        title = Gtk.Label(label=t(self.lang, "variant"))
        title.set_xalign(0)
        title.get_style_context().add_class("group-title")
        box.pack_start(title, False, False, 0)

        row = Gtk.Box(spacing=6)
        row.get_style_context().add_class("linked")
        current = self.state["params"][self.theme_id].get("variant")
        buttons = {}
        for v in theme["variants"]:
            btn = Gtk.ToggleButton(label=variant_text(self.lang, self.theme_id,
                                                      v["id"], v.get("name", v["id"])))
            btn.set_tooltip_text(v.get("desc", ""))
            if v["id"] == current:
                btn.set_active(True)
            btn.connect("clicked", lambda b, vid=v["id"]: self._on_variant(vid, buttons))
            buttons[v["id"]] = btn
            row.pack_start(btn, True, True, 0)
        box.pack_start(row, False, False, 0)
        return box

    def _on_variant(self, vid, buttons):
        if self._updating:
            return
        for bid, btn in buttons.items():
            btn.set_active(bid == vid)
        params = self.state["params"][self.theme_id]
        params["variant"] = vid
        # У варианта свои значения параметров: подставляем их, чтобы и
        # ползунки, и сцена показывали одно и то же. Без этого страница
        # получала новый вариант вместе со старыми числами и перекрывала
        # ими то, что вариант только что выставил.
        theme = self.theme_by_id[self.theme_id]
        for v in theme.get("variants", []):
            if v["id"] == vid:
                params.update(v.get("params", {}))
                break
        self._sync_thumb(self.theme_id)
        self._rebuild_settings()
        self._schedule_persist()

    def _sync_thumb(self, tid):
        """Показать в карточке превью текущего варианта.

        Карточка одна, вариантов у неё может быть несколько: превью
        подменяется, чтобы карточка показывала то, что сейчас на столе.
        """
        thumb = self.thumbs.get(tid)
        if thumb is None:
            return
        path = self._thumb_path(tid, self.state["params"].get(tid, {}).get("variant"))
        if isinstance(thumb, AnimatedThumb):
            try:
                thumb.load(path)
                return
            except Exception:
                pass
        if not path.is_file():
            return
        parent = thumb.get_parent()
        if parent is None:
            return
        new_thumb = self._make_thumb(tid)
        new_thumb.set_halign(Gtk.Align.CENTER)
        parent.remove(thumb)
        parent.pack_start(new_thumb, True, False, 0)
        parent.reorder_child(new_thumb, 0)
        new_thumb.show()
        self.thumbs[tid] = new_thumb

    @staticmethod
    def _param_applies(p, variant):
        """Показывать ли параметр в текущем варианте темы.

        Поле `variants` у параметра перечисляет варианты, где он имеет
        смысл: ползунок сияния бессмыслен там, где сияния нет, а число
        светлячков — там, где их нет. Нет поля — параметр общий.
        """
        allowed = p.get("variants")
        if not allowed or not variant:
            return True
        return variant in allowed

    def _param_label(self, p):
        labels = PARAM_LABELS.get(self.theme_id, {})
        return param_text(self.lang, self.theme_id, p["key"],
                          labels.get(p["key"], p["key"]))

    def _make_param_row(self, p):
        key = p["key"]
        value = self.state["params"][self.theme_id].get(key, p.get("default"))
        row = Gtk.Box(spacing=8)

        label = Gtk.Label(label=self._param_label(p))
        label.set_xalign(0)
        label.set_size_request(220, -1)
        label.set_line_wrap(True)
        label.get_style_context().add_class("param-label")
        row.pack_start(label, False, False, 0)

        options = p.get("options")
        is_bool = p.get("format") == "bool" or (options and len(options) == 2 and p.get("default") in (0, 1))
        if is_bool:
            sw = Gtk.Switch()
            sw.set_active(bool(int(value)) if not isinstance(value, bool) else value)
            sw.connect("state-set", lambda w, state, t=self.theme_id, k=key: self._on_switch(w, state, t, k))
            row.pack_end(sw, False, False, 0)
            return row

        if options:
            combo = Gtk.ComboBoxText()
            opts = options
            if self.lang != "ru":
                en_opts = (UI.get("en", {}).get("themes_en", {})
                             .get(self.theme_id, {}).get("options", {}))
                if isinstance(en_opts, dict) and isinstance(en_opts.get(key), list):
                    opts = en_opts[key]
            for opt in opts:
                combo.append_text(str(opt))
            combo.set_active(int(value) if isinstance(value, int) and 0 <= int(value) < len(opts) else 0)
            try:
                combo.set_popup_fixed_width(True)
                combo.set_wrap_width(2 if len(opts) > 12 else 1)
            except Exception:
                pass
            combo.connect("changed", lambda c, t=self.theme_id, k=key: self._on_combo(c, t, k))
            row.pack_end(combo, False, False, 0)
            return row

        if p.get("min") is None or p.get("max") is None:
            return None

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,
                                         float(p["min"]), float(p["max"]),
                                         float(p.get("step", 1)))
        scale.set_value(float(value))
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_size_request(-1, 22)
        val_label = Gtk.Label(label=fmt_value(p, value, self.theme_id, self.lang))
        val_label.set_xalign(1)
        val_label.set_size_request(74, -1)
        val_label.get_style_context().add_class("value-label")
        self.value_labels[key] = val_label
        scale.connect("value-changed", lambda s, t=self.theme_id, k=key, pp=p:
                      self._on_scale(s, t, k, pp))
        row.pack_start(scale, True, True, 0)
        row.pack_end(val_label, False, False, 0)
        return row

    def _on_scale(self, scale, tid, key, p):
        if self._updating:
            return
        step = float(p.get("step", 1))
        value = scale.get_value()
        value = round(value) if step.is_integer() else round(value, 2)
        self.state["params"][tid][key] = value
        label = self.value_labels.get(key)
        if label is not None:
            label.set_text(fmt_value(p, value, tid, self.lang))
        self._schedule_persist()

    def _on_switch(self, _switch, state, tid, key):
        if self._updating:
            return False
        self.state["params"][tid][key] = 1 if state else 0
        self._schedule_persist()
        return False

    def _on_combo(self, combo, tid, key):
        if self._updating:
            return
        self.state["params"][tid][key] = combo.get_active()
        self._schedule_persist()

    def _on_reset(self, _btn):
        theme = self.theme_by_id[self.theme_id]
        self.state["params"][self.theme_id] = theme_defaults(theme)
        self._rebuild_settings()
        self._schedule_persist()

    # ---------- сохранение и управление ----------

    def _schedule_persist(self):
        if self._save_timer is not None:
            GLib.source_remove(self._save_timer)
        self._save_timer = GLib.timeout_add(120, self._persist)

    def _persist(self):
        self._save_timer = None
        self._persist_now()
        self.saved_label.set_text(t(self.lang, "saved"))
        GLib.timeout_add(1200, self._clear_saved)
        return False

    def _persist_now(self):
        save_state(self.state)
        write_control(self.state, self.theme_id, self.themes, self.lang)

    def _clear_saved(self):
        self.saved_label.set_text("")
        return False

    def _system_font_string(self):
        try:
            name = Gtk.Settings.get_default().get_property("gtk-font-name")
            if name:
                return name
        except Exception:
            pass
        return "Sans 10"

    def _set_font_button_font(self, font):
        self._updating_font_btn = True
        try:
            self.font_btn.set_font(font or self._system_font_string())
        except Exception:
            pass
        finally:
            self._updating_font_btn = False

    def _update_font_reset(self):
        if hasattr(self, "font_reset_btn"):
            self.font_reset_btn.set_sensitive(bool(self.state.get("font")))

    def _on_font_set(self, btn, *_args):
        if getattr(self, "_updating_font_btn", False):
            return
        font = btn.get_font()
        if not font or font == self.state.get("font"):
            return
        self.state["font"] = font
        self._apply_appearance()
        self._update_font_reset()
        self._persist_now()

    def _on_font_reset(self, _btn):
        if not self.state.get("font"):
            return
        self.state["font"] = ""
        self._set_font_button_font("")
        self._apply_appearance()
        self._update_font_reset()
        self._persist_now()

    def _on_about(self, _btn):
        dlg = Gtk.AboutDialog(transient_for=self, modal=True)
        dlg.set_program_name("Mintland")
        ver = app_version()
        if ver:
            dlg.set_version(ver)
        dlg.set_comments(t(self.lang, "about_comments"))
        dlg.set_website("https://github.com/smartor777-sketch/mintland")
        dlg.set_website_label("GitHub")
        dlg.set_license(t(self.lang, "about_license"))
        try:
            dlg.set_wrap_license(True)
        except Exception:
            pass
        try:
            dlg.set_authors(["Alex <smartor777@gmail.com>"])
        except Exception:
            pass
        try:
            icon = Gtk.IconTheme.get_default().load_icon("mintland", 128, 0)
            if icon:
                dlg.set_logo(icon)
        except Exception:
            try:
                dlg.set_logo_icon_name("mintland")
            except Exception:
                pass
        # В светлом режиме при системной тёмной теме форсируем читаемый вид.
        extra = None
        if self.state.get("ui_mode") == "light":
            extra = Gtk.CssProvider()
            try:
                extra.load_from_data(b"""
                dialog, dialog > *, dialog box, dialog grid, dialog stack {
                    background-color: #fbf6ea;
                    color: #2b2b2b;
                }
                dialog label, dialog button, dialog button label, dialog link, dialog * {
                    color: #2b2b2b;
                }
                """)
                Gtk.StyleContext.add_provider_for_screen(
                    Gdk.Screen.get_default(), extra,
                    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
            except Exception:
                extra = None
        dlg.run()
        try:
            if extra:
                Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), extra)
        except Exception:
            pass
        dlg.destroy()

    def _on_ui_mode(self, combo):
        mode = combo.get_active_id() or "system"
        if mode not in ("system", "light", "dark"):
            mode = "system"
        if self.state.get("ui_mode") == mode:
            return
        self.state["ui_mode"] = mode
        if mode == "system":
            try:
                Gtk.Settings.get_default().set_property(
                    "gtk-application-prefer-dark-theme", getattr(self, "_system_prefers_dark", False))
            except Exception:
                pass
        self._apply_appearance()
        self._persist_now()

    def _on_lang(self, combo):
        """Смена языка: сохраняем выбор и перестраиваем надписи.

        Пересобирать всё окно дорого и рискованно (потеряется фокус), поэтому
        обновляем только текст: карточки и панель параметров строятся
        заново из тех же данных.
        """
        code = combo.get_active_id()
        if not code or code == self.lang or code not in UI:
            return
        self.lang = code
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            SETTINGS_LANG.write_text(code + "\n", encoding="utf-8")
        except Exception:
            pass
        # Новый seq в control.json: работающий слой применит подписи темы
        # (например, «Иконки: ВКЛ» / «Icons: ON») на новом языке.
        write_control(self.state, self.theme_id, self.themes, self.lang)

        self.start_btn.set_label(t(self.lang, "layer_on"))
        self.stop_btn.set_label(t(self.lang, "layer_off"))
        self.reset_btn.set_label(t(self.lang, "reset"))
        if hasattr(self, "about_btn"):
            self.about_btn.set_label(t(self.lang, "about"))
        self.theme_title.set_text(t(self.lang, "themes"))
        self.note_label.set_text(t(self.lang, "note"))
        self.lang_btn.set_tooltip_text(t(self.lang, "language"))
        if getattr(self, "scale_title", None) is not None:
            self.scale_title.set_text(t(self.lang, "monitor_scale"))
        for idx, label in getattr(self, "monitor_labels", {}).items():
            label.set_text(self._monitor_label(idx))
        for combo in getattr(self, "monitor_combos", {}).values():
            combo.set_tooltip_text(t(self.lang, "monitor_scale_hint"))
        if hasattr(self, "font_btn"):
            self.font_btn.set_title(t(self.lang, "font"))
            self.font_btn.set_tooltip_text(t(self.lang, "font_tooltip"))
        if hasattr(self, "font_reset_btn"):
            self.font_reset_btn.set_tooltip_text(t(self.lang, "font_reset"))
        if hasattr(self, "autostart_check"):
            self.autostart_check.set_label(t(self.lang, "autostart"))
            self.autostart_check.set_tooltip_text(t(self.lang, "autostart_tooltip"))
        if hasattr(self, "front_check"):
            self.front_check.set_label(t(self.lang, "front_layer"))
            self.front_check.set_tooltip_text(t(self.lang, "front_layer_tooltip"))
        if self._tray_items:
            self._refresh_tray(is_running())
        # Режим вида интерфейса.
        if hasattr(self, "mode_btn"):
            cur = self.mode_btn.get_active_id() or self.state.get("ui_mode", "system")
            self.mode_btn.handler_block_by_func(self._on_ui_mode)
            self.mode_btn.remove_all()
            self.mode_btn.append("system", t(self.lang, "appearance_system"))
            self.mode_btn.append("light", t(self.lang, "appearance_light"))
            self.mode_btn.append("dark", t(self.lang, "appearance_dark"))
            self.mode_btn.set_active_id(cur)
            self.mode_btn.handler_unblock_by_func(self._on_ui_mode)
            self.mode_btn.set_tooltip_text(t(self.lang, "appearance"))
        # Категории тем.
        for cat in THEME_CATEGORIES:
            btn = self.category_buttons.get(cat["id"])
            if btn:
                btn.set_label(cat["name_ru"] if self.lang == "ru" else cat["name_en"])

        # Карточки: имя, описание, подсказка.
        for tid, card in self.cards.items():
            info = THEME_INFO.get(tid, {})
            card.set_tooltip_text(theme_text(self.lang, tid, "desc", info.get("desc", "")))
            box = card.get_child()
            labels = [w for w in box.get_children() if isinstance(w, Gtk.Label)]
            if len(labels) >= 2:
                labels[0].set_text(theme_text(self.lang, tid, "name", info.get("name", tid)))
                labels[1].set_text(theme_text(self.lang, tid, "desc", info.get("desc", "")))

        self._select_theme(self.theme_id, initial=True)
        self._refresh_status()

    # ---------- трей и автозапуск ----------

    def _init_tray(self):
        try:
            menu = Gtk.Menu()
            open_item = Gtk.MenuItem(label=t(self.lang, "tray_open"))
            open_item.connect("activate", lambda *_: self._show_window())
            menu.append(open_item)
            toggle_item = Gtk.MenuItem(label=t(self.lang, "tray_layer_on"))
            toggle_item.connect("activate", self._on_tray_toggle_layer)
            menu.append(toggle_item)
            auto_item = Gtk.CheckMenuItem(label=t(self.lang, "tray_autostart"))
            auto_item.set_active(autostart_enabled())
            auto_item.connect("toggled", self._on_tray_autostart_toggled)
            menu.append(auto_item)
            menu.append(Gtk.SeparatorMenuItem())
            quit_item = Gtk.MenuItem(label=t(self.lang, "tray_quit"))
            quit_item.connect("activate", self._on_tray_quit)
            menu.append(quit_item)
            menu.show_all()
            self._tray_menu = menu
            self._tray_items = {
                "open": open_item, "toggle": toggle_item,
                "autostart": auto_item, "quit": quit_item,
            }
            try:
                import gi as _gi
                _gi.require_version("XApp", "1.0")
                from gi.repository import XApp
                icon = XApp.StatusIcon()
                icon.set_icon_name("mintland")
                icon.set_tooltip_text("Mintland")
                icon.set_primary_menu(menu)
                icon.set_visible(True)
                self._tray_icon = icon
            except Exception:
                try:
                    import gi as _gi
                    _gi.require_version("AyatanaAppIndicator3", "0.1")
                    from gi.repository import AyatanaAppIndicator3 as AI
                    ind = AI.Indicator.new(
                        "mintland", "mintland",
                        AI.IndicatorCategory.APPLICATION_STATUS)
                    ind.set_status(AI.IndicatorStatus.ACTIVE)
                    ind.set_menu(menu)
                    self._tray_indicator = ind
                    self._tray_icon = ind
                except Exception:
                    self._tray_icon = None
        except Exception:
            self._tray_icon = None

    def _show_window(self):
        self.show_all()
        self._set_category(self.active_category)
        self.deiconify()
        self.present()
        try:
            self.get_window().focus(0)
        except Exception:
            pass
        self._refresh_status()

    def _on_delete_event(self, *_args):
        if self._tray_icon is not None:
            self.hide()
            return True
        return False

    def _on_tray_toggle_layer(self, *_args):
        if is_running():
            self._stop_layer()
        else:
            self._start_layer()

    def _on_tray_autostart_toggled(self, item):
        if self._updating_autostart:
            return
        set_autostart(bool(item.get_active()))
        self._sync_autostart_widgets(source=item)

    def _on_tray_quit(self, *_args):
        if is_running():
            subprocess.Popen(["bash", str(HERE / "wall-off.sh")],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             env=script_env(), start_new_session=True)
        try:
            if self._tray_icon is not None and hasattr(self._tray_icon, "set_visible"):
                self._tray_icon.set_visible(False)
        except Exception:
            pass
        Gtk.main_quit()

    def _autostart_start_layer(self):
        if not is_running():
            self._start_layer()
        return False

    def _on_autostart_toggled(self, btn):
        if self._updating_autostart:
            return
        ok = set_autostart(bool(btn.get_active()))
        if not ok:
            self.saved_label.set_text("")
        self._sync_autostart_widgets(source=btn)

    def _on_front_toggled(self, btn):
        if getattr(self, "_updating", False):
            return
        self.state["front_layer"] = bool(btn.get_active())
        self._schedule_persist()

    def _sync_autostart_widgets(self, active=None, source=None):
        if active is None:
            active = autostart_enabled()
        self._updating_autostart = True
        try:
            check = getattr(self, "autostart_check", None)
            if check is not None and check is not source:
                if bool(check.get_active()) != bool(active):
                    check.set_active(bool(active))
            item = self._tray_items.get("autostart") if self._tray_items else None
            if item is not None and item is not source:
                if bool(item.get_active()) != bool(active):
                    item.set_active(bool(active))
        finally:
            self._updating_autostart = False

    def _refresh_tray(self, running):
        items = getattr(self, "_tray_items", None)
        if not items:
            return
        try:
            items["open"].set_label(t(self.lang, "tray_open"))
            items["toggle"].set_label(t(
                self.lang, "tray_layer_off" if running else "tray_layer_on"))
            items["autostart"].set_label(t(self.lang, "tray_autostart"))
            items["quit"].set_label(t(self.lang, "tray_quit"))
            self._sync_autostart_widgets()
            if self._tray_icon is not None:
                try:
                    self._tray_icon.set_tooltip_text(
                        "Mintland — " + (t(self.lang, "on") if running
                                         else t(self.lang, "off")))
                except Exception:
                    pass
        except Exception:
            pass

    def _start_layer(self):
        self._persist_now()
        self._busy_until = time.monotonic() + 5
        self.status_label.set_text(t(self.lang, "starting"))
        self.start_btn.set_sensitive(False)
        self.stop_btn.set_sensitive(False)
        subprocess.Popen(["bash", str(HERE / "wall-on.sh")],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env=script_env(), start_new_session=True)

    def _stop_layer(self):
        self._busy_until = time.monotonic() + 4
        self.status_label.set_text(t(self.lang, "stopping"))
        self.start_btn.set_sensitive(False)
        self.stop_btn.set_sensitive(False)
        subprocess.Popen(["bash", str(HERE / "wall-off.sh")],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env=script_env(), start_new_session=True)

    def _on_start(self, _btn):
        self._start_layer()

    def _on_stop(self, _btn):
        self._stop_layer()

    def _refresh_status(self):
        running = is_running()
        self._refresh_tray(running)
        if time.monotonic() < self._busy_until:
            return True
        self.status_label.set_text(t(self.lang, "on") if running else t(self.lang, "off"))
        self.start_btn.set_sensitive(not running)
        self.stop_btn.set_sensitive(running)
        return True


def _acquire_single_instance():
    path = RUN / "switcher.sock"
    try:
        RUN.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.connect(str(path))
        try:
            s.sendall(b"activate\n")
        except Exception:
            pass
        try:
            s.close()
        except Exception:
            pass
        return None  # already running
    except Exception:
        try:
            s.close()
        except Exception:
            pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        try:
            if path.exists():
                path.unlink()
        except Exception:
            pass
        srv.bind(str(path))
        srv.listen(2)
        srv.setblocking(False)
        return srv
    except Exception:
        try:
            srv.close()
        except Exception:
            pass
        return False


def _install_single_instance_handler(srv, win):
    if not srv:
        return
    def _on_accept(_fd, _cond):
        try:
            conn, _ = srv.accept()
        except Exception:
            return True
        try:
            conn.settimeout(0.2)
            data = conn.recv(64)
        except Exception:
            data = b""
        try:
            conn.close()
        except Exception:
            pass
        if b"activate" in data:
            try:
                show = getattr(win, "_show_window", None)
                if show is not None:
                    show()
                else:
                    win.present()
                    win.deiconify()
                    win.get_window().focus(0)
            except Exception:
                try:
                    win.present()
                except Exception:
                    pass
        return True
    try:
        GLib.io_add_watch(srv.fileno(), GLib.IO_IN, _on_accept)
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--tray", action="store_true",
                    help="start hidden in the tray icon")
    ap.add_argument("--autostart", action="store_true",
                    help="start the wallpaper layer if it is not running")
    args, _unknown = ap.parse_known_args()
    themes = load_registry()
    if not themes:
        print("Mintland: в themes.json нет готовых тем", file=sys.stderr)
        return 1
    # В установленном пакете рядом с кодом нет prototype/ — значит, это не
    # дерево исходников, и можно положить ярлык на рабочий стол.
    if not (HERE / "prototype").is_dir():
        ensure_desktop_shortcut()

    inst = _acquire_single_instance()
    if inst is None:
        # Уже запущено: активировали существующее окно и вышли.
        return 0

    signal.signal(signal.SIGINT, lambda *_: Gtk.main_quit())
    win = Switcher(themes, tray_mode=args.tray,
                   autostart_layer=args.autostart)
    _install_single_instance_handler(inst, win)
    if not args.tray:
        win.present()
    try:
        Gtk.main()
    finally:
        try:
            if inst and hasattr(inst, "close"):
                inst.close()
        except Exception:
            pass
        try:
            sock = RUN / "switcher.sock"
            if sock.exists():
                sock.unlink()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
