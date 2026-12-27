import os
from datetime import datetime

from PyQt6.QtCore import Qt, QUrl, QDateTime
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QDialogButtonBox, QCheckBox, QComboBox,
    QLineEdit, QPushButton, QFileDialog, QSpinBox, QLabel, QListWidget, QListWidgetItem,
    QDateTimeEdit, QMessageBox
)

from .config import THEMES, ACCENTS, DEFAULT_CFG, autostart_enabled, IS_WIN, VERSION
from .i18n import T
from . import media


class SettingsDialog(QDialog):
    def __init__(self, cfg, modes, parent=None):
        super().__init__(parent)
        from PyQt6.QtWidgets import QTabWidget, QPlainTextEdit, QScrollArea, QWidget, QFrame
        from .recui import RecOptionsWidget
        self.setWindowTitle(T("Nastavení") + " – TV Watch " + VERSION)
        self.cfg = cfg
        self.resize(760, 680)
        self.lang0 = cfg["lang"]; self.auto0 = autostart_enabled(); self.parent_win = parent
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        head = QLabel(T("Nastavení")); head.setObjectName("H1"); v.addWidget(head)
        tabs = QTabWidget(); v.addWidget(tabs, 1)

        def page(widget_form):
            c = QFrame(); c.setObjectName("Card"); c.setLayout(widget_form); c.setMaximumWidth(980)
            w = QWidget(); wl = QVBoxLayout(w); wl.setContentsMargins(0, 10, 8, 10); wl.addWidget(c); wl.addStretch()
            sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame); sa.setWidget(w)
            return sa

        def form():
            f = QFormLayout(); f.setSpacing(12); f.setContentsMargins(20, 16, 20, 16)
            f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            return f

        # Vzhled
        f = form()
        self.lang = QComboBox(); self.lang.addItem("Čeština", "cs"); self.lang.addItem("English", "en")
        self.lang.setCurrentIndex(0 if cfg["lang"] == "cs" else 1)
        self.theme_name = cfg["theme"]
        chips = QHBoxLayout(); chips.setSpacing(8)
        self.theme_btns = {}
        for k in THEMES:
            b = QPushButton(T(k)); b.setObjectName("Chip"); b.setCheckable(True); b.setAutoExclusive(True); b.setAutoDefault(False)
            b.setChecked(k == cfg["theme"])
            b.clicked.connect(lambda _=False, k=k: self.pick(k))
            self.theme_btns[k] = b; chips.addWidget(b)
        chips.addStretch()
        self.accent = QComboBox(); self.accent.addItems(list(ACCENTS)); self.accent.setCurrentText(cfg["accent"])
        self.accent.textActivated.connect(lambda a: parent.pick_theme(accent=a) if hasattr(parent, "pick_theme") else None)
        f.addRow(T("Jazyk (po restartu)"), self.lang); f.addRow(T("Motiv"), chips); f.addRow(T("Akcentní barva"), self.accent)
        tabs.addTab(page(f), T("Vzhled"))

        # Přehrávání
        f = form()
        self.auto = QCheckBox(T("Při startu pustit poslední kanál")); self.auto.setChecked(cfg["autoplay_last"])
        self.recon = QCheckBox(T("Automaticky se znovu připojit po chybě")); self.recon.setChecked(cfg["auto_reconnect"])
        self.hwdec = QCheckBox(T("Dekódovat video grafickou kartou (vypněte, když aplikace padá při přehrávání; po restartu)")); self.hwdec.setChecked(cfg["hw_decode"])
        self.tsmin = QSpinBox(); self.tsmin.setRange(5, 240); self.tsmin.setValue(cfg["timeshift_minutes"]); self.tsmin.setSuffix(" min")
        self.merge = QCheckBox(T("Sloučit duplicitní kanály")); self.merge.setChecked(cfg["merge_dups"])
        self.hide_dead = QCheckBox(T("Skrýt nefunkční kanály")); self.hide_dead.setChecked(cfg["hide_dead"])
        f.addRow(self.auto); f.addRow(self.recon); f.addRow(self.merge); f.addRow(self.hide_dead)
        f.addRow(self.hwdec)
        f.addRow(T("Velikost timeshift bufferu"), self.tsmin)
        tabs.addTab(page(f), T("Přehrávání"))

        # Nahrávání
        f = form()
        self.recdir = QLineEdit(cfg["rec_dir"])
        b = QPushButton("…"); b.clicked.connect(self.browse)
        row = QHBoxLayout(); row.addWidget(self.recdir, 1); row.addWidget(b)
        self.ffpath = QLineEdit(cfg["ffmpeg_path"])
        b2 = QPushButton("…"); b2.clicked.connect(self.browse_ff)
        row2 = QHBoxLayout(); row2.addWidget(self.ffpath, 1); row2.addWidget(b2)
        self.gpu = QComboBox(); self.gpu.addItem(T("Automaticky"), "")
        for p, label in media.list_gpus():
            self.gpu.addItem(label, p)
        self.gpu.setCurrentIndex(max(self.gpu.findData(cfg["gpu"]), 0))
        self.minfree = QSpinBox(); self.minfree.setRange(0, 1000); self.minfree.setValue(cfg["min_free_gb"]); self.minfree.setSuffix(" GB")
        self.pad_b = QSpinBox(); self.pad_b.setRange(0, 60); self.pad_b.setValue(cfg["epg_pad_before"]); self.pad_b.setSuffix(" min")
        self.pad_a = QSpinBox(); self.pad_a.setRange(0, 120); self.pad_a.setValue(cfg["epg_pad_after"]); self.pad_a.setSuffix(" min")
        f.addRow(T("Složka nahrávek"), row)
        f.addRow(T("Cesta k ffmpeg (prázdné = auto)"), row2)
        if not IS_WIN:
            f.addRow(T("Grafická karta (VAAPI)"), self.gpu)
        f.addRow(T("Minimum volného místa"), self.minfree)
        f.addRow(T("Nahrávat o N min dříve (EPG)"), self.pad_b)
        f.addRow(T("Nahrávat o N min déle (EPG)"), self.pad_a)
        hdr = QLabel(T("Výchozí parametry nahrávání")); hdr.setObjectName("H2")
        f.addRow(hdr)
        self.rec = RecOptionsWidget(cfg, modes)
        f.addRow(self.rec)
        tabs.addTab(page(f), T("Nahrávání"))

        # Zdroje a aktualizace
        f = form()
        self.upd_start = QCheckBox(T("Při každém spuštění aktualizovat zdroje kanálů")); self.upd_start.setChecked(cfg["update_on_start"])
        self.health_mode = QComboBox()
        for k, tx in (("all", T("Všechny kanály (oblíbené první)")), ("fav", T("Jen oblíbené a vlastní seznamy")), ("off", T("Nekontrolovat"))):
            self.health_mode.addItem(tx, k)
        self.health_mode.setCurrentIndex(max(self.health_mode.findData(cfg["health_mode"]), 0))
        self.health_ttl = QSpinBox(); self.health_ttl.setRange(0, 10080); self.health_ttl.setSuffix(" min")
        self.health_ttl.setValue(cfg["health_ttl"]); self.health_ttl.setSpecialValueText(T("vždy znovu"))
        self.health_workers = QSpinBox(); self.health_workers.setRange(2, 128); self.health_workers.setValue(cfg["health_workers"])
        self.health_timeout = QSpinBox(); self.health_timeout.setRange(2, 30); self.health_timeout.setValue(cfg["health_timeout"]); self.health_timeout.setSuffix(" s")
        self.epg_cc = QLineEdit(cfg["epg_countries"]); self.epg_cc.setPlaceholderText("cz,sk")
        f.addRow(self.upd_start)
        f.addRow(T("Po spuštění ověřit funkčnost"), self.health_mode)
        f.addRow(T("Neověřovat znovu kanály ověřené před"), self.health_ttl)
        f.addRow(T("Souběžných kontrol"), self.health_workers)
        f.addRow(T("Časový limit jedné kontroly"), self.health_timeout)
        f.addRow(T("Země pro EPG (kódy, čárkou)"), self.epg_cc)
        self.adv = QCheckBox(T("Pokročilé: zobrazit filtr a řazení podle zdroje")); self.adv.setChecked(cfg["advanced_filters"])
        f.addRow(self.adv)
        tip2 = QLabel(T("Země vyberete tlačítkem Země v hlavním okně – zdroje se zapnou samy. Nefunkční kanály se po ověření skryjí (volba Skrýt nefunkční na záložce Přehrávání)."))
        tip2.setObjectName("Hint"); tip2.setWordWrap(True); f.addRow(tip2)
        tabs.addTab(page(f), T("Zdroje a aktualizace"))

        # Vzdálené ovládání z mobilu
        f = form()
        from . import remote as _R
        self.rem_on = QCheckBox(T("Povolit ovládání z mobilní aplikace v téže Wi-Fi síti")); self.rem_on.setChecked(cfg["remote_enabled"])
        f.addRow(self.rem_on)
        self.rem_name = QLineEdit(cfg["remote_name"]); self.rem_name.setPlaceholderText(T("Název počítače v mobilu (volitelné)"))
        f.addRow(T("Název"), self.rem_name)
        import random as _rnd
        if not cfg["remote_pin"]:
            cfg["remote_pin"] = "%06d" % _rnd.SystemRandom().randrange(1000000)
        self.rem_pin = QLineEdit(cfg["remote_pin"]); self.rem_pin.setMaxLength(12)
        f.addRow(T("PIN"), self.rem_pin)
        ips = ", ".join(_R.local_ips()) or "?"
        info = QLabel(T("Do mobilní aplikace zadejte PIN. Počítač se najde sám; když ne, zadejte adresu: %s (port %d). "
                        "Spojení není šifrované, používejte jen v domácí síti. Případně povolte porty %d (TCP) a %d (UDP) ve firewallu.")
                      % (ips, _R.HTTP_PORT, _R.HTTP_PORT, _R.UDP_PORT))
        info.setObjectName("Hint"); info.setWordWrap(True); f.addRow(info)
        tabs.addTab(page(f), T("Vzdálené ovládání"))

        # Cloud a server pro nahrávání
        f = form()
        self.sy = parent.sync
        tx = QLabel(T("Připojte na počítači i v mobilu stejný cloud. Společné pak budou oblíbené a vlastní seznamy, vybrané země, zdroje, naposledy sledované, rozložení Domů, "
                      "plán nahrávek a seznam nahrávek ze serveru. Všechno je ve složce Databáze/tvwatch."))
        tx.setObjectName("Hint"); tx.setWordWrap(True); f.addRow(tx)
        self.only_rec = QCheckBox(T("Sdílet jen nahrávky (oblíbené, seznamy a vzhled zůstanou zvlášť – třeba pro jiného člena rodiny)"))
        self.only_rec.setChecked(cfg["share_only_rec"]); self.only_rec.toggled.connect(self.sy.set_rec_only)
        f.addRow(self.only_rec)
        self.cloud_rows = {}; self.srv0 = cfg["server"]
        for sid, svc in self.sy.sync.services.items():
            lab = QLabel(""); btn = QPushButton(""); btn.setAutoDefault(False)
            btn.clicked.connect(lambda _=False, sid=sid: self.cloud_click(sid))
            r = QHBoxLayout(); r.addWidget(lab, 1); r.addWidget(btn)
            f.addRow(svc.title, r); self.cloud_rows[sid] = (lab, btn)
        self.cloud_cb = QComboBox()
        for k, t in (("", T("Automaticky (připojený)")), ("pc", "pCloud"), ("od", "OneDrive"), ("off", T("Nesynchronizovat"))):
            self.cloud_cb.addItem(t, k)
        self.cloud_cb.setCurrentIndex(max(0, self.cloud_cb.findData(cfg["cloud"])))
        f.addRow(T("Používat cloud"), self.cloud_cb)
        self.cloud_state = QLabel(""); self.cloud_state.setObjectName("Hint"); self.cloud_state.setWordWrap(True)
        self.b_sync = QPushButton(T("Synchronizovat teď")); self.b_sync.setAutoDefault(False); self.b_sync.clicked.connect(lambda: (self.sy.now(), self.refresh_cloud()))
        r = QHBoxLayout(); r.addWidget(self.cloud_state, 1); r.addWidget(self.b_sync); f.addRow(r)
        hs = QLabel(T("Server pro nahrávání")); hs.setObjectName("H2"); f.addRow(hs)
        self.server = QCheckBox(T("Tento počítač je server: nahrává pořady vybrané v mobilu nebo na jiném počítači")); self.server.setChecked(cfg["server"])
        f.addRow(self.server)
        self.server_now = QLabel(""); self.server_now.setObjectName("Hint"); self.server_now.setWordWrap(True); f.addRow(self.server_now)
        self.b_pair = QPushButton(T("Připojit k serveru v síti…")); self.b_pair.setAutoDefault(False); self.b_pair.clicked.connect(self.pair)
        r = QHBoxLayout(); r.addWidget(self.b_pair); r.addStretch(); f.addRow(r)
        self.server_days = QSpinBox(); self.server_days.setRange(0, 365); self.server_days.setSuffix(" " + T("dnech")); self.server_days.setSpecialValueText(T("nikdy"))
        self.server_days.setValue(cfg["server_days"])
        f.addRow(T("Nahrávku z cloudu smazat po"), self.server_days)
        ht = QLabel(T("Nahrává se do složky a s parametry ze záložky Nahrávání. TV Watch na serveru musí běžet (stačí v oznamovací oblasti) a počítač se sám neuspí. "
                      "Do cloudu jde poslat každá nahrávka na serveru, i ta spuštěná ručně, ale jen když si o to řeknete (Nahrávky → Poslat do cloudu). Na stejné síti se přehrává přímo ze serveru; firewall musí povolit port %d (TCP).") % _R.HTTP_PORT)
        ht.setObjectName("Hint"); ht.setWordWrap(True); f.addRow(ht)
        self.refresh_cloud()
        tabs.addTab(page(f), T("Cloud a server"))

        # Správa zdrojů – přehled aktivních zdrojů + tlačítko pro úpravy
        f = form()
        from PyQt6.QtWidgets import QTreeWidget, QTreeWidgetItem
        from . import sources as _S
        hub = getattr(parent, "hub", None)
        tree = QTreeWidget(); tree.setObjectName("Panel"); tree.setRootIsDecorated(False)
        tree.setHeaderLabels([T("Zdroj"), T("Kanálů"), T("Aktualizováno"), T("Stav")])
        tree.setColumnWidth(0, 300); tree.setColumnWidth(1, 70); tree.setColumnWidth(2, 120); tree.setMinimumHeight(260)
        if hub is not None:
            for src in _S.all_sources(cfg):
                if not src["enabled"]:
                    continue
                st = hub.status(src["id"])
                when = datetime.fromtimestamp(st["ts"]).strftime("%d.%m. %H:%M") if st["ts"] else "—"
                state = (T("chyba: %s") % st["err"][:40]) if st["err"] else (T("OK") if st["n"] else T("čeká"))
                nm = src["name"] + ("  (%s)" % _S.CAT_COUNTRY.split(" ")[0] if src["cat"] == _S.CAT_COUNTRY else "")
                tree.addTopLevelItem(QTreeWidgetItem([nm, str(st["n"]) if st["n"] else "", when, state]))
        f.addRow(tree)
        self.btn_src = QPushButton(T("Spravovat zdroje… (přidat, odebrat, vlastní playlisty)"))
        self.btn_src.clicked.connect(lambda: parent.open_sources() if parent is not None and hasattr(parent, "open_sources") else None)
        f.addRow(self.btn_src)
        tip3 = QLabel(T("Aktivní jsou zdroje pro vybrané země a Free-TV. Země měníte tlačítkem Země v hlavním okně."))
        tip3.setObjectName("Hint"); tip3.setWordWrap(True); f.addRow(tip3)
        tabs.addTab(page(f), T("Správa zdrojů"))

        # EPG
        f = form()
        self.epg_on = QCheckBox(T("Zapnout EPG (program)")); self.epg_on.setChecked(cfg["epg_enabled"])
        self.epg_url = QPlainTextEdit(cfg["epg_custom"].replace(",", "\n")); self.epg_url.setMaximumHeight(110)
        self.epg_url.setPlaceholderText("https://…/epg.xml.gz\nhttps://…/jiny.xml")
        f.addRow(self.epg_on)
        f.addRow(T("Vlastní zdroje EPG (XMLTV, jedna URL na řádek)"), self.epg_url)
        tip = QLabel(T("Výchozí zdroje se zkoušejí automaticky podle zvolené země. Vlastní URL se přidají k nim."))
        tip.setObjectName("Hint"); tip.setWordWrap(True); f.addRow(tip)
        tabs.addTab(page(f), T("EPG"))

        # Systém
        f = form()
        self.tray = QCheckBox(T("Zavřít do oznamovací oblasti (běh na pozadí)")); self.tray.setChecked(cfg["close_to_tray"])
        self.minim = QCheckBox(T("Spouštět minimalizovaně")); self.minim.setChecked(cfg["start_minimized"])
        self.autostart = QCheckBox(T("Spustit při přihlášení")); self.autostart.setChecked(autostart_enabled())
        for c in (self.tray, self.minim, self.autostart):
            f.addRow(c)
        tabs.addTab(page(f), T("Systém"))

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText(T("Uložit")); bb.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText(T("Zrušit"))
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def refresh_cloud(self):
        s = self.sy
        for sid, (lab, btn) in self.cloud_rows.items():
            svc = s.sync.services[sid]
            wait = s.login_id == sid
            lab.setText(T("Dokončete přihlášení v prohlížeči…") if wait else T("Připojeno: %s") % (svc.user or T("účet")) if svc.logged() else T("Nepřipojeno"))
            btn.setText(T("Zrušit") if wait else T("Odpojit") if svc.logged() else T("Připojit…"))
            btn.setEnabled(wait or not s.login_id)
        sid, o = s.other_server()
        self.server_now.setText(T("Server je teď %s. Když ho zapnete tady, roli převezme tento počítač a tam se vypne.") % o["name"] if sid else "")
        self.server_now.setVisible(bool(sid))
        self.b_pair.setVisible(not sid and not self.cfg["server"])
        if self.only_rec.isChecked() != self.cfg["share_only_rec"]:
            self.only_rec.setChecked(self.cfg["share_only_rec"])
        if sid and not self.cfg["server"] and self.srv0:
            self.srv0 = False
            self.server.setChecked(False)
        t = s.sync.target()
        self.b_sync.setEnabled(t is not None and not s.busy)
        if s.busy:
            x = T("Synchronizuji…")
        elif t and s.sync.error:
            x = "⚠ " + s.sync.error
        elif t and self.cfg["cloud_synced"]:
            x = T("Naposledy synchronizováno %s přes %s") % (datetime.fromtimestamp(self.cfg["cloud_synced"]).strftime("%d.%m. %H:%M"), t.title)
        else:
            x = s.msg
        self.cloud_state.setText(x)

    def pair(self):
        from PyQt6.QtWidgets import QApplication, QInputDialog
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = self.sy.sync.discover()
        finally:
            QApplication.restoreOverrideCursor()
        names = ["%s (%s)" % (n, h) for n, h, _p in found]
        who, ok = QInputDialog.getItem(self, T("Připojit k serveru"), T("Server v síti (nebo napište jeho adresu):"), names or [""], 0, True)
        if not ok or not who.strip():
            return
        host, port = next(((h, p) for n, (_n, h, p) in zip(names, found) if n == who), (who.strip(), 47801))
        pin, ok = QInputDialog.getText(self, T("Připojit k serveru"), T("PIN ze serveru (Nastavení → Vzdálené ovládání):"))
        if ok and pin.strip():
            self.sy.pair(host, port, pin.strip())

    def cloud_click(self, sid):
        svc = self.sy.sync.services[sid]
        if svc.logged() and self.sy.login_id != sid:
            self.sy.logout(sid)
        else:
            self.sy.login(sid)
        self.refresh_cloud()

    def pick(self, k):
        self.theme_name = k
        if hasattr(self.parent_win, "pick_theme"):
            self.parent_win.pick_theme(k)

    def save(self):
        from .config import set_autostart
        a = self.apply()
        if a != self.auto0:
            set_autostart(a)
        self.cfg.save()

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, T("Složka nahrávek"), self.recdir.text())
        if d:
            self.recdir.setText(d)

    def browse_ff(self):
        p, _ = QFileDialog.getOpenFileName(self, "ffmpeg", self.ffpath.text() or os.path.expanduser("~"))
        if p:
            self.ffpath.setText(p)

    def apply(self):
        c = self.cfg
        c["lang"] = self.lang.currentData()
        c["theme"] = self.theme_name
        c["accent"] = self.accent.currentText()
        c["rec_dir"] = self.recdir.text().strip() or DEFAULT_CFG["rec_dir"]
        c["ffmpeg_path"] = self.ffpath.text().strip()
        c["gpu"] = self.gpu.currentData() or ""
        c["min_free_gb"] = self.minfree.value()
        c["epg_pad_before"] = self.pad_b.value(); c["epg_pad_after"] = self.pad_a.value()
        c["rec_opts"] = self.rec.get(); c["seg_minutes"] = c["rec_opts"]["seg_minutes"]
        c["epg_enabled"] = self.epg_on.isChecked()
        c["epg_custom"] = ",".join(u.strip() for u in self.epg_url.toPlainText().replace(",", "\n").splitlines() if u.strip())
        c["advanced_filters"] = self.adv.isChecked()
        c["remote_enabled"] = self.rem_on.isChecked()
        c["remote_name"] = self.rem_name.text().strip()
        c["remote_pin"] = self.rem_pin.text().strip() or c["remote_pin"]
        c["update_on_start"] = self.upd_start.isChecked(); c["health_mode"] = self.health_mode.currentData()
        c["health_ttl"] = self.health_ttl.value(); c["health_workers"] = self.health_workers.value()
        c["health_timeout"] = self.health_timeout.value(); c["epg_countries"] = self.epg_cc.text().strip() or "cz,sk"
        c["timeshift_minutes"] = self.tsmin.value()
        c["merge_dups"] = self.merge.isChecked(); c["hide_dead"] = self.hide_dead.isChecked()
        c["close_to_tray"] = self.tray.isChecked(); c["start_minimized"] = self.minim.isChecked()
        c["autoplay_last"] = self.auto.isChecked(); c["auto_reconnect"] = self.recon.isChecked()
        c["hw_decode"] = self.hwdec.isChecked()
        c["cloud"] = self.cloud_cb.currentData(); c["server"] = self.server.isChecked(); c["server_days"] = self.server_days.value()
        return self.autostart.isChecked()


