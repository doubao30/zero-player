"""Windows 10 / 11 系统媒体与任务栏集成。

提供三类原生适配（非 Windows 或组件不可用时自动降级为空操作）：
1. 任务栏缩略图工具栏：上一首 / 播放暂停 / 下一首快捷按钮；
2. 任务栏播放进度：在任务栏图标上显示播放进度；
3. Windows 系统媒体传输控件（SMTC）：把标题、歌手、专辑、封面与时间轴发布给
   Windows 10 音量弹窗、Windows 11 快捷设置（Win+A）以及系统媒体键。
"""
from __future__ import annotations

import asyncio
import ctypes
import io
import os
import sys
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, Signal

from . import APP_TITLE
from .paths import assets_dir

_IS_WIN = os.name == "nt"
_HAS_WINRT = False
if _IS_WIN:
    try:
        import winrt.windows.media as _wm
        import winrt.windows.media.core as _wmc  # noqa: F401
        import winrt.windows.media.playback as _wmp
        import winrt.windows.storage.streams as _wss
        _HAS_WINRT = True
    except Exception:
        _HAS_WINRT = False

if _IS_WIN:
    from ctypes import wintypes

    class _GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    def _guid(text: str) -> _GUID:
        u = uuid.UUID(text)
        g = _GUID()
        g.Data1, g.Data2, g.Data3 = u.fields[0], u.fields[1], u.fields[2]
        for i, b in enumerate(u.bytes[8:]):
            g.Data4[i] = b
        return g

    class _THUMBBUTTON(ctypes.Structure):
        _fields_ = [
            ("dwMask", wintypes.DWORD),
            ("iId", ctypes.c_uint),
            ("iBitmap", ctypes.c_uint),
            ("hIcon", ctypes.c_void_p),
            ("szTip", wintypes.WCHAR * 260),
            ("dwFlags", wintypes.DWORD),
        ]

    class _INITCOMMONCONTROLSEX(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("dwICC", wintypes.DWORD)]

    _CLSID_TASKBARLIST = _guid("56FDF344-FD6D-11D0-958A-006097C9A090")
    _IID_ITASKBARLIST3 = _guid("EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF")
    _THB_BITMAP = 0x1
    _THB_TOOLTIP = 0x4
    _THB_FLAGS = 0x8
    _THBF_ENABLED = 0x0
    _THBF_DISABLED = 0x1
    _THBN_CLICKED = 0x1800
    _WM_COMMAND = 0x0111
    _TBPF_NOPROGRESS = 0x0
    _TBPF_NORMAL = 0x2
    _TBPF_PAUSED = 0x8


class _TaskbarList3:
    """ITaskbarList3 的最小 ctypes 封装（只实现用到的进度、缩略图工具栏与提示）。"""

    def __init__(self) -> None:
        self._ole32 = ctypes.WinDLL("ole32")
        self._ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED，已初始化时忽略错误
        ptr = ctypes.c_void_p()
        hr = self._ole32.CoCreateInstance(
            ctypes.byref(_CLSID_TASKBARLIST), None, 1,
            ctypes.byref(_IID_ITASKBARLIST3), ctypes.byref(ptr),
        )
        if hr != 0 or not ptr.value:
            raise OSError(f"CoCreateInstance ITaskbarList3 failed: {hr}")
        self.ptr = ptr
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
        self._vtbl = ctypes.cast(vtbl, ctypes.POINTER(ctypes.c_void_p))
        self._call(3)  # HrInit

    def _fn(self, index: int, *argtypes):
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(self._vtbl[index])

    def _call(self, index: int, *args) -> int:
        return int(self._fn(index)(self.ptr, *args))

    def set_progress_state(self, hwnd: int, state: int) -> int:
        fn = self._fn(10, ctypes.c_void_p, ctypes.c_int)
        return int(fn(self.ptr, ctypes.c_void_p(hwnd), int(state)))

    def set_progress_value(self, hwnd: int, completed: int, total: int) -> int:
        fn = self._fn(9, ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_ulonglong)
        return int(fn(self.ptr, ctypes.c_void_p(hwnd), ctypes.c_ulonglong(max(0, completed)),
                      ctypes.c_ulonglong(max(1, total))))

    def set_image_list(self, hwnd: int, himl: int) -> int:
        fn = self._fn(17, ctypes.c_void_p, ctypes.c_void_p)
        return int(fn(self.ptr, ctypes.c_void_p(hwnd), ctypes.c_void_p(himl)))

    def add_buttons(self, hwnd: int, buttons: Any, count: int) -> int:
        fn = self._fn(15, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(_THUMBBUTTON))
        return int(fn(self.ptr, ctypes.c_void_p(hwnd), int(count), buttons))

    def update_buttons(self, hwnd: int, button: Any, count: int = 1) -> int:
        fn = self._fn(16, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(_THUMBBUTTON))
        return int(fn(self.ptr, ctypes.c_void_p(hwnd), int(count), button))

    def set_tooltip(self, hwnd: int, text: str) -> int:
        fn = self._fn(19, ctypes.c_void_p, ctypes.c_wchar_p)
        return int(fn(self.ptr, ctypes.c_void_p(hwnd), str(text or "")))

    def release(self) -> None:
        try:
            self._fn(2)(self.ptr)
        except Exception:
            pass
        self.ptr = ctypes.c_void_p()


