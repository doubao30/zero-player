"""播放页弹层：无级倍速、音画调节、选集。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QScrollArea, QSizePolicy, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from ..lrc import format_time
from ..mpv_lib import format_speed, sub_pos_from_margin
from . import icons, theme
from .theme import font
from .widgets import (IconButton, LinkButton, ModalDialog, PillButton, ToggleSwitch, rounded_path)


def position_popup_above(popup: QWidget, anchor: QWidget, gap: int = 10) -> None:
    """把弹层放到触发按钮上方，并限制在播放器窗口与屏幕的可见范围内。"""
    popup.adjustSize()
    w, h = popup.width(), popup.height()
    ag = QRect(anchor.mapToGlobal(QPoint(0, 0)), anchor.size())
    screen = anchor.screen() or QApplication.primaryScreen()
    sg = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
    win = anchor.window()
    avail = sg.intersected(QRect(win.mapToGlobal(QPoint(0, 0)), win.size())) if win is not None else sg
    if avail.width() <= 0 or avail.height() <= 0:
        avail = sg
    pad = 10
    left = avail.left() + pad
    right = avail.right() - pad
    top = avail.top() + pad
    bottom = avail.bottom() - pad
    x = ag.center().x() - w // 2
    if right - left + 1 < w:
        x = left
    else:
        x = max(left, min(x, right - w + 1))
    y = ag.top() - h - gap
    if y < top:
        y = ag.bottom() + gap + 1
        if y + h - 1 > bottom:
            y = max(top, bottom - h + 1)
    popup.move(int(x), int(y))


class PresetChip(QWidget):
    clicked = Signal(float)

    def __init__(self, value: float, parent: QWidget | None = None):
        super().__init__(parent)
        self.value = float(value)
        self._checked = False
        self._hover = False
        self.setFixedHeight(30)
        self.setMinimumWidth(64)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_checked(self, checked: bool) -> None:
        self._checked = bool(checked)
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.value)

    def sizeHint(self) -> QSize:
        label = _preset_label(self.value)
        fm = QFontMetrics(font(12, 600))
        return QSize(max(64, fm.horizontalAdvance(label) + 24), 30)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = rounded_path(r, 9)
        if self._checked:
            p.fillPath(path, theme.qcolor(theme.ACCENT, 0.14))
            p.setPen(QPen(theme.qcolor(theme.ACCENT, 0.70), 1))
        else:
            p.fillPath(path, QColor(theme.HOVER_STRONG if self._hover else theme.SURFACE_2))
            p.setPen(QPen(QColor(theme.BORDER_2 if self._hover else theme.BORDER), 1))
        p.drawPath(path)
        p.setFont(font(12, 600))
        p.setPen(QColor(theme.ACCENT if self._checked else (theme.TEXT if self._hover else theme.TEXT_2)))
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), _preset_label(self.value))
        p.end()


def _preset_label(value: float) -> str:
    return format_speed(value)


class SpeedPopup(ModalDialog):
    speedChanged = Signal(float)

    PRESETS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0)

    def __init__(self, speed: float = 1.0, parent: QWidget | None = None):
        super().__init__(parent, width=446, height=326, modal=False, popup=True)
        self._speed = max(0.5, min(8.0, float(speed)))
        self.root.setContentsMargins(22, 18, 22, 18)
        self.root.setSpacing(10)
        self._chips: list[PresetChip] = []
        self._build()
        self.set_speed(self._speed, emit=False)

    def _build(self) -> None:
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        title = QLabel("播放速度")
        title.setFont(font(16, 700))
        title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        header.addWidget(title)
        sub = QLabel("无级调节")
        sub.setFont(font(11, 500))
        sub.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        header.addWidget(sub)
        header.addStretch(1)
        self.value_label = QLabel("1.00×")
        self.value_label.setFont(font(23, 700))
        self.value_label.setStyleSheet(f"color: {theme.ACCENT}; background: transparent;")
        header.addWidget(self.value_label)
        self.root.addLayout(header)

        self.slider = QSlider(Qt.Orientation.Horizontal, self.container)
        self.slider.setRange(50, 800)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(25)
        self.slider.setFixedHeight(30)
        self.slider.valueChanged.connect(self._on_slider)
        self.root.addWidget(self.slider)

        ticks = QHBoxLayout()
        ticks.setContentsMargins(2, 0, 2, 0)
        for text in ("0.5×", "1×", "2×", "4×", "8×"):
            lbl = QLabel(text)
            lbl.setFont(font(10, 500))
            lbl.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
            ticks.addWidget(lbl)
            if text != "8×":
                ticks.addStretch(1)
        self.root.addLayout(ticks)

        grid = QGridLayout()
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for i, val in enumerate(self.PRESETS):
            chip = PresetChip(val, self.container)
            chip.clicked.connect(self._on_preset)
            grid.addWidget(chip, i // 5, i % 5)
            self._chips.append(chip)
        self.root.addLayout(grid)

        hint = QLabel("拖动滑块即可在 0.50× – 8.00× 之间无级变速，步进 0.01×；播放时实时生效。")
        hint.setFont(font(11, 400))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        self.root.addWidget(hint)
        self.root.addStretch(1)

    def _on_slider(self, value: int) -> None:
        self.set_speed(value / 100.0, emit=True, from_slider=True)

    def _on_preset(self, value: float) -> None:
        self.set_speed(value, emit=True)

    def set_speed(self, value: float, emit: bool = False, from_slider: bool = False) -> None:
        value = max(0.5, min(8.0, float(value)))
        self._speed = value
        self.value_label.setText(f"{value:.2f}×")
        if not from_slider:
            self.slider.blockSignals(True)
            self.slider.setValue(int(round(value * 100)))
            self.slider.blockSignals(False)
        elif abs(self.slider.value() - int(round(value * 100))) > 0:
            self.slider.blockSignals(True)
            self.slider.setValue(int(round(value * 100)))
            self.slider.blockSignals(False)
        for chip in self._chips:
            chip.set_checked(abs(chip.value - value) < 0.005)
        if emit:
            self.speedChanged.emit(value)


class EqualizerWidget(QWidget):
    bandsChanged = Signal(list)

    FREQS = ((60, "60Hz"), (230, "230Hz"), (910, "910Hz"), (3600, "3.6kHz"), (14000, "14kHz"))

    def __init__(self, values: list[Any] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._sliders: list[QSlider] = []
        self._value_labels: list[QLabel] = []
        self._muted = True
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 2, 6, 2)
        lay.setSpacing(8)
        vals = list(values or [0, 0, 0, 0, 0])
        while len(vals) < 5:
            vals.append(0)
        for i, (_freq, label) in enumerate(self.FREQS):
            col = QVBoxLayout()
            col.setSpacing(2)
            val_lbl = QLabel("0 dB")
            val_lbl.setFont(font(10, 600))
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            val_lbl.setFixedWidth(46)
            col.addWidget(val_lbl, 0, Qt.AlignmentFlag.AlignHCenter)
            sl = QSlider(Qt.Orientation.Vertical)
            sl.setRange(-12, 12)
            sl.setValue(int(round(float(vals[i]))))
            sl.setFixedHeight(76)
            sl.setFixedWidth(30)
            col.addWidget(sl, 0, Qt.AlignmentFlag.AlignHCenter)
            fl = QLabel(label)
            fl.setFont(font(9, 500))
            fl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            fl.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
            fl.setFixedWidth(46)
            col.addWidget(fl, 0, Qt.AlignmentFlag.AlignHCenter)
            lay.addLayout(col)
            self._sliders.append(sl)
            self._value_labels.append(val_lbl)
            sl.valueChanged.connect(self._on_change)
        self._muted = False
        self._refresh_labels()

    def values(self) -> list[int]:
        return [int(s.value()) for s in self._sliders]

    def set_values(self, vals: list[float]) -> None:
        self._muted = True
        for sl, v in zip(self._sliders, vals):
            sl.setValue(int(round(float(v))))
        self._muted = False
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        for sl, lbl in zip(self._sliders, self._value_labels):
            v = int(sl.value())
            lbl.setText(f"{v:+d} dB" if v else "0 dB")
            color = theme.ACCENT if v else theme.MUTED
            lbl.setStyleSheet(f"color: {color}; background: transparent;")

    def _on_change(self, _v: int) -> None:
        self._refresh_labels()
        if not self._muted:
            self.bandsChanged.emit(self.values())


class PlayModeSelector(QWidget):
    """四种播放模式选择器：随机播放 / 单曲循环 / 顺序播放 / 列表循环。"""

    modeChanged = Signal(str)

    def __init__(self, mode: str = "sequential", parent: QWidget | None = None):
        super().__init__(parent)
        from ..playmode import PLAY_MODE_HINTS, PLAY_MODE_LABELS, PLAY_MODE_ORDER, normalize_play_mode
        self._mode = normalize_play_mode(mode)
        self._buttons: dict[str, PillButton] = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        for m in PLAY_MODE_ORDER:
            b = PillButton(PLAY_MODE_LABELS[m], kind="surface", height=34, parent=self,
                           tooltip=PLAY_MODE_HINTS[m], font_size=12, padding=10)
            b.clicked.connect(lambda _=False, mm=m: self.set_mode(mm, emit=True))
            lay.addWidget(b)
            self._buttons[m] = b
        self.set_mode(self._mode)

    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str, emit: bool = False) -> None:
        from ..playmode import normalize_play_mode
        m = normalize_play_mode(mode)
        self._mode = m
        for k, btn in self._buttons.items():
            btn.set_kind("primary" if k == m else "surface")
        if emit:
            self.modeChanged.emit(m)


class PlayModePopup(ModalDialog):
    modeChosen = Signal(str)

    def __init__(self, mode: str = "sequential", parent: QWidget | None = None):
        super().__init__(parent, width=448, height=348, modal=False, popup=True)
        from ..playmode import normalize_play_mode
        self._mode = normalize_play_mode(mode)
        self.root.setContentsMargins(22, 18, 22, 18)
        self.root.setSpacing(10)
        self._build()

    def _choose(self, mode: str) -> None:
        from ..playmode import normalize_play_mode
        self._mode = normalize_play_mode(mode)
        self.modeChosen.emit(self._mode)
        self.close()

    def _build(self) -> None:
        from ..playmode import PLAY_MODE_HINTS, PLAY_MODE_LABELS, PLAY_MODE_ORDER
        header = QHBoxLayout()
        title = QLabel("播放模式")
        title.setFont(font(16, 700))
        title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        header.addWidget(title)
        sub = QLabel("对音频和视频当前文件夹列表生效")
        sub.setFont(font(11, 500))
        sub.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        header.addWidget(sub)
        header.addStretch(1)
        self.root.addLayout(header)

        grid = QGridLayout()
        grid.setContentsMargins(0, 2, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        for i, m in enumerate(PLAY_MODE_ORDER):
            box = QWidget(self.container)
            box.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            col = QVBoxLayout(box)
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(3)
            btn = PillButton(PLAY_MODE_LABELS[m], kind="primary" if m == self._mode else "surface",
                             height=38, parent=box, font_size=13, padding=12, tooltip=PLAY_MODE_HINTS[m])
            btn.clicked.connect(lambda _=False, mm=m: self._choose(mm))
            col.addWidget(btn)
            desc = QLabel(PLAY_MODE_HINTS[m])
            desc.setFont(font(10, 400))
            desc.setWordWrap(True)
            desc.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
            col.addWidget(desc)
            grid.addWidget(box, i // 2, i % 2)
        self.root.addLayout(grid)
        hint = QLabel("顺序播放：按顺序播到末尾后停止；列表循环：按顺序播到末尾后回到第一项；"
                      "随机播放：在当前文件夹列表内随机选择下一项；单曲循环：反复播放当前文件。")
        hint.setFont(font(10, 400))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        self.root.addWidget(hint)
        self.root.addStretch(1)


class AdjustPopup(ModalDialog):
    settingChanged = Signal(str, object)
    trackChangeRequested = Signal(str, object)
    actionRequested = Signal(str)

    def __init__(self, settings: dict[str, Any], controller, parent: QWidget | None = None,
                 kind: str = "video"):
        self.kind = "audio" if kind == "audio" else "video"
        self.is_audio_mode = self.kind == "audio"
        super().__init__(parent, width=628 if self.is_audio_mode else 652, height=660, modal=False, popup=True)
        self.settings = dict(settings)
        self.controller = controller
        self._muted = True
        self._widgets: dict[str, Any] = {}
        self._combos: dict[str, QComboBox] = {}
        self._play_selectors: list[PlayModeSelector] = []
        self._tab_key_index: dict[str, int] = {}
        self.root.setContentsMargins(22, 16, 22, 16)
        self.root.setSpacing(10)
        self._build()
        self._select_tab(1 if self.is_audio_mode else 3)
        self._muted = False
        self.refresh_track_combos()
        self.refresh_devices()
        self._refresh_eq_summary()
        try:
            self.controller.tracksChanged.connect(self.refresh_track_combos)
            self.controller.audioDevicesChanged.connect(self.refresh_devices)
        except Exception:
            pass

    # ------------------------------------------------------------------ helpers
    def _emit_setting(self, key: str, value: Any) -> None:
        if self._muted:
            return
        self.settings[key] = value
        if key in ("eq_enabled", "eq_bands"):
            self._refresh_eq_summary()
        self.settingChanged.emit(key, value)

    def _label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(font(12, 500))
        lbl.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        lbl.setFixedWidth(88)
        return lbl

    def _page(self, spacing: int = 12) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        page.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 8, 8, 8)
        lay.setSpacing(spacing)
        return page, lay

    def _scroll_wrap(self, page: QWidget) -> QScrollArea:
        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        area.viewport().setStyleSheet("background: transparent;")
        area.setWidget(page)
        return area

    def _combo(self, items: list[tuple[str, Any]] | None = None) -> QComboBox:
        cb = QComboBox(self.container)
        cb.setFixedHeight(32)
        cb.setMinimumWidth(200)
        cb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if items:
            for text, data in items:
                cb.addItem(text, data)
        return cb

    def _combo_row(self, label: str, combo: QComboBox) -> QWidget:
        row = QWidget(self.container)
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(self._label(label))
        lay.addWidget(combo, 1)
        return row

    def _switch_row(self, key: str, label: str, hint: str = "") -> QWidget:
        row = QWidget(self.container)
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        if hint:
            row.setToolTip(hint)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)
        lbl = self._label(label)
        lbl.setFixedWidth(150)
        lay.addWidget(lbl)
        if hint:
            h = QLabel(hint)
            h.setFont(font(10, 400))
            h.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
            h.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            lay.addWidget(h, 1)
        else:
            lay.addStretch(1)
        sw = ToggleSwitch(row)
        sw.setChecked(bool(self.settings.get(key, False)))
        sw.setFixedSize(42, 24)
        sw.toggled.connect(lambda checked, k=key: self._emit_setting(k, bool(checked)))
        lay.addWidget(sw)
        self._widgets[key] = sw
        return row

    def _slider_row(self, key: str, label: str, minimum: int, maximum: int, value: int,
                    formatter: Callable[[int], str], step: int = 1, scale: int = 1) -> QWidget:
        row = QWidget(self.container)
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(self._label(label))
        sl = QSlider(Qt.Orientation.Horizontal, row)
        sl.setRange(minimum, maximum)
        sl.setSingleStep(step)
        sl.setPageStep(max(step, (maximum - minimum) // 10 or 1))
        sl.setValue(int(value))
        sl.setFixedHeight(26)
        lay.addWidget(sl, 1)
        val = QLabel(formatter(int(value)))
        val.setFont(font(11, 600))
        val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        val.setFixedWidth(58)
        val.setStyleSheet(f"color: {theme.ACCENT}; background: transparent;")
        lay.addWidget(val)
        self._widgets[key] = (sl, val, formatter, scale)

        def on_changed(v: int, k=key, vl=val, fmt=formatter):
            vl.setText(fmt(int(v)))
            self._emit_setting(k, round(int(v) / float(scale), 1) if scale != 1 else int(v))

        sl.valueChanged.connect(on_changed)
        return row

    def _section_title(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(font(11, 700))
        lbl.setStyleSheet(f"color: {theme.MUTED}; background: transparent; letter-spacing: 1px;")
        return lbl

    def _section_banner(self, title: str, desc: str, icon_name: str) -> QFrame:
        """醒目的分区标识：用于明确区分音频、视频与字幕区域。"""
        frame = QFrame(self.container)
        frame.setObjectName("adjustBanner")
        frame.setStyleSheet(
            f"#adjustBanner {{ background: {theme.ACCENT_BG}; border: 1px solid {theme.ACCENT_BORDER}; border-radius: 10px; }}"
        )
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setFixedSize(18, 18)
        pm = QPixmap(18, 18)
        pm.fill(Qt.GlobalColor.transparent)
        ip = QPainter(pm)
        ip.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        icons.paint_icon(ip, icon_name, theme.ACCENT, 2, 2, 14, 1.6)
        ip.end()
        ic.setPixmap(pm)
        lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignVCenter)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(1)
        tl = QLabel(title)
        tl.setFont(font(13, 700))
        tl.setStyleSheet(f"color: {theme.ACCENT}; background: transparent;")
        col.addWidget(tl)
        dl = QLabel(desc)
        dl.setFont(font(10, 400))
        dl.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        dl.setWordWrap(True)
        col.addWidget(dl)
        lay.addLayout(col, 1)
        return frame

    def _hint(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(font(10, 400))
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        return lbl

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        # 标题
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        title = QLabel("音频调节" if self.is_audio_mode else "音画调节")
        title.setFont(font(17, 700))
        title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        header.addWidget(title)
        sub = QLabel("音乐模式 · 实时生效" if self.is_audio_mode else "视频模式 · 实时生效")
        sub.setFont(font(11, 500))
        sub.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        header.addWidget(sub)
        header.addStretch(1)
        close_btn = IconButton("close", 30, 14, color=theme.MUTED, hover_color=theme.TEXT,
                               hover_bg=theme.HOVER, radius=15, tooltip="关闭", parent=self.container)
        close_btn.clicked.connect(self.close)
        header.addWidget(close_btn)
        self.root.addLayout(header)

        # 页签：音乐模式与视频模式各自分区，画面 / 声音 / 字幕互不混在一起
        self._tab_buttons: list[Any] = []
        self._tab_stack = QStackedWidget(self.container)
        self._tab_stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        if self.is_audio_mode:
            tab_defs = [
                ("音频", "音频基础：输出设备、音轨、单声道合并与音量", "audio"),
                ("音频调节", "音量均衡、音频延迟与均衡器入口", "adjust"),
                ("均衡器", "五段均衡器：60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz", "equalizer"),
                ("播放", "随机播放 / 单曲循环 / 顺序播放 / 列表循环", "play"),
            ]
        else:
            tab_defs = [
                ("音频", "输出设备、音轨、单声道合并与音量", "audio"),
                ("音频调节", "音量均衡、音频延迟与均衡器入口", "adjust"),
                ("均衡器", "五段均衡器：60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz", "equalizer"),
                ("视频调节", "画面比例、硬件解码、HDR 与亮度等画面微调", "video"),
                ("字幕", "字幕轨道、字号 / 延迟 / 位置 / 描边与播放模式", "subtitle"),
                ("字幕重置", "弹幕 / 字幕重置（初始化）", "reset"),
            ]
        tabs = QHBoxLayout()
        tabs.setContentsMargins(0, 0, 0, 0)
        tabs.setSpacing(6)
        for i, (name, tip, key) in enumerate(tab_defs):
            btn = PillButton(name, kind="ghost", height=32, parent=self.container,
                             tooltip=tip, font_size=11, padding=9)
            btn.clicked.connect(lambda _=False, idx=i: self._select_tab(idx))
            tabs.addWidget(btn)
            self._tab_buttons.append(btn)
            self._tab_key_index[key] = i
        tabs.addStretch(1)
        self.root.addLayout(tabs)

        # ==================== 1) 音频（基础输出与音量） ====================
        audio_basic, ab = self._page(11)
        ab.addWidget(self._section_banner("音频", "输出设备 · 音轨 · 单声道合并 · 音量", "volume"))
        self.device_combo = self._combo()
        self._combos["audio_device"] = self.device_combo
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        ab.addWidget(self._combo_row("输出设备", self.device_combo))
        self.audio_track_combo = self._combo()
        self.audio_track_combo.currentIndexChanged.connect(self._on_audio_track_changed)
        ab.addWidget(self._combo_row("音轨", self.audio_track_combo))
        ab.addWidget(self._switch_row("mono_mix", "单声道合并", "把立体声 / 多声道下混为单声道输出"))
        ab.addWidget(self._slider_row("volume", "音量", 0, 100, int(self.settings.get("volume", 100)),
                                      lambda v: f"{v}%"))
        ab.addWidget(self._hint("单声道合并适合外放或单喇叭设备；音量与单声道设置会实时作用于当前播放。"))
        ab.addStretch(1)
        self._tab_stack.addWidget(self._scroll_wrap(audio_basic))

        # ==================== 2) 音频调节（响度均衡 / 延迟 / 均衡器入口） ====================
        audio_adj, aa = self._page(12)
        aa.addWidget(self._section_banner("音频调节", "音量均衡 · 音频延迟 · 五段均衡器", "sliders"))
        aa.addWidget(self._switch_row("normalize_audio", "音量均衡", "按 EBU R128 拉齐不同歌曲的响度"))
        aa.addWidget(self._slider_row("audio_delay", "音频延迟", -50, 50,
                                      int(round(float(self.settings.get("audio_delay", 0.0)) * 10)),
                                      lambda v: f"{v / 10:+.1f} s", scale=10))
        aa.addWidget(self._section_title("均衡器  EQUALIZER"))
        self.eq_summary = QLabel("")
        self.eq_summary.setFont(font(11, 500))
        self.eq_summary.setWordWrap(True)
        self.eq_summary.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        aa.addWidget(self.eq_summary)
        eq_open = PillButton("打开五段均衡器", icon="sliders", kind="surface", height=34,
                             parent=self.container, font_size=12, padding=12,
                             tooltip="切换到均衡器页，调节 60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz")
        eq_open.clicked.connect(lambda: self._select_tab_by_key("equalizer"))
        aa.addWidget(eq_open, 0, Qt.AlignmentFlag.AlignLeft)
        aa.addWidget(self._hint("音量均衡与音频延迟会实时作用于当前播放；均衡器与单声道合并可在对应页签中调整。"))
        aa.addStretch(1)
        self._tab_stack.addWidget(self._scroll_wrap(audio_adj))

        # ==================== 3) 均衡器 ====================
        eq_page, eq_lay = self._page(10)
        eq_lay.addWidget(self._section_banner("均衡器", "五段均衡 · 范围 −12 dB ~ +12 dB · 实时生效", "sliders"))
        eq_lay.addWidget(self._switch_row("eq_enabled", "启用均衡器", "开启后按五段频段增益处理音频"))
        self.eq = EqualizerWidget(self.settings.get("eq_bands"), self.container)
        self.eq.setFixedHeight(150)
        self.eq.bandsChanged.connect(self._on_eq_bands_changed)
        eq_lay.addWidget(self.eq)
        reset_eq_row = QHBoxLayout()
        reset_eq_row.addStretch(1)
        reset_eq_link = LinkButton("恢复均衡器默认值", color=theme.MUTED, font_size=11)
        reset_eq_link.clicked.connect(self._reset_eq)
        reset_eq_row.addWidget(reset_eq_link)
        eq_lay.addLayout(reset_eq_row)
        eq_lay.addStretch(1)
        self._tab_stack.addWidget(self._scroll_wrap(eq_page))

        # ==================== 4) 视频调节（仅视频模式） ====================
        if not self.is_audio_mode:
            video_page, v = self._page(10)
            v.addWidget(self._section_banner("视频调节", "画面比例 · 视频轨道 · 硬件解码 · HDR / 杜比视界 · 画面亮度与色彩", "film"))
            self.aspect_combo = self._combo([("原始比例（默认）", "original"), ("16:9 宽屏", "16:9"), ("16:10", "16:10"),
                                             ("4:3 经典", "4:3"), ("21:9 电影宽银幕", "21:9"), ("2.35:1 影院宽银幕", "2.35:1"),
                                             ("1:1 方形", "1:1"), ("9:16 竖屏", "9:16")])
            cur_aspect = str(self.settings.get("aspect", "original") or "original")
            if cur_aspect == "auto":
                cur_aspect = "original"
            idx = self.aspect_combo.findData(cur_aspect)
            if idx >= 0:
                self.aspect_combo.setCurrentIndex(idx)
            self.aspect_combo.currentIndexChanged.connect(
                lambda _i: self._emit_setting("aspect", self.aspect_combo.currentData() or "original"))
            self._combos["aspect"] = self.aspect_combo
            v.addWidget(self._combo_row("画面比例", self.aspect_combo))
            v.addWidget(self._hint("按需要拉伸 / 约束画面显示比例；默认「原始比例」不改变片源宽高比。"))
            self.video_track_combo = self._combo()
            self.video_track_combo.currentIndexChanged.connect(self._on_video_track_changed)
            v.addWidget(self._combo_row("视频轨道", self.video_track_combo))
            hw_items = [("自动（安全）", "auto-safe"), ("自动（全部）", "auto"), ("D3D11VA", "d3d11va"),
                        ("DXVA2", "dxva2"), ("NVIDIA NVDEC", "cuda"), ("Intel QSV", "qsv"),
                        ("无硬件加速（软解）", "no")]
            self.hwdec_combo = self._combo(hw_items)
            cur_hw = str(self.settings.get("hwdec", "auto-safe"))
            idx = self.hwdec_combo.findData(cur_hw)
            if idx >= 0:
                self.hwdec_combo.setCurrentIndex(idx)
            self.hwdec_combo.currentIndexChanged.connect(
                lambda _i: self._emit_setting("hwdec", self.hwdec_combo.currentData()))
            self._combos["hwdec"] = self.hwdec_combo
            v.addWidget(self._combo_row("硬件解码", self.hwdec_combo))
            v.addWidget(self._hint("硬件解码由 FFmpeg / D3D11VA 等完成；修改后对下一次打开或重新解码生效。"))
            v.addWidget(self._switch_row("deinterlace", "去隔行", "适合 DVD / 广电 TS 等隔行片源"))
            v.addWidget(self._switch_row("deband", "去色带", "减少暗部渐变中的色彩断层"))
            v.addWidget(self._switch_row("motion_smooth", "运动平滑", "插帧平滑，适合 24 / 30 帧低帧率片源"))
            v.addWidget(self._switch_row("dv_mode", "HDR / 杜比视界色调映射", "把 HDR10 / 杜比视界映射到屏幕色彩空间"))
            tone_items = [("BT.2390（推荐）", "bt.2390"), ("Spline", "spline"), ("Hable", "hable"),
                          ("Mobius", "mobius"), ("Reinhard", "reinhard"), ("BT.2446a", "bt.2446a"),
                          ("Clip（直接裁切）", "clip"), ("Auto", "auto")]
            self.tone_combo = self._combo(tone_items)
            idx = self.tone_combo.findData(str(self.settings.get("tone_mapping", "bt.2390")))
            if idx >= 0:
                self.tone_combo.setCurrentIndex(idx)
            self.tone_combo.currentIndexChanged.connect(
                lambda _i: self._emit_setting("tone_mapping", self.tone_combo.currentData()))
            self._combos["tone_mapping"] = self.tone_combo
            v.addWidget(self._combo_row("色调映射", self.tone_combo))
            v.addWidget(self._section_title("画面亮度与色彩  VIDEO ADJUST"))
            for key, label in (("brightness", "亮度"), ("contrast", "对比度"), ("saturation", "饱和度"), ("gamma", "伽马")):
                v.addWidget(self._slider_row(key, label, -100, 100, int(self.settings.get(key, 0) or 0),
                                             lambda x: f"{x:+d}" if x else "0"))
            reset_row = QHBoxLayout()
            reset_row.addStretch(1)
            reset_link = LinkButton("恢复默认画面参数", color=theme.MUTED, font_size=11)
            reset_link.clicked.connect(self._reset_video_adjust)
            reset_row.addWidget(reset_link)
            v.addLayout(reset_row)
            v.addStretch(1)
            self._tab_stack.addWidget(self._scroll_wrap(video_page))

        # ==================== 5) 字幕（仅视频模式：含播放模式） ====================
        if not self.is_audio_mode:
            sub_page, s = self._page(10)
            s.addWidget(self._section_banner("字幕", "字幕轨道 · 自动加载 · 字号 / 延迟 / 位置 / 描边 / 字体", "subtitles"))
            self.sub_track_combo = self._combo()
            self.sub_track_combo.currentIndexChanged.connect(self._on_sub_track_changed)
            self._combos["sub_track"] = self.sub_track_combo
            s.addWidget(self._combo_row("字幕轨道", self.sub_track_combo))
            btn_row = QHBoxLayout()
            btn_row.setSpacing(8)
            load_btn = PillButton("加载字幕文件…", kind="surface", height=34, parent=self.container,
                                  tooltip="选择 .srt / .ass / .ssa / .vtt 等字幕文件", font_size=12)
            off_btn = PillButton("关闭字幕", kind="surface", height=34, parent=self.container,
                                 tooltip="关闭当前字幕显示（V 键可重新打开/关闭）", font_size=12)
            load_btn.clicked.connect(lambda: self.actionRequested.emit("load_subtitle"))
            off_btn.clicked.connect(lambda: self.actionRequested.emit("close_subtitle"))
            btn_row.addWidget(load_btn)
            btn_row.addWidget(off_btn)
            btn_row.addStretch(1)
            s.addLayout(btn_row)
            s.addWidget(self._slider_row("sub_size", "字幕字号", 24, 80, int(self.settings.get("sub_size", 44)),
                                         lambda x: f"{x}px"))
            s.addWidget(self._slider_row("sub_delay", "字幕延迟", -100, 100,
                                         int(round(float(self.settings.get("sub_delay", 0.0)) * 10)),
                                         lambda x: f"{x / 10:+.1f} s", scale=10))
            s.addWidget(self._slider_row("sub_margin", "底部边距", 10, 160, int(self.settings.get("sub_margin", 48)),
                                         lambda x: f"{x}px"))
            s.addWidget(self._slider_row("sub_outline", "描边粗细", 0, 50,
                                         int(round(float(self.settings.get("sub_outline", 2.4)) * 10)),
                                         lambda x: f"{x / 10:.1f}", scale=10))
            font_combo = self._combo([("微软雅黑", "Microsoft YaHei"), ("黑体", "SimHei"), ("宋体", "SimSun"),
                                      ("思源黑体 / Noto Sans CJK SC", "Noto Sans CJK SC"), ("Arial", "Arial")])
            idx = font_combo.findData(str(self.settings.get("sub_font", "Microsoft YaHei")))
            if idx < 0:
                font_combo.addItem(str(self.settings.get("sub_font")), str(self.settings.get("sub_font")))
                idx = font_combo.count() - 1
            font_combo.setCurrentIndex(max(0, idx))
            font_combo.currentIndexChanged.connect(
                lambda _i, cb=font_combo: self._emit_setting("sub_font", cb.currentData()))
            self._combos["sub_font"] = font_combo
            s.addWidget(self._combo_row("字幕字体", font_combo))
            color_combo = self._combo([("白色", "#FFFFFF"), ("亮黄", "#FFE066"), ("青色", "#7FE7FF"), ("浅粉", "#FFD1E8")])
            idx = color_combo.findData(str(self.settings.get("sub_color", "#FFFFFF")))
            if idx >= 0:
                color_combo.setCurrentIndex(idx)
            color_combo.currentIndexChanged.connect(
                lambda _i, cb=color_combo: self._emit_setting("sub_color", cb.currentData()))
            self._combos["sub_color"] = color_combo
            s.addWidget(self._combo_row("字幕颜色", color_combo))
            outline_combo = self._combo([("黑色", "#000000"), ("深灰", "#333333"), ("深蓝", "#0B1B3A")])
            idx = outline_combo.findData(str(self.settings.get("sub_outline_color", "#000000")))
            if idx >= 0:
                outline_combo.setCurrentIndex(idx)
            outline_combo.currentIndexChanged.connect(
                lambda _i, cb=outline_combo: self._emit_setting("sub_outline_color", cb.currentData()))
            self._combos["sub_outline_color"] = outline_combo
            s.addWidget(self._combo_row("描边颜色", outline_combo))
            s.addWidget(self._hint("打开视频时会自动加载同名字幕（.srt / .ass / .ssa / .vtt 等）及内嵌字幕；字幕外观调整会实时生效并保存。"))
            s.addWidget(self._section_title("播放模式  PLAYBACK"))
            play_sel = PlayModeSelector(self.settings.get("play_mode", "sequential"), self.container)
            play_sel.modeChanged.connect(self._on_play_mode_changed)
            self._play_selectors.append(play_sel)
            s.addWidget(play_sel)
            s.addWidget(self._hint("随机播放 / 单曲循环 / 顺序播放 / 列表循环；列表循环会在当前文件夹内一直循环。"))
            s.addStretch(1)
            self._tab_stack.addWidget(self._scroll_wrap(sub_page))

        # ==================== 6) 字幕重置（初始化） ====================
        if not self.is_audio_mode:
            reset_page, rp = self._page(10)
            rp.addWidget(self._section_banner("弹幕 / 字幕重置（初始化）", "恢复字幕、均衡器、音频调节与视频调节默认值", "refresh"))
            self._build_reset_page(rp)
            self._tab_stack.addWidget(self._scroll_wrap(reset_page))
        else:
            play_page, pp = self._page(12)
            pp.addWidget(self._section_banner("播放模式", "随机播放 · 单曲循环 · 顺序播放 · 列表循环", "play_circle"))
            play_sel = PlayModeSelector(self.settings.get("play_mode", "sequential"), self.container)
            play_sel.modeChanged.connect(self._on_play_mode_changed)
            self._play_selectors.append(play_sel)
            pp.addWidget(play_sel)
            pp.addWidget(self._hint("随机播放：在当前文件夹列表内随机选择下一项；单曲循环：反复播放当前文件；"
                                    "顺序播放：按顺序播到末尾后停止；列表循环：在文件夹内一直循环播放。"))
            pp.addStretch(1)
            self._tab_stack.addWidget(self._scroll_wrap(play_page))

        self._tab_stack.setFixedHeight(542)
        self.root.addWidget(self._tab_stack)

    def _build_reset_page(self, parent_layout: QVBoxLayout) -> None:
        items = [
            ("重置字幕设置（初始化）", "恢复字幕字号 44px、延迟 0.0s、底部边距 48px、描边 2.4、字体微软雅黑、白色字幕与自动加载。",
             self._reset_subtitle_all, "subtitles"),
            ("重置均衡器", "关闭均衡器，并把 60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz 五个频段归零。",
             self._reset_eq, "sliders"),
            ("重置音频调节", "恢复自动输出设备、单声道关闭、音量均衡关闭、音量 100%、音频延迟 0.0s。",
             self._reset_audio_all, "volume"),
            ("重置视频调节", "恢复原始画面比例、自动硬解、HDR / 杜比视界开启、亮度 / 对比度 / 饱和度 / 伽马为 0。",
             self._reset_video_all, "film"),
            ("初始化全部快捷设置", "同时重置以上四项与播放模式（恢复为顺序播放）。",
             self._reset_all_adjustments, "refresh"),
        ]
        for label, desc, handler, icon_name in items:
            row = QHBoxLayout()
            row.setSpacing(10)
            btn = PillButton(label, icon=icon_name, kind="surface", height=36, parent=self.container,
                             tooltip=desc, font_size=12, padding=10)
            btn.clicked.connect(handler)
            row.addWidget(btn, 0, Qt.AlignmentFlag.AlignTop)
            lbl = QLabel(desc)
            lbl.setFont(font(10, 400))
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
            row.addWidget(lbl, 1)
            parent_layout.addLayout(row)

    # ------------------------------------------------------------------ tabs & interactions
    def _select_tab(self, idx: int) -> None:
        if idx < 0 or idx >= self._tab_stack.count():
            return
        self._tab_stack.setCurrentIndex(idx)
        for i, btn in enumerate(self._tab_buttons):
            btn.set_kind("primary" if i == idx else "ghost")

    def _select_tab_by_key(self, key: str) -> None:
        idx = self._tab_key_index.get(key)
        if idx is not None:
            self._select_tab(idx)

    def _on_play_mode_changed(self, mode: str) -> None:
        from ..playmode import normalize_play_mode
        m = normalize_play_mode(mode)
        for sel in self._play_selectors:
            if sel.mode() != m:
                sel.set_mode(m)
        self._emit_setting("play_mode", m)

    def _on_eq_bands_changed(self, vals: list[int]) -> None:
        self._emit_setting("eq_bands", list(vals))
        self._refresh_eq_summary()

    def _refresh_eq_summary(self) -> None:
        try:
            if not hasattr(self, "eq_summary"):
                return
            on = bool(self.settings.get("eq_enabled", False))
            vals = self.settings.get("eq_bands") or [0, 0, 0, 0, 0]
            val_txt = " / ".join(f"{int(v):+d}" if int(v) else "0" for v in vals) + " dB"
            self.eq_summary.setText(("已开启" if on else "未开启") + f" · 五段增益：{val_txt}")
        except Exception:
            pass

    def _apply_local_value(self, key: str, value: Any) -> None:
        """把重置后的默认值同步到弹层本地控件（不触发重复信号）。"""
        w = self._widgets.get(key)
        try:
            if w is not None:
                if isinstance(w, ToggleSwitch):
                    w.blockSignals(True)
                    if hasattr(w, "set_silent"):
                        w.set_silent(bool(value))
                    else:
                        w.setChecked(bool(value))
                    w.blockSignals(False)
                elif isinstance(w, tuple):
                    sl, lbl, fmt, scale = w
                    raw = int(round(float(value) * scale))
                    sl.blockSignals(True)
                    sl.setValue(max(sl.minimum(), min(sl.maximum(), raw)))
                    sl.blockSignals(False)
                    lbl.setText(fmt(raw))
            cb = self._combos.get(key)
            if cb is not None:
                idx = cb.findData(value)
                if idx >= 0:
                    cb.blockSignals(True)
                    cb.setCurrentIndex(idx)
                    cb.blockSignals(False)
        except Exception:
            pass
        if key == "eq_bands":
            try:
                self.eq.set_values(list(value))
            except Exception:
                pass

    def _emit_defaults(self, defaults: dict[str, Any]) -> None:
        if self._muted:
            return
        for k, v in defaults.items():
            self.settings[k] = v
            self.settingChanged.emit(k, v)
            self._apply_local_value(k, v)
        self._refresh_eq_summary()

    def _reset_subtitle_all(self) -> None:
        self._emit_defaults({
            "sub_auto": True, "sub_font": "Microsoft YaHei", "sub_size": 44, "sub_color": "#FFFFFF",
            "sub_outline_color": "#000000", "sub_outline": 2.4, "sub_margin": 48, "sub_delay": 0.0,
            "sub_track": "auto",
        })
        self.actionRequested.emit("reload_subtitle")

    def _reset_eq(self) -> None:
        self._apply_local_value("eq_enabled", False)
        self._emit_defaults({"eq_enabled": False, "eq_bands": [0, 0, 0, 0, 0]})

    def _reset_audio_all(self) -> None:
        self._emit_defaults({
            "audio_device": "auto", "mono_mix": False, "normalize_audio": False,
            "volume": 100, "audio_delay": 0.0,
        })

    def _reset_video_all(self) -> None:
        self._emit_defaults({
            "aspect": "original", "hwdec": "auto-safe", "deinterlace": False, "deband": True,
            "motion_smooth": False, "dv_mode": True, "tone_mapping": "bt.2390",
            "brightness": 0, "contrast": 0, "saturation": 0, "gamma": 0,
        })

    def _reset_all_adjustments(self) -> None:
        self._reset_subtitle_all()
        self._reset_eq()
        self._reset_audio_all()
        self._reset_video_all()
        for sel in self._play_selectors:
            sel.set_mode("sequential")
        self._emit_defaults({"play_mode": "sequential"})

    def _on_device_changed(self, _i: int) -> None:
        if self._muted:
            return
        self._emit_setting("audio_device", self.device_combo.currentData() or "auto")

    def _on_audio_track_changed(self, _i: int) -> None:
        if not self._muted:
            self.trackChangeRequested.emit("audio", self.audio_track_combo.currentData())

    def _on_video_track_changed(self, _i: int) -> None:
        if not self._muted:
            self.trackChangeRequested.emit("video", self.video_track_combo.currentData())

    def _on_sub_track_changed(self, _i: int) -> None:
        if not self._muted:
            self.trackChangeRequested.emit("sub", self.sub_track_combo.currentData())

    def _reset_video_adjust(self) -> None:
        for key in ("brightness", "contrast", "saturation", "gamma"):
            item = self._widgets.get(key)
            if item:
                sl, lbl, fmt, scale = item
                sl.blockSignals(True)
                sl.setValue(0)
                sl.blockSignals(False)
                lbl.setText(fmt(0))
            self._emit_setting(key, 0)

    def refresh_devices(self, *_args) -> None:
        was = self._muted
        self._muted = True
        current = str(self.settings.get("audio_device", "auto"))
        self.device_combo.clear()
        self.device_combo.addItem("自动选择（系统默认）", "auto")
        for dev in (self.controller.audio_device_list() or []):
            name = str(dev.get("name", ""))
            desc = str(dev.get("description") or name)
            driver = str(dev.get("driver", ""))
            label = f"{desc}" + (f"  ·  {driver}" if driver else "")
            self.device_combo.addItem(label, name)
        idx = self.device_combo.findData(current)
        if idx < 0:
            # 记录里的设备已不存在：回落到自动
            self.device_combo.setCurrentIndex(0)
        else:
            self.device_combo.setCurrentIndex(idx)
        self._muted = was

    def refresh_track_combos(self) -> None:
        was = self._muted
        self._muted = True
        try:
            # 音轨
            cur_a = self.audio_track_combo.currentData()
            self.audio_track_combo.clear()
            self.audio_track_combo.addItem("自动（默认音轨）", "auto")
            for t in self.controller.audio_tracks():
                label = self._track_label(t, "音轨")
                tid = t.get("id")
                self.audio_track_combo.addItem(label, tid)
                if t.get("selected"):
                    cur_a = tid
            ia = self.audio_track_combo.findData(cur_a)
            if ia < 0 and cur_a not in (None, "auto"):
                self.audio_track_combo.addItem(f"已选音轨 #{cur_a}", cur_a)
                ia = self.audio_track_combo.count() - 1
            self.audio_track_combo.setCurrentIndex(max(0, ia))
            # 视频轨道（仅视频模式弹层拥有）
            if hasattr(self, "video_track_combo"):
                cur_v = self.video_track_combo.currentData()
                self.video_track_combo.clear()
                self.video_track_combo.addItem("自动（默认视频轨）", "auto")
                for t in self.controller.video_tracks():
                    tid = t.get("id")
                    self.video_track_combo.addItem(self._track_label(t, "视频"), tid)
                    if t.get("selected"):
                        cur_v = tid
                iv = self.video_track_combo.findData(cur_v)
                if iv < 0 and cur_v not in (None, "auto"):
                    self.video_track_combo.addItem(f"已选视频轨 #{cur_v}", cur_v)
                    iv = self.video_track_combo.count() - 1
                self.video_track_combo.setCurrentIndex(max(0, iv))
            # 字幕轨道（仅视频模式弹层拥有）
            if hasattr(self, "sub_track_combo"):
                cur_s: Any = self.controller.cached.get("sid")
                self.sub_track_combo.clear()
                self.sub_track_combo.addItem("关闭字幕", "no")
                self.sub_track_combo.addItem("自动选择", "auto")
                for t in self.controller.subtitle_tracks():
                    tid = t.get("id")
                    self.sub_track_combo.addItem(self._track_label(t, "字幕"), tid)
                    if t.get("selected"):
                        cur_s = tid
                if cur_s is None:
                    self.sub_track_combo.setCurrentIndex(0)
                else:
                    isx = self.sub_track_combo.findData(cur_s)
                    if isx < 0:
                        self.sub_track_combo.addItem(f"已选字幕 #{cur_s}", cur_s)
                        isx = self.sub_track_combo.count() - 1
                    self.sub_track_combo.setCurrentIndex(isx)
        finally:
            self._muted = was

    def _track_label(self, t: dict[str, Any], prefix: str) -> str:
        tid = t.get("id", "?")
        parts = [f"#{tid}"]
        title = t.get("title") or ""
        lang = t.get("lang") or ""
        if lang:
            parts.append(str(lang))
        if title and title != lang:
            parts.append(str(title))
        codec = t.get("codec") or ""
        if codec:
            parts.append(str(codec))
        if t.get("type") == "video":
            w, h = t.get("demux-w"), t.get("demux-h")
            if w and h:
                parts.insert(1, f"{w}×{h}")
        else:
            ch = t.get("demux-channel-count")
            if ch:
                parts.append(f"{ch}ch")
        if t.get("external"):
            parts.append("外挂")
        elif t.get("type") == "sub":
            parts.append("内嵌")
        return "  ·  ".join(parts)

# ---------------------------------------------------------------------------
# 选集
# ---------------------------------------------------------------------------
class PlaylistRow(QWidget):
    clicked = Signal(int)

    def __init__(self, index: int, entry: dict[str, Any], active: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.index = index
        self.entry = entry
        self.active = bool(active)
        self._hover = False
        self.setFixedHeight(58)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setToolTip(str(entry.get("path", "")))

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.index)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(0.5, 0.5, w - 1, h - 1)
        path = rounded_path(r, 11)
        if self.active:
            p.fillPath(path, theme.qcolor(theme.ACCENT, 0.12))
            p.setPen(QPen(theme.qcolor(theme.ACCENT, 0.30), 1))
        elif self._hover:
            p.fillPath(path, QColor(theme.HOVER))
            p.setPen(QPen(QColor(theme.BORDER_2), 1))
        else:
            p.fillPath(path, QColor(theme.SURFACE_SOFT))
            p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(path)
        if self.active:
            bar_h = 26.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(QRectF(4, h / 2 - bar_h / 2, 3.5, bar_h), 1.75, 1.75)
        # 序号
        p.setFont(font(12, 700))
        p.setPen(QColor(theme.ACCENT if self.active else theme.MUTED))
        p.drawText(QRectF(14, 0, 34, h), int(Qt.AlignmentFlag.AlignCenter), f"{self.index + 1:02d}")
        # 标题
        title = str(self.entry.get("title") or Path(str(self.entry.get("path", ""))).stem)
        tf = font(13, 600 if self.active else 500)
        fm = QFontMetrics(tf)
        p.setFont(tf)
        p.setPen(QColor(theme.ACCENT if self.active else theme.TEXT))
        p.drawText(QRectF(56, 9, w - 56 - 48, 22), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   fm.elidedText(title, Qt.TextElideMode.ElideRight, w - 56 - 52))
        # 副信息
        dur = float(self.entry.get("duration") or 0)
        kind = "音频" if self.entry.get("kind") == "audio" else "视频"
        fmt = str(self.entry.get("format") or Path(str(self.entry.get("path", ""))).suffix.lstrip(".")).upper()
        meta = "  ·  ".join(x for x in (kind, format_time(dur) if dur else "", fmt) if x)
        p.setFont(font(11, 400))
        p.setPen(theme.qcolor(theme.ACCENT, 0.92) if self.active else theme.MUTED)
        p.drawText(QRectF(56, 31, w - 56 - 48, 18), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), meta)
        if self.active:
            icons.paint_icon(p, "play", theme.ACCENT, w - 32, h / 2 - 8, 16, 0.0)
        p.end()


class PlaylistPopup(ModalDialog):
    itemChosen = Signal(int)

    def __init__(self, entries: list[dict[str, Any]] | None = None, current_index: int = 0,
                 source_name: str = "", parent: QWidget | None = None, kind: str = "video"):
        entries = entries or []
        count = max(1, len(entries))
        height = min(600, 150 + count * 64 + 20)
        if len(entries) <= 3:
            height = 168 + count * 64
        super().__init__(parent, width=446, height=height, modal=False, popup=True)
        self.root.setContentsMargins(20, 16, 16, 14)
        self.root.setSpacing(10)
        self._entries = entries
        self._current = int(current_index)
        self._rows: list[PlaylistRow] = []
        self._kind = kind
        self._build(source_name)
        self.set_playlist(entries, current_index, source_name)

    def _build(self, source_name: str) -> None:
        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 4, 0)
        header.setSpacing(8)
        title = QLabel("选集")
        title.setFont(font(17, 700))
        title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        header.addWidget(title)
        self.count_label = QLabel("")
        self.count_label.setFont(font(11, 500))
        self.count_label.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        header.addWidget(self.count_label)
        header.addStretch(1)
        close_btn = IconButton("close", 30, 14, color=theme.MUTED, hover_color=theme.TEXT,
                               hover_bg=theme.HOVER, radius=15, tooltip="关闭", parent=self.container)
        close_btn.clicked.connect(self.close)
        header.addWidget(close_btn)
        self.root.addLayout(header)

        self.list_area = QScrollArea(self.container)
        self.list_area.setWidgetResizable(True)
        self.list_area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.list_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.list_area.viewport().setStyleSheet("background: transparent;")
        self.list_host = QWidget()
        self.list_host.setStyleSheet("background: transparent;")
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 8, 0)
        self.list_lay.setSpacing(6)
        self.list_lay.addStretch(1)
        self.list_area.setWidget(self.list_host)
        self.root.addWidget(self.list_area, 1)

        self.footer = QLabel("选择后立即切换播放，并同步加载字幕、音轨与上次播放位置。")
        self.footer.setFont(font(11, 400))
        self.footer.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        self.footer.setWordWrap(True)
        self.root.addWidget(self.footer)

    def set_playlist(self, entries: list[dict[str, Any]], current_index: int, source_name: str = "") -> None:
        self._entries = entries or []
        self._current = int(current_index)
        for row in self._rows:
            row.setParent(None)
            row.deleteLater()
        self._rows = []
        # 移除 stretch 之后的插入位置：先清空布局
        while self.list_lay.count():
            item = self.list_lay.takeAt(0)
            w = item.widget() if item else None
            if w is not None and w not in self._rows:
                w.setParent(None)
                w.deleteLater()
        self.list_lay.addStretch(1)
        if not self._entries:
            lbl = QLabel("当前列表为空")
            lbl.setFont(font(13, 500))
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(f"color: {theme.MUTED}; background: transparent; padding: 30px;")
            self.list_lay.insertWidget(0, lbl)
        else:
            for i, entry in enumerate(self._entries):
                row = PlaylistRow(i, entry, i == self._current, self.list_host)
                row.clicked.connect(self._on_row_clicked)
                self.list_lay.insertWidget(i, row)
                self._rows.append(row)
        total = len(self._entries)
        self.count_label.setText(f"第 {max(1, min(total, self._current + 1))} / {total} 个" if total else "暂无内容")
        if source_name:
            self.setToolTip(source_name)
        self.footer.setText(
            (f"来源：{source_name}  ·  " if source_name else "")
            + "选择后立即切换播放，并同步加载字幕、音轨与上次播放位置。"
        )
        if 0 <= self._current < len(self._rows):
            QTimer.singleShot(0, self._scroll_to_current)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._scroll_to_current)

    def _scroll_to_current(self) -> None:
        if 0 <= self._current < len(self._rows):
            self.list_area.ensureWidgetVisible(self._rows[self._current], 0, 90)

    def _on_row_clicked(self, index: int) -> None:
        self.itemChosen.emit(index)
        self.close()
