"""统一视觉主题：默认浅色、简约，跟随系统深浅色；强调色为 Windows 蓝。"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase

from ..paths import assets_dir

# ---------------------------------------------------------------------------
# 调色板（浅色为默认；深色仅用于系统处于深色模式时）
# ---------------------------------------------------------------------------
LIGHT = {
    "BG": "#F5F6F8", "BG_2": "#FFFFFF", "SURFACE": "#FFFFFF", "SURFACE_2": "#F3F5F8",
    "SURFACE_3": "#E9EDF2", "SURFACE_SOFT": "#F7F9FC",
    "BORDER": "#E3E7ED", "BORDER_2": "#D0D6DF",
    "TEXT": "#1F2329", "TEXT_2": "#4B5563", "MUTED": "#7D8797", "SUBTLE": "#A9B1BD",
    "ACCENT": "#2F6FED", "ACCENT_2": "#1F5FD1", "ACCENT_DIM": "#1B4FB8",
    "ACCENT_BG": "rgba(47,111,237,0.10)", "ACCENT_BORDER": "rgba(47,111,237,0.32)",
    "BLUE": "#2F6FED", "VIOLET": "#6C5CE7", "DANGER": "#E5484D", "WARN": "#D97706",
    "WHITE": "#FFFFFF", "ON_ACCENT": "#FFFFFF",
    "HOVER": "rgba(0,0,0,0.055)", "HOVER_STRONG": "rgba(0,0,0,0.09)",
    "INPUT_BG": "#FFFFFF", "MENU_BG": "#FFFFFF", "TOOLTIP_BG": "#2B3038", "TOOLTIP_FG": "#FFFFFF",
    "SCROLL": "#C9D0DA", "SCROLL_HOVER": "#AEB7C4",
    "PLACEHOLDER_A": "#E8EEF8", "PLACEHOLDER_B": "#DDE7F5", "PLACEHOLDER_ICON": "#7D95BC",
    "TOAST_BG": "#FFFFFF", "TOAST_BORDER": "#D9DEE7",
    "SWITCH_OFF": "#C9D0DB", "SWITCH_OFF_HOVER": "#B7C0CD",
}

DARK = {
    "BG": "#121418", "BG_2": "#171A20", "SURFACE": "#1B1F26", "SURFACE_2": "#222730",
    "SURFACE_3": "#2A303B", "SURFACE_SOFT": "#1F242C",
    "BORDER": "#2C333E", "BORDER_2": "#3A4350",
    "TEXT": "#F2F4F7", "TEXT_2": "#C3CAD5", "MUTED": "#8C96A6", "SUBTLE": "#667080",
    "ACCENT": "#5B9BFF", "ACCENT_2": "#3F7FE8", "ACCENT_DIM": "#2F6FD8",
    "ACCENT_BG": "rgba(91,155,255,0.16)", "ACCENT_BORDER": "rgba(91,155,255,0.38)",
    "BLUE": "#5B9BFF", "VIOLET": "#9B8CFF", "DANGER": "#FF6B7D", "WARN": "#FFB547",
    "WHITE": "#FFFFFF", "ON_ACCENT": "#FFFFFF",
    "HOVER": "rgba(255,255,255,0.08)", "HOVER_STRONG": "rgba(255,255,255,0.13)",
    "INPUT_BG": "#1E232B", "MENU_BG": "#1E232B", "TOOLTIP_BG": "#2B3038", "TOOLTIP_FG": "#FFFFFF",
    "SCROLL": "#3B4554", "SCROLL_HOVER": "#5A677A",
    "PLACEHOLDER_A": "#2A3342", "PLACEHOLDER_B": "#232C3A", "PLACEHOLDER_ICON": "#8696AE",
    "TOAST_BG": "#242A33", "TOAST_BORDER": "#39424F",
    "SWITCH_OFF": "#434C5A", "SWITCH_OFF_HOVER": "#556071",
}

IS_LIGHT = True
IS_DARK = False
BORDER = BG = BG_2 = SURFACE = SURFACE_2 = SURFACE_3 = SURFACE_SOFT = ""
TEXT = TEXT_2 = MUTED = SUBTLE = ACCENT = ACCENT_2 = ACCENT_DIM = ""
ACCENT_BG = ACCENT_BORDER = BLUE = VIOLET = DANGER = WARN = WHITE = ON_ACCENT = ""
HOVER = HOVER_STRONG = INPUT_BG = MENU_BG = TOOLTIP_BG = TOOLTIP_FG = ""
SCROLL = SCROLL_HOVER = PLACEHOLDER_A = PLACEHOLDER_B = PLACEHOLDER_ICON = ""
TOAST_BG = TOAST_BORDER = SWITCH_OFF = SWITCH_OFF_HOVER = ""

# 视频画面上的深色渐变控制层始终使用白色图标（不随系统主题变化）
CHROME_TEXT = "#FFFFFF"
CHROME_TEXT_2 = "rgba(255,255,255,0.72)"
CHROME_HOVER = "rgba(255,255,255,0.16)"
CHROME_TRACK = "rgba(255,255,255,0.28)"
CHROME_TRACK_2 = "rgba(255,255,255,0.44)"
CHROME_DIVIDER = "rgba(255,255,255,0.24)"

_FONT_CANDIDATES = [
    "Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "Noto Sans SC",
    "Source Han Sans SC", "PingFang SC", "WenQuanYi Micro Hei", "Droid Sans Fallback",
    "Segoe UI", "DejaVu Sans",
]
_font_family: str | None = None


def detect_system_scheme() -> str:
    """读取系统浅色 / 深色偏好。Windows 读取注册表 AppsUseLightTheme。"""
    override = (os.environ.get("ZERO_PLAYER_THEME") or "").strip().lower()
    if override in ("light", "dark"):
        return override
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                value, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
                return "light" if int(value) != 0 else "dark"
        except Exception:
            pass
    try:
        from PySide6.QtGui import QGuiApplication
        hints = QGuiApplication.styleHints() if QGuiApplication.instance() else None
        scheme = hints.colorScheme() if hints is not None else None
        if scheme is not None:
            name = str(scheme).lower()
            if "dark" in name:
                return "dark"
            if "light" in name:
                return "light"
    except Exception:
        pass
    return "light"


def set_scheme(scheme: str | None = None) -> None:
    """在创建任何界面之前设置配色方案（light / dark）。"""
    global IS_LIGHT, IS_DARK
    scheme = (scheme or detect_system_scheme()).lower()
    IS_LIGHT = scheme != "dark"
    IS_DARK = not IS_LIGHT
    globals().update(LIGHT if IS_LIGHT else DARK)


set_scheme("light")


def font_family() -> str:
    global _font_family
    if _font_family:
        return _font_family
    fams = set(QFontDatabase.families())
    for f in _FONT_CANDIDATES:
        if f in fams:
            _font_family = f
            break
    if not _font_family:
        _font_family = "Microsoft YaHei UI" if os.name == "nt" else "Noto Sans CJK SC"
    return _font_family


def font(px: int, weight: int | QFont.Weight = 400, italic: bool = False) -> QFont:
    f = QFont(font_family())
    f.setPixelSize(int(px))
    try:
        f.setWeight(QFont.Weight(weight))
    except Exception:
        pass
    f.setItalic(italic)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def qcolor(value: str | QColor, alpha: float | int | None = None) -> QColor:
    if isinstance(value, QColor):
        c = QColor(value)
    elif value.startswith("rgba") or value.startswith("rgb"):
        import re
        nums = re.findall(r"[-+]?\d*\.?\d+", value)
        if len(nums) >= 3:
            r, g, b = (max(0, min(255, int(float(x)))) for x in nums[:3])
            a = 255
            if len(nums) >= 4:
                raw_a = float(nums[3])
                a = int(round(max(0.0, min(1.0, raw_a)) * 255)) if raw_a <= 1.0 else max(0, min(255, int(raw_a)))
            c = QColor(r, g, b, a)
        else:
            c = QColor(value)
        if alpha is not None:
            if isinstance(alpha, float) and 0.0 <= alpha <= 1.0:
                c.setAlpha(int(round(alpha * 255)))
            else:
                c.setAlpha(int(alpha))
        return c
    else:
        c = QColor(value)
    if alpha is not None:
        if isinstance(alpha, float) and 0.0 <= alpha <= 1.0:
            c.setAlpha(int(round(alpha * 255)))
        else:
            c.setAlpha(int(alpha))
    return c


def rgba(hex_color: str, alpha: float) -> str:
    c = QColor(hex_color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha:.3f})"


def mix(c1: str, c2: str, t: float) -> str:
    """按比例 t（0→c1，1→c2）混合两个颜色，返回 #RRGGBB。"""
    a, b = QColor(c1), QColor(c2)
    t = max(0.0, min(1.0, float(t)))
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t)).name()


