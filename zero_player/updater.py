"""自动更新：Gitee 优先，失败自动回退 GitHub。"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

import requests

from . import (APP_AUTHOR, APP_SLUG, APP_VERSION, GITHUB_API_LATEST, GITHUB_LATEST_JSON,
               GITHUB_OWNER, GITEE_API_LATEST)
from .paths import data_dir

USER_AGENT = f"ZeroPlayer/{APP_VERSION} (Windows 10/11; updater)"
_SHA_RE = re.compile(r"SHA[- ]?256\s*[:：=]?\s*([0-9a-fA-F]{64})", re.I)


class UpdateError(Exception):
    pass


class UpdateCancelled(Exception):
    pass


@dataclass
class ReleaseAsset:
    name: str
    size: int = 0
    gitee_url: str = ""
    github_url: str = ""
    sha256: str = ""

    def urls(self) -> list[tuple[str, str]]:
        """下载顺序：Gitee 优先，GitHub 兜底。"""
        out: list[tuple[str, str]] = []
        if self.gitee_url:
            out.append(("Gitee", self.gitee_url))
        if self.github_url and self.github_url != self.gitee_url:
            out.append(("GitHub", self.github_url))
        return out


@dataclass
class ReleaseInfo:
    version: str
    name: str = ""
    notes: str = ""
    published_at: str = ""
    asset: ReleaseAsset | None = None
    discovered_from: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def tag(self) -> str:
        return self.version if self.version.startswith("v") else f"v{self.version}"


def normalize_version(v: str) -> str:
    return (v or "").strip().lstrip("vV").split("-")[0].split("+")[0]


def version_tuple(v: str) -> tuple[int, ...]:
    parts = []
    for p in normalize_version(v).split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer(latest: str, current: str = APP_VERSION) -> bool:
    return version_tuple(latest) > version_tuple(current)


def canonical_urls(version: str, asset_name: str) -> tuple[str, str]:
    tag = version if version.startswith("v") else f"v{version}"
    q = quote(asset_name)
    gitee = f"https://gitee.com/{APP_AUTHOR}/{APP_SLUG}/releases/download/{tag}/{q}"
    github = f"https://github.com/{GITHUB_OWNER}/{APP_SLUG}/releases/download/{tag}/{q}"
    return gitee, github


def _parse_sha(text: str) -> str:
    m = _SHA_RE.search(text or "")
    return m.group(1).lower() if m else ""


def _asset_from_release(version: str, assets: list[dict], body: str, source: str) -> ReleaseAsset | None:
    """从 Release 资产列表挑选安装包。"""
    setup = None
    for a in assets:
        name = str(a.get("name") or "")
        if name.lower().endswith("_setup.exe"):
            setup = a
            break
    if setup is None:
        for a in assets:
            name = str(a.get("name") or "").lower()
            if "setup" in name and name.endswith(".exe"):
                setup = a
                break
    if setup is None:
        return None
    name = str(setup.get("name") or setup.get("file_name") or "")
    gitee, github = canonical_urls(version, name)
    if source == "gitee":
        gitee = str(setup.get("browser_download_url") or setup.get("download_url") or gitee)
    elif source == "github":
        github = str(setup.get("browser_download_url") or setup.get("url") or github)
    # 资产自带的 sha256（GitHub digest 字段 / Gitee 无）
    digest = str(setup.get("digest") or "")
    sha = ""
    if digest.lower().startswith("sha256:"):
        sha = digest.split(":", 1)[1].lower()
    if not sha:
        sha = _parse_sha(body)
    return ReleaseAsset(name=name, size=int(setup.get("size") or 0), gitee_url=gitee,
                        github_url=github, sha256=sha)


def parse_gitee_release(raw: dict) -> ReleaseInfo:
    version = normalize_version(str(raw.get("tag_name") or raw.get("name") or ""))
    body = str(raw.get("body") or "")
    assets = raw.get("assets") or []
    asset = _asset_from_release(version, assets, body, "gitee")
    # 若发布里附带 latest.json 的 sha，可尝试补充；API 列表已足够下载。
    return ReleaseInfo(version=version, name=str(raw.get("name") or f"Zero Player v{version}"),
                       notes=body, published_at=str(raw.get("created_at") or raw.get("updated_at") or ""),
                       asset=asset, discovered_from="gitee", raw=raw)


def parse_github_release(raw: dict) -> ReleaseInfo:
    version = normalize_version(str(raw.get("tag_name") or raw.get("name") or ""))
    body = str(raw.get("body") or "")
    assets = raw.get("assets") or []
    asset = _asset_from_release(version, assets, body, "github")
    return ReleaseInfo(version=version, name=str(raw.get("name") or f"Zero Player v{version}"),
                       notes=body, published_at=str(raw.get("published_at") or ""),
                       asset=asset, discovered_from="github", raw=raw)


def parse_latest_json(raw: dict) -> ReleaseInfo:
    version = normalize_version(str(raw.get("version") or raw.get("tag_name") or ""))
    asset = None
    a = raw.get("asset") or (raw.get("assets") or {}).get("installer") if isinstance(raw.get("assets"), dict) else raw.get("asset")
    if not a and isinstance(raw.get("assets"), list) and raw["assets"]:
        a = raw["assets"][0]
    if isinstance(a, dict):
        name = str(a.get("name") or f"ZeroPlayer_v{version}_Setup.exe")
        gitee, github = canonical_urls(version, name)
        asset = ReleaseAsset(name=name, size=int(a.get("size") or 0),
                             gitee_url=str(a.get("gitee_url") or gitee),
                             github_url=str(a.get("github_url") or github),
                             sha256=str(a.get("sha256") or _parse_sha(str(raw.get("notes") or ""))).lower())
    return ReleaseInfo(version=version, name=str(raw.get("name") or f"Zero Player v{version}"),
                       notes=str(raw.get("notes") or raw.get("body") or ""),
                       published_at=str(raw.get("published_at") or ""), asset=asset,
                       discovered_from="latest.json", raw=raw)


class UpdateChecker:
    """查询与下载更新。

    查询顺序：Gitee API → GitHub API → GitHub latest.json 静态下载地址。
    下载顺序：无论从哪个源发现更新，始终先 Gitee，失败或校验失败后自动切换 GitHub。
    """

    def __init__(self, current_version: str = APP_VERSION,
                 gitee_api: str = GITEE_API_LATEST,
                 github_api: str = GITHUB_API_LATEST,
                 github_latest_json: str = GITHUB_LATEST_JSON,
                 timeout: int = 10):
        self.current_version = current_version
        self.gitee_api = gitee_api
        self.github_api = github_api
        self.github_latest_json = github_latest_json
        self.timeout = timeout
        self.last_errors: list[str] = []

    def _get_json(self, url: str, headers: dict | None = None) -> Any:
        h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if headers:
            h.update(headers)
        r = requests.get(url, headers=h, timeout=self.timeout)
        if r.status_code == 404:
            raise UpdateError(f"404 Not Found: {url}")
        if r.status_code >= 400:
            raise UpdateError(f"HTTP {r.status_code}: {url}")
        try:
            return r.json()
        except Exception as e:
            raise UpdateError(f"响应不是有效 JSON: {url}") from e

    def check(self) -> ReleaseInfo:
        self.last_errors = []
        # 1) Gitee 优先
        try:
            raw = self._get_json(self.gitee_api)
            release = parse_gitee_release(raw)
            if release.version and release.asset:
                return release
            raise UpdateError("Gitee Release 缺少版本号或安装包")
        except Exception as e:
            self.last_errors.append(f"Gitee: {e}")
        # 2) GitHub API
        try:
            raw = self._get_json(self.github_api, {"Accept": "application/vnd.github+json"})
            release = parse_github_release(raw)
            if release.version and release.asset:
                return release
            raise UpdateError("GitHub Release 缺少版本号或安装包")
        except Exception as e:
            self.last_errors.append(f"GitHub: {e}")
        # 3) GitHub latest.json（不经过 API，避免 API 限流）
        try:
            raw = self._get_json(self.github_latest_json)
            release = parse_latest_json(raw)
            if release.version and release.asset:
                return release
            raise UpdateError("latest.json 缺少版本号或安装包")
        except Exception as e:
            self.last_errors.append(f"latest.json: {e}")
        raise UpdateError("；".join(self.last_errors))

    # ------------------------------------------------------------------ download
    def download(self, release: ReleaseInfo, dest_dir: str | Path | None = None,
                 progress: Callable[[int, int, str], None] | None = None,
                 cancelled: Callable[[], bool] | None = None) -> Path:
        if release.asset is None:
            raise UpdateError("该版本没有可下载的安装包")
        dest_dir = Path(dest_dir or (data_dir() / "updates"))
        dest_dir.mkdir(parents=True, exist_ok=True)
        final_path = dest_dir / release.asset.name
        errors: list[str] = []
        for label, url in release.asset.urls():
            part = final_path.with_suffix(final_path.suffix + ".part")
            if part.exists():
                try:
                    part.unlink()
                except OSError:
                    pass
            try:
                headers = {"User-Agent": USER_AGENT}
                with requests.get(url, headers=headers, stream=True, timeout=(10, 45), allow_redirects=True) as r:
                    if r.status_code >= 400:
                        raise UpdateError(f"HTTP {r.status_code}")
                    total = int(r.headers.get("Content-Length") or release.asset.size or 0)
                    got = 0
                    last_emit = 0.0
                    with open(part, "wb") as f:
                        for chunk in r.iter_content(chunk_size=256 * 1024):
                            if cancelled and cancelled():
                                raise UpdateCancelled()
                            if not chunk:
                                continue
                            f.write(chunk)
                            got += len(chunk)
                            now = time.monotonic()
                            if progress and (now - last_emit > 0.08 or (total and got >= total)):
                                progress(got, total, label)
                                last_emit = now
                    if progress:
                        progress(got, max(total, got), label)
                # 校验
                if got < 100_000:
                    raise UpdateError("下载文件异常偏小")
                if release.asset.size and got != release.asset.size:
                    raise UpdateError(f"文件大小不一致（{got} != {release.asset.size}）")
                if release.asset.sha256:
                    import hashlib
                    h = hashlib.sha256()
                    with open(part, "rb") as f:
                        for block in iter(lambda: f.read(1024 * 1024), b""):
                            h.update(block)
                    if h.hexdigest().lower() != release.asset.sha256.lower():
                        raise UpdateError("SHA-256 校验失败")
                os.replace(part, final_path)
                return final_path
            except UpdateCancelled:
                try:
                    if part.exists():
                        part.unlink()
                except OSError:
                    pass
                raise
            except Exception as e:
                errors.append(f"{label}: {e}")
                try:
                    if part.exists():
                        part.unlink()
                except OSError:
                    pass
                continue
        raise UpdateError("更新下载失败：" + "；".join(errors))


def launch_installer_for_update(installer_path: str | Path) -> bool:
    """启动安装包进行静默更新；安装器会等待主程序退出后覆盖安装并重新启动。"""
    path = Path(installer_path)
    if not path.is_file():
        return False
    if os.name == "nt":
        import subprocess
        try:
            subprocess.Popen([str(path), "/S", "/UPDATE=1"], close_fds=True)
            return True
        except Exception:
            return False
    return False