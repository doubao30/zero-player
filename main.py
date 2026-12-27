"""Zero Player 启动入口（供源码直接运行与 PyInstaller 打包使用）。"""
from __future__ import annotations

from zero_player.app import run

if __name__ == "__main__":
    raise SystemExit(run())
