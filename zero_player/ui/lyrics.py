"""音频播放页右侧歌词：竖向排版、逐行平滑放大与高亮、丝滑滚动。

v1.3.0 起不再对 LRC 做逐字 karaoke：整行在到达时间点后平滑放大并以封面同色系高亮，
切行时上一行平滑缩小淡出，当前行平滑放大并渐亮，滚动缓动更柔和。
"""
from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from ..lrc import Lyrics
from . import icons, theme
from .theme import font

ACTIVE_PX = 27.0          # 当前句放大后的字号
NORMAL_PX = 17.0          # 普通句字号
TRANS_ACTIVE_PX = 15.0    # 当前句翻译放大字号
TRANS_NORMAL_PX = 12.5    # 普通句翻译字号
ROW_GAP = 24.0
TRANS_GAP = 6.0
LEFT_PAD = 12.0
RIGHT_PAD = 26.0
ACTIVE_ANIM_SECS = 0.42   # 当前句放大 / 变色过渡时长
SCROLL_MS = 760           # 切行滚动时长


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _ease_out_cubic(v: float) -> float:
    v = _clamp01(v)
    return 1.0 - (1.0 - v) ** 3


def _ease_out_quint(v: float) -> float:
    v = _clamp01(v)
    return 1.0 - (1.0 - v) ** 5


def _mix_color(a: QColor, b: QColor, k: float) -> QColor:
    k = _clamp01(k)
    return QColor(
        int(round(a.red() + (b.red() - a.red()) * k)),
        int(round(a.green() + (b.green() - a.green()) * k)),
        int(round(a.blue() + (b.blue() - a.blue()) * k)),
        int(round(a.alpha() + (b.alpha() - a.alpha()) * k)),
    )