class _TaskbarNativeFilter(QAbstractNativeEventFilter):
    def __init__(self, owner: "WindowsTaskbar"):
        super().__init__()
        self._owner = owner

    def nativeEventFilter(self, event_type, message):  # noqa: N802
        try:
            try:
                et = bytes(event_type)
            except Exception:
                et = event_type if isinstance(event_type, (bytes, bytearray)) else b""
            if et in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = wintypes.MSG.from_address(int(message))
                if int(msg.message) == _WM_COMMAND:
                    self._owner._handle_wm_command(int(msg.hWnd), int(msg.wParam))
        except Exception:
            pass
        return False


class WindowsTaskbar(QObject):
    """任务栏缩略图控制、任务栏进度与 SMTC 媒体会话。"""

    commandRequested = Signal(str)
    BUTTON_PREV = 101
    BUTTON_TOGGLE = 102
    BUTTON_NEXT = 103

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._hwnd = 0
        self._taskbar: _TaskbarList3 | None = None
        self._himl: int = 0
        self._buttons_added = False
        self._filter: _TaskbarNativeFilter | None = None
        self._filter_installed = False

        # 播放状态
        self._enabled = False
        self._playing = False
        self._kind = "audio"
        self._title = ""
        self._artist = ""
        self._album = ""
        self._duration = 0.0
        self._last_progress = 0.0
        self._last_smtc_pos = -1.0
        self._last_smtc_wall = 0.0
        self._cover_key = ""

        # SMTC
        self._player = None
        self._smtc = None
        self._thumb_ref = None
        self._thumb_stream = None
        self._smtc_button_handler = None
        self._smtc_seek_handler = None
        self._init_smtc()

    # ------------------------------------------------------------------ SMTC setup
    def _init_smtc(self) -> None:
        if not (_IS_WIN and _HAS_WINRT):
            return
        try:
            self._player = _wmp.MediaPlayer()
            self._player.volume = 0.0
            smtc = self._player.system_media_transport_controls
            self._smtc = smtc
            self._configure_smtc_flags(False)
            self._smtc_button_handler = self._on_smtc_button
            smtc.add_button_pressed(self._smtc_button_handler)
            try:
                self._smtc_seek_handler = self._on_smtc_seek
                smtc.add_playback_position_change_requested(self._smtc_seek_handler)
            except Exception:
                pass
        except Exception:
            self._player = None
            self._smtc = None

    def _configure_smtc_flags(self, playing: bool) -> None:
        s = self._smtc
        if s is None:
            return
        try:
            s.is_play_enabled = not playing
            s.is_pause_enabled = bool(playing)
            s.is_next_enabled = True
            s.is_previous_enabled = True
            s.is_stop_enabled = True
        except Exception:
            pass

    def _on_smtc_button(self, _sender, args) -> None:
        try:
            btn = int(args.button)
            B = _wm.SystemMediaTransportControlsButton
            if btn == int(B.PLAY):
                self.commandRequested.emit("play")
            elif btn == int(B.PAUSE):
                self.commandRequested.emit("pause")
            elif btn == int(B.NEXT):
                self.commandRequested.emit("next")
            elif btn == int(B.PREVIOUS):
                self.commandRequested.emit("previous")
            elif btn == int(B.STOP):
                self.commandRequested.emit("stop")
        except Exception:
            pass

    def _on_smtc_seek(self, _sender, args) -> None:
        try:
            pos = args.requested_playback_position.total_seconds()
            self.commandRequested.emit(f"seek:{max(0.0, float(pos)):.3f}")
        except Exception:
            pass

    # ------------------------------------------------------------------ attach / native taskbar
    def attach(self, hwnd: int) -> None:
        if not _IS_WIN or not hwnd:
            return
        if self._taskbar is not None and self._hwnd == hwnd and self._buttons_added:
            return
        self._hwnd = int(hwnd)
        try:
            if self._filter is None:
                self._filter = _TaskbarNativeFilter(self)
            app = None
            try:
                from PySide6.QtWidgets import QApplication
                app = QApplication.instance()
            except Exception:
                pass
            if app is not None and not self._filter_installed:
                app.installNativeEventFilter(self._filter)
                self._filter_installed = True
        except Exception:
            pass
        try:
            if self._taskbar is None:
                self._taskbar = _TaskbarList3()
            self._install_thumb_bar()
        except Exception:
            self._taskbar = None
            self._buttons_added = False

    def _load_icon(self, filename: str):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        path = str(assets_dir() / filename)
        if not os.path.isfile(path):
            return None
        h = user32.LoadImageW(None, path, 1, 16, 16, 0x00000010)  # IMAGE_ICON, LR_LOADFROMFILE
        return int(h) if h else None

    def _install_thumb_bar(self) -> None:
        if self._taskbar is None:
            return
        comctl = ctypes.WinDLL("comctl32", use_last_error=True)
        try:
            icc = _INITCOMMONCONTROLSEX(ctypes.sizeof(_INITCOMMONCONTROLSEX), 0x00000005)
            comctl.InitCommonControlsEx(ctypes.byref(icc))
        except Exception:
            pass
        comctl.ImageList_Create.restype = ctypes.c_void_p
        comctl.ImageList_Create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_int, ctypes.c_int]
        comctl.ImageList_ReplaceIcon.restype = ctypes.c_int
        comctl.ImageList_ReplaceIcon.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        comctl.ImageList_Destroy.argtypes = [ctypes.c_void_p]

        himl = comctl.ImageList_Create(16, 16, 0x20 | 0x1, 4, 1)  # ILC_COLOR32 | ILC_MASK
        if not himl:
            return
        himl_int = int(himl)
        icons = []
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.DestroyIcon.argtypes = [ctypes.c_void_p]
        for fname in ("taskbar_prev.ico", "taskbar_play.ico", "taskbar_pause.ico", "taskbar_next.ico"):
            hicon = self._load_icon(fname)
            if hicon:
                comctl.ImageList_ReplaceIcon(ctypes.c_void_p(himl_int), -1, ctypes.c_void_p(hicon))
                try:
                    user32.DestroyIcon(ctypes.c_void_p(hicon))
                except Exception:
                    pass
        if self._himl and self._himl != himl_int:
            try:
                comctl.ImageList_Destroy(ctypes.c_void_p(self._himl))
            except Exception:
                pass
        self._himl = himl_int
        self._taskbar.set_image_list(self._hwnd, self._himl)

        notes = ["上一首", "播放 / 暂停", "下一首"]
        ids = [self.BUTTON_PREV, self.BUTTON_TOGGLE, self.BUTTON_NEXT]
        bitmaps = [0, 2 if self._playing else 1, 3]
        btns = (_THUMBBUTTON * 3)()
        for i in range(3):
            b = btns[i]
            b.dwMask = _THB_BITMAP | _THB_TOOLTIP | _THB_FLAGS
            b.iId = ids[i]
            b.iBitmap = bitmaps[i]
            b.szTip = notes[i]
            b.dwFlags = _THBF_DISABLED if not self._enabled else _THBF_ENABLED
        self._taskbar.add_buttons(self._hwnd, btns, 3)
        self._buttons_added = True

    def _update_play_button(self) -> None:
        if self._taskbar is None or not self._hwnd or not self._buttons_added:
            return
        b = _THUMBBUTTON()
        b.dwMask = _THB_BITMAP | _THB_TOOLTIP | _THB_FLAGS
        b.iId = self.BUTTON_TOGGLE
        b.iBitmap = 2 if self._playing else 1
        b.szTip = "暂停" if self._playing else "播放"
        b.dwFlags = _THBF_ENABLED if self._enabled else _THBF_DISABLED
        try:
            self._taskbar.update_buttons(self._hwnd, ctypes.byref(b), 1)
        except Exception:
            pass

    def _handle_wm_command(self, hwnd: int, wparam: int) -> None:
        if hwnd != self._hwnd:
            return
        btn_id = wparam & 0xFFFF
        code = (wparam >> 16) & 0xFFFF
        if code != _THBN_CLICKED:
            return
        if btn_id == self.BUTTON_PREV:
            self.commandRequested.emit("previous")
        elif btn_id == self.BUTTON_TOGGLE:
            self.commandRequested.emit("toggle")
        elif btn_id == self.BUTTON_NEXT:
            self.commandRequested.emit("next")

    # ------------------------------------------------------------------ cover / SMTC helpers
    def _prepare_cover(self, cover_path: str = "", data: bytes = b"") -> tuple[str, bytes]:
        key = ""
        raw = b""
        if data:
            key = f"bytes:{len(data)}:{hash(data)}"
            raw = data
        elif cover_path and os.path.isfile(cover_path):
            key = f"path:{cover_path}"
            try:
                raw = Path(cover_path).read_bytes()
            except Exception:
                raw = b""
        if key and key == self._cover_key and raw:
            return key, b""
        if not raw:
            icon = assets_dir() / "zero_player.ico"
            if icon.is_file():
                key = "app-icon"
                if key == self._cover_key:
                    return key, b""
                try:
                    raw = icon.read_bytes()
                except Exception:
                    return "", b""
            else:
                return "", b""
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(raw))
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA")
            im.thumbnail((512, 512))
            buf = io.BytesIO()
            im.save(buf, "PNG")
            raw = buf.getvalue()
        except Exception:
            pass
        return key, raw

    def _apply_thumbnail(self, data: bytes) -> None:
        if not data or not (_HAS_WINRT and _wss is not None):
            return
        try:
            async def _store(writer):
                await writer.store_async()
            stream = _wss.InMemoryRandomAccessStream()
            writer = _wss.DataWriter(stream)
            writer.write_bytes(data)
            asyncio.run(_store(writer))
            writer.detach_stream()
            stream.seek(0)
            self._thumb_ref = _wss.RandomAccessStreamReference.create_from_stream(stream)
            self._thumb_stream = stream
            if self._smtc is not None:
                self._smtc.display_updater.thumbnail = self._thumb_ref
        except Exception:
            pass

    def set_cover_bytes(self, data: bytes) -> None:
        if not data or self._smtc is None or not self._enabled:
            return
        try:
            key, png = self._prepare_cover(data=data)
            if not png:
                return
            upd = self._smtc.display_updater
            self._apply_thumbnail(png)
            upd.update()
            self._cover_key = key
        except Exception:
            pass

    def _update_smtc_status(self) -> None:
        s = self._smtc
        if s is None or not self._enabled:
            return
        try:
            self._configure_smtc_flags(self._playing)
            s.playback_status = _wm.MediaPlaybackStatus.PLAYING if self._playing else _wm.MediaPlaybackStatus.PAUSED
        except Exception:
            pass

    def _update_smtc_timeline(self, pos: float, dur: float, force: bool = False) -> None:
        s = self._smtc
        if s is None or not self._enabled:
            return
        now = time.monotonic()
        if not force and abs(pos - self._last_smtc_pos) < 0.5 and now - self._last_smtc_wall < 0.7:
            return
        self._last_smtc_pos = pos
        self._last_smtc_wall = now
        try:
            tl = _wm.SystemMediaTransportControlsTimelineProperties()
            d = max(0.0, float(dur or 0.0))
            p = max(0.0, min(d, float(pos or 0.0))) if d > 0 else 0.0
            tl.start_time = timedelta(seconds=0)
            tl.min_seek_time = timedelta(seconds=0)
            tl.max_seek_time = timedelta(seconds=d)
            tl.end_time = timedelta(seconds=d)
            tl.position = timedelta(seconds=p)
            s.update_timeline_properties(tl)
        except Exception:
            pass

    # ------------------------------------------------------------------ public API
    def set_media(self, *, kind: str, title: str, artist: str = "", album: str = "",
                  cover_path: str = "", duration: float = 0.0, playing: bool = True) -> None:
        self._kind = "video" if kind == "video" else "audio"
        self._title = str(title or "")
        self._artist = str(artist or "")
        self._album = str(album or "")
        self._duration = max(0.0, float(duration or 0.0))
        self._playing = bool(playing)
        self._enabled = True
        self._last_smtc_pos = -1.0
        self._last_progress = 0.0
        self._update_play_button()

        # 任务栏悬停时上方显示的信息（窗口标题 + 缩略图提示）
        win = self.parent()
        try:
            w = win.window() if hasattr(win, "window") else None
            tip = f"{self._title} - {self._artist} · Zero Player" if self._artist else f"{self._title} · Zero Player"
            if w is not None:
                w.setWindowTitle(tip)
        except Exception:
            tip = f"{self._title} · Zero Player"
        if self._taskbar is not None and self._hwnd:
            try:
                self._taskbar.set_tooltip(self._hwnd, tip)
                self._taskbar.set_progress_state(self._hwnd, _TBPF_NORMAL if self._playing else _TBPF_PAUSED)
                if self._duration > 0:
                    self._taskbar.set_progress_value(self._hwnd, 0, int(self._duration * 1000))
            except Exception:
                pass

        # SMTC 元数据、封面
        s = self._smtc
        if s is None:
            return
        try:
            s.is_enabled = True
            upd = s.display_updater
            try:
                upd.clear_all()
            except Exception:
                pass
            if self._kind == "audio":
                upd.type = _wm.MediaPlaybackType.MUSIC
                upd.music_properties.title = self._title
                upd.music_properties.artist = self._artist
                upd.music_properties.album_title = self._album
            else:
                upd.type = _wm.MediaPlaybackType.VIDEO
                upd.video_properties.title = self._title
                upd.video_properties.subtitle = self._artist
            key, png = self._prepare_cover(cover_path=cover_path)
            if png:
                self._apply_thumbnail(png)
                self._cover_key = key
            upd.update()
            self._update_smtc_status()
            self._update_smtc_timeline(0.0, self._duration, force=True)
        except Exception:
            pass

    def set_playing(self, playing: bool) -> None:
        self._playing = bool(playing)
        self._update_play_button()
        if self._taskbar is not None and self._hwnd and self._enabled and self._duration > 0:
            try:
                self._taskbar.set_progress_state(self._hwnd, _TBPF_NORMAL if self._playing else _TBPF_PAUSED)
            except Exception:
                pass
        self._update_smtc_status()
        self._update_smtc_timeline(self._last_smtc_pos if self._last_smtc_pos >= 0 else 0.0,
                                   self._duration, force=True)

    def update_position(self, pos: float, duration: float, force: bool = False) -> None:
        self._duration = max(0.0, float(duration or 0.0))
        cur = max(0.0, float(pos or 0.0))
        now = time.monotonic()
        if not force and now - self._last_progress < 0.45:
            return
        self._last_progress = now
        if self._taskbar is not None and self._hwnd and self._enabled:
            try:
                if self._duration > 0:
                    self._taskbar.set_progress_state(self._hwnd, _TBPF_NORMAL if self._playing else _TBPF_PAUSED)
                    total = max(1, int(self._duration * 1000))
                    done = max(0, min(total, int(cur * 1000)))
                    self._taskbar.set_progress_value(self._hwnd, done, total)
            except Exception:
                pass
        self._update_smtc_timeline(cur, self._duration, force=force)

    def clear(self) -> None:
        self._enabled = False
        self._playing = False
        self._title = ""
        self._artist = ""
        self._album = ""
        self._duration = 0.0
        self._cover_key = ""
        self._update_play_button()
        win = self.parent()
        try:
            w = win.window() if hasattr(win, "window") else None
            if w is not None:
                w.setWindowTitle(APP_TITLE)
        except Exception:
            pass
        if self._taskbar is not None and self._hwnd:
            try:
                self._taskbar.set_progress_state(self._hwnd, _TBPF_NOPROGRESS)
                self._taskbar.set_tooltip(self._hwnd, "Zero Player")
            except Exception:
                pass
        s = self._smtc
        if s is not None:
            try:
                s.is_enabled = False
                s.playback_status = _wm.MediaPlaybackStatus.STOPPED
                upd = s.display_updater
                upd.clear_all()
                upd.update()
            except Exception:
                pass
        self._thumb_ref = None
        self._thumb_stream = None

    def shutdown(self) -> None:
        try:
            self.clear()
        except Exception:
            pass
        if self._filter_installed and self._filter is not None:
            try:
                from PySide6.QtWidgets import QApplication
                app = QApplication.instance()
                if app is not None:
                    app.removeNativeEventFilter(self._filter)
            except Exception:
                pass
            self._filter_installed = False
        if self._taskbar is not None:
            try:
                self._taskbar.release()
            except Exception:
                pass
            self._taskbar = None
        if self._himl:
            try:
                comctl = ctypes.WinDLL("comctl32")
                comctl.ImageList_Destroy(ctypes.c_void_p(self._himl))
            except Exception:
                pass
            self._himl = 0
        if self._player is not None:
            try:
                self._player.close()
            except Exception:
                pass
            self._player = None
        self._smtc = None
