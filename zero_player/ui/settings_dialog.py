"""设置窗口：通用（含文件关联）、音频、视频、字幕、关于与更新。"""
from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_BUILD, APP_NAME, APP_TITLE, APP_VERSION, CONTACT_EMAIL, GITHUB_REPO, GITEE_REPO
from .. import formats
from ..config import DEFAULT_SETTINGS, AppData
from ..mpv_lib import format_speed
from ..paths import default_screenshot_dir, assets_dir
from . import icons, theme
from .player_popups import EqualizerWidget, PlayModeSelector
from .theme import font
from .widgets import (CardFrame, HLine, IconButton, LinkButton, ModalDialog, PillButton, ToggleSwitch,
                      rounded_path)


class SideNavButton(QWidget):
    clicked = Signal(int)

    def __init__(self, index: int, icon: str, text: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.index = index
        self.icon = icon
        self.text = text
        self._selected = False
        self._hover = False
        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_selected(self, value: bool) -> None:
        self._selected = bool(value)
        self.update()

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
        r = QRectF(0, 0, w, h)
        if self._selected:
            p.fillPath(rounded_path(r, 11), theme.qcolor(theme.ACCENT, 0.13))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(QRectF(0, 11, 3.2, h - 22), 1.6, 1.6)
        elif self._hover:
            p.fillPath(rounded_path(r, 11), QColor(theme.HOVER))
        color = theme.ACCENT if self._selected else (theme.TEXT if self._hover else theme.TEXT_2)
        icons.paint_icon(p, self.icon, color, 18, h / 2 - 9, 18, 1.8)
        p.setFont(font(13, 600 if self._selected else 500))
        p.setPen(QColor(color))
        p.drawText(QRectF(46, 0, w - 52, h), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self.text)
        p.end()


class SettingsDialog(ModalDialog):
    checkUpdateRequested = Signal()

    PAGE_META = [
        ("通用", "启动行为、播放模式、截图保存位置与 Windows 文件关联"),
        ("均衡器", "五段均衡器：60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz，范围 −12 dB 至 +12 dB"),
        ("字幕", "自动加载策略、字体、颜色、字号、延迟、位置与描边"),
        ("音频调节", "输出设备、声道与单声道合并、音量均衡、音量、延迟与默认倍速"),
        ("视频调节", "画面比例、硬件解码、画面亮度与色彩微调、HDR 与杜比视界色调映射"),
        ("字幕重置", "弹幕 / 字幕重置（初始化）与音频、视频、均衡器快捷调节恢复默认"),
        ("关于与更新", "版本信息、内核能力和双通道自动更新"),
    ]

    def __init__(self, data: AppData, controller=None, parent: QWidget | None = None):
        super().__init__(parent, width=952, height=700, modal=True)
        self.data = data
        self.controller = controller
        self._muted = False
        self._loaders: list[Callable[[], None]] = []
        self._nav_buttons: list[SideNavButton] = []
        self._assoc_checks: dict[str, QCheckBox] = {}
        self._assoc_audio_checks: list[QCheckBox] = []
        self._assoc_video_checks: list[QCheckBox] = []
        self._saving_timer = QTimer(self)
        self._saving_timer.setSingleShot(True)
        self._saving_timer.setInterval(180)
        self._saving_timer.timeout.connect(self._save_now)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)
        self._build()
        self._reload_all()
        self._select_page(0)

    # ------------------------------------------------------------------ shell
    def _build(self) -> None:
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # 侧栏
        sidebar = QFrame(self.container)
        sidebar.setObjectName("settingsSidebar")
        sidebar.setFixedWidth(198)
        sidebar.setStyleSheet(
            f"#settingsSidebar {{ background: {theme.SURFACE_SOFT}; border-top-left-radius: 16px; "
            f"border-bottom-left-radius: 16px; border-right: 1px solid {theme.BORDER}; }}"
        )
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(16, 22, 14, 18)
        sl.setSpacing(6)
        brand = QHBoxLayout()
        brand.setSpacing(9)
        mark = QLabel()
        mark.setFixedSize(30, 30)
        logo_path = assets_dir() / "logo_mark.png"
        if logo_path.is_file():
            pm = QPixmap(str(logo_path)).scaled(30, 30, Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation)
            mark.setPixmap(pm)
        brand.addWidget(mark)
        bcol = QVBoxLayout()
        bcol.setSpacing(0)
        bt = QLabel("Zero Player")
        bt.setFont(font(14, 700))
        bt.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        bs = QLabel("设置中心")
        bs.setFont(font(10, 500))
        bs.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        bcol.addWidget(bt)
        bcol.addWidget(bs)
        brand.addLayout(bcol)
        brand.addStretch(1)
        sl.addLayout(brand)
        sl.addSpacing(16)

        nav_items = [("gear", "通用"), ("sliders", "均衡器"), ("subtitles", "字幕"), ("volume", "音频调节"),
                     ("film", "视频调节"), ("refresh", "字幕重置"), ("info", "关于与更新")]
        for i, (icon, label) in enumerate(nav_items):
            btn = SideNavButton(i, icon, label, sidebar)
            btn.clicked.connect(self._select_page)
            sl.addWidget(btn)
            self._nav_buttons.append(btn)
        sl.addStretch(1)
        ver = QLabel(f"Version {APP_VERSION}\nBuild {APP_BUILD}")
        ver.setFont(font(10, 500))
        ver.setStyleSheet(f"color: {theme.MUTED}; background: transparent; line-height: 1.5;")
        sl.addWidget(ver)

        # 右侧
        right = QWidget(self.container)
        right.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(26, 20, 22, 18)
        rl.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(8)
        hcol = QVBoxLayout()
        hcol.setSpacing(2)
        self.page_title = QLabel("通用")
        self.page_title.setFont(font(21, 700))
        self.page_title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        self.page_sub = QLabel("")
        self.page_sub.setFont(font(12, 400))
        self.page_sub.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        hcol.addWidget(self.page_title)
        hcol.addWidget(self.page_sub)
        head.addLayout(hcol, 1)
        close_btn = IconButton("close", 34, 17, color=theme.MUTED, hover_color=theme.TEXT,
                               hover_bg=theme.HOVER, radius=17, tooltip="完成并关闭", parent=right)
        close_btn.clicked.connect(self.accept)
        head.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignTop)
        rl.addLayout(head)

        self.stack = QStackedWidget(right)
        self.stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        self.stack.addWidget(self._wrap_page(self._build_general_page()))
        self.stack.addWidget(self._wrap_page(self._build_equalizer_page()))
        self.stack.addWidget(self._wrap_page(self._build_subtitle_page()))
        self.stack.addWidget(self._wrap_page(self._build_audio_page()))
        self.stack.addWidget(self._wrap_page(self._build_video_page()))
        self.stack.addWidget(self._wrap_page(self._build_reset_page()))
        self.stack.addWidget(self._wrap_page(self._build_about_page()))
        rl.addWidget(self.stack, 1)

        rl.addWidget(HLine(theme.BORDER, right))
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(10)
        reset = LinkButton("恢复全部默认设置", color=theme.MUTED, font_size=12)
        reset.clicked.connect(self._reset_all)
        footer.addWidget(reset)
        hint = QLabel("更改会即时保存；关闭窗口后应用到播放器和主界面。")
        hint.setFont(font(11, 400))
        hint.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        footer.addWidget(hint)
        footer.addStretch(1)
        done = PillButton("完成", kind="primary", height=36, min_width=92, parent=right, tooltip="保存并关闭设置")
        done.clicked.connect(self.accept)
        footer.addWidget(done)
        rl.addLayout(footer)

        body.addWidget(sidebar)
        body.addWidget(right, 1)
        self.root.addLayout(body)

    def _wrap_page(self, content: QWidget) -> QScrollArea:
        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        area.viewport().setStyleSheet("background: transparent;")
        area.setWidget(content)
        return area

    def _new_page(self) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        page.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 6, 12, 18)
        lay.setSpacing(14)
        return page, lay

    def _select_page(self, index: int) -> None:
        index = max(0, min(len(self.PAGE_META) - 1, int(index)))
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.set_selected(i == index)
        title, subtitle = self.PAGE_META[index]
        self.page_title.setText(title)
        self.page_sub.setText(subtitle)

    # ------------------------------------------------------------------ primitives
    def _set(self, key: str, value: Any) -> None:
        if self._muted:
            return
        self.data.settings[key] = value
        self._saving_timer.start()

    def _on_settings_play_mode(self, mode: str) -> None:
        from ..playmode import normalize_play_mode
        self._set("play_mode", normalize_play_mode(mode))

    def _save_now(self) -> None:
        try:
            self.data.save()
        except Exception:
            pass

    def _card(self, parent_layout: QVBoxLayout, title: str = "", desc: str = "", icon: str = "") -> QVBoxLayout:
        card = CardFrame()
        card.body.setContentsMargins(18, 15, 18, 15)
        card.body.setSpacing(9)
        if title:
            head = QHBoxLayout()
            head.setSpacing(8)
            if icon:
                ic = QLabel()
                ic.setFixedSize(22, 22)
                pm = icons.icon_pixmap(icon, theme.ACCENT, 16)
                ic.setPixmap(pm.scaled(16, 16, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
                head.addWidget(ic)
            tl = QLabel(title)
            tl.setFont(font(14, 700))
            tl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
            head.addWidget(tl)
            head.addStretch(1)
            card.body.addLayout(head)
            if desc:
                dl = QLabel(desc)
                dl.setFont(font(11, 400))
                dl.setWordWrap(True)
                dl.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
                card.body.addWidget(dl)
            card.body.addWidget(HLine(theme.BORDER))
        parent_layout.addWidget(card)
        return card.body

    def _switch_row(self, key: str, label: str, desc: str = "") -> QWidget:
        row = QWidget()
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(1)
        lbl = QLabel(label)
        lbl.setFont(font(13, 500))
        lbl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        col.addWidget(lbl)
        if desc:
            d = QLabel(desc)
            d.setFont(font(11, 400))
            d.setWordWrap(True)
            d.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
            col.addWidget(d)
        lay.addLayout(col, 1)
        sw = ToggleSwitch(row)
        sw.setFixedSize(44, 25)
        sw.setChecked(bool(self.data.settings.get(key, False)))
        sw.toggled.connect(lambda checked, k=key: self._set(k, bool(checked)))
        lay.addWidget(sw, 0, Qt.AlignmentFlag.AlignVCenter)
        self._loaders.append(lambda k=key, s=sw: s.set_silent(bool(self.data.settings.get(k, False))))
        return row

    def _slider_row(self, key: str, label: str, minimum: int, maximum: int, formatter: Callable[[int], str],
                    *, scale: int = 1, step: int = 1, desc: str = "", extra_set: Callable[[Any], None] | None = None) -> QWidget:
        row = QWidget()
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        outer = QVBoxLayout(row)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(3)
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(10)
        lbl = QLabel(label)
        lbl.setFont(font(13, 500))
        lbl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        lbl.setFixedWidth(126)
        line.addWidget(lbl)
        sl = QSlider(Qt.Orientation.Horizontal, row)
        sl.setRange(minimum, maximum)
        sl.setSingleStep(step)
        sl.setPageStep(max(step, (maximum - minimum) // 12 or 1))
        sl.setFixedHeight(26)
        val_lbl = QLabel("")
        val_lbl.setFont(font(12, 600))
        val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        val_lbl.setFixedWidth(64)
        val_lbl.setStyleSheet(f"color: {theme.ACCENT}; background: transparent;")
        line.addWidget(sl, 1)
        line.addWidget(val_lbl)
        outer.addLayout(line)
        if desc:
            d = QLabel(desc)
            d.setFont(font(11, 400))
            d.setWordWrap(True)
            d.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
            outer.addWidget(d)

        def emit_value(raw: int) -> None:
            val_lbl.setText(formatter(raw))
            if self._muted:
                return
            value: Any = int(raw) if scale == 1 else round(raw / float(scale), 1)
            self.data.settings[key] = value
            if extra_set is not None:
                extra_set(value)
            self._saving_timer.start()

        sl.valueChanged.connect(emit_value)

        def load() -> None:
            try:
                raw = int(round(float(self.data.settings.get(key, DEFAULT_SETTINGS.get(key, 0))) * scale))
            except Exception:
                raw = minimum
            raw = max(minimum, min(maximum, raw))
            sl.blockSignals(True)
            sl.setValue(raw)
            sl.blockSignals(False)
            val_lbl.setText(formatter(raw))

        self._loaders.append(load)
        return row

    def _combo_row(self, key: str, label: str, items: list[tuple[str, Any]],
                   extra_set: Callable[[Any], None] | None = None) -> QWidget:
        row = QWidget()
        row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lbl = QLabel(label)
        lbl.setFont(font(13, 500))
        lbl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        lbl.setFixedWidth(126)
        lay.addWidget(lbl)
        cb = QComboBox(row)
        cb.setFixedHeight(34)
        cb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for text, data in items:
            cb.addItem(text, data)
        lay.addWidget(cb, 1)

        def on_change(_i: int) -> None:
            if self._muted:
                return
            val = cb.currentData()
            self.data.settings[key] = val
            if extra_set is not None:
                extra_set(val)
            self._saving_timer.start()

        cb.currentIndexChanged.connect(on_change)

        def load() -> None:
            cur = self.data.settings.get(key, DEFAULT_SETTINGS.get(key))
            idx = cb.findData(cur)
            if idx < 0 and cur is not None:
                cb.addItem(str(cur), cur)
                idx = cb.count() - 1
            cb.blockSignals(True)
            cb.setCurrentIndex(max(0, idx))
            cb.blockSignals(False)

        self._loaders.append(load)
        return row

    # ------------------------------------------------------------------ general page
    def _build_general_page(self) -> QWidget:
        page, lay = self._new_page()

        c = self._card(lay, "播放与启动", "调整控制栏自动隐藏、续播与最近记录。", "play_circle")
        c.addWidget(self._switch_row("auto_hide_controls", "非全屏时自动隐藏控制栏",
                                     "默认开启：播放中鼠标静止约 3 秒后底部控制栏淡出，移动鼠标或点击画面立即显示。"))
        c.addWidget(self._switch_row("resume_playback", "视频续播（记录播放进度）",
                                     "仅对视频生效：再次打开同一视频时从上次停止的位置继续播放；音频始终从头播放。"))
        c.addWidget(self._switch_row("remember_recent", "记录最近打开的音视频",
                                     "在主界面展示最近打开的音频与视频；视频没有原封面时用上次播放位置截帧作为封面。"))

        c = self._card(lay, "播放模式", "对音频与视频当前文件夹列表生效；也可在播放页底部的播放模式按钮中随时切换。", "play_circle")
        self._settings_play_selector = PlayModeSelector(self.data.settings.get("play_mode", "sequential"), self)
        self._settings_play_selector.modeChanged.connect(self._on_settings_play_mode)
        c.addWidget(self._settings_play_selector)
        self._loaders.append(lambda: self._settings_play_selector.set_mode(self.data.settings.get("play_mode", "sequential")))
        hint = QLabel("随机播放：在当前文件夹列表内随机选择下一项；单曲循环：反复播放当前文件；"
                      "顺序播放：按顺序播到末尾后停止；列表循环：按顺序播完整个文件夹后回到第一项继续循环。")
        hint.setFont(font(11, 400))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        c.addWidget(hint)

        c = self._card(lay, "截图", "截取当前视频画面，默认保存为无损 PNG。", "camera_play")
        c.addWidget(self._switch_row("screenshot_with_subtitles", "截取画面时包含字幕",
                                     "关闭后只保存纯净视频画面（不含内嵌与外挂字幕）。"))
        dir_row = QWidget()
        dir_row.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        dr = QHBoxLayout(dir_row)
        dr.setContentsMargins(0, 2, 0, 0)
        dr.setSpacing(10)
        col = QVBoxLayout()
        col.setSpacing(2)
        dl = QLabel("截图保存目录")
        dl.setFont(font(13, 500))
        dl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        self.shot_dir_label = QLabel("")
        self.shot_dir_label.setFont(font(11, 400))
        self.shot_dir_label.setStyleSheet(f"color: {theme.ACCENT}; background: transparent;")
        self.shot_dir_label.setWordWrap(True)
        col.addWidget(dl)
        col.addWidget(self.shot_dir_label)
        dr.addLayout(col, 1)
        choose = PillButton("选择文件夹…", kind="surface", height=32, parent=dir_row, font_size=12, padding=12)
        choose.clicked.connect(self._choose_screenshot_dir)
        dr.addWidget(choose, 0, Qt.AlignmentFlag.AlignVCenter)
        c.addWidget(dir_row)
        reset_row = QHBoxLayout()
        reset_row.setContentsMargins(0, 0, 0, 0)
        reset_row.addStretch(1)
        clear_dir = LinkButton("恢复默认（图片\\Zero Player）", color=theme.MUTED, font_size=11)
        clear_dir.clicked.connect(self._reset_screenshot_dir)
        reset_row.addWidget(clear_dir)
        c.addLayout(reset_row)

        def load_dir() -> None:
            custom = str(self.data.settings.get("screenshot_dir") or "").strip()
            self.shot_dir_label.setText(custom if custom else f"{default_screenshot_dir()}（默认）")

        self._loaders.append(load_dir)

        c = self._card(lay, "文件关联", "选择由 Zero Player 打开的音频与视频格式。勾选会写入当前用户注册表（HKCU），"
                                    "无需管理员权限，也不会强行抢夺其他播放器的默认地位。", "link")
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        self.assoc_all_cb = QCheckBox("全选", self)
        self.assoc_all_cb.setToolTip("全选 / 全部选：选中所有音频与视频格式")
        self.assoc_all_cb.clicked.connect(lambda checked: self._assoc_set_all(bool(checked)))
        top.addWidget(self.assoc_all_cb)
        l_all = LinkButton("全部选", color=theme.ACCENT, font_size=12)
        l_all.setToolTip("选中所有音频与视频格式")
        l_all.clicked.connect(lambda: self._assoc_set_all(True))
        top.addWidget(l_all)
        l_none = LinkButton("全部取消", color=theme.MUTED, font_size=12)
        l_none.clicked.connect(lambda: self._assoc_set_all(False))
        top.addWidget(l_none)
        top.addStretch(1)
        self.assoc_count_label = QLabel("")
        self.assoc_count_label.setFont(font(12, 600))
        self.assoc_count_label.setStyleSheet(f"color: {theme.ACCENT}; background: transparent;")
        top.addWidget(self.assoc_count_label)
        c.addLayout(top)

        # 音频
        a_head = QHBoxLayout()
        a_head.setSpacing(8)
        a_icon = QLabel()
        a_icon.setPixmap(icons.icon_pixmap("music", theme.ACCENT, 16))
        a_head.addWidget(a_icon)
        a_title = QLabel("音频")
        a_title.setFont(font(13, 700))
        a_title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        a_head.addWidget(a_title)
        self.assoc_audio_count = QLabel("")
        self.assoc_audio_count.setFont(font(11, 500))
        self.assoc_audio_count.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        a_head.addWidget(self.assoc_audio_count)
        a_head.addStretch(1)
        self.assoc_audio_all = QCheckBox("全选音频", self)
        self.assoc_audio_all.clicked.connect(lambda checked: self._assoc_set_group(self._assoc_audio_checks, bool(checked)))
        a_head.addWidget(self.assoc_audio_all)
        c.addLayout(a_head)
        c.addWidget(self._build_assoc_grid(formats.AUDIO_EXTENSIONS, self._assoc_audio_checks))

        # 视频
        v_head = QHBoxLayout()
        v_head.setSpacing(8)
        v_icon = QLabel()
        v_icon.setPixmap(icons.icon_pixmap("film", theme.ACCENT, 16))
        v_head.addWidget(v_icon)
        v_title = QLabel("视频")
        v_title.setFont(font(13, 700))
        v_title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        v_head.addWidget(v_title)
        self.assoc_video_count = QLabel("")
        self.assoc_video_count.setFont(font(11, 500))
        self.assoc_video_count.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        v_head.addWidget(self.assoc_video_count)
        v_head.addStretch(1)
        self.assoc_video_all = QCheckBox("全选视频", self)
        self.assoc_video_all.clicked.connect(lambda checked: self._assoc_set_group(self._assoc_video_checks, bool(checked)))
        v_head.addWidget(self.assoc_video_all)
        c.addLayout(v_head)
        c.addWidget(self._build_assoc_grid(formats.VIDEO_EXTENSIONS, self._assoc_video_checks))

        note_row = QHBoxLayout()
        note_row.setSpacing(8)
        note = QLabel("Windows 10 / 11 首次关联后，若仍由旧程序打开，请在「打开方式」或「默认应用」中把对应格式设为 Zero Player。")
        note.setFont(font(11, 400))
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        note_row.addWidget(note, 1)
        open_btn = LinkButton("打开 Windows 默认应用设置", color=theme.ACCENT, font_size=11)
        open_btn.clicked.connect(self._open_default_apps)
        note_row.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignTop)
        c.addLayout(note_row)

        self._loaders.append(self._refresh_assoc_ui)
        lay.addStretch(1)
        return page

    def _build_assoc_grid(self, exts: list[str], sink: list[QCheckBox]) -> QScrollArea:
        area = QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setFixedHeight(212)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        area.setStyleSheet(
            f"QScrollArea {{ background: {theme.SURFACE_SOFT}; border: 1px solid {theme.BORDER}; border-radius: 10px; }} "
            "QWidget#assocGrid { background: transparent; }"
        )
        host = QWidget()
        host.setObjectName("assocGrid")
        host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        grid = QGridLayout(host)
        grid.setContentsMargins(12, 10, 10, 10)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        cols = 6
        for i, ext in enumerate(exts):
            cb = QCheckBox(f".{ext}", host)
            cb.setFont(font(12, 500))
            cb.setStyleSheet(f"QCheckBox {{ color: {theme.TEXT_2}; spacing: 6px; }}")
            cb.setToolTip(f"关联 .{ext} 格式")
            cb.toggled.connect(self._on_assoc_toggled)
            grid.addWidget(cb, i // cols, i % cols)
            self._assoc_checks[ext] = cb
            sink.append(cb)
        for col in range(cols):
            grid.setColumnStretch(col, 1)
        area.setWidget(host)
        return area

    # ------------------------------------------------------------------ equalizer page
    def _build_equalizer_page(self) -> QWidget:
        page, lay = self._new_page()
        c = self._card(lay, "五段均衡器", "60 Hz / 230 Hz / 910 Hz / 3.6 kHz / 14 kHz，范围 −12 dB 至 +12 dB；开启后实时处理音频。", "sliders")
        c.addWidget(self._switch_row("eq_enabled", "启用均衡器", "开启后按下方五个频段的增益实时处理音频。"))
        self._settings_eq = EqualizerWidget(self.data.settings.get("eq_bands"), self)
        self._settings_eq.setFixedHeight(176)
        self._settings_eq.bandsChanged.connect(self._on_eq_bands_changed)
        c.addWidget(self._settings_eq)
        row = QHBoxLayout()
        row.addStretch(1)
        reset = LinkButton("恢复均衡器默认值（全部 0 dB）", color=theme.MUTED, font_size=11)
        reset.clicked.connect(self._reset_equalizer)
        row.addWidget(reset)
        c.addLayout(row)
        c = self._card(lay, "预设提示", "均衡器会与音量均衡、单声道合并一起作用于当前播放，并自动保存。", "music")
        for text in ("想增加低音：适当提升 60Hz 与 230Hz；想增强人声清晰度：适当提升 910Hz 与 3.6kHz。",
                     "想降低齿音或刺耳感：适当降低 3.6kHz 与 14kHz；不确定时保持 0 dB 即可。"):
            lbl = QLabel("·  " + text)
            lbl.setFont(font(12, 400))
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
            c.addWidget(lbl)
        lay.addStretch(1)
        return page

    def _reset_equalizer(self) -> None:
        self.data.settings["eq_enabled"] = False
        self.data.settings["eq_bands"] = [0, 0, 0, 0, 0]
        self._saving_timer.start()
        self._reload_all()

    # ------------------------------------------------------------------ audio page
    def _build_audio_page(self) -> QWidget:
        page, lay = self._new_page()
        c = self._card(lay, "输出与响度", "选择音频输出设备，并按需要下混单声道或均衡不同歌曲的响度。", "volume")
        self._audio_device_combo = QComboBox()
        self._audio_device_combo.setFixedHeight(34)
        self._audio_device_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        dev_row = QWidget()
        dev_lay = QHBoxLayout(dev_row)
        dev_lay.setContentsMargins(0, 0, 0, 0)
        dev_lay.setSpacing(10)
        dl = QLabel("输出设备")
        dl.setFont(font(13, 500))
        dl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        dl.setFixedWidth(126)
        dev_lay.addWidget(dl)
        dev_lay.addWidget(self._audio_device_combo, 1)
        c.addWidget(dev_row)
        self._populate_audio_devices()
        self._audio_device_combo.currentIndexChanged.connect(self._on_audio_device_change)
        self._loaders.append(self._load_audio_device)
        if self.controller is not None:
            try:
                self.controller.audioDevicesChanged.connect(self._populate_audio_devices)
            except Exception:
                pass
        c.addWidget(self._switch_row("mono_mix", "单声道合并", "把立体声 / 多声道音频下混为单声道，适合单喇叭或外放。"))
        c.addWidget(self._switch_row("normalize_audio", "音量均衡", "使用 EBU R128 响度归一化，让不同歌曲的听感音量更一致。"))
        c.addWidget(self._slider_row("volume", "默认音量", 0, 100, lambda v: f"{v}%"))
        c.addWidget(self._slider_row("audio_delay", "音频延迟", -50, 50, lambda v: f"{v / 10:+.1f} s", scale=10,
                                     desc="画面与声音不同步时微调；负值让声音提前，正值让声音延后。"))

        c = self._card(lay, "播放速度", "默认播放速度；当前播放的倍速可在播放页「倍速」中 0.5×–8.0× 无级调节。", "rotate_cw")
        c.addWidget(self._slider_row("default_speed", "默认倍速", 50, 800,
                                     lambda v: format_speed(v / 100.0), scale=100))

        c = self._card(lay, "音频标签与歌词", "", "music")
        tips = [
            "打开音频时自动读取标题、歌手、专辑、年份、曲风、音轨与内嵌封面；没有标签时仅使用文件名作为歌名。",
            "同目录下同名的 .lrc 歌词会自动加载并随播放竖向滚动；没有 LRC 时尝试内嵌歌词，不报错。",
            "支持 MP3 / FLAC / WAV / ALAC / M4A / AAC / OGG / Opus / WMA / APE / DSF / DFF / AC3 / DTS 等格式。",
        ]
        for t in tips:
            lbl = QLabel("·  " + t)
            lbl.setFont(font(12, 400))
            lbl.setWordWrap(True)
            lbl.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
            c.addWidget(lbl)
        lay.addStretch(1)
        return page

    def _populate_audio_devices(self, *_args) -> None:
        combo = getattr(self, "_audio_device_combo", None)
        if combo is None:
            return
        cur = self.data.settings.get("audio_device", "auto")
        if self._audio_device_combo.hasFocus() and combo.count() > 1:
            # 用户正在选择时不要被设备刷新打断
            pass
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("自动选择（系统默认）", "auto")
        devices: list[dict[str, Any]] = []
        if self.controller is not None:
            try:
                devices = list(self.controller.audio_device_list() or [])
            except Exception:
                devices = []
        for dev in devices:
            name = str(dev.get("name", ""))
            desc = str(dev.get("description") or name)
            driver = str(dev.get("driver", ""))
            combo.addItem(desc + (f"  ·  {driver}" if driver else ""), name)
        combo.blockSignals(False)
        self._load_audio_device(cur_override=cur)

    def _load_audio_device(self, cur_override: Any = None) -> None:
        combo = getattr(self, "_audio_device_combo", None)
        if combo is None:
            return
        cur = cur_override if cur_override is not None else self.data.settings.get("audio_device", "auto")
        idx = combo.findData(cur)
        if idx < 0 and cur and cur != "auto":
            combo.addItem(f"已保存的设备（当前不可用）", cur)
            idx = combo.count() - 1
        combo.blockSignals(True)
        combo.setCurrentIndex(max(0, idx))
        combo.blockSignals(False)

    def _on_audio_device_change(self, _i: int) -> None:
        if self._muted:
            return
        self._set("audio_device", self._audio_device_combo.currentData() or "auto")

    def _on_eq_bands_changed(self, vals: list[int]) -> None:
        if self._muted:
            return
        self.data.settings["eq_bands"] = list(vals)
        self._saving_timer.start()

    # ------------------------------------------------------------------ video page
    def _build_video_page(self) -> QWidget:
        page, lay = self._new_page()
        c = self._card(lay, "视频调节 · 解码与渲染", "Zero Player 采用 libmpv / FFmpeg / libplacebo 内核，按原分辨率原画输出，不转码、不压缩。", "film")
        c.addWidget(self._combo_row("aspect", "画面比例", [("原始比例（默认）", "original"), ("16:9 宽屏", "16:9"),
                                                            ("16:10", "16:10"), ("4:3 经典", "4:3"),
                                                            ("21:9 电影宽银幕", "21:9"), ("2.35:1 影院宽银幕", "2.35:1"),
                                                            ("1:1 方形", "1:1"), ("9:16 竖屏", "9:16")]))
        hw_items = [("自动（安全）", "auto-safe"), ("自动（全部）", "auto"), ("D3D11VA", "d3d11va"),
                    ("DXVA2", "dxva2"), ("NVIDIA NVDEC", "cuda"), ("Intel QSV", "qsv"),
                    ("无硬件加速（软解）", "no")]
        c.addWidget(self._combo_row("hwdec", "硬件解码", hw_items))
        c.addWidget(self._switch_row("deinterlace", "去隔行", "适合 DVD、广电 TS 等隔行扫描片源。"))
        c.addWidget(self._switch_row("deband", "去色带", "减少暗部渐变中的色彩断层，默认开启。"))
        c.addWidget(self._switch_row("motion_smooth", "运动平滑", "通过插值让 24 / 30 帧低帧率视频更顺滑，适合支持高刷新率的屏幕。"))
        cap = QLabel("支持 4K / 8K 原分辨率、4K 120fps、H.264 / H.265 (HEVC) 高码率、AV1 / VP9、10bit、"
                     "HDR10 / HLG 与杜比视界 Profile 5 / 8 色调映射；具体硬解能力取决于显卡驱动。")
        cap.setFont(font(11, 400))
        cap.setWordWrap(True)
        cap.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        c.addWidget(cap)

        c = self._card(lay, "HDR 与色调映射", "把 HDR / 杜比视界的亮度与色彩映射到当前显示器。", "sparkles")
        c.addWidget(self._switch_row("dv_mode", "启用 HDR / 杜比视界色调映射",
                                     "关闭后使用直接裁切（clip），高光细节可能丢失。"))
        tone_items = [("BT.2390（推荐）", "bt.2390"), ("Spline", "spline"), ("Hable", "hable"),
                      ("Mobius", "mobius"), ("Reinhard", "reinhard"), ("BT.2446a", "bt.2446a"),
                      ("Clip（直接裁切）", "clip"), ("Auto", "auto")]
        c.addWidget(self._combo_row("tone_mapping", "色调映射算法", tone_items))

        c = self._card(lay, "画面微调", "同播放页「画面」中的亮度、对比度、饱和度与伽马；默认值 0 表示不调整。", "sliders")
        for key, label in (("brightness", "亮度"), ("contrast", "对比度"), ("saturation", "饱和度"), ("gamma", "伽马")):
            c.addWidget(self._slider_row(key, label, -100, 100, lambda v: f"{v:+d}" if v else "0"))
        rr = QHBoxLayout()
        rr.addStretch(1)
        reset = LinkButton("恢复默认画面参数", color=theme.MUTED, font_size=11)
        reset.clicked.connect(self._reset_video_sliders)
        rr.addWidget(reset)
        c.addLayout(rr)
        lay.addStretch(1)
        return page

    def _reset_video_sliders(self) -> None:
        self._muted = True
        for key in ("brightness", "contrast", "saturation", "gamma"):
            self.data.settings[key] = 0
        self._muted = False
        # 只重载滑块：通过统一重载最稳妥
        self._reload_all()
        self._saving_timer.start()

    # ------------------------------------------------------------------ subtitle page
    def _build_subtitle_page(self) -> QWidget:
        page, lay = self._new_page()
        c = self._card(lay, "字幕加载", "打开视频时自动加载字幕；也可以随时在播放页最左侧的「字幕」按钮中切换或手动加载。", "subtitles")
        c.addWidget(self._switch_row("sub_auto", "自动加载同名字幕与内嵌字幕",
                                     "在视频所在文件夹寻找 .srt / .ass / .ssa / .vtt / .sub / .smi / .sup / .idx 等同名或同前缀字幕，并自动选择内嵌字幕轨。"))

        c = self._card(lay, "字幕样式", "修改后在播放页实时生效并自动保存。字号单位 px，位置以底部边距近似换算。", "sliders")
        font_items = [("微软雅黑", "Microsoft YaHei"), ("黑体", "SimHei"), ("宋体", "SimSun"),
                      ("思源黑体 / Noto Sans CJK SC", "Noto Sans CJK SC"), ("Arial", "Arial")]
        c.addWidget(self._combo_row("sub_font", "字幕字体", font_items))
        color_items = [("白色", "#FFFFFF"), ("亮黄", "#FFE066"), ("青色", "#7FE7FF"), ("浅粉", "#FFD1E8")]
        c.addWidget(self._combo_row("sub_color", "字幕颜色", color_items))
        c.addWidget(self._slider_row("sub_size", "字幕字号", 24, 80, lambda v: f"{v}px"))
        c.addWidget(self._slider_row("sub_outline", "描边粗细", 0, 50, lambda v: f"{v / 10:.1f}", scale=10))
        c.addWidget(self._slider_row("sub_margin", "底部边距", 10, 160, lambda v: f"{v}px"))
        c.addWidget(self._slider_row("sub_delay", "字幕延迟", -100, 100, lambda v: f"{v / 10:+.1f} s", scale=10,
                                     desc="字幕比声音慢时设为负值提前，字幕偏早时设为正值延后。"))
        lay.addStretch(1)
        return page

    # ------------------------------------------------------------------ reset page
    def _build_reset_page(self) -> QWidget:
        page, lay = self._new_page()
        c = self._card(lay, "弹幕 / 字幕重置（初始化）",
                       "一键把字幕字号、延迟、底部边距、描边、颜色与自动加载等参数恢复到初始默认值，并重新应用到当前字幕。", "subtitles")
        self._reset_button(c, "重置字幕设置（初始化）", "subtitles",
                           "恢复：自动加载开、微软雅黑、字号 44px、白色字幕、黑色描边 2.4、底部边距 48px、字幕延迟 0.0s、字幕轨道自动。",
                           self._reset_subtitle_settings, primary=True)
        c = self._card(lay, "快捷调节重置", "与播放页「音画调节 / 音频调节」弹层中的重置页保持一致。", "refresh")
        self._reset_button(c, "重置均衡器", "sliders",
                           "关闭均衡器开关，并把 60Hz / 230Hz / 910Hz / 3.6kHz / 14kHz 五个频段全部归零。",
                           self._reset_equalizer_settings)
        self._reset_button(c, "重置音频调节", "volume",
                           "恢复自动输出设备、单声道合并关闭、音量均衡关闭、默认音量 100%、音频延迟 0.0s、默认倍速 1.0×。",
                           self._reset_audio_settings)
        self._reset_button(c, "重置视频调节", "film",
                           "恢复原始画面比例、自动硬解、去隔行关闭、去色带开启、运动平滑关闭、HDR / 杜比视界色调映射开启、BT.2390、亮度 / 对比度 / 饱和度 / 伽马归零。",
                           self._reset_video_settings)
        c = self._card(lay, "全部初始化", "恢复所有设置（包括文件关联、截图目录与更新选项）到首次安装时的默认值。", "info")
        self._reset_button(c, "恢复全部默认设置（初始化）", "refresh",
                           "等同于设置窗口左下角的「恢复全部默认设置」，会重置通用、音频、视频、字幕、播放模式与更新选项。",
                           self._reset_all, danger=True)
        lay.addStretch(1)
        return page

    def _reset_button(self, card_layout: QVBoxLayout, text: str, icon_name: str, desc: str,
                      handler: Callable[[], None], *, primary: bool = False, danger: bool = False) -> None:
        row = QHBoxLayout()
        row.setSpacing(12)
        btn = PillButton(text, icon=icon_name, kind="primary" if primary else ("danger" if danger else "surface"),
                         height=36, parent=self, font_size=12, padding=12, tooltip=desc)
        btn.clicked.connect(handler)
        row.addWidget(btn, 0, Qt.AlignmentFlag.AlignTop)
        lbl = QLabel(desc)
        lbl.setFont(font(11, 400))
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        row.addWidget(lbl, 1)
        card_layout.addLayout(row)

    def _apply_reset(self, defaults: dict[str, Any]) -> None:
        self._muted = True
        for k, v in defaults.items():
            if k in self.data.settings or k in DEFAULT_SETTINGS:
                self.data.settings[k] = copy.deepcopy(v) if isinstance(v, list) else v
        self._muted = False
        self._saving_timer.start()
        self._reload_all()

    def _reset_subtitle_settings(self) -> None:
        self._apply_reset({k: DEFAULT_SETTINGS[k] for k in (
            "sub_auto", "sub_font", "sub_size", "sub_color", "sub_outline_color",
            "sub_outline", "sub_margin", "sub_delay", "sub_track")})

    def _reset_equalizer_settings(self) -> None:
        self._apply_reset({"eq_enabled": False, "eq_bands": [0, 0, 0, 0, 0]})

    def _reset_audio_settings(self) -> None:
        self._apply_reset({k: DEFAULT_SETTINGS[k] for k in (
            "audio_device", "mono_mix", "normalize_audio", "volume", "audio_delay", "default_speed")})

    def _reset_video_settings(self) -> None:
        self._apply_reset({k: DEFAULT_SETTINGS[k] for k in (
            "aspect", "hwdec", "deinterlace", "deband", "motion_smooth", "dv_mode",
            "tone_mapping", "brightness", "contrast", "saturation", "gamma")})

    # ------------------------------------------------------------------ about page
    def _build_about_page(self) -> QWidget:
        page, lay = self._new_page()
        # Hero
        hero = CardFrame(page)
        hero.body.setContentsMargins(22, 20, 22, 20)
        hero.body.setSpacing(10)
        hl = QHBoxLayout()
        hl.setSpacing(18)
        logo = QLabel()
        logo.setFixedSize(86, 86)
        lp = assets_dir() / "logo_wordmark.png"
        if lp.is_file():
            logo.setPixmap(QPixmap(str(lp)).scaled(86, 86, Qt.AspectRatioMode.KeepAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(5)
        trow = QHBoxLayout()
        trow.setSpacing(10)
        name = QLabel(APP_TITLE)
        name.setFont(font(22, 700))
        name.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        trow.addWidget(name)
        vpill = QLabel(f"v{APP_VERSION}")
        vpill.setFont(font(11, 700))
        vpill.setStyleSheet(
            f"color: {theme.ACCENT}; background: {theme.rgba(theme.ACCENT, 0.13)}; "
            f"border: 1px solid {theme.rgba(theme.ACCENT, 0.34)}; border-radius: 11px; padding: 3px 10px;"
        )
        trow.addWidget(vpill, 0, Qt.AlignmentFlag.AlignVCenter)
        trow.addStretch(1)
        col.addLayout(trow)
        tag = QLabel("面向 Windows 10 / 11 的全能本地音视频播放器 · 原画解码 · 简约界面 · 安装版")
        tag.setFont(font(12, 500))
        tag.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        tag.setWordWrap(True)
        col.addWidget(tag)
        meta = QLabel(f"版本 v{APP_VERSION}（Build {APP_BUILD}）  ·  作者 {APP_NAME} / zeroapp  ·  MIT License")
        meta.setFont(font(11, 400))
        meta.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        meta.setWordWrap(True)
        col.addWidget(meta)
        hl.addLayout(col, 1)
        hero.body.addLayout(hl)
        lay.addWidget(hero)

        # 更新
        c = self._card(lay, "自动更新", "每次启动会在后台检查 Gitee 与 GitHub 上的最新 Release；有新版时弹窗展示更新内容。", "download")
        c.addWidget(self._switch_row("check_updates_on_start", "启动时自动检查更新",
                                     "发现新版本后会弹出提示，点击「立即下载」优先从 Gitee 下载，失败自动切换到 GitHub。"))
        chan = QLabel("检查顺序：Gitee API → GitHub API → latest.json 备用；下载顺序：Gitee 优先 → GitHub 自动兜底；"
                      "下载完成后校验文件大小与 SHA-256，并静默覆盖安装后自动重启。")
        chan.setFont(font(11, 400))
        chan.setWordWrap(True)
        chan.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        c.addWidget(chan)
        row = QHBoxLayout()
        row.setSpacing(10)
        check_btn = PillButton("立即检查更新", kind="surface", height=36, parent=self, tooltip="检查 Gitee 与 GitHub 上的最新版本",
                               font_size=12, padding=14)
        check_btn.clicked.connect(self._request_check_update)
        row.addWidget(check_btn)
        row.addStretch(1)
        c.addLayout(row)
        links = QHBoxLayout()
        links.setSpacing(10)
        gl = QLabel("Gitee：gitee.com/zeroapp/zero-player")
        gl.setFont(font(11, 400))
        gl.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        links.addWidget(gl)
        g_link = LinkButton("打开", color=theme.ACCENT, font_size=11)
        g_link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITEE_REPO)))
        links.addWidget(g_link)
        links.addSpacing(12)
        hl2 = QLabel("GitHub：github.com/doubao30/zero-player")
        hl2.setFont(font(11, 400))
        hl2.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        links.addWidget(hl2)
        h_link = LinkButton("打开", color=theme.ACCENT, font_size=11)
        h_link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GITHUB_REPO)))
        links.addWidget(h_link)
        links.addStretch(1)
        c.addLayout(links)

        # 能力
        c = self._card(lay, "内核与能力", "", "sparkles")
        caps = [
            ("film", "视频", "4K / 8K 原分辨率 · 4K 120fps · HEVC / H.264 高码率 · AV1 / VP9 · MKV / FLV / TS / WMV / AVI / WebM 等全格式 · HDR10 / HLG / 杜比视界色调映射"),
            ("music", "音频", "MP3 / FLAC / ALAC / APE / WAV / DSD / Opus 等全格式 · 标签与封面 · 同目录 .lrc 同步滚动歌词 · 五段均衡器与响度均衡"),
            ("subtitles", "字幕", "同名字幕自动加载 · 内嵌字幕切换 · 手动加载 · 字号 / 颜色 / 描边 / 底部边距 / 延迟实时调节"),
            ("camera_play", "界面与工具", "最近打开卡片 · 半透明自动隐藏控制栏 · 时间轴画面缩略图预览 · 0.5×–8.0× 无级倍速 · 无损 PNG 截图 · 选集面板"),
            ("download", "双通道更新", "Gitee 优先、GitHub 备用 · 后台自动检查 · 静默更新并重启 · 每次 Release 写明更新内容"),
        ]
        for icon, k, text in caps:
            row = QHBoxLayout()
            row.setSpacing(10)
            ic = QLabel()
            ic.setFixedSize(28, 28)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ic.setStyleSheet(f"background: {theme.rgba(theme.ACCENT, 0.10)}; border-radius: 8px;")
            ic.setPixmap(icons.icon_pixmap(icon, theme.ACCENT, 15))
            row.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(1)
            kl = QLabel(k)
            kl.setFont(font(12, 700))
            kl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
            tl = QLabel(text)
            tl.setFont(font(11, 400))
            tl.setWordWrap(True)
            tl.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
            col.addWidget(kl)
            col.addWidget(tl)
            row.addLayout(col, 1)
            c.addLayout(row)

        # 法律与联系
        c = self._card(lay, "联系与许可", "", "info")
        contact = QLabel(f"反馈邮箱：{CONTACT_EMAIL}    ·    更新说明与已知限制见仓库 README / Release 页面。")
        contact.setFont(font(11, 400))
        contact.setWordWrap(True)
        contact.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        c.addWidget(contact)
        lic = QLabel("本软件以 MIT 许可证发布。播放内核 libmpv / FFmpeg、libplacebo、Qt / PySide6 等第三方组件遵循各自许可证，"
                     "完整清单见安装目录 THIRD_PARTY_NOTICES.txt 与仓库中的 LICENSE。")
        lic.setFont(font(11, 400))
        lic.setWordWrap(True)
        lic.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        c.addWidget(lic)
        lay.addStretch(1)
        return page

    def _request_check_update(self) -> None:
        self._save_now()
        self.checkUpdateRequested.emit()
        self.accept()

    # ------------------------------------------------------------------ general actions
    def _choose_screenshot_dir(self) -> None:
        start = str(self.data.settings.get("screenshot_dir") or default_screenshot_dir())
        d = QFileDialog.getExistingDirectory(self, "选择截图保存目录", start)
        if d:
            self.data.settings["screenshot_dir"] = d
            self._saving_timer.start()
            self._reload_all()

    def _reset_screenshot_dir(self) -> None:
        self.data.settings["screenshot_dir"] = ""
        self._saving_timer.start()
        self._reload_all()

    def _open_default_apps(self) -> None:
        try:
            from ..win_assoc import open_default_apps_settings
            open_default_apps_settings()
        except Exception:
            pass

    def _on_assoc_toggled(self, _checked: bool = False) -> None:
        if self._muted:
            return
        selected = [ext for ext, cb in self._assoc_checks.items() if cb.isChecked()]
        self.data.settings["associations"] = selected
        self._refresh_assoc_ui(keep_checks=True)
        self._saving_timer.start()

    def _assoc_set_group(self, checks: list[QCheckBox], checked: bool) -> None:
        for cb in checks:
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)
        self._on_assoc_toggled()

    def _assoc_set_all(self, checked: bool) -> None:
        for cb in self._assoc_checks.values():
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)
        self._on_assoc_toggled()

    def _refresh_assoc_ui(self, keep_checks: bool = False) -> None:
        selected = set(str(e).lower() for e in (self.data.settings.get("associations") or []))
        if not keep_checks:
            for ext, cb in self._assoc_checks.items():
                cb.blockSignals(True)
                cb.setChecked(ext in selected)
                cb.blockSignals(False)
            selected = set(ext for ext, cb in self._assoc_checks.items() if cb.isChecked())
        a_total = len(self._assoc_audio_checks)
        v_total = len(self._assoc_video_checks)
        a_on = sum(1 for cb in self._assoc_audio_checks if cb.isChecked())
        v_on = sum(1 for cb in self._assoc_video_checks if cb.isChecked())
        total = a_total + v_total
        on = a_on + v_on
        self.assoc_count_label.setText(f"已关联 {on} / {total} 个格式")
        self.assoc_audio_count.setText(f"{a_on} / {a_total}")
        self.assoc_video_count.setText(f"{v_on} / {v_total}")
        for cb, flag in ((self.assoc_audio_all, a_on == a_total and a_total > 0),
                         (self.assoc_video_all, v_on == v_total and v_total > 0),
                         (self.assoc_all_cb, on == total and total > 0)):
            cb.blockSignals(True)
            cb.setChecked(flag)
            cb.blockSignals(False)

    # ------------------------------------------------------------------ reset / reload
    def _reset_all(self) -> None:
        self.data.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self._saving_timer.start()
        self._reload_all()

    def _reload_all(self) -> None:
        self._muted = True
        try:
            for loader in self._loaders:
                try:
                    loader()
                except Exception:
                    pass
            if hasattr(self, "_settings_eq") and getattr(self, "_settings_eq", None) is not None:
                self._settings_eq.set_values(self.data.settings.get("eq_bands") or [0, 0, 0, 0, 0])
        finally:
            self._muted = False

    def closeEvent(self, e):
        self._save_now()
        super().closeEvent(e)