class ScheduleDialog(QDialog):
    def __init__(self, cfg, channel, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Plánované nahrávání"))
        self.cfg, self.channel = cfg, channel
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(T("Kanál: %s") % (channel["name"] if channel else T("– nejdřív vyberte kanál –"))))
        f = QFormLayout()
        self.start = QDateTimeEdit(QDateTime.currentDateTime().addSecs(600)); self.start.setCalendarPopup(True)
        self.start.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.mins = QSpinBox(); self.mins.setRange(1, 600); self.mins.setValue(60); self.mins.setSuffix(" min")
        f.addRow(T("Začátek"), self.start); f.addRow(T("Délka"), self.mins)
        v.addLayout(f)
        v.addWidget(QLabel(T("Naplánováno:")))
        self.lst = QListWidget(); self.lst.setMaximumHeight(150); v.addWidget(self.lst)
        v.addWidget(QLabel(T("Pravidla pro série:")))
        self.rules = QListWidget(); self.rules.setMaximumHeight(100); v.addWidget(self.rules)
        r = QHBoxLayout()
        add = QPushButton(T("＋ Naplánovat")); add.setObjectName("Primary"); add.clicked.connect(self.add)
        rm = QPushButton(T("Smazat vybrané")); rm.clicked.connect(self.remove)
        cl = QPushButton(T("Zavřít")); cl.clicked.connect(self.accept)
        r.addWidget(add); r.addWidget(rm); r.addStretch(); r.addWidget(cl)
        v.addLayout(r)
        self.refresh()

    def refresh(self):
        self.lst.clear(); self.rules.clear()
        for s in sorted(self.cfg["schedules"], key=lambda x: x["start"]):
            dt = datetime.fromisoformat(s["start"])
            it = QListWidgetItem("%s  •  %s  •  %s  •  %d min" % (dt.strftime("%d.%m. %H:%M"), s["name"], s.get("title", ""), s["minutes"]))
            it.setData(Qt.ItemDataRole.UserRole, s)
            self.lst.addItem(it)
        for rl in self.cfg["series_rules"]:
            it = QListWidgetItem("📺 %s  •  %s" % (rl["title"], rl["name"]))
            it.setData(Qt.ItemDataRole.UserRole, rl)
            self.rules.addItem(it)

    def add(self):
        if not self.channel:
            return
        dt = self.start.dateTime().toPyDateTime()
        self.cfg["schedules"].append({"name": self.channel["name"], "url": self.channel["url"],
                                      "start": dt.isoformat(), "minutes": self.mins.value(), "title": ""})
        self.cfg.save(); self.refresh()

    def remove(self):
        it = self.lst.currentItem()
        if it:
            s = it.data(Qt.ItemDataRole.UserRole)
            self.cfg["schedules"] = [x for x in self.cfg["schedules"] if x != s]
        it = self.rules.currentItem()
        if it:
            s = it.data(Qt.ItemDataRole.UserRole)
            self.cfg["series_rules"] = [x for x in self.cfg["series_rules"] if x != s]
        self.cfg.save(); self.refresh()


