"""音频播放页右侧歌词：竖向排版、随时间滚动并居中高亮当前行。"""
from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from ..lrc import Lyrics
from . import icons, theme
from .theme import font

MAIN_ACTIVE_PX = 24.0
MAIN_NORMAL_PX = 17.5
TRANS_ACTIVE_PX = 14.5
TRANS_NORMAL_PX = 13.0
ROW_GAP = 18.0
TRANS_GAP = 5.0
LEFT_PAD = 26.0
RIGHT_PAD = 30.0
TOP_PAD_SYNCED = 14.0


class LyricsCanvas(QWidget):
    activeLineChanged = Signal(int)
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.lyrics: Lyrics | None = None
        self.active_index = -1
        self._rows: list[dict] = []
        self._content_height = 0
        self._view_height = 400
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)

    def set_viewport_height(self, h: int) -> None:
        if h != self._view_height:
            self._view_height = max(100, int(h))
            if self.lyrics and self.lyrics.synced:
                self._relayout(self.width(), emit_change=False)
                QTimer.singleShot(0, self._emit_active)

    def set_lyrics(self, lyrics: Lyrics | None) -> None:
        self.lyrics = lyrics
        self.active_index = -1
        self._relayout(self.width())
        self.update()
        self._emit_active()

    # ------------------------------------------------------------------ layout
    def _main_font(self) -> QFont:
        return font(int(MAIN_ACTIVE_PX), 700)

    def _normal_font(self) -> QFont:
        return font(int(MAIN_NORMAL_PX), 500)

    def _trans_font(self) -> QFont:
        return font(int(TRANS_ACTIVE_PX), 500)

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
        text_w = max(120.0, width - LEFT_PAD - RIGHT_PAD - 10)
        top_pad = max(36.0, self._view_height * 0.40) if sync else 20.0
        bottom_pad = max(48.0, self._view_height * 0.50) if sync else 60.0
        rows: list[dict] = []
        y = top_pad
        main_font = self._main_font()
        trans_font = self._trans_font()
        if self.lyrics:
            for line in self.lyrics.lines:
                main_h = self._measure(line.text or "♪", main_font, text_w)
                trans_h = self._measure(line.translation, trans_font, text_w) if line.translation else 0.0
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

    # ------------------------------------------------------------------ time & painting
    def set_time(self, t: float) -> None:
        if not self.lyrics or not self.lyrics.synced:
            return
        idx = self.lyrics.index_at(t)
        if idx != self.active_index:
            self.active_index = idx
            self.update()
            self._emit_active()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        if not self.lyrics or not self._rows:
            p.end()
            return
        sync = self.lyrics.synced
        w = self.width()
        center_y = self.height() * 0.0  # 仅用于类型提示，实际不参与
        viewport_center = self._parent_scroll_center()
        normal_font = self._normal_font()
        active_font = self._main_font()
        trans_font = self._trans_font()
        trans_active_font = font(int(TRANS_ACTIVE_PX), 600)
        for i, row in enumerate(self._rows):
            line = self.lyrics.lines[i]
            rect_x = LEFT_PAD
            rect_w = row["width"]
            is_active = sync and i == self.active_index
            dist = abs((row["y"] + row["h"] / 2.0) - viewport_center) if sync else 1000.0
            if sync:
                fade = max(0.30, min(0.95, 1.0 - max(0.0, dist - 90.0) / (self._view_height * 0.80)))
            else:
                fade = 0.92
            if is_active:
                # 左侧高亮短竖条
                bar_h = min(row["main_h"], 26.0)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.ACCENT))
                p.drawRoundedRect(QRectF(6.0, row["y"] + (row["main_h"] - bar_h) / 2.0, 4.0, bar_h), 2.0, 2.0)
                p.setFont(active_font)
                p.setPen(QColor(theme.TEXT))
            else:
                p.setFont(normal_font)
                col = QColor(theme.TEXT_2)
                col.setAlphaF(fade if sync else 0.92)
                p.setPen(col)
            p.drawText(QRectF(rect_x, row["y"], rect_w, row["main_h"]),
                       int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       line.text or "♪")
            if row["trans_h"] > 0:
                ty = row["y"] + row["main_h"] + TRANS_GAP
                if is_active:
                    p.setFont(trans_active_font)
                    p.setPen(QColor(theme.ACCENT if theme.IS_LIGHT else theme.mix(theme.ACCENT, "#FFFFFF", 0.35)))
                else:
                    p.setFont(trans_font)
                    tcol = QColor(theme.MUTED)
                    tcol.setAlphaF(max(0.32, fade - 0.08) if sync else 0.86)
                    p.setPen(tcol)
                p.drawText(QRectF(rect_x, ty, rect_w, row["trans_h"]),
                           int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           line.translation)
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
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.canvas = LyricsCanvas()
        self.scroll.setWidget(self.canvas)
        lay.addWidget(self.scroll)
        self._anim = QPropertyAnimation(self.scroll.verticalScrollBar(), b"value", self)
        self._anim.setDuration(480)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._target = 0
        self.canvas.activeLineChanged.connect(self._scroll_to)
        self.canvas.clicked.connect(self._on_canvas_clicked)
        self._lyrics: Lyrics | None = None
        self._suppress_scroll = False
        self._last_tick_time = 0.0
        self._pending_probe = False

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
        # 在布局完成前 viewport 可能尚未更新，用容器尺寸兜底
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
                   "将同名 .lrc 文件放在音频旁，下次打开会自动加载并同步")
        p.end()