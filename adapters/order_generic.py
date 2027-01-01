#!/usr/bin/env python3
# adapters/order_generic.py — общие (не Nemo/Caja) адаптеры рабочих столов X11.
#
# Здесь нет управления чужим окном иконок: порядок слоёв и прозрачность
# зависят от DE и проверяются в VM (этап 3 плана). Провайдер иконок может
# быть (XFCE, Pcmanfm-qt), порядок — общий EWMH/wallpaper-only.

from .base import GenericDesktop
from .icons_none import NoneIcons
from .icons_xfce import XfceIcons
from .icons_pcmanfm import PcmanfmIcons


_NEMO_HINT = (
    "Mintland на X11 требует Nemo в роли менеджера иконок рабочего стола. "
    "Штатные менеджеры (xfdesktop, Caja, plasmashell) рисуют обои и иконки "
    "в одном непрозрачном окне, поэтому сцену под иконками с ними разделить "
    "нельзя. Отключите иконки/рабочий стол штатного менеджера и запустите "
    "nemo-desktop (или войдите в сеанс Cinnamon)."
)


def make_generic_desktop(desktop_id):
    """Неподдерживаемые/резервные адаптеры X11.

    После VM-тестов этапа 3 выяснилось: xfdesktop (XFCE), Caja (MATE) и
    plasmashell (KDE X11) не дают отдельного прозрачного слоя иконок.
    Их провайдеры оставлены для будущих плагинов/диагностики, но в текущей
    реализации X11-слой работает только через Nemo.
    """
    desktop_id = (desktop_id or "none").lower()
    if desktop_id == "xfce":
        d = GenericDesktop(
            "xfce", "XFCE/xfdesktop (X11)", XfceIcons(),
            icon_process="xfdesktop", full_integration=False)
        d.unsupported_reason = "XFCE/xfdesktop: " + _NEMO_HINT
        d.supported = False
        return d
    if desktop_id in ("pcmanfm-qt", "pcmanfm"):
        d = GenericDesktop(
            "pcmanfm-qt", "LXQt/pcmanfm-qt (X11)", PcmanfmIcons(),
            icon_process="pcmanfm-qt", full_integration=False)
        d.unsupported_reason = "LXQt/pcmanfm-qt: " + _NEMO_HINT
        d.supported = False
        return d
    d = GenericDesktop(
        "none", "Wallpaper only", NoneIcons(),
        icon_process=None, full_integration=False)
    d.unsupported_reason = _NEMO_HINT
    d.supported = False
    return d
