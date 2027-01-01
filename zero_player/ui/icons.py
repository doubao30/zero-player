"""矢量图标库（SVG path -> QPixmap / QPainter），保证各分辨率清晰。"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# 24x24 线性图标；stroke 使用 currentColor，填充图标用 fill="currentColor" stroke="none"
_STROKE_ICONS: dict[str, str] = {
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "back": '<path d="M15 5l-7 7 7 7"/>',
    "chevron_left": '<path d="M15 5l-7 7 7 7"/>',
    "chevron_right": '<path d="M9 5l7 7-7 7"/>',
    "chevron_down": '<path d="M5 9l7 7 7-7"/>',
    "chevron_up": '<path d="M5 15l7-7 7 7"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "minimize": '<path d="M5 12h14"/>',
    "maximize": '<rect x="5" y="5" width="14" height="14" rx="2.5"/>',
    "restore": '<rect x="4.5" y="8" width="11" height="11" rx="2"/><path d="M8.5 5.5h9a2 2 0 0 1 2 2v9"/>',
    "folder": '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2.2h7a2 2 0 0 1 2 2v7.8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    "folder_open": '<path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2.2h6.5a2 2 0 0 1 2 2v1.3"/><path d="M4.2 11h15.3a1.2 1.2 0 0 1 1.17 1.48l-1.45 5.7a2 2 0 0 1-1.94 1.52H5.2a2 2 0 0 1-1.94-1.52l-1.1-4.3A1.6 1.6 0 0 1 3.75 11z"/>',
    "file_plus": '<path d="M13 3.5H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9.5z"/><path d="M13 3.5v6h6M12 12v5M9.5 14.5h5"/>',
    "file": '<path d="M13 3.5H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9.5z"/><path d="M13 3.5v6h6"/>',
    "music": '<path d="M9 18V6l10-2v12"/><ellipse cx="6.5" cy="18" rx="2.5" ry="2.2"/><ellipse cx="16.5" cy="16" rx="2.5" ry="2.2"/>',
    "film": '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M7.5 4.5v15M16.5 4.5v15M3.5 9h4M3.5 15h4M16.5 9h4M16.5 15h4"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "sliders": '<path d="M4 7h5M13 7h7M4 12h9M17 12h3M4 17h2M10 17h10"/><circle cx="11" cy="7" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="8" cy="17" r="2"/>',
    "gear": '<circle cx="12" cy="12" r="3.2"/><path d="M19.2 13.3a7.6 7.6 0 0 0 0-2.6l2-1.5-2-3.4-2.3.9a7.4 7.4 0 0 0-2.3-1.3L14.2 3h-4l-.4 2.4a7.4 7.4 0 0 0-2.3 1.3l-2.3-.9-2 3.4 2 1.5a7.6 7.6 0 0 0 0 2.6l-2 1.5 2 3.4 2.3-.9a7.4 7.4 0 0 0 2.3 1.3l.4 2.4h4l.4-2.4a7.4 7.4 0 0 0 2.3-1.3l2.3.9 2-3.4z"/>',
    "playlist": '<path d="M4 6h11M4 11h11M4 16h7"/><path d="M15.5 14.2v5.4l4.5-2.7z" fill="currentColor" stroke="none"/>',
    "camera_play": '<path d="M4 8.5A2.5 2.5 0 0 1 6.5 6h1.2l1.1-1.6h6.4L16.3 6h1.2A2.5 2.5 0 0 1 20 8.5v8A2.5 2.5 0 0 1 17.5 19h-11A2.5 2.5 0 0 1 4 16.5z"/><path d="M10.2 9.4l4.8 2.8-4.8 2.8z" fill="currentColor" stroke="none"/>',
    "volume": '<path d="M4 9.5v5h3.3l4.2 3.5V6L7.3 9.5z"/><path d="M15 9a4.2 4.2 0 0 1 0 6M17.6 6.5a7.8 7.8 0 0 1 0 11"/>',
    "volume_mute": '<path d="M4 9.5v5h3.3l4.2 3.5V6L7.3 9.5z"/><path d="M15.5 9.5l5 5M20.5 9.5l-5 5"/>',
    "check": '<path d="M5 12.5l4.2 4.2L19 7"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4.5 7h15M9 7V4.8h6V7M6.5 7l.8 12a2 2 0 0 0 2 1.8h5.4a2 2 0 0 0 2-1.8l.8-12M10 11v5.5M14 11v5.5"/>',
    "refresh": '<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6.2 8.2A7 7 0 0 1 19 10M17.8 15.8A7 7 0 0 1 5 14"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.2M12 7.8h.01"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9M10 6H6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4"/>',
    "monitor": '<rect x="3" y="4.5" width="18" height="12.5" rx="2.5"/><path d="M8.5 20h7M12 17v3"/>',
    "sparkles": '<path d="M12 3.5l1.7 4.8 4.8 1.7-4.8 1.7L12 16.5l-1.7-4.8L5.5 10l4.8-1.7z"/><path d="M18.5 15l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
    "download": '<path d="M12 4v11M7.5 10.8L12 15.3l4.5-4.5M5 19.5h14"/>',
    "upload_cloud": '<path d="M7 18.5a4.2 4.2 0 0 1-.7-8.3A5.6 5.6 0 0 1 17 9.2a4.7 4.7 0 0 1 .3 9.3"/><path d="M12 17V10M9.2 12.6L12 9.8l2.8 2.8"/>',
    "link": '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l2.2-2.2a4.5 4.5 0 0 0-6.4-6.4L11 6.6"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-2.2 2.2a4.5 4.5 0 0 0 6.4 6.4l1.2-1.2"/>',
    "pause_circle": '<circle cx="12" cy="12" r="8.8"/><path d="M9.6 8.8v6.4M14.4 8.8v6.4"/>',
    "play_circle": '<circle cx="12" cy="12" r="8.8"/><path d="M10 8.5l5.5 3.5-5.5 3.5z" fill="currentColor" stroke="none"/>',
    "rotate_ccw": '<path d="M4 5v5h5"/><path d="M5.8 10A7.5 7.5 0 1 1 7 17"/>',
    "rotate_cw": '<path d="M20 5v5h-5"/><path d="M18.2 10A7.5 7.5 0 1 0 17 17"/>',
    "edit": '<path d="M4.5 19.5l4.2-.9L19 8.3a2.2 2.2 0 0 0-3.1-3.1L5.6 15.5z"/><path d="M14.5 6.6l3 3"/>',
    "eye": '<path d="M2.8 12s3.3-6.2 9.2-6.2S21.2 12 21.2 12s-3.3 6.2-9.2 6.2S2.8 12 2.8 12z"/><circle cx="12" cy="12" r="2.7"/>',
    "palette": '<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.4 0 2.2-.8 2.2-1.8 0-1.5-1.2-1.8-1.2-3 0-1 .8-1.7 2-1.7h1.8a3.7 3.7 0 0 0 3.7-3.7c0-3.9-3.8-6.8-8.5-6.8z"/><circle cx="7.8" cy="11" r="1"/><circle cx="10.3" cy="7.6" r="1"/><circle cx="14.5" cy="7.6" r="1"/><circle cx="16.8" cy="10.5" r="1"/>',
    "list": '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
    "arrow_left": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "arrow_right": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "pin": '<path d="M9 4h6l-1 5 3 3v2H7v-2l3-3zM12 14v6"/>',
    "subtitles": '<rect x="3.5" y="5" width="17" height="14" rx="3"/><path d="M7 11h4M13 11h4M7 15h6"/>',
    "mode_shuffle": '<path d="M4 7h3c4.2 0 6 10 10.2 10H20"/><path d="M4 17h3c1.6 0 2.8-1.4 3.8-3"/><path d="M14 7h3c1 0 2 .5 2.6 1.2"/><path d="M17 4l3 3-3 3M17 14l3 3-3 3"/>',
    "mode_repeat_one": '<path d="M17 4l3 3-3 3"/><path d="M4 11V9a2 2 0 0 1 2-2h14"/><path d="M7 20l-3-3 3-3"/><path d="M20 13v2a2 2 0 0 1-2 2H4"/><path d="M12 10.3l1.6-1.1v5.6"/>',
    "mode_sequential": '<path d="M4 7h9M4 12h9M4 17h6"/><path d="M16 7v10M13 14l3 3 3-3"/>',
    "mode_list_loop": '<path d="M17 4l3 3-3 3"/><path d="M4 11V9a2 2 0 0 1 2-2h14"/><path d="M7 20l-3-3 3-3"/><path d="M20 13v2a2 2 0 0 1-2 2H4"/>',
}

_FILL_ICONS: dict[str, str] = {
    "play": '<path d="M8 5.2v13.6a1 1 0 0 0 1.52.85l11.1-6.8a1 1 0 0 0 0-1.7L9.52 4.35A1 1 0 0 0 8 5.2z"/>',
    "pause": '<rect x="6" y="4.5" width="4.2" height="15" rx="1.4"/><rect x="13.8" y="4.5" width="4.2" height="15" rx="1.4"/>',
    "prev": '<rect x="5" y="5" width="2.4" height="14" rx="1.1"/><path d="M19 6.2v11.6a.9.9 0 0 1-1.4.75L8.6 12.75a.9.9 0 0 1 0-1.5l9-5.8a.9.9 0 0 1 1.4.75z"/>',
    "next": '<rect x="16.6" y="5" width="2.4" height="14" rx="1.1"/><path d="M5 6.2v11.6a.9.9 0 0 0 1.4.75l9-5.8a.9.9 0 0 0 0-1.5l-9-5.8A.9.9 0 0 0 5 6.2z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2.2"/>',
    "dot": '<circle cx="12" cy="12" r="4"/>',
    "music_note": '<path d="M9 18V6l10-2v12"/><ellipse cx="6.5" cy="18" rx="2.5" ry="2.2"/><ellipse cx="16.5" cy="16" rx="2.5" ry="2.2"/>',
}


def svg_markup(name: str, color: str = "#FFFFFF", stroke_width: float = 1.8) -> str:
    if name in _FILL_ICONS:
        body = _FILL_ICONS[name]
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
                f'fill="{color}" stroke="none" color="{color}">{body}</svg>')
    body = _STROKE_ICONS.get(name) or _STROKE_ICONS["info"]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-width="{stroke_width}" stroke-linecap="round" '
            f'stroke-linejoin="round" color="{color}">{body}</svg>')


def paint_icon(painter: QPainter, name: str, color: str, x: float, y: float, size: float,
               stroke_width: float = 1.8, opacity: float = 1.0) -> None:
    data = QByteArray(svg_markup(name, color, stroke_width).encode("utf-8"))
    renderer = QSvgRenderer(data)
    old_op = painter.opacity()
    painter.setOpacity(old_op * opacity)
    renderer.render(painter, QRectF(x, y, size, size))
    painter.setOpacity(old_op)


def icon_pixmap(name: str, color: str = "#FFFFFF", size: int = 24, dpr: float = 2.0,
                stroke_width: float = 1.8) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    paint_icon(p, name, color, 0, 0, size, stroke_width)
    p.end()
    return pm


def make_qicon(name: str, color: str = "#FFFFFF", size: int = 24) -> QIcon:
    return QIcon(icon_pixmap(name, color, size))