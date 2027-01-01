"""Zero Player 应用入口：无边框主窗口、标题栏、播放器与主界面切换、设置、自动更新。"""
from __future__ import annotations

import copy
import logging
import os
import subprocess
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from PySide6.QtCore import (QEvent, QPoint, QSize, Qt, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QCursor, QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut)
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMenu, QMessageBox, QStackedWidget, QVBoxLayout, QWidget)

from . import (APP_BUILD, APP_NAME, APP_TITLE, APP_VERSION, APP_SLUG, GITEE_REPO, GITHUB_REPO)
from . import formats, paths, win_assoc
from .config import AppData
from .library import Library
from .updater import ReleaseInfo, UpdateChecker, is_newer, launch_installer_for_update

log = logging.getLogger("zero_player")


# --------------------------------------------------------------------------- title bar
class TitleBar(QWidget):
    """自绘标题栏：左侧品牌与「打开文件」，右侧三横线设置按钮 + 窗口控制按钮。"""

    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self._win = window
        self._drag_offset: QPoint | None = None
        self.setObjectName("appTitleBar")
        self.setFixedHeight(58)
        self.setStyleSheet("#appTitleBar { background: transparent; border: none; }")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._build()
        self._wire_view_state()

    def _wire_view_state(self) -> None:
        pass

    def _build(self) -> None:
        from .ui import icons, theme
        from .ui.theme import font
        from .ui.widgets import HoverTextButton, IconButton, PillButton

        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 0, 12, 0)
        lay.setSpacing(10)

        self.logo = QLabel(self)
        self.logo.setFixedSize(30, 30)
        mark = paths.assets_dir() / "logo_mark.png"
        if mark.is_file():
            self.logo.setPixmap(QPixmap(str(mark)).scaled(30, 30, Qt.AspectRatioMode.KeepAspectRatio,
                                                          Qt.TransformationMode.SmoothTransformation))
        lay.addWidget(self.logo)

        name = QLabel(APP_NAME, self)
        name.setFont(font(15, 700))
        name.setStyleSheet(f"color: {theme.TEXT}; background: transparent; letter-spacing: 0.3px;")
        lay.addWidget(name)

        ver = QLabel(f"v{APP_VERSION}", self)
        ver.setFont(font(10, 600))
        ver.setStyleSheet(
            f"color: {theme.ACCENT}; background: {theme.rgba(theme.ACCENT, 0.10)}; "
            f"border: 1px solid {theme.rgba(theme.ACCENT, 0.30)}; border-radius: 9px; padding: 0px 8px;"
        )
        ver.setFixedHeight(22)
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ver, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addSpacing(6)

        self.open_btn = PillButton("打开文件", icon="file_plus", kind="text", height=32, parent=self,
                                   font_size=12, icon_size=15, padding=10, tooltip="打开任意音视频文件 (Ctrl+O)")
        self.open_btn.clicked.connect(lambda: self._win.open_file_dialog(None))
        lay.addWidget(self.open_btn)

        self.home_btn = PillButton("返回主页", icon="back", kind="text", height=32, parent=self,
                                   font_size=12, icon_size=15, padding=10, tooltip="返回主界面 (Esc)")
        self.home_btn.clicked.connect(self._win.go_home_from_titlebar)
        self.home_btn.hide()
        lay.addWidget(self.home_btn)
        lay.addStretch(1)

        self.status_chip = QLabel("")
        self.status_chip.setFont(font(11, 500))
        self.status_chip.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        self.status_chip.hide()
        lay.addWidget(self.status_chip)
        lay.addSpacing(4)

        # 设置按钮：不再使用三横线图标，平时只显示齿轮，鼠标悬停时展开「设置」文字
        self.settings_btn = HoverTextButton("设置", "gear", 34, 18, parent=self, font_size=12)
        self.settings_btn.clicked.connect(self._win.open_settings)
        lay.addWidget(self.settings_btn)

        divider = QFrame(self)
        divider.setFixedSize(1, 20)
        divider.setStyleSheet(f"background: {theme.BORDER}; border: none;")
        lay.addSpacing(2)
        lay.addWidget(divider)
        lay.addSpacing(2)

        self.min_btn = IconButton("minimize", 34, 16, color=theme.TEXT_2, hover_color=theme.TEXT,
                                  hover_bg=theme.HOVER, radius=8, tooltip="最小化", parent=self)
        self.min_btn.clicked.connect(self._win.showMinimized)
        lay.addWidget(self.min_btn)
        self.max_btn = IconButton("maximize", 34, 15, color=theme.TEXT_2, hover_color=theme.TEXT,
                                  hover_bg=theme.HOVER, radius=8, tooltip="最大化 / 还原", parent=self)
        self.max_btn.clicked.connect(self._win.toggle_maximize)
        lay.addWidget(self.max_btn)
        self.close_btn = IconButton("close", 34, 16, color=theme.TEXT_2, hover_color=theme.WHITE,
                                    hover_bg=theme.rgba(theme.DANGER, 0.90), radius=8, tooltip="关闭", parent=self)
        self.close_btn.clicked.connect(self._win.close)
        lay.addWidget(self.close_btn)

    def set_maximized(self, value: bool) -> None:
        self.max_btn.set_icon("restore" if value else "maximize")
        self.max_btn.setToolTip("还原" if value else "最大化")

    def set_player_mode(self, in_player: bool) -> None:
        """播放页显示「返回主页」并隐藏顶栏设置入口（底部齿轮已提供设置）。"""
        self.home_btn.setVisible(bool(in_player))
        self.settings_btn.setVisible(not bool(in_player))

    def set_playing(self, playing: bool, name: str = "") -> None:
        if playing and name:
            self.status_chip.setText(f"正在播放  ·  {name}")
            self.status_chip.show()
        else:
            self.status_chip.hide()

    # 拖动与双击最大化
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            try:
                handle = self._win.windowHandle()
                if handle is not None and not self._win.isMaximized() and handle.startSystemMove():
                    self._drag_offset = None
                    return
            except Exception:
                pass
            self._drag_offset = e.globalPosition().toPoint() - self._win.frameGeometry().topLeft()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_offset is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            self._win.move(e.globalPosition().toPoint() - self._drag_offset)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_offset = None
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._win.toggle_maximize()
            e.accept()
            return
        super().mouseDoubleClickEvent(e)


