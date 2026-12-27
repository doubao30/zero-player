"""路径与运行环境工具。"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """源码根目录或 PyInstaller 解包目录。"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent.parent


def assets_dir() -> Path:
    return app_root() / "assets"


def install_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    override = os.environ.get("ZERO_PLAYER_DATA_DIR")
    if override:
        p = Path(override)
    elif os.name == "nt":
        p = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "ZeroPlayer"
    else:
        p = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "ZeroPlayer"
    p.mkdir(parents=True, exist_ok=True)
    return p


def cache_dir() -> Path:
    override = os.environ.get("ZERO_PLAYER_CACHE_DIR")
    if override:
        p = Path(override)
    elif os.name == "nt":
        p = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "ZeroPlayer" / "cache"
    else:
        p = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "ZeroPlayer"
    p.mkdir(parents=True, exist_ok=True)
    return p


def covers_dir() -> Path:
    p = cache_dir() / "covers"
    p.mkdir(parents=True, exist_ok=True)
    return p


def logs_dir() -> Path:
    p = data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_pictures_dir() -> Path:
    """Windows 的“图片”文件夹；Linux 上回退到 ~/Pictures。"""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                            ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

            # FOLDERID_Pictures {33E28130-4E1E-4676-835A-98395C3BC3BB}
            guid = GUID(0x33E28130, 0x4E1E, 0x4676,
                        (ctypes.c_ubyte * 8)(0x83, 0x5A, 0x98, 0x39, 0x5C, 0x3B, 0xC3, 0xBB))
            out = ctypes.c_wchar_p()
            shell32 = ctypes.windll.shell32
            ole32 = ctypes.windll.ole32
            ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
            if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0:
                value = out.value
                if value:
                    p = Path(value)
                    ole32.CoTaskMemFree(out)
                    if p.exists():
                        return p
        except Exception:
            pass
    return Path.home() / "Pictures"


def default_screenshot_dir() -> Path:
    return default_pictures_dir() / "Zero Player"


def resolve_screenshot_dir(settings: dict) -> Path:
    raw = (settings.get("screenshot_dir") or "").strip()
    p = Path(os.path.expandvars(os.path.expanduser(raw))) if raw else default_screenshot_dir()
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        p = default_screenshot_dir()
        p.mkdir(parents=True, exist_ok=True)
    return p


def mpv_executable() -> Path | None:
    """定位 mpv：安装目录 -> 项目 vendor -> PATH。"""
    exe_name = "mpv.exe" if os.name == "nt" else "mpv"
    candidates: list[Path] = []
    env_p = os.environ.get("ZERO_PLAYER_MPV")
    if env_p:
        candidates.append(Path(env_p))
    base = install_dir()
    for root in (base, app_root(), base.parent, app_root().parent):
        candidates += [root / "mpv" / exe_name, root / "vendor" / "mpv-win64" / exe_name]
    for c in candidates:
        if c.is_file():
            return c
    found = shutil.which("mpv")
    return Path(found) if found else None


def log_file_path(name: str = "app.log") -> Path:
    return logs_dir() / name