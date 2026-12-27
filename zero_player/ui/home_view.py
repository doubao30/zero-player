"""主界面：最近打开音频 / 视频。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from ..library import Library
from ..lrc import format_time
from . import icons, theme
from .theme import font
from .widgets import FlowLayout, LinkButton, PillButton, draw_multiline_elided, rounded_path

AUDIO_CARD_W, AUDIO_CARD_H = 212, 286
VIDEO_CARD_W, VIDEO_CARD_H = 212, 208


def _cover_meta(rec: dict[str, Any]) -> str:
    parts: list[str] = []
    dur = rec.get("duration") or 0
    if dur:
        parts.append(format_time(dur))
    fmt = str(rec.get("format") or "").upper()
    if rec.get("kind") == "audio":
        if fmt:
            parts.append("FLAC" if fmt == "FLAC" else fmt)
    else:
        res = rec.get("resolution") or ""
        if res:
            parts.append(res)
        fps = rec.get("fps") or 0
        if fps >= 23:
            parts.append(f"{fps:.0f}fps" if abs(fps - round(fps)) < 0.05 else f"{fps:.2f}fps")
        if fmt:
            parts.append("MP4" if fmt == "MP4" else fmt)
    return "  ·  ".join(parts)


class MediaCard(QWidget):
    activated = Signal(str, object)
    contextRequested = Signal(str, object, object)

    def __init__(self, rec: dict[str, Any], kind: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.rec = rec
        self.kind = kind
        self.missing = not Path(rec.get("path", "")).is_file()
        self._hover = False
        self._cover = QPixmap()
        self._ambient = QPixmap()
        cover = rec.get("cover") or ""
        if cover and Path(cover).is_file():
            pm = QPixmap(cover)
            if not pm.isNull():
                self._cover = pm
                if kind == "video":
                    self._ambient = pm.scaled(120, 80, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                              Qt.TransformationMode.SmoothTransformation)
        self.setFixedSize(AUDIO_CARD_W, AUDIO_CARD_H) if kind == "audio" else self.setFixedSize(VIDEO_CARD_W, VIDEO_CARD_H)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor if not self.missing else Qt.CursorShape.ForbiddenCursor)
        self.setToolTip(rec.get("path", ""))

    def sizeHint(self) -> QSize:
        return QSize(AUDIO_CARD_W, AUDIO_CARD_H) if self.kind == "audio" else QSize(VIDEO_CARD_W, VIDEO_CARD_H)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.activated.emit(self.kind, self.rec)
        elif e.button() == Qt.MouseButton.RightButton:
            self.contextRequested.emit(self.kind, self.rec, self.mapToGlobal(e.position().toPoint()))

    def contextMenuEvent(self, e):
        self.contextRequested.emit(self.kind, self.rec, e.globalPos())

    # ------------------------------------------------------------------ paint
    def _draw_placeholder(self, p: QPainter, r: QRectF, color_a: str, color_b: str, icon: str, subtitle: str):
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, QColor(color_a))
        g.setColorAt(1.0, QColor(color_b))
        p.fillPath(rounded_path(r, 14), g)
        # 淡淡的同心圆纹理
        p.save()
        p.setClipPath(rounded_path(r, 14))
        ring = theme.qcolor(theme.PLACEHOLDER_ICON, 0.16)
        p.setPen(QPen(ring, 1))
        for i, rad in enumerate((r.width() * 0.28, r.width() * 0.44, r.width() * 0.62)):
            p.drawEllipse(r.center(), rad, rad)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor(theme.PLACEHOLDER_ICON, 0.12))
        p.drawEllipse(r.center(), r.width() * 0.17, r.width() * 0.17)
        p.restore()
        icon_sz = 44 if self.kind == "audio" else 38
        icons.paint_icon(p, icon, theme.PLACEHOLDER_ICON, r.center().x() - icon_sz / 2,
                         r.center().y() - icon_sz / 2 - 6, icon_sz, 1.6, opacity=1.0)
        p.setFont(font(9, 700))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(r.left(), r.bottom() - 30, r.width(), 16),
                   int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), subtitle)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        W, H = self.width(), self.height()
        if self._hover:
            bg = QRectF(0, 0, W, H)
            p.fillPath(rounded_path(bg, 18), theme.qcolor(theme.ACCENT, 0.055 if theme.IS_LIGHT else 0.10))
            p.setPen(QPen(theme.qcolor(theme.ACCENT, 0.55), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(rounded_path(bg.adjusted(0.5, 0.5, -0.5, -0.5), 18))

        if self.kind == "audio":
            img_rect = QRectF(0, 0, AUDIO_CARD_W, AUDIO_CARD_W)
            self._paint_audio_cover(p, img_rect)
            title_rect = QRectF(6, AUDIO_CARD_W + 12, W - 12, 40)
            meta_rect = QRectF(6, AUDIO_CARD_W + 55, W - 12, 18)
        else:
            img_rect = QRectF(0, 0, VIDEO_CARD_W, 126)
            self._paint_video_cover(p, img_rect)
            title_rect = QRectF(6, 136, W - 12, 40)
            meta_rect = QRectF(6, 180, W - 12, 18)

        # 标题
        draw_multiline_elided(p, title_rect, str(self.rec.get("title") or Path(self.rec.get("path", "")).stem),
                              font(14, 500), theme.TEXT if not self.missing else theme.SUBTLE, max_lines=2,
                              line_height=20)
        # 副信息
        meta = "文件不存在" if self.missing else _cover_meta(self.rec)
        p.setFont(font(11, 400))
        p.setPen(QColor(theme.DANGER if self.missing else theme.MUTED))
        fm = QFontMetrics(font(11))
        p.drawText(meta_rect, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   fm.elidedText(meta, Qt.TextElideMode.ElideRight, int(meta_rect.width())))

        # 悬停播放按钮
        if self._hover and not self.missing:
            cx, cy = img_rect.center().x(), img_rect.center().y()
            if self.kind == "audio":
                p.fillPath(rounded_path(img_rect, 14), QColor(5, 10, 18, 74))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 242))
            p.drawEllipse(QRectF(cx - 24, cy - 24, 48, 48))
            icons.paint_icon(p, "play", "#0A1420", cx - 10, cy - 11, 22, 0.0)
        p.end()

    def _paint_audio_cover(self, p: QPainter, r: QRectF) -> None:
        path = rounded_path(r, 14)
        if self._cover.isNull():
            self._draw_placeholder(p, r, theme.PLACEHOLDER_A, theme.PLACEHOLDER_B, "music", "ZERO AUDIO")
        else:
            p.save()
            p.setClipPath(path)
            scaled = self._cover.scaled(int(r.width()), int(r.height()), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                        Qt.TransformationMode.SmoothTransformation)
            sx = (scaled.width() - r.width()) / 2.0
            sy = (scaled.height() - r.height()) / 2.0
            p.drawPixmap(r.toRect(), scaled, QRect(int(sx), int(sy), int(r.width()), int(r.height())))
            p.restore()
        p.setPen(QPen(QColor(theme.BORDER), 1) if self._cover.isNull() else QPen(QColor(0, 0, 0, 22), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(rounded_path(r.adjusted(0.5, 0.5, -0.5, -0.5), 14))

    def _paint_video_cover(self, p: QPainter, r: QRectF) -> None:
        path = rounded_path(r, 14)
        if self._cover.isNull():
            self._draw_placeholder(p, r, theme.PLACEHOLDER_B, theme.PLACEHOLDER_A, "film", "ZERO VIDEO")
        else:
            p.save()
            p.setClipPath(path)
            # 环境底图（保持清晰封面原比例，背景只做低透明度延展）
            p.fillRect(r, QColor(theme.SURFACE_2))
            if not self._ambient.isNull():
                scaled_bg = self._ambient.scaled(int(r.width()), int(r.height()),
                                                 Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                 Qt.TransformationMode.SmoothTransformation)
                p.setOpacity(0.42)
                p.drawPixmap(r.toRect(), scaled_bg)
                p.setOpacity(1.0)
                p.fillRect(r, theme.qcolor(theme.SURFACE, 0.55))
            # 原始比例封面完整显示、不裁剪
            scaled = self._cover.scaled(int(r.width() - 8), int(r.height() - 8),
                                        Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
            x = r.center().x() - scaled.width() / 2.0
            y = r.center().y() - scaled.height() / 2.0
            p.drawPixmap(QRectF(x, y, scaled.width(), scaled.height()), scaled, QRectF(scaled.rect()))
            p.restore()
        p.setPen(QPen(QColor(theme.BORDER), 1) if self._cover.isNull() else QPen(QColor(0, 0, 0, 22), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(rounded_path(r.adjusted(0.5, 0.5, -0.5, -0.5), 14))


class EmptyCard(QWidget):
    activated = Signal()

    def __init__(self, kind: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.kind = kind
        self._hover = False
        if kind == "audio":
            self.setFixedSize(AUDIO_CARD_W, AUDIO_CARD_H)
        else:
            self.setFixedSize(VIDEO_CARD_W, VIDEO_CARD_H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()

    def sizeHint(self) -> QSize:
        return self.size()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        path = rounded_path(r, 16)
        p.fillPath(path, theme.qcolor(theme.SURFACE_2 if self._hover else theme.SURFACE, 150))
        pen = QPen(QColor(theme.ACCENT if self._hover else theme.BORDER_2), 1.4 if self._hover else 1.1,
                   Qt.PenStyle.DashLine)
        pen.setDashPattern([4, 4])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        cx = self.width() / 2
        cy = self.height() / 2 - 20
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor(theme.ACCENT if self._hover else theme.MUTED, 0.13))
        p.drawEllipse(QRectF(cx - 28, cy - 28, 56, 56))
        icons.paint_icon(p, "plus", theme.ACCENT if self._hover else theme.MUTED, cx - 11, cy - 11, 22, 2.0)
        p.setFont(font(14, 500))
        p.setPen(QColor(theme.TEXT if self._hover else theme.TEXT_2))
        what = "音频" if self.kind == "audio" else "视频"
        p.drawText(QRectF(0, cy + 38, self.width(), 24), int(Qt.AlignmentFlag.AlignCenter),
                   f"打开{what}")
        p.setFont(font(11, 400))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(0, cy + 64, self.width(), 20), int(Qt.AlignmentFlag.AlignCenter),
                   "点击选择，或直接拖入文件")
        p.end()


class DropHint(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(74)
        self.setAcceptDrops(False)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        path = rounded_path(r, 14)
        p.fillPath(path, theme.qcolor(theme.SURFACE, 0.65))
        pen = QPen(QColor(theme.BORDER_2), 1.2, Qt.PenStyle.DashLine)
        pen.setDashPattern([5, 4])
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor(theme.ACCENT, 0.12))
        p.drawEllipse(QRectF(22, 20, 34, 34))
        icons.paint_icon(p, "upload_cloud", theme.ACCENT, 30, 28, 18, 1.8)
        p.setPen(QColor(theme.TEXT_2))
        p.setFont(font(13, 500))
        p.drawText(QRectF(70, 13, self.width() - 100, 24), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   "把音频或视频拖到这里，立即开始播放")
        p.setPen(QColor(theme.MUTED))
        p.setFont(font(11, 400))
        p.drawText(QRectF(70, 37, self.width() - 100, 20), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   "MPV 内核 · 全格式 / 4K 120 帧 / HDR / 杜比视界 · 本地原画解码")
        p.end()


class HomeContent(QWidget):
    """带环境光晕的滚动内容底板。"""

    def paintEvent(self, _e):
        # 简约浅色：不再绘制装饰光晕，保持干净的文件列表底色
        return


class HomeView(QWidget):
    openAudioRequested = Signal()
    openVideoRequested = Signal()
    playRecordRequested = Signal(str, object)
    clearRequested = Signal(str)
    removeRecordRequested = Signal(str, object)
    cardContextRequested = Signal(str, object, object)

    def __init__(self, library: Library, parent: QWidget | None = None):
        super().__init__(parent)
        self.library = library
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.scroll.viewport().setStyleSheet("background: transparent;")
        self.scroll.setWidget(HomeContent())
        self.content = self.scroll.widget()
        self.content.setStyleSheet("background: transparent;")
        self.cl = QVBoxLayout(self.content)
        self.cl.setContentsMargins(38, 24, 38, 34)
        self.cl.setSpacing(0)

        # 标题行
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(14)
        tcol = QVBoxLayout()
        tcol.setSpacing(3)
        title = QLabel("媒体库")
        title.setFont(font(28, 700))
        title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        tcol.addWidget(title)
        sub = QLabel("继续上次的精彩，或把新的音视频文件拖进窗口。")
        sub.setFont(font(13, 400))
        sub.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        tcol.addWidget(sub)
        head.addLayout(tcol)
        head.addStretch(1)
        self.badge_audio = self._stat_badge("music", "0 首音频")
        self.badge_video = self._stat_badge("film", "0 个视频")
        head.addWidget(self.badge_audio, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(self.badge_video, 0, Qt.AlignmentFlag.AlignVCenter)
        self.cl.addLayout(head)
        self.cl.addSpacing(24)

        # 音频板块
        self.audio_header = self._section_header("最近打开音频：", "music", "打开音频", "audio")
        self.cl.addLayout(self.audio_header["layout"])
        self.cl.addSpacing(14)
        self.audio_flow_wrap = QWidget()
        self.audio_flow_wrap.setStyleSheet("background: transparent;")
        self.audio_flow = FlowLayout(self.audio_flow_wrap, 0, 18, 20)
        self.cl.addWidget(self.audio_flow_wrap)
        self.cl.addSpacing(26)

        # 视频板块
        self.video_header = self._section_header("最近打开视频：", "film", "打开视频", "video")
        self.cl.addLayout(self.video_header["layout"])
        self.cl.addSpacing(14)
        self.video_flow_wrap = QWidget()
        self.video_flow_wrap.setStyleSheet("background: transparent;")
        self.video_flow = FlowLayout(self.video_flow_wrap, 0, 18, 20)
        self.cl.addWidget(self.video_flow_wrap)
        self.cl.addSpacing(24)
        self.drop_hint = DropHint()
        self.cl.addWidget(self.drop_hint)
        self.cl.addStretch(1)

        root.addWidget(self.scroll)

    def _stat_badge(self, icon: str, text: str) -> QLabel:
        lbl = QLabel(f"  {text}")
        lbl.setFont(font(12, 500))
        lbl.setStyleSheet(
            f"color: {theme.TEXT_2}; background: {theme.rgba(theme.SURFACE_2, 0.86)}; "
            f"border: 1px solid {theme.BORDER}; border-radius: 15px; padding: 6px 13px 6px 10px;"
        )
        lbl.setFixedHeight(30)
        return lbl

    def _section_header(self, title: str, icon: str, action_text: str, kind: str) -> dict[str, Any]:
        lay = QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        dot = QLabel()
        dot.setFixedSize(6, 20)
        dot.setStyleSheet(f"background: {theme.ACCENT}; border-radius: 3px;")
        lay.addWidget(dot)
        lbl = QLabel(title)
        lbl.setFont(font(19, 700))
        lbl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        lay.addWidget(lbl)
        count = QLabel("0")
        count.setFont(font(11, 600))
        count.setStyleSheet(
            f"color: {theme.MUTED}; background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER}; border-radius: 9px; padding: 2px 8px;"
        )
        lay.addWidget(count)
        lay.addStretch(1)
        open_btn = LinkButton(f"＋ {action_text}", color=theme.ACCENT, font_size=12)
        open_btn.clicked.connect(self.openAudioRequested.emit if kind == "audio" else self.openVideoRequested.emit)
        clear_btn = LinkButton("清空记录", color=theme.MUTED, font_size=12)
        clear_btn.clicked.connect(lambda _=False, k=kind: self.clearRequested.emit(k))
        lay.addWidget(open_btn)
        lay.addWidget(clear_btn)
        return {"layout": lay, "title": lbl, "count": count, "open": open_btn, "clear": clear_btn}

    # ------------------------------------------------------------------ refresh
    def refresh(self, generate_missing_covers: bool = True) -> None:
        for kind in ("audio", "video"):
            flow: FlowLayout = self.audio_flow if kind == "audio" else self.video_flow
            while flow.count():
                item = flow.takeAt(0)
                w = item.widget() if item else None
                if w is not None:
                    w.setParent(None)
                    w.deleteLater()
            records = self.library.recent_audio if kind == "audio" else self.library.recent_video
            if not records:
                card = EmptyCard(kind)
                card.activated.connect(self.openAudioRequested.emit if kind == "audio" else self.openVideoRequested.emit)
                flow.addWidget(card)
            else:
                for rec in records[:15]:
                    if generate_missing_covers and Path(rec.get("path", "")).is_file():
                        try:
                            if kind == "audio" and (not rec.get("cover") or not Path(rec["cover"]).is_file()):
                                self.library.ensure_audio_cover(rec)
                            elif kind == "video" and (not rec.get("cover") or not Path(rec["cover"]).is_file()):
                                self.library.ensure_video_cover(rec)
                        except Exception:
                            pass
                    card = MediaCard(rec, kind)
                    card.activated.connect(self.playRecordRequested.emit)
                    card.contextRequested.connect(self.cardContextRequested.emit)
                    flow.addWidget(card)
            header = self.audio_header if kind == "audio" else self.video_header
            header["count"].setText(str(len(records)))
            header["clear"].setVisible(bool(records))
            wrap = self.audio_flow_wrap if kind == "audio" else self.video_flow_wrap
            wrap.updateGeometry()
        self.badge_audio.setText(f"   {len(self.library.recent_audio)} 首音频")
        self.badge_video.setText(f"   {len(self.library.recent_video)} 个视频")
        self.content.adjustSize()