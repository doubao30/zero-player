"""LRC 歌词解析与定位。"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field
from pathlib import Path

_TIME_RE = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_META_RE = re.compile(r"^\[(ti|ar|al|by|offset|re|ve|au|length|#.*):([^\]]*)\]\s*$", re.I)
_WORD_TIME_RE = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")


@dataclass
class LyricLine:
    time: float
    text: str
    translation: str = ""


@dataclass
class Lyrics:
    lines: list[LyricLine] = field(default_factory=list)
    meta: dict[str, str] = field(default_factory=dict)
    source: str = ""
    synced: bool = True

    def __bool__(self) -> bool:
        return bool(self.lines)

    def index_at(self, t: float) -> int:
        """返回 t 时刻应高亮的行；早于第一行返回 -1。"""
        if not self.lines:
            return -1
        times = [ln.time for ln in self.lines]
        idx = bisect.bisect_right(times, float(t)) - 1
        return idx if idx >= 0 else -1

    def line_at(self, t: float) -> LyricLine | None:
        i = self.index_at(t)
        return self.lines[i] if i >= 0 else None


def _fraction_to_seconds(frac: str | None) -> float:
    if not frac:
        return 0.0
    if len(frac) == 1:
        return int(frac) / 10.0
    if len(frac) == 2:
        return int(frac) / 100.0
    return int(frac) / 1000.0


def parse_lrc_text(text: str, source: str = "") -> Lyrics:
    if text.startswith("\ufeff"):
        text = text[1:]
    meta: dict[str, str] = {}
    raw: list[tuple[float, int, str]] = []
    offset = 0.0
    for order, raw_line in enumerate(text.splitlines()):
        line = raw_line.strip("\r")
        if not line.strip():
            continue
        m = _META_RE.match(line.strip())
        if m:
            key, val = m.group(1).lower(), m.group(2).strip()
            meta[key] = val
            if key == "offset":
                try:
                    offset = float(val) / 1000.0
                except ValueError:
                    pass
            continue
        matches = list(_TIME_RE.finditer(line))
        if not matches:
            continue
        # 去掉行首所有时间标签，并去掉增强型逐字时间标签
        content_start = matches[-1].end()
        content = _WORD_TIME_RE.sub("", line[content_start:]).strip()
        if not content:
            continue
        for mm in matches:
            sec = int(mm.group(1)) * 60 + int(mm.group(2)) + _fraction_to_seconds(mm.group(3))
            raw.append((sec, order, content))
    raw.sort(key=lambda x: (x[0], x[1]))

    lines: list[LyricLine] = []
    for sec, _order, content in raw:
        t = max(0.0, sec - offset)
        if lines and abs(lines[-1].time - t) < 0.03:
            # 同一时间戳的第二行通常是翻译
            if not lines[-1].translation:
                lines[-1].translation = content
            else:
                lines[-1].text += " / " + content
            continue
        lines.append(LyricLine(time=t, text=content))
    return Lyrics(lines=lines, meta=meta, source=source, synced=True)


def parse_lrc_file(path: str | Path) -> Lyrics:
    p = Path(path)
    data = p.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5", "utf-16"):
        try:
            text = data.decode(enc)
            break
        except Exception:
            continue
    if text is None:
        text = data.decode("utf-8", errors="replace")
    return parse_lrc_text(text, source=str(p))


def parse_plain_lyrics(text: str, source: str = "") -> Lyrics:
    """没有时间轴的歌词（内嵌歌词）按静态文本显示。"""
    lines = [LyricLine(time=0.0, text=ln.strip()) for ln in text.replace("\r\n", "\n").splitlines() if ln.strip()]
    return Lyrics(lines=lines, source=source, synced=False)


def find_lrc_for_audio(audio_path: str | Path) -> Path | None:
    """在同一文件夹内查找与音频同名的 .lrc（不区分大小写）。"""
    ap = Path(audio_path)
    folder = ap.parent
    stem = ap.stem.casefold()
    try:
        for child in folder.iterdir():
            if child.is_file() and child.suffix.lower() == ".lrc" and child.stem.casefold() == stem:
                return child
    except OSError:
        return None
    return None


def format_time(seconds: float | int | None) -> str:
    if seconds is None or seconds < 0:
        seconds = 0
    seconds = int(float(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"