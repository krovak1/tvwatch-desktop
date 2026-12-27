"""Program (EPG) jako časová osa: kanály × čas, aktuální čas, detail pořadu, nahrávání."""
import bisect
import time
from datetime import datetime, timedelta

from PyQt6.QtCore import Qt, QRectF, QPointF, QSize, pyqtSignal, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QFont, QPen, QFontMetrics, QPixmap, QPolygonF
from PyQt6.QtWidgets import (QAbstractScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
                             QLineEdit, QComboBox, QToolTip, QScrollArea, QButtonGroup, QSizePolicy)

from .config import THEMES
from .widgets import paint_tile
from .i18n import T

HEAD_H = 46
ROW_H = 60
LEFT_W = 190
DAYS_CS = ["Po", "Út", "St", "Čt", "Pá", "So", "Ne"]


def day_label(ts):
    d = datetime.fromtimestamp(ts)
    today = datetime.now().date()
    if d.date() == today:
        return T("Dnes")
    if d.date() == today + timedelta(days=1):
        return T("Zítra")
    return "%s %d.%d." % (DAYS_CS[d.weekday()], d.day, d.month)


class EpgGrid(QAbstractScrollArea):
    selected = pyqtSignal(object, object)   # (channel, programme)
    activated = pyqtSignal(object, object)  # dvojklik

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.rows = []            # [(ch, progs, starts)]
        self.t0 = 0
        self.t1 = 0
        self.pxh = 260.0
        self.theme = THEMES["Tmavý"]
        self.accent = QColor(THEMES["Tmavý"]["accent"])
        self.logo_fn = lambda ch: None
        self.flag_fn = lambda ch, p: 0       # 0 nic, 1 naplánováno, 2 nahrává se
        self.match = ""                       # zvýraznění hledaného pořadu
        self.sel = None                       # (url, start)
        self.hover = None
        self.now = time.time()
        self.f_title = QFont(); self.f_title.setPointSizeF(10); self.f_title.setWeight(QFont.Weight.DemiBold)
        self.f_small = QFont(); self.f_small.setPointSizeF(8.5)
        self.f_head = QFont(); self.f_head.setPointSizeF(9); self.f_head.setWeight(QFont.Weight.DemiBold)
        self.horizontalScrollBar().valueChanged.connect(lambda *_: self.viewport().update())
        self.verticalScrollBar().valueChanged.connect(lambda *_: self.viewport().update())
        self.tick = QTimer(self); self.tick.timeout.connect(self._tick); self.tick.start(20000)

    # ---------------------------------------------------------------- data
    def set_theme(self, theme, accent):
        self.theme = theme
        self.accent = QColor(accent)
        self.viewport().update()

    def set_rows(self, rows, keep_scroll=True):
        self.rows = []
        lo, hi = None, None
        for ch, progs in rows:
            if not progs:
                continue
            self.rows.append((ch, progs, [p[0] for p in progs]))
            lo = progs[0][0] if lo is None else min(lo, progs[0][0])
            hi = progs[-1][1] if hi is None else max(hi, progs[-1][1])
        now = time.time()
        self.now = now
        base = now - 2 * 3600
        d = datetime.fromtimestamp(base).replace(minute=0, second=0, microsecond=0)
        self.t0 = d.timestamp()
        self.t1 = max(self.t0 + 24 * 3600, min(hi or now, self.t0 + 6 * 86400)) + 1800
        self._update_bars()
        self.viewport().update()

    def set_zoom(self, pxh):
        center_t = self.time_at(self.viewport().width() // 2 + LEFT_W // 2)
        self.pxh = max(120.0, min(480.0, pxh))
        self._update_bars()
        self.scroll_to_time(center_t - (self.viewport().width() - LEFT_W) / 2 / self.pxh * 3600, anim=False)

    def _update_bars(self):
        vw, vh = self.viewport().width(), self.viewport().height()
        total_w = int((self.t1 - self.t0) / 3600 * self.pxh)
        self.horizontalScrollBar().setRange(0, max(0, total_w - (vw - LEFT_W)))
        self.horizontalScrollBar().setPageStep(max(100, vw - LEFT_W))
        self.horizontalScrollBar().setSingleStep(60)
        self.verticalScrollBar().setRange(0, max(0, len(self.rows) * ROW_H - (vh - HEAD_H)))
        self.verticalScrollBar().setPageStep(max(ROW_H, vh - HEAD_H))
        self.verticalScrollBar().setSingleStep(ROW_H // 2)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_bars()

    def _tick(self):
        self.now = time.time()
        self.viewport().update()

    # ---------------------------------------------------------------- geometry
    def x_of(self, ts):
        return LEFT_W + (ts - self.t0) / 3600 * self.pxh - self.horizontalScrollBar().value()

    def time_at(self, x):
        return self.t0 + (x - LEFT_W + self.horizontalScrollBar().value()) / self.pxh * 3600

    def scroll_to_time(self, ts, anim=True):
        v = int((ts - self.t0) / 3600 * self.pxh)
        self.horizontalScrollBar().setValue(max(0, v))

    def scroll_to_now(self):
        self.scroll_to_time(time.time() - 25 * 60)

    def scroll_to_row(self, url):
        for i, (ch, _, _) in enumerate(self.rows):
            if ch["url"] == url:
                self.verticalScrollBar().setValue(max(0, i * ROW_H - 2 * ROW_H))
                return

    def hit(self, pos):
        if pos.y() < HEAD_H or pos.x() < LEFT_W:
            return None, None
        i = (pos.y() - HEAD_H + self.verticalScrollBar().value()) // ROW_H
        if not (0 <= i < len(self.rows)):
            return None, None
        ch, progs, starts = self.rows[i]
        t = self.time_at(pos.x())
        k = bisect.bisect_right(starts, t) - 1
        if k >= 0 and progs[k][0] <= t < progs[k][1]:
            return ch, progs[k]
        return ch, None

    # ---------------------------------------------------------------- events
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            ch, p = self.hit(e.position().toPoint())
            if ch is not None and p is not None:
                self.sel = (ch["url"], p[0])
                self.viewport().update()
                self.selected.emit(ch, p)
            elif ch is not None and e.position().x() < LEFT_W:
                pass
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        pos = e.position().toPoint()
        if pos.x() < LEFT_W and pos.y() > HEAD_H:
            i = (pos.y() - HEAD_H + self.verticalScrollBar().value()) // ROW_H
            if 0 <= i < len(self.rows):
                self.activated.emit(self.rows[i][0], None)
                return
        ch, p = self.hit(pos)
        if ch is not None:
            self.activated.emit(ch, p)

    def mouseMoveEvent(self, e):
        ch, p = self.hit(e.position().toPoint())
        h = (ch["url"], p[0]) if ch is not None and p is not None else None
        if h != self.hover:
            self.hover = h
            self.viewport().update()
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if h else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(e)

    def viewportEvent(self, e):
        if e.type() == e.Type.ToolTip:
            ch, p = self.hit(e.pos())
            if p:
                a = datetime.fromtimestamp(p[0]).strftime("%H:%M"); b = datetime.fromtimestamp(p[1]).strftime("%H:%M")
                desc = (p[3] or "")[:220]
                QToolTip.showText(e.globalPos(), "<b>%s</b><br>%s – %s  (%d min)%s%s" % (
                    p[2].replace("<", "&lt;"), a, b, (p[1] - p[0]) // 60,
                    ("<br><i>%s</i>" % p[4]) if p[4] else "",
                    ("<br>%s…" % desc.replace("<", "&lt;")) if desc else ""), self.viewport())
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_zoom(self.pxh * (1.15 if e.angleDelta().y() > 0 else 1 / 1.15))
        elif e.modifiers() & Qt.KeyboardModifier.ShiftModifier or abs(e.angleDelta().x()) > abs(e.angleDelta().y()):
            d = e.angleDelta().y() or e.angleDelta().x()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - d)
        else:
            super().wheelEvent(e)

    # ---------------------------------------------------------------- paint
    def paintEvent(self, ev):
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        t = self.theme
        W, H = self.viewport().width(), self.viewport().height()
        p.fillRect(0, 0, W, H, QColor(t["bg"]))
        if not self.rows:
            p.setPen(QColor(t["dim"])); p.setFont(self.f_title)
            p.drawText(QRectF(0, 0, W, H), Qt.AlignmentFlag.AlignCenter, T("Žádný program k zobrazení"))
            p.end(); return
        vy = self.verticalScrollBar().value()
        acc = self.accent
        border, card, panel = QColor(t["border"]), QColor(t["card"]), QColor(t["panel"])
        fg, dim = QColor(t["fg"]), QColor(t["dim"])
        t_left, t_right = self.time_at(LEFT_W), self.time_at(W)

        first = max(0, vy // ROW_H)
        last = min(len(self.rows), (vy + H - HEAD_H) // ROW_H + 1)

        # svislé čáry po půlhodinách
        tick = int(t_left // 1800) * 1800
        tick = tick if tick >= self.t0 else self.t0
        tt = tick
        p.setClipRect(QRectF(LEFT_W, HEAD_H, W - LEFT_W, H - HEAD_H))
        while tt <= t_right:
            x = self.x_of(tt)
            full_hour = int(tt) % 3600 == 0
            pen = QPen(QColor(border.red(), border.green(), border.blue(), 150 if full_hour else 70), 1)
            p.setPen(pen)
            p.drawLine(QPointF(x, HEAD_H), QPointF(x, H))
            tt += 1800

        fm_t = QFontMetrics(self.f_title)
        fm_s = QFontMetrics(self.f_small)
        q = self.match.lower()
        for i in range(first, last):
            ch, progs, starts = self.rows[i]
            y = HEAD_H + i * ROW_H - vy
            k0 = max(0, bisect.bisect_right(starts, t_left) - 1)
            for k in range(k0, len(progs)):
                pr = progs[k]
                if pr[0] > t_right:
                    break
                if pr[1] < t_left:
                    continue
                x0 = max(self.x_of(pr[0]), LEFT_W)
                x1 = self.x_of(pr[1])
                r = QRectF(x0 + 2, y + 4, x1 - x0 - 4, ROW_H - 8)
                if r.width() < 6:
                    continue
                live = pr[0] <= self.now < pr[1]
                past = pr[1] <= self.now
                is_sel = self.sel == (ch["url"], pr[0])
                is_hov = self.hover == (ch["url"], pr[0])
                hit = bool(q) and q in pr[2].lower()
                path = QPainterPath(); path.addRoundedRect(r, 10, 10)
                if is_sel:
                    fill = QColor(acc)
                elif live:
                    fill = QColor(acc.red(), acc.green(), acc.blue(), 70)
                elif hit:
                    fill = QColor(245, 179, 1, 90)
                else:
                    fill = QColor(t["hover"] if is_hov else t["card"])
                p.fillPath(path, fill)
                if live and not is_sel:
                    # průběh pořadu
                    frac = (self.now - pr[0]) / max(1, pr[1] - pr[0])
                    pw = QPainterPath(); pw.addRoundedRect(QRectF(r.left(), r.bottom() - 4, r.width() * frac, 4), 2, 2)
                    p.fillPath(pw, acc)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(acc if (is_sel or live) else border, 1))
                p.drawPath(path)
                flag = self.flag_fn(ch, pr)
                if flag:
                    p.setBrush(QColor("#ef4444")); p.setPen(Qt.PenStyle.NoPen)
                    p.drawEllipse(QPointF(r.right() - 11, r.top() + 11), 4.5, 4.5)
                if r.width() > 46:
                    tw = r.width() - 20 - (14 if flag else 0)
                    txt_col = QColor("#ffffff") if is_sel else (dim if past else fg)
                    p.setFont(self.f_title); p.setPen(txt_col)
                    p.drawText(QRectF(r.left() + 10, r.top() + 5, tw, 20), Qt.AlignmentFlag.AlignVCenter,
                               fm_t.elidedText(pr[2], Qt.TextElideMode.ElideRight, int(tw)))
                    p.setFont(self.f_small)
                    p.setPen(QColor(255, 255, 255, 200) if is_sel else dim)
                    sub = "%s–%s" % (datetime.fromtimestamp(pr[0]).strftime("%H:%M"), datetime.fromtimestamp(pr[1]).strftime("%H:%M"))
                    if pr[4] and r.width() > 200:
                        sub += "  ·  " + pr[4]
                    p.drawText(QRectF(r.left() + 10, r.top() + 26, tw, 18), Qt.AlignmentFlag.AlignVCenter,
                               fm_s.elidedText(sub, Qt.TextElideMode.ElideRight, int(tw)))
        p.setClipping(False)

        # čára „teď"
        nx = self.x_of(self.now)
        if LEFT_W <= nx <= W:
            p.setPen(QPen(QColor("#ef4444"), 2))
            p.drawLine(QPointF(nx, HEAD_H - 6), QPointF(nx, H))

        # záhlaví s časovou osou
        p.fillRect(QRectF(LEFT_W, 0, W - LEFT_W, HEAD_H), panel)
        p.setPen(QPen(border, 1)); p.drawLine(QPointF(LEFT_W, HEAD_H), QPointF(W, HEAD_H))
        p.setClipRect(QRectF(LEFT_W, 0, W - LEFT_W, HEAD_H))
        tt = tick
        while tt <= t_right:
            x = self.x_of(tt)
            if (int(tt) % 3600 == 0 or self.pxh > 200) and x + 6 >= LEFT_W:
                p.setPen(dim); p.setFont(self.f_head)
                dt = datetime.fromtimestamp(tt)
                p.drawText(QRectF(x + 6, HEAD_H - 24, 60, 20), Qt.AlignmentFlag.AlignVCenter, dt.strftime("%H:%M"))
            p.setPen(QPen(border, 1)); p.drawLine(QPointF(x, HEAD_H - 10), QPointF(x, HEAD_H))
            tt += 1800
        # dny
        d = datetime.fromtimestamp(t_left).replace(hour=0, minute=0, second=0, microsecond=0)
        p.setFont(self.f_head)
        while d.timestamp() <= t_right:
            x = max(self.x_of(d.timestamp()), LEFT_W)
            x_end = self.x_of((d + timedelta(days=1)).timestamp())
            lab = day_label(d.timestamp())
            w = QFontMetrics(self.f_head).horizontalAdvance(lab)
            lx = min(max(x + 8, LEFT_W + 8), x_end - w - 10)
            p.setPen(fg)
            p.drawText(QRectF(lx, 4, w + 6, 18), Qt.AlignmentFlag.AlignVCenter, lab)
            if self.x_of(d.timestamp()) > LEFT_W:
                p.setPen(QPen(acc, 2)); p.drawLine(QPointF(self.x_of(d.timestamp()), 2), QPointF(self.x_of(d.timestamp()), HEAD_H))
            d += timedelta(days=1)
        p.setClipping(False)
        if LEFT_W <= nx <= W:
            p.setBrush(QColor("#ef4444")); p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([QPointF(nx - 5, HEAD_H - 7), QPointF(nx + 5, HEAD_H - 7), QPointF(nx, HEAD_H - 1)]))

        # levý sloupec s kanály
        p.setClipRect(QRectF(0, HEAD_H, LEFT_W, H - HEAD_H))
        p.fillRect(QRectF(0, HEAD_H, LEFT_W, H - HEAD_H), panel)
        for i in range(first, last):
            ch, progs, _ = self.rows[i]
            y = HEAD_H + i * ROW_H - vy
            tile = QRectF(12, y + 10, 40, 40)
            tp = QPainterPath(); tp.addRoundedRect(tile, 10, 10)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.fillPath(tp, card); p.setPen(QPen(border, 1)); p.drawPath(tp)
            pm = self.logo_fn(ch)
            if pm is not None and not pm.isNull():
                s = pm.scaled(30, 30, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                p.drawPixmap(QPointF(tile.center().x() - s.width() / 2, tile.center().y() - s.height() / 2), s)
            else:
                paint_tile(p, tile, ch["name"], None, t, 10)
            p.setFont(self.f_title); p.setPen(fg)
            p.drawText(QRectF(61, y + 6, LEFT_W - 70, 48), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
                       ch["name"])
        p.setClipping(False)
        p.setPen(QPen(border, 1)); p.drawLine(QPointF(LEFT_W, HEAD_H), QPointF(LEFT_W, H))
        p.fillRect(QRectF(0, 0, LEFT_W, HEAD_H), panel)
        p.setPen(dim); p.setFont(self.f_head)
        p.drawText(QRectF(14, 0, LEFT_W - 14, HEAD_H), Qt.AlignmentFlag.AlignVCenter, T("Kanály"))
        p.end()


class EpgPage(QWidget):
    """Celá stránka Program: nástroje nahoře, časová osa, detail pořadu."""
    play_requested = pyqtSignal(object)

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cur = None
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(12)

        t = QLabel(T("Program")); t.setObjectName("H1"); v.addWidget(t)
        bar = QHBoxLayout(); bar.setSpacing(8)
        seg = QWidget()
        sl = QHBoxLayout(seg); sl.setContentsMargins(0, 0, 0, 0); sl.setSpacing(6)
        self.grp = QButtonGroup(self)
        self.mode = "fav"
        self.tabs = {}
        for key, text in (("fav", T("Oblíbené")), ("all", T("Všechny s programem"))):
            b = QPushButton(text); b.setObjectName("Tab"); b.setCheckable(True); b.setChecked(key == self.mode)
            b.setCursor(Qt.CursorShape.PointingHandCursor); b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _, k=key: self.set_mode(k))
            self.grp.addButton(b); sl.addWidget(b); self.tabs[key] = b
        bar.addWidget(seg)
        self.group_cb = QComboBox(); self.group_cb.setMinimumWidth(170)
        self.group_cb.currentIndexChanged.connect(self.reload)
        bar.addWidget(self.group_cb)
        self.search = QLineEdit(); self.search.setObjectName("Search"); self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(T("Hledat pořad…"))
        self.search.textChanged.connect(self.on_search)
        bar.addWidget(self.search, 1)
        self.btn_now = self.mk(T("Teď"), lambda: self.grid.scroll_to_now())
        self.day_cb = QComboBox(); self.day_cb.setPlaceholderText(T("Přejít na den")); self.day_cb.setMinimumWidth(130)
        self.day_cb.currentIndexChanged.connect(self.on_day)
        bar.addWidget(self.btn_now); bar.addWidget(self.day_cb)
        self.zin = self.mk("+", lambda: self.grid.set_zoom(self.grid.pxh * 1.25), "Ctrl + kolečko", "IconBox")
        self.zout = self.mk("–", lambda: self.grid.set_zoom(self.grid.pxh / 1.25), "", "IconBox")
        bar.addWidget(self.zout); bar.addWidget(self.zin)
        self.btn_refresh = self.mk(T("Aktualizovat program"), lambda: self.app.refresh_epg(True))
        bar.addWidget(self.btn_refresh)
        v.addLayout(bar)

        self.grid = EpgGrid()
        self.grid.logo_fn = self.logo_for
        self.grid.flag_fn = self.flag_for
        self.grid.selected.connect(self.on_selected)
        self.grid.activated.connect(self.on_activated)
        v.addWidget(self.grid, 1)

        self.detail = QFrame(); self.detail.setObjectName("Card")
        dl = QHBoxLayout(self.detail); dl.setContentsMargins(18, 14, 18, 14); dl.setSpacing(18)
        left = QVBoxLayout(); left.setSpacing(2)
        self.d_title = QLabel(T("Vyberte pořad")); self.d_title.setObjectName("H2"); self.d_title.setWordWrap(True)
        self.d_meta = QLabel(""); self.d_meta.setObjectName("Sub")
        self.d_desc = QLabel(""); self.d_desc.setWordWrap(True); self.d_desc.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.d_desc.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setStyleSheet("background: transparent;"); sa.setWidget(self.d_desc); sa.setMaximumHeight(70)
        left.addWidget(self.d_title); left.addWidget(self.d_meta); left.addWidget(sa)
        dl.addLayout(left, 1)
        right = QVBoxLayout(); right.setSpacing(8)
        self.b_watch = self.mk(T("Sledovat"), self.watch, "", "Primary")
        self.b_rec = self.mk(T("Nahrát pořad"), self.rec_one)
        self.b_srv = self.mk(T("Nahrát na serveru"), self.rec_server)
        self.b_series = self.mk(T("Nahrávat všechny epizody"), self.rec_series)
        for b in (self.b_watch, self.b_rec, self.b_srv, self.b_series):
            right.addWidget(b)
        dl.addLayout(right)
        v.addWidget(self.detail)
        self.msg = QLabel(""); self.msg.setObjectName("Hint")
        v.addWidget(self.msg)
        self.b_srv.hide()
        self.set_detail(None, None)

    def mk(self, text, slot, tip="", name=""):
        b = QPushButton(text); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if tip: b.setToolTip(tip)
        if name: b.setObjectName(name)
        b.clicked.connect(slot)
        return b

    # ------------------------------------------------------------ data
    def apply_theme(self, theme, accent):
        self.grid.set_theme(theme, accent)

    def logo_for(self, ch):
        return self.app.logo_pixmap(ch)

    def flag_for(self, ch, p):
        return self.app.prog_flag(ch, p)

    def show_program(self, ch, p=None):
        """Přijde se z Domů: najde kanál, označí pořad a posune osu na jeho začátek."""
        self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
        self.group_cb.blockSignals(True); self.group_cb.setCurrentIndex(0); self.group_cb.blockSignals(False)
        mode = "fav" if ch["url"] in self.app.cfg["favorites"] else "all"
        self.tabs[mode].setChecked(True)
        self.set_mode(mode)
        p = p or self.app.now_next(ch)[0]
        self.grid.sel = (ch["url"], p[0]) if p else None
        self.set_detail(ch, p)
        self.grid.scroll_to_row(ch["url"])
        if p and p[0] > time.time():
            self.grid.scroll_to_time(p[0] - 40 * 60)

    def set_mode(self, m):
        self.mode = m
        self.reload()

    def candidates(self):
        a = self.app
        pool = list(a.cfg["favorites"].values()) if self.mode == "fav" else a.channels
        res = []
        g = self.group_cb.currentData()
        for ch in pool:
            if g and (ch.get("ugroup") or ch.get("group")) != g:
                continue
            progs = a.epg.programs(ch)
            if progs:
                res.append((ch, progs))
        return res

    def refresh_groups(self):
        a = self.app
        pool = list(a.cfg["favorites"].values()) if self.mode == "fav" else a.channels
        groups = sorted({(c.get("ugroup") or c.get("group") or "") for c in pool if a.epg.programs(c)} - {""})
        prev = self.group_cb.currentData()
        self.group_cb.blockSignals(True)
        self.group_cb.clear(); self.group_cb.addItem(T("Všechny skupiny"), None)
        for g in groups:
            self.group_cb.addItem(g, g)
        self.group_cb.setCurrentIndex(max(self.group_cb.findData(prev), 0))
        self.group_cb.blockSignals(False)

    def reload(self, *_):
        self.refresh_groups() if self.sender() is not self.group_cb else None
        rows = self.candidates()
        q = self.search.text().strip().lower()
        if q:
            rows = [(c, [p for p in pr]) for c, pr in rows if any(q in p[2].lower() for p in pr if p[1] > time.time())]
        # aktuálně sledovaný kanál první
        cur = self.app.current["url"] if self.app.current else None
        rows.sort(key=lambda r: (r[0]["url"] != cur,))
        self.grid.match = q
        self.grid.set_rows(rows)
        self.fill_days()
        if not rows:
            self.msg.setText(T("EPG zatím není načtené nebo nemá data pro vaše kanály. Zkuste „Aktualizovat“ nebo přidat vlastní zdroj v Nastavení → EPG.")
                             if not self.app.epg.count() else
                             T("Žádný z %s kanálů nemá program. Přepněte na „Všechny s programem“.") % (T("oblíbených") if self.mode == "fav" else ""))
        else:
            self.msg.setText(T("%d kanálů • dvojklik = sledovat • Shift/Ctrl + kolečko = posun / přiblížení") % len(rows))
        self.grid.scroll_to_now()

    def fill_days(self):
        self.day_cb.blockSignals(True)
        self.day_cb.clear()
        d = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        for i in range(5):
            dd = d + timedelta(days=i)
            self.day_cb.addItem(day_label(dd.timestamp()), dd.timestamp())
        self.day_cb.setCurrentIndex(-1)
        self.day_cb.blockSignals(False)

    def on_day(self, i):
        if i >= 0:
            ts = self.day_cb.itemData(i)
            self.grid.scroll_to_time(ts + 18 * 3600 if i > 0 else time.time() - 25 * 60)

    def on_search(self, *_):
        QTimer.singleShot(0, self.reload)

    def showEvent(self, e):
        super().showEvent(e)
        self.reload()

    # ------------------------------------------------------------ detail
    def on_selected(self, ch, p):
        self.set_detail(ch, p)

    def on_activated(self, ch, p):
        self.play_requested.emit(ch)

    def set_detail(self, ch, p):
        self.cur = (ch, p) if ch else None
        has = ch is not None and p is not None
        self.b_watch.setEnabled(ch is not None); self.b_rec.setEnabled(has); self.b_srv.setEnabled(has); self.b_series.setEnabled(has)
        if not has:
            self.d_title.setText(T("Vyberte pořad")); self.d_meta.setText(T("Klikněte na pořad v časové ose."))
            self.d_desc.setText("")
            return
        a, b = datetime.fromtimestamp(p[0]), datetime.fromtimestamp(p[1])
        now = time.time()
        state = T("právě běží") if p[0] <= now < p[1] else (T("skončil") if p[1] <= now else "")
        self.d_title.setText(p[2])
        self.d_meta.setText("%s  •  %s %s–%s  (%d min)%s%s" % (
            ch["name"], day_label(p[0]), a.strftime("%H:%M"), b.strftime("%H:%M"), (p[1] - p[0]) // 60,
            ("  •  " + p[4]) if p[4] else "", ("  •  " + state) if state else ""))
        self.d_desc.setText(p[3] or T("Bez popisu."))
        self.b_srv.setEnabled(p[1] > now); self.b_rec.setEnabled(p[1] > now); self.b_series.setEnabled(p[1] > now)

    def watch(self):
        if self.cur:
            self.play_requested.emit(self.cur[0])

    def rec_one(self):
        if self.cur and self.cur[1]:
            self.msg.setText(self.app.add_epg_schedule(self.cur[0], self.cur[1]))
            self.grid.viewport().update()

    def on_sync(self):
        sid, s = self.app.sync.other_server()
        self.b_srv.setVisible(bool(sid))
        if sid:
            self.b_srv.setToolTip(T("Pořad nahraje počítač „%s“") % s["name"])

    def rec_server(self):
        if self.cur and self.cur[1]:
            self.msg.setText(self.app.sync.order(self.cur[0], self.cur[1]))
            self.grid.viewport().update()

    def rec_series(self):
        if self.cur and self.cur[1]:
            self.msg.setText(self.app.add_series_rule(self.cur[0], self.cur[1]))
            self.grid.viewport().update()
