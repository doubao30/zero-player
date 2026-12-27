"""Windows 文件关联（当前用户，无需管理员权限）。"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from . import APP_NAME, APP_ID
from .formats import all_extensions

log = logging.getLogger(__name__)
PROGID_PREFIX = "ZeroPlayer"


def _winreg():
    import winreg
    return winreg


def _set_value(root, subkey: str, name: str | None, value: str) -> None:
    winreg = _winreg()
    with winreg.CreateKeyEx(root, subkey, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def _delete_value(root, subkey: str, name: str) -> None:
    winreg = _winreg()
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def _delete_tree(root, subkey: str) -> None:
    winreg = _winreg()
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
            while True:
                try:
                    child = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _delete_tree(root, subkey + "\\" + child)
        winreg.DeleteKey(root, subkey)
    except OSError:
        pass


def _register_app_identity(exe_path: str, icon_path: str) -> None:
    winreg = _winreg()
    HKCU = winreg.HKEY_CURRENT_USER
    app_key = rf"Software\Classes\Applications\ZeroPlayer.exe"
    _set_value(HKCU, app_key, "FriendlyAppName", APP_NAME)
    _set_value(HKCU, app_key, "ApplicationName", APP_NAME)
    _set_value(HKCU, app_key, "ApplicationCompany", "zeroapp")
    _set_value(HKCU, app_key + r"\DefaultIcon", None, f"{icon_path or exe_path},0")
    _set_value(HKCU, app_key + r"\shell\open\command", None, f'"{exe_path}" "%1"')


def register_associations(selected_exts: list[str] | set[str], exe_path: str | None = None,
                          extra_info: dict | None = None) -> dict:
    """根据选择注册/移除“打开方式”关联。

    只写入 HKCU 下属于 Zero Player 的 ProgID 与 OpenWithProgids 列表，不篡改其他程序的默认关联。
    在 Windows 10/11 中，用户首次可在“打开方式”或“默认应用”里选择 Zero Player。
    """
    result = {"ok": False, "registered": 0, "removed": 0, "skipped": True, "error": ""}
    if os.name != "nt":
        result["error"] = "not-windows"
        return result
    try:
        winreg = _winreg()
        HKCU = winreg.HKEY_CURRENT_USER
        exe_path = str(Path(exe_path or sys.executable).resolve())
        icon_path = exe_path
        selected = {e.lower().lstrip(".") for e in selected_exts}
        _register_app_identity(exe_path, icon_path)

        # 顶层能力注册
        cap = rf"Software\{APP_ID}\Capabilities"
        _set_value(HKCU, cap, "ApplicationName", APP_NAME)
        _set_value(HKCU, cap, "ApplicationDescription", "Zero Player 播放器 — 全格式、4K HDR、本地音视频播放")
        _set_value(HKCU, cap, "ApplicationIcon", f"{icon_path},0")
        _set_value(HKCU, "Software\RegisteredApplications", APP_ID, cap)
        _set_value(HKCU, rf"Software\{APP_ID}", "InstallPath", str(Path(exe_path).parent))
        _set_value(HKCU, rf"Software\{APP_ID}", "Version", "1.0.0")

        for ext in all_extensions():
            prog = f"{PROGID_PREFIX}.{ext}"
            on = ext in selected
            if on:
                _set_value(HKCU, rf"Software\Classes\{prog}", None, f"{APP_NAME} {ext.upper()} 媒体文件")
                _set_value(HKCU, rf"Software\Classes\{prog}", "FriendlyTypeName", f"{APP_NAME} {ext.upper()} 媒体文件")
                _set_value(HKCU, rf"Software\Classes\{prog}\DefaultIcon", None, f"{icon_path},0")
                _set_value(HKCU, rf"Software\Classes\{prog}\shell\open\command", None, f'"{exe_path}" "%1"')
                _set_value(HKCU, rf"Software\Classes\.{ext}\OpenWithProgids", prog, "")
                _set_value(HKCU, cap + r"\FileAssociations", f".{ext}", prog)
                _set_value(HKCU, r"Software\Classes\Applications\ZeroPlayer.exe\SupportedTypes", f".{ext}", "")
                result["registered"] += 1
            else:
                _delete_value(HKCU, rf"Software\Classes\.{ext}\OpenWithProgids", prog)
                _delete_value(HKCU, cap + r"\FileAssociations", f".{ext}")
                _delete_value(HKCU, r"Software\Classes\Applications\ZeroPlayer.exe\SupportedTypes", f".{ext}")
                _delete_tree(HKCU, rf"Software\Classes\{prog}")
                result["removed"] += 1
        result.update(ok=True, skipped=False)
    except Exception as e:  # pragma: no cover - 仅 Windows
        log.exception("注册文件关联失败")
        result["error"] = str(e)
    return result


def open_default_apps_settings() -> bool:
    """打开 Windows“默认应用”设置页。"""
    if os.name != "nt":
        return False
    try:
        os.startfile("ms-settings:defaultapps")  # type: ignore[attr-defined]
        return True
    except Exception:
        try:
            os.startfile("ms-settings:defaultapps")  # type: ignore[attr-defined]
            return True
        except Exception:
            return False


def query_association_status(ext: str) -> str:
    """返回 'zero' / 'other' / 'none'。"""
    if os.name != "nt":
        return "none"
    try:
        winreg = _winreg()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\.{ext}\OpenWithProgids") as k:
            winreg.QueryValueEx(k, f"{PROGID_PREFIX}.{ext}")
        return "zero"
    except OSError:
        return "none"