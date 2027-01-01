"""播放页的可视化组件：视频画布、音频播放页、控制栏、时间轴与悬浮预览。"""
from __future__ import annotations

import bisect
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QFontMetricsF, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from ..lrc import Lyrics, format_time
from ..mpv_lib import format_speed
from . import icons, theme
from .lyrics import LyricsEmpty, LyricsView
from .theme import font
from .widgets import (IconButton, PillButton, SubtitleButton, draw_multiline_elided, rounded_path)


class ClickSurface(QWidget):
    """把单击 / 双击 / 右键分开：单击延迟触发，双击时取消单击。"""

    clicked = Signal()
    doubleClicked = Signal()
    rightClicked = Signal(QPoint)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(220)
        self._click_timer.timeout.connect(self.clicked.emit)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._click_timer.start()
        elif e.button() == Qt.MouseButton.RightButton:
            self._click_timer.stop()
            self.rightClicked.emit(e.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._click_timer.stop()
            self.doubleClicked.emit()

    def cancel_pending_click(self) -> None:
        self._click_timer.stop()


class VideoSurface(ClickSurface):
    """纯黑背景画布；实际视频由 mpv OpenGL 控件渲染，控制层叠在它上方。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        p.end()


# ---------------------------------------------------------------------------
# 音频播放页
# ---------------------------------------------------------------------------
class CoverArt(QWidget):
    """大尺寸正方形封面，带柔和的环境光晕与占位图。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._pixmap = QPixmap()
        self._c1 = "#5B7BD5"
        self._c2 = "#7C6FD8"
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_cover(self, pixmap: QPixmap | None, colors: tuple[str, str] | list[str] | None = None) -> None:
        self._pixmap = pixmap if (pixmap is not None and not pixmap.isNull()) else QPixmap()
        if colors and len(colors) >= 2:
            self._c1, self._c2 = str(colors[0]), str(colors[1])
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        # 柔和投影（浅色主题下更轻）
        alphas = (18, 24, 32) if theme.IS_LIGHT else (46, 62, 86)
        for i, alpha in enumerate(alphas):
            grow = 4 + i * 4
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(QRectF(4 - grow * 0.2, 8 + i * 3, w - 8 + grow * 0.4, h - 4), 26, 26)
        rect = QRectF(0, 0, w, h)
        path = rounded_path(rect, 24)
        if self._pixmap.isNull():
            g = QLinearGradient(rect.topLeft(), rect.bottomRight())
            g.setColorAt(0.0, QColor(theme.PLACEHOLDER_A))
            g.setColorAt(1.0, QColor(theme.PLACEHOLDER_B))
            p.fillPath(path, g)
            p.save()
            p.setClipPath(path)
            p.setPen(QPen(theme.qcolor(theme.PLACEHOLDER_ICON, 0.16), 1))
            for rad in (w * 0.26, w * 0.42, w * 0.60):
                p.drawEllipse(rect.center(), rad, rad)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qcolor(theme.PLACEHOLDER_ICON, 0.12))
            p.drawEllipse(rect.center(), w * 0.17, w * 0.17)
            p.restore()
            icon_sz = int(w * 0.26)
            icons.paint_icon(p, "music", theme.PLACEHOLDER_ICON, w / 2 - icon_sz / 2, h / 2 - icon_sz / 2 - 10,
                             icon_sz, 1.4, opacity=1.0)
            p.setFont(font(11, 700))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(0, h / 2 + icon_sz * 0.62, w, 20), int(Qt.AlignmentFlag.AlignCenter), "ZERO AUDIO")
        else:
            p.save()
            p.setClipPath(path)
            scaled = self._pixmap.scaled(int(w), int(h), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
            sx = (scaled.width() - w) / 2.0
            sy = (scaled.height() - h) / 2.0
            p.drawPixmap(rect, scaled, QRectF(sx, sy, w, h))
            if not theme.IS_LIGHT:
                # 深色模式下保留顶部微高光
                gloss = QLinearGradient(0, 0, 0, h * 0.35)
                gloss.setColorAt(0.0, QColor(255, 255, 255, 28))
                gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillRect(QRectF(0, 0, w, h * 0.35), gloss)
            p.restore()
        edge = QColor(0, 0, 0, 30) if theme.IS_LIGHT else QColor(255, 255, 255, 34)
        p.setPen(QPen(edge, 1.0 if theme.IS_LIGHT else 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(rounded_path(rect.adjusted(0.6, 0.6, -0.6, -0.6), 24))
        p.end()


class AudioView(ClickSurface):
    """音频播放界面：左侧大正方形封面与标签信息，右侧歌词。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._pixmap = QPixmap()
        self._c1 = "#5B7BD5"
        self._c2 = "#7C6FD8"
        self._lyrics: Lyrics | None = None
        self._build()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def _build(self) -> None:
        root = QGridLayout(self)
        root.setContentsMargins(72, 86, 56, 150)
        root.setHorizontalSpacing(48)
        root.setVerticalSpacing(0)
        root.setRowStretch(0, 1)
        self._root = root

        # 左侧
        self.left = QWidget(self)
        self.left.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        left_lay = QVBoxLayout(self.left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(0)
        self.cover = CoverArt(self.left)
        left_lay.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignHCenter)
        left_lay.addSpacing(20)
        self.title_label = QLabel("")
        self.title_label.setFont(font(23, 700))
        self.title_label.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        self.title_label.setWordWrap(True)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        left_lay.addWidget(self.title_label)
        left_lay.addSpacing(7)
        self.artist_label = QLabel("")
        self.artist_label.setFont(font(15, 500))
        self.artist_label.setStyleSheet(
            f"color: {theme.ACCENT if theme.IS_LIGHT else theme.mix(theme.ACCENT, '#FFFFFF', 0.30)}; background: transparent;"
        )
        self.artist_label.setWordWrap(True)
        self.artist_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.artist_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        left_lay.addWidget(self.artist_label)
        left_lay.addSpacing(5)
        self.album_label = QLabel("")
        self.album_label.setFont(font(13, 400))
        self.album_label.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        self.album_label.setWordWrap(True)
        self.album_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.album_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        left_lay.addWidget(self.album_label)
        left_lay.addSpacing(9)
        self.meta_label = QLabel("")
        self.meta_label.setFont(font(12, 400))
        self.meta_label.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        self.meta_label.setWordWrap(True)
        self.meta_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.meta_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        left_lay.addWidget(self.meta_label)
        left_lay.addStretch(1)
        root.addWidget(self.left, 0, 1, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        # 右侧歌词面板
        self.right = QWidget(self)
        self.right.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.right.setMaximumWidth(1040)
        self.right.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        right_lay = QVBoxLayout(self.right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(10)
        header = QHBoxLayout()
        header.setContentsMargins(4, 0, 4, 0)
        header.setSpacing(10)
        self.lyrics_title = QLabel("歌词")
        self.lyrics_title.setFont(font(12, 600))
        self.lyrics_title.setStyleSheet(f"color: {theme.MUTED}; background: transparent; letter-spacing: 2px;")
        self.lyrics_title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        header.addWidget(self.lyrics_title)
        header.addStretch(1)
        right_lay.addLayout(header)
        self.stack = QStackedWidget(self.right)
        self.stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        self.lyrics_view = LyricsView(self.stack)
        self.lyrics_empty = LyricsEmpty(self.stack)
        self.stack.addWidget(self.lyrics_view)
        self.stack.addWidget(self.lyrics_empty)
        right_lay.addWidget(self.stack, 1)
        root.addWidget(self.right, 0, 2)
        self._centered = False
        self._has_cover = False
        self._has_lyrics = False

    def _accent_from_cover(self) -> str:
        """取封面主色（与背景同色系），并保证在当前主题下足够醒目可读。"""
        try:
            c = QColor(self._c1 or "#5B7BD5")
            h, s, l, _a = c.getHsl()
            if h < 0:
                h = 210
            if theme.IS_LIGHT:
                s = max(s, 165)
                l = max(92, min(138, l if l > 0 else 110))
            else:
                s = max(s, 150)
                l = max(178, min(225, l if l > 0 else 195))
            out = QColor()
            out.setHsl(h, min(255, s), l)
            return out.name()
        except Exception:
            return theme.ACCENT

    def _apply_layout_mode(self, has_cover: bool, has_lyrics: bool) -> None:
        """有歌词时左封面右歌词；无封面且无歌词时封面与信息整体居中。"""
        self._has_cover = bool(has_cover)
        self._has_lyrics = bool(has_lyrics)
        centered = (not has_cover) and (not has_lyrics)
        self._centered = centered
        self.right.setVisible(not centered)
        self._root.setHorizontalSpacing(0 if centered else 48)
        self._root.setContentsMargins(40 if centered else 72, 86, 40 if centered else 56, 150)
        self._root.setColumnStretch(0, 1 if centered else 0)
        self._root.setColumnStretch(1, 0)
        self._root.setColumnStretch(2, 0 if centered else 1)
        self._root.setColumnStretch(3, 1 if centered else 0)
        align = Qt.AlignmentFlag.AlignHCenter if centered else Qt.AlignmentFlag.AlignLeft
        for lbl in (self.title_label, self.artist_label, self.album_label, self.meta_label):
            lbl.setAlignment(align)
        left_align = Qt.AlignmentFlag.AlignTop | (Qt.AlignmentFlag.AlignHCenter if centered else Qt.AlignmentFlag.AlignLeft)
        try:
            self._root.setAlignment(self.left, left_align)
        except Exception:
            pass
        accent = self._accent_from_cover()
        self.lyrics_view.set_accent_color(accent)
        try:
            self.artist_label.setStyleSheet(
                f"color: {accent}; background: transparent;"
            )
        except Exception:
            pass
        self._resize_cover()

    def handle_background_click(self) -> None:
        self.clicked.emit()

    def set_cover_pixmap(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap if (pixmap is not None and not pixmap.isNull()) else QPixmap()
        self.update()

    def set_now_playing(self, *, title: str, artist: str, album: str, meta: str,
                        cover: QPixmap | None, colors: tuple[str, str] | list[str] | None,
                        lyrics: Lyrics | None, lyrics_badge: str = "") -> None:
        self._lyrics = lyrics
        if colors and len(colors) >= 2:
            self._c1, self._c2 = str(colors[0]), str(colors[1])
        self.title_label.setText(title or "未知音频")
        self.artist_label.setText(artist)
        self.artist_label.setVisible(bool(artist))
        self.album_label.setText(album)
        self.album_label.setVisible(bool(album))
        self.meta_label.setText(meta)
        self.meta_label.setVisible(bool(meta))
        has_cover = cover is not None and not cover.isNull()
        self.cover.set_cover(cover, (self._c1, self._c2))
        self.set_cover_pixmap(cover)
        has_lyrics = bool(lyrics and lyrics.lines)
        if has_lyrics:
            self.lyrics_view.set_lyrics(lyrics)
            self.stack.setCurrentWidget(self.lyrics_view)
        else:
            self.lyrics_view.set_lyrics(None)
            self.stack.setCurrentWidget(self.lyrics_empty)
        self._apply_layout_mode(has_cover, has_lyrics)

    def set_loading(self, title: str) -> None:
        self._lyrics = None
        self._pixmap = QPixmap()
        self.title_label.setText(title)
        self.artist_label.setVisible(False)
        self.album_label.setVisible(False)
        self.meta_label.setText("正在读取音频标签…")
        self.meta_label.setVisible(True)
        self.cover.set_cover(None, (self._c1, self._c2))
        self.lyrics_view.set_lyrics(None)
        self.stack.setCurrentWidget(self.lyrics_empty)
        self._apply_layout_mode(False, False)

    def set_time(self, t: float) -> None:
        if self._lyrics is not None:
            self.lyrics_view.set_time(t)

    def _resize_cover(self) -> None:
        avail_h = max(200, self.height() - 86 - 150)
        size = int(max(230, min(400, avail_h - 190, self.width() * 0.30)))
        if self.cover.width() != size:
            self.cover.setFixedSize(size, size)
            self.left.setFixedWidth(size)
            if self._centered:
                self.left.adjustSize()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._resize_cover()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        if theme.IS_LIGHT:
            self._paint_light(p, w, h)
            p.end()
            return
        # —— 深色模式：保留原有深色氛围 ——
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0.0, QColor("#070B12"))
        g.setColorAt(0.58, QColor("#0A111C"))
        g.setColorAt(1.0, QColor("#0E1624"))
        p.fillRect(self.rect(), g)
        if not self._pixmap.isNull():
            scaled = self._pixmap.scaled(max(1, w), max(1, h), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
            sx = (scaled.width() - w) / 2.0
            sy = (scaled.height() - h) / 2.0
            p.save()
            p.setOpacity(0.20)
            p.drawPixmap(QRectF(0, 0, w, h), scaled, QRectF(sx, sy, w, h))
            p.restore()
            p.fillRect(self.rect(), QColor(5, 9, 16, 150))
        c1 = QColor(self._c1)
        g1 = QRadialGradient(w * 0.24, h * 0.40, max(w, h) * 0.55)
        g1.setColorAt(0.0, QColor(c1.red(), c1.green(), c1.blue(), 105))
        g1.setColorAt(0.55, QColor(c1.red(), c1.green(), c1.blue(), 28))
        g1.setColorAt(1.0, QColor(c1.red(), c1.green(), c1.blue(), 0))
        p.fillRect(self.rect(), g1)
        c2 = QColor(self._c2)
        g2 = QRadialGradient(w * 0.86, h * 0.86, max(w, h) * 0.50)
        g2.setColorAt(0.0, QColor(c2.red(), c2.green(), c2.blue(), 88))
        g2.setColorAt(0.6, QColor(c2.red(), c2.green(), c2.blue(), 18))
        g2.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
        p.fillRect(self.rect(), g2)
        v = QLinearGradient(0, 0, 0, h)
        v.setColorAt(0.0, QColor(3, 6, 11, 150))
        v.setColorAt(0.18, QColor(3, 6, 11, 20))
        v.setColorAt(0.72, QColor(3, 6, 11, 24))
        v.setColorAt(1.0, QColor(3, 6, 11, 190))
        p.fillRect(self.rect(), v)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 10), 1))
        p.drawEllipse(QPointF(w * 0.86, h * 0.16), w * 0.28, w * 0.28)
        p.drawEllipse(QPointF(w * 0.86, h * 0.16), w * 0.36, w * 0.36)
        p.end()

    def _paint_light(self, p: QPainter, w: int, h: int) -> None:
        """浅色极简音频页：以封面 / 专辑主色生成的同色系柔和底色。"""
        # 主底色：由封面主色向白色大量混合得到的同色系渐变
        t1 = QColor(theme.mix(self._c1, "#FFFFFF", 0.80))
        t2 = QColor(theme.mix(self._c2, "#FFFFFF", 0.84))
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0.0, t1)
        g.setColorAt(0.50, QColor("#FBFCFE"))
        g.setColorAt(1.0, t2)
        p.fillRect(self.rect(), g)
        # 封面轻虚化纹理（压低透明度，保持白色主调）
        if not self._pixmap.isNull():
            scaled = self._pixmap.scaled(max(1, w), max(1, h), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
            sx = (scaled.width() - w) / 2.0
            sy = (scaled.height() - h) / 2.0
            p.save()
            p.setOpacity(0.11)
            p.drawPixmap(QRectF(0, 0, w, h), scaled, QRectF(sx, sy, w, h))
            p.restore()
            p.fillRect(self.rect(), QColor(250, 251, 253, 150))
        # 柔和同色系光晕：左上取主色一、右下取主色二
        c1 = QColor(self._c1)
        g1 = QRadialGradient(w * 0.18, h * 0.20, max(w, h) * 0.62)
        g1.setColorAt(0.0, QColor(c1.red(), c1.green(), c1.blue(), 46))
        g1.setColorAt(0.55, QColor(c1.red(), c1.green(), c1.blue(), 14))
        g1.setColorAt(1.0, QColor(c1.red(), c1.green(), c1.blue(), 0))
        p.fillRect(self.rect(), g1)
        c2 = QColor(self._c2)
        g2 = QRadialGradient(w * 0.88, h * 0.84, max(w, h) * 0.58)
        g2.setColorAt(0.0, QColor(c2.red(), c2.green(), c2.blue(), 40))
        g2.setColorAt(0.58, QColor(c2.red(), c2.green(), c2.blue(), 12))
        g2.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
        p.fillRect(self.rect(), g2)


# ---------------------------------------------------------------------------
# 时间轴与悬浮预览
# ---------------------------------------------------------------------------
class TimelineWidget(QWidget):
    seekRequested = Signal(float)
    scrubTo = Signal(float)
    hoverTime = Signal(float)
    hoverLeft = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.position = 0.0
        self.duration = 0.0
        self.buffered = 0.0
        self.chapters: list[float] = []
        self._hover_ratio = -1.0
        self._dragging = False
        self._light_surface = False
        self.setFixedHeight(24)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("")

    def set_position(self, value: float) -> None:
        if abs(value - self.position) > 0.001:
            self.position = max(0.0, float(value))
            self.update()

    def set_duration(self, value: float) -> None:
        self.duration = max(0.0, float(value))
        self.update()

    def set_buffered(self, value: float) -> None:
        self.buffered = max(0.0, float(value))
        self.update()

    def set_light_surface(self, light: bool) -> None:
        """True 表示时间轴位于浅色背景（浅色模式音频页），使用深色轨道。"""
        self._light_surface = bool(light)
        self.update()

    def set_chapters(self, chapters: list[dict[str, Any]] | list[float]) -> None:
        out: list[float] = []
        for ch in chapters or []:
            try:
                out.append(float(ch["time"]) if isinstance(ch, dict) else float(ch))
            except Exception:
                continue
        self.chapters = out
        self.update()

    def _ratio_from_x(self, x: float) -> float:
        w = max(1, self.width() - 12)
        return max(0.0, min(1.0, (float(x) - 6.0) / w))

    def _time_from_x(self, x: float) -> float:
        return self._ratio_from_x(x) * self.duration

    def _x_from_ratio(self, ratio: float) -> float:
        return 6.0 + max(0.0, min(1.0, ratio)) * max(1, self.width() - 12)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.duration > 0:
            self._dragging = True
            self._hover_ratio = self._ratio_from_x(e.position().x())
            t = self._time_from_x(e.position().x())
            self.scrubTo.emit(t)
            self.hoverTime.emit(t)
            self.update()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        t = self._time_from_x(e.position().x())
        self._hover_ratio = self._ratio_from_x(e.position().x())
        if self._dragging and self.duration > 0:
            self.scrubTo.emit(t)
        if self.duration > 0:
            self.hoverTime.emit(t)
        self.update()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            t = self._time_from_x(e.position().x())
            self.seekRequested.emit(t)
            if self.rect().contains(e.position().toPoint()):
                self.hoverTime.emit(t)
            self.update()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def leaveEvent(self, e):
        if not self._dragging:
            self._hover_ratio = -1.0
            self.hoverLeft.emit()
            self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        x0, x1 = 6.0, w - 6.0
        usable = max(1.0, x1 - x0)
        cy = h / 2.0
        bar_h = 4.0
        dur = self.duration
        pos_r = 0.0 if dur <= 0 else max(0.0, min(1.0, self.position / dur))
        ls = self._light_surface and theme.IS_LIGHT
        track_c = QColor(0, 0, 0, 30) if ls else QColor(255, 255, 255, 46)
        buf_c = QColor(0, 0, 0, 46) if ls else QColor(255, 255, 255, 66)
        # 轨道
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_c)
        p.drawRoundedRect(QRectF(x0, cy - bar_h / 2, usable, bar_h), 2.0, 2.0)
        if dur > 0:
            buf_r = max(pos_r, min(1.0, max(self.buffered, self.position) / dur if self.buffered else pos_r))
            if buf_r > 0.001:
                p.setBrush(buf_c)
                p.drawRoundedRect(QRectF(x0, cy - bar_h / 2, usable * buf_r, bar_h), 2.0, 2.0)
            if pos_r > 0.0005:
                pw = max(4.0, usable * pos_r)
                g = QLinearGradient(x0, 0, x0 + usable, 0)
                g.setColorAt(0.0, QColor(theme.ACCENT))
                g.setColorAt(1.0, QColor(theme.ACCENT_2))
                p.setBrush(g)
                p.drawRoundedRect(QRectF(x0, cy - bar_h / 2, pw, bar_h), 2.0, 2.0)
            # 章节刻度
            tick_c = QColor(255, 255, 255, 210) if ls else QColor(5, 10, 18, 190)
            for ct in self.chapters:
                if 0 < ct < dur:
                    cx = x0 + usable * (ct / dur)
                    p.setPen(QPen(tick_c, 1.4))
                    p.drawLine(QPointF(cx, cy - 3), QPointF(cx, cy + 3))
            # 悬停 / 拖拽高亮与圆点
            if self._hover_ratio >= 0 or self._dragging:
                hr = self._hover_ratio if self._hover_ratio >= 0 else pos_r
                hx = x0 + usable * hr
                p.setPen(QPen(QColor(0, 0, 0, 95) if ls else QColor(255, 255, 255, 170), 1.2))
                p.drawLine(QPointF(hx, 1.0), QPointF(hx, h - 1.0))
                p.setPen(QPen(QColor(theme.ACCENT), 2.2))
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(hx, cy), 5.2, 5.2)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.ACCENT) if ls else QColor(255, 255, 255, 235))
                p.drawEllipse(QPointF(x0 + usable * pos_r, cy), 4.0, 4.0)
        p.end()


class TimelinePreview(QWidget):
    """时间轴悬停浮层：视频显示当前画面缩略图+时间；音频显示时间与当前歌词。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.kind = "video"
        self.pixmap = QPixmap()
        self.time = 0.0
        self.duration = 0.0
        self.lyric = ""
        self.quality = ""
        self.title = ""
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()

    def _metrics(self) -> tuple[int, int]:
        if self.kind == "video":
            return 198, 152
        if self.lyric:
            fm = QFontMetrics(font(12, 400))
            tw = min(360, max(250, fm.horizontalAdvance(self.lyric) + 40))
            return int(tw), 74
        return 190, 46

    def set_time_label(self, t: float, dur: float) -> None:
        self.time = max(0.0, float(t))
        self.duration = max(0.0, float(dur))

    def configure(self, *, kind: str, time: float, duration: float, pixmap: QPixmap | None = None,
                  lyric: str = "", quality: str = "", title: str = "") -> None:
        self.kind = kind
        self.set_time_label(time, duration)
        self.pixmap = pixmap if (pixmap is not None and not pixmap.isNull()) else QPixmap()
        self.lyric = lyric or ""
        self.quality = quality or ""
        self.title = title or ""
        w, h = self._metrics()
        self.setFixedSize(w, h)
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        r = QRectF(0.5, 0.5, w - 1, h - 1)
        light_card = self.kind == "audio" and theme.IS_LIGHT
        if light_card:
            p.setPen(QPen(QColor(0, 0, 0, 28), 1))
            p.setBrush(QColor(255, 255, 255, 252))
        else:
            p.setPen(QPen(QColor(255, 255, 255, 34), 1))
            p.setBrush(QColor(13, 19, 30, 246))
        p.drawPath(rounded_path(r, 12))
        if self.kind == "video":
            tr = QRectF(10, 10, w - 20, 100)
            tpath = rounded_path(tr, 8)
            if self.pixmap.isNull():
                g = QLinearGradient(tr.topLeft(), tr.bottomRight())
                g.setColorAt(0, QColor("#1B2538"))
                g.setColorAt(1, QColor("#101827"))
                p.fillPath(tpath, g)
                icons.paint_icon(p, "film", theme.MUTED, tr.center().x() - 16, tr.center().y() - 18, 32, 1.5)
                p.setFont(font(11, 400))
                p.setPen(QColor(theme.MUTED))
                p.drawText(QRectF(tr.left(), tr.bottom() - 22, tr.width(), 16), int(Qt.AlignmentFlag.AlignCenter),
                           "正在生成画面预览…")
            else:
                p.save()
                p.setClipPath(tpath)
                # 背景填充（原比例完整显示，不裁剪内容）
                bg = self.pixmap.scaled(int(tr.width()), int(tr.height()), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                        Qt.TransformationMode.SmoothTransformation)
                p.setOpacity(0.45)
                p.drawPixmap(tr.toRect(), bg, QRect((bg.width() - int(tr.width())) // 2, (bg.height() - int(tr.height())) // 2,
                                                    int(tr.width()), int(tr.height())))
                p.setOpacity(1.0)
                p.fillRect(tr, QColor(5, 8, 13, 150))
                fg = self.pixmap.scaled(int(tr.width()) - 2, int(tr.height()) - 2, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
                fx = tr.center().x() - fg.width() / 2.0
                fy = tr.center().y() - fg.height() / 2.0
                p.drawPixmap(QRectF(fx, fy, fg.width(), fg.height()), fg, QRectF(fg.rect()))
                p.restore()
            p.setFont(font(12, 600))
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(12, 116, w - 24, 24), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       f"{format_time(self.time)} / {format_time(self.duration)}")
            if self.quality:
                p.setFont(font(10, 600))
                p.setPen(QColor(theme.ACCENT))
                p.drawText(QRectF(12, 116, w - 24, 24), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                           self.quality)
        else:
            p.setFont(font(15, 700))
            p.setPen(QColor(theme.TEXT) if light_card else QColor("#FFFFFF"))
            if self.lyric:
                p.drawText(QRectF(16, 9, w - 32, 24), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           f"{format_time(self.time)} / {format_time(self.duration)}")
                p.setFont(font(12, 500))
                p.setPen(QColor(theme.ACCENT))
                fm = QFontMetrics(font(12, 500))
                p.drawText(QRectF(16, 38, w - 32, 22), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           fm.elidedText(self.lyric, Qt.TextElideMode.ElideRight, w - 32))
            else:
                p.drawText(QRectF(16, 0, w - 32, h), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           f"{format_time(self.time)} / {format_time(self.duration)}")
        p.end()


# ---------------------------------------------------------------------------
# 顶部栏 / 左侧截图按钮
# ---------------------------------------------------------------------------
class PlayerTopBar(QWidget):
    """视频画面顶部的片名与规格信息；返回主页按钮已移至主窗口顶栏。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._title = ""
        self._badge = ""
        self._light = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

    def set_media(self, title: str, badge: str = "") -> None:
        self._title = title or ""
        self._badge = badge or ""
        self.update()

    def set_light(self, light: bool) -> None:
        """True：浅色文字；False：视频画面上的白色文字与暗色渐变顶栏。"""
        self._light = bool(light)
        self.update()

    def paintEvent(self, _e):
        if not self._title and not self._badge:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        if not self._light:
            g = QLinearGradient(0, 0, 0, h)
            g.setColorAt(0.0, QColor(3, 6, 11, 200))
            g.setColorAt(0.6, QColor(3, 6, 11, 105))
            g.setColorAt(1.0, QColor(3, 6, 11, 0))
            p.fillRect(self.rect(), g)
        x = 20.0
        title_font = font(14, 600)
        p.setFont(title_font)
        fm = QFontMetrics(title_font)
        badge_w = 0.0
        if self._badge:
            bf = font(10, 600)
            bfm = QFontMetrics(bf)
            badge_w = bfm.horizontalAdvance(self._badge) + 18.0
        max_title_w = max(60.0, w - x - badge_w - 34.0)
        elided = fm.elidedText(self._title, Qt.TextElideMode.ElideRight, int(max_title_w))
        p.setPen(QColor(theme.TEXT) if self._light else QColor(255, 255, 255, 236))
        p.drawText(QRectF(x, 0, max_title_w, h), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), elided)
        if self._badge:
            bx = x + fm.horizontalAdvance(elided) + 12.0
            bf = font(10, 600)
            bfm = QFontMetrics(bf)
            pill = QRectF(bx, h / 2 - 11, badge_w, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qcolor(theme.ACCENT, 0.16))
            p.drawRoundedRect(pill, 11, 11)
            p.setPen(QPen(theme.qcolor(theme.ACCENT, 0.38), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(pill, 11, 11)
            p.setFont(bf)
            p.setPen(QColor(theme.ACCENT))
            p.drawText(pill, int(Qt.AlignmentFlag.AlignCenter), self._badge)
        p.end()


class ScreenshotSideButton(QWidget):
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._hover = False
        self._down = False
        self.setFixedSize(66, 76)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip("截取当前画面 (S)\n默认保存到「图片\\Zero Player」")

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self._down = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._down = True
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            was = self._down
            self._down = False
            self.update()
            if was and self.rect().contains(e.position().toPoint()):
                self.clicked.emit()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = rounded_path(r, 16)
        p.fillPath(path, QColor(12, 18, 30, 205 if self._hover else 168))
        p.setPen(QPen(QColor(theme.ACCENT if self._hover else theme.rgba(theme.WHITE, 0.16)), 1.1))
        p.drawPath(path)
        if self._hover:
            # 顶部细光条
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(QRectF(self.width() / 2 - 10, 4, 20, 2), 1, 1)
        icons.paint_icon(p, "camera_play", theme.ACCENT if self._hover else "#EAF4FF",
                         self.width() / 2 - 14, 10, 28, 1.7)
        p.setFont(font(10, 600))
        p.setPen(QColor("#FFFFFF" if self._hover else "#E5EDF8"))
        p.drawText(QRectF(0, 41, self.width(), 16), int(Qt.AlignmentFlag.AlignCenter), "截取画面")
        p.setFont(font(8, 500))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(0, 56, self.width(), 13), int(Qt.AlignmentFlag.AlignCenter), "zero player")
        p.end()


# ---------------------------------------------------------------------------
# 底部控制栏
# ---------------------------------------------------------------------------
class ControlBar(QWidget):
    subtitleClicked = Signal()
    rewindClicked = Signal()
    forwardClicked = Signal()
    prevClicked = Signal()
    playPauseClicked = Signal()
    nextClicked = Signal()
    adjustClicked = Signal()
    speedClicked = Signal()
    modeClicked = Signal()
    playlistClicked = Signal()
    settingsClicked = Signal()
    volumeClicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._audio_light = False
        self._mode = "video"
        self._muted = False
        self._volume = 100
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._build()
        self.setFixedHeight(132)
        self.apply_mode("video")

    def apply_mode(self, kind: str) -> None:
        """按播放模式切换控制栏外观：视频为深色渐变+白色按钮；浅色音频页为透明底+深色按钮。"""
        kind = "audio" if kind == "audio" else "video"
        self._mode = kind
        audio = kind == "audio"
        audio_light = audio and theme.IS_LIGHT
        self._audio_light = audio_light
        self.subtitle_btn.setVisible(not audio)
        self.adjust_btn.setText("音频" if audio else "画面")
        self.adjust_btn.setToolTip(
            "音频设置：输出设备、音轨、单声道合并、音量均衡、五段均衡器" if audio
            else "音画设置：音频、画面与字幕"
        )
        self.playlist_btn.setToolTip("当前文件夹内的音视频选集" if audio else "播放列表")
        icon_btns = (self.volume_btn, self.rewind_btn, self.prev_btn, self.next_btn, self.mode_btn, self.forward_btn)
        if audio_light:
            self.time_cur.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
            self.time_total.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
            for b in icon_btns:
                b.set_colors(theme.TEXT_2, theme.TEXT, theme.HOVER)
            self.play_btn.set_accent_primary(True)
            for b in (self.adjust_btn, self.speed_btn, self.playlist_btn):
                b.set_kind("surface")
            self.settings_btn.set_colors(theme.TEXT_2, theme.TEXT, theme.HOVER)
            self.timeline.set_light_surface(True)
        else:
            self.time_cur.setStyleSheet("color: rgba(255,255,255,0.95); background: transparent;")
            self.time_total.setStyleSheet("color: rgba(255,255,255,0.68); background: transparent;")
            for b in icon_btns:
                b.set_colors(theme.CHROME_TEXT, theme.CHROME_TEXT, theme.CHROME_HOVER)
            self.play_btn.set_accent_primary(False)
            for b in (self.adjust_btn, self.speed_btn, self.playlist_btn):
                b.set_kind("glass")
            self.settings_btn.set_colors(theme.CHROME_TEXT, theme.CHROME_TEXT, theme.CHROME_HOVER)
            self.timeline.set_light_surface(False)
        self._refresh_volume_icon()
        self.update()

    def _build(self) -> None:
        self.timeline_row = QWidget(self)
        row = QHBoxLayout(self.timeline_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.time_cur = QLabel("00:00")
        self.time_total = QLabel("00:00")
        for lbl, col in ((self.time_cur, "rgba(255,255,255,0.95)"), (self.time_total, "rgba(255,255,255,0.68)")):
            lbl.setFont(font(12, 600 if lbl is self.time_cur else 500))
            lbl.setStyleSheet(f"color: {col}; background: transparent;")
            lbl.setFixedWidth(54)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_cur.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.time_total.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.timeline = TimelineWidget(self.timeline_row)
        row.addWidget(self.time_cur)
        row.addWidget(self.timeline, 1)
        row.addWidget(self.time_total)

        self.subtitle_btn = SubtitleButton(self)
        self.subtitle_btn.setFixedSize(48, 34)
        self.subtitle_btn.clicked.connect(self.subtitleClicked.emit)

        self.volume_btn = self._icon_btn("volume", 42, 22, "音量：点击静音；静音后拖动滑块调节音量，再点取消静音")
        self.rewind_btn = self._icon_btn("rotate_ccw", 42, 21, "快退 15 秒 (←)", badge="15")
        self.prev_btn = self._icon_btn("prev", 42, 22, "上一集 (P)")
        self.play_btn = IconButton("play", 54, 25, color="#08111B", hover_color="#08111B", parent=self,
                                   accent=True, radius=27, tooltip="播放 / 暂停 (空格)", stroke_width=1.2)
        self.play_btn.setFixedSize(54, 54)
        self.next_btn = self._icon_btn("next", 42, 22, "下一集 (N)")
        self.mode_btn = self._icon_btn("mode_sequential", 42, 22, "播放模式：顺序播放（点击切换）")
        self.forward_btn = self._icon_btn("rotate_cw", 42, 21, "快进 30 秒 (→)", badge="30")
        self.volume_btn.clicked.connect(self.volumeClicked.emit)
        self.rewind_btn.clicked.connect(self.rewindClicked.emit)
        self.prev_btn.clicked.connect(self.prevClicked.emit)
        self.play_btn.clicked.connect(self.playPauseClicked.emit)
        self.next_btn.clicked.connect(self.nextClicked.emit)
        self.mode_btn.clicked.connect(self.modeClicked.emit)
        self.forward_btn.clicked.connect(self.forwardClicked.emit)
        # 左：音量、快退 15 秒；中：上一集、播放、下一集；右：播放模式、快进 30 秒
        self.center_buttons = [self.volume_btn, self.rewind_btn, self.prev_btn, self.play_btn,
                               self.next_btn, self.mode_btn, self.forward_btn]

        self.right_box = QWidget(self)
        self.right_box.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        rb = QHBoxLayout(self.right_box)
        rb.setContentsMargins(0, 0, 0, 0)
        rb.setSpacing(6)
        self.adjust_btn = PillButton("画面", kind="glass", height=34, min_width=62, parent=self.right_box,
                                     tooltip="音画设置：音频、画面与字幕", font_size=12, padding=10)
        self.speed_btn = PillButton("1.0×", kind="glass", height=34, min_width=58, parent=self.right_box,
                                    tooltip="播放速度 0.5× – 8.0× 无级调节", font_size=12, padding=8)
        self.playlist_btn = PillButton("选集", kind="glass", height=34, min_width=62, parent=self.right_box,
                                       tooltip="播放列表", font_size=12, padding=10)
        self.settings_btn = IconButton("gear", 36, 19, color=theme.CHROME_TEXT, hover_color=theme.CHROME_TEXT,
                                       hover_bg=theme.CHROME_HOVER, radius=10, tooltip="设置", parent=self.right_box)
        for b in (self.adjust_btn, self.speed_btn, self.playlist_btn, self.settings_btn):
            rb.addWidget(b)
        self.adjust_btn.clicked.connect(self.adjustClicked.emit)
        self.speed_btn.clicked.connect(self.speedClicked.emit)
        self.playlist_btn.clicked.connect(self.playlistClicked.emit)
        self.settings_btn.clicked.connect(self.settingsClicked.emit)

    def set_play_mode(self, mode: str) -> None:
        from ..playmode import PLAY_MODE_ICONS, normalize_play_mode, play_mode_label
        m = normalize_play_mode(mode)
        self.mode_btn.set_icon(PLAY_MODE_ICONS.get(m, "mode_sequential"))
        self.mode_btn.setToolTip("播放模式：" + play_mode_label(m) + "（点击切换）")

    def set_volume_state(self, volume: int, muted: bool) -> None:
        self._volume = max(0, min(100, int(round(float(volume)))))
        self._muted = bool(muted)
        self._refresh_volume_icon()

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        self._refresh_volume_icon()

    def _refresh_volume_icon(self) -> None:
        muted = self._muted or self._volume <= 0
        self.volume_btn.set_icon("volume_mute" if muted else "volume")
        if muted:
            tip = "已静音 · 点击取消静音"
        else:
            tip = f"音量 {self._volume}% · 点击静音"
        self.volume_btn.setToolTip(tip)

    def _icon_btn(self, icon: str, size: int, icon_size: int, tooltip: str, badge: str = "") -> IconButton:
        btn = IconButton(icon, size, icon_size, color=theme.CHROME_TEXT, hover_color=theme.CHROME_TEXT,
                         hover_bg=theme.CHROME_HOVER, radius=size // 2, tooltip=tooltip,
                         parent=self, badge=badge, stroke_width=1.7)
        btn.setFixedSize(size, size)
        return btn

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w, h = self.width(), self.height()
        self.timeline_row.setGeometry(18, 8, w - 36, 28)
        self.subtitle_btn.move(20, 68)
        # 居中按钮组：音量、快退15、上一集、播放、下一集、播放模式、快进30
        sizes = [42, 42, 42, 54, 42, 42, 42]
        spacing = 8
        total = sum(sizes) + spacing * (len(sizes) - 1)
        x = (w - total) / 2.0
        for btn, sz in zip(self.center_buttons, sizes):
            y = 56 if sz == 54 else 62
            btn.move(int(round(x)), y)
            x += sz + spacing
        self.right_box.adjustSize()
        rbw = self.right_box.sizeHint().width()
        self.right_box.setFixedSize(rbw, 40)
        self.right_box.move(w - 18 - rbw, 66)

    def set_playing(self, playing: bool) -> None:
        self.play_btn.set_icon("pause" if playing else "play")

    def set_speed(self, value: float) -> None:
        self.speed_btn.setText(format_speed(value))

    def set_times(self, cur: float, total: float) -> None:
        self.time_cur.setText(format_time(cur))
        self.time_total.setText(format_time(total))
        self.timeline.set_position(cur)
        self.timeline.set_duration(total)

    def paintEvent(self, _e):
        if self._audio_light:
            # 浅色音频页：不使用暗色渐变，时间轴与按钮直接浮在浅色同色系背景上
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0.0, QColor(3, 6, 11, 0))
        g.setColorAt(0.16, QColor(3, 6, 11, 90))
        g.setColorAt(0.42, QColor(3, 6, 11, 190))
        g.setColorAt(1.0, QColor(3, 6, 11, 238))
        p.fillRect(self.rect(), g)
        p.end()