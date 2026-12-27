"""媒体探测：音频标签/封面、视频信息/封面、歌词、帧提取。"""
from __future__ import annotations

import base64
import hashlib
import io
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from .formats import ext_of, kind_of
from .lrc import Lyrics, find_lrc_for_audio, parse_lrc_file, parse_plain_lyrics

log = logging.getLogger(__name__)


# =============================================================================
# 数据结构
# =============================================================================
@dataclass
class AudioInfo:
    path: str
    title: str = ""
    artist: str = ""
    album: str = ""
    year: str = ""
    genre: str = ""
    track: str = ""
    duration: float = 0.0
    format: str = ""
    sample_rate: int = 0
    bits: int = 0
    bitrate: int = 0
    channels: int = 0
    cover_path: str = ""
    embedded_lyrics: str = ""


@dataclass
class VideoInfo:
    path: str
    title: str = ""
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    audio_codec: str = ""
    bitrate: int = 0
    format: str = ""
    has_embedded_cover: bool = False
    pix_fmt: str = ""
    hdr_transfer: str = ""

    @property
    def resolution_label(self) -> str:
        if not self.width or not self.height:
            return ""
        if self.width >= 3840 or self.height >= 2160:
            if self.width >= 7000:
                return "8K"
            return "4K"
        if self.width >= 2560 or self.height >= 1440:
            return "2K"
        if self.height >= 1080 or self.width >= 1920:
            return "1080P"
        if self.height >= 720:
            return "720P"
        return f"{self.width}×{self.height}"


# =============================================================================
# 通用工具
# =============================================================================
def file_title(path: str | Path) -> str:
    return Path(path).stem


def _sha1_short(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:20]


def cover_cache_path(path: str | Path, covers_dir: Path) -> Path:
    p = Path(path)
    try:
        st = p.stat()
        key = f"{p.resolve()}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        key = str(p)
    return Path(covers_dir) / f"{_sha1_short(key)}.jpg"


def save_jpeg(image: Image.Image, dest: str | Path, max_width: int = 640, quality: int = 88,
              square: bool = False) -> str:
    dest_p = Path(dest)
    dest_p.parent.mkdir(parents=True, exist_ok=True)
    img = image
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (10, 13, 20))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")
    if square:
        img = ImageOps.fit(img, (min(max_width, 640), min(max_width, 640)), method=Image.Resampling.LANCZOS)
    elif img.width > max_width:
        h = max(1, round(img.height * max_width / img.width))
        img = img.resize((max_width, h), Image.Resampling.LANCZOS)
    img.save(dest_p, "JPEG", quality=quality, optimize=True)
    return str(dest_p)


