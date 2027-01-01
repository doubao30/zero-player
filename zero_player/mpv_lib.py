"""libmpv 后端：通过 OpenGL 渲染 API 把视频画进 QOpenGLWidget。

相比把 mpv.exe 作为独立窗口嵌入，libmpv 直接渲染到 Qt 的 OpenGL 帧缓冲，
半透明控制栏、歌词、缩略图预览、字幕按钮等自绘界面可以自然地叠在视频之上；
同时仍由 mpv / FFmpeg / libplacebo 负责解封装、硬解、HDR 与杜比视界色调映射。
"""
from __future__ import annotations

import ctypes
import locale
import logging
import os
import sys
import time
from ctypes import (CFUNCTYPE, POINTER, Structure, Union, byref, c_char_p, c_double, c_int,
                    c_int64, c_size_t, c_void_p, cast, create_string_buffer, string_at)
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from . import paths

# libmpv 要求 C 数值 locale；Windows 下无影响，Linux 测试环境需保证 LC_ALL 为 UTF-8
try:
    locale.setlocale(locale.LC_NUMERIC, "C")
except Exception:
    pass

# ---------------------------------------------------------------------------
# ctypes 结构定义（与 mpv/client.h、render.h 保持一致）
# ---------------------------------------------------------------------------
MPV_FORMAT_NONE = 0
MPV_FORMAT_STRING = 1
MPV_FORMAT_FLAG = 3
MPV_FORMAT_INT64 = 4
MPV_FORMAT_DOUBLE = 5
MPV_FORMAT_NODE = 6
MPV_FORMAT_NODE_ARRAY = 7
MPV_FORMAT_NODE_MAP = 8
MPV_FORMAT_BYTE_ARRAY = 9

RENDER_PARAM_API_TYPE = 1
RENDER_PARAM_OPENGL_INIT_PARAMS = 2
RENDER_PARAM_OPENGL_FBO = 3
RENDER_PARAM_FLIP_Y = 4

PROC_CB = CFUNCTYPE(c_void_p, c_void_p, c_char_p)
UPDATE_CB = CFUNCTYPE(None, c_void_p)


class MpvNode(Structure):
    pass


class MpvNodeList(Structure):
    pass


class MpvByteArray(Structure):
    _fields_ = [("data", c_void_p), ("size", c_size_t)]


class _NodeValue(Union):
    _fields_ = [
        ("string", c_char_p),
        ("flag", c_int),
        ("int64", c_int64),
        ("double_", c_double),
        ("list", POINTER(MpvNodeList)),
        ("ba", POINTER(MpvByteArray)),
    ]


MpvNode._fields_ = [("u", _NodeValue), ("format", c_int)]
MpvNodeList._fields_ = [("num", c_int), ("values", POINTER(MpvNode)), ("keys", POINTER(c_char_p))]


class InitParams(Structure):
    _fields_ = [("get_proc_address", c_void_p), ("get_proc_address_ctx", c_void_p), ("extra_exts", c_void_p)]


class OpenglFbo(Structure):
    _fields_ = [("fbo", c_int), ("w", c_int), ("h", c_int), ("internal_format", c_int)]


class RenderParam(Structure):
    _fields_ = [("type", c_int), ("data", c_void_p)]


