"""Stránka Domů: velká karta s kanálem a řady pořadů (stejná stavba jako v AudioForge a NewsForge)."""
import time
from datetime import datetime

from PyQt6.QtCore import QAbstractListModel, QModelIndex, QPoint, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import (QAbstractItemView, QDialog, QFrame, QListWidget, QListWidgetItem, QHBoxLayout, QLabel, QListView, QMenu, QProgressBar, QScrollArea,
                             QSizePolicy, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import home
from .i18n import T
from .icons import on_accent, svg_pixmap
from .widgets import Elided, channel_tile, hue, initials, paint_tile

UR = Qt.ItemDataRole.UserRole
TITLES = {"now": "Právě běží", "fav": "Oblíbené kanály", "evening": "Dnes večer v televizi", "tomorrow": "Zítra večer v televizi",
          "film": "Filmy", "sport": "Sport", "soon": "Začíná za chvíli", "recent": "Naposledy sledované", "rec": "Nahrávky ze serveru",
          "late": "Pozdě večer", "series": "Seriály", "kids": "Pro děti", "docs": "Dokumenty", "news": "Zprávy", "music": "Hudba", "plan": "Naplánované nahrávky"}
DAYS = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"]
MONTHS = ["ledna", "února", "března", "dubna", "května", "června", "července", "srpna", "září", "října", "listopadu", "prosince"]


def hm(ts):
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def two_colors(name):
    h = hue(name)
    return QColor.fromHsvF(h / 360, .58, .72), QColor.fromHsvF(((h + 45) % 360) / 360, .74, .42)


def play_mark(p, c, rad, t, accent):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(accent)); p.drawEllipse(c, rad, rad)
    p.setBrush(QColor(on_accent(t)))
    s = rad * .46
    p.drawPolygon(QPolygonF([QPointF(c.x() - s * .7, c.y() - s), QPointF(c.x() - s * .7, c.y() + s), QPointF(c.x() + s, c.y())]))


class Model(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.items = []

    def rowCount(self, _p=QModelIndex()):
        return len(self.items)

    def data(self, i, role=Qt.ItemDataRole.DisplayRole):
        if not i.isValid():
            return None
        ch, p = self.items[i.row()]
        if role == UR:
            return ch, p
        if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return "%s\n%s  %s–%s" % (p[2], ch["name"], hm(p[0]), hm(p[1])) if p else ch["name"]
        return None

    @staticmethod
    def key(items):
        return [(c["url"], p[0] if p else 0, p[2] if p else "") for c, p in items]

    def set(self, items):
        if self.key(items) == self.key(self.items):        # beze změny: řada zůstane posunutá, kde byla
            self.items = items
            return False
        self.beginResetModel(); self.items = items; self.endResetModel()
        return True


class CardDelegate(QStyledItemDelegate):
    """Karta pořadu (nahoře barevný pruh s logem, dole název a čas) nebo menší karta kanálu."""
    PROG, CHAN = QSize(256, 172), QSize(172, 154)

    def __init__(self, view, page, chans):
        super().__init__(view)
        self.v, self.page, self.chans = view, page, chans

    def sizeHint(self, _o, _i):
        return self.CHAN if self.chans else self.PROG

    def head(self, r):
        return QRectF(r.x(), r.y(), r.width(), 92 if self.chans else 88)

    def play_at(self, rect):
        h = self.head(self.card(rect))
        return QPointF(h.right() - 26, h.bottom() - 25)

    @staticmethod
    def card(rect):
        return QRectF(rect).adjusted(1, 3.5, -11, -4.5)

    def text(self, p, r, s, col, px, bold=False, right=False):
        f = QFont(self.v.font()); f.setPixelSize(px)
        if bold:
            f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f); p.setPen(QColor(col))
        p.drawText(r, Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft),
                   QFontMetrics(f).elidedText(s, Qt.TextElideMode.ElideRight, int(r.width())))

    def paint(self, p, o, i):
        ch, pr = i.data(UR)
        t, acc, now = self.page.t, self.page.accent, time.time()
        p.save()
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        r = self.card(o.rect)
        hot = self.v.over == i.row() or (self.v.hasFocus() and self.v.currentIndex() == i)
        playing = self.page.app.current is not None and self.page.app.current["url"] == ch["url"]
        path = QPainterPath(); path.addRoundedRect(r, 14, 14)
        p.fillPath(path, QColor(t["hover"] if hot else t["panel"]))
        h = self.head(r)
        pm = self.page.app.logo_pixmap(ch)
        a, b = two_colors(ch["name"])
        p.save(); p.setClipPath(path)
        g = QLinearGradient(h.topLeft(), h.bottomRight()); g.setColorAt(0, a); g.setColorAt(1, b)
        p.fillRect(h, g)
        p.restore()
        if self.chans:
            if pm is not None and not pm.isNull():
                paint_tile(p, QRectF(h.center().x() - 32, h.center().y() - 32, 64, 64), ch["name"], pm, t, 14)
            else:
                f = QFont(self.v.font()); f.setPixelSize(34); f.setBold(True); p.setFont(f)
                p.setPen(QColor(255, 255, 255, 235)); p.drawText(h, Qt.AlignmentFlag.AlignCenter, initials(ch["name"]))
            cur = self.page.app.now_next(ch)[0]
            self.text(p, QRectF(r.x() + 12, h.bottom() + 6, r.width() - 24, 20), ch["name"], acc if playing else t["fg"], 13, True)
            self.text(p, QRectF(r.x() + 12, h.bottom() + 25, r.width() - 24, 17), cur[2] if cur else ch.get("group") or "", t["dim"], 12)
            pr, on = cur, playing
        else:
            if pm is not None and not pm.isNull():
                paint_tile(p, QRectF(r.x() + 12, h.y() + 12, 46, 46), ch["name"], pm, t, 11)
                x = r.x() + 68
            else:
                x = r.x() + 14
            self.text(p, QRectF(x, h.y() + 14, r.right() - x - 12, 22), ch["name"], "#ffffff", 15, True)
            live = pr[0] <= now < pr[1]
            on = playing and live
            left = max(1, round((pr[1] - now) / 60))
            wait = round((pr[0] - now) / 60)
            tag = T("nahráno") if ch.get("vid") else T("ještě %d min") % left if live else T("za %d min") % max(1, wait) if wait <= 90 else hm(pr[0])
            f = QFont(self.v.font()); f.setPixelSize(11); f.setBold(True); p.setFont(f)
            w = p.fontMetrics().horizontalAdvance(tag) + 16
            bp = QPainterPath(); bp.addRoundedRect(QRectF(r.x() + 12, h.bottom() - 26, w, 19), 9.5, 9.5)
            p.fillPath(bp, QColor(0, 0, 0, 120)); p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(r.x() + 12, h.bottom() - 26, w, 19), Qt.AlignmentFlag.AlignCenter, tag)
            flag = self.page.app.prog_flag(ch, pr)
            if flag:                               # naplánovaná nebo běžící nahrávka
                p.setPen(QPen(QColor("#ffffff"), 1.5)); p.setBrush(QColor("#ef4444"))
                p.drawEllipse(QPointF(r.x() + 24 + w, h.bottom() - 16.5), 5, 5)
            self.text(p, QRectF(r.x() + 13, h.bottom() + 9, r.width() - 26, 21), pr[2], acc if on else t["fg"], 14, True)
            day = ""
            if pr[0] > now and datetime.fromtimestamp(pr[0]).date() != datetime.fromtimestamp(now).date():
                day = T("zítra") + " "
            info = datetime.fromtimestamp(pr[1]).strftime("%d.%m. %H:%M") if ch.get("vid") else "%s%s–%s" % (day, hm(pr[0]), hm(pr[1]))
            if pr[4]:
                info += "  •  " + pr[4]
            self.text(p, QRectF(r.x() + 13, h.bottom() + 31, r.width() - 26, 18), info, t["dim"], 12)
            if not live and pr[3]:
                self.text(p, QRectF(r.x() + 13, h.bottom() + 49, r.width() - 26, 17), pr[3].split("\n")[0], t["dim"], 11)
        if pr and pr[0] <= now < pr[1]:
            bar = QRectF(r.x() + 12, r.bottom() - 12, r.width() - 24, 4)
            q = QPainterPath(); q.addRoundedRect(bar, 2, 2); p.fillPath(q, QColor(t["border"]))
            q = QPainterPath(); q.addRoundedRect(QRectF(bar.x(), bar.y(), max(4, bar.width() * (now - pr[0]) / max(1, pr[1] - pr[0])), 4), 2, 2)
            g = QLinearGradient(bar.topLeft(), bar.topRight()); g.setColorAt(0, QColor(acc)); g.setColorAt(1, QColor(self.page.accent2))
            p.fillPath(q, g)
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(acc if hot or on else t["border"]), 1.4 if on else 1)); p.drawPath(path)
        if hot:
            play_mark(p, self.play_at(o.rect), 17, t, acc)
        p.restore()


