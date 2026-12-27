import json

from PyQt6.QtCore import Qt, QRectF, QSize, QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QFont, QPen, QPixmap, QLinearGradient, QIcon
from PyQt6.QtWidgets import QStyledItemDelegate, QStyle, QPushButton, QLabel, QWidget, QVBoxLayout, QSizePolicy

from .icons import svg_pixmap, tile

UR = Qt.ItemDataRole.UserRole


def hue(s):
    return sum(ord(c) * (i + 7) for i, c in enumerate(s)) % 360


def initials(s):
    w = [x for x in s.replace("-", " ").split() if x[:1].isalnum()]
    if not w:
        return "?"
    a = w[0]
    if len(a) <= 4 and a.upper() == a:                     # ČT24, JOJ, TA3, CNN
        return a
    return (a[0] + (w[1][0] if len(w) > 1 else "")).upper()


def paint_tile(p, r, name, pm, t, radius):
    """Logo kanálu na kartě, bez loga barevná dlaždice s iniciálami (jako obaly v AudioForge)."""
    path = QPainterPath(); path.addRoundedRect(r, radius, radius)
    if pm is not None and not pm.isNull():
        p.fillPath(path, QColor(t["card"]))
        p.setPen(QPen(QColor(t["border"]), 1)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        m = r.width() * .12
        k = min((r.width() - 2 * m) / pm.width(), (r.height() - 2 * m) / pm.height())
        w, h = pm.width() * k, pm.height() * k
        p.drawPixmap(QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h), pm, QRectF(pm.rect()))
        return
    h = hue(name)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, QColor.fromHsvF(h / 360, .58, .72)); g.setColorAt(1, QColor.fromHsvF(((h + 45) % 360) / 360, .74, .42))
    p.fillPath(path, g)
    s = initials(name)
    f = QFont(p.font()); f.setPixelSize(int(r.width() * (.38 if len(s) < 3 else .31 if len(s) == 3 else .26))); f.setBold(True); p.setFont(f)
    p.setPen(QColor(255, 255, 255, 230))
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, s)


def channel_tile(ch, pm, size, t):
    out = QPixmap(size * 2, size * 2); out.setDevicePixelRatio(2); out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    r = QRectF(.5, .5, size - 1, size - 1)
    if ch:
        paint_tile(p, r, ch["name"], pm, t, 12)
    else:
        p.drawPixmap(r, tile("tv", size), QRectF(0, 0, size * 2, size * 2))
    p.end()
    return out