class RecordingsDialog(QDialog):
    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Nahrávky"))
        self.folder = folder
        self.setMinimumSize(600, 440)
        v = QVBoxLayout(self)
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        r = QHBoxLayout()
        for text, fn, name in ((T("▶ Přehrát"), self.play, "Primary"), (T("📁 Složka"), self.open_folder, ""),
                               (T("🗑 Smazat"), self.delete, ""), (T("Zavřít"), self.accept, "")):
            b = QPushButton(text); b.clicked.connect(fn)
            if name:
                b.setObjectName(name)
            r.addWidget(b)
        v.addLayout(r)
        self.refresh()

    def refresh(self):
        self.lst.clear()
        try:
            files = [os.path.join(self.folder, f) for f in os.listdir(self.folder) if f.lower().endswith((".ts", ".mkv", ".mp4"))]
        except Exception:
            files = []
        for p in sorted(files, key=os.path.getmtime, reverse=True):
            it = QListWidgetItem("%s   (%.1f MB)" % (os.path.basename(p), os.path.getsize(p) / 1048576))
            it.setData(Qt.ItemDataRole.UserRole, p)
            self.lst.addItem(it)

    def sel(self):
        it = self.lst.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def play(self):
        p = self.sel()
        if p:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def open_folder(self):
        os.makedirs(self.folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.folder))

    def delete(self):
        p = self.sel()
        if p and QMessageBox.question(self, T("🗑 Smazat"), T("Opravdu smazat?") + "\n" + os.path.basename(p)) == \
                QMessageBox.StandardButton.Yes:
            try:
                os.remove(p)
            except Exception as e:
                QMessageBox.warning(self, "Error", str(e))
            self.refresh()


