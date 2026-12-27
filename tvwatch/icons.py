"""Ikony, barevné dlaždice a jejich barvy – stejné jako v AudioForge a NewsForge."""
from functools import lru_cache

from PyQt6.QtCore import QByteArray, Qt, QRectF
from PyQt6.QtGui import QColor, QIcon, QPixmap, QPainter
from PyQt6.QtSvg import QSvgRenderer

_P = {
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "filter": '<path d="M3.500 5h17l-6.500 8v6l-4-2v-4z"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18c1.6 0 2-1 1.5-2.1-.6-1.3.1-2.6 1.6-2.6H17a4 4 0 0 0 4-4C21 7 17 3 12 3z"/><circle cx="7.5" cy="11" r="1"/><circle cx="11" cy="7.3" r="1"/><circle cx="15.8" cy="8.6" r="1"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.4-5.7L20 8.5"/><path d="M20 3.5v5h-5"/>',
    "star": '<path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9l-5.2 2.8 1-5.9L3.500 9.700l5.900-.8z"/>',
    "mute": '<path d="M4 9.5v5h3.5L12 18.500v-13L7.500 9.500z"/><path d="m16 9.500 5 5M21 9.500l-5 5"/>',
    "vol": '<path d="M4 9.5v5h3.5L12 18.500v-13L7.500 9.500z"/><path d="M15.500 9a4.200 4.200 0 0 1 0 6M18 6.500a7.800 7.800 0 0 1 0 11"/>',
    "prev": '<path d="M18.5 5v14L8.5 12z"/><path d="M5.5 5v14"/>',
    "next": '<path d="M5.5 5v14l10-7z"/><path d="M18.5 5v14"/>',
    "fullscreen": '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
    "recdot": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3.6" fill="currentColor"/>',
    "list": '<path d="M9 6.5h11M9 12h11M9 17.5h11"/><circle cx="4.75" cy="6.5" r=".9"/><circle cx="4.75" cy="12" r=".9"/><circle cx="4.75" cy="17.5" r=".9"/>',
    "folder": '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2h8.5A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/>',
    "trash": '<path d="M4 6.5h16M9.5 6.5V4h5v2.5M6 6.5l1 14h10l1-14"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.7h.01"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "left": '<path d="m14.5 5-7 7 7 7"/>', "right": '<path d="m9.5 5 7 7-7 7"/>',
    "home": '<path d="M3.5 11 12 4l8.5 7"/><path d="M5.5 9.5V20h13V9.5"/><path d="M10 20v-5.5h4V20"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "cloud": '<path d="M7 18.5a4.3 4.3 0 0 1-.6-8.5 6 6 0 0 1 11.6 1.2 3.7 3.7 0 0 1-.6 7.3z"/>',
    "edit": '<path d="M4 20l1-4.500L16.500 4l3.500 3.500L8.500 19z"/><path d="m14 6.500 3.500 3.500"/>',
    "file": '<path d="M6 2.5h8.5L19 7v14.5H6z"/><path d="M14 2.5V7h5"/>',
    "export": '<path d="M12 3v12M7 8l5-5 5 5"/><path d="M5 14v5h14v-5"/>',
    "eq": '<path d="M6 3.5v6M6 14v6.5M12 3.5V12M12 16.5v4M18 3.5v3M18 11v9.5"/><path d="M3.8 11.8h4.4M9.8 14.2h4.4M15.8 8.8h4.4"/>',
    "playo": '<path d="M7 4.5v15l12-7.5z"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4.500 20c.8-4 3.800-6 7.500-6s6.700 2 7.500 6"/>',
    "play": '<polygon points="6 4 20 12 6 20 6 4" fill="currentColor"/>',
    "pause": '<rect x="6" y="4" width="4" height="16" rx="1" fill="currentColor"/>'
             '<rect x="14" y="4" width="4" height="16" rx="1" fill="currentColor"/>',
    "rec": '<circle cx="12" cy="12" r="6" fill="currentColor"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/>',
    "camera": '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z"/>'
              '<circle cx="12" cy="13" r="3"/>',
    "star-fill": '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2" fill="currentColor"/>',
    "vol-low": '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="currentColor"/>'
               '<path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>',
    "more": '<circle cx="5" cy="12" r="1.6" fill="currentColor"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/>'
            '<circle cx="19" cy="12" r="1.6" fill="currentColor"/>',
    "exit-fullscreen": '<path d="M8 3v3a2 2 0 0 1-2 2H3"/><path d="M21 8h-3a2 2 0 0 1-2-2V3"/>'
                       '<path d="M3 16h3a2 2 0 0 1 2 2v3"/><path d="M16 21v-3a2 2 0 0 1 2-2h3"/>',
    "guide": '<rect x="3" y="4" width="18" height="16" rx="2"/><line x1="3" y1="10" x2="21" y2="10"/>'
             '<line x1="9" y1="4" x2="9" y2="20"/>',
    "back30": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><polyline points="3 3 3 8 8 8"/>',
    "fwd30": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><polyline points="21 3 21 8 16 8"/>',
    "tv": '<rect x="2" y="7" width="20" height="14" rx="2"/><polyline points="17 2 12 7 7 2"/>',
    "sliders": '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/>'
               '<line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/>'
               '<line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
    "captions": '<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M10 10.5a2.2 2.2 0 1 0 0 3"/><path d="M17 10.5a2.2 2.2 0 1 0 0 3"/>',
    "sort": '<line x1="4" y1="6" x2="20" y2="6"/><line x1="4" y1="12" x2="15" y2="12"/><line x1="4" y1="18" x2="10" y2="18"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    "film": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
    "layers": '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/>'
              '<polyline points="2 12 12 17 22 12"/>',
}


