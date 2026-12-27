"""最近打开记录与封面缓存管理。"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any

from .config import AppData
from .formats import ext_of, kind_of
from .media import (AudioInfo, VideoInfo, cover_cache_path, make_video_cover, probe_video,
                    read_audio_info, save_jpeg)

MAX_RECENT = 30


def _norm(path: str | Path) -> str:
    try:
        return str(Path(path).resolve())
    except Exception:
        return str(path)


def _record_id(path: str | Path) -> str:
    return hashlib.sha1(_norm(path).encode("utf-8", "replace")).hexdigest()[:20]


class Library:
    def __init__(self, data: AppData, covers_dir: Path):
        self.data = data
        self.covers_dir = Path(covers_dir)
        self.covers_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ lists
    @property
    def recent_audio(self) -> list[dict[str, Any]]:
        return self.data.recent_audio

    @property
    def recent_video(self) -> list[dict[str, Any]]:
        return self.data.recent_video

    def _list_for(self, kind: str) -> list[dict[str, Any]]:
        return self.data.recent_audio if kind == "audio" else self.data.recent_video

    def find(self, path: str | Path, kind: str | None = None) -> dict[str, Any] | None:
        target = _norm(path)
        kinds = [kind] if kind else ["audio", "video"]
        for k in kinds:
            for rec in self._list_for(k):
                if rec.get("path") == target:
                    return rec
        return None

    # ------------------------------------------------------------------ add / update
    def add_from_audio(self, info: AudioInfo, cover_path: str | None = None,
                       played_at: float | None = None, save: bool = True) -> dict[str, Any]:
        path = _norm(info.path)
        rec = {
            "id": _record_id(path),
            "path": path,
            "kind": "audio",
            "title": info.title or Path(path).stem,
            "duration": round(float(info.duration or 0.0), 2),
            "format": info.format or ext_of(path).upper(),
            "size": _safe_size(path),
            "mtime": _safe_mtime(path),
            "played_at": float(played_at or time.time()),
            "cover": str(cover_path or info.cover_path or ""),
            "artist": info.artist,
            "album": info.album,
            "year": info.year,
            "genre": info.genre,
            "track": info.track,
            "has_tags": bool(info.artist or info.album or info.year or info.genre or info.track
                             or (info.title and info.title != Path(path).stem)),
            "sample_rate": info.sample_rate,
            "bits": info.bits,
            "channels": info.channels,
            "last_position": 0.0,
        }
        return self._upsert("audio", rec, save=save)

    def add_from_video(self, info: VideoInfo, cover_path: str | None = None,
                       played_at: float | None = None, save: bool = True) -> dict[str, Any]:
        path = _norm(info.path)
        rec = {
            "id": _record_id(path),
            "path": path,
            "kind": "video",
            "title": info.title or Path(path).stem,
            "duration": round(float(info.duration or 0.0), 2),
            "format": info.format or ext_of(path).upper(),
            "size": _safe_size(path),
            "mtime": _safe_mtime(path),
            "played_at": float(played_at or time.time()),
            "cover": str(cover_path or ""),
            "width": info.width,
            "height": info.height,
            "fps": info.fps,
            "video_codec": info.video_codec,
            "audio_codec": info.audio_codec,
            "bitrate": info.bitrate,
            "resolution": info.resolution_label,
            "has_embedded_cover": bool(info.has_embedded_cover),
            "last_position": 0.0,
        }
        return self._upsert("video", rec, save=save)

    def _upsert(self, kind: str, rec: dict[str, Any], save: bool = True) -> dict[str, Any]:
        lst = self._list_for(kind)
        old = next((r for r in lst if r.get("path") == rec["path"]), None)
        # 保留已有封面和上次播放位置
        if old:
            if not rec.get("cover") and old.get("cover"):
                rec["cover"] = old["cover"]
            pos = self.data.get_position(rec["path"])
            rec["last_position"] = pos.get("position", old.get("last_position", 0.0))
        lst[:] = [r for r in lst if r.get("path") != rec["path"]]
        lst.insert(0, rec)
        del lst[MAX_RECENT:]
        self._prune_covers()
        if save:
            self.data.save()
        return rec

    def update_play_time(self, path: str | Path, kind: str, position: float | None = None,
                         save: bool = True) -> dict[str, Any] | None:
        rec = self.find(path, kind)
        if not rec:
            return None
        rec["played_at"] = time.time()
        if position is not None:
            rec["last_position"] = round(float(position), 2)
        lst = self._list_for(kind)
        lst[:] = [r for r in lst if r.get("path") != rec["path"]]
        lst.insert(0, rec)
        if save:
            self.data.save()
        return rec

    def update_cover(self, path: str | Path, kind: str, cover_path: str, save: bool = True) -> None:
        rec = self.find(path, kind)
        if rec is not None:
            rec["cover"] = cover_path
            if save:
                self.data.save()

    # ------------------------------------------------------------------ cover generation
    def audio_cover_file(self, path: str | Path) -> Path:
        return cover_cache_path(path, self.covers_dir)

    def video_cover_file(self, path: str | Path) -> Path:
        p = Path(path)
        try:
            st = p.stat()
            key = f"{_norm(path)}|{st.st_size}|{int(st.st_mtime)}"
        except OSError:
            key = _norm(path)
        return self.covers_dir / f"{hashlib.sha1(key.encode('utf-8', 'replace')).hexdigest()[:20]}.jpg"

    def refresh_audio(self, path: str | Path, save: bool = True) -> dict[str, Any]:
        info = read_audio_info(path, self.covers_dir)
        return self.add_from_audio(info, cover_path=info.cover_path, save=save)

    def ensure_video_cover(self, rec: dict[str, Any], force: bool = False) -> str:
        """确保视频记录有封面：有原封面用原封面，否则在上次播放位置截帧。"""
        path = rec.get("path", "")
        cover_path = rec.get("cover") or ""
        if not force and cover_path and Path(cover_path).is_file():
            return cover_path
        dest = self.video_cover_file(path)
        if dest.is_file() and not force:
            rec["cover"] = str(dest)
            return str(dest)
        pos = 0.0
        posdata = self.data.get_position(path)
        if posdata:
            pos = float(posdata.get("cover_position", posdata.get("position", 0.0)) or 0.0)
        elif rec.get("last_position"):
            pos = float(rec.get("last_position") or 0.0)
        result = make_video_cover(path, dest, position=pos)
        if result:
            rec["cover"] = result
        return result or ""

    def ensure_audio_cover(self, rec: dict[str, Any], force: bool = False) -> str:
        cover_path = rec.get("cover") or ""
        if not force and cover_path and Path(cover_path).is_file():
            return cover_path
        info = read_audio_info(rec["path"], self.covers_dir, refresh_cover=force)
        rec["cover"] = info.cover_path
        return info.cover_path

    # ------------------------------------------------------------------ remove / clear
    def remove(self, kind: str, ident: str) -> bool:
        """ident 可以是记录 id 或文件路径。"""
        lst = self._list_for(kind)
        before = len(lst)
        lst[:] = [r for r in lst if r.get("id") != ident and r.get("path") != ident]
        changed = len(lst) != before
        if changed:
            self.data.save()
            self._prune_covers()
        return changed

    def clear(self, kind: str, save: bool = True) -> None:
        self._list_for(kind).clear()
        if save:
            self.data.save()
        self._prune_covers()

    def _prune_covers(self) -> None:
        """清理不再被任何记录引用的缓存封面。"""
        used = {Path(r.get("cover", "")).name for r in self.data.recent_audio + self.data.recent_video if r.get("cover")}
        try:
            for f in self.covers_dir.glob("*.jpg"):
                if f.name not in used:
                    try:
                        f.unlink()
                    except OSError:
                        pass
        except OSError:
            pass

    def missing_files(self) -> set[str]:
        return {r["path"] for r in self.data.recent_audio + self.data.recent_video
                if not Path(r.get("path", "")).is_file()}


def _safe_size(path: str) -> int:
    try:
        return Path(path).stat().st_size
    except OSError:
        return 0


def _safe_mtime(path: str) -> float:
    try:
        return Path(path).stat().st_mtime
    except OSError:
        return 0.0