"""更新提示、确认弹窗等对话框。"""
from __future__ import annotations

import html
import re
import threading
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QColor
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, APP_VERSION, APP_TITLE
from ..updater import ReleaseInfo, UpdateCancelled, UpdateChecker, UpdateError
from . import icons, theme
from .theme import font
from .widgets import HLine, IconButton, LinkButton, ModalDialog, PillButton


def format_size(num: int) -> str:
    try:
        n = float(num)
    except Exception:
        return "未知大小"
    if n <= 0:
        return "未知大小"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024.0
    return f"{n:.1f} GB"


def notes_to_html(body: str) -> str:
    """把 Release 的 Markdown 文本转成简洁的富文本（颜色随系统主题）。"""
    text = (body or "").strip()
    muted, title_c, body_c, accent = theme.MUTED, theme.TEXT, theme.TEXT_2, theme.ACCENT
    empty = f"<p style='color:{muted};'>本次更新包含问题修复与体验优化。</p>"
    if not text:
        return empty
    lines_out: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            lines_out.append("<div style='height:5px;'></div>")
            continue
        if stripped.startswith("```"):
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if heading:
            t = html.escape(heading.group(2).replace("**", "").replace("`", ""))
            lines_out.append(
                f"<p style='margin:6px 0 3px 0;color:{title_c};font-size:13px;font-weight:700;'>{t}</p>"
            )
            continue
        bullet = re.match(r"^[-*+]\s+(.*)$", stripped)
        if bullet:
            content = _inline_md(bullet.group(1))
            lines_out.append(
                f"<p style='margin:2px 0;color:{body_c};font-size:12px;line-height:1.55;'>"
                f"<span style='color:{accent};'>•</span>&nbsp; {content}</p>"
            )
            continue
        num = re.match(r"^(\d+)[.)]\s+(.*)$", stripped)
        if num:
            content = _inline_md(num.group(2))
            lines_out.append(
                f"<p style='margin:2px 0;color:{body_c};font-size:12px;line-height:1.55;'>"
                f"<span style='color:{accent};'>{num.group(1)}.</span>&nbsp; {content}</p>"
            )
            continue
        lines_out.append(
            f"<p style='margin:2px 0;color:{body_c};font-size:12px;line-height:1.55;'>{_inline_md(stripped)}</p>"
        )
    return "".join(lines_out) or empty


def _inline_md(text: str) -> str:
    s = html.escape(text)
    s = re.sub(r"\*\*(.+?)\*\*", rf"<b style='color:{theme.TEXT};'>\1</b>", s)
    s = re.sub(r"`(.+?)`", rf"<span style='color:{theme.ACCENT};'>\1</span>", s)
    s = re.sub(r"\[(.+?)\]\((https?://[^)]+)\)", rf"<a style='color:{theme.ACCENT};' href='\2'>\1</a>", s)
    return s


