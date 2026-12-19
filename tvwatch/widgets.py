from PyQt6.QtCore import Qt, QRectF, QSize, QPointF
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QFont, QPen, QBrush
from PyQt6.QtWidgets import QStyledItemDelegate, QStyle, QPushButton

from .icons import svg_pixmap, icon

UR = Qt.ItemDataRole.UserRole


class ChannelDelegate(QStyledItemDelegate):
    """Moderní řádek kanálu: dlaždice s logem, název, aktuální pořad a tenký ukazatel průběhu."""
    ROW_H = 66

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

        r = QRectF(option.rect).adjusted(4, 2, -4, -2)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hover:
            bg = QColor(acc) if selected else QColor(t.get("hover", "#1d2335"))
            if selected:
                bg.setAlpha(46)
            path = QPainterPath(); path.addRoundedRect(r, 12, 12)
            p.fillPath(path, bg)
            if selected:
                p.setPen(QPen(QColor(acc.red(), acc.green(), acc.blue(), 110), 1))
                p.drawPath(path)
                bar = QPainterPath()
                bar.addRoundedRect(QRectF(r.left() + 1, r.center().y() - 11, 3, 22), 1.5, 1.5)
                p.fillPath(bar, acc)

        # dlaždice s logem
        tile = QRectF(r.left() + 12, r.center().y() - 22, 44, 44)
        tp = QPainterPath(); tp.addRoundedRect(tile, 11, 11)
        p.fillPath(tp, QColor(t.get("card", "#171b27")))
        p.setPen(QPen(QColor(t.get("border", "#232a3b")), 1)); p.drawPath(tp)
        ic = index.data(Qt.ItemDataRole.DecorationRole)
        pm = ic.pixmap(QSize(34, 34)) if ic is not None and not ic.isNull() else None
        if pm is not None and not pm.isNull():
            w = pm.width() / pm.devicePixelRatio(); h = pm.height() / pm.devicePixelRatio()
            p.drawPixmap(QPointF(tile.center().x() - w / 2, tile.center().y() - h / 2), pm)
        else:
            f = QFont(option.font); f.setPointSizeF(13); f.setBold(True); p.setFont(f)
            p.setPen(QColor(self.accent))
            p.drawText(tile, Qt.AlignmentFlag.AlignCenter, (ch["name"][:1] or "?").upper())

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
            f = QFont(option.font); f.setPointSizeF(8.5); f.setBold(True); p.setFont(f)
            txt = "×%d" % inf["alts"]
            bw = p.fontMetrics().horizontalAdvance(txt) + 12
            br = QRectF(right - bw, r.top() + 10, bw, 17)
            bp = QPainterPath(); bp.addRoundedRect(br, 8.5, 8.5)
            p.fillPath(bp, QColor(t.get("border", "#232a3b")))
            p.setPen(QColor(t.get("dim", "#8b93a7")))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, txt)
            right -= bw + 6

        # texty
        tx = tile.right() + 12
        tw = max(10, right - tx)
        dead = inf["dead"]
        f1 = QFont(option.font); f1.setPointSizeF(10.5); f1.setWeight(QFont.Weight.DemiBold)
        p.setFont(f1)
        p.setPen(QColor(t.get("dim") if dead else (t.get("fg") if not selected else t.get("fg"))))
        name = p.fontMetrics().elidedText(ch["name"], Qt.TextElideMode.ElideRight, int(tw))
        p.drawText(QRectF(tx, r.top() + 9, tw, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)

        f2 = QFont(option.font); f2.setPointSizeF(9)
        p.setFont(f2)
        p.setPen(QColor(t.get("dim", "#8b93a7")))
        sub = p.fontMetrics().elidedText(inf["sub"], Qt.TextElideMode.ElideRight, int(tw))
        p.drawText(QRectF(tx, r.top() + 29, tw, 17), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, sub)

        if inf["progress"] is not None:
            bar = QRectF(tx, r.bottom() - 8, full_right - tx, 3)
            bp = QPainterPath(); bp.addRoundedRect(bar, 1.5, 1.5)
            p.fillPath(bp, QColor(t.get("border", "#232a3b")))
            fw = bar.width() * max(0.0, min(1.0, inf["progress"]))
            if fw > 1:
                fp = QPainterPath(); fp.addRoundedRect(QRectF(bar.left(), bar.top(), fw, 3), 1.5, 1.5)
                p.fillPath(fp, acc)
        p.restore()


class NavButton(QPushButton):
    """Položka boční navigace s akcentovým proužkem (jako ve Strážci a Stahovači)."""

    def __init__(self, text, icon_name, theme, accent, checkable=True):
        super().__init__("  " + text)
        self.icon_name = icon_name
        self.theme = theme            # funkce -> slovník barev
        self.accent = accent          # funkce -> barva zvýraznění
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(40)
        self.setIconSize(QSize(20, 20))
        self.toggled.connect(lambda _: self.restyle())
        self.restyle()

    def restyle(self):
        t, acc = self.theme(), self.accent()
        on = self.isChecked()
        self.setIcon(icon(self.icon_name, acc if on else t["dim"], 20))
        self.setStyleSheet(
            "QPushButton{text-align:left;padding:0 0 0 14px;border:none;border-radius:10px;"
            "background:%s;color:%s;font-weight:%s;font-size:13.5px;}"
            "QPushButton:hover{background:%s;color:%s;}"
            % (t["hover"] if on else "transparent", t["fg"] if on else t["dim"], "700" if on else "600",
               t["hover"], t["fg"]))

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.isChecked():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.accent()))
            p.drawRoundedRect(QRectF(0, 10, 4, self.height() - 20), 2, 2)
            p.end()
