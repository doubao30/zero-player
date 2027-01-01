"""播放页：把 libmpv 画面、音频歌词页、控制栏、悬浮预览与弹层组织在一起。"""
from __future__ import annotations

import io
import os
import random
import re
import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import (QEvent, QParallelAnimationGroup, QPoint, QRect, QRectF, QSize, Qt, QTimer,
                            QPropertyAnimation, Signal)
from PySide6.QtGui import (QColor, QCursor, QFontMetrics, QImage, QKeySequence, QPainter, QPixmap,
                           QShortcut)
from PySide6.QtWidgets import (QApplication, QFileDialog, QGraphicsOpacityEffect, QMenu, QWidget)

from .. import formats
from ..config import AppData
from ..library import Library
from ..lrc import Lyrics, format_time
from ..media import (AudioInfo, dominant_colors, extract_video_image, find_video_poster, make_video_cover, probe_video,
                     read_audio_info, resolve_audio_lyrics, audio_tech_bits)
from ..mpv_lib import MpvLibController, format_speed, sub_pos_from_margin
from ..paths import resolve_screenshot_dir
from ..playmode import normalize_play_mode, play_mode_label
from ..windows_integration import WindowsTaskbar
from . import icons, theme
from .player_popups import (AdjustPopup, PlayModePopup, PlaylistPopup, SpeedPopup, VolumePopup, position_popup_above)
from .player_widgets import (AudioView, ControlBar, PlayerTopBar, ScreenshotSideButton, TimelinePreview,
                             VideoSurface)
from .widgets import Toast


def _natural_key(name: str) -> list[Any]:
    parts = re.split(r"(\d+)", name.lower())
    return [int(p) if p.isdigit() else p for p in parts]


def _pretty_codec(codec: str) -> str:
    c = (codec or "").lower()
    if c in ("hevc", "h265", "h.265"):
        return "HEVC"
    if c in ("h264", "avc", "h.264"):
        return "H.264"
    if c in ("av1", "av01"):
        return "AV1"
    if c in ("vp9", "vp09"):
        return "VP9"
    if c in ("vp8",):
        return "VP8"
    if c in ("mpeg2video",):
        return "MPEG-2"
    if c in ("vc1",):
        return "VC-1"
    return (codec or "").upper()