class UpdateDialog(ModalDialog):
    """发现新版本提示：展示版本号与更新说明，立即下载（Gitee 优先 → GitHub 兜底）。"""

    installRequested = Signal(str)
    _downloadProgress = Signal(int, int, str)
    _downloadDone = Signal(str)
    _downloadFailed = Signal(str, bool)

    def __init__(self, release: ReleaseInfo, checker: UpdateChecker | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent, width=592, height=560, modal=True)
        self.release = release
        self.checker = checker or UpdateChecker(current_version=APP_VERSION)
        self._busy = False
        self._cancel_event = threading.Event()
        self._finished = False
        self._build()
        self._downloadProgress.connect(self._on_progress)
        self._downloadDone.connect(self._on_done)
        self._downloadFailed.connect(self._on_failed)

    def _build(self) -> None:
        # 顶部
        top = QHBoxLayout()
        top.setSpacing(12)
        badge = QLabel()
        badge.setFixedSize(42, 42)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background: {theme.ACCENT_BG}; border: 1px solid {theme.ACCENT_BORDER}; border-radius: 21px;"
        )
        badge.setPixmap(icons.icon_pixmap("download", theme.ACCENT, 21))
        top.addWidget(badge)
        col = QVBoxLayout()
        col.setSpacing(2)
        title = QLabel(f"发现新版本 {self.release.tag}")
        title.setFont(font(19, 700))
        title.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        sub = QLabel(f"当前版本 v{APP_VERSION}  →  最新版本 {self.release.tag}"
                     + (f"  ·  {self.release.discovered_from}" if self.release.discovered_from else ""))
        sub.setFont(font(12, 500))
        sub.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        col.addWidget(title)
        col.addWidget(sub)
        top.addLayout(col, 1)
        close_btn = IconButton("close", 34, 17, color=theme.MUTED, hover_color=theme.TEXT,
                               hover_bg=theme.HOVER, radius=17, tooltip="稍后再说", parent=self)
        close_btn.clicked.connect(self._on_close_clicked)
        top.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignTop)
        self.root.addLayout(top)

        # 元信息
        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        asset = self.release.asset
        chips = []
        if self.release.published_at:
            chips.append(("发布时间", str(self.release.published_at)[:10]))
        if asset is not None:
            chips.append(("安装包", f"{asset.name}  ·  {format_size(asset.size)}"))
        for k, v in chips:
            chip = QLabel(f"{k}：{v}")
            chip.setFont(font(11, 500))
            chip.setStyleSheet(
                f"color: {theme.TEXT_2}; background: {theme.SURFACE_SOFT}; "
                f"border: 1px solid {theme.BORDER}; border-radius: 8px; padding: 5px 10px;"
            )
            chip.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            meta_row.addWidget(chip)
        meta_row.addStretch(1)
        self.root.addLayout(meta_row)

        # 更新内容
        lbl_row = QHBoxLayout()
        lbl = QLabel("更新内容")
        lbl.setFont(font(13, 700))
        lbl.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        lbl_row.addWidget(lbl)
        lbl_row.addStretch(1)
        src = QLabel("Gitee 优先下载 · 失败自动切换 GitHub")
        src.setFont(font(11, 400))
        src.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        lbl_row.addWidget(src)
        self.root.addLayout(lbl_row)

        notes_box = QFrame(self)
        notes_box.setStyleSheet(
            f"#notesBox {{ background: {theme.SURFACE_SOFT}; border: 1px solid {theme.BORDER}; border-radius: 12px; }}"
        )
        notes_box.setObjectName("notesBox")
        nb = QVBoxLayout(notes_box)
        nb.setContentsMargins(6, 6, 6, 6)
        self.notes_scroll = QScrollArea(notes_box)
        self.notes_scroll.setWidgetResizable(True)
        self.notes_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.notes_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.notes_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.notes_scroll.viewport().setStyleSheet("background: transparent;")
        self.notes_label = QLabel(self)
        self.notes_label.setTextFormat(Qt.TextFormat.RichText)
        self.notes_label.setWordWrap(True)
        self.notes_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.notes_label.setOpenExternalLinks(True)
        self.notes_label.setText(notes_to_html(self.release.notes))
        self.notes_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.notes_label.setContentsMargins(10, 8, 10, 8)
        self.notes_label.setStyleSheet("background: transparent;")
        self.notes_scroll.setWidget(self.notes_label)
        nb.addWidget(self.notes_scroll)
        self.root.addWidget(notes_box, 1)

        # 进度区
        self.progress_wrap = QWidget(self)
        self.progress_wrap.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        pw = QVBoxLayout(self.progress_wrap)
        pw.setContentsMargins(0, 2, 0, 0)
        pw.setSpacing(6)
        line = QHBoxLayout()
        self.status_label = QLabel("准备下载…")
        self.status_label.setFont(font(12, 500))
        self.status_label.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent;")
        line.addWidget(self.status_label, 1)
        self.percent_label = QLabel("0%")
        self.percent_label.setFont(font(12, 700))
        self.percent_label.setStyleSheet(f"color: {theme.ACCENT}; background: transparent;")
        line.addWidget(self.percent_label, 0, Qt.AlignmentFlag.AlignRight)
        pw.addLayout(line)
        self.progress = QProgressBar(self.progress_wrap)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.progress.setStyleSheet(
            f"QProgressBar {{ background: {theme.SURFACE_3}; border: none; border-radius: 4px; }}"
            f"QProgressBar::chunk {{ border-radius: 4px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 {theme.ACCENT_2}, stop:1 {theme.ACCENT}); }}"
        )
        pw.addWidget(self.progress)
        self.progress_wrap.hide()
        self.root.addWidget(self.progress_wrap)

        self.error_label = QLabel("")
        self.error_label.setFont(font(11, 500))
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(f"color: {theme.DANGER}; background: transparent;")
        self.error_label.hide()
        self.root.addWidget(self.error_label)

        self.root.addWidget(HLine(theme.BORDER, self))

        # 底部按钮
        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.note_label = QLabel("更新过程会保留您的设置与最近播放记录")
        self.note_label.setFont(font(11, 400))
        self.note_label.setStyleSheet(f"color: {theme.MUTED}; background: transparent;")
        footer.addWidget(self.note_label)
        footer.addStretch(1)
        self.secondary_btn = PillButton("暂不更新", kind="surface", height=38, min_width=104, parent=self)
        self.secondary_btn.clicked.connect(self._on_close_clicked)
        footer.addWidget(self.secondary_btn)
        has_asset = self.release.asset is not None and bool(self.release.asset.urls())
        self.primary_btn = PillButton("立即下载", icon="download", kind="primary", height=38, min_width=122,
                                      parent=self, icon_size=15, padding=14)
        self.primary_btn.clicked.connect(self._start_download)
        footer.addWidget(self.primary_btn)
        self.root.addLayout(footer)

        if not has_asset:
            self.primary_btn.setVisible(False)
            self.error_label.setText("该版本没有可用的安装包资产，请前往仓库 Release 页面手动下载。")
            self.error_label.show()

    # ------------------------------------------------------------------ actions
    def _on_close_clicked(self) -> None:
        if self._busy:
            self._cancel_event.set()
            self.status_label.setText("正在取消下载…")
            return
        self.reject()

    def _start_download(self) -> None:
        if self._busy or self.release.asset is None:
            return
        self._busy = True
        self._finished = False
        self._cancel_event.clear()
        self.error_label.hide()
        self.progress_wrap.show()
        self.progress.setValue(0)
        self.percent_label.setText("0%")
        self.status_label.setText("正在连接下载源…")
        self.primary_btn.setText("下载中…")
        self.secondary_btn.setText("取消下载")
        self.note_label.setText("优先 Gitee，失败后自动切换 GitHub")

        def worker() -> None:
            try:
                path = self.checker.download(
                    self.release,
                    progress=lambda got, total, label: self._emit_progress(got, total, label),
                    cancelled=self._cancel_event.is_set,
                )
                self._emit_done(str(path))
            except UpdateCancelled:
                self._emit_failed("已取消下载。", True)
            except UpdateError as e:
                self._emit_failed(str(e), False)
            except Exception as e:  # pragma: no cover - 网络/磁盘异常兜底
                self._emit_failed(f"下载失败：{e}", False)

        threading.Thread(target=worker, daemon=True, name="ZeroPlayerUpdateDownload").start()

    def _emit_progress(self, got: int, total: int, label: str) -> None:
        try:
            self._downloadProgress.emit(int(got), int(total), str(label))
        except Exception:
            pass

    def _emit_done(self, path: str) -> None:
        try:
            self._downloadDone.emit(path)
        except Exception:
            pass

    def _emit_failed(self, message: str, cancelled: bool) -> None:
        try:
            self._downloadFailed.emit(message, cancelled)
        except Exception:
            pass

    def _on_progress(self, got: int, total: int, label: str) -> None:
        if not self._busy:
            return
        if total > 0:
            pct = max(0, min(100, int(got * 100 / total)))
            self.progress.setValue(pct)
            self.percent_label.setText(f"{pct}%")
            self.status_label.setText(f"正在从 {label} 下载  ·  {format_size(got)} / {format_size(total)}")
        else:
            self.status_label.setText(f"正在从 {label} 下载  ·  {format_size(got)}")

    def _on_done(self, path: str) -> None:
        self._busy = False
        self._finished = True
        self.progress.setValue(100)
        self.percent_label.setText("100%")
        self.status_label.setText("下载完成，正在启动安装程序并自动重启…")
        self.secondary_btn.setVisible(False)
        self.primary_btn.setText("正在安装…")
        self.note_label.setText("安装包已校验完成，Zero Player 将自动关闭并完成更新")
        QTimer.singleShot(700, lambda p=path: self._emit_install(p))

    def _emit_install(self, path: str) -> None:
        if self._finished:
            self.installRequested.emit(path)

    def _on_failed(self, message: str, cancelled: bool) -> None:
        self._busy = False
        self.progress_wrap.hide()
        self.error_label.setText(message)
        self.error_label.show()
        self.primary_btn.setText("重试下载")
        self.secondary_btn.setText("暂不更新")
        self.note_label.setText("下载失败时可重试；仍会优先使用 Gitee，再尝试 GitHub")

    def reject(self) -> None:
        if self._busy:
            self._cancel_event.set()
            return
        super().reject()

    def closeEvent(self, e):
        if self._busy:
            self._cancel_event.set()
        super().closeEvent(e)