class LyricsCanvas(QWidget):
    activeLineChanged = Signal(int)
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.lyrics: Lyrics | None = None
        self.active_index = -1
        self._prev_index = -1
        self._prev_emph = 0.0
        self._time = 0.0
        self._accent = theme.ACCENT
        self._rows: list[dict] = []
        self._content_height = 0
        self._view_height = 400
        self._base_font: QFont = self._make_main_font()
        self._trans_font: QFont = self._make_trans_font()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)

    @staticmethod
    def _make_main_font() -> QFont:
        return font(int(ACTIVE_PX), 600)

    @staticmethod
    def _make_trans_font() -> QFont:
        return font(int(TRANS_ACTIVE_PX), 500)

    def set_accent_color(self, color: str) -> None:
        c = str(color or theme.ACCENT)
        if c != self._accent:
            self._accent = c
            self.update()

    def set_viewport_height(self, h: int) -> None:
        if h != self._view_height:
            self._view_height = max(100, int(h))
            if self.lyrics and self.lyrics.synced:
                self._relayout(self.width(), emit_change=False)
                QTimer.singleShot(0, self._emit_active)

    def set_lyrics(self, lyrics: Lyrics | None) -> None:
        self.lyrics = lyrics
        self.active_index = -1
        self._prev_index = -1
        self._prev_emph = 0.0
        self._time = 0.0
        self._relayout(self.width())
        self.update()
        self._emit_active()

    # ------------------------------------------------------------------ layout
    def _measure(self, text: str, fnt: QFont, width: float) -> float:
        fm = QFontMetricsF(fnt)
        if not text:
            return 0.0
        rect = fm.boundingRect(QRectF(0, 0, max(40.0, width), 10000.0),
                               int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft), text)
        return max(fm.height(), float(rect.height()))

    def _relayout(self, width: int, emit_change: bool = True) -> None:
        width = max(200, int(width or self.width()))
        sync = bool(self.lyrics and self.lyrics.synced)
        text_w = max(120.0, width - LEFT_PAD - RIGHT_PAD - 8)
        top_pad = max(36.0, self._view_height * 0.38) if sync else 20.0
        bottom_pad = max(48.0, self._view_height * 0.50) if sync else 60.0
        rows: list[dict] = []
        y = top_pad
        if self.lyrics:
            for line in self.lyrics.lines:
                content = line.text or "♪"
                main_h = self._measure(content, self._base_font, text_w)
                trans_h = self._measure(line.translation, self._trans_font, text_w) if line.translation else 0.0
                h = main_h + (TRANS_GAP + trans_h if trans_h else 0.0)
                rows.append({"y": y, "h": h, "main_h": main_h, "trans_h": trans_h, "width": text_w})
                y += h + ROW_GAP
        self._rows = rows
        self._content_height = int(y - (ROW_GAP if rows else 0) + bottom_pad)
        self.setFixedHeight(max(self._content_height, self._view_height))
        if emit_change:
            self._emit_active()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.lyrics:
            self._relayout(self.width(), emit_change=True)

    def target_scroll(self) -> int:
        if not self.lyrics or not self._rows:
            return 0
        if not self.lyrics.synced:
            return 0
        idx = self.active_index
        if idx < 0 or idx >= len(self._rows):
            idx = 0
        row = self._rows[idx]
        return int(round(row["y"] + row["h"] / 2.0 - self._view_height / 2.0))

    def _emit_active(self) -> None:
        self.activeLineChanged.emit(self.target_scroll())

    # ------------------------------------------------------------------ time & animation state
    def active_emphasis(self, idx: int | None = None, t: float | None = None) -> float:
        """返回某一行在当前时刻的强调程度 0..1（用于测试和绘制）。"""
        if not self.lyrics or not self.lyrics.synced:
            return 0.0
        idx = self.active_index if idx is None else idx
        if idx < 0 or idx >= len(self.lyrics.lines):
            return 0.0
        tt = self._time if t is None else float(t)
        line = self.lyrics.lines[idx]
        return _ease_out_cubic((tt - line.time) / ACTIVE_ANIM_SECS)

    def line_emphasis(self, i: int, t: float | None = None) -> float:
        """当前行平滑放大，同时上一行平滑缩小，避免切行时字号瞬间跳变。"""
        if not self.lyrics or not self.lyrics.synced:
            return 0.0
        tt = self._time if t is None else float(t)
        idx = self.active_index
        if idx < 0 or idx >= len(self.lyrics.lines):
            if self._prev_index == i:
                return self._prev_emph * (1.0 - _ease_out_cubic((tt - self._time + ACTIVE_ANIM_SECS) / ACTIVE_ANIM_SECS))
            return 0.0
        line = self.lyrics.lines[idx]
        p = _clamp01((tt - line.time) / ACTIVE_ANIM_SECS)
        if i == idx:
            return _ease_out_cubic(p)
        if i == self._prev_index and p < 1.0:
            return self._prev_emph * (1.0 - _ease_out_cubic(p))
        return 0.0

    def set_time(self, t: float) -> None:
        if not self.lyrics or not self.lyrics.synced:
            return
        t = float(t)
        changed = abs(t - self._time) >= 0.008
        old_idx = self.active_index
        old_t = self._time
        self._time = t
        idx = self.lyrics.index_at(t)
        if idx != old_idx:
            jumped = abs(t - old_t) > 0.85 or t < old_t - 0.05
            old_emph = self.active_emphasis(old_idx, old_t) if 0 <= old_idx < len(self._rows) else 0.0
            if old_idx >= 0 and idx >= 0 and not jumped and old_emph > 0.02:
                self._prev_index = old_idx
                self._prev_emph = old_emph
            else:
                self._prev_index = -1
                self._prev_emph = 0.0
            self.active_index = idx
            self.update()
            self._emit_active()
        elif changed:
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def _normal_color(self, fade: float) -> QColor:
        col = QColor(theme.TEXT_2)
        col.setAlphaF(max(0.0, min(1.0, 0.28 + 0.64 * fade)))
        return col

    def _active_color(self) -> QColor:
        col = QColor(self._accent)
        col.setAlphaF(1.0)
        return col

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if not self.lyrics or not self._rows:
            p.end()
            return
        sync = self.lyrics.synced
        viewport_center = self._parent_scroll_center()
        base_font = self._base_font
        trans_font = self._trans_font
        main_scale_norm = NORMAL_PX / ACTIVE_PX
        trans_scale_norm = TRANS_NORMAL_PX / TRANS_ACTIVE_PX
        accent_col = self._active_color()
        for i, row in enumerate(self._rows):
            line = self.lyrics.lines[i]
            rect_x = LEFT_PAD
            rect_w = row["width"]
            if sync:
                dist = abs((row["y"] + row["h"] / 2.0) - viewport_center)
                fade = max(0.20, min(1.0, 1.0 - max(0.0, dist - 70.0) / (self._view_height * 0.78)))
                emphasis = self.line_emphasis(i) if i == self.active_index or i == self._prev_index else 0.0
            else:
                fade = 0.92
                emphasis = 0.0

            main_scale = main_scale_norm + (1.0 - main_scale_norm) * emphasis
            main_col = _mix_color(self._normal_color(fade), accent_col, emphasis)
            p.save()
            # 以行块左中为锚点缩放，保证左对齐并让放大/缩小过程稳定居中
            p.translate(rect_x, row["y"] + row["main_h"] / 2.0)
            p.scale(main_scale, main_scale)
            p.setFont(base_font)
            p.setPen(main_col)
            p.drawText(QRectF(0.0, -row["main_h"] / 2.0, rect_w, row["main_h"]),
                       int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       line.text or "♪")
            p.restore()

            if row["trans_h"] > 0:
                ty = row["y"] + row["main_h"] + TRANS_GAP
                trans_norm = QColor(theme.MUTED)
                trans_norm.setAlphaF(max(0.0, min(1.0, (0.30 + 0.55 * fade))))
                trans_scale = trans_scale_norm + (1.0 - trans_scale_norm) * emphasis
                trans_col = _mix_color(trans_norm, accent_col, emphasis)
                p.save()
                p.translate(rect_x, ty + row["trans_h"] / 2.0)
                p.scale(trans_scale, trans_scale)
                p.setFont(trans_font)
                p.setPen(trans_col)
                p.drawText(QRectF(0.0, -row["trans_h"] / 2.0, rect_w, row["trans_h"]),
                           int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           line.translation)
                p.restore()
        p.end()

    def _parent_scroll_center(self) -> float:
        p = self.parent()
        while p is not None and not isinstance(p, QScrollArea):
            p = p.parent()
        if isinstance(p, QScrollArea):
            vp = p.viewport()
            bar = p.verticalScrollBar()
            return float(bar.value()) + vp.height() / 2.0
        return float(self.height()) / 2.0


