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
    char_times: list[float] = field(default_factory=list)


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


_WORD_TAG_RE = re.compile(r"<(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?>")


def _parse_timed_content(raw: str, line_sec: float, offset: float) -> tuple[str, list[float]]:
    """解析增强型 LRC 的逐字时间标签；返回纯文本与每个字符的起始秒（绝对时间）。"""
    raw = raw.strip()
    if "<" not in raw:
        plain = _WORD_TIME_RE.sub("", raw).strip()
        return plain, []
    chars: list[str] = []
    times: list[float] = []
    cur_sec = float(line_sec)
    pos = 0
    for m in _WORD_TAG_RE.finditer(raw):
        chunk = raw[pos:m.start()]
        if chunk:
            for ch in chunk:
                chars.append(ch)
                times.append(max(0.0, cur_sec - offset))
        cur_sec = int(m.group(1)) * 60 + int(m.group(2)) + _fraction_to_seconds(m.group(3))
        pos = m.end()
    tail = raw[pos:]
    if tail:
        for ch in tail:
            chars.append(ch)
            times.append(max(0.0, cur_sec - offset))
    while chars and chars[0].isspace():
        chars.pop(0)
        times.pop(0)
    while chars and chars[-1].isspace():
        chars.pop()
        times.pop()
    return "".join(chars), times


def parse_lrc_text(text: str, source: str = "") -> Lyrics:
    if text.startswith("\ufeff"):
        text = text[1:]
    meta: dict[str, str] = {}
    raw: list[tuple[float, int, str, list[float]]] = []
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
        content_start = matches[-1].end()
        for mm in matches:
            sec = int(mm.group(1)) * 60 + int(mm.group(2)) + _fraction_to_seconds(mm.group(3))
            content, char_times = _parse_timed_content(line[content_start:], sec, offset)
            if content:
                raw.append((sec, order, content, char_times))
    raw.sort(key=lambda x: (x[0], x[1]))

    lines: list[LyricLine] = []
    for sec, _order, content, char_times in raw:
        t = max(0.0, sec - offset)
        abs_times = [max(t, ct) for ct in char_times] if len(char_times) == len(content) else []
        if lines and abs(lines[-1].time - t) < 0.03:
            # 同一时间戳的第二行通常是翻译
            if not lines[-1].translation:
                lines[-1].translation = content
            else:
                lines[-1].text += " / " + content
            continue
        lines.append(LyricLine(time=t, text=content, char_times=abs_times))

    # 普通 LRC 没有逐字标签：按行时长把高亮均匀分配到每个字
    for i, ln in enumerate(lines):
        n = len(ln.text)
        if n == 0:
            continue
        if len(ln.char_times) != n:
            if i + 1 < len(lines):
                gap = max(0.0, lines[i + 1].time - ln.time)
            else:
                gap = 0.0
            if gap > 0.25:
                span = max(0.65, min(gap * 0.82, max(0.8, n * 0.46)))
            else:
                span = max(0.8, n * 0.32)
            ln.char_times = [ln.time + span * (j / max(1, n - 1) if n > 1 else 0.0) for j in range(n)]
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