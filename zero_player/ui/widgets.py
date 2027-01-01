"""通用界面组件：按钮、卡片、开关、瀑布流布局、Toast 等。"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QEvent, QPoint, QPointF, QPropertyAnimation,
                            QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QTextLayout, QTextOption)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QDialog, QFrame, QGraphicsDropShadowEffect,
                               QHBoxLayout, QLabel, QLayout, QLayoutItem, QSizePolicy, QVBoxLayout, QWidget)

from . import icons, theme
from .theme import font


# =============================================================================
# 绘图辅助
# =============================================================================
def rounded_path(rect: QRectF, radius: float) -> QPainterPath:
    p = QPainterPath()
    p.addRoundedRect(rect, radius, radius)
    return p


def gradient_brush(rect: QRectF, c1: str = theme.ACCENT, c2: str = theme.ACCENT_2, diagonal: bool = True):
    g = QLinearGradient(rect.topLeft(), rect.bottomRight() if diagonal else rect.topRight())
    g.setColorAt(0.0, QColor(c1))
    g.setColorAt(1.0, QColor(c2))
    return g


def draw_multiline_elided(painter: QPainter, rect: QRectF, text: str, f: QFont, color: QColor | str,
                          max_lines: int = 2, align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft,
                          line_height: float | None = None) -> int:
    """自动换行 + 末尾省略，返回实际绘制行数。"""
    painter.save()
    painter.setFont(f)
    painter.setPen(QColor(color))
    fm = QFontMetrics(f)
    lh = line_height or (fm.height() + 2)
    text = (text or "").replace("\n", " ")
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    opt.setAlignment(align)
    layout = QTextLayout(text, f)
    layout.setTextOption(opt)
    layout.beginLayout()
    lines = []
    width = max(10.0, rect.width())
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        lines.append(line)
        if len(lines) > max_lines:
            break
    layout.endLayout()
    total = min(len(lines), max_lines)
    if total == 0:
        painter.restore()
        return 0
    # 重新逐行绘制，最后一行做省略
    start = 0
    for i in range(total):
        ln = lines[i]
        raw = text[ln.textStart(): ln.textStart() + ln.textLength()]
        if i == total - 1 and (len(lines) > max_lines or ln.textStart() + ln.textLength() < len(text)):
            raw = fm.elidedText(raw.rstrip() + "…", Qt.TextElideMode.ElideRight, int(width))
        else:
            raw = raw.rstrip()
        y = rect.top() + i * lh
        cell = QRectF(rect.left(), y, rect.width(), lh)
        painter.drawText(cell, int(Qt.AlignmentFlag.AlignVCenter | align), raw)
    painter.restore()
    return total


def text_width(f: QFont, text: str) -> float:
    return QFontMetrics(f).horizontalAdvance(text)


# =============================================================================
# 图标按钮
# =============================================================================
class IconButton(QWidget):
    clicked = Signal()
    toggled = Signal(bool)

    def __init__(self, icon: str = "play", size: int = 38, icon_size: int = 20,
                 color: str = theme.TEXT_2, hover_color: str = theme.TEXT,
                 hover_bg: str | None = None, radius: int = 10, tooltip: str = "",
                 parent: QWidget | None = None, accent: bool = False, dark_icon: bool = False,
                 checkable: bool = False, checked: bool = False, badge: str = "",
                 circle: bool = False, stroke_width: float = 1.8):
        super().__init__(parent)
        self._icon = icon
        self._size = size
        self._icon_size = icon_size
        self._color = color
        self._hover_color = hover_color
        self._hover_bg = hover_bg or theme.HOVER
        self._radius = radius
        self._accent = accent
        self._accent_primary = False
        self._dark_icon = dark_icon
        self._checkable = checkable
        self._checked = bool(checked)
        self._badge = badge
        self._circle = circle
        self._stroke = stroke_width
        self._hover = False
        self._down = False
        self._enabled = True
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        if tooltip:
            self.setToolTip(tooltip)

    # state
    def set_icon(self, icon: str) -> None:
        if icon != self._icon:
            self._icon = icon
            self.update()

    def set_badge(self, badge: str) -> None:
        self._badge = badge
        self.update()

    def set_checked(self, checked: bool, emit: bool = False) -> None:
        checked = bool(checked)
        if self._checked != checked:
            self._checked = checked
            self.update()
            if emit:
                self.toggled.emit(checked)

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def set_icon_color(self, color: str) -> None:
        self._color = color
        self.update()

    def set_colors(self, color: str, hover_color: str | None = None, hover_bg: str | None = None) -> None:
        self._color = color
        if hover_color is not None:
            self._hover_color = hover_color
        if hover_bg is not None:
            self._hover_bg = hover_bg
        self.update()

    def set_accent_primary(self, primary: bool) -> None:
        """主按钮样式：True 为强调色实心圆（浅色音频页），False 为视频上的白色圆形按钮。"""
        self._accent_primary = bool(primary)
        self.update()

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        self._enabled = bool(enabled)
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)
        super().setEnabled(enabled)
        self.update()

    # events
    def enterEvent(self, e) -> None:
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self._hover = False
        self._down = False
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._down = True
            self.update()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            was = self._down
            self._down = False
            self.update()
            if was and self.rect().contains(e.position().toPoint()):
                if self._checkable:
                    self._checked = not self._checked
                    self.toggled.emit(self._checked)
                self.clicked.emit()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        enabled = self.isEnabled()
        if not enabled:
            p.setOpacity(0.35)
        bg_path = rounded_path(r, r.height() / 2 if self._circle else self._radius)
        if self._accent:
            if self._accent_primary:
                col = QColor(theme.ACCENT_DIM if self._down else (theme.ACCENT_2 if self._hover else theme.ACCENT))
                icon_color = theme.ON_ACCENT
            else:
                # 视频画面上的白色圆形主按钮（播放/暂停）
                col = QColor("#E3E8F0") if self._down else QColor("#FFFFFF")
                icon_color = "#111418"
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawPath(bg_path)
        else:
            if self._checkable and self._checked:
                p.fillPath(bg_path, theme.qcolor(theme.ACCENT, 0.14))
            elif self._hover or self._down:
                p.fillPath(bg_path, theme.qcolor(theme.HOVER_STRONG if self._down else self._hover_bg))
            icon_color = self._hover_color if (self._hover or self._down or (self._checkable and self._checked)) else self._color
            if self._dark_icon:
                icon_color = "#0B1220"
        sz = self._icon_size
        x = (self.width() - sz) / 2.0
        y = (self.height() - sz) / 2.0
        if self._badge:
            icons.paint_icon(p, self._icon, icon_color, x - 1.0, y - 2.0, sz, self._stroke)
            f = font(8, 700)
            p.setFont(f)
            p.setPen(QColor(icon_color))
            p.drawText(QRectF(self.width() / 2 + 0.0, self.height() - 13, 14, 11),
                       int(Qt.AlignmentFlag.AlignCenter), self._badge)
        else:
            icons.paint_icon(p, self._icon, icon_color, x, y, sz, self._stroke)
        p.end()


class SubtitleButton(QWidget):
    """控制栏最左侧的中文字幕按钮。"""
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None, size: QSize = QSize(46, 36)):
        super().__init__(parent)
        self._hover = False
        self._down = False
        self._active = False
        self.setFixedSize(size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip("字幕")

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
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
        r = QRectF(1.5, 2.5, self.width() - 3, self.height() - 5)
        path = rounded_path(r, 7)
        if self._hover or self._down:
            p.fillPath(path, theme.qcolor(theme.WHITE, 0.14 if self._down else 0.09))
        pen = QPen(QColor(theme.ACCENT if (self._hover or self._active) else theme.WHITE))
        pen.setWidthF(1.6)
        p.setPen(pen)
        p.drawPath(path)
        f = font(13, 700)
        p.setFont(f)
        p.setPen(QColor(theme.ACCENT if self._active else theme.WHITE))
        p.drawText(r.translated(0, -0.5), int(Qt.AlignmentFlag.AlignCenter), "字幕")
        if self._active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawEllipse(QPointF(self.width() - 7, 7), 2.2, 2.2)
        p.end()


# =============================================================================
# 文字按钮
# =============================================================================
class PillButton(QWidget):
    clicked = Signal()

    def __init__(self, text: str = "", icon: str = "", kind: str = "primary", height: int = 38,
                 min_width: int = 0, parent: QWidget | None = None, tooltip: str = "",
                 icon_size: int = 16, padding: int = 16, font_size: int = 13):
        super().__init__(parent)
        self._text = text
        self._icon = icon
        self._kind = kind
        self._height = height
        self._min_width = min_width
        self._icon_size = icon_size
        self._padding = padding
        self._font_size = font_size
        self._hover = False
        self._down = False
        self._icon_only = False
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFont(font(font_size, 500))
        if tooltip:
            self.setToolTip(tooltip)
        self._sync_width()

    def _f(self) -> QFont:
        return font(self._font_size, 600)

    def _sync_width(self) -> None:
        fm = QFontMetrics(self._f())
        w = 0
        if self._text:
            w += fm.horizontalAdvance(self._text)
        if self._icon:
            w += self._icon_size + (7 if self._text else 0)
        w += self._padding * 2
        self.setFixedWidth(max(self._min_width, int(w)))
        self.updateGeometry()

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = text
        self._sync_width()
        self.update()

    def text(self) -> str:
        return self._text

    def set_icon(self, icon: str) -> None:
        self._icon = icon
        self._sync_width()
        self.update()

    def set_kind(self, kind: str) -> None:
        self._kind = kind
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self._down = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._down = True
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            was = self._down
            self._down = False
            self.update()
            if was and self.rect().contains(e.position().toPoint()):
                self.clicked.emit()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            p.setOpacity(0.4)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = rounded_path(r, r.height() / 2 if self._kind in ("primary", "ghost") else 9)
        if self._kind == "primary":
            col = theme.ACCENT_DIM if self._down else (theme.ACCENT_2 if self._hover else theme.ACCENT)
            p.fillPath(path, QColor(col))
            fg = QColor(theme.ON_ACCENT)
        elif self._kind == "surface":
            p.fillPath(path, QColor(theme.SURFACE_2 if self._hover else theme.SURFACE_SOFT))
            p.setPen(QPen(QColor(theme.ACCENT if self._hover else theme.BORDER_2), 1))
            p.drawPath(path)
            fg = QColor(theme.TEXT if self._hover else theme.TEXT_2)
        elif self._kind == "danger":
            p.fillPath(path, theme.qcolor(theme.DANGER, 0.16 if self._hover else 0.09))
            fg = QColor(theme.DANGER)
        elif self._kind == "text":
            if self._hover:
                p.fillPath(path, QColor(theme.HOVER))
            fg = QColor(theme.ACCENT if self._hover else theme.TEXT_2)
        elif self._kind == "glass":
            # 仅用于视频画面上的半透明胶囊按钮：白色文字 + 半透明背景
            p.fillPath(path, theme.qcolor("#FFFFFF", 0.20 if self._hover else 0.12))
            p.setPen(QPen(theme.qcolor("#FFFFFF", 0.26 if self._hover else 0.20), 1))
            p.drawPath(path)
            fg = QColor("#FFFFFF")
        else:  # ghost：普通面板上的页签按钮
            if self._hover:
                p.fillPath(path, QColor(theme.HOVER))
            p.setPen(Qt.PenStyle.NoPen)
            fg = QColor(theme.TEXT if self._hover else theme.TEXT_2)
        f = self._f()
        p.setFont(f)
        p.setPen(fg)
        fm = QFontMetrics(f)
        tw = fm.horizontalAdvance(self._text) if self._text else 0
        icon_w = self._icon_size if self._icon else 0
        gap = 7 if (self._icon and self._text) else 0
        total = icon_w + gap + tw
        x = (self.width() - total) / 2.0
        if self._icon:
            icons.paint_icon(p, self._icon, fg.name(), x, (self.height() - self._icon_size) / 2.0,
                             self._icon_size, 1.9)
            x += icon_w + gap
        if self._text:
            p.drawText(QRectF(x, 0, tw + 4, self.height()), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                       self._text)
        p.end()


class LinkButton(QLabel):
    clicked = Signal()

    def __init__(self, text: str, color: str | None = None, parent: QWidget | None = None, font_size: int = 12):
        super().__init__(text, parent)
        self.setFont(font(font_size, 500))
        self.setStyleSheet(f"color: {color or theme.MUTED}; background: transparent; padding: 4px 6px;")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._base = QColor(color or theme.MUTED)

    def enterEvent(self, e):
        self.setStyleSheet(f"color: {theme.ACCENT}; background: transparent; padding: 4px 6px;")

    def leaveEvent(self, e):
        self.setStyleSheet(f"color: {self._base.name()}; background: transparent; padding: 4px 6px;")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()


# =============================================================================
# 开关
# =============================================================================
class ToggleSwitch(QAbstractButton):
    def __init__(self, parent: QWidget | None = None, checked: bool = False):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._animate)
        self._hover = False

    def _on_anim(self, v):
        self._pos = float(v)
        self.update()

    def _animate(self, checked: bool):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def set_silent(self, checked: bool) -> None:
        self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(False)
        self._pos = 1.0 if checked else 0.0
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 2, self.width() - 2, self.height() - 4)
        path = rounded_path(r, r.height() / 2)
        off = QColor(theme.SWITCH_OFF if not self._hover else theme.SWITCH_OFF_HOVER)
        on = QColor(theme.ACCENT)
        col = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
        )
        p.fillPath(path, col)
        d = r.height() - 4
        kx = r.left() + 2 + (r.width() - d - 4) * self._pos
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(kx, r.top() + 2, d, d))
        p.end()


# =============================================================================
# 流式布局
# =============================================================================
class FlowLayout(QLayout):
    def __init__(self, parent: QWidget | None = None, margin: int = 0, h_spacing: int = 20, v_spacing: int = 22):
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h = h_spacing
        self._v = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def horizontalSpacing(self) -> int:  # noqa: N802
        return self._h

    def verticalSpacing(self) -> int:  # noqa: N802
        return self._v

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        m = self.contentsMargins()
        effective = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = effective.x()
        y = effective.y()
        line_height = 0
        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            sz = item.sizeHint()
            next_x = x + sz.width() + self._h
            if next_x - self._h > effective.right() + 1 and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v
                next_x = x + sz.width() + self._h
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), sz))
            x = next_x
            line_height = max(line_height, sz.height())
        return y + line_height - rect.y() + m.bottom()


# =============================================================================
# Toast 浮层提示
# =============================================================================
class Toast(QWidget):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setVisible(False)
        self._text = ""
        self._kind = "info"
        self._dim = 1040.0
        self._bottom = 30
        self._effect = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self._anim = None

    def set_dimensions(self, dim: int) -> None:
        self._dim = float(dim)
        self.update()

    def show_message(self, text: str, kind: str = "info", duration: int = 3200, bottom: int = 30) -> None:
        self._text = text
        self._kind = kind
        self._bottom = bottom
        fm = QFontMetrics(font(13, 500))
        max_w = max(260, int(self.parentWidget().width() - 100)) if self.parentWidget() else 700
        w = min(max_w, fm.horizontalAdvance(text) + 82)
        self.resize(w, 44)
        self._dim = w
        self.reposition()
        self.show()
        self.raise_()
        from PySide6.QtWidgets import QGraphicsOpacityEffect
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(160)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(duration)
        self.update()

    def reposition(self) -> None:
        parent = self.parentWidget()
        if not parent:
            return
        x = int((parent.width() - self.width()) / 2)
        y = int(parent.height() - self.height() - self._bottom)
        self.move(max(12, x), max(12, y))

    def _fade_out(self) -> None:
        if self._effect is None:
            self.hide()
            return
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(180)
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self.hide)
        self._anim.start()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.fillPath(rounded_path(r, r.height() / 2), QColor(theme.TOAST_BG))
        p.setPen(QPen(QColor(theme.TOAST_BORDER), 1))
        p.drawPath(rounded_path(r, r.height() / 2))
        icon = "check" if self._kind == "success" else ("info" if self._kind == "info" else "info")
        col = theme.ACCENT if self._kind == "success" else (theme.WARN if self._kind == "warn" else theme.BLUE)
        p.setBrush(theme.qcolor(col, 0.16))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(24, self.height() / 2), 12, 12)
        icons.paint_icon(p, icon, col, 16, self.height() / 2 - 8, 16, 2.1)
        p.setPen(QColor(theme.TEXT))
        p.setFont(font(13, 500))
        p.drawText(QRectF(44, 0, self.width() - 56, self.height()), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   self._text)
        p.end()


# =============================================================================
# 对话框基础
# =============================================================================
class ModalDialog(QDialog):
    """无边框圆角对话框，带阴影与居中逻辑。"""

    def __init__(self, parent: QWidget | None = None, width: int = 560, height: int = 420,
                 title: str = "", modal: bool = True, popup: bool = False, shadow: bool = True):
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog
        if popup:
            flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Popup
        super().__init__(parent, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        if modal and not popup:
            self.setModal(True)
        self._shadow_pad = 0
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.container = QFrame(self)
        self.container.setObjectName("dialogContainer")
        self.container.setStyleSheet(
            f"#dialogContainer {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER_2}; border-radius: 16px; }}"
        )
        outer.addWidget(self.container)
        self.setFixedSize(width, height)
        if shadow and not popup:
            eff = QGraphicsDropShadowEffect(self.container)
            eff.setBlurRadius(36)
            eff.setOffset(0, 10)
            eff.setColor(QColor(0, 0, 0, 50 if theme.IS_LIGHT else 160))
            self.container.setGraphicsEffect(eff)
        self.root = QVBoxLayout(self.container)
        self.root.setContentsMargins(24, 20, 24, 20)
        self.root.setSpacing(12)
        self._title = title

    def center_on_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            try:
                pg = parent.window().geometry()
                x = pg.x() + (pg.width() - self.width()) // 2
                y = pg.y() + (pg.height() - self.height()) // 2
                self.move(max(0, x), max(0, y))
                return
            except Exception:
                pass
        screen = QApplication.primaryScreen()
        if screen:
            g = screen.availableGeometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + (g.height() - self.height()) // 2)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.property("_positioned"):
            self.center_on_parent()
            self.setProperty("_positioned", True)


class HoverTextButton(QWidget):
    """仅显示图标的按钮；鼠标悬停时展开并显示文字（用于顶栏「设置」）。"""

    clicked = Signal()

    def __init__(self, text: str = "设置", icon: str = "gear", size: int = 34, icon_size: int = 18,
                 parent: QWidget | None = None, font_size: int = 12):
        super().__init__(parent)
        self._text = text
        self._icon = icon
        self._icon_size = icon_size
        self._size = size
        self._font_size = font_size
        self._hover = False
        self._down = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)

    def _expanded_width(self) -> int:
        fm = QFontMetrics(font(self._font_size, 600))
        return max(self._size, 10 + self._icon_size + 6 + fm.horizontalAdvance(self._text) + 12)

    def enterEvent(self, e):
        self._hover = True
        self.setFixedWidth(self._expanded_width())
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._down = False
        self.setFixedWidth(self._size)
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._down = True
            self.update()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            was = self._down
            self._down = False
            self.update()
            if was and self.rect().contains(e.position().toPoint()):
                self.clicked.emit()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        if self._hover or self._down:
            p.fillPath(rounded_path(r, 9), theme.qcolor(theme.HOVER_STRONG if self._down else theme.HOVER))
        icon_color = theme.TEXT if (self._hover or self._down) else theme.TEXT_2
        if self._hover:
            ix = 10.0
            iy = (self.height() - self._icon_size) / 2.0
            icons.paint_icon(p, self._icon, icon_color, ix, iy, self._icon_size, 1.8)
            p.setFont(font(self._font_size, 600))
            p.setPen(QColor(icon_color))
            p.drawText(QRectF(ix + self._icon_size + 6, 0, self.width() - ix - self._icon_size - 10, self.height()),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self._text)
        else:
            ix = (self.width() - self._icon_size) / 2.0
            iy = (self.height() - self._icon_size) / 2.0
            icons.paint_icon(p, self._icon, icon_color, ix, iy, self._icon_size, 1.8)
        p.end()


class DialogHeader(QWidget):
    """标题栏：标题 + 可选副标题 + 关闭按钮。"""

    closeClicked = Signal()

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None, show_close: bool = True):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setFont(font(19, 700))
        self.title_label.setStyleSheet(f"color: {theme.TEXT};")
        col.addWidget(self.title_label)
        self.sub_label = QLabel(subtitle)
        self.sub_label.setFont(font(12, 400))
        self.sub_label.setStyleSheet(f"color: {theme.MUTED};")
        self.sub_label.setVisible(bool(subtitle))
        col.addWidget(self.sub_label)
        lay.addLayout(col, 1)
        if show_close:
            btn = IconButton("close", 34, 16, radius=9, tooltip="关闭")
            btn.clicked.connect(self.closeClicked.emit)
            lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignTop)


class CardFrame(QFrame):
    def __init__(self, parent: QWidget | None = None, radius: int = 14, padding: int = 18,
                 bg: str | None = None, border: str | None = None):
        super().__init__(parent)
        bg = bg or (theme.SURFACE if theme.IS_LIGHT else theme.SURFACE_2)
        border = border or theme.BORDER
        self.setObjectName("cardFrame")
        self.setStyleSheet(
            f"#cardFrame {{ background: {bg}; border: 1px solid {border}; border-radius: {radius}px; }}"
        )
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(10)


class HLine(QFrame):
    def __init__(self, color: str = theme.BORDER, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background: {color}; border: none;")