class PlayerView(QWidget):
    requestHome = Signal()
    requestFullscreen = Signal()
    requestOpenFile = Signal()
    settingsRequested = Signal()
    libraryChanged = Signal()
    coverGenerated = Signal(str, str)
    thumbnailReady = Signal(int, float, bytes)
    taskbarCoverReady = Signal(str, bytes)

    def __init__(self, data: AppData, library: Library, parent: QWidget | None = None):
        super().__init__(parent)
        self.data = data
        self.library = library
        self.settings: dict[str, Any] = data.settings
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

        # 状态
        self._active = False
        self._kind: str | None = None
        self._current_path = ""
        self._current_rec: dict[str, Any] | None = None
        self._playlist: list[dict[str, Any]] = []
        self._playlist_index = 0
        self._playlist_source = ""
        self._duration = 0.0
        self._time_pos = 0.0
        self._speed = 1.0
        self._ended = False
        self._fullscreen = False
        self._auto_hide_default = True
        self._controls_visible = False
        self._open_popup: QWidget | None = None
        self._dialog_depth = 0
        self._pending_resume = 0.0
        self._audio_info: AudioInfo | None = None
        self._video_info: Any = None
        self._lyrics: Lyrics | None = None
        self._quality_badge = ""
        self._sub_toast_shown = False
        self._hover_time: float | None = None
        self._preview_pixmap = QPixmap()
        self._screenshot_path = ""
        self._sub_state = True
        self._top_title = ""
        self._top_badge = ""

        # 缩略图缓存
        self._thumb_cache: dict[float, QPixmap] = {}
        self._thumb_pending: float | None = None
        self._last_thumb_error = 0.0

        # 控制器（libmpv）
        self.controller = MpvLibController(self.settings, self)
        self._mpv_started = False
        try:
            self._mpv_started = self.controller.start()
        except Exception as exc:
            self._mpv_started = False
            self.controller.errorOccurred.emit(f"播放内核启动失败：{exc}")

        # 画布与叠加层（创建顺序即层级顺序）
        self.video_surface = VideoSurface(self)
        self.video_widget = self.controller.create_video_widget(self.video_surface)
        self.video_widget.setGeometry(0, 0, 16, 16)
        self.audio_view = AudioView(self)
        self.audio_view.hide()
        self.top_bar = PlayerTopBar(self)
        self.screenshot_btn = ScreenshotSideButton(self)
        self.control_bar = ControlBar(self)
        self.preview = TimelinePreview(self)
        self.toast = Toast(self)

        # 叠加层淡入淡出
        self._bar_effects: list[QGraphicsOpacityEffect] = []
        self._bar_anims: list[QPropertyAnimation] = []
        self._fade_group = QParallelAnimationGroup(self)
        for w in (self.top_bar, self.screenshot_btn, self.control_bar):
            eff = QGraphicsOpacityEffect(w)
            eff.setOpacity(0.0)
            w.setGraphicsEffect(eff)
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(170)
            self._bar_effects.append(eff)
            self._bar_anims.append(anim)
            self._fade_group.addAnimation(anim)
        self._fade_target = False
        self._fade_group.finished.connect(self._on_fade_finished)
        for w in (self.top_bar, self.screenshot_btn, self.control_bar):
            w.hide()

        # 定时器
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(2800)
        self._hide_timer.timeout.connect(self._try_hide_controls)
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(16)
        self._tick_timer.timeout.connect(self._on_tick)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(350)
        self._save_timer.timeout.connect(self._save_settings_quiet)

        self._wire_signals()
        self._install_shortcuts()
        self.coverGenerated.connect(self._on_cover_generated)
        self.thumbnailReady.connect(self._on_thumbnail_ready)
        self.taskbar = WindowsTaskbar(self)
        self.taskbar.commandRequested.connect(self._on_taskbar_command, Qt.ConnectionType.QueuedConnection)
        self.taskbarCoverReady.connect(self._on_taskbar_cover_ready)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    # ------------------------------------------------------------------ wiring
    def _wire_signals(self) -> None:
        c = self.controller
        c.fileLoaded.connect(self._on_file_loaded)
        c.playbackEnded.connect(self._on_playback_ended)
        c.pauseChanged.connect(self._on_pause_changed)
        c.durationChanged.connect(self._on_duration_changed)
        c.speedChanged.connect(self._on_speed_changed)
        c.tracksChanged.connect(self._on_tracks_changed)
        c.chaptersChanged.connect(self._on_chapters_changed)
        c.screenshotFinished.connect(self._on_screenshot_finished)
        c.errorOccurred.connect(self._on_error)
        c.stopped.connect(self._on_stopped)

        self.video_surface.clicked.connect(self._on_surface_click)
        self.video_surface.doubleClicked.connect(self._on_surface_double_click)
        self.video_surface.rightClicked.connect(self._show_context_menu)
        self.audio_view.clicked.connect(self._on_surface_click)
        self.audio_view.doubleClicked.connect(self._on_surface_double_click)
        self.audio_view.rightClicked.connect(self._show_context_menu)

        self.screenshot_btn.clicked.connect(self.take_screenshot)

        bar = self.control_bar
        bar.subtitleClicked.connect(self._show_subtitle_menu)
        bar.rewindClicked.connect(lambda: self._seek_relative(-15))
        bar.forwardClicked.connect(lambda: self._seek_relative(30))
        bar.prevClicked.connect(self.prev_media)
        bar.nextClicked.connect(self.next_media)
        bar.playPauseClicked.connect(self.toggle_play)
        bar.adjustClicked.connect(self.open_adjust_popup)
        bar.speedClicked.connect(self.open_speed_popup)
        bar.modeClicked.connect(self.open_play_mode_popup)
        bar.playlistClicked.connect(self.open_playlist_popup)
        bar.settingsClicked.connect(self._request_settings)
        bar.volumeClicked.connect(self._on_volume_button_clicked)
        try:
            bar.set_volume_state(int(round(float(self.settings.get("volume", 100)))), False)
            bar.set_play_mode(normalize_play_mode(self.settings.get("play_mode")))
        except Exception:
            pass
        c.muteChanged.connect(self._on_mute_changed)
        c.volumeChanged.connect(self._on_controller_volume_changed)
        tl = bar.timeline
        tl.hoverTime.connect(self._on_timeline_hover)
        tl.hoverLeft.connect(self._on_timeline_hover_left)
        tl.scrubTo.connect(self._on_timeline_scrub)
        tl.seekRequested.connect(self._on_timeline_seek)

    def _install_shortcuts(self) -> None:
        specs = [
            ("Space", self.toggle_play),
            ("Left", lambda: self._seek_relative(-15)),
            ("Right", lambda: self._seek_relative(30)),
            ("Up", lambda: self._volume_step(5)),
            ("Down", lambda: self._volume_step(-5)),
            ("M", self.toggle_mute),
            ("F", lambda: self.requestFullscreen.emit()),
            ("P", self.prev_media),
            ("N", self.next_media),
            ("S", self.take_screenshot),
            ("V", self.toggle_subtitles),
        ]
        self._shortcuts: list[QShortcut] = []
        for seq, slot in specs:
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(slot)
            self._shortcuts.append(sc)

    # ------------------------------------------------------------------ sizing / painting
    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        p.end()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w, h = self.width(), self.height()
        self.video_surface.setGeometry(0, 0, w, h)
        self.video_widget.setGeometry(0, 0, w, h)
        self.audio_view.setGeometry(0, 0, w, h)
        self.top_bar.setGeometry(0, 0, w, 64)
        self.control_bar.setGeometry(0, h - 132, w, 132)
        self.screenshot_btn.move(22, max(80, h // 2 - 38))
        self.toast.set_dimensions(max(300, w - 160))
        self.preview.hide()
        self._raise_overlays()

    def _raise_overlays(self) -> None:
        if self._kind == "audio":
            self.audio_view.raise_()
        elif self.top_bar.isVisible():
            self.top_bar.raise_()
        if self._kind == "video":
            self.screenshot_btn.raise_()
        self.control_bar.raise_()
        self.preview.raise_()
        self.toast.raise_()

    # ------------------------------------------------------------------ event filter / activity
    def eventFilter(self, watched, event):
        try:
            et = event.type()
            if et in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress):
                if self.isVisible() and isinstance(watched, QWidget) and watched.window() is self.window():
                    self._on_activity()
        except Exception:
            pass
        return super().eventFilter(watched, event)

    def _on_activity(self) -> None:
        if not self._active:
            return
        self._prune_stale_popup()
        if self._open_popup is not None or self._dialog_depth > 0:
            return
        if not self._controls_visible:
            self._set_controls_visible(True)
        self._reset_hide_timer()

    def _prune_stale_popup(self) -> None:
        p = self._open_popup
        if p is not None:
            try:
                if not p.isVisible():
                    self._open_popup = None
            except RuntimeError:
                self._open_popup = None

    # ------------------------------------------------------------------ controls visibility
    def _set_controls_visible(self, visible: bool, animate: bool = True) -> None:
        visible = bool(visible)
        self._controls_visible = visible
        self._fade_target = visible
        self._fade_group.stop()
        self._apply_subtitle_position()
        bars = (self.screenshot_btn, self.control_bar) if self._kind == "audio" else (self.top_bar, self.screenshot_btn, self.control_bar)
        if self._kind == "audio":
            self.top_bar.hide()
        if not visible:
            self.preview.hide()
        if not animate:
            target = 1.0 if visible else 0.0
            for eff in self._bar_effects:
                eff.setOpacity(target)
            for w in bars:
                w.setVisible(visible)
            if visible:
                self._raise_overlays()
            self._update_cursor()
            return
        for anim, eff in zip(self._bar_anims, self._bar_effects):
            anim.setDuration(160 if visible else 190)
            anim.setStartValue(eff.opacity())
            anim.setEndValue(1.0 if visible else 0.0)
        if visible:
            for w in bars:
                w.show()
            if self._kind == "video":
                self.screenshot_btn.show()
            else:
                self.screenshot_btn.hide()
            self._raise_overlays()
        self._update_cursor(force_visible=visible)
        self._fade_group.start()

    def _apply_subtitle_position(self) -> None:
        """视频控制栏显示时把字幕上移，避免被半透明控制栏遮住；隐藏时恢复用户设定的底部边距。"""
        if not self._active or self._kind != "video":
            return
        try:
            base = int(sub_pos_from_margin(self.settings.get("sub_margin", 48)))
            shift = 10 if self._controls_visible else 0
            self.controller.set_property("sub-pos", max(20, base - shift))
        except Exception:
            pass

    def _on_fade_finished(self) -> None:
        if not self._fade_target:
            for w in (self.top_bar, self.screenshot_btn, self.control_bar):
                if not self._controls_visible:
                    w.hide()

    def _update_cursor(self, force_visible: bool | None = None) -> None:
        visible = self._controls_visible if force_visible is None else force_visible
        hide = self._active and self._kind == "video" and not visible and not self.controller.is_paused()
        cursor = Qt.CursorShape.BlankCursor if hide else Qt.CursorShape.ArrowCursor
        self.setCursor(cursor)
        self.video_surface.setCursor(cursor)
        try:
            self.video_widget.setCursor(cursor)
        except Exception:
            pass

    def _reset_hide_timer(self) -> None:
        self._hide_timer.stop()
        if not self._active:
            return
        if self._open_popup is not None or self._dialog_depth > 0:
            return
        if self.controller.is_paused():
            return
        if not (bool(self.settings.get("auto_hide_controls", True)) or self._fullscreen):
            return
        self._hide_timer.start()

    def _cursor_over_controls(self) -> bool:
        try:
            pos = self.mapFromGlobal(QCursor.pos())
        except Exception:
            return False
        if not self.rect().contains(pos):
            return False
        if self.control_bar.geometry().contains(pos):
            return True
        if self.top_bar.geometry().contains(pos):
            return True
        if self._kind == "video" and self.screenshot_btn.isVisible() and self.screenshot_btn.geometry().contains(pos):
            return True
        return False

    def _try_hide_controls(self) -> None:
        self._prune_stale_popup()
        if not self._active:
            return
        if self._open_popup is not None or self._dialog_depth > 0:
            return
        if self.controller.is_paused():
            return
        if not (bool(self.settings.get("auto_hide_controls", True)) or self._fullscreen):
            return
        if self._cursor_over_controls():
            self._hide_timer.start(1300)
            return
        # 鼠标停在「画面 / 倍速 / 选集」等弹层触发区之外的其他控制按钮上时同样自动隐藏
        self._set_controls_visible(False)

    def set_fullscreen_state(self, value: bool) -> None:
        self._fullscreen = bool(value)
        if self._active:
            if self._fullscreen or bool(self.settings.get("auto_hide_controls", True)):
                self._reset_hide_timer()
            else:
                if not self.controller.is_paused():
                    self._set_controls_visible(True)

    # ------------------------------------------------------------------ opening media
    @staticmethod
    def _detect_kind(path: str, hint: str | None = None) -> str:
        if hint in ("audio", "video"):
            return hint
        kind = formats.kind_of(path)
        if kind in ("audio", "video"):
            return kind
        return "audio" if Path(path).suffix.lower() in {".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".opus"} else "video"

    def _build_playlist(self, path: str, kind: str, playlist: list[dict[str, Any]] | None = None) -> None:
        target = str(Path(path).resolve())
        if playlist is not None:
            self._playlist = list(playlist)
            for i, e in enumerate(self._playlist):
                if os.path.normcase(e.get("path", "")) == os.path.normcase(target):
                    self._playlist_index = i
                    return
            self._playlist.append({"path": target, "title": Path(target).stem, "duration": 0, "kind": kind,
                                   "format": Path(target).suffix.lstrip(".").upper()})
            self._playlist_index = len(self._playlist) - 1
            return
        folder = Path(target).parent
        allowed = set(formats.AUDIO_EXTENSIONS if kind == "audio" else formats.VIDEO_EXTENSIONS)
        files: list[Path] = []
        try:
            for entry in folder.iterdir():
                try:
                    if entry.is_file() and entry.suffix.lower().lstrip(".") in allowed and not entry.name.startswith("."):
                        files.append(entry.resolve())
                except OSError:
                    continue
        except Exception:
            files = []
        tp = Path(target)
        if tp not in files:
            files.append(tp)
        files.sort(key=lambda p: _natural_key(p.name))
        files = files[:300]
        entries: list[dict[str, Any]] = []
        for f in files:
            rec = self.library.find(str(f), kind)
            entries.append({
                "path": str(f),
                "title": (rec or {}).get("title") or f.stem,
                "duration": float((rec or {}).get("duration") or 0.0),
                "kind": kind,
                "format": f.suffix.lstrip(".").upper(),
            })
        self._playlist = entries
        self._playlist_source = folder.name
        for i, e in enumerate(entries):
            if os.path.normcase(e["path"]) == os.path.normcase(target):
                self._playlist_index = i
                return
        self._playlist_index = 0

    def open_media(self, path: str, kind: str | None = None, *, playlist: list[dict[str, Any]] | None = None,
                   autoplay: bool = True, start_override: float | None = None) -> bool:
        """打开音视频文件；不传 playlist 时会自动收集同文件夹同类型媒体作为选集。"""
        try:
            target = str(Path(path).resolve())
        except Exception:
            target = str(path)
        if not Path(target).is_file():
            self.show_toast("文件不存在或已被移动：" + Path(target).name, "error", bottom=150)
            return False
        if not self._mpv_started:
            self.show_toast("播放内核未能加载，无法播放该文件。", "error", bottom=150)
            return False
        if self._active and self._current_path:
            self._save_current_progress()
        self._close_open_popup()
        self._hide_timer.stop()
        self._preview_hide(clear_hover=True)
        self._ended = False
        self._kind = self._detect_kind(target, kind)
        self._current_path = target
        self._time_pos = 0.0
        self._duration = 0.0
        self._sub_toast_shown = False
        self._lyrics = None
        self._audio_info = None
        self._video_info = None
        self._current_rec = None
        self._quality_badge = ""
        self._pending_resume = 0.0
        self._active = True
        self._build_playlist(target, self._kind, playlist)

        self._set_mode(self._kind)
        self._set_controls_visible(False, animate=False)

        # 读取标签 / 探测媒体信息，加入最近记录
        resume_pos = 0.0
        try:
            self.data.settings = self.settings
            if self._kind == "audio":
                info = read_audio_info(target, self.library.covers_dir)
                self._audio_info = info
                lyrics = None
                try:
                    lyrics = resolve_audio_lyrics(target, info, self.library.covers_dir)
                except Exception:
                    lyrics = None
                self._lyrics = lyrics
                cover_path = info.cover_path
                pm = QPixmap(cover_path) if cover_path and Path(cover_path).is_file() else QPixmap()
                colors = dominant_colors(cover_path, fallback=("#5B7BD5", "#7C6FD8"))
                title = info.title or Path(target).stem
                meta_parts: list[str] = []
                if info.year:
                    meta_parts.append(str(info.year))
                if info.genre:
                    meta_parts.append(str(info.genre))
                if info.track:
                    tr = str(info.track)
                    meta_parts.append(tr if tr.lower().startswith("第") else f"曲目 {tr}")
                tech = audio_tech_bits(info)
                if tech:
                    meta_parts.append(tech)
                if info.format:
                    meta_parts.append(info.format.upper())
                self.audio_view.set_now_playing(
                    title=title, artist=info.artist, album=info.album, meta="  ·  ".join(meta_parts),
                    cover=pm if not pm.isNull() else None, colors=colors, lyrics=lyrics,
                )
                if lyrics and lyrics.lines and lyrics.synced:
                    self.audio_view.set_time(0.0)
                rec = self.library.add_from_audio(info, info.cover_path, played_at=time.time(), save=True)
                self._current_rec = rec
                top_parts = [info.format.upper()] if info.format else []
                if tech:
                    top_parts.append(tech)
                self._top_title = title
                self._top_badge = "  ·  ".join(top_parts)
                if info.duration and info.duration > 0:
                    self._duration = float(info.duration)
                if not rec.get("cover") and cover_path:
                    self.library.update_cover(target, "audio", cover_path, save=True)
                    rec["cover"] = cover_path
                self._taskbar_attach_and_publish(
                    kind="audio", title=title, artist=info.artist, album=info.album,
                    cover_path=cover_path or rec.get("cover") or "", duration=self._duration,
                )
            else:
                vinfo = probe_video(target)
                self._video_info = vinfo
                existing = self.library.find(target, "video")
                old_cover = ""
                if existing and existing.get("cover") and Path(existing["cover"]).is_file():
                    old_cover = existing["cover"]
                rec = self.library.add_from_video(vinfo, cover_path=old_cover, played_at=time.time(), save=True)
                self._current_rec = rec
                if not rec.get("cover") and (vinfo.has_embedded_cover or find_video_poster(target)):
                    try:
                        cp = self.library.ensure_video_cover(rec)
                        if cp:
                            self.library.update_cover(target, "video", cp, save=True)
                            rec["cover"] = cp
                    except Exception:
                        pass
                title = vinfo.title or Path(target).stem
                parts: list[str] = []
                if vinfo.resolution_label:
                    parts.append(vinfo.resolution_label)
                if vinfo.fps:
                    fps = float(vinfo.fps)
                    parts.append(f"{fps:.0f}fps" if abs(fps - round(fps)) < 0.06 else f"{fps:.2f}fps")
                if vinfo.video_codec:
                    parts.append(_pretty_codec(vinfo.video_codec))
                pix = (vinfo.pix_fmt or "").lower()
                if any(k in pix for k in ("10", "12", "p010", "p016")):
                    parts.append("10bit")
                hdr = (vinfo.hdr_transfer or "").lower()
                if any(k in hdr for k in ("dovi", "dvhe", "dvh1", "dolby")):
                    parts.append("杜比视界")
                elif hdr and hdr not in ("bt709", "sdr", "unknown", "iec61966-2-1"):
                    parts.append("HDR")
                if vinfo.format:
                    parts.append(vinfo.format.upper())
                self._quality_badge = " · ".join(p for p in (vinfo.resolution_label, parts[1] if len(parts) > 1 else "") if p)
                self._top_title = title
                self._top_badge = "  ·  ".join(parts)
                if vinfo.duration and vinfo.duration > 0:
                    self._duration = float(vinfo.duration)
                self.top_bar.set_media(self._top_title, self._top_badge)
                cover_for_taskbar = str(rec.get("cover") or old_cover or "")
                self._taskbar_attach_and_publish(
                    kind="video", title=title, artist=self._top_badge or "本地视频", album="Zero Player",
                    cover_path=cover_for_taskbar, duration=self._duration,
                )
                if not cover_for_taskbar or not Path(cover_for_taskbar).is_file():
                    threading.Thread(
                        target=self._taskbar_video_cover_worker, args=(target, 0.0), daemon=True
                    ).start()
        except Exception as exc:
            self._top_title = Path(target).stem
            self._top_badge = Path(target).suffix.lstrip(".").upper()
            if self._kind == "audio":
                self.audio_view.set_loading(self._top_title)
            self.controller.logMessage.emit(f"读取媒体信息失败：{exc}")

        self.top_bar.set_media(self._top_title, self._top_badge)
        self.control_bar.subtitle_btn.setEnabled(self._kind == "video")
        self.control_bar.set_times(0.0, self._duration)
        self.control_bar.timeline.set_chapters([])
        self.control_bar.set_playing(True)
        self.control_bar.set_speed(1.0)
        self._ended = False

        # 应用播放设置并开始加载
        try:
            self.controller.apply_settings(self.settings)
        except Exception:
            pass
        self._speed = float(self.settings.get("default_speed", 1.0) or 1.0)
        self._speed = max(0.5, min(8.0, self._speed))
        self.controller.set_speed(self._speed)
        self.control_bar.set_speed(self._speed)
        self.controller.set_mute(False)

        if start_override is not None:
            resume_pos = max(0.0, float(start_override))
        elif self._kind == "video" and bool(self.settings.get("resume_playback", True)):
            saved = self.data.get_position(target)
            sp = float(saved.get("position", 0.0) or 0.0)
            dur_guess = self._duration
            if sp > 1.0 and (dur_guess <= 0 or sp < dur_guess - 2.0):
                resume_pos = sp
        self._pending_resume = resume_pos if resume_pos > 1.0 else 0.0
        try:
            self.control_bar.set_volume_state(int(round(float(self.settings.get("volume", 100)))), False)
        except Exception:
            pass
        ok = self.controller.load(target, start=resume_pos, pause=not autoplay)
        if not ok:
            self._on_error("无法打开该文件")
        try:
            self.taskbar.set_playing(not self.controller.is_paused() and autoplay)
            self.taskbar.update_position(resume_pos, self._duration, force=True)
        except Exception:
            pass
        self._tick_timer.start()
        self._raise_overlays()
        self._hide_timer.stop()
        self._update_cursor()
        if self._kind == "video":
            self.video_widget.update()
        return ok

    def _set_mode(self, kind: str) -> None:
        self._kind = kind
        try:
            self.control_bar.apply_mode(kind)
            self.top_bar.set_light(kind == "audio" and theme.IS_LIGHT)
            from ..playmode import normalize_play_mode
            self.control_bar.set_play_mode(normalize_play_mode(self.settings.get("play_mode")))
        except Exception:
            pass
        try:
            self.control_bar.subtitle_btn.setVisible(kind == "video")
        except Exception:
            pass
        if kind == "audio":
            self.video_surface.hide()
            self.audio_view.show()
            self.audio_view.raise_()
            self.screenshot_btn.hide()
            self.top_bar.hide()
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            self.audio_view.hide()
            self.video_surface.show()
            self.video_surface.lower()
            self.video_widget.show()
            self._raise_overlays()
            try:
                self.video_widget.update()
            except Exception:
                pass
        self._raise_overlays()

    # ------------------------------------------------------------------ controller event handlers
    def _on_file_loaded(self, path: str) -> None:
        if not self._active:
            return
        try:
            if os.path.normcase(str(Path(path))) != os.path.normcase(self._current_path):
                return
        except Exception:
            pass
        d = self.controller.get_duration()
        if d > 0:
            self._duration = d
            if self._duration and self._playlist and 0 <= self._playlist_index < len(self._playlist):
                self._playlist[self._playlist_index]["duration"] = self._duration
                rec = self.library.find(self._current_path, self._kind or "video")
                if rec is not None and abs(float(rec.get("duration") or 0) - d) > 1.0:
                    rec["duration"] = round(d, 2)
                    self.library._list_for(self._kind or "video")
                    self.data.save()
        if self._kind == "video" and self._pending_resume > 1.0:
            self.show_toast(f"已从 {format_time(self._pending_resume)} 继续播放", "info", 2200, bottom=150)
            self._pending_resume = 0.0
        self.control_bar.set_times(self._time_pos, self._duration)
        try:
            self.taskbar.update_position(self._time_pos, self._duration, force=True)
        except Exception:
            pass
        self._on_tracks_changed()
        # 打开时默认自动隐藏（视频/音频一致；可在设置里调整窗口模式行为）
        if bool(self.settings.get("auto_hide_controls", True)) or self._fullscreen:
            if not self.controller.is_paused():
                self._hide_timer.start(2600)
        else:
            self._set_controls_visible(True)
        self._update_cursor()

    def _on_stopped(self) -> None:
        pass

    def _on_pause_changed(self, paused: bool) -> None:
        self.control_bar.set_playing(not paused)
        try:
            self.taskbar.set_playing(not paused)
        except Exception:
            pass
        if not self._active:
            return
        if paused:
            self._hide_timer.stop()
            self._set_controls_visible(True)
        else:
            self._update_cursor()
            if bool(self.settings.get("auto_hide_controls", True)) or self._fullscreen:
                self._reset_hide_timer()
            else:
                self._set_controls_visible(True)

    def _on_duration_changed(self, duration: float) -> None:
        if duration and duration > 0 and self._active:
            self._duration = float(duration)
            if self._active and (not self._controls_visible):
                self.control_bar.set_times(self._time_pos, self._duration)

    def _on_speed_changed(self, value: float) -> None:
        self._speed = value
        self.control_bar.set_speed(value)

    def _on_tracks_changed(self) -> None:
        if self._kind != "video":
            self.control_bar.subtitle_btn.set_active(False)
            return
        has_sub = self.controller.cached.get("sid") is not None
        self.control_bar.subtitle_btn.set_active(bool(has_sub))
        if not self._sub_toast_shown and not self._controller_loading():
            self._sub_toast_shown = True
            exts = [t for t in self.controller.subtitle_tracks() if t.get("external")]
            if exts:
                fn = exts[0].get("external-filename") or ""
                name = Path(fn).name if fn else ""
                if name:
                    self.show_toast(f"已自动加载字幕：{name}", "info", 2400, bottom=150)

    def _controller_loading(self) -> bool:
        return bool(getattr(self.controller, "_loading", False))

    def _on_chapters_changed(self, chapters: list[dict[str, Any]]) -> None:
        self.control_bar.timeline.set_chapters(chapters)

    def _on_error(self, message: str) -> None:
        if self._active:
            self.show_toast(message, "error", 3600, bottom=150)

    def _on_playback_ended(self, reason: str) -> None:
        if not self._active:
            return
        self._ended = True
        if reason == "eof":
            self._save_current_progress(eof=True)
            mode = normalize_play_mode(self.settings.get("play_mode"))
            n = len(self._playlist)
            if n > 0:
                if mode == "repeat_one":
                    QTimer.singleShot(220, self._replay_current)
                    return
                if mode == "shuffle":
                    if n > 1:
                        choices = [i for i in range(n) if i != self._playlist_index]
                        nxt = random.choice(choices)
                    else:
                        nxt = self._playlist_index
                    QTimer.singleShot(260, lambda idx=nxt: self.play_index(idx))
                    return
                nxt = self._playlist_index + 1
                if nxt < n:
                    QTimer.singleShot(260, lambda idx=nxt: self.play_index(idx))
                    return
                if mode == "list_loop":
                    QTimer.singleShot(260, lambda: self.play_index(0))
                    return
            self._hide_timer.stop()
            self.control_bar.set_playing(False)
            self._set_controls_visible(True)
            try:
                self.taskbar.set_playing(False)
            except Exception:
                pass
        else:
            self._hide_timer.stop()
            self._set_controls_visible(True)

    def _replay_current(self) -> None:
        if not self._active:
            return
        try:
            self.controller.seek_absolute(0.0)
            self.controller.set_pause(False)
            self._ended = False
            self.control_bar.set_playing(True)
            self._reset_hide_timer()
        except Exception:
            pass

    # ------------------------------------------------------------------ progress & cover
    def _save_current_progress(self, eof: bool = False, sync_cover: bool = False) -> None:
        if not self._current_path or not self._kind:
            return
        path = self._current_path
        kind = self._kind
        pos = float(self._time_pos or 0.0)
        dur = float(self._duration or 0.0)
        try:
            cpos = float(self.controller.cached.get("time-pos") or 0.0)
            if cpos >= 0 and not eof and not self._ended:
                pos = cpos if cpos > 0 else pos
            cdur = float(self.controller.cached.get("duration") or 0.0)
            if cdur > 0:
                dur = cdur
        except Exception:
            pass
        if kind == "audio":
            # 音频不记录播放进度：仅刷新最近打开时间，不写入播放位置
            try:
                self.library.update_play_time(path, kind, position=None, save=False)
                self.data.clear_position(path)
                self.data.save()
            except Exception:
                pass
            return
        cover_pos = pos
        if eof or (dur > 0 and pos >= dur - 1.2):
            save_pos = 0.0
            cover_pos = max(0.0, dur - 0.25)
            eof = True
        else:
            save_pos = pos if pos > 0.8 else 0.0
            cover_pos = pos if pos > 0.8 else 0.0
        try:
            if dur > 0:
                self.data.set_position(path, save_pos, dur, cover_position=cover_pos)
            else:
                self.data.clear_position(path)
            rec = self.library.update_play_time(path, kind, position=save_pos, save=True)
            self.data.save()
        except Exception:
            rec = None
        if kind == "video":
            cover = (rec or {}).get("cover") or ""
            has_cover = bool(cover and Path(cover).is_file())
            if not has_cover:
                if sync_cover:
                    try:
                        cp = self.library.ensure_video_cover(rec or {"path": path, "kind": "video"})
                        if cp:
                            self.library.update_cover(path, "video", cp, save=True)
                    except Exception:
                        pass
                else:
                    t = threading.Thread(target=self._video_cover_worker, args=(path, cover_pos), daemon=True)
                    t.start()

    def _video_cover_worker(self, path: str, position: float) -> None:
        try:
            dest = self.library.video_cover_file(path)
            result = make_video_cover(path, dest, position=max(0.0, float(position)))
            if result:
                self.coverGenerated.emit(path, result)
        except Exception:
            pass

    def _on_cover_generated(self, path: str, cover: str) -> None:
        try:
            self.library.update_cover(path, "video", cover, save=True)
            self.libraryChanged.emit()
        except Exception:
            pass

    def _save_settings_quiet(self) -> None:
        try:
            self.data.save()
        except Exception:
            pass

    # ------------------------------------------------------------------ playback controls
    def toggle_play(self) -> None:
        if not self._active:
            return
        if self._ended and self.controller.is_paused():
            # 播放结束后再按播放：从头开始
            self._ended = False
            self.controller.seek_absolute(0.0)
            self.controller.set_pause(False)
            return
        self.controller.toggle_pause()

    def _seek_relative(self, delta: float) -> None:
        if not self._active:
            return
        if self._ended and delta < 0:
            self._ended = False
        self.controller.seek_relative(delta)
        self._time_pos = max(0.0, min(self._duration, self._time_pos + delta)) if self._duration else max(0.0, self._time_pos + delta)
        self.control_bar.set_times(self._time_pos, self._duration)
        if self._kind == "audio":
            self.audio_view.set_time(self._time_pos)
        try:
            self.taskbar.update_position(self._time_pos, self._duration, force=True)
        except Exception:
            pass
        if self._controls_visible:
            self._reset_hide_timer()

    def _volume_step(self, delta: int) -> None:
        if not self._active:
            return
        cur = float(self.controller.cached.get("volume") or self.settings.get("volume", 100))
        new = float(max(0, min(100, int(round(cur + delta)))))
        if bool(self.controller.cached.get("mute")):
            self.controller.set_mute(False)
        self.controller.set_volume(new)
        self.settings["volume"] = int(new)
        self.control_bar.set_volume_state(int(new), False)
        self._schedule_save()
        self.show_toast(f"音量 {int(new)}%", "info", 1100, bottom=150)

    def toggle_mute(self) -> None:
        if not self._active:
            return
        new = not bool(self.controller.cached.get("mute"))
        self.controller.set_mute(new)
        self.control_bar.set_muted(new)
        self.show_toast("已静音" if new else "已取消静音", "info", 1100, bottom=150)

    def _on_volume_button_clicked(self) -> None:
        """触屏友好交互：点击静音并弹出滑块，再次点击取消静音。"""
        if not self._active:
            return
        muted = bool(self.controller.cached.get("mute"))
        if muted:
            self.controller.set_mute(False)
            self.control_bar.set_muted(False)
            if isinstance(self._open_popup, VolumePopup):
                self._close_open_popup()
            self.show_toast("已取消静音", "info", 1100, bottom=150)
            return
        self.controller.set_mute(True)
        self.control_bar.set_muted(True)
        vol = int(round(float(self.controller.cached.get("volume") or self.settings.get("volume", 100))))
        popup = VolumePopup(vol, self)
        popup.volumeChanged.connect(self._on_volume_slider_changed)
        self._open_popup_dialog(popup, self.control_bar.volume_btn)

    def _on_volume_slider_changed(self, value: int) -> None:
        if not self._active:
            return
        val = max(0, min(100, int(value)))
        if bool(self.controller.cached.get("mute")):
            self.controller.set_mute(False)
            self.control_bar.set_muted(False)
        self.controller.set_volume(float(val))
        self.settings["volume"] = val
        self.control_bar.set_volume_state(val, False)
        self._schedule_save()

    def _on_mute_changed(self, muted: bool) -> None:
        try:
            vol = int(round(float(self.controller.cached.get("volume") or self.settings.get("volume", 100))))
            self.control_bar.set_volume_state(vol, bool(muted))
        except Exception:
            pass

    def _on_controller_volume_changed(self, value: float) -> None:
        try:
            vol = int(round(float(value)))
            muted = bool(self.controller.cached.get("mute"))
            self.control_bar.set_volume_state(vol, muted)
        except Exception:
            pass

    def _on_surface_click(self) -> None:
        if not self._active or self._open_popup is not None:
            return
        if self._hover_time is not None or self.preview.isVisible():
            self.preview.hide()
        self.toggle_play()

    def _on_surface_double_click(self) -> None:
        if self._active and self._open_popup is None:
            self.requestFullscreen.emit()

    def _on_timeline_hover(self, t: float) -> None:
        if not self._active:
            return
        if self._open_popup is not None or self._dialog_depth > 0:
            self.preview.hide()
            return
        self._hover_time = float(t)
        self._show_preview(float(t))

    def _on_timeline_hover_left(self) -> None:
        self._preview_hide(clear_hover=True)

    def _on_timeline_scrub(self, t: float) -> None:
        if not self._active:
            return
        self._hover_time = float(t)
        cur = float(t)
        self.control_bar.set_times(cur, self._duration)
        if self._kind == "audio":
            self.audio_view.set_time(cur)
        self._show_preview(cur)

    def _on_timeline_seek(self, t: float) -> None:
        if not self._active:
            return
        self._ended = False
        self.controller.seek_absolute(t)
        self._hover_time = float(t)
        cur = float(t)
        self.control_bar.set_times(cur, self._duration)
        if self._kind == "audio":
            self.audio_view.set_time(cur)
        self._show_preview(cur)
        try:
            self.taskbar.update_position(cur, self._duration, force=True)
        except Exception:
            pass
        self._reset_hide_timer()

    # ------------------------------------------------------------------ timeline preview
    def _preview_hide(self, clear_hover: bool = False) -> None:
        if clear_hover:
            self._hover_time = None
        self.preview.hide()

    def _thumb_bucket(self, t: float) -> float:
        return round(max(0.0, t) * 2.0) / 2.0

    def _show_preview(self, t: float) -> None:
        if not self._active or self._duration <= 0 or self._open_popup is not None:
            self.preview.hide()
            return
        if self._kind == "audio":
            lyric = ""
            if self._lyrics is not None and self._lyrics.synced:
                ln = self._lyrics.line_at(t)
                if ln is not None:
                    lyric = ln.text
            self.preview.configure(kind="audio", time=t, duration=self._duration, lyric=lyric)
            self._position_preview()
            self.preview.show()
            self.preview.raise_()
            return
        bucket = self._thumb_bucket(t)
        pm = self._thumb_cache.get(bucket)
        self._preview_pixmap = pm if pm is not None else QPixmap()
        self.preview.configure(kind="video", time=t, duration=self._duration, pixmap=pm,
                               quality=self._quality_badge, title=self._top_title)
        self._position_preview()
        self.preview.show()
        self.preview.raise_()
        if pm is None:
            self._ensure_thumb(bucket, t)

    def _position_preview(self) -> None:
        tl = self.control_bar.timeline
        ratio = tl._hover_ratio
        if ratio < 0 and self._duration > 0:
            ratio = max(0.0, min(1.0, (self._hover_time or 0.0) / self._duration))
        x_in_tl = tl._x_from_ratio(ratio if ratio >= 0 else 0.0)
        p = tl.mapTo(self, QPoint(int(round(x_in_tl)), 0))
        pw, ph = self.preview.width(), self.preview.height()
        x = p.x() - pw // 2
        x = max(12, min(x, max(12, self.width() - pw - 12)))
        y = p.y() - ph - 12
        if y < 8:
            y = 8
        self.preview.move(int(x), int(y))

    def _ensure_thumb(self, bucket: float, t: float) -> None:
        if self._kind != "video" or not self._current_path:
            return
        if bucket in self._thumb_cache or self._thumb_pending is not None:
            return
        if time.monotonic() - self._last_thumb_error < 1.0:
            return
        self._thumb_pending = bucket
        threading.Thread(target=self._thumb_worker, args=(self._current_path, t, bucket), daemon=True).start()

    def _thumb_worker(self, path: str, t: float, bucket: float) -> None:
        data = b""
        try:
            img = extract_video_image(path, float(t), max_width=360)
            if img is not None:
                buf = io.BytesIO()
                img.convert("RGB").save(buf, "JPEG", quality=82)
                data = buf.getvalue()
        except Exception:
            data = b""
        self.thumbnailReady.emit(int(bucket * 1000), float(t), data)

    def _on_thumbnail_ready(self, bucket_ms: int, t: float, data: bytes) -> None:
        bucket = bucket_ms / 1000.0
        self._thumb_pending = None
        if data:
            img = QImage.fromData(data, "JPEG")
            if not img.isNull():
                self._thumb_cache[bucket] = QPixmap.fromImage(img)
                if len(self._thumb_cache) > 90:
                    for k in list(self._thumb_cache.keys())[:20]:
                        self._thumb_cache.pop(k, None)
        else:
            self._last_thumb_error = time.monotonic()
        # 如果鼠标仍停在对应区间，立即刷新预览
        if self._hover_time is not None and self._kind == "video" and self._thumb_bucket(self._hover_time) == bucket:
            if self.preview.isVisible():
                self._show_preview(self._hover_time)
        elif self._hover_time is not None and self.preview.isVisible():
            self._ensure_thumb(self._thumb_bucket(self._hover_time), self._hover_time)

    # ------------------------------------------------------------------ tick
    def _on_tick(self) -> None:
        if not self._active:
            return
        try:
            c = self.controller.cached
            pos = float(c.get("time-pos") or 0.0)
            dur = float(c.get("duration") or 0.0)
            if self._hover_time is None:
                self._time_pos = pos
                if dur > 0:
                    self._duration = dur
                self.control_bar.set_times(pos, self._duration)
                if self._kind == "audio":
                    self.audio_view.set_time(pos)
                self.taskbar.update_position(pos, self._duration)
        except Exception:
            pass

    # ------------------------------------------------------------------ playlist
    def play_index(self, index: int) -> None:
        if index < 0 or index >= len(self._playlist):
            return
        entry = self._playlist[index]
        kind = entry.get("kind") or self._kind or "video"
        if self._active and self._current_path and index == self._playlist_index:
            self._ended = False
            self.controller.seek_absolute(0.0)
            self.controller.set_pause(False)
            return
        playlist_snapshot = [dict(e) for e in self._playlist]
        self.open_media(entry["path"], kind, playlist=playlist_snapshot, start_override=0.0)

    def prev_media(self) -> None:
        if not self._active or not self._playlist:
            return
        if len(self._playlist) <= 1:
            self.show_toast("播放列表只有一个文件", "info", 1400, bottom=150)
            return
        self.play_index((self._playlist_index - 1) % len(self._playlist))

    def next_media(self) -> None:
        if not self._active or not self._playlist:
            return
        if len(self._playlist) <= 1:
            self.show_toast("播放列表只有一个文件", "info", 1400, bottom=150)
            return
        self.play_index((self._playlist_index + 1) % len(self._playlist))

    def open_playlist_popup(self) -> None:
        if not self._active:
            return
        popup = PlaylistPopup(self._playlist, self._playlist_index, self._playlist_source, self, kind=self._kind or "video")
        popup.itemChosen.connect(self.play_index)
        self._open_popup_dialog(popup, self.control_bar.playlist_btn)

    # ------------------------------------------------------------------ popups
    def _open_popup_dialog(self, popup: QWidget, anchor: QWidget) -> None:
        self._close_open_popup()
        self.preview.hide()
        self._hide_timer.stop()
        try:
            popup._fit_anchor = anchor
            if hasattr(popup, "_fit_to_current_page"):
                popup._fit_to_current_page()
        except Exception:
            pass
        popup.setProperty("_positioned", True)
        position_popup_above(popup, anchor)
        self._track_popup(popup)
        popup.show()
        popup.raise_()

    def _track_popup(self, popup: QWidget) -> None:
        self._open_popup = popup
        try:
            popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        except Exception:
            pass

        def on_closed(*_args, p=popup):
            if self._open_popup is p:
                self._open_popup = None
                self._on_popup_closed()

        try:
            if isinstance(popup, QMenu):
                popup.aboutToHide.connect(on_closed)
            if hasattr(popup, "finished"):
                popup.finished.connect(on_closed)
            popup.destroyed.connect(on_closed)
        except Exception:
            pass

    def _close_open_popup(self) -> None:
        p = self._open_popup
        self._open_popup = None
        if p is not None:
            try:
                p.close()
            except Exception:
                pass

    def _on_popup_closed(self) -> None:
        if not self._active:
            return
        if self.controller.is_paused():
            self._set_controls_visible(True)
        else:
            self._reset_hide_timer()

    def open_speed_popup(self) -> None:
        if not self._active:
            return
        popup = SpeedPopup(self._speed, self)
        popup.speedChanged.connect(self._set_speed)
        self._open_popup_dialog(popup, self.control_bar.speed_btn)

    def open_play_mode_popup(self) -> None:
        if not self._active:
            return
        popup = PlayModePopup(self.settings.get("play_mode"), self)
        popup.modeChosen.connect(self.set_play_mode)
        self._open_popup_dialog(popup, self.control_bar.mode_btn)

    def set_play_mode(self, mode: str, persist: bool = True) -> None:
        mode = normalize_play_mode(mode)
        self.settings["play_mode"] = mode
        try:
            self.data.settings["play_mode"] = mode
            self.control_bar.set_play_mode(mode)
        except Exception:
            pass
        if persist:
            self._schedule_save()
        self.show_toast(f"播放模式：{play_mode_label(mode)}", "info", 1500, bottom=150)

    def _set_speed(self, value: float) -> None:
        value = max(0.5, min(8.0, float(value)))
        self._speed = value
        self.controller.set_speed(value)
        self.control_bar.set_speed(value)

    def open_adjust_popup(self) -> None:
        if not self._active:
            return
        popup = AdjustPopup(self.settings, self.controller, self, kind=self._kind or "video")
        popup.settingChanged.connect(self._on_popup_setting)
        popup.trackChangeRequested.connect(self._on_popup_track_change)
        popup.actionRequested.connect(self._on_popup_action)
        self._open_popup_dialog(popup, self.control_bar.adjust_btn)

    def _on_popup_setting(self, key: str, value: Any) -> None:
        self.settings[key] = value
        c = self.controller
        try:
            if key == "volume":
                c.set_volume(float(value))
            elif key in ("mono_mix", "normalize_audio", "eq_enabled", "eq_bands"):
                c.apply_audio_filters(self.settings)
            elif key == "audio_device":
                c.set_audio_device(str(value))
            elif key == "audio_delay":
                c.set_property("audio-delay", float(value))
            elif key == "hwdec":
                if not os.environ.get("ZERO_PLAYER_HWDEC"):
                    c.set_property("hwdec", str(value))
            elif key == "aspect":
                c.set_property("video-aspect-override",
                               "no" if str(value) in ("", "original", "auto", "no", "source") else str(value))
            elif key == "deinterlace":
                c.set_property("deinterlace", bool(value))
            elif key == "deband":
                c.set_property("deband", bool(value))
            elif key == "motion_smooth":
                c.set_property("interpolation", bool(value))
            elif key == "tone_mapping":
                if bool(self.settings.get("dv_mode", True)):
                    c.set_property("tone-mapping", str(value))
            elif key == "dv_mode":
                c.set_property("tone-mapping", str(self.settings.get("tone_mapping", "bt.2390")) if value else "clip")
            elif key in ("brightness", "contrast", "saturation", "gamma"):
                c.set_property(key, int(value))
            elif key == "sub_size":
                c.set_property("sub-font-size", int(value))
            elif key == "sub_delay":
                c.set_property("sub-delay", float(value))
            elif key == "sub_margin":
                self._apply_subtitle_position()
            elif key == "sub_outline":
                c.set_property("sub-border-size", float(value))
            elif key == "sub_font":
                c.set_property("sub-font", str(value))
            elif key == "sub_color":
                c.set_property("sub-color", str(value))
            elif key == "sub_outline_color":
                c.set_property("sub-border-color", str(value))
            elif key == "play_mode":
                self.set_play_mode(str(value), persist=False)
            elif key == "sub_track":
                try:
                    if str(value) in ("no", "auto"):
                        c.set_track("sub", str(value))
                except Exception:
                    pass
                self._on_tracks_changed()
        except Exception:
            pass
        self._schedule_save()

    def _on_popup_track_change(self, kind: str, track_id: Any) -> None:
        if track_id is None:
            return
        try:
            if kind == "sub":
                if track_id in ("no", "auto"):
                    self.controller.set_track("sub", track_id)
                else:
                    self.controller.set_track("sub", track_id)
                self._on_tracks_changed()
            elif kind == "audio":
                self.controller.set_track("audio", track_id)
            elif kind == "video":
                self.controller.set_track("video", track_id)
        except Exception:
            pass

    def _on_popup_action(self, action: str) -> None:
        if action == "load_subtitle":
            self._load_subtitle_dialog()
        elif action == "close_subtitle":
            try:
                self.controller.set_track("sub", "no")
                self._on_tracks_changed()
                self.show_toast("已关闭字幕", "info", 1500, bottom=150)
            except Exception:
                pass
        elif action == "reload_subtitle":
            try:
                self._apply_subtitle_position()
                self.show_toast("字幕设置已重置为默认值", "info", 1700, bottom=150)
            except Exception:
                pass

    def _schedule_save(self) -> None:
        self._save_timer.start()

    # ------------------------------------------------------------------ subtitle & menus
    def _track_label(self, t: dict[str, Any]) -> str:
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
            parts.append(str(codec).upper())
        if t.get("external"):
            parts.append("外挂")
        else:
            parts.append("内嵌")
        return "  ".join(parts)

    def _show_subtitle_menu(self) -> None:
        if not self._active or self._kind != "video":
            return
        self._hide_timer.stop()
        menu = QMenu(self)
        menu.setStyleSheet(theme.build_qss())
        tracks = self.controller.subtitle_tracks()
        cur = self.controller.cached.get("sid")
        act_off = menu.addAction("关闭字幕")
        act_off.setCheckable(True)
        act_off.setChecked(cur is None)
        act_off.triggered.connect(lambda: self._select_sub_track("no"))
        act_auto = menu.addAction("自动选择字幕")
        act_auto.setCheckable(True)
        act_auto.setChecked(False)
        act_auto.triggered.connect(lambda: self._select_sub_track("auto"))
        if tracks:
            menu.addSeparator()
            for t in tracks:
                act = menu.addAction(self._track_label(t))
                act.setCheckable(True)
                act.setChecked(bool(t.get("selected")))
                act.triggered.connect(lambda _=False, tid=t.get("id"): self._select_sub_track(tid))
        else:
            act_none = menu.addAction("（未检测到字幕轨道）")
            act_none.setEnabled(False)
        menu.addSeparator()
        act_load = menu.addAction("加载字幕文件…")
        act_load.triggered.connect(self._load_subtitle_dialog)
        menu.setMinimumWidth(240)
        btn = self.control_bar.subtitle_btn
        gp = btn.mapToGlobal(QPoint(0, 0))
        size = menu.sizeHint()
        x = max(8, gp.x())
        y = gp.y() - size.height() - 12
        screen = btn.screen() or QApplication.primaryScreen()
        if screen is not None:
            sg = screen.availableGeometry()
            x = max(sg.left() + 8, min(x, sg.right() - size.width() - 8))
            if y < sg.top() + 8:
                y = gp.y() + btn.height() + 12
        self._track_popup(menu)
        menu.popup(QPoint(int(x), int(y)))

    def _select_sub_track(self, tid: Any) -> None:
        try:
            self.controller.set_track("sub", tid)
            self._on_tracks_changed()
            self._hide_timer.start(1800)
        except Exception:
            pass

    def toggle_subtitles(self) -> None:
        if not self._active or self._kind != "video":
            return
        if self.controller.cached.get("sid") is not None:
            self._sub_state = True
            self.controller.set_track("sub", "no")
            self._on_tracks_changed()
            self.show_toast("字幕已关闭", "info", 1300, bottom=150)
        else:
            if self.controller.subtitle_tracks():
                self._sub_state = False
                self.controller.set_track("sub", "auto")
                self._on_tracks_changed()
                self.show_toast("字幕已开启", "info", 1300, bottom=150)
            else:
                self.show_toast("当前视频没有可用字幕", "info", 1500, bottom=150)

    def _load_subtitle_dialog(self) -> None:
        if not self._active or self._kind != "video":
            return
        start_dir = str(Path(self._current_path).parent) if self._current_path else ""
        self._dialog_depth += 1
        self._hide_timer.stop()
        try:
            path, _ = QFileDialog.getOpenFileName(
                self, "选择字幕文件", start_dir,
                "字幕文件 (*.srt *.ass *.ssa *.vtt *.sub *.smi *.sup *.idx);;所有文件 (*.*)",
            )
        finally:
            self._dialog_depth -= 1
        if path:
            ok = self.controller.add_subtitle(path)
            if ok:
                self.show_toast(f"已加载字幕：{Path(path).name}", "success", 2400, bottom=150)
            else:
                self.show_toast("字幕加载失败", "error", 2200, bottom=150)
        if self._active:
            self._reset_hide_timer()

    # ------------------------------------------------------------------ context menu
    def _show_context_menu(self, global_pos: QPoint) -> None:
        if not self._active:
            return
        self._hide_timer.stop()
        menu = QMenu(self)
        menu.setStyleSheet(theme.build_qss())
        paused = self.controller.is_paused()
        a_play = menu.addAction(icons.make_qicon("play" if paused else "pause", theme.TEXT, 18),
                                "播放" if (paused or self._ended) else "暂停")
        a_play.triggered.connect(self.toggle_play)
        menu.addSeparator()
        a_prev = menu.addAction("上一集")
        a_prev.triggered.connect(self.prev_media)
        a_next = menu.addAction("下一集")
        a_next.triggered.connect(self.next_media)
        menu.addSeparator()
        # 倍速子菜单
        speed_menu = menu.addMenu("播放速度")
        for val in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0, 6.0, 8.0):
            act = speed_menu.addAction(format_speed(val))
            act.setCheckable(True)
            act.setChecked(abs(self._speed - val) < 0.005)
            act.triggered.connect(lambda _=False, v=val: self._set_speed(v))
        speed_menu.addSeparator()
        act_custom_speed = speed_menu.addAction("无级调节…")
        act_custom_speed.triggered.connect(self.open_speed_popup)
        # 音轨
        audio_tracks = self.controller.audio_tracks()
        if audio_tracks:
            audio_menu = menu.addMenu("音轨")
            for t in audio_tracks:
                label = f"#{t.get('id')}  {t.get('lang') or ''}  {t.get('codec') or ''}".strip()
                act = audio_menu.addAction(label or f"音轨 {t.get('id')}")
                act.setCheckable(True)
                act.setChecked(bool(t.get("selected")))
                act.triggered.connect(lambda _=False, tid=t.get("id"): self.controller.set_track("audio", tid))
        # 视频轨
        if self._kind == "video":
            vtracks = self.controller.video_tracks()
            if len(vtracks) > 1:
                vmenu = menu.addMenu("视频轨")
                for t in vtracks:
                    w, h = t.get("demux-w"), t.get("demux-h")
                    label = f"#{t.get('id')}  " + (f"{w}×{h}  " if w and h else "") + str(t.get("codec") or "").upper()
                    act = vmenu.addAction(label.strip())
                    act.setCheckable(True)
                    act.setChecked(bool(t.get("selected")))
                    act.triggered.connect(lambda _=False, tid=t.get("id"): self.controller.set_track("video", tid))
            # 字幕
            sub_menu = menu.addMenu("字幕")
            sub_menu.addAction("关闭字幕").triggered.connect(lambda: self._select_sub_track("no"))
            sub_menu.addAction("自动选择").triggered.connect(lambda: self._select_sub_track("auto"))
            if self.controller.subtitle_tracks():
                sub_menu.addSeparator()
                for t in self.controller.subtitle_tracks():
                    act = sub_menu.addAction(self._track_label(t))
                    act.setCheckable(True)
                    act.setChecked(bool(t.get("selected")))
                    act.triggered.connect(lambda _=False, tid=t.get("id"): self._select_sub_track(tid))
            sub_menu.addSeparator()
            sub_menu.addAction("加载字幕文件…").triggered.connect(self._load_subtitle_dialog)
            act_shot = menu.addAction(icons.make_qicon("camera_play", theme.TEXT, 18), "截取当前画面\tS")
            act_shot.triggered.connect(self.take_screenshot)
        adjust_label = "音频设置…" if self._kind == "audio" else "音画设置…"
        act_adjust = menu.addAction(icons.make_qicon("sliders", theme.TEXT, 18), adjust_label)
        act_adjust.triggered.connect(self.open_adjust_popup)
        menu.addSeparator()
        act_fs = menu.addAction("进入全屏\tF" if not self._fullscreen else "退出全屏\tF")
        act_fs.triggered.connect(lambda: self.requestFullscreen.emit())
        act_top = menu.addAction("窗口置顶")
        act_top.setCheckable(True)
        try:
            act_top.setChecked(bool(self.window().windowFlags() & Qt.WindowType.WindowStaysOnTopHint))
        except Exception:
            pass
        act_top.triggered.connect(lambda checked: self._toggle_stay_on_top(checked))
        menu.addSeparator()
        act_folder = menu.addAction(icons.make_qicon("folder", theme.TEXT, 18), "打开文件所在位置")
        act_folder.triggered.connect(self._reveal_in_folder)
        act_home = menu.addAction(icons.make_qicon("back", theme.TEXT, 18), "返回主页\tEsc")
        act_home.triggered.connect(self._go_home)
        self._track_popup(menu)
        menu.popup(global_pos)

    def _toggle_stay_on_top(self, checked: bool) -> None:
        win = self.window()
        if win is self:
            return
        flags = win.windowFlags()
        if checked:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        vis = win.isVisible()
        win.setWindowFlags(flags)
        if vis:
            win.show()

    def _reveal_in_folder(self) -> None:
        if not self._current_path:
            return
        import subprocess
        import sys
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(self._current_path)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", self._current_path])
            else:
                subprocess.Popen(["xdg-open", str(Path(self._current_path).parent)])
        except Exception:
            pass

    # ------------------------------------------------------------------ screenshot
    def take_screenshot(self) -> None:
        if not self._active or self._kind != "video" or not self._current_path:
            return
        try:
            folder = resolve_screenshot_dir(self.settings)
            folder.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            self.show_toast(f"无法创建截图目录：{exc}", "error", 2600, bottom=150)
            return
        stamp = time.strftime("%Y%m%d_%H%M%S")
        ms = int((time.time() % 1) * 1000)
        path = folder / f"ZeroPlayer_{stamp}_{ms:03d}.png"
        self._screenshot_path = str(path)
        ok = self.controller.screenshot(str(path), with_subs=bool(self.settings.get("screenshot_with_subtitles", True)))
        if not ok:
            self.show_toast("截图指令发送失败", "error", 2200, bottom=150)

    def _on_screenshot_finished(self, ok: bool, path: str) -> None:
        if ok and Path(path).is_file():
            self.show_toast(f"已截取画面 · 保存到 {path}", "success", 3600, bottom=150)
        else:
            self.show_toast("截图失败，请检查截图目录是否可写", "error", 2600, bottom=150)

    # ------------------------------------------------------------------ settings
    def _request_settings(self) -> None:
        self._hide_timer.stop()
        self._preview_hide(clear_hover=True)
        self.settingsRequested.emit()

    def begin_settings_dialog(self) -> None:
        self._dialog_depth += 1
        self._hide_timer.stop()
        self._preview_hide(clear_hover=True)

    def apply_updated_settings(self, old_settings: dict[str, Any], new_settings: dict[str, Any]) -> None:
        self._dialog_depth = max(0, self._dialog_depth - 1)
        self.settings = self.data.settings
        if not self._active:
            return
        try:
            self.controller.apply_settings(self.settings)
            self._apply_subtitle_position()
            self.control_bar.timeline.update()
        except Exception:
            pass
        # 音量与默认倍速是否被修改
        if float(old_settings.get("volume", 100)) != float(self.settings.get("volume", 100)):
            self.controller.set_volume(float(self.settings.get("volume", 100)))
        try:
            self.control_bar.set_volume_state(
                int(round(float(self.settings.get("volume", 100)))),
                bool(self.controller.cached.get("mute")),
            )
        except Exception:
            pass
        if float(old_settings.get("default_speed", 1.0)) != float(self.settings.get("default_speed", 1.0)):
            self._set_speed(float(self.settings.get("default_speed", 1.0)))
        if new_settings.get("hwdec") != old_settings.get("hwdec"):
            self.show_toast("硬件解码设置已更新，对之后打开或重新解码的视频生效", "info", 2800, bottom=150)
        if bool(self.settings.get("auto_hide_controls", True)) or self._fullscreen:
            if not self.controller.is_paused():
                self._reset_hide_timer()
        else:
            if not self.controller.is_paused():
                self._set_controls_visible(True)

    # ------------------------------------------------------------------ taskbar / SMTC
    def _taskbar_attach_and_publish(self, *, kind: str, title: str, artist: str, album: str,
                                    cover_path: str, duration: float) -> None:
        try:
            win = self.window()
            self.taskbar.attach(int(win.winId()))
            self.taskbar.set_media(
                kind=kind, title=title, artist=artist, album=album,
                cover_path=cover_path, duration=duration, playing=True,
            )
        except Exception:
            pass

    def _taskbar_video_cover_worker(self, path: str, pos: float) -> None:
        try:
            img = extract_video_image(path, max(0.0, float(pos)), max_width=512)
            if img is not None:
                buf = io.BytesIO()
                img.convert("RGB").save(buf, "PNG")
                self.taskbarCoverReady.emit(path, buf.getvalue())
        except Exception:
            pass

    def _on_taskbar_cover_ready(self, path: str, data: bytes) -> None:
        if self._active and path == self._current_path and data:
            try:
                self.taskbar.set_cover_bytes(data)
            except Exception:
                pass

    def _on_taskbar_command(self, command: str) -> None:
        if not self._active:
            return
        try:
            if command == "play":
                if self._ended:
                    self.toggle_play()
                else:
                    self.controller.set_pause(False)
            elif command == "pause":
                self.controller.set_pause(True)
            elif command == "toggle":
                self.toggle_play()
            elif command == "next":
                self.next_media()
            elif command == "previous":
                self.prev_media()
            elif command == "stop":
                self.controller.stop()
                self._ended = True
                self.control_bar.set_playing(False)
                self.taskbar.set_playing(False)
            elif command.startswith("seek:"):
                value = float(command.split(":", 1)[1])
                self._on_timeline_seek(value)
        except Exception:
            pass

    # ------------------------------------------------------------------ toast / home
    def show_toast(self, text: str, kind: str = "info", duration: int = 2600, bottom: int = 30) -> None:
        try:
            self.toast.show_message(text, kind, duration, bottom)
        except Exception:
            pass

    def _go_home(self) -> None:
        if not self._active:
            self.requestHome.emit()
            return
        self._save_current_progress()
        self._close_open_popup()
        self._hide_timer.stop()
        self._tick_timer.stop()
        self._preview_hide(clear_hover=True)
        self._active = False
        try:
            self.controller.stop()
        except Exception:
            pass
        try:
            self.taskbar.clear()
        except Exception:
            pass
        self._set_controls_visible(False, animate=False)
        self.requestHome.emit()

    def finalize_current(self, for_close: bool = False) -> None:
        """MainWindow 关闭或返回主页前调用：保存进度、生成视频封面。"""
        try:
            if self._active and self._current_path:
                self._save_current_progress(sync_cover=for_close)
            if self._save_timer.isActive():
                self._save_timer.stop()
            self.data.save()
        except Exception:
            pass
        if for_close:
            self._tick_timer.stop()
            self._hide_timer.stop()
            try:
                app = QApplication.instance()
                if app is not None:
                    app.removeEventFilter(self)
            except Exception:
                pass
            try:
                self.controller.shutdown()
            except Exception:
                pass
            try:
                self.taskbar.shutdown()
            except Exception:
                pass

    def shutdown(self) -> None:
        self.finalize_current(for_close=True)