class ConfirmDialog(ModalDialog):
    """通用确认弹窗。"""

    def __init__(self, title: str, message: str, confirm_text: str = "确定", cancel_text: str = "取消",
                 danger: bool = False, parent: QWidget | None = None):
        super().__init__(parent, width=440, height=236, modal=True)
        self.root.setContentsMargins(24, 22, 24, 20)
        self.root.setSpacing(12)
        t = QLabel(title)
        t.setFont(font(17, 700))
        t.setStyleSheet(f"color: {theme.TEXT}; background: transparent;")
        self.root.addWidget(t)
        msg = QLabel(message)
        msg.setFont(font(13, 400))
        msg.setWordWrap(True)
        msg.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        msg.setStyleSheet(f"color: {theme.TEXT_2}; background: transparent; line-height: 1.5;")
        self.root.addWidget(msg, 1)
        self.root.addWidget(HLine(theme.BORDER, self))
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch(1)
        if cancel_text:
            cancel = PillButton(cancel_text, kind="ghost", height=36, min_width=88, parent=self)
            cancel.clicked.connect(self.reject)
            row.addWidget(cancel)
        ok = PillButton(confirm_text, kind="danger" if danger else "primary", height=36, min_width=98, parent=self)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        self.root.addLayout(row)

    @classmethod
    def ask(cls, parent: QWidget | None, title: str, message: str, confirm_text: str = "确定",
            cancel_text: str = "取消", danger: bool = False) -> bool:
        dlg = cls(title, message, confirm_text=confirm_text, cancel_text=cancel_text, danger=danger, parent=parent)
        return dlg.exec() == QDialog.DialogCode.Accepted