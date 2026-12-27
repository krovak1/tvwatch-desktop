"""Správce zdrojů (playlistů) a dialog podrobného filtrování kanálů."""
import os
import time
import urllib.request
from collections import Counter
from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit, QPushButton,
                             QTreeWidget, QTreeWidgetItem, QMessageBox, QFileDialog, QDialogButtonBox,
                             QTabWidget, QListWidget, QListWidgetItem, QComboBox, QCheckBox, QWidget, QApplication)

from . import sources as S
from .config import UA, HOME
from .i18n import T
from .m3u import parse_m3u


class SourceEditDialog(QDialog):
    def __init__(self, name="", url="", cc="", epg="", parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Zdroj kanálů"))
        self.setMinimumWidth(560)
        f = QFormLayout(self); f.setSpacing(12); f.setContentsMargins(20, 18, 20, 16)
        self.name = QLineEdit(name); self.url = QLineEdit(url)
        self.url.setPlaceholderText("https://…/seznam.m3u8   nebo   C:\\cesta\\seznam.m3u")
        b = QPushButton("…"); b.clicked.connect(self.browse)
        row = QHBoxLayout(); row.addWidget(self.url, 1); row.addWidget(b)
        self.cc = QLineEdit(cc); self.cc.setMaxLength(2); self.cc.setPlaceholderText("cz")
        self.epg = QLineEdit(epg); self.epg.setPlaceholderText(T("volitelné – URL XMLTV (více odděl čárkou)"))
        f.addRow(T("Název"), self.name)
        f.addRow(T("URL nebo soubor"), row)
        f.addRow(T("Země (kód)"), self.cc)
        f.addRow(T("Vlastní EPG"), self.epg)
        self.result = QLabel(""); self.result.setObjectName("Hint"); self.result.setWordWrap(True)
        f.addRow(self.result)
        bt = QPushButton(T("Otestovat zdroj")); bt.clicked.connect(self.test)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.check); bb.rejected.connect(self.reject)
        r = QHBoxLayout(); r.addWidget(bt); r.addStretch(); r.addWidget(bb)
        f.addRow(r)

    def browse(self):
        p, _ = QFileDialog.getOpenFileName(self, "M3U", HOME, "Playlisty (*.m3u *.m3u8);;*")
        if p:
            self.url.setText(p)
            if not self.name.text().strip():
                self.name.setText(os.path.splitext(os.path.basename(p))[0])

    def test(self):
        src = S.raw_url(self.url.text())
        if not src:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            if os.path.exists(src):
                data = open(src, encoding="utf-8", errors="ignore").read()
            else:
                req = urllib.request.Request(src, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read().decode("utf-8", "ignore")
            chans, epg = parse_m3u(data)
            self.result.setText(T("✔ Nalezeno %d kanálů, %d odkazů na EPG.") % (len(chans), len(epg)) if chans
                                else T("⚠ Soubor se načetl, ale neobsahuje žádné kanály."))
        except Exception as e:
            self.result.setText(T("✖ Nepodařilo se načíst: %s") % e)
        finally:
            QApplication.restoreOverrideCursor()

    def check(self):
        if not self.url.text().strip():
            QMessageBox.warning(self, T("Zdroj kanálů"), T("Zadejte URL nebo soubor."))
            return
        if not self.name.text().strip():
            self.name.setText(os.path.splitext(os.path.basename(self.url.text().strip().split("?")[0]))[0] or "Zdroj")
        self.accept()

    def values(self):
        return dict(name=self.name.text().strip(), url=S.raw_url(self.url.text()),
                    cc=self.cc.text().strip().upper(), epg=self.epg.text().strip())


class SourcesDialog(QDialog):
    """Seznam všech zdrojů: zapnout/vypnout, přidat vlastní, upravit, odebrat, aktualizovat."""

    def __init__(self, hub, cfg, parent=None):
        super().__init__(parent)
        self.hub, self.cfg = hub, cfg
        self.setWindowTitle(T("Zdroje kanálů"))
        self.resize(900, 640)
        self.custom = [dict(c) for c in cfg["sources_custom"]]
        self.enabled = {s["id"]: s["enabled"] for s in S.all_sources(cfg)}
        self.refresh_ids = set()
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        t = QLabel(T("Zdroje kanálů")); t.setObjectName("Title"); v.addWidget(t)
        sub = QLabel(T("Zaškrtnuté zdroje se načtou a sloučí do jednoho seznamu. Při každém spuštění se aktualizují."))
        sub.setObjectName("Sub"); sub.setWordWrap(True); v.addWidget(sub)
        row = QHBoxLayout()
        self.search = QLineEdit(); self.search.setObjectName("Search"); self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(T("Hledat zdroj…")); self.search.textChanged.connect(self.fill)
        row.addWidget(self.search, 1)
        v.addLayout(row)
        mid = QHBoxLayout(); mid.setSpacing(12)
        self.tree = QTreeWidget(); self.tree.setObjectName("Panel")
        self.tree.setHeaderLabels([T("Zdroj"), T("Kanálů"), T("Aktualizováno"), T("Stav")])
        self.tree.setColumnWidth(0, 330); self.tree.setColumnWidth(1, 70); self.tree.setColumnWidth(2, 130)
        self.tree.setRootIsDecorated(True); self.tree.setUniformRowHeights(True)
        self.tree.itemChanged.connect(self.on_changed)
        self.tree.currentItemChanged.connect(self.on_select)
        self.tree.itemDoubleClicked.connect(lambda *_: self.edit())
        mid.addWidget(self.tree, 1)
        side = QVBoxLayout(); side.setSpacing(8)
        for text, fn, name in ((T("＋ Přidat URL…"), self.add_url, "Primary"), (T("＋ Přidat soubor…"), self.add_file, ""),
                               (T("Upravit…"), self.edit, ""), (T("Odebrat"), self.remove, ""),
                               (T("Aktualizovat vybraný"), self.refresh_sel, ""), (T("Aktualizovat vše"), self.refresh_all, ""),
                               (T("Obnovit doporučené"), self.reset, "")):
            b = QPushButton(text); b.clicked.connect(fn)
            if name:
                b.setObjectName(name)
            side.addWidget(b)
        side.addStretch()
        mid.addLayout(side)
        v.addLayout(mid, 1)
        self.note = QLabel(""); self.note.setObjectName("Hint"); self.note.setWordWrap(True); self.note.setMinimumHeight(34)
        v.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText(T("Uložit"))
        bb.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(T("Zrušit"))
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.fill()

    # ------------------------------------------------------------ obsah
    def all(self):
        res = []
        for s in S.catalog():
            s = dict(s); s["builtin"] = True; s["enabled"] = self.enabled.get(s["id"], False); res.append(s)
        for c in self.custom:
            s = dict(c); s.update(builtin=False, cat=S.CAT_CUSTOM); s["enabled"] = self.enabled.get(s["id"], True); res.append(s)
        return res

    def fill(self, *_):
        q = self.search.text().strip().lower()
        cur = self.current_id()
        self.tree.blockSignals(True)
        self.tree.clear()
        cats = {}
        for s in self.all():
            if s["cat"] == S.CAT_COUNTRY:
                continue          # země se vybírají tlačítkem „Země“
            if q and q not in s["name"].lower() and q not in (s.get("url") or "").lower():
                continue
            top = cats.get(s["cat"])
            if top is None:
                top = QTreeWidgetItem([s["cat"], "", "", ""])
                f = top.font(0); f.setBold(True); top.setFont(0, f)
                top.setFlags(Qt.ItemFlag.ItemIsEnabled)
                cats[s["cat"]] = top
            st = self.hub.status(s["id"])
            when = datetime.fromtimestamp(st["ts"]).strftime("%d.%m. %H:%M") if st["ts"] else "—"
            state = T("chyba: %s") % st["err"][:40] if st["err"] else (T("OK") if st["n"] else ("" if not s["enabled"] else T("čeká")))
            it = QTreeWidgetItem([s["name"], str(st["n"]) if st["n"] else "", when if s["enabled"] else "", state])
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Checked if s["enabled"] else Qt.CheckState.Unchecked)
            it.setData(0, Qt.ItemDataRole.UserRole, s["id"])
            it.setToolTip(0, s.get("note") or s.get("url") or "")
            top.addChild(it)
        for cat in S.CATEGORY_ORDER:
            if cat in cats:
                self.tree.addTopLevelItem(cats[cat])
                cats[cat].setExpanded(cat in (S.CAT_RECOMMENDED, S.CAT_CUSTOM) or bool(q) or any(
                    self.enabled.get(cats[cat].child(i).data(0, Qt.ItemDataRole.UserRole)) for i in range(cats[cat].childCount())))
        self.tree.blockSignals(False)
        if cur:
            self.select(cur)

    def current_id(self):
        it = self.tree.currentItem()
        return it.data(0, Qt.ItemDataRole.UserRole) if it else None

    def select(self, sid):
        for i in range(self.tree.topLevelItemCount()):
            t = self.tree.topLevelItem(i)
            for j in range(t.childCount()):
                if t.child(j).data(0, Qt.ItemDataRole.UserRole) == sid:
                    self.tree.setCurrentItem(t.child(j))
                    return

    def on_changed(self, it, col):
        sid = it.data(0, Qt.ItemDataRole.UserRole)
        if sid:
            on = it.checkState(0) == Qt.CheckState.Checked
            self.enabled[sid] = on
            if on and not self.hub.status(sid)["n"]:
                self.refresh_ids.add(sid)

    def on_select(self, *_):
        sid = self.current_id()
        s = next((x for x in self.all() if x["id"] == sid), None)
        self.note.setText(((s.get("note") or "") + ("   " if s.get("note") else "") + (s.get("url") or "")) if s else "")

    # ------------------------------------------------------------ akce
    def add_url(self):
        d = SourceEditDialog(parent=self)
        if d.exec():
            self._add(d.values())

    def add_file(self):
        p, _ = QFileDialog.getOpenFileName(self, "M3U", HOME, "Playlisty (*.m3u *.m3u8);;*")
        if p:
            self._add(dict(name=os.path.splitext(os.path.basename(p))[0], url=p, cc="", epg=""))

    def _add(self, v):
        cid = S.custom_id(v["name"], v["url"])
        if any(c["id"] == cid for c in self.custom):
            QMessageBox.information(self, T("Zdroj kanálů"), T("Tento zdroj už existuje."))
            return
        self.custom.append(dict(id=cid, **v))
        self.enabled[cid] = True
        self.refresh_ids.add(cid)
        self.fill(); self.select(cid)

    def edit(self):
        sid = self.current_id()
        c = next((x for x in self.custom if x["id"] == sid), None)
        if not c:
            if sid:
                QMessageBox.information(self, T("Zdroj kanálů"), T("Vestavěný zdroj nelze upravit, jen vypnout."))
            return
        d = SourceEditDialog(c["name"], c["url"], c.get("cc", ""), c.get("epg", ""), self)
        if d.exec():
            c.update(d.values())
            self.refresh_ids.add(sid)
            self.fill(); self.select(sid)

    def remove(self):
        sid = self.current_id()
        c = next((x for x in self.custom if x["id"] == sid), None)
        if not c:
            if sid:
                QMessageBox.information(self, T("Zdroj kanálů"), T("Vestavěný zdroj nelze odebrat. Stačí ho odškrtnout."))
            return
        if QMessageBox.question(self, T("Odebrat"), T("Odebrat zdroj „%s“?") % c["name"]) == QMessageBox.StandardButton.Yes:
            self.custom = [x for x in self.custom if x["id"] != sid]
            self.enabled.pop(sid, None)
            self.fill()

    def refresh_sel(self):
        sid = self.current_id()
        if sid:
            self.enabled[sid] = True
            self.refresh_ids.add(sid)
            self.accept()

    def refresh_all(self):
        self.refresh_ids = {s["id"] for s in self.all() if self.enabled.get(s["id"])}
        self.accept()

    def reset(self):
        for s in S.catalog():
            self.enabled[s["id"]] = s.get("default", False)
        self.fill()

    def accept(self):
        self.cfg["sources_custom"] = self.custom
        self.cfg["sources_enabled"] = dict(self.enabled)
        self.cfg.save()
        super().accept()