@lru_cache(maxsize=512)
def svg_pixmap(name, color, size=20, dpr=2.0):
    body = _P.get(name, "").replace("currentColor", color)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%s" '
           'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" color="%s">%s</svg>'
           % (color, color, body))
    r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = int(size * dpr)
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, px, px))
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def icon(name, color="#e5e7eb", size=20):
    return QIcon(svg_pixmap(name, color, size))


TILES = {
    "home": ("#f43f5e", "#8b5cf6"),
    "tv": ("#14b8a6", "#0ea5e9"), "guide": ("#a855f7", "#ec4899"), "film": ("#ef4444", "#f97316"), "globe": ("#22c55e", "#14b8a6"),
    "settings": ("#64748b", "#475569"), "star": ("#fbbf24", "#f97316"), "clock": ("#f97316", "#f59e0b"),
}
TINT = {
    "left": "#60a5fa", "right": "#60a5fa",
    "search": "#38bdf8", "refresh": "#2dd4bf", "filter": "#a78bfa", "sort": "#60a5fa", "globe": "#38bdf8", "star": "#fbbf24", "star-fill": "#fbbf24",
    "prev": "#38bdf8", "next": "#38bdf8", "vol": "#38bdf8", "vol-low": "#38bdf8", "mute": "#f87171", "sliders": "#4ade80", "camera": "#fb923c",
    "captions": "#a78bfa", "more": "#94a3b8", "fullscreen": "#a78bfa", "exit-fullscreen": "#a78bfa", "back30": "#38bdf8", "fwd30": "#38bdf8",
    "plus": "#22c55e", "trash": "#f87171", "folder": "#fbbf24", "file": "#94a3b8", "edit": "#a78bfa", "check": "#22c55e", "clock": "#fbbf24",
    "external": "#38bdf8", "rec": "#ef4444", "film": "#fb7185", "playo": "#22c55e",
}


def mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in
                                   ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue())))


def contrast(a, b):
    def lum(c):
        c = QColor(c)
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in (c.redF(), c.greenF(), c.blueF())]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = sorted((lum(a), lum(b)))
    return (y + .05) / (x + .05)


def on_accent(t):
    """Barva textu na zvýrazněném tlačítku – čitelná i na světle zelené."""
    return "#ffffff" if contrast("#ffffff", mix(t["accent"], t["accent2"], .5)) >= 2.1 else "#0b0f14"


def tint(name, t):
    """Barva ikony tlačítka; na světlém podkladu se ztmaví, aby byla vidět."""
    c = TINT.get(name, t["fg"])
    if contrast(c, t["panel"]) < 2.6:
        c = mix(c, "#000000" if not t.get("dark") else "#ffffff", .3)
    return c


@lru_cache(maxsize=64)
def tile(name, size=25):
    """Barevná dlaždice s bílým znakem (postranní panel, nadpisy)."""
    a, b = TILES.get(name, TILES["tv"])
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
           '<stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/></linearGradient></defs>'
           '<rect width="40" height="40" rx="11" fill="url(#g)"/><path d="M0 11A11 11 0 0 1 11 0H29A11 11 0 0 1 40 11V19H0Z" '
           'fill="#fff" fill-opacity=".14"/><g transform="translate(6.5 6.5) scale(1.125)" fill="none" stroke="#fff" '
           'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">%s</g></svg>'
           % (a, b, _P[name].replace("currentColor", "#fff")))
    return render(svg, size)


def render(svg, size, dpr=2.0):
    r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = int(size * dpr)
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, px, px))
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm
