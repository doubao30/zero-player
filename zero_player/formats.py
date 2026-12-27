"""支持的音视频格式清单与分类。"""
from __future__ import annotations

from pathlib import PurePath

# mpv / FFmpeg 能解封装与解码的常见容器与扩展名。
# 引擎并不局限于下表：未列出的扩展名也会在打开时通过媒体探测自动判断类型。
AUDIO_EXTENSIONS: list[str] = [
    "mp3", "flac", "wav", "m4a", "aac", "ogg", "oga", "opus", "wma", "aiff",
    "aif", "aifc", "ape", "mka", "mp2", "mp1", "mpa", "ac3", "eac3", "dts",
    "dtshd", "truehd", "mlp", "amr", "awb", "mpc", "mpp", "mp+", "wv", "tak",
    "tta", "dsf", "dff", "m4b", "m4r", "m2a", "ra", "ram", "au", "snd", "caf",
    "3ga", "mmf", "ay", "g722", "g726", "g729", "adts", "loas", "latm", "spx",
    "voc", "shn", "ac4", "aa", "aax", "alac", "adm", "cda",
]

VIDEO_EXTENSIONS: list[str] = [
    "mp4", "mkv", "mov", "avi", "wmv", "flv", "f4v", "webm", "m4v", "mpg",
    "mpeg", "mpe", "mpv", "m2v", "ts", "m2ts", "mts", "m2t", "tsv", "tsa",
    "vob", "3gp", "3g2", "ogv", "rm", "rmvb", "asf", "divx", "xvid", "mxf",
    "dv", "wtv", "tp", "trp", "dat", "hevc", "h264", "h265", "av1", "ivf",
    "y4m", "yuv", "amv", "m2p", "pva", "nsv", "roq", "cine", "dvr-ms", "evo",
    "mod", "tod", "vro", "vmd", "smk", "bik", "bk2", "vp6", "vp7", "vp8", "vp9",
]

AUDIO_SET = set(AUDIO_EXTENSIONS)
VIDEO_SET = set(VIDEO_EXTENSIONS)

MEDIA_EXTENSIONS = AUDIO_SET | VIDEO_SET
MEDIA_FILTER = "媒体文件 (" + " ".join(f"*.{e}" for e in sorted(MEDIA_EXTENSIONS)) + ");;所有文件 (*)"


def ext_of(path: str | PurePath) -> str:
    return PurePath(str(path)).suffix.lower().lstrip(".")


def is_audio_path(path: str | PurePath) -> bool:
    return ext_of(path) in AUDIO_SET and ext_of(path) not in VIDEO_SET


def is_video_path(path: str | PurePath) -> bool:
    return ext_of(path) in VIDEO_SET


def is_media_path(path: str | PurePath) -> bool:
    return ext_of(path) in MEDIA_EXTENSIONS


def kind_of(path: str | PurePath) -> str | None:
    ext = ext_of(path)
    if ext in VIDEO_SET and ext not in AUDIO_SET:
        return "video"
    if ext in AUDIO_SET and ext not in VIDEO_SET:
        return "audio"
    if ext in {"mp4", "mkv", "m4a", "ogg", "webm"}:
        # 这些容器音视频都可能：m4a/ogg 偏音频，mp4/mkv/webm 以视频处理，打开后再用流探测修正
        return "video" if ext in {"mp4", "mkv", "webm"} else "audio"
    return None


def all_format_items() -> list[tuple[str, str]]:
    """返回 [(ext, kind), ...]，供设置页和安装器使用。"""
    items = [(e, "audio") for e in AUDIO_EXTENSIONS]
    items += [(e, "video") for e in VIDEO_EXTENSIONS]
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for e, k in items:
        if e not in seen:
            seen.add(e)
            out.append((e, k))
    return out


def all_extensions() -> list[str]:
    return [e for e, _ in all_format_items()]


FORMAT_COUNT_AUDIO = len(AUDIO_EXTENSIONS)
FORMAT_COUNT_VIDEO = len(VIDEO_EXTENSIONS)
FORMAT_COUNT = FORMAT_COUNT_AUDIO + FORMAT_COUNT_VIDEO