def sort_options(advanced=False):
    items = (
        ("list", T("Pořadí v seznamu")), ("name", T("Název A–Z")), ("name_desc", T("Název Z–A")),
        ("group", T("Skupina, pak název")), ("country", T("Země, pak název")), ("source", T("Zdroj, pak název")),
        ("status", T("Funkční nejdřív")), ("quality", T("Kvalita (nejvyšší nahoře)")),
    )
    return tuple(x for x in items if advanced or x[0] != "source")


class FilterDialog(QDialog):
    """Podrobné filtrování: zdroj, země, skupina, jazyk, kvalita, stav, EPG, logo, řazení."""

    def __init__(self, app, parent=None):
        super().__init__(parent or app)
        self.app = app
        self.setWindowTitle(T("Filtry kanálů"))
        self.resize(760, 620)
        f = app.cfg["filter"] or {}
        chans = app.channels
        v = QVBoxLayout(self); v.setContentsMargins(18, 16, 18, 14); v.setSpacing(10)
        t = QLabel(T("Filtry kanálů")); t.setObjectName("Title"); v.addWidget(t)
        self.tabs = QTabWidget(); v.addWidget(self.tabs, 1)
        names = {s["id"]: s["name"] for s in app.hub.sources()}
        self.lists = {}
        self.adv = bool(app.cfg["advanced_filters"])
        self.keep_srcs = f.get("srcs", [])
        if self.adv:
            self._tab("srcs", T("Zdroj"), Counter(x for c in chans for x in c.get("srcs", [])), f.get("srcs", []), lambda k: names.get(k, k))
        self._tab("countries", T("Země"), Counter((c.get("country") or "") for c in chans), f.get("countries", []),
                  lambda k: ("%s (%s)" % (S.country_name(k), k)) if k else T("neuvedeno"))
        self._tab("groups", T("Skupina"), Counter(c.get("group") or "Ostatní" for c in chans), f.get("groups", []), lambda k: k)
        self._tab("langs", T("Jazyk"), Counter((c.get("lang") or "") for c in chans), f.get("langs", []),
                  lambda k: k or T("neuvedeno"))
        self._tab("quality", T("Kvalita"), Counter((c.get("quality") or "") for c in chans), f.get("quality", []),
                  lambda k: k or T("neuvedeno"))
        form = QFormLayout(); form.setSpacing(10)
        self.status = QComboBox()
        for k, tx in (("all", T("Všechny")), ("ok", T("Jen ověřené funkční")), ("notdead", T("Funkční a neověřené")),
                      ("dead", T("Jen nefunkční")), ("unknown", T("Jen neověřené"))):
            self.status.addItem(tx, k)
        self.status.setCurrentIndex(max(self.status.findData(f.get("status", "all")), 0))
        self.sort = QComboBox()
        for k, tx in sort_options(self.adv or f.get("sort") == "source"):
            self.sort.addItem(tx, k)
        self.sort.setCurrentIndex(max(self.sort.findData(f.get("sort", "list")), 0))
        self.epg = QCheckBox(T("Jen kanály s programem (EPG)")); self.epg.setChecked(f.get("epg", False))
        self.logo = QCheckBox(T("Jen kanály s logem")); self.logo.setChecked(f.get("logo", False))
        self.notxt = QCheckBox(T("Skrýt VOD / archivní skupiny (název obsahuje „VOD“)")); self.notxt.setChecked(f.get("novod", False))
        form.addRow(T("Stav kanálu"), self.status)
        form.addRow(T("Řazení"), self.sort)
        form.addRow("", self.epg); form.addRow("", self.logo); form.addRow("", self.notxt)
        v.addLayout(form)
        row = QHBoxLayout()
        b = QPushButton(T("Zrušit všechny filtry")); b.clicked.connect(self.reset)
        row.addWidget(b); row.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText(T("Použít"))
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        row.addWidget(bb)
        v.addLayout(row)

    def _tab(self, key, title, counter, selected, label):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(8, 10, 8, 8)
        s = QLineEdit(); s.setObjectName("Search"); s.setPlaceholderText(T("Hledat…")); s.setClearButtonEnabled(True)
        lst = QListWidget(); lst.setObjectName("Panel")
        for k, n in sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0]))):
            it = QListWidgetItem("%s   (%d)" % (label(k), n))
            it.setData(Qt.ItemDataRole.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if k in selected else Qt.CheckState.Unchecked)
            lst.addItem(it)
        s.textChanged.connect(lambda txt, L=lst: [L.item(i).setHidden(txt.lower() not in L.item(i).text().lower())
                                                    for i in range(L.count())])
        hint = QLabel(T("Nic nezaškrtnuto = bez omezení."))
        hint.setObjectName("Hint")
        l.addWidget(s); l.addWidget(lst, 1); l.addWidget(hint)
        self.tabs.addTab(w, title)
        self.lists[key] = lst

    def reset(self):
        for lst in self.lists.values():
            for i in range(lst.count()):
                lst.item(i).setCheckState(Qt.CheckState.Unchecked)
        self.status.setCurrentIndex(0); self.sort.setCurrentIndex(0)
        self.epg.setChecked(False); self.logo.setChecked(False); self.notxt.setChecked(False)

    def values(self):
        r = {}
        for key, lst in self.lists.items():
            r[key] = [lst.item(i).data(Qt.ItemDataRole.UserRole) for i in range(lst.count())
                      if lst.item(i).checkState() == Qt.CheckState.Checked]
        if not self.adv:
            r["srcs"] = []      # filtr podle zdroje je skrytý v nastavení
        r.update(status=self.status.currentData(), sort=self.sort.currentData(), epg=self.epg.isChecked(),
                 logo=self.logo.isChecked(), novod=self.notxt.isChecked())
        return r