def asset_path(name: str) -> Path:
    return assets_dir() / name


def build_qss() -> str:
    check = str(asset_path("check.png")).replace("\\", "/")
    qss = f"""
* {{
    font-family: "__FONT_FAMILY__";
    outline: none;
}}
QWidget {{
    color: {TEXT};
}}
QToolTip {{
    background: {TOOLTIP_BG};
    color: {TOOLTIP_FG};
    border: none;
    border-radius: 6px;
    padding: 6px 9px;
    font-size: 12px;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px 1px;
}}
QScrollBar::handle:vertical {{
    background: {SCROLL};
    min-height: 36px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: {SCROLL_HOVER};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 1px 2px;
}}
QScrollBar::handle:horizontal {{
    background: {SCROLL};
    min-width: 36px;
    border-radius: 4px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
QComboBox {{
    background: {INPUT_BG};
    color: {TEXT};
    border: 1px solid {BORDER_2};
    border-radius: 8px;
    padding: 7px 30px 7px 12px;
    font-size: 13px;
    min-height: 20px;
}}
QComboBox:hover {{
    border-color: {ACCENT};
}}
QComboBox:focus {{
    border-color: {ACCENT};
}}
QComboBox::drop-down {{
    width: 30px;
    border: none;
    background: transparent;
}}
QComboBox QAbstractItemView {{
    background: {MENU_BG};
    color: {TEXT};
    border: 1px solid {BORDER_2};
    border-radius: 8px;
    selection-background-color: {ACCENT_BG};
    selection-color: {ACCENT};
    padding: 5px;
    outline: none;
}}
QCheckBox {{
    color: {TEXT_2};
    font-size: 13px;
    spacing: 7px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {BORDER_2};
    background: {INPUT_BG};
}}
QCheckBox::indicator:hover {{
    border-color: {ACCENT};
}}
QCheckBox::indicator:checked {{
    border-color: {ACCENT};
    background: {ACCENT};
    image: url(__CHECK_ICON__);
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: {SURFACE_3};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
    background: #FFFFFF;
    border: 2px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{
    background: {ACCENT};
}}
QSlider::groove:vertical {{
    width: 4px;
    background: {SURFACE_3};
    border-radius: 2px;
}}
QSlider::add-page:vertical {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::handle:vertical {{
    width: 14px;
    height: 14px;
    margin: 0 -5px;
    border-radius: 7px;
    background: #FFFFFF;
    border: 2px solid {ACCENT};
}}
QSpinBox, QDoubleSpinBox, QLineEdit {{
    background: {INPUT_BG};
    color: {TEXT};
    border: 1px solid {BORDER_2};
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 13px;
    selection-background-color: {ACCENT};
    selection-color: #FFFFFF;
}}
QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{
    border-color: {ACCENT};
}}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
    width: 16px;
    background: {SURFACE_2};
    border: none;
}}
QTextBrowser {{
    background: transparent;
    border: none;
    color: {TEXT_2};
    font-size: 13px;
}}
QMenu {{
    background: {MENU_BG};
    color: {TEXT};
    border: 1px solid {BORDER_2};
    border-radius: 10px;
    padding: 6px;
    font-size: 13px;
}}
QMenu::item {{
    padding: 8px 28px 8px 14px;
    border-radius: 6px;
    margin: 1px 3px;
}}
QMenu::item:selected {{
    background: {ACCENT_BG};
    color: {ACCENT};
}}
QMenu::item:disabled {{
    color: {SUBTLE};
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 5px 8px;
}}
QMenu::indicator {{
    width: 14px;
    height: 14px;
    margin-left: 6px;
}}
QPushButton {{
    color: {TEXT};
    border: none;
    background: transparent;
    font-size: 13px;
}}
QDialog {{
    background: transparent;
}}
"""
    return qss.replace("__FONT_FAMILY__", font_family()).replace("__CHECK_ICON__", check)


def make_check_icon() -> None:
    """生成 QCheckBox 勾选图标（白色对勾，用在蓝色选中底色上）。"""
    from PIL import Image, ImageDraw
    p = asset_path("check.png")
    if p.exists():
        return
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.line([(13, 33), (26, 46), (52, 17)], fill=(255, 255, 255, 255), width=8, joint="curve")
    img.save(p)
