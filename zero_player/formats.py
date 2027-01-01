"""支持的音视频格式清单与分类。

清单参考 PotPlayer 常见关联格式，并结合内置 libmpv / FFmpeg 实际可解封装、可解码的
容器与扩展名整理；未列出的扩展名仍可通过「所有文件」打开，由 libmpv 自动探测。
"""
from __future__ import annotations

from pathlib import PurePath

# 音频格式：PotPlayer 常见音频类型 + FFmpeg 可解码的音频容器/流。
AUDIO_EXTENSIONS: list[str] = [
    # 常见有损 / 无损音频
    "mp3", "flac", "wav", "wave", "m4a", "aac", "ogg", "oga", "opus", "wma",
    "aiff", "aif", "aifc", "ape", "wv", "tak", "tta", "mpc", "mpp", "mp+",
    "dsf", "dff", "alac", "w64", "caf", "au", "snd", "mmf", "3ga", "m4b",
    "m4r", "m4p", "mka", "oma", "aa", "aax", "adm", "ra", "ram",
    # MPEG / AC-3 / DTS / 广播与语音
    "mp1", "mp2", "mpa", "m1a", "m2a", "ac3", "eac3", "ac4", "dts", "dtshd",
    "dtsma", "truehd", "mlp", "adts", "loas", "latm", "spx", "amr", "awb",
    "g722", "g723", "g726", "g729", "gsm", "sbc", "adx", "apl", "dss", "dvb",
    "nist", "voc", "shn", "ay", "cda", "qcp",
]

# 视频格式：PotPlayer 常见视频类型 + FFmpeg 可解封装的视频容器/裸流。
VIDEO_EXTENSIONS: list[str] = [
    # 主流封装
    "mp4", "mkv", "mov", "qt", "avi", "wmv", "wm", "asf", "flv", "f4v",
    "webm", "m4v", "mpg", "mpeg", "mpe", "mpv", "m2v", "m1v", "mp4v", "mpgv",
    # 传输流 / 节目流 / 光盘与录像
    "ts", "m2ts", "mts", "m2t", "m2p", "tp", "trp", "tsv", "tsa", "vob",
    "ifo", "vro", "evo", "wtv", "dvr-ms", "mod", "tod", "dat",
    # 移动 / 网络 / 电视与专业封装
    "3gp", "3g2", "3gpp", "3gp2", "ogv", "ogm", "rm", "rmvb", "divx", "xvid",
    "mxf", "dv", "nut", "nsv", "nuv", "gxf", "ismv", "rec", "pva", "svi",
    # 其他容器与动画视频
    "amv", "bik", "bk2", "roq", "cine", "smk", "vmd", "thp", "dpg", "swf",
    "flc", "fli", "flic", "ivf", "y4m", "yuv",
    # 裸视频流与常见编码
    "h264", "h265", "hevc", "av1", "vc1", "vp6", "vp7", "vp8", "vp9",
]

# 去重并保持顺序
AUDIO_EXTENSIONS = list(dict.fromkeys(AUDIO_EXTENSIONS))
VIDEO_EXTENSIONS = list(dict.fromkeys(VIDEO_EXTENSIONS))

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
