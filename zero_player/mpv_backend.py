"""mpv 播放内核控制器：JSON IPC、嵌入窗口、属性与滤镜控制。"""
from __future__ import annotations

import json
import logging
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal

from .paths import log_file_path, mpv_executable

log = logging.getLogger(__name__)

_EQ_FREQS = [60, 230, 910, 3600, 14000]


class MpvError(Exception):
    pass


class MpvController(QObject):
    started = Signal()
    stopped = Signal()
    fileLoaded = Signal()
    startFile = Signal()
    playbackEnded = Signal(str)          # eof / stop / error / redirect / quit
    propertyChanged = Signal(str, object)
    tracksChanged = Signal(list)
    chaptersChanged = Signal(list)
    audioDevicesChanged = Signal(list)
    pauseChanged = Signal(bool)
    durationChanged = Signal(float)
    mediaTitleChanged = Signal(str)
    speedChanged = Signal(float)
    volumeChanged = Signal(int)
    muteChanged = Signal(bool)
    screenshotFinished = Signal(bool, str)
    errorOccurred = Signal(str)
    logMessage = Signal(str)

    _counter = 0
    _counter_lock = threading.Lock()

    def __init__(self, settings: dict[str, Any] | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self.settings: dict[str, Any] = dict(settings or {})
        self._proc: subprocess.Popen | None = None
        self._reader: threading.Thread | None = None
        self._reader_stop = threading.Event()
        self._write_lock = threading.Lock()
        self._pending_lock = threading.Lock()
        self._pending: dict[int, Callable[[Any, str, dict], None]] = {}
        self._rid = 0
        self._fd: int | None = None
        self._sock: socket.socket | None = None
        self._buf = b""
        self._ipc_path = ""
        self._cache: dict[str, Any] = {}
        self._observe_ids: dict[int, str] = {}
        self._next_obs = 1
        self._alive = False
        self._pending_start = 0.0
        self._pending_pause: bool | None = None
        self._expected_stop = False
        self._wid: int | None = None
        self._log_fp = None
        self._last_error = ""

    # ------------------------------------------------------------------ helpers
    @property
    def running(self) -> bool:
        return bool(self._proc is not None and self._proc.poll() is None and self._alive)

    def cached(self, name: str, default: Any = None) -> Any:
        return self._cache.get(name, default)

    def _next_request_id(self) -> int:
        with self._pending_lock:
            self._rid += 1
            return self._rid

    @staticmethod
    def _mpv_path(path: str | Path) -> str:
        try:
            return Path(path).resolve().as_posix()
        except Exception:
            return str(path).replace("\\", "/")

    def _attr(self, key: str, default: Any = None) -> Any:
        v = self.settings.get(key, default)
        return default if v is None else v

    def build_args(self, wid: int | None) -> list[str]:
        exe = mpv_executable()
        if not exe:
            raise MpvError("未找到 mpv 播放内核（mpv.exe / mpv）")
        s = self.settings
        args: list[str] = [
            str(exe),
            "--no-config", "--idle=yes", "--force-window=" + ("yes" if wid else "no"),
            "--keep-open=no", "--no-input-default-bindings", "--input-vo-keyboard=no",
            "--osc=no", "--osd-level=0", "--load-scripts=no", "--audio-display=no",
            "--resume-playback=no", "--save-position-on-quit=no", "--terminal=no",
            "--msg-level=all=error",
        ]
        ipc = self._ipc_path
        args.append(f"--input-ipc-server={ipc}")
        if wid:
            args.append(f"--wid={int(wid)}")
        vo = os.environ.get("ZERO_PLAYER_VO") or str(self._attr("vo", "gpu-next" if os.name == "nt" else "gpu"))
        hwdec = os.environ.get("ZERO_PLAYER_HWDEC") or str(self._attr("hwdec", "auto-safe"))
        if vo in ("auto", ""):
            vo = "gpu-next" if os.name == "nt" else "gpu"
        args += [f"--vo={vo}", f"--hwdec={hwdec}"]
        if vo.startswith("gpu"):
            args += ["--gpu-api=auto"]
        if vo == "gpu-next":
            args += ["--target-colorspace-hint=yes"]
        args += [
            "--tone-mapping=" + str(self._attr("tone_mapping", "bt.2390")),
            "--hdr-compute-peak=yes",
            "--video-sync=" + ("display-resample" if self._attr("motion_smooth", False) else "audio"),
            "--interpolation=" + ("yes" if self._attr("motion_smooth", False) else "no"),
            "--tscale=oversample",
            "--deband=" + ("yes" if self._attr("deband", True) else "no"),
            "--deinterlace=" + ("yes" if self._attr("deinterlace", False) else "no"),
            "--sub-auto=" + ("fuzzy" if self._attr("sub_auto", True) else "no"),
            "--sub-codepage=utf8:gb18030:big5",
            "--slang=chi,zh,zho,chs,cht,zh-cn,zh-tw,en,eng",
            "--alang=chi,zh,zho,jpn,eng",
            "--embeddedfonts=yes",
            "--sub-font=" + str(self._attr("sub_font", "Microsoft YaHei")),
            "--sub-font-size=" + str(self._attr("sub_size", 44)),
            "--sub-border-size=" + str(self._attr("sub_outline", 2.4)),
            "--sub-shadow-offset=0",
            "--sub-color=" + str(self._attr("sub_color", "#FFFFFF")),
            "--sub-border-color=" + str(self._attr("sub_outline_color", "#000000")),
            "--sub-margin-y=" + str(self._attr("sub_margin", 48)),
            "--sub-delay=" + str(self._attr("sub_delay", 0.0)),
            "--volume=" + str(int(self._attr("volume", 100))),
            "--mute=no",
            "--speed=" + str(float(self._attr("default_speed", 1.0) or 1.0)),
            "--audio-channels=" + ("mono" if self._attr("mono_mix", False) else "auto-safe"),
        ]
        af = self.build_audio_filter()
        if af:
            args.append("--af=" + af)
        ao = os.environ.get("ZERO_PLAYER_AO")
        if ao:
            args.append(f"--ao={ao}")
        args.append("--")
        return args

    def build_audio_filter(self) -> str:
        s = self.settings
        filters: list[str] = []
        if s.get("eq_enabled"):
            bands = s.get("eq_bands") or [0, 0, 0, 0, 0]
            for freq, gain in zip(_EQ_FREQS, bands):
                try:
                    gain_f = float(gain)
                except Exception:
                    gain_f = 0.0
                if abs(gain_f) > 0.05:
                    filters.append(f"equalizer=f={freq}:t=q:w=1:g={gain_f:.2f}")
        if s.get("normalize_audio"):
            filters.append("dynaudnorm=f=250:g=15:p=0.9")
        return ",".join(filters)

    # ------------------------------------------------------------------ start / stop
    def start(self, wid: int | None = None, timeout: float = 12.0) -> bool:
        self.shutdown()
        self._wid = wid
        self._expected_stop = False
        self._last_error = ""
        if os.name == "nt":
            with MpvController._counter_lock:
                MpvController._counter += 1
                n = MpvController._counter
            self._ipc_path = rf"\\.\pipe\zeroplayer-{os.getpid()}-{n}-{int(time.time() * 1000) % 100000}"
        else:
            self._ipc_path = os.path.join(tempfile.gettempdir(), f"zeroplayer-{os.getpid()}-{int(time.time() * 1000) % 100000}.sock")
            try:
                if os.path.exists(self._ipc_path):
                    os.unlink(self._ipc_path)
            except OSError:
                pass
        args = self.build_args(wid)
        self._cache = {}
        log_path = os.environ.get("ZERO_PLAYER_MPV_LOG")
        if log_path:
            self._log_fp = open(log_path, "ab", buffering=0)
            stderr_target = self._log_fp
        else:
            stderr_target = subprocess.DEVNULL
        kwargs: dict[str, Any] = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        else:
            kwargs["start_new_session"] = True
        try:
            self._proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=stderr_target, **kwargs)
        except Exception as e:
            raise MpvError(f"无法启动 mpv：{e}") from e

        # 等待 IPC 就绪
        deadline = time.monotonic() + timeout
        connected = False
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                break
            try:
                if os.name == "nt":
                    self._fd = os.open(self._ipc_path, os.O_RDWR | getattr(os, "O_BINARY", 0))
                    connected = True
                    break
                else:
                    if os.path.exists(self._ipc_path):
                        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                        sock.settimeout(1.0)
                        sock.connect(self._ipc_path)
                        sock.settimeout(None)
                        self._sock = sock
                        connected = True
                        break
            except (FileNotFoundError, ConnectionRefusedError, OSError):
                time.sleep(0.05)
        if not connected:
            rc = self._proc.poll()
            self.shutdown()
            raise MpvError(f"mpv 内核启动失败（退出码 {rc}）")

        self._alive = True
        self._reader_stop.clear()
        self._reader = threading.Thread(target=self._reader_loop, name="mpv-ipc-reader", daemon=True)
        self._reader.start()
        # 观察常用属性
        self._observe_ids.clear()
        self._next_obs = 1
        for name in ("pause", "duration", "eof-reached", "track-list", "chapter-list",
                     "audio-device-list", "speed", "volume", "mute", "media-title",
                     "sid", "aid", "vid", "filtered-metadata", "path", "time-pos",
                     "video-params", "audio-params", "seekable"):
            oid = self._next_obs
            self._next_obs += 1
            self._observe_ids[oid] = name
            self.command("observe_property", oid, name)
        # 初始化当前设置（部分属性 loadfile 之后仍会保留）
        self.apply_settings(self.settings, initial=True)
        self.started.emit()
        return True

    def shutdown(self) -> None:
        self._expected_stop = True
        self._alive = False
        self._reader_stop.set()
        proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                self._send_raw({"command": ["quit"]})
            except Exception:
                pass
        # 关闭传输以唤醒读取线程
        try:
            if self._sock is not None:
                try:
                    self._sock.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass
                self._sock.close()
        except Exception:
            pass
        self._sock = None
        try:
            if self._fd is not None:
                os.close(self._fd)
        except Exception:
            pass
        self._fd = None
        if proc is not None:
            try:
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.terminate()
                    proc.wait(timeout=1.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
        self._proc = None
        if self._reader is not None and self._reader is not threading.current_thread():
            self._reader.join(timeout=1.0)
        self._reader = None
        with self._pending_lock:
            self._pending.clear()
        if self._log_fp is not None:
            try:
                self._log_fp.close()
            except Exception:
                pass
            self._log_fp = None
        if os.name != "nt":
            try:
                if self._ipc_path and os.path.exists(self._ipc_path):
                    os.unlink(self._ipc_path)
            except OSError:
                pass
        self._alive = False

    # ------------------------------------------------------------------ IPC
    def _send_raw(self, payload: dict) -> None:
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        if not self._alive and payload.get("command") != ["quit"]:
            raise MpvError("mpv 内核未运行")
        with self._write_lock:
            if os.name == "nt":
                if self._fd is None:
                    raise MpvError("IPC 未连接")
                view = memoryview(data)
                while view:
                    n = os.write(self._fd, view)
                    view = view[n:]
            else:
                if self._sock is None:
                    raise MpvError("IPC 未连接")
                self._sock.sendall(data)

    def command(self, *args: Any, callback: Callable[[Any, str, dict], None] | None = None) -> int | None:
        if not self._alive:
            return None
        rid = self._next_request_id()
        if callback is not None:
            with self._pending_lock:
                self._pending[rid] = callback
        try:
            self._send_raw({"command": list(args), "request_id": rid})
        except Exception as e:
            with self._pending_lock:
                self._pending.pop(rid, None)
            log.debug("mpv 命令发送失败 %s: %s", args, e)
            return None
        return rid

    def get_property(self, name: str, callback: Callable[[Any, str, dict], None] | None = None) -> int | None:
        return self.command("get_property", name, callback=callback)

    def get_property_sync(self, name: str, timeout: float = 2.0) -> Any:
        ev = threading.Event()
        box: dict[str, Any] = {}

        def _cb(data: Any, err: str, _msg: dict) -> None:
            box["data"] = data
            box["error"] = err
            ev.set()

        if self.get_property(name, _cb) is None:
            return None
        ev.wait(timeout)
        return box.get("data") if box.get("error") in ("success", None) else None

    def set_property(self, name: str, value: Any, callback: Callable | None = None) -> int | None:
        return self.command("set_property", name, value, callback=callback)

    # ------------------------------------------------------------------ reader
    def _reader_loop(self) -> None:
        try:
            if os.name == "nt":
                self._reader_loop_win()
            else:
                self._reader_loop_unix()
        except Exception as e:
            if not self._reader_stop.is_set():
                log.debug("mpv reader 结束: %s", e)
        finally:
            if not self._reader_stop.is_set() and not self._expected_stop:
                # mpv 进程意外退出
                self._alive = False
                self.errorOccurred.emit("播放内核已停止")

    def _reader_loop_unix(self) -> None:
        sock = self._sock
        if sock is None:
            return
        f = sock.makefile("rb")
        try:
            while not self._reader_stop.is_set():
                try:
                    line = f.readline()
                except (OSError, ValueError):
                    break
                if not line:
                    break
                self._handle_line(line)
        finally:
            try:
                f.close()
            except Exception:
                pass

    def _reader_loop_win(self) -> None:
        buf = b""
        while not self._reader_stop.is_set() and self._fd is not None:
            try:
                chunk = os.read(self._fd, 65536)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self._handle_line(line)

    def _handle_line(self, line: bytes) -> None:
        line = line.strip()
        if not line:
            return
        try:
            msg = json.loads(line.decode("utf-8", "replace"))
        except Exception:
            return
        if not isinstance(msg, dict):
            return
        # 回复（命令或属性读取）
        if "request_id" in msg and msg.get("event") is None:
            rid = msg.get("request_id")
            with self._pending_lock:
                cb = self._pending.pop(rid, None)
            if cb is not None:
                try:
                    cb(msg.get("data"), str(msg.get("error") or "success"), msg)
                except Exception:
                    log.exception("mpv 回调异常")
            return
        event = msg.get("event")
        if event == "property-change":
            name = msg.get("name") or self._observe_ids.get(msg.get("id"), "")
            data = msg.get("data")
            self._cache[name] = data
            self._emit_property(name, data)
        elif event == "file-loaded":
            self._on_file_loaded()
        elif event == "start-file":
            self.startFile.emit()
        elif event == "end-file":
            reason = str(msg.get("reason") or "")
            if reason == "error":
                self._last_error = str(msg.get("file_error") or msg.get("error") or "无法播放该文件")
            if reason != "stop" or not self._expected_stop:
                self.playbackEnded.emit(reason)
        elif event == "shutdown":
            pass

    def _emit_property(self, name: str, data: Any) -> None:
        if name == "pause":
            self.pauseChanged.emit(bool(data))
        elif name == "duration":
            self.durationChanged.emit(float(data or 0.0))
        elif name == "track-list":
            self.tracksChanged.emit(list(data or []))
        elif name == "chapter-list":
            self.chaptersChanged.emit(list(data or []))
        elif name == "audio-device-list":
            self.audioDevicesChanged.emit(list(data or []))
        elif name == "media-title":
            self.mediaTitleChanged.emit(str(data or ""))
        elif name == "speed":
            try:
                self.speedChanged.emit(float(data))
            except Exception:
                pass
        elif name == "volume":
            try:
                self.volumeChanged.emit(int(round(float(data))))
            except Exception:
                pass
        elif name == "mute":
            self.muteChanged.emit(bool(data))
        self.propertyChanged.emit(name, data)

    def _on_file_loaded(self) -> None:
        if self._pending_start and self._pending_start > 0.05:
            self.command("seek", float(self._pending_start), "absolute+exact")
        self._pending_start = 0.0
        if self._pending_pause is not None:
            self.set_property("pause", bool(self._pending_pause))
            self._pending_pause = None
        # file-loaded 后重新拉取一次完整媒体信息
        self.get_property("track-list")
        self.get_property("chapter-list")
        self.fileLoaded.emit()

    # ------------------------------------------------------------------ playback API
    def load(self, path: str | Path, start: float = 0.0, pause: bool = False) -> None:
        if not self._alive:
            raise MpvError("mpv 内核未启动")
        self._pending_start = max(0.0, float(start or 0.0))
        self._pending_pause = bool(pause)
        self._expected_stop = False
        self._last_error = ""
        self.command("loadfile", self._mpv_path(path), "replace")

    def stop(self) -> None:
        if self._alive:
            self.command("stop")

    def toggle_pause(self) -> None:
        paused = bool(self.cached("pause", False))
        self.set_property("pause", not paused)

    def set_pause(self, paused: bool) -> None:
        self.set_property("pause", bool(paused))

    def seek_absolute(self, seconds: float) -> None:
        self.command("seek", max(0.0, float(seconds)), "absolute+exact")

    def seek_relative(self, delta: float) -> None:
        self.command("seek", float(delta), "relative+exact")

    def set_speed(self, speed: float) -> None:
        speed = max(0.5, min(8.0, round(float(speed), 2)))
        self.set_property("speed", speed)

    def set_volume(self, volume: int) -> None:
        self.set_property("volume", max(0, min(130, int(volume))))

    def set_mute(self, muted: bool) -> None:
        self.set_property("mute", bool(muted))

    def get_time_pos(self) -> float:
        try:
            v = self._cache.get("time-pos")
            return float(v) if v is not None else 0.0
        except Exception:
            return 0.0

    def request_time_pos(self, cb: Callable | None = None) -> None:
        self.get_property("time-pos", callback=cb or (lambda data, err, msg: self._cache.__setitem__("time-pos", data)))

    def get_duration(self) -> float:
        try:
            v = self._cache.get("duration")
            return float(v) if v else 0.0
        except Exception:
            return 0.0

    def is_paused(self) -> bool:
        return bool(self._cache.get("pause", False))

    # ------------------------------------------------------------------ filters / options
    def apply_settings(self, settings: dict[str, Any], initial: bool = False) -> None:
        """应用可运行时修改的设置；vo/hwdec 等启动项仅在下次 start 生效。"""
        self.settings.update(settings or {})
        if not self._alive:
            return
        s = self.settings
        aspect = str(s.get("aspect", "original") or "original")
        aspect = "no" if aspect in ("", "original", "auto", "no", "source") else aspect
        for name, value in (
            ("video-aspect-override", aspect),
            ("deinterlace", "yes" if s.get("deinterlace") else "no"),
            ("deband", "yes" if s.get("deband", True) else "no"),
            ("sub-font", str(s.get("sub_font", "Microsoft YaHei"))),
            ("sub-font-size", float(s.get("sub_size", 44))),
            ("sub-color", str(s.get("sub_color", "#FFFFFF"))),
            ("sub-border-color", str(s.get("sub_outline_color", "#000000"))),
            ("sub-border-size", float(s.get("sub_outline", 2.4))),
            ("sub-margin-y", int(s.get("sub_margin", 48))),
            ("sub-delay", float(s.get("sub_delay", 0.0))),
            ("audio-delay", float(s.get("audio_delay", 0.0))),
        ):
            self.set_property(name, value)
        self.apply_audio_filters(s)

    def apply_audio_filters(self, settings: dict[str, Any] | None = None) -> None:
        if settings is not None:
            self.settings.update(settings)
        if not self._alive:
            return
        s = self.settings
        self.set_property("af", self.build_audio_filter())
        self.set_property("audio-channels", "mono" if s.get("mono_mix") else "auto-safe")

    def apply_audio_eq(self, enabled: bool, bands: list[float], normalize: bool, mono: bool) -> None:
        self.settings["eq_enabled"] = bool(enabled)
        self.settings["eq_bands"] = [float(x) for x in bands]
        self.settings["normalize_audio"] = bool(normalize)
        self.settings["mono_mix"] = bool(mono)
        self.apply_audio_filters()

    def set_audio_device(self, device: str) -> None:
        self.set_property("audio-device", device or "auto")

    def restart_with_settings(self, settings: dict[str, Any], wid: int | None = None) -> bool:
        """vo / hwdec 等启动项变化后，重启内核并尽量保持当前文件与进度。"""
        old_path = self._cache.get("path") or ""
        old_paused = bool(self._cache.get("pause", False))
        old_time = self.get_time_pos()
        self.settings.update(settings or {})
        target_wid = wid if wid is not None else self._wid
        self.start(target_wid)
        if old_path:
            self.load(old_path, start=old_time, pause=old_paused)
        return True

    # ------------------------------------------------------------------ tracks / subtitles
    def tracks(self) -> list[dict]:
        data = self.cached("track-list", [])
        return list(data) if isinstance(data, list) else []

    def subtitle_tracks(self) -> list[dict]:
        return [t for t in self.tracks() if t.get("type") == "sub"]

    def audio_tracks(self) -> list[dict]:
        return [t for t in self.tracks() if t.get("type") == "audio"]

    def video_tracks(self) -> list[dict]:
        return [t for t in self.tracks() if t.get("type") == "video" and not t.get("image")]

    def tracks_of_type(self, kind: str) -> list[dict]:
        if kind == "sub":
            return self.subtitle_tracks()
        if kind == "audio":
            return self.audio_tracks()
        return self.video_tracks()

    def set_track(self, kind: str, track_id: int | str | None) -> None:
        prop = {"sub": "sid", "audio": "aid", "video": "vid"}.get(kind)
        if not prop:
            return
        if track_id in (None, "no", "auto"):
            self.set_property(prop, "no" if track_id == "no" else "auto")
        else:
            self.set_property(prop, int(track_id))

    def add_subtitle(self, path: str | Path) -> None:
        self.command("sub-add", self._mpv_path(path), "select")

    def screenshot(self, path: str | Path, with_subtitles: bool = True) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        flag = "subtitles" if with_subtitles else "video"

        def _cb(_data: Any, err: str, _msg: dict) -> None:
            ok = (err == "success") and p.is_file() and p.stat().st_size > 0
            self.screenshotFinished.emit(ok, str(p) if ok else (err or "截图失败"))

        self.command("screenshot-to-file", self._mpv_path(p), flag, callback=_cb)

    def load_external_subtitles_for(self, media_path: str | Path) -> list[str]:
        """除 mpv 自动匹配外，主动把同名 .srt/.ass/.ssa/.vtt/.sub 加入轨道列表。"""
        added: list[str] = []
        p = Path(media_path)
        stem = p.stem.casefold()
        exts = {".srt", ".ass", ".ssa", ".vtt", ".sub", ".sup"}
        try:
            files = [c for c in p.parent.iterdir()
                     if c.is_file() and c.suffix.lower() in exts and c.stem.casefold() == stem]
        except OSError:
            files = []
        for f in sorted(files):
            self.command("sub-add", self._mpv_path(f), "auto")
            added.append(str(f))
        return added

    def audio_device_list(self) -> list[dict]:
        data = self.cached("audio-device-list", [])
        return list(data) if isinstance(data, list) else []