class Row(QListView):
    """Vodorovná řada karet. Svislé kolečko posouvá stránku, s klávesou Shift řadu."""
    opened, played = pyqtSignal(object, object), pyqtSignal(object, object)
    menu = pyqtSignal(object, object, QPoint)

    def __init__(self, page, chans):
        super().__init__()
        self.setObjectName("Shelf")
        self.over = -1
        self.m, self.d = Model(), CardDelegate(self, page, chans)
        self.setModel(self.m); self.setItemDelegate(self.d)
        self.setFlow(QListView.Flow.LeftToRight); self.setWrapping(False); self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setHorizontalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(self.d.sizeHint(None, None).height() + 4)

    def mouseMoveEvent(self, e):
        i = self.indexAt(e.position().toPoint()).row()
        if i != self.over:
            self.over = i
            self.viewport().update()
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)

    def leaveEvent(self, e):
        self.over = -1
        self.viewport().update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        i = self.indexAt(e.position().toPoint())
        super().mouseReleaseEvent(e)
        if e.button() == Qt.MouseButton.LeftButton and i.isValid():
            d = e.position() - self.d.play_at(self.visualRect(i))
            (self.played if d.x() ** 2 + d.y() ** 2 <= 22 ** 2 else self.opened).emit(*i.data(UR))

    def contextMenuEvent(self, e):
        i = self.indexAt(e.pos())
        if i.isValid():
            self.menu.emit(*i.data(UR), e.globalPos())

    def wheelEvent(self, e):
        d = e.angleDelta()
        if abs(d.x()) > abs(d.y()) or e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            b = self.horizontalScrollBar()
            b.setValue(b.value() - (d.x() or d.y()))
            e.accept()
        else:
            e.ignore()


class Shelf(QWidget):
    def __init__(self, page, key):
        super().__init__()
        self.key = key
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(4)
        h = QHBoxLayout(); h.setSpacing(2)
        self.title = QLabel(T(TITLES[key])); self.title.setObjectName("H2")
        h.addWidget(self.title); h.addStretch()
        self.row = Row(page, key in ("fav", "recent"))
        b = self.row.horizontalScrollBar()
        step = lambda: max(180, self.row.width() - 260)
        self.l = page.app.mkicon("left", lambda: b.setValue(b.value() - step()), T("Posunout doleva"), "IconBox", size=17)
        self.r = page.app.mkicon("right", lambda: b.setValue(b.value() + step()), T("Posunout doprava"), "IconBox", size=17)
        h.addWidget(self.l); h.addWidget(self.r)
        b.rangeChanged.connect(lambda *_: self.arrows()); b.valueChanged.connect(lambda *_: self.arrows())
        v.addLayout(h); v.addWidget(self.row)
        self.arrows()

    def arrows(self):
        b = self.row.horizontalScrollBar()
        for w, on in ((self.l, b.value() > 0), (self.r, b.value() < b.maximum())):
            sp = w.sizePolicy(); sp.setRetainSizeWhenHidden(True); w.setSizePolicy(sp)
            w.setVisible(on)