class LyricsView(QWidget):
    """带平滑滚动的歌词容器。无歌词时显示空白占位由外层控制。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(False)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.viewport().setStyleSheet("background: transparent;")
        self.scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { width: 6px; background: transparent; margin: 4px 0; }"
            "QScrollBar::handle:vertical { background: rgba(127,127,127,90); border-radius: 3px; min-height: 28px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
        )
        self.canvas = LyricsCanvas()
        self.scroll.setWidget(self.canvas)
        lay.addWidget(self.scroll)
        self._anim = QPropertyAnimation(self.scroll.verticalScrollBar(), b"value", self)
        self._anim.setDuration(SCROLL_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._target = 0
        self.canvas.activeLineChanged.connect(self._scroll_to)
        self.canvas.clicked.connect(self._on_canvas_clicked)
        self._lyrics: Lyrics | None = None
        self._suppress_scroll = False

    def set_accent_color(self, color: str) -> None:
        self.canvas.set_accent_color(color)

    def _on_canvas_clicked(self) -> None:
        parent = self.parent()
        while parent is not None and not hasattr(parent, "handle_background_click"):
            parent = parent.parent()
        if parent is not None:
            parent.handle_background_click()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        vp = self.scroll.viewport()
        try:
            vp_w = vp.width()
            vp_h = vp.height()
        except Exception:
            vp_w, vp_h = self.width(), self.height()
        if vp_w < 50:
            vp_w = self.width()
        if vp_h < 50:
            vp_h = self.height()
        self.canvas.setFixedWidth(vp_w)
        self.canvas.set_viewport_height(vp_h)
        self._apply_scroll_immediately()

    def set_lyrics(self, lyrics: Lyrics | None) -> None:
        self._lyrics = lyrics
        self._anim.stop()
        self.canvas.set_lyrics(lyrics)
        vp = self.scroll.viewport()
        vp_w = vp.width() if vp.width() > 50 else self.width()
        vp_h = vp.height() if vp.height() > 50 else self.height()
        self.canvas.setFixedWidth(vp_w)
        self.canvas.set_viewport_height(vp_h)
        self.canvas._relayout(vp_w, emit_change=False)
        self.scroll.verticalScrollBar().setValue(0)

    def set_time(self, t: float) -> None:
        self.canvas.set_time(t)

    def _scroll_to(self, target: int) -> None:
        if self._lyrics is None or not self._lyrics.synced:
            return
        bar = self.scroll.verticalScrollBar()
        target = max(bar.minimum(), min(bar.maximum(), int(target)))
        if abs(bar.value() - target) <= 1 or self._suppress_scroll:
            return
        self._target = target
        self._anim.stop()
        self._anim.setStartValue(bar.value())
        self._anim.setEndValue(target)
        self._anim.start()

    def _apply_scroll_immediately(self) -> None:
        if self._lyrics is None:
            self.scroll.verticalScrollBar().setValue(0)
            return
        bar = self.scroll.verticalScrollBar()
        target = max(bar.minimum(), min(bar.maximum(), self.canvas.target_scroll()))
        self._suppress_scroll = True
        self._anim.stop()
        bar.setValue(target)
        self._suppress_scroll = False

    def scroll_to_time(self, t: float) -> None:
        """立即定位到某个时刻（用于打开音频时首帧）。"""
        if self._lyrics is None or not self._lyrics.synced:
            return
        self.canvas.active_index = self._lyrics.index_at(t)
        self.canvas._prev_index = -1
        self.canvas._prev_emph = 0.0
        self.canvas._time = float(t)
        self.canvas.update()
        self._apply_scroll_immediately()


class LyricsEmpty(QWidget):
    """无歌词时的安静占位。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx = self.width() / 2.0
        cy = self.height() / 2.0 - 26
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor(theme.TEXT, 0.045))
        p.drawEllipse(QRectF(cx - 36, cy - 36, 72, 72))
        icons.paint_icon(p, "music", theme.MUTED, cx - 17, cy - 17, 34, 1.5)
        p.setFont(font(17, 600))
        p.setPen(QColor(theme.TEXT_2))
        p.drawText(QRectF(0, cy + 48, self.width(), 28), int(Qt.AlignmentFlag.AlignCenter), "暂无歌词")
        p.setFont(font(12, 400))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(0, cy + 80, self.width(), 22), int(Qt.AlignmentFlag.AlignCenter),
                   "将同目录同名的 .lrc 歌词文件放在音频旁，下次打开会自动加载")
        p.end()