# --------------------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    _updateCheckDone = Signal(object)
    _updateCheckFailed = Signal(str)

    def __init__(self, initial_file: str | None = None):
        super().__init__()
        # 无边框窗口：去掉 Windows 原生白色标题栏，只保留应用内自绘标题栏
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(QIcon(str(paths.assets_dir() / "zero_player.ico")))
        self.setMinimumSize(1024, 680)
        self.resize(1280, 800)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)

        self.data = AppData()
        self.library = Library(self.data, paths.covers_dir())
        self._fullscreen = False
        self._current_path: str | None = None
        self._update_checking = False
        self._manual_check = False
        self._manual_after_check = False
        self._dialog_depth = 0
        self._initial_file = initial_file
        self._pending_update_dialog = False
        self._manual_update_pending = False

        self._build_ui()
        self._wire()
        self._updateCheckDone.connect(self._on_update_checked)
        self._updateCheckFailed.connect(self._on_update_check_failed)
        self._refresh_home(generate_missing_covers=True)
        try:
            qApp = QApplication.instance()
            if qApp is not None:
                qApp.installEventFilter(self)
        except Exception:
            pass

    # ------------------------------------------------------------------ ui shell
    def _build_ui(self) -> None:
        from .ui import theme
        from .ui.home_view import HomeView
        from .ui.player_view import PlayerView

        root = QFrame(self)
        root.setObjectName("appRoot")
        root.setStyleSheet(
            f"#appRoot {{ background: {theme.BG}; border: 1px solid {theme.BORDER}; border-radius: 0px; }}"
        )
        self.setCentralWidget(root)
        self.root = root
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.title_bar = TitleBar(self)
        layout.addWidget(self.title_bar)

        self.stack = QStackedWidget(root)
        self.stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        self.stack.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        layout.addWidget(self.stack, 1)

        self.home_view = HomeView(self.library, self.stack)
        self.player = PlayerView(self.data, self.library, self.stack)
        self.stack.addWidget(self.home_view)
        self.stack.addWidget(self.player)
        self.stack.setCurrentWidget(self.home_view)

        # 全局快捷键
        self._sc_open = QShortcut(QKeySequence("Ctrl+O"), self)
        self._sc_open.setContext(Qt.ShortcutContext.WindowShortcut)
        self._sc_open.activated.connect(lambda: self.open_file_dialog(None))
        self._sc_settings = QShortcut(QKeySequence("Ctrl+,"), self)
        self._sc_settings.setContext(Qt.ShortcutContext.WindowShortcut)
        self._sc_settings.activated.connect(self.open_settings)
        self._sc_escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._sc_escape.setContext(Qt.ShortcutContext.WindowShortcut)
        self._sc_escape.activated.connect(self._on_escape)

    def _wire(self) -> None:
        self.home_view.openAudioRequested.connect(lambda: self.open_file_dialog("audio"))
        self.home_view.openVideoRequested.connect(lambda: self.open_file_dialog("video"))
        self.home_view.playRecordRequested.connect(self._on_play_record)
        self.home_view.clearRequested.connect(self._on_clear_requested)
        self.home_view.removeRecordRequested.connect(self._on_remove_record)
        self.home_view.cardContextRequested.connect(self._on_card_context)

        self.player.requestHome.connect(self._on_request_home)
        self.player.requestFullscreen.connect(self.toggle_fullscreen)
        self.player.requestOpenFile.connect(lambda: self.open_file_dialog(None))
        self.player.settingsRequested.connect(self.open_settings)
        self.player.libraryChanged.connect(self._on_library_changed)
        self.player.coverGenerated.connect(self._on_cover_generated)

    # ------------------------------------------------------------------ home
    def _refresh_home(self, generate_missing_covers: bool = False) -> None:
        try:
            self.home_view.refresh(generate_missing_covers=generate_missing_covers)
        except Exception:
            log.exception("刷新主界面失败")

    def _on_play_record(self, kind: str, rec: object) -> None:
        if not isinstance(rec, dict):
            return
        path = str(rec.get("path") or "")
        if not path:
            return
        if not Path(path).is_file():
            QMessageBox.warning(self, APP_TITLE, f"文件不存在或已被移动：\n{path}\n\n将保留该记录，可从右键菜单中移除。")
            return
        self.open_path(path, kind=kind)

    def _on_clear_requested(self, kind: str) -> None:
        from .ui.dialogs import ConfirmDialog

        is_audio = kind == "audio"
        records = self.data.recent_audio if is_audio else self.data.recent_video
        if not records:
            return
        label = "音频" if is_audio else "视频"
        ok = ConfirmDialog.ask(
            self,
            f"清空最近{label}记录？",
            f"将从主界面移除全部 {len(records)} 条{label}记录，但不会删除磁盘上的文件。\n清空后再次打开这些文件会重新加入最近记录。",
            confirm_text="清空记录",
            danger=True,
        )
        if ok:
            self.library.clear(kind)
            self._refresh_home(generate_missing_covers=False)

    def _on_remove_record(self, kind: str, rec: object) -> None:
        if isinstance(rec, dict):
            self.library.remove(kind, str(rec.get("path") or rec.get("id") or ""))
            self._refresh_home(generate_missing_covers=False)

    def _on_card_context(self, kind: str, rec: object, global_pos: object) -> None:
        from .ui import theme
        from .ui.theme import font

        if not isinstance(rec, dict):
            return
        path = str(rec.get("path") or "")
        menu = QMenu(self)
        menu.setFont(font(12, 500))
        act_play = menu.addAction("▶  播放")
        act_folder = menu.addAction("打开文件所在位置")
        menu.addSeparator()
        act_remove = menu.addAction("从最近记录移除")
        pos = global_pos if isinstance(global_pos, QPoint) else QCursor.pos()
        chosen = menu.exec(pos)
        if chosen is act_play and path:
            self.open_path(path, kind=kind)
        elif chosen is act_folder and path:
            self.reveal_in_folder(path)
        elif chosen is act_remove:
            self._on_remove_record(kind, rec)

    def _on_cover_generated(self, path: str, cover: str) -> None:
        if self.stack.currentWidget() is self.home_view:
            self._refresh_home(generate_missing_covers=False)

    def _on_library_changed(self) -> None:
        if self.stack.currentWidget() is self.home_view:
            self._refresh_home(generate_missing_covers=False)

    def _refresh_titlebar(self) -> None:
        in_player = self.stack.currentWidget() is self.player
        self.title_bar.set_player_mode(in_player)
        if in_player and self._current_path:
            self.title_bar.set_playing(True, Path(self._current_path).name)
        else:
            self.title_bar.set_playing(False)

    def go_home_from_titlebar(self) -> None:
        """顶栏「返回主页」按钮：播放页正常保存进度后返回，其余情况直接回主页。"""
        if self.stack.currentWidget() is self.player:
            try:
                self.player._go_home()
                return
            except Exception:
                self._on_request_home()
        else:
            self._on_request_home()

    # ------------------------------------------------------------------ open / play
    def open_file_dialog(self, kind: str | None = None) -> None:
        if kind == "audio":
            title = "打开音频"
            flt = "音频文件 (" + " ".join(f"*.{e}" for e in formats.AUDIO_EXTENSIONS) + ");;所有文件 (*)"
        elif kind == "video":
            title = "打开视频"
            flt = "视频文件 (" + " ".join(f"*.{e}" for e in formats.VIDEO_EXTENSIONS) + ");;所有文件 (*)"
        else:
            title = "打开音视频文件"
            flt = formats.MEDIA_FILTER
        start_dir = ""
        if self._current_path and Path(self._current_path).parent.is_dir():
            start_dir = str(Path(self._current_path).parent)
        elif self.data.recent_audio or self.data.recent_video:
            rec = (self.data.recent_audio[-1:] or self.data.recent_video[-1:])[0]
            p = Path(str(rec.get("path") or ""))
            if p.parent.is_dir():
                start_dir = str(p.parent)
        if not start_dir:
            start_dir = str(Path.home())
        file_path, _ = QFileDialog.getOpenFileName(self, title, start_dir, flt)
        if file_path:
            self.open_path(file_path, kind=kind)

    def open_path(self, path: str, kind: str | None = None) -> bool:
        target = str(Path(path).expanduser())
        if not Path(target).is_file():
            QMessageBox.warning(self, APP_TITLE, f"找不到该文件：\n{target}")
            return False
        self._current_path = str(Path(target).resolve())
        if self._fullscreen:
            self._set_fullscreen(False)
        self.stack.setCurrentWidget(self.player)
        self.player.show()
        self._refresh_titlebar()
        self.player.setFocus(Qt.FocusReason.OtherFocusReason)
        ok = self.player.open_media(self._current_path, kind=kind)
        self._refresh_titlebar()
        return ok

    def _on_request_home(self) -> None:
        # PlayerView._go_home 已保存进度并停止播放；这里切回主界面并刷新记录
        try:
            self.data.save()
        except Exception:
            pass
        self.stack.setCurrentWidget(self.home_view)
        self._current_path = None
        self._refresh_titlebar()
        self._refresh_home(generate_missing_covers=True)
        self.home_view.setFocus(Qt.FocusReason.OtherFocusReason)

    # ------------------------------------------------------------------ fullscreen / window
    def toggle_maximize(self) -> None:
        if self._fullscreen:
            return
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        QTimer.singleShot(0, lambda: self.title_bar.set_maximized(self.isMaximized()))

    def _set_fullscreen(self, value: bool) -> None:
        value = bool(value)
        if self._fullscreen == value:
            return
        self._fullscreen = value
        if value:
            self.title_bar.hide()
            self.showFullScreen()
        else:
            self.showNormal()
            self.title_bar.show()
            self.title_bar.set_maximized(self.isMaximized())
        try:
            self.player.set_fullscreen_state(value)
        except Exception:
            pass

    def toggle_fullscreen(self) -> None:
        if self.stack.currentWidget() is not self.player:
            return
        self._set_fullscreen(not self._fullscreen)

    def _on_escape(self) -> None:
        if self._fullscreen:
            self._set_fullscreen(False)
            return
        if self.stack.currentWidget() is self.player and self.player.isVisible():
            try:
                self.player._go_home()
            except Exception:
                self._on_request_home()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange:
            try:
                self.title_bar.set_maximized(self.isMaximized())
            except Exception:
                pass

    # 无边框窗口边缘拖拽调整大小（Windows / X11 均可）
    def eventFilter(self, watched, event):
        try:
            et = event.type()
            if et == QEvent.Type.MouseButtonPress and isinstance(watched, QWidget) \
                    and watched.window() is self and event.button() == Qt.MouseButton.LeftButton:
                if not self.isMaximized() and not self._fullscreen:
                    p = self.mapFromGlobal(event.globalPosition().toPoint())
                    if self.rect().contains(p):
                        m = 6
                        edges = Qt.Edge(0)
                        if p.x() <= m:
                            edges |= Qt.Edge.LeftEdge
                        elif p.x() >= self.width() - m:
                            edges |= Qt.Edge.RightEdge
                        if p.y() <= m:
                            edges |= Qt.Edge.TopEdge
                        elif p.y() >= self.height() - m:
                            edges |= Qt.Edge.BottomEdge
                        if edges:
                            handle = self.windowHandle()
                            if handle is not None and handle.startSystemResize(edges):
                                return True
        except Exception:
            pass
        return False

    # ------------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md is not None and md.hasUrls():
            for url in md.urls():
                if url.isLocalFile() and Path(url.toLocalFile()).is_file():
                    e.acceptProposedAction()
                    return
        e.ignore()

    def dropEvent(self, e):
        md = e.mimeData()
        if md is not None and md.hasUrls():
            for url in md.urls():
                if url.isLocalFile():
                    p = Path(url.toLocalFile())
                    if p.is_file():
                        e.acceptProposedAction()
                        self.open_path(str(p))
                        return
        e.ignore()

    # ------------------------------------------------------------------ settings
    def open_settings(self) -> None:
        from .ui.settings_dialog import SettingsDialog

        old = copy.deepcopy(self.data.settings)
        try:
            self.player.begin_settings_dialog()
        except Exception:
            pass
        self._manual_update_pending = False
        dlg = SettingsDialog(self.data, controller=getattr(self.player, "controller", None), parent=self)
        dlg.checkUpdateRequested.connect(self._mark_manual_update)
        try:
            dlg.exec()
        finally:
            try:
                self.data.save()
            except Exception:
                log.exception("保存设置失败")
            try:
                self.player.apply_updated_settings(old, self.data.settings)
            except Exception:
                log.exception("应用设置失败")
        self._apply_associations_if_needed(old.get("associations") or [], self.data.settings.get("associations") or [])
        if self.stack.currentWidget() is self.home_view:
            self._refresh_home(generate_missing_covers=False)
        if self._manual_update_pending:
            self._manual_update_pending = False
            QTimer.singleShot(120, lambda: self.check_for_updates(manual=True))

    def _mark_manual_update(self) -> None:
        self._manual_update_pending = True

    def _apply_associations_if_needed(self, old_list: Any, new_list: Any) -> None:
        try:
            old_set = {str(e).lower() for e in (old_list or [])}
            new_set = {str(e).lower() for e in (new_list or [])}
        except Exception:
            return
        if old_set == new_set:
            return
        self._register_file_associations(quiet=False)

    def _register_file_associations(self, quiet: bool = True) -> None:
        if os.name != "nt" or not getattr(sys, "frozen", False):
            log.info("非 Windows 安装版环境，跳过文件关联注册（选中 %d 个格式）",
                     len(self.data.settings.get("associations") or []))
            return
        try:
            res = win_assoc.register_associations(self.data.settings.get("associations") or [],
                                                  exe_path=sys.executable)
            log.info("文件关联注册结果: %s", {k: v for k, v in res.items() if k != "error"} | {"error": bool(res.get("error"))})
            if not res.get("ok") and not quiet:
                QMessageBox.warning(self, APP_TITLE, "写入文件关联时出现错误：\n" + str(res.get("error") or "未知错误"))
        except Exception as e:
            log.exception("文件关联注册失败")
            if not quiet:
                QMessageBox.warning(self, APP_TITLE, f"写入文件关联失败：\n{e}")

    # ------------------------------------------------------------------ auto update
    def _start_auto_update_check(self) -> None:
        if os.environ.get("ZERO_PLAYER_DISABLE_UPDATE") == "1":
            return
        if bool(self.data.settings.get("check_updates_on_start", True)):
            QTimer.singleShot(1300, lambda: self.check_for_updates(manual=False))

    def check_for_updates(self, manual: bool = False) -> None:
        if self._update_checking:
            if manual:
                self._manual_after_check = True
            return
        if not manual and (os.environ.get("ZERO_PLAYER_DISABLE_UPDATE") == "1"
                           or not bool(self.data.settings.get("check_updates_on_start", True))):
            return
        self._update_checking = True
        self._manual_check = bool(manual)
        checker = UpdateChecker()

        def worker() -> None:
            try:
                release = checker.check()
                self._updateCheckDone.emit(release)
            except Exception as e:
                parts = [str(e)]
                if checker.last_errors:
                    parts.append(" | ".join(checker.last_errors))
                self._updateCheckFailed.emit("\n".join(parts))

        threading.Thread(target=worker, daemon=True, name="ZeroPlayerUpdateCheck").start()

    def _finish_update_check(self, manual: bool) -> None:
        self._update_checking = False
        self._manual_check = False

    def _on_update_checked(self, release: object) -> None:
        manual = self._manual_check
        self._finish_update_check(manual)
        pending_manual = self._manual_after_check
        self._manual_after_check = False
        if isinstance(release, ReleaseInfo) and release.version and is_newer(release.version, APP_VERSION):
            QTimer.singleShot(0, lambda r=release: self._show_update_dialog(r))
            return
        if manual:
            from .ui.dialogs import ConfirmDialog
            ConfirmDialog(
                "检查更新",
                f"当前已是最新版本 v{APP_VERSION}。\n\n更新通道：Gitee 优先，GitHub 备用；如发现新版本会在此处展示更新内容并支持一键下载。",
                confirm_text="知道了", cancel_text="", parent=self,
            ).exec()
        if pending_manual:
            QTimer.singleShot(60, lambda: self.check_for_updates(manual=True))

    def _on_update_check_failed(self, message: str) -> None:
        manual = self._manual_check
        self._finish_update_check(manual)
        pending_manual = self._manual_after_check
        self._manual_after_check = False
        log.warning("检查更新失败: %s", message)
        if manual:
            from .ui.dialogs import ConfirmDialog
            short = message if len(message) <= 700 else message[:700] + "…"
            ConfirmDialog(
                "检查更新失败",
                f"无法连接更新服务器，请检查网络后重试。\n\n{short}",
                confirm_text="知道了", cancel_text="", parent=self,
            ).exec()
        if pending_manual:
            QTimer.singleShot(60, lambda: self.check_for_updates(manual=True))

    def _show_update_dialog(self, release: ReleaseInfo) -> None:
        from .ui.dialogs import UpdateDialog

        dlg = UpdateDialog(release, parent=self)
        dlg.installRequested.connect(self._install_update)
        in_player = self.stack.currentWidget() is self.player
        old = copy.deepcopy(self.data.settings)
        if in_player:
            try:
                self.player.begin_settings_dialog()
            except Exception:
                pass
        try:
            dlg.exec()
        finally:
            if in_player:
                try:
                    self.player.apply_updated_settings(old, self.data.settings)
                except Exception:
                    pass

    def _install_update(self, installer_path: str) -> None:
        if launch_installer_for_update(installer_path):
            log.info("启动更新安装程序: %s", installer_path)
            try:
                self.data.save()
            except Exception:
                pass
            try:
                self.player.shutdown()
            except Exception:
                pass
            QTimer.singleShot(250, QApplication.instance().quit)
            return
        from .ui.dialogs import ConfirmDialog
        ConfirmDialog(
            "更新安装包已下载",
            f"安装包已保存到：\n{installer_path}\n\n当前环境无法自动启动安装程序（仅 Windows 安装版支持静默覆盖更新），请手动运行该文件完成安装。",
            confirm_text="知道了", cancel_text="", parent=self,
        ).exec()

    # ------------------------------------------------------------------ misc helpers
    def reveal_in_folder(self, path: str) -> None:
        p = Path(path)
        try:
            if os.name == "nt" and p.exists():
                subprocess.Popen(["explorer", "/select,", str(p)])
                return
        except Exception:
            pass
        folder = p.parent if p.parent.exists() else p
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # ------------------------------------------------------------------ lifecycle
    def showEvent(self, e):
        super().showEvent(e)
        if self._initial_file:
            target = self._initial_file
            self._initial_file = None
            QTimer.singleShot(60, lambda: self.open_path(target))

    def closeEvent(self, e):
        try:
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self)
        except Exception:
            pass
        try:
            self.player.shutdown()
        except Exception:
            log.exception("关闭播放器失败")
        try:
            self.data.save()
        except Exception:
            pass
        super().closeEvent(e)


