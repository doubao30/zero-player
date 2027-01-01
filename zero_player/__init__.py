"""Zero Player — 全能本地音视频播放器。"""

APP_NAME = "Zero Player"
APP_TITLE = "Zero Player 播放器"
APP_SLUG = "zero-player"
APP_VERSION = "1.1.0"
APP_BUILD = "2027.01.01"
APP_ID = "ZeroPlayer"
APP_AUTHOR = "zeroapp"
GITHUB_OWNER = "doubao30"
CONTACT_EMAIL = "z18126222832@iCloud.com"

GITEE_REPO = f"https://gitee.com/{APP_AUTHOR}/{APP_SLUG}"
GITHUB_REPO = f"https://github.com/{GITHUB_OWNER}/{APP_SLUG}"
GITEE_API_LATEST = f"https://gitee.com/api/v5/repos/{APP_AUTHOR}/{APP_SLUG}/releases/latest"
GITHUB_API_LATEST = f"https://api.github.com/repos/{GITHUB_OWNER}/{APP_SLUG}/releases/latest"
GITHUB_LATEST_JSON = f"https://github.com/{GITHUB_OWNER}/{APP_SLUG}/releases/latest/download/latest.json"

__all__ = [
    "APP_NAME", "APP_TITLE", "APP_SLUG", "APP_VERSION", "APP_BUILD", "APP_ID",
    "APP_AUTHOR", "GITHUB_OWNER", "CONTACT_EMAIL", "GITEE_REPO", "GITHUB_REPO",
]