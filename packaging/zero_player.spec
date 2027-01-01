# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：Windows 10/11 64 位，onedir 结构供 NSIS 安装器封装。"""
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
ASSETS = os.path.join(ROOT, 'assets')
MPV_DLL = os.path.join(ROOT, 'vendor', 'mpv-lib', 'libmpv-2.dll')

datas = [
    (ASSETS, 'assets'),
]
binaries = [
    (MPV_DLL, 'mpv'),
]

hiddenimports = collect_submodules('zero_player') + [
    'PySide6.QtSvg',
    'PySide6.QtOpenGLWidgets',
    'av',
    'PIL.Image',
    'PIL.ImageOps',
    'mutagen.flac',
    'mutagen.id3',
    'mutagen.mp4',
    'mutagen.oggvorbis',
    'mutagen.wave',
    'requests',
    'winrt',
    'winrt.runtime',
    'winrt.windows.foundation',
    'winrt.windows.media',
    'winrt.windows.media.core',
    'winrt.windows.media.playback',
    'winrt.windows.storage.streams',
    'winrt.windows.media.control',
]

excludes = [
    'tkinter', 'cv2', 'numpy', 'scipy', 'pandas', 'matplotlib', 'fitz', 'docx',
    'PyQt5', 'PyQt6', 'IPython', 'jupyter', 'notebook', 'pytest', 'setuptools',
    'pip', 'wheel', 'playwright', 'selenium',
]

a = Analysis(
    [os.path.join(ROOT, 'main.py')],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ZeroPlayer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ASSETS, 'zero_player.ico'),
    version=os.path.join(SPECPATH, 'version_info.txt'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='ZeroPlayer',
)
