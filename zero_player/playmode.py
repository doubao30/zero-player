"""播放模式定义：随机、单曲、顺序与列表循环。"""
from __future__ import annotations

PLAY_MODE_LABELS: dict[str, str] = {
    "shuffle": "随机播放",
    "repeat_one": "单曲循环",
    "sequential": "顺序播放",
    "list_loop": "列表循环",
}

PLAY_MODE_HINTS: dict[str, str] = {
    "shuffle": "在当前文件夹的媒体列表里随机播放下一项，不重复当前文件。",
    "repeat_one": "当前文件播放结束后从头重新播放。",
    "sequential": "按列表顺序播放，播到列表末尾后停止。",
    "list_loop": "按列表顺序播放，播到文件夹最后一个后回到第一项继续循环。",
}

PLAY_MODE_ORDER: tuple[str, ...] = ("shuffle", "repeat_one", "sequential", "list_loop")
DEFAULT_PLAY_MODE = "sequential"


def normalize_play_mode(value: object) -> str:
    m = str(value or "").strip().lower()
    if m in PLAY_MODE_LABELS:
        return m
    aliases = {"random": "shuffle", "single": "repeat_one", "repeat": "list_loop", "order": "sequential"}
    return aliases.get(m, DEFAULT_PLAY_MODE)


def play_mode_label(value: object) -> str:
    return PLAY_MODE_LABELS[normalize_play_mode(value)]