def dominant_colors(image_path: str | Path | None, fallback: tuple[str, str] = ("#3AD6B3", "#3B82F6")) -> tuple[str, str]:
    """从封面提取两个适合做背景光晕的颜色。"""
    if not image_path:
        return fallback
    try:
        img = Image.open(image_path).convert("RGB")
        img.thumbnail((64, 64))
        q = img.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
        pal = q.getpalette() or []
        counts = sorted(q.getcolors() or [], reverse=True)
        colors: list[tuple[int, int, int]] = []
        for _cnt, idx in counts:
            r, g, b = pal[idx * 3: idx * 3 + 3]
            # 避免过暗/过灰的色块成为主光晕
            if max(r, g, b) < 45 or (max(r, g, b) - min(r, g, b) < 18):
                continue
            colors.append((r, g, b))
            if len(colors) >= 2:
                break
        if not colors:
            avg = img.resize((1, 1)).getpixel((0, 0))
            colors = [avg, (min(255, avg[0] + 30), min(255, avg[1] + 60), min(255, avg[2] + 90))]
        if len(colors) == 1:
            r, g, b = colors[0]
            colors.append((min(255, r // 2 + 20), min(255, b), min(255, g + 50)))
        # 稍微提亮，保证在深色背景上形成光晕
        out = []
        for r, g, b in colors[:2]:
            k = 1.25
            out.append("#%02X%02X%02X" % (min(255, int(r * k)), min(255, int(g * k)), min(255, int(b * k))))
        return out[0], out[1]
    except Exception:
        return fallback


# =============================================================================
# 音频标签、封面与歌词
# =============================================================================
def _first(tags: Any, *keys: str) -> str:
    if not tags:
        return ""
    for key in keys:
        try:
            v = tags.get(key)
        except Exception:
            v = None
        if v is None:
            continue
        if isinstance(v, (list, tuple)):
            if not v:
                continue
            v = v[0]
        if isinstance(v, bytes):
            try:
                v = v.decode("utf-8", "ignore")
            except Exception:
                continue
        s = str(v).strip("\x00 \t\r\n")
        if s:
            return s
    return ""


def _extract_year(*values: str) -> str:
    for v in values:
        m = re.search(r"(19|20)\d{2}", v or "")
        if m:
            return m.group(0)
    return ""


def _extract_track(value: str) -> str:
    if not value:
        return ""
    m = re.match(r"\s*(\d+)", value)
    return m.group(1) if m else value.strip()


def _image_from_bytes(data: bytes | None) -> Image.Image | None:
    if not data:
        return None
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        return img
    except Exception:
        return None


def _extract_cover_from_mutagen(path: str, audio: Any) -> Image.Image | None:
    """兼容 MP3/FLAC/MP4/OGG/APE/WAV 等载体的内嵌封面。"""
    cls = type(audio).__name__.lower()
    tags = getattr(audio, "tags", None)
    try:
        # ID3（MP3、WAV、AIFF 等）
        if tags is not None and hasattr(tags, "getall"):
            frames = tags.getall("APIC")
            if frames:
                # 优先前置封面
                frames.sort(key=lambda f: 0 if int(getattr(f, "type", 3)) == 3 else 1)
                img = _image_from_bytes(frames[0].data)
                if img:
                    return img
        # FLAC 原生图片块
        if hasattr(audio, "pictures") and audio.pictures:
            img = _image_from_bytes(audio.pictures[0].data)
            if img:
                return img
        # MP4 / M4A
        if tags is not None and hasattr(tags, "get") and not hasattr(tags, "getall"):
            covr = tags.get("covr") if isinstance(tags, dict) else None
            if covr:
                img = _image_from_bytes(bytes(covr[0]))
                if img:
                    return img
        # Ogg Vorbis / Opus 的 base64 FLAC 图片块
        if tags is not None and isinstance(tags, dict) and "metadata_block_picture" in tags:
            from mutagen.flac import Picture
            raw = tags["metadata_block_picture"][0]
            pic = Picture(base64.b64decode(raw))
            img = _image_from_bytes(pic.data)
            if img:
                return img
        # APEv2（APE / WavPack / MPC）
        if tags is not None and isinstance(tags, dict) and "Cover Art (Front)" in tags:
            raw = tags["Cover Art (Front)"][0]
            if isinstance(raw, str):
                raw = raw.encode("latin1", "ignore")
            payload = raw.split(b"\x00", 1)[-1]
            img = _image_from_bytes(payload)
            if img:
                return img
        # ASF / WMA
        if "asf" in cls and tags is not None and hasattr(tags, "get"):
            pic = tags.get("WM/Picture")
            if pic:
                raw = bytes(getattr(pic[0], "value", b""))
                idx = raw.find(b"\x89PNG")
                if idx < 0:
                    idx = raw.find(b"\xff\xd8\xff")
                img = _image_from_bytes(raw[idx:] if idx >= 0 else raw)
                if img:
                    return img
    except Exception as e:
        log.debug("提取封面失败 %s: %s", path, e)
    return None


def _extract_embedded_lyrics(audio: Any) -> str:
    tags = getattr(audio, "tags", None)
    if not tags:
        return ""
    try:
        if hasattr(tags, "getall"):
            frames = tags.getall("USLT")
            if frames:
                return str(getattr(frames[0], "text", "") or "").strip()
        if isinstance(tags, dict):
            for k in ("©lyr", "lyrics", "LYRICS", "UNSYNCEDLYRICS", "WM/Lyrics"):
                v = tags.get(k)
                if v:
                    v = v[0] if isinstance(v, (list, tuple)) else v
                    s = str(v).strip()
                    if s:
                        return s
    except Exception:
        pass
    return ""


def read_audio_info(path: str | Path, covers_dir: str | Path, refresh_cover: bool = False) -> AudioInfo:
    p = Path(path)
    info = AudioInfo(path=str(p), title=p.stem, format=ext_of(p).upper())
    cache_path = cover_cache_path(p, Path(covers_dir))

    audio = None
    try:
        import mutagen
        audio = mutagen.File(str(p), easy=False)
    except Exception as e:
        log.debug("mutagen 无法读取 %s: %s", p, e)

    if audio is not None:
        # --- 标签：先用 easy 接口（键名统一），失败再退回原始标签
        easy = None
        try:
            easy = mutagen.File(str(p))
        except Exception:
            easy = None
        tags = getattr(easy, "tags", None) if easy is not None else None
        raw_tags = getattr(audio, "tags", None)
        title = _first(tags, "title") or _first(raw_tags, "title", "TIT2", "©nam") or p.stem
        artist = (_first(tags, "artist") or _first(raw_tags, "artist", "TPE1", "©ART", "albumartist", "TPE2")
                  or _first(tags, "albumartist"))
        album = _first(tags, "album") or _first(raw_tags, "album", "TALB", "©alb")
        year = _extract_year(_first(tags, "date", "year") or _first(raw_tags, "date", "year", "TDRC", "TYER", "©day"))
        genre = _first(tags, "genre") or _first(raw_tags, "genre", "TCON", "©gen")
        track = _extract_track(_first(tags, "tracknumber") or _first(raw_tags, "tracknumber", "TRCK", "trkn"))
        info.title, info.artist, info.album = title, artist, album
        info.year, info.genre, info.track = year, genre, track
        info.embedded_lyrics = _extract_embedded_lyrics(audio)

        # --- 音频参数
        stream_info = getattr(audio, "info", None)
        if stream_info is not None:
            info.duration = float(getattr(stream_info, "length", 0.0) or 0.0)
            info.sample_rate = int(getattr(stream_info, "sample_rate", 0) or 0)
            info.bits = int(getattr(stream_info, "bits_per_sample", 0) or 0)
            info.bitrate = int(getattr(stream_info, "bitrate", 0) or 0)
            info.channels = int(getattr(stream_info, "channels", 0) or 0)

        # --- 封面
        if cache_path.is_file() and not refresh_cover:
            info.cover_path = str(cache_path)
        else:
            img = _extract_cover_from_mutagen(str(p), audio)
            if img is not None:
                try:
                    info.cover_path = save_jpeg(img, cache_path, max_width=640, square=True)
                except Exception as e:
                    log.debug("保存封面失败: %s", e)

    # --- 没有标签或 mutagen 不支持时，用 PyAV 兜底（时长 + 内嵌图片 + 标签）
    if not info.duration or not info.cover_path:
        try:
            import av
            with av.open(str(p)) as c:
                if not info.duration and c.duration:
                    info.duration = c.duration / 1_000_000.0
                for s in c.streams.audio:
                    if not info.sample_rate:
                        info.sample_rate = int(getattr(s, "rate", 0) or 0)
                    if not info.channels:
                        info.channels = int(getattr(s.codec_context, "channels", 0) or 0)
                    if not info.duration and s.duration and s.time_base:
                        info.duration = float(s.duration * s.time_base)
                    break
                if not info.cover_path:
                    for s in c.streams.video:
                        if _is_attached_pic(s):
                            img = _decode_first_image(c, s)
                            if img is not None:
                                info.cover_path = save_jpeg(img, cache_path, max_width=640, square=True)
                            break
        except Exception as e:
            log.debug("PyAV 读取音频失败 %s: %s", p, e)
    if not info.title:
        info.title = p.stem
    return info


def resolve_audio_lyrics(path: str | Path, info: AudioInfo | None = None,
                         cover_dir: Path | None = None) -> Lyrics | None:
    """优先同目录同名 .lrc；没有时再考虑内嵌歌词；都没有返回 None。"""
    lrc = find_lrc_for_audio(path)
    if lrc is not None:
        try:
            parsed = parse_lrc_file(lrc)
            if parsed.lines:
                return parsed
        except Exception as e:
            log.debug("解析歌词失败 %s: %s", lrc, e)
    if info is None and cover_dir is not None:
        info = read_audio_info(path, cover_dir)
    if info is not None and info.embedded_lyrics:
        return parse_plain_lyrics(info.embedded_lyrics, source="embedded")
    return None


# =============================================================================
# 视频探测与帧提取
# =============================================================================
def _is_attached_pic(stream: Any) -> bool:
    try:
        disp = stream.disposition
        return bool(int(disp) & 0x400)
    except Exception:
        try:
            return bool(getattr(stream.disposition, "attached_pic", False))
        except Exception:
            return False


def _frame_to_image(frame: Any) -> Image.Image | None:
    try:
        img = frame.to_image()
        if img is not None:
            return img
    except Exception:
        pass
    try:
        arr = frame.to_ndarray(format="rgb24")
        return Image.fromarray(arr, "RGB")
    except Exception:
        return None


def _decode_first_image(container: Any, stream: Any) -> Image.Image | None:
    try:
        for frame in container.decode(stream):
            return _frame_to_image(frame)
    except Exception:
        return None
    return None


def _pick_time(container: Any, stream: Any) -> float:
    try:
        for frame in container.decode(stream):
            return float(frame.time or 0.0)
    except Exception:
        return 0.0
    return 0.0


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        return float(v) if v is not None else default
    except Exception:
        return default


def probe_video(path: str | Path) -> VideoInfo:
    p = Path(path)
    info = VideoInfo(path=str(p), title=p.stem, format=ext_of(p).upper())
    try:
        import av
        with av.open(str(p)) as c:
            if c.duration:
                info.duration = c.duration / 1_000_000.0
            if c.bit_rate:
                info.bitrate = int(c.bit_rate)
            vstreams = list(c.streams.video)
            main = next((s for s in vstreams if not _is_attached_pic(s)), None)
            if any(_is_attached_pic(s) for s in vstreams):
                info.has_embedded_cover = True
            if main is not None:
                cc = main.codec_context
                info.video_codec = (getattr(cc, "name", "") or "").upper()
                info.width = int(getattr(cc, "width", 0) or getattr(main, "width", 0) or 0)
                info.height = int(getattr(cc, "height", 0) or getattr(main, "height", 0) or 0)
                info.fps = round(_safe_float(getattr(main, "average_rate", 0)), 3)
                info.pix_fmt = str(getattr(cc, "pix_fmt", "") or "")
                if not info.duration and main.duration and main.time_base:
                    info.duration = _safe_float(main.duration * main.time_base)
                # 判断 HDR 传输特性（PQ / HLG）
                try:
                    sd = main.side_data
                    if "displaymatrix" in sd:
                        pass
                except Exception:
                    pass
                try:
                    color_trc = int(getattr(cc, "color_trc", None) or getattr(cc, "color_transfer", 0) or 0)
                    tag = str(getattr(cc, "codec_tag", "") or "").lower()
                    if tag in ("dvh1", "dvhe"):
                        info.hdr_transfer = "Dolby Vision"
                    elif color_trc == 16:
                        # AVCOL_TRC_SMPTE2084：PQ（HDR10 / HDR10+）
                        info.hdr_transfer = "PQ (HDR10)"
                    elif color_trc == 18:
                        info.hdr_transfer = "HLG"
                    elif color_trc == 1:
                        info.hdr_transfer = "bt709"
                except Exception:
                    pass
            astreams = list(c.streams.audio)
            if astreams:
                info.audio_codec = (getattr(astreams[0].codec_context, "name", "") or "").upper()
            else:
                info.audio_codec = ""
    except Exception as e:
        log.debug("视频探测失败 %s: %s", p, e)
    return info


def _seek_decode_image(container: Any, stream: Any, t: float) -> Image.Image | None:
    """容器 seek 到 t 秒附近并返回最接近目标时间的画面。"""
    t = max(0.0, float(t))
    av = __import__("av")
    try:
        container.seek(int(t * 1_000_000), backward=True, any_frame=False, stream=None)
    except Exception:
        try:
            if stream.time_base is not None:
                container.seek(int(t / float(stream.time_base)), backward=True, any_frame=False, stream=stream)
        except Exception:
            pass
    best_img: Image.Image | None = None
    best_delta = 1e9
    fallback: Image.Image | None = None
    try:
        for i, frame in enumerate(container.decode(stream)):
            img = _frame_to_image(frame)
            if img is None:
                continue
            if fallback is None:
                fallback = img
            ft = _safe_float(frame.time, -1.0)
            if ft < 0:
                if i == 0:
                    return img
                continue
            delta = abs(ft - t)
            if delta < best_delta:
                best_delta, best_img = delta, img
            if ft >= t - 0.02:
                return img
            if i >= 24:
                break
    except Exception:
        pass
    return best_img or fallback


def extract_video_image(path: str | Path, t: float, max_width: int = 640) -> Image.Image | None:
    try:
        import av
        with av.open(str(path)) as c:
            vstreams = list(c.streams.video)
            main = next((s for s in vstreams if not _is_attached_pic(s)), None)
            if main is None:
                return None
            img = _seek_decode_image(c, main, t)
            if img is None and t > 0:
                # 有些流无法精确后退，退回首帧
                try:
                    c.seek(0)
                except Exception:
                    pass
                img = _decode_first_image(c, main)
            if img is not None and img.width > max_width:
                h = max(1, round(img.height * max_width / img.width))
                img = img.resize((max_width, h), Image.Resampling.LANCZOS)
            return img
    except Exception as e:
        log.debug("提取视频帧失败 %s @%.2f: %s", path, t, e)
        return None



def find_video_poster(path: str | Path) -> str:
    """同目录同名的视频原封面（如 影片.jpg / 影片.png），有则返回路径。"""
    p = Path(path)
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
        cand = p.with_suffix(ext)
        if cand.is_file() and cand.stat().st_size > 0:
            return str(cand)
    return ""


def make_video_cover(path: str | Path, dest: str | Path, position: float = 0.0, max_width: int = 640) -> str | None:
    """视频封面：优先原封面（内嵌图片），否则按 position（上次播放位置）截帧。"""
    p = Path(path)
    try:
        poster = find_video_poster(p)
        if poster:
            try:
                from PIL import Image
                with Image.open(poster) as im:
                    res = save_jpeg(im, dest, max_width=max_width, square=False)
                if res:
                    return res
            except Exception as e:
                log.debug("使用视频原封面失败 %s: %s", poster, e)
        import av
        with av.open(str(p)) as c:
            vstreams = list(c.streams.video)
            attached = [s for s in vstreams if _is_attached_pic(s)]
            if attached:
                img = _decode_first_image(c, attached[0])
                if img is not None:
                    return save_jpeg(img, dest, max_width=max_width, square=False)
            main = next((s for s in vstreams if not _is_attached_pic(s)), None)
            if main is None:
                return None
            info_dur = c.duration / 1_000_000.0 if c.duration else 0.0
            pos = max(0.0, float(position or 0.0))
            if info_dur > 0:
                pos = min(pos, max(0.0, info_dur - 0.2))
            img = _seek_decode_image(c, main, pos)
            if img is None and pos > 0:
                img = extract_video_image(path, min(1.0, max(0.0, info_dur * 0.1)), max_width=max_width)
            if img is not None:
                return save_jpeg(img, dest, max_width=max_width, square=False)
    except Exception as e:
        log.debug("生成视频封面失败 %s: %s", p, e)
    return None


def extract_audio_image_for_test(path: str | Path) -> Image.Image | None:
    """测试辅助：只取内嵌封面图。"""
    try:
        import mutagen
        audio = mutagen.File(str(path), easy=False)
        return _extract_cover_from_mutagen(str(path), audio) if audio else None
    except Exception:
        return None


def audio_tech_bits(info: AudioInfo) -> str:
    parts: list[str] = []
    if info.sample_rate:
        khz = info.sample_rate / 1000.0
        parts.append(f"{khz:.1f} kHz" if khz % 1 else f"{int(khz)} kHz")
    if info.bits:
        parts.append(f"{info.bits} bit")
    return " · ".join(parts)