class Hero(QFrame):
    """Velká karta nahoře: právě hrající, naposledy sledovaný nebo první kanál."""

    def __init__(self, page):
        super().__init__()
        self.setObjectName("HomeHero")
        self.page, self.ch = page, None
        app = page.app
        h = QHBoxLayout(self); h.setContentsMargins(26, 22, 26, 22); h.setSpacing(22)
        self.logo = QLabel(); self.logo.setFixedSize(124, 124); h.addWidget(self.logo)
        v = QVBoxLayout(); v.setSpacing(4); v.addStretch()
        self.cap = QLabel(""); self.cap.setObjectName("Caption")
        self.title = Elided(""); self.title.setObjectName("H1")
        self.sub = Elided(""); self.sub.setObjectName("Muted")
        self.bar = QProgressBar(); self.bar.setRange(0, 1000); self.bar.setTextVisible(False); self.bar.setFixedHeight(5)
        for w in (self.cap, self.title, self.sub):
            v.addWidget(w)
        v.addSpacing(3); v.addWidget(self.bar); v.addSpacing(8)
        b = QHBoxLayout(); b.setSpacing(8)
        self.play = app.mkbtn(T("Sledovat"), lambda: self.ch and page.play(self.ch, None), "", "Primary")
        self.guide = app.mkbtn(T("Program kanálu"), lambda: self.ch and page.guide(self.ch, None))
        self.fav = app.mkicon("star", lambda: self.ch and app.toggle_fav(self.ch), T("Oblíbený"), "IconBox")
        b.addWidget(self.play); b.addWidget(self.guide); b.addWidget(self.fav); b.addStretch()
        v.addLayout(b); v.addStretch()
        h.addLayout(v, 1)
        self.next = QWidget(); self.next.setFixedWidth(330)
        nv = QVBoxLayout(self.next); nv.setContentsMargins(0, 0, 0, 0); nv.setSpacing(7); nv.addStretch()
        c = QLabel(T("DÁL V PROGRAMU")); c.setObjectName("Caption"); nv.addWidget(c)
        self.lines = []
        for _ in range(4):
            w = QWidget(); l = QHBoxLayout(w); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(10)
            a = QLabel(""); a.setObjectName("Muted"); a.setFixedWidth(42); e = Elided("")
            l.addWidget(a); l.addWidget(e, 1); nv.addWidget(w); self.lines.append((w, a, e))
        nv.addStretch()
        h.addWidget(self.next)

    def set(self, ch, cap):
        self.ch = ch
        app, now = self.page.app, time.time()
        self.setVisible(ch is not None)
        if ch is None:
            return
        self.cap.setText(cap)
        self.logo.setPixmap(channel_tile(ch, app.logo_pixmap(ch), 124, self.page.t))
        cur, _n = app.now_next(ch)
        self.title.setText(cur[2] if cur else ch["name"])
        self.sub.setText("%s  •  %s–%s  •  %s" % (ch["name"], hm(cur[0]), hm(cur[1]), T("ještě %d min") % max(1, round((cur[1] - now) / 60)))
                         if cur else ch.get("group") or "")
        self.bar.setVisible(cur is not None)
        if cur:
            self.bar.setValue(int(1000 * (now - cur[0]) / max(1, cur[1] - cur[0])))
        nxt = [p for p in app.epg.upcoming(ch, now, 5) if p[0] > now][:4] if app.cfg["epg_enabled"] else []
        self.next.setVisible(bool(nxt))
        for (w, a, e), p in zip(self.lines, nxt + [None] * 4):
            w.setVisible(p is not None)
            if p:
                a.setText(hm(p[0])); e.setText(p[2])
        on = ch["url"] in app.cfg["favorites"]
        app.set_btn_icon(self.fav, "star-fill" if on else "star", color="#f5b301" if on else None)
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.ch:
            return
        a, b = two_colors(self.ch["name"])             # jemný nádech barvy kanálu přes kartu
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath(); path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, 18)
        g = QLinearGradient(0, 0, self.width(), self.height())
        k = 105 if self.page.t.get("dark") else 60
        a.setAlpha(k); b.setAlpha(k // 5)
        g.setColorAt(0, a); g.setColorAt(.75, b)
        p.fillPath(path, g); p.end()


class LayoutDialog(QDialog):
    """Které řady se na Domů ukážou a v jakém pořadí. Společné pro počítač i mobil."""

    def __init__(self, app):
        super().__init__(app)
        self.setWindowTitle(T("Upravit Domů")); self.setMinimumWidth(420)
        v = QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(10)
        t = QLabel(T("Upravit Domů")); t.setObjectName("H2"); v.addWidget(t)
        h = QLabel(T("Řady přetáhněte do pořadí, jaké chcete, a nepotřebné vypněte.")); h.setObjectName("Hint"); h.setWordWrap(True); v.addWidget(h)
        self.l = QListWidget(); self.l.setObjectName("Panel"); self.l.setMinimumHeight(330)
        self.l.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        for k, on in home.layout(app.cfg["home_rows"]):
            it = QListWidgetItem(T("Večer v televizi") if k == "evening" else T(TITLES[k])); it.setData(UR, k)
            it.setFlags((it.flags() | Qt.ItemFlag.ItemIsUserCheckable) & ~Qt.ItemFlag.ItemIsDropEnabled)
            it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            self.l.addItem(it)
        v.addWidget(self.l)
        b = QHBoxLayout(); b.addStretch()
        b.addWidget(app.mkbtn(T("Zrušit"), self.reject)); b.addWidget(app.mkbtn(T("Uložit"), self.accept, "", "Primary"))
        v.addLayout(b)

    def value(self):
        return [[self.l.item(i).data(UR), self.l.item(i).checkState() == Qt.CheckState.Checked] for i in range(self.l.count())]


class HomePage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.setObjectName("Page")
        self.app = app
        self.t, self.accent, self.accent2 = app.cur_theme(), app.cur_accent(), app.cur_accent()
        self.shelves = {}
        out = QVBoxLayout(self); out.setContentsMargins(0, 0, 0, 0)
        self.sa = QScrollArea(); self.sa.setWidgetResizable(True); self.sa.setFrameShape(QFrame.Shape.NoFrame)
        self.sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QWidget(); self.v = QVBoxLayout(w); self.v.setContentsMargins(0, 0, 8, 12); self.v.setSpacing(18)
        head = QHBoxLayout()
        self.hello = QLabel(""); self.hello.setObjectName("H1")
        self.date = QLabel(""); self.date.setObjectName("Muted")
        head.addWidget(self.hello); head.addStretch(); head.addWidget(self.date, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(app.mkicon("edit", self.edit, T("Upravit Domů"), "IconBox", size=18))
        self.v.addLayout(head)
        self.hero = Hero(self); self.v.addWidget(self.hero)
        self.hint = QLabel(""); self.hint.setObjectName("Muted"); self.hint.setWordWrap(True); self.v.addWidget(self.hint)
        for k in TITLES:
            s = self.shelves[k] = Shelf(self, k)
            s.hide()
            s.row.opened.connect(self.open); s.row.played.connect(self.play); s.row.menu.connect(self.menu)
        self.box = QVBoxLayout(); self.box.setSpacing(18); self.v.addLayout(self.box)
        self.order = None
        self.v.addStretch()
        self.sa.setWidget(w); out.addWidget(self.sa)
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(120); self.timer.timeout.connect(self.reload)

    def apply_theme(self, t, accent, custom):
        self.t, self.accent, self.accent2 = t, accent, accent if custom else t["accent2"]
        self.later()

    def later(self):
        """Obnoví stránku, jakmile je vidět; víc změn najednou se spojí."""
        if self.isVisible():
            self.timer.start()

    def showEvent(self, e):
        super().showEvent(e)
        self.reload()

    def reload(self):
        app, now = self.app, time.time()
        d = datetime.fromtimestamp(now)
        self.hello.setText(T(home.greeting(d.hour)))
        self.date.setText("%s %d. %s" % (DAYS[d.weekday()], d.day, MONTHS[d.month - 1]) if T("Teď") == "Teď" else d.strftime("%A %d %B"))
        favs, recent = list(app.cfg["favorites"].values()), app.cfg["recent"][:home.LIMIT]
        chans = app.home_channels()
        on = app.cfg["epg_enabled"] and app.epg.count()
        rows = dict(home.shelves(favs, recent, chans, app.not_playable, app.epg.programs,
                                 app.epg.id_for if on else lambda c: None, now))
        if app.current:
            hero, cap = app.current, T("PRÁVĚ HRAJE") if app.want_play else T("POKRAČOVAT")
        elif recent:
            hero, cap = next((c for c in recent if not app.not_playable(c["url"])), None), T("POKRAČOVAT")
        else:
            hero, cap = None, ""
        if hero is None:
            hero, cap = next((c for c in favs + chans if not app.not_playable(c["url"])), None), T("ZAČNĚTE TŘEBA TADY")
        self.hero.set(hero, cap)
        rows["rec"], rows["plan"] = self.recordings(), self.planned()
        lay = home.layout(app.cfg["home_rows"])
        if lay != self.order:
            self.order = lay
            for k, _on in lay:
                for q in (k, "tomorrow") if k == "evening" else (k,):
                    self.box.removeWidget(self.shelves[q]); self.box.addWidget(self.shelves[q])
        hidden = {k for k, on in lay if not on}
        for k, s in self.shelves.items():
            items = [] if ("evening" if k == "tomorrow" else k) in hidden else rows.get(k, [])
            if s.row.m.set(items):
                s.row.over = -1
                s.row.horizontalScrollBar().setValue(0)
            s.row.viewport().update()
            s.setVisible(bool(items))
        if not chans and not favs:
            self.hint.setText(T("Kanály se načítají…"))
        elif hero is None:
            self.hint.setText(T("Ověřuji, které kanály fungují. Postupně se tu objeví."))
        elif not app.cfg["epg_enabled"]:
            self.hint.setText(T("Televizní program je vypnutý. Zapnete ho v Nastavení, pak se tu ukáže, co právě běží a co bude večer."))
        else:
            self.hint.setText("" if on else T("Televizní program se načítá, za chvíli se tu ukáže, co právě běží a co bude večer."))
        self.hint.setVisible(bool(self.hint.text()))

    def recordings(self):
        """Hotové nahrávky ze serveru jako karty: kanál, a „pořad“ s časem nahrání."""
        out = []
        st = self.app.sync.state
        for i, v in sorted(st.all("vid").items(), key=lambda x: -x[1].get("t", 0))[:home.LIMIT]:
            t = v.get("t", 0)
            out.append(({"name": v.get("ch") or v["name"], "url": "vid:" + i, "group": "", "logo": "", "vid": i},
                        (t - max(60, v.get("dur") or 60), t, v["name"], "", "")))
        return out

    def planned(self):
        """Co se bude nahrávat tady i na serveru."""
        now, out, seen = time.time(), [], set()
        st = self.app.sync.state
        for s in self.app.cfg["schedules"]:
            a = s.get("epg_start") or datetime.fromisoformat(s["start"]).timestamp()
            out.append((self.app.channel_for(s), (a, datetime.fromisoformat(s["start"]).timestamp() + s["minutes"] * 60, s.get("title") or s["name"], "", T("nahraje se tady"))))
            seen.add(s.get("job"))
        for i, j in st.all("job").items():
            if i not in seen and j["stop"] > now and (st.get("done:" + i) or {}).get("st") not in ("ok", "err"):
                out.append((self.app.channel_for(j["ch"]), (j["start"], j["stop"], j.get("title") or "", "", T("nahraje server"))))
        return sorted((x for x in out if x[1][1] > now), key=lambda x: x[1][0])[:home.LIMIT]

    def edit(self):
        d = LayoutDialog(self.app)
        if d.exec():
            self.app.cfg["home_rows"] = d.value()
            self.app.cfg.save()
            self.reload()

    # ---- klepnutí
    def play(self, ch, _p):
        if ch.get("vid"):
            return self.app.play_vod(ch["vid"])
        self.app.play_from_page(ch)

    def guide(self, ch, p):
        self.app.show_in_guide(ch, p)

    def open(self, ch, p):
        """Co běží, se pustí. Co teprve bude, se otevře v Programu, kde jde naplánovat nahrávka."""
        if ch.get("vid"):
            return self.app.play_vod(ch["vid"])
        if p and p[0] > time.time():
            self.guide(ch, p)
        else:
            self.play(ch, p)

    def activate(self):
        w = self.focusWidget()
        if isinstance(w, Row) and w.currentIndex().isValid():
            self.open(*w.currentIndex().data(UR))

    def menu(self, ch, p, pos):
        app, m = self.app, QMenu(self)
        if ch.get("vid"):
            m.addAction(T("▶ Přehrát"), lambda: self.play(ch, p))
            m.addAction(T("Zobrazit v Nahrávkách"), lambda: app.set_page(2))
            m.exec(pos)
            return
        m.addAction(T("▶ Přehrát"), lambda: self.play(ch, p))
        m.addAction(T("Ukázat v programu"), lambda: self.guide(ch, p))
        if p and p[1] > time.time():
            m.addSeparator()
            m.addAction(T("Nahrát pořad"), lambda: self.done(app.add_epg_schedule(ch, p)))
            if app.sync.other_server()[0]:
                m.addAction(T("Nahrát na serveru"), lambda: self.done(app.sync.order(ch, p)))
            m.addAction(T("Nahrávat všechny epizody"), lambda: self.done(app.add_series_rule(ch, p)))
        m.addSeparator()
        fav = ch["url"] in app.cfg["favorites"]
        m.addAction(T("Odebrat z oblíbených") if fav else T("★ Přidat do oblíbených"), lambda: app.toggle_fav(ch))
        m.exec(pos)

    def done(self, msg):
        self.app.set_status(msg)
        self.reload()