# --------------------------------------------------------------------------- app bootstrap
def _setup_logging() -> None:
    try:
        logs = paths.logs_dir()
        logs.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(logs / "zero_player.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        root = logging.getLogger()
        root.setLevel(logging.INFO)
        root.addHandler(handler)
    except Exception:
        pass


def _windows_app_id() -> None:
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{APP_NAME}.{APP_SLUG}.{APP_VERSION}")
        except Exception:
            pass


def create_application(argv: list[str] | None = None) -> QApplication:
    _setup_logging()
    _windows_app_id()
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_TITLE)
    app.setOrganizationName("zeroapp")
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(QIcon(str(paths.assets_dir() / "zero_player.ico")))
    try:
        from .ui import theme
        theme.set_scheme()
        theme.make_check_icon()
        app.setStyleSheet(theme.build_qss())
    except Exception:
        log.exception("加载主题失败")
    return app


def run(argv: list[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    app = create_application(args)
    media_args = [a for a in args[1:] if a and not a.startswith("-") and Path(a).is_file()]
    initial = media_args[0] if media_args else None

    window = MainWindow(initial_file=initial)
    window.show()
    if not initial:
        window._refresh_home(generate_missing_covers=True)
    window._register_file_associations(quiet=True)
    window._start_auto_update_check()

    def _excepthook(exc_type, exc, tb):
        log.error("未捕获异常", exc_info=(exc_type, exc, tb))
        try:
            sys.__excepthook__(exc_type, exc, tb)
        except Exception:
            pass

    sys.excepthook = _excepthook
    return app.exec()


__all__ = ["MainWindow", "TitleBar", "create_application", "run"]