class Elided(QLabel):
    """Jednořádkový text, který se podle místa zkrátí; celý je v bublině."""

    def __init__(self, text=""):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def setText(self, text):
        self._full = text
        self.setToolTip(text)
        self._fit()

    def text(self):
        return self._full

    def _fit(self):
        super().setText(self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(10, self.width() - 2)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()


class HostPage(QWidget):
    """Dialog zobrazený jako stránka okna. Při odchodu se změny uloží samy."""

    def __init__(self, make, after, close):
        super().__init__()
        self.setObjectName("Page")
        self.make, self.after, self.close_fn = make, after, close
        self.d = None
        self.v = QVBoxLayout(self); self.v.setContentsMargins(0, 0, 0, 0)

    def snap(self):
        return json.dumps(self.d.cfg.d, sort_keys=True, default=str)

    def open(self):
        if self.d is not None:
            return
        self.d = self.make()
        self.d.setWindowFlags(Qt.WindowType.Widget)
        self.v.addWidget(self.d)
        self.before = self.snap()
        self.d.finished.connect(lambda r: self.done_(bool(r)))
        self.d.show()

    def leave(self):
        if self.d is not None:
            self.d.finished.disconnect()
            self.d.accept()
            self.drop(True)

    def drop(self, save):
        d, self.d = self.d, None
        self.v.removeWidget(d)
        if save:
            if hasattr(d, "save"):
                d.save()
            changed = json.dumps(d.cfg.d, sort_keys=True, default=str) != self.before
            self.after(d, changed)
        d.hide()
        d.deleteLater()

    def done_(self, ok):
        self.drop(ok)
        self.close_fn()


class ChannelDelegate(QStyledItemDelegate):
    """Moderní řádek kanálu: dlaždice s logem, název, aktuální pořad a tenký ukazatel průběhu."""
    ROW_H = 72

    def __init__(self, info_fn, parent=None):
        super().__init__(parent)
        self.info = info_fn
        self.t = {}
        self.accent = "#3b82f6"

    def set_theme(self, theme, accent):
        self.t = theme
        self.accent = accent

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), self.ROW_H)

    def paint(self, p, option, index):
        ch = index.data(UR)
        if not ch:
            return
        inf = self.info(ch)
        t = self.t
        acc = QColor(self.accent)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        r = QRectF(option.rect).adjusted(.5, .5, -5.5, -6.5)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        path = QPainterPath(); path.addRoundedRect(r, 13, 13)
        p.fillPath(path, QColor(t["hover"] if selected or hover else t["panel"]))
        p.setPen(QPen(acc if selected else QColor(t["border"]), 1)); p.drawPath(path)

        # logo kanálu
        tile_r = QRectF(r.left() + 9, r.center().y() - 22, 44, 44)
        ic = index.data(Qt.ItemDataRole.DecorationRole)
        pm = ic.pixmap(QSize(96, 96)) if ic is not None and not ic.isNull() else None
        paint_tile(p, tile_r, ch["name"], pm, t, 10)

        # pravý okraj: ikony stavu
        right = r.right() - 12
        full_right = right
        if inf["fav"]:
            sp = svg_pixmap("star-fill", "#f5b301", 15)
            p.drawPixmap(QPointF(right - 15, r.top() + 11), sp)
            right -= 22
        if inf["dead"]:
            p.setBrush(QColor("#ef4444")); p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(right - 4, r.top() + 18), 4, 4)
            right -= 16
        if inf["alts"] > 1:
            f = QFont(option.font); f.setPixelSize(11); f.setBold(True); p.setFont(f)
            txt = "×%d" % inf["alts"]
            bw = p.fontMetrics().horizontalAdvance(txt) + 12
            br = QRectF(right - bw, r.top() + 10, bw, 17)
            bp = QPainterPath(); bp.addRoundedRect(br, 8.5, 8.5)
            p.fillPath(bp, QColor(t.get("border", "#232a3b")))
            p.setPen(QColor(t.get("dim", "#8b93a7")))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, txt)
            right -= bw + 6

        # texty
        tx = tile_r.right() + 12
        tw = max(10, right - tx)
        dead = inf["dead"]
        f1 = QFont(option.font); f1.setPixelSize(14); f1.setWeight(QFont.Weight.DemiBold)
        p.setFont(f1)
        p.setPen(QColor(t["dim"]) if dead else acc if selected else QColor(t["fg"]))
        name = p.fontMetrics().elidedText(ch["name"], Qt.TextElideMode.ElideRight, int(tw))
        p.drawText(QRectF(tx, r.top() + 10, tw, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)

        f2 = QFont(option.font); f2.setPixelSize(12)
        p.setFont(f2)
        p.setPen(QColor(t.get("dim", "#8b93a7")))
        sub = p.fontMetrics().elidedText(inf["sub"], Qt.TextElideMode.ElideRight, int(tw))
        p.drawText(QRectF(tx, r.top() + 30, tw, 17), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, sub)

        if inf["progress"] is not None:
            bar = QRectF(tx, r.bottom() - 10, full_right - tx, 3)
            bp = QPainterPath(); bp.addRoundedRect(bar, 1.5, 1.5)
            p.fillPath(bp, QColor(t.get("border", "#232a3b")))
            fw = bar.width() * max(0.0, min(1.0, inf["progress"]))
            if fw > 1:
                fp = QPainterPath(); fp.addRoundedRect(QRectF(bar.left(), bar.top(), fw, 3), 1.5, 1.5)
                p.fillPath(fp, acc)
        p.restore()


class NavButton(QPushButton):
    """Položka levého menu s barevnou dlaždicí."""

    def __init__(self, text, icon_name):
        super().__init__("  " + text)
        self.setObjectName("Nav")
        self.setCheckable(True)
        self.setIcon(QIcon(tile(icon_name, 25)))
        self.setIconSize(QSize(25, 25))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