class MpvAPI:
    """只加载一次的 libmpv 动态库封装。"""

    _instance: "MpvAPI | None" = None
    _dll_dirs: list[Any] = []

    def __init__(self, lib: ctypes.CDLL):
        self.lib = lib

        def bind(name: str, restype, argtypes):
            fn = getattr(lib, name)
            fn.restype = restype
            fn.argtypes = argtypes
            setattr(self, name.replace("mpv_", ""), fn)

        bind("mpv_create", c_void_p, [])
        bind("mpv_initialize", c_int, [c_void_p])
        bind("mpv_set_option_string", c_int, [c_void_p, c_char_p, c_char_p])
        bind("mpv_set_property_string", c_int, [c_void_p, c_char_p, c_char_p])
        bind("mpv_get_property", c_int, [c_void_p, c_char_p, c_int, c_void_p])
        bind("mpv_get_property_string", c_void_p, [c_void_p, c_char_p])
        bind("mpv_free", None, [c_void_p])
        bind("mpv_command_string", c_int, [c_void_p, c_char_p])
        bind("mpv_terminate_destroy", None, [c_void_p])
        bind("mpv_request_log_messages", c_int, [c_void_p, c_char_p])
        bind("mpv_free_node_contents", None, [POINTER(MpvNode)])
        bind("mpv_render_context_create", c_int, [POINTER(c_void_p), c_void_p, POINTER(RenderParam)])
        bind("mpv_render_context_set_update_callback", None, [c_void_p, c_void_p, c_void_p])
        bind("mpv_render_context_render", c_int, [c_void_p, POINTER(RenderParam)])
        bind("mpv_render_context_report_swap", None, [c_void_p])
        bind("mpv_render_context_free", None, [c_void_p])

    @classmethod
    def _windows_candidates(cls) -> list[Path]:
        """Windows 下所有可能的 libmpv 位置。

        兼容三种运行形态：
        - PyInstaller onedir：ZeroPlayer.exe 同级 `_internal/mpv/libmpv-2.dll`；
        - 直接运行源码：项目 `vendor/mpv-lib/libmpv-2.dll`；
        - 手动补装：程序目录 `mpv/libmpv-2.dll` 或 `_internal/mpv/libmpv-2.dll`。
        """
        out: list[Path] = []
        exe = Path(sys.executable).resolve()
        exe_dir = exe.parent
        app_root = paths.app_root()
        install_dir = paths.install_dir()
        # 冻结后的 onedir 布局优先级最高
        for p in (
            exe_dir / "_internal" / "mpv" / "libmpv-2.dll",
            app_root / "mpv" / "libmpv-2.dll",
            exe_dir / "mpv" / "libmpv-2.dll",
            install_dir / "mpv" / "libmpv-2.dll",
            app_root / "vendor" / "mpv-lib" / "libmpv-2.dll",
            install_dir / "vendor" / "mpv-lib" / "libmpv-2.dll",
            Path(__file__).resolve().parent.parent / "vendor" / "mpv-lib" / "libmpv-2.dll",
        ):
            if p not in out:
                out.append(p)
        return out

    @classmethod
    def load(cls) -> "MpvAPI":
        if cls._instance is not None:
            return cls._instance
        override = os.environ.get("ZERO_PLAYER_MPV_LIB", "").strip()
        candidates: list[Path] = []
        if override:
            candidates.append(Path(override))
        if sys.platform == "win32":
            candidates += cls._windows_candidates()
        elif sys.platform == "darwin":
            candidates += [Path("/opt/homebrew/lib/libmpv.2.dylib"), Path("/usr/local/lib/libmpv.2.dylib")]
        else:
            candidates += [
                Path("/usr/lib/x86_64-linux-gnu/libmpv.so.2"),
                Path("/usr/lib/x86_64-linux-gnu/libmpv.so.1"),
                Path("/usr/lib/aarch64-linux-gnu/libmpv.so.2"),
                Path("/usr/lib/aarch64-linux-gnu/libmpv.so.1"),
            ]
        last_err: Exception | None = None
        for cand in candidates:
            try:
                if cand.is_absolute():
                    if not cand.is_file():
                        continue
                    if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
                        # 保存返回值，避免目录句柄被垃圾回收后 DLL 依赖搜索失效
                        try:
                            cls._dll_dirs.append(os.add_dll_directory(str(cand.parent)))
                        except Exception:
                            pass
                    lib = ctypes.CDLL(str(cand))
                else:
                    lib = ctypes.CDLL(str(cand))
                cls._instance = cls(lib)
                logging.getLogger("zero_player").info("libmpv 播放内核已加载：%s", cand)
                return cls._instance
            except Exception as exc:  # noqa: PERF203
                last_err = exc
        if sys.platform == "win32":
            for name in ("libmpv-2.dll", "mpv-2.dll"):
                try:
                    cls._instance = cls(ctypes.CDLL(name))
                    return cls._instance
                except Exception as exc:
                    last_err = exc
        elif sys.platform != "darwin":
            for name in ("libmpv.so.2", "libmpv.so.1", "libmpv.so"):
                try:
                    cls._instance = cls(ctypes.CDLL(name))
                    return cls._instance
                except Exception as exc:
                    last_err = exc
        msg = f"未能加载 libmpv 播放内核：{last_err}"
        logging.getLogger("zero_player").error(msg)
        raise OSError(msg)


def aspect_override_value(value: Any) -> str:
    """把界面里的画面比例设置转换为 mpv 的 video-aspect-override 值。"""
    v = str(value or "original").strip()
    if v in ("", "original", "auto", "no", "source"):
        return "no"
    return v


def sub_pos_from_margin(margin_px: float | int | None, default: int = 48) -> int:
    """把「底部边距(px)」换算为 mpv 的 sub-pos 百分比（100=紧贴画面底部）。

    mpv 的 sub-pos 属性只接受整数百分比，传入小数会被内核拒绝；默认 48px 对应 95。
    """
    try:
        margin = float(margin_px) if margin_px is not None else float(default)
    except Exception:
        margin = float(default)
    pos = 100.0 - max(0.0, margin) * 0.10
    return int(max(55, min(99, round(pos))))


def _node_to_py(node: MpvNode) -> Any:
    fmt = node.format
    if fmt == MPV_FORMAT_STRING:
        return node.u.string.decode("utf-8", "replace") if node.u.string else ""
    if fmt == MPV_FORMAT_FLAG:
        return bool(node.u.flag)
    if fmt == MPV_FORMAT_INT64:
        return int(node.u.int64)
    if fmt == MPV_FORMAT_DOUBLE:
        return float(node.u.double_)
    if fmt in (MPV_FORMAT_NODE_ARRAY, MPV_FORMAT_NODE_MAP):
        lst = node.u.list.contents
        n = int(lst.num)
        if fmt == MPV_FORMAT_NODE_ARRAY:
            return [_node_to_py(lst.values[i]) for i in range(n)]
        out: dict[str, Any] = {}
        for i in range(n):
            key = lst.keys[i].decode("utf-8", "replace") if lst.keys[i] else str(i)
            out[key] = _node_to_py(lst.values[i])
        return out
    if fmt == MPV_FORMAT_BYTE_ARRAY:
        ba = node.u.ba.contents
        return string_at(ba.data, int(ba.size)) if ba.data else b""
    return None


def _q(value: Any) -> str:
    """mpv 命令字符串参数转义（统一用双引号包裹）。"""
    text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", " ")
    return f'"{text}"'


def _mpv_path(path: str | os.PathLike[str]) -> str:
    """转成 mpv 友好的路径：Windows 下使用正斜杠，避免反斜杠转义问题。"""
    try:
        resolved = Path(path).expanduser().resolve()
    except Exception:
        resolved = Path(path)
    text = resolved.as_posix()
    return text


def format_speed(value: float) -> str:
    value = max(0.5, min(8.0, float(value)))
    if abs(value - round(value)) < 0.005:
        return f"{int(round(value))}.0×"
    return f"{value:.2f}".rstrip("0").rstrip(".") + "×"


class MpvVideoWidget(QOpenGLWidget):
    """承载 libmpv 画面的 OpenGL 画布；上层可直接叠加 Qt 半透明控件。"""

    def __init__(self, controller: "MpvLibController", parent=None):
        super().__init__(parent)
        self._controller = controller
        self._gl_tried = False
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)

    def initializeGL(self):  # noqa: N802
        if not self._gl_tried:
            self._gl_tried = True
            self._controller._create_render_context(self)

    def resizeGL(self, w, h):  # noqa: N802
        self.update()

    def paintGL(self):  # noqa: N802
        ok = False
        try:
            ratio = self.devicePixelRatioF()
            fbo = int(self.defaultFramebufferObject())
            ok = self._controller._render_to(fbo, max(1, int(self.width() * ratio)), max(1, int(self.height() * ratio)))
        except Exception:
            ok = False
        if not ok:
            try:
                f = self.context().functions()
                f.glClearColor(0.0, 0.0, 0.0, 1.0)
                f.glClear(0x00004000)  # GL_COLOR_BUFFER_BIT
            except Exception:
                pass


class MpvLibController(QObject):
    """libmpv 播放控制器；信号/方法命名与原 IPC 控制器保持兼容。"""

    renderUpdate = Signal()
    started = Signal()
    stopped = Signal()
    fileLoaded = Signal(str)
    startFile = Signal(str)
    playbackEnded = Signal(str)
    propertyChanged = Signal(str, object)
    tracksChanged = Signal()
    chaptersChanged = Signal(list)
    audioDevicesChanged = Signal(list)
    pauseChanged = Signal(bool)
    durationChanged = Signal(float)
    mediaTitleChanged = Signal(str)
    speedChanged = Signal(float)
    volumeChanged = Signal(float)
    muteChanged = Signal(bool)
    screenshotFinished = Signal(bool, str)
    errorOccurred = Signal(str)
    logMessage = Signal(str)

    SUBTITLE_EXTS = {".srt", ".ass", ".ssa", ".vtt", ".sub", ".smi", ".sup", ".idx"}
    POLL_MS = 80

    def __init__(self, settings: dict[str, Any] | None = None, parent=None):
        super().__init__(parent)
        self.settings: dict[str, Any] = dict(settings or {})
        self.api: MpvAPI | None = None
        self.ctx: c_void_p | None = None  # type: ignore[assignment]
        self.cached: dict[str, Any] = {
            "time-pos": 0.0, "duration": 0.0, "pause": False, "speed": 1.0,
            "volume": 100.0, "mute": False, "sid": None, "aid": None, "vid": None,
            "track-list": [], "chapter-list": [], "audio-device-list": [],
            "media-title": "", "eof-reached": False,
        }
        self._render_ctx: c_void_p | None = None  # type: ignore[assignment]
        self._render_widget: MpvVideoWidget | None = None
        self._gl_proc_cb = None
        self._init_params: InitParams | None = None
        self._update_cb = None
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(self.POLL_MS)
        self._poll_timer.timeout.connect(self._poll)
        self._loading = False
        self._load_path: str = ""
        self._load_started_at = 0.0
        self._pending_start = 0.0
        self._pending_pause: bool | None = None
        self._eof_emitted = False
        self._external_subs_loaded = False
        self._shot_pending: tuple[str, float] | None = None
        self._tick = 0
        self._started = False
        self._last_track_sig: Any = None
        self._last_chapter_sig: Any = None
        self._last_device_sig: Any = None

    # ------------------------------------------------------------------ lifecycle
    def start(self, wid: int = 0, timeout: float = 10.0) -> bool:
        """创建并初始化 mpv；视频由 create_video_widget() 返回的 GL 控件渲染。"""
        if self._started:
            return True
        try:
            self.api = MpvAPI.load()
        except Exception as exc:
            logging.getLogger("zero_player").error("libmpv 播放内核加载失败：%s", exc)
            self.errorOccurred.emit(str(exc))
            return False
        s = self.settings
        ctx = self.api.create()
        if not ctx:
            self.errorOccurred.emit("无法创建 mpv 播放内核实例")
            return False
        self.ctx = c_void_p(ctx)

        def opt(name: str, value: Any) -> None:
            try:
                self.api.set_option_string(self.ctx, str(name).encode("utf-8"), str(value).encode("utf-8"))
            except Exception:
                pass

        env = os.environ
        opt("vo", "libmpv")
        opt("hwdec", env.get("ZERO_PLAYER_HWDEC") or s.get("hwdec") or "auto-safe")
        if env.get("ZERO_PLAYER_AO"):
            opt("ao", env["ZERO_PLAYER_AO"])
        opt("audio-display", "no")
        opt("config", "no")
        opt("load-scripts", "no")
        opt("terminal", "yes" if env.get("ZERO_PLAYER_LIBMPV_LOG") else "no")
        if env.get("ZERO_PLAYER_LIBMPV_LOG"):
            opt("msg-level", "all=v")
            opt("log-file", env["ZERO_PLAYER_LIBMPV_LOG"])
        opt("input-default-bindings", "no")
        opt("input-vo-keyboard", "no")
        opt("osc", "no")
        opt("osd-level", "0")
        opt("keep-open", "yes")
        opt("idle", "yes")
        opt("force-window", "no")
        opt("sub-auto", "no")
        opt("save-position-on-quit", "no")
        opt("resume-playback", "no")
        opt("prefetch-playlist", "no")
        opt("ytdl", "no")
        opt("screenshot-format", "png")
        opt("volume", str(s.get("volume", 100)))
        opt("mute", "no")
        opt("speed", "1.0")
        opt("audio-delay", str(s.get("audio_delay", 0.0) or 0.0))
        if s.get("audio_device") and s.get("audio_device") != "auto":
            opt("audio-device", s["audio_device"])
        if s.get("deinterlace"):
            opt("deinterlace", "yes")
        if not s.get("deband", True):
            opt("deband", "no")
        if s.get("motion_smooth"):
            opt("interpolation", "yes")
        if s.get("tone_mapping"):
            opt("tone-mapping", s["tone_mapping"])
        # 初始字幕外观
        self._apply_subtitle_options(opt)

        rc = self.api.initialize(self.ctx)
        if rc < 0:
            self.errorOccurred.emit(f"mpv 初始化失败（错误码 {rc}）")
            try:
                self.api.terminate_destroy(self.ctx)
            except Exception:
                pass
            self.ctx = None
            return False
        self._started = True
        self._apply_initial_runtime()
        self._poll_timer.start()
        self.started.emit()
        # 尽快填充设备/轨道列表
        QTimer.singleShot(120, self._refresh_static_lists)
        return True

    def create_video_widget(self, parent=None) -> MpvVideoWidget:
        widget = MpvVideoWidget(self, parent)
        self._render_widget = widget
        self.renderUpdate.connect(widget.update, Qt.ConnectionType.QueuedConnection)
        return widget

    def _apply_initial_runtime(self) -> None:
        s = self.settings
        self.set_volume(float(s.get("volume", 100)))
        self.set_mute(False)
        self.set_speed(1.0)
        self.apply_audio_filters(s)
        # 视频微调
        for key in ("brightness", "contrast", "saturation", "gamma"):
            self.set_property(key, s.get(key, 0) or 0)
        self.set_property("sub-delay", s.get("sub_delay", 0) or 0)
        self.set_property("audio-delay", s.get("audio_delay", 0) or 0)

    def _apply_subtitle_options(self, setter: Callable[[str, Any], None]) -> None:
        s = self.settings
        setter("sub-font", s.get("sub_font", "Microsoft YaHei"))
        setter("sub-font-size", s.get("sub_size", 44))
        setter("sub-border-size", s.get("sub_outline", 2.4))
        setter("sub-pos", sub_pos_from_margin(s.get("sub_margin", 48)))
        setter("sub-color", s.get("sub_color", "#FFFFFF"))
        setter("sub-border-color", s.get("sub_outline_color", "#000000"))
        setter("sub-delay", s.get("sub_delay", 0.0))

    def shutdown(self) -> None:
        self._poll_timer.stop()
        self._started = False
        self._loading = False
        self._shot_pending = None
        self._free_render_context()
        ctx, self.ctx = self.ctx, None
        if ctx is not None and self.api is not None:
            try:
                self.api.terminate_destroy(ctx)
            except Exception:
                pass
        self._render_widget = None

    def _free_render_context(self) -> None:
        rc, self._render_ctx = self._render_ctx, None
        if rc is None or self.api is None:
            return
        try:
            self.api.render_context_set_update_callback(rc, None, None)
        except Exception:
            pass
        widget = self._render_widget
        if widget is not None:
            try:
                widget.makeCurrent()
            except Exception:
                pass
        try:
            self.api.render_context_free(rc)
        except Exception:
            pass
        if widget is not None:
            try:
                widget.doneCurrent()
            except Exception:
                pass

    # ------------------------------------------------------------------ render
    def _create_render_context(self, widget: MpvVideoWidget) -> None:
        if self.ctx is None or self.api is None:
            return
        if self._render_ctx is not None:
            return
        try:
            qctx = widget.context()

            def get_proc(_ctx, name):
                try:
                    return int(qctx.getProcAddress(name))
                except Exception:
                    return 0

            self._gl_proc_cb = PROC_CB(get_proc)
            self._init_params = InitParams(cast(self._gl_proc_cb, c_void_p).value, None, None)
            api_type = create_string_buffer(b"opengl")
            params = (RenderParam * 3)()
            params[0].type = RENDER_PARAM_API_TYPE
            params[0].data = cast(api_type, c_void_p)
            params[1].type = RENDER_PARAM_OPENGL_INIT_PARAMS
            params[1].data = cast(byref(self._init_params), c_void_p)
            params[2].type = 0
            params[2].data = None
            rc = c_void_p()
            res = self.api.render_context_create(byref(rc), self.ctx, params)
            if res < 0:
                self.logMessage.emit(f"创建 libmpv 渲染上下文失败：{res}")
                return
            self._render_ctx = rc

            def on_update(_data):
                try:
                    self.renderUpdate.emit()
                except Exception:
                    pass

            self._update_cb = UPDATE_CB(on_update)
            self.api.render_context_set_update_callback(rc, cast(self._update_cb, c_void_p), None)
        except Exception as exc:
            self.logMessage.emit(f"初始化视频渲染失败：{exc}")

    def _render_to(self, fbo: int, w: int, h: int) -> bool:
        rc = self._render_ctx
        if rc is None or self.api is None:
            return False
        fbo_s = OpenglFbo(int(fbo), int(w), int(h), 0)
        flip = c_int(1)
        params = (RenderParam * 3)()
        params[0].type = RENDER_PARAM_OPENGL_FBO
        params[0].data = cast(byref(fbo_s), c_void_p)
        params[1].type = RENDER_PARAM_FLIP_Y
        params[1].data = cast(byref(flip), c_void_p)
        params[2].type = 0
        params[2].data = None
        res = self.api.render_context_render(rc, params)
        try:
            self.api.render_context_report_swap(rc)
        except Exception:
            pass
        return res >= 0

    def force_refresh(self) -> None:
        self.renderUpdate.emit()

    # ------------------------------------------------------------------ low-level property helpers
    def _get_double(self, name: str) -> float | None:
        if self.ctx is None or self.api is None:
            return None
        val = c_double()
        if self.api.get_property(self.ctx, name.encode(), MPV_FORMAT_DOUBLE, byref(val)) >= 0:
            return float(val.value)
        return None

    def _get_flag(self, name: str) -> bool | None:
        if self.ctx is None or self.api is None:
            return None
        val = c_int()
        if self.api.get_property(self.ctx, name.encode(), MPV_FORMAT_FLAG, byref(val)) >= 0:
            return bool(val.value)
        return None

    def _get_str(self, name: str) -> str | None:
        if self.ctx is None or self.api is None:
            return None
        p = self.api.get_property_string(self.ctx, name.encode())
        if not p:
            return None
        try:
            return string_at(p).decode("utf-8", "replace")
        finally:
            try:
                self.api.free(p)
            except Exception:
                pass

    def _get_node(self, name: str) -> Any:
        if self.ctx is None or self.api is None:
            return None
        node = MpvNode()
        if self.api.get_property(self.ctx, name.encode(), MPV_FORMAT_NODE, byref(node)) < 0:
            return None
        try:
            return _node_to_py(node)
        finally:
            try:
                self.api.free_node_contents(byref(node))
            except Exception:
                pass

    def command(self, *args: Any) -> bool:
        if self.ctx is None or self.api is None:
            return False
        line = " ".join(_q(a) for a in args)
        try:
            rc = self.api.command_string(self.ctx, line.encode("utf-8"))
        except Exception:
            return False
        return rc >= 0

    def command_raw(self, line: str) -> bool:
        if self.ctx is None or self.api is None:
            return False
        try:
            return self.api.command_string(self.ctx, line.encode("utf-8")) >= 0
        except Exception:
            return False

    def set_property(self, name: str, value: Any, quiet: bool = True) -> bool:
        if self.ctx is None or self.api is None:
            return False
        if isinstance(value, bool):
            text = "yes" if value else "no"
        elif isinstance(value, float):
            text = f"{value:.6g}"
        else:
            text = str(value)
        try:
            rc = self.api.set_property_string(self.ctx, name.encode("utf-8"), text.encode("utf-8"))
        except Exception:
            return False
        if rc < 0 and not quiet:
            self.logMessage.emit(f"设置属性失败：{name}={text}（{rc}）")
        return rc >= 0

    # ------------------------------------------------------------------ loading
    def load(self, path: str, start: float = 0.0, pause: bool = False) -> bool:
        if self.ctx is None:
            return False
        target = str(Path(path))
        self._load_path = target
        self._pending_start = max(0.0, float(start or 0.0))
        self._pending_pause = bool(pause)
        self._loading = True
        self._load_started_at = time.monotonic()
        self._eof_emitted = False
        self._external_subs_loaded = False
        self.cached["time-pos"] = 0.0
        self.cached["duration"] = 0.0
        self.cached["eof-reached"] = False
        self.cached["track-list"] = []
        self.cached["sid"] = None
        self.cached["aid"] = None
        self.cached["vid"] = None
        self._last_track_sig = None
        self.cached["chapter-list"] = []
        self._last_chapter_sig = None
        self.startFile.emit(target)
        ok = self.command("loadfile", _mpv_path(target), "replace")
        if not ok:
            self._loading = False
            self.errorOccurred.emit("无法向播放内核发送打开文件指令")
            self.playbackEnded.emit("error")
        self._activate_window()
        return ok

    def _activate_window(self) -> None:
        w = self._render_widget
        if w is not None:
            try:
                w.update()
            except Exception:
                pass

    def stop(self) -> None:
        if self.ctx is None:
            return
        self._loading = False
        self._eof_emitted = False
        self.cached["pause"] = False
        self.command("stop")
        self.cached["time-pos"] = 0.0
        self.cached["duration"] = 0.0
        self.stopped.emit()

    def _path_matches(self, current: str | None, target: str) -> bool:
        if not current:
            return False
        a = current.replace("\\", "/").rstrip("/")
        b = str(Path(target)).replace("\\", "/").rstrip("/")
        if os.name == "nt":
            return a.lower() == b.lower() or Path(a).name.lower() == Path(b).name.lower()
        return a == b or Path(a).name == Path(b).name

    def _finish_loading(self) -> None:
        self._loading = False
        d = self._get_double("duration")
        if d is not None and abs(d - float(self.cached.get("duration") or 0.0)) > 0.005:
            self.cached["duration"] = d
            self.durationChanged.emit(d)
        t = self._get_double("time-pos")
        if t is not None:
            self.cached["time-pos"] = t
        if self._pending_start > 0.05:
            self.command("seek", f"{self._pending_start:.3f}", "absolute+exact")
            self.cached["time-pos"] = self._pending_start
        if self._pending_pause is not None:
            self.set_property("pause", bool(self._pending_pause))
            if bool(self.cached.get("pause")) != bool(self._pending_pause):
                self.cached["pause"] = bool(self._pending_pause)
                self.pauseChanged.emit(bool(self._pending_pause))
            self._pending_pause = None
        self._pending_start = 0.0
        self._eof_emitted = False
        if not self._external_subs_loaded:
            self._external_subs_loaded = True
            if bool(self.settings.get("sub_auto", True)):
                self._load_external_subtitles(self._load_path)
        self._refresh_tracks(force=True)
        self._refresh_chapters(force=True)
        self._refresh_devices(force=True)
        self.fileLoaded.emit(self._load_path)
        self._after_file_loaded()

    def _after_file_loaded(self) -> None:
        # 允许测试/界面注入额外处理
        pass

    def _load_external_subtitles(self, media_path: str) -> None:
        if not media_path:
            return
        try:
            p = Path(media_path)
            folder = p.parent
            base = p.stem.lower()
            if not folder.is_dir():
                return
            found: list[Path] = []
            for entry in folder.iterdir():
                try:
                    if not entry.is_file() or entry.suffix.lower() not in self.SUBTITLE_EXTS:
                        continue
                    stem = entry.stem.lower()
                    if stem == base or stem.startswith(base + ".") or stem.startswith(base + "_"):
                        found.append(entry)
                except OSError:
                    continue
            found.sort(key=lambda f: (0 if f.stem.lower() == base else 1, f.name.lower()))
            existing: set[str] = set()
            for t in self.cached.get("track-list", []):
                fn = t.get("external-filename") or ""
                if fn:
                    existing.add(os.path.normcase(os.path.normpath(fn)).replace("\\", "/").lower())
            for idx, sub in enumerate(found):
                key = os.path.normcase(os.path.normpath(str(sub))).replace("\\", "/").lower()
                if key in existing:
                    continue
                self.command("sub-add", _mpv_path(str(sub)), "select" if idx == 0 else "cached")
        except Exception:
            pass

    # ------------------------------------------------------------------ playback controls
    def toggle_pause(self) -> None:
        cur = self.cached.get("pause")
        if self._loading:
            self._pending_pause = not bool(cur)
        self.set_pause(not bool(cur))

    def set_pause(self, paused: bool) -> None:
        if self.set_property("pause", bool(paused)):
            self.cached["pause"] = bool(paused)
            self.pauseChanged.emit(bool(paused))

    def is_paused(self) -> bool:
        return bool(self.cached.get("pause"))

    def seek_absolute(self, seconds: float) -> None:
        dur = float(self.cached.get("duration") or 0.0)
        t = max(0.0, float(seconds))
        if dur > 0:
            t = min(t, dur)
        self.command("seek", f"{t:.3f}", "absolute+exact")
        self.cached["time-pos"] = t
        self._eof_emitted = False

    def seek_relative(self, delta: float) -> None:
        dur = float(self.cached.get("duration") or 0.0)
        cur = float(self.cached.get("time-pos") or 0.0)
        target = max(0.0, cur + float(delta))
        if dur > 0:
            target = min(target, dur)
        self.command("seek", f"{target:.3f}", "absolute+exact")
        self.cached["time-pos"] = target
        self._eof_emitted = False

    def set_speed(self, value: float) -> None:
        value = max(0.5, min(8.0, float(value)))
        if self.set_property("speed", round(value, 3)):
            self.cached["speed"] = value
            self.speedChanged.emit(value)

    def set_volume(self, value: float) -> None:
        value = max(0.0, min(100.0, float(value)))
        if self.set_property("volume", round(value, 2)):
            self.cached["volume"] = value
            self.volumeChanged.emit(value)

    def set_mute(self, muted: bool) -> None:
        if self.set_property("mute", bool(muted)):
            self.cached["mute"] = bool(muted)
            self.muteChanged.emit(bool(muted))

    def get_time_pos(self, callback: Callable[[float], None] | None = None) -> float:
        value = float(self.cached.get("time-pos") or 0.0)
        if callback is not None:
            try:
                callback(value)
            except Exception:
                pass
        return value

    def request_time_pos(self) -> None:
        if self.ctx is None:
            return
        val = self._get_double("time-pos")
        if val is not None:
            self.cached["time-pos"] = val

    def get_duration(self) -> float:
        return float(self.cached.get("duration") or 0.0)

    def get_property(self, name: str, callback: Callable[[Any], None] | None = None) -> Any:
        value = self.cached.get(name)
        if callback is not None:
            try:
                callback(value)
            except Exception:
                pass
        return value

    # ------------------------------------------------------------------ tracks / chapters / devices
    def tracks(self) -> list[dict[str, Any]]:
        return list(self.cached.get("track-list") or [])

    def tracks_of_type(self, kind: str) -> list[dict[str, Any]]:
        return [t for t in self.tracks() if str(t.get("type", "")).lower() == kind]

    def subtitle_tracks(self) -> list[dict[str, Any]]:
        return self.tracks_of_type("sub")

    def audio_tracks(self) -> list[dict[str, Any]]:
        return self.tracks_of_type("audio")

    def video_tracks(self) -> list[dict[str, Any]]:
        return self.tracks_of_type("video")

    def set_track(self, kind: str, track_id: Any) -> bool:
        prop = {"sub": "sid", "audio": "aid", "video": "vid"}.get(kind)
        if prop is None:
            return False
        val = "no" if track_id in (None, "", "no", -1, "none") else str(track_id)
        ok = self.set_property(prop, val)
        if ok:
            self.cached[prop] = None if val == "no" else (int(track_id) if str(track_id).isdigit() else val)
            self._refresh_tracks(force=True)
        return ok

    def add_subtitle(self, path: str) -> bool:
        ok = self.command("sub-add", _mpv_path(str(path)), "select")
        if ok:
            QTimer.singleShot(180, lambda: self._refresh_tracks(force=True))
        return ok

    def load_external_subtitles_for(self, media_path: str) -> None:
        self._load_external_subtitles(media_path)
        QTimer.singleShot(120, lambda: self._refresh_tracks(force=True))

    def _refresh_tracks(self, force: bool = False) -> None:
        if self.ctx is None:
            return
        raw = self._get_node("track-list")
        if not isinstance(raw, list):
            raw = []
        tracks: list[dict[str, Any]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            t = {str(k): v for k, v in item.items()}
            tracks.append(t)
        selected = {"sid": None, "aid": None, "vid": None}
        for t in tracks:
            if t.get("selected"):
                typ = str(t.get("type", "")).lower()
                if typ == "sub":
                    selected["sid"] = t.get("id")
                elif typ == "audio":
                    selected["aid"] = t.get("id")
                elif typ == "video":
                    selected["vid"] = t.get("id")
        sig = repr(tracks)
        changed = False
        for k, v in selected.items():
            if self.cached.get(k) != v:
                self.cached[k] = v
                changed = True
        if force or changed or sig != self._last_track_sig:
            self._last_track_sig = sig
            self.cached["track-list"] = tracks
            self.tracksChanged.emit()

    def _refresh_chapters(self, force: bool = False) -> None:
        if self.ctx is None:
            return
        raw = self._get_node("chapter-list")
        chapters = raw if isinstance(raw, list) else []
        sig = repr(chapters)
        if force or sig != self._last_chapter_sig:
            self._last_chapter_sig = sig
            self.cached["chapter-list"] = chapters
            self.chaptersChanged.emit(list(chapters))

    def _refresh_devices(self, force: bool = False) -> None:
        if self.ctx is None:
            return
        raw = self._get_node("audio-device-list")
        devices = raw if isinstance(raw, list) else []
        sig = repr(devices)
        if force or sig != self._last_device_sig:
            self._last_device_sig = sig
            self.cached["audio-device-list"] = devices
            self.audioDevicesChanged.emit(list(devices))

    def _refresh_static_lists(self) -> None:
        self._refresh_tracks(force=True)
        self._refresh_chapters(force=True)
        self._refresh_devices(force=True)

    def audio_device_list(self) -> list[dict[str, Any]]:
        return list(self.cached.get("audio-device-list") or [])

    def set_audio_device(self, device: str) -> bool:
        device = (device or "auto").strip() or "auto"
        ok = self.set_property("audio-device", device)
        if ok:
            self.settings["audio_device"] = device
        return ok

    # ------------------------------------------------------------------ audio / video / subtitle settings
    def apply_audio_filters(self, settings: dict[str, Any] | None = None) -> None:
        if self.ctx is None:
            return
        s = settings or self.settings
        filters: list[str] = []
        bands = s.get("eq_bands") or [0, 0, 0, 0, 0]
        if s.get("eq_enabled"):
            for freq, gain in zip((60, 230, 910, 3600, 14000), bands):
                try:
                    gain_f = float(gain)
                except Exception:
                    gain_f = 0.0
                if abs(gain_f) >= 0.05:
                    filters.append(f"equalizer=f={freq}:t=q:w=1.4:g={gain_f:.1f}")
        norm = bool(s.get("normalize_audio"))
        if norm:
            filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
        ok = False
        if filters:
            ok = self.set_property("af", ",".join(filters))
            if not ok and norm:
                # 某些精简构建可能缺少 loudnorm，退回到仅均衡器
                only_eq = [f for f in filters if not f.startswith("loudnorm")]
                ok = self.set_property("af", ",".join(only_eq)) if only_eq else self.set_property("af", "")
        if not filters:
            self.set_property("af", "")
        mono = bool(s.get("mono_mix"))
        self.set_property("audio-channels", "mono" if mono else "auto")

    def apply_audio_eq(self, settings: dict[str, Any] | None = None) -> None:
        self.apply_audio_filters(settings)

    def apply_settings(self, settings: dict[str, Any]) -> None:
        self.settings = dict(settings)
        s = self.settings
        if self.ctx is None:
            return
        for key in ("brightness", "contrast", "saturation", "gamma"):
            self.set_property(key, s.get(key, 0) or 0)
        self.set_property("hwdec", os.environ.get("ZERO_PLAYER_HWDEC") or s.get("hwdec", "auto-safe"))
        self.set_property("video-aspect-override", aspect_override_value(s.get("aspect", "original")))
        self.set_property("deinterlace", bool(s.get("deinterlace", False)))
        self.set_property("deband", bool(s.get("deband", True)))
        self.set_property("interpolation", bool(s.get("motion_smooth", False)))
        if bool(s.get("dv_mode", True)):
            if s.get("tone_mapping"):
                self.set_property("tone-mapping", s["tone_mapping"])
        else:
            self.set_property("tone-mapping", "clip")
        self.apply_audio_filters(s)
        self.set_audio_device(s.get("audio_device", "auto"))
        self.set_property("sub-font", s.get("sub_font", "Microsoft YaHei"))
        self.set_property("sub-font-size", s.get("sub_size", 44))
        self.set_property("sub-border-size", s.get("sub_outline", 2.4))
        self.set_property("sub-pos", sub_pos_from_margin(s.get("sub_margin", 48)))
        self.set_property("sub-color", s.get("sub_color", "#FFFFFF"))
        self.set_property("sub-border-color", s.get("sub_outline_color", "#000000"))
        self.set_property("sub-delay", s.get("sub_delay", 0.0) or 0.0)
        self.set_property("audio-delay", s.get("audio_delay", 0.0) or 0.0)
        self.set_volume(float(s.get("volume", 100)))

    def restart_with_settings(self, settings: dict[str, Any]) -> None:
        """应用设置；若正在播放则从当前位置继续（用于硬件解码等切换）。"""
        self.apply_settings(settings)
        if self.ctx is None:
            return
        t = float(self.cached.get("time-pos") or 0.0)
        if self._load_path:
            self.load(self._load_path, start=t, pause=bool(self.cached.get("pause")))

    # ------------------------------------------------------------------ screenshot
    def screenshot(self, path: str, with_subs: bool = True) -> bool:
        if self.ctx is None:
            return False
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        target = Path(path).resolve()
        self._shot_pending = (str(target), time.monotonic())
        mode = "subtitles" if with_subs else "video"
        ok = self.command("screenshot-to-file", _mpv_path(str(target)), mode)
        if not ok:
            self._shot_pending = None
            self.screenshotFinished.emit(False, str(target))
        return ok

    # ------------------------------------------------------------------ polling
    def _poll(self) -> None:
        if self.ctx is None:
            return
        self._tick += 1
        now = time.monotonic()
        # 时间 / 时长 / 暂停 / 音量等
        tp = self._get_double("time-pos")
        if tp is not None:
            self.cached["time-pos"] = tp

        if self._loading:
            elapsed = now - self._load_started_at
            cur_path = self._get_str("path")
            matched = self._path_matches(cur_path, self._load_path)
            dur_probe = self._get_double("duration")
            if (matched and (dur_probe is not None or elapsed > 0.45)) or elapsed > 1.4:
                self._finish_loading()
            elif elapsed > 4.0:
                self._loading = False
                msg = "无法播放该文件：格式不受支持或文件已损坏"
                self.errorOccurred.emit(msg)
                self.playbackEnded.emit("error")
                return

        dur = self._get_double("duration")
        if dur is not None and abs(dur - float(self.cached.get("duration") or 0.0)) > 0.01:
            self.cached["duration"] = dur
            self.durationChanged.emit(dur)

        pause = self._get_flag("pause")
        if pause is not None and pause != bool(self.cached.get("pause")) and not self._loading:
            self.cached["pause"] = pause
            self.pauseChanged.emit(pause)

        if not self._loading:
            eof = self._get_flag("eof-reached")
            if eof is True and not self._eof_emitted:
                self._eof_emitted = True
                self.cached["eof-reached"] = True
                self.playbackEnded.emit("eof")
            elif eof is False:
                self.cached["eof-reached"] = False

        # 定期刷新列表（较费一些，但 80ms 轮询下每 5 次一次）
        if self._tick % 5 == 0 and not self._loading:
            self._refresh_tracks()
        if self._tick % 20 == 0 and not self._loading:
            self._refresh_chapters()
        if self._tick % 25 == 0:
            self._refresh_devices()

        # 截图落盘检查
        if self._shot_pending is not None:
            p, ts = self._shot_pending
            try:
                done = Path(p).is_file() and Path(p).stat().st_size > 0
            except OSError:
                done = False
            if done or now - ts > 3.0:
                self._shot_pending = None
                self.screenshotFinished.emit(done, p)