class CountryDialog(QDialog):
    """Jednoduchý výběr zemí: zaškrtněte, jaké země chcete vidět. Zdroje se zapnou samy."""

    def __init__(self, selected, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Země"))
        self.resize(420, 560)
        v = QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 16); v.setSpacing(10)
        t = QLabel(T("Které země chcete sledovat?")); t.setObjectName("Title"); v.addWidget(t)
        sub = QLabel(T("Zaškrtněte země – kanály se načtou a zobrazí samy. Ostatní země najdete na záložce Seznamy."))
        sub.setObjectName("Sub"); sub.setWordWrap(True); v.addWidget(sub)
        self.search = QLineEdit(); self.search.setObjectName("Search"); self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(T("Hledat zemi…")); self.search.textChanged.connect(self.fill)
        v.addWidget(self.search)
        self.lw = QListWidget(); v.addWidget(self.lw, 1)
        self.sel = {S.norm_cc(c) for c in selected}
        self.lw.itemChanged.connect(self.on_item)
        row = QHBoxLayout()
        b1 = QPushButton(T("Jen CZ + SK")); b1.clicked.connect(lambda: self.preset({"CZ", "SK"}))
        b2 = QPushButton(T("Zrušit výběr")); b2.clicked.connect(lambda: self.preset(set()))
        row.addWidget(b1); row.addWidget(b2); row.addStretch()
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.fill()

    def on_item(self, it):
        cc = it.data(Qt.ItemDataRole.UserRole)
        if it.checkState() == Qt.CheckState.Checked:
            self.sel.add(cc)
        else:
            self.sel.discard(cc)

    def preset(self, codes):
        self.sel = set(codes)
        self.fill()

    def fill(self, *_):
        q = self.search.text().strip().lower()
        self.lw.blockSignals(True)
        self.lw.clear()
        for cc, name in S.country_choices():
            if q and q not in name.lower() and q != cc.lower():
                continue
            it = QListWidgetItem("%s  (%s)" % (name, cc))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if cc in self.sel else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, cc)
            self.lw.addItem(it)
        self.lw.blockSignals(False)

    def values(self):
        order = [cc for cc, _ in S.country_choices()]
        return [cc for cc in order if cc in self.sel]