class EpgDialog(QDialog):
    """Program aktuálního kanálu nebo hledání pořadu napříč kanály + nahrávání podle EPG."""

    def __init__(self, app, channel, parent=None):
        super().__init__(parent)
        self.app, self.channel = app, channel
        self.setWindowTitle(T("Program (EPG)"))
        self.setMinimumSize(720, 520)
        v = QVBoxLayout(self)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("Hledat v programu (prázdné = aktuální kanál)"))
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(self.populate)
        v.addWidget(self.q)
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        self.info = QLabel(""); self.info.setObjectName("Sub"); self.info.setWordWrap(True)
        v.addWidget(self.info)
        self.lst.currentItemChanged.connect(self.show_info)
        r = QHBoxLayout()
        b1 = QPushButton(T("🔴 Nahrát vybraný")); b1.setObjectName("Primary"); b1.clicked.connect(self.rec_one)
        b2 = QPushButton(T("📺 Nahrávat všechny epizody")); b2.clicked.connect(self.rec_series)
        b3 = QPushButton(T("Zavřít")); b3.clicked.connect(self.accept)
        r.addWidget(b1); r.addWidget(b2); r.addStretch(); r.addWidget(b3)
        v.addLayout(r)
        self.populate()

    def populate(self, *_):
        self.lst.clear()
        text = self.q.text().strip()
        rows = self.app.epg_rows(text, self.channel)
        if not rows:
            self.info.setText(T("Žádný program k zobrazení (EPG zatím není načtené nebo kanál nemá data)."))
        for ch, p in rows:
            a = datetime.fromtimestamp(p[0]); b = datetime.fromtimestamp(p[1])
            txt = "%s  %s–%s   %s" % (a.strftime("%a %d.%m."), a.strftime("%H:%M"), b.strftime("%H:%M"), p[2])
            if text or not self.channel:
                txt += "   [%s]" % ch["name"]
            it = QListWidgetItem(txt)
            it.setData(Qt.ItemDataRole.UserRole, (ch, p))
            self.lst.addItem(it)

    def show_info(self, cur, _prev=None):
        if cur:
            ch, p = cur.data(Qt.ItemDataRole.UserRole)
            self.info.setText(("%s – %s\n%s" % (p[2], p[4], p[3]))[:600])

    def rec_one(self):
        it = self.lst.currentItem()
        if it:
            ch, p = it.data(Qt.ItemDataRole.UserRole)
            self.info.setText(self.app.add_epg_schedule(ch, p))

    def rec_series(self):
        it = self.lst.currentItem()
        if it:
            ch, p = it.data(Qt.ItemDataRole.UserRole)
            self.info.setText(self.app.add_series_rule(ch, p))
