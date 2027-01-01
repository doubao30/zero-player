"""应用数据、默认设置和持久化。"""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any

from . import APP_VERSION
from .formats import all_extensions
from .paths import data_dir


def _default_vo() -> str:
    return "gpu-next" if os.name == "nt" else "gpu"


DEFAULT_SETTINGS: dict[str, Any] = {
    # 常规
    "resume_playback": True,         # 仅视频：继续上次播放位置（音频不记录进度）
    "remember_recent": True,         # 记录最近打开
    "check_updates_on_start": True,  # 启动时检查更新
    "play_mode": "sequential",       # 播放模式：shuffle / repeat_one / sequential / list_loop
    "associations": all_extensions(),
    # 截图
    "screenshot_dir": "",            # 空 = 图片\Zero Player
    "screenshot_format": "png",
    "screenshot_with_subtitles": True,
    # 音频
    "audio_device": "auto",
    "audio_track": "auto",
    "mono_mix": False,
    "normalize_audio": False,
    "volume": 100,
    "audio_delay": 0.0,
    "eq_enabled": True,              # 均衡器默认开启（0 dB 时等同于直通）
    "eq_bands": [0, 0, 0, 0, 0],     # 60Hz, 230Hz, 910Hz, 3.6kHz, 14kHz (-12..12 dB)
    "default_speed": 1.0,
    # 视频
    "hwdec": "auto-safe",
    "vo": _default_vo(),
    "deinterlace": False,
    "deband": True,
    "motion_smooth": False,
    "tone_mapping": "bt.2390",
    "dv_mode": True,                # 杜比视界 / HDR 色调映射
    "aspect": "original",           # 画面比例：original / 16:9 / 4:3 ...
    "brightness": 0,                # -100..100
    "contrast": 0,
    "saturation": 0,
    "gamma": 0,
    "video_track": "auto",
    # 字幕
    "sub_auto": True,
    "sub_font": "Microsoft YaHei",
    "sub_size": 44,
    "sub_color": "#FFFFFF",
    "sub_outline_color": "#000000",
    "sub_outline": 2.4,
    "sub_margin": 48,
    "sub_delay": 0.0,
    "sub_track": "auto",
}

SCHEMA_VERSION = 2


class AppData:
    """library.json：设置、最近记录、播放位置、文件关联选择统一存储。"""

    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "library.json")
        self.settings: dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.recent_audio: list[dict[str, Any]] = []
        self.recent_video: list[dict[str, Any]] = []
        self.positions: dict[str, dict[str, Any]] = {}
        self.load()

    # ------------------------------------------------------------------ load/save
    def load(self) -> None:
        if not self.path.exists():
            if not self.settings.get("associations"):
                self.settings["associations"] = all_extensions()
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            # 数据损坏时保留一份备份，避免直接覆盖用户数据
            try:
                self.path.replace(self.path.with_suffix(".corrupt.json"))
            except Exception:
                pass
            return
        settings = raw.get("settings") if isinstance(raw, dict) else None
        if isinstance(settings, dict):
            merged = copy.deepcopy(DEFAULT_SETTINGS)
            for k, v in settings.items():
                if k in merged:
                    merged[k] = v
            # 列表类型校验
            bands = merged.get("eq_bands")
            if not isinstance(bands, list) or len(bands) != 5:
                merged["eq_bands"] = [0, 0, 0, 0, 0]
            if not isinstance(merged.get("associations"), list):
                merged["associations"] = all_extensions()
            merged["associations"] = [e for e in merged["associations"] if isinstance(e, str)]
            # v1.3.0：文件关联扩展名大幅扩充，旧版数据自动合并为完整格式清单
            if int(raw.get("schema", 1) or 1) < 2:
                merged["associations"] = all_extensions()
            self.settings = merged
        self.recent_audio = raw.get("recent_audio") or [] if isinstance(raw, dict) else []
        self.recent_video = raw.get("recent_video") or [] if isinstance(raw, dict) else []
        self.positions = raw.get("positions") or {} if isinstance(raw, dict) else {}
        if not isinstance(self.recent_audio, list):
            self.recent_audio = []
        if not isinstance(self.recent_video, list):
            self.recent_video = []
        if not isinstance(self.positions, dict):
            self.positions = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": SCHEMA_VERSION,
            "app_version": APP_VERSION,
            "settings": self.settings,
            "recent_audio": self.recent_audio,
            "recent_video": self.recent_video,
            "positions": self.positions,
        }
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except Exception:
            try:
                if tmp.exists():
                    tmp.unlink()
            except Exception:
                pass
            raise

    # ------------------------------------------------------------------ settings
    def get(self, key: str, default: Any = None) -> Any:
        return self.settings.get(key, DEFAULT_SETTINGS.get(key, default))

    def update_settings(self, values: dict[str, Any], save: bool = True) -> None:
        for k, v in values.items():
            if k in DEFAULT_SETTINGS:
                self.settings[k] = v
        if save:
            self.save()

    def reset_settings(self) -> None:
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.save()

    # ------------------------------------------------------------------ positions
    def get_position(self, path: str) -> dict[str, Any]:
        return self.positions.get(_pos_key(path), {})

    def set_position(self, path: str, position: float, duration: float, cover_position: float | None = None) -> None:
        k = _pos_key(path)
        if duration and duration > 0:
            position = max(0.0, min(float(position), float(duration)))
            if cover_position is None:
                cover_position = position
            else:
                cover_position = max(0.0, min(float(cover_position), float(duration)))
        entry: dict[str, Any] = {"position": round(float(position), 3), "duration": round(float(duration), 3)}
        if cover_position is not None:
            entry["cover_position"] = round(float(cover_position), 3)
        self.positions[k] = entry
        # 控制体积
        if len(self.positions) > 400:
            keys = list(self.positions.keys())[: len(self.positions) - 400]
            for kk in keys:
                self.positions.pop(kk, None)

    def clear_position(self, path: str) -> None:
        self.positions.pop(_pos_key(path), None)


def _pos_key(path: str) -> str:
    try:
        return str(Path(path).resolve())
    except Exception:
        return str(path)