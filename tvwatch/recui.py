"""UI nahrávání: formulář parametrů s profily, rychlý dialog „Nahrát…“ a stránka Nahrávky."""
import os
import time
from datetime import datetime

from PyQt6.QtCore import Qt, QUrl, QTimer
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QWidget, QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSpinBox,
                             QSlider, QCheckBox, QLineEdit, QPushButton, QFrame, QListWidget, QListWidgetItem,
                             QRadioButton, QButtonGroup, QMessageBox, QInputDialog, QScrollArea)

from . import media, recopts
from .i18n import T


class RecOptionsWidget(QWidget):
    """Všechny parametry nahrávání. Používá se v Nastavení i v dialogu Nahrát…"""

    def __init__(self, cfg, modes, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.modes = modes or ["copy"]
        f = QFormLayout(self)
        f.setContentsMargins(0, 0, 0, 0); f.setSpacing(10)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self.profile = QComboBox()
        b_save = QPushButton(T("Uložit jako profil…")); b_save.clicked.connect(self.save_profile)
        b_del = QPushButton(T("Smazat profil")); b_del.clicked.connect(self.del_profile)
        row = QHBoxLayout(); row.addWidget(self.profile, 1); row.addWidget(b_save); row.addWidget(b_del)
        f.addRow(T("Profil"), row)

        self.encoder = QComboBox()
        for k in self.modes:
            self.encoder.addItem(media.encoder_label(k), k)
        self.container = QComboBox()
        for k, v in recopts.CONTAINERS.items():
            self.container.addItem(v, k)
        f.addRow(T("Video"), self.encoder)
        f.addRow(T("Kontejner"), self.container)

        self.rc = QComboBox(); self.rc.addItem(T("Konstantní kvalita (CRF/QP)"), "quality"); self.rc.addItem(T("Cílový datový tok"), "bitrate")
        self.quality = QSlider(Qt.Orientation.Horizontal); self.quality.setRange(16, 40)
        self.q_lab = QLabel(); self.q_lab.setFixedWidth(150)
        qrow = QHBoxLayout(); qrow.addWidget(self.quality, 1); qrow.addWidget(self.q_lab)
        self.bitrate = QSpinBox(); self.bitrate.setRange(300, 40000); self.bitrate.setSingleStep(250); self.bitrate.setSuffix(" kb/s")
        self.est = QLabel(""); self.est.setObjectName("Hint")
        brow = QHBoxLayout(); brow.addWidget(self.bitrate); brow.addWidget(self.est, 1)
        self.quality.valueChanged.connect(self.refresh_state); self.bitrate.valueChanged.connect(self.refresh_state)
        f.addRow(T("Řízení kvality"), self.rc)
        self.row_q = QWidget(); self.row_q.setLayout(qrow)
        self.row_b = QWidget(); self.row_b.setLayout(brow)
        f.addRow(T("Kvalita"), self.row_q)
        f.addRow(T("Datový tok"), self.row_b)
        self.row_q_lbl = f.labelForField(self.row_q); self.row_b_lbl = f.labelForField(self.row_b)

        self.preset = QComboBox()
        for k, v in recopts.PRESETS.items():
            self.preset.addItem(T(v), k)
        self.scale = QComboBox()
        for k, v in recopts.SCALES.items():
            self.scale.addItem(T(v), k)
        self.fps = QComboBox()
        for k, v in recopts.FPS.items():
            self.fps.addItem(T(v), k)
        self.deint = QCheckBox(T("Odstranit prokládání (yadif)"))
        f.addRow(T("Rychlost kódování"), self.preset)
        f.addRow(T("Rozlišení"), self.scale)
        f.addRow(T("Snímková frekvence"), self.fps)
        f.addRow("", self.deint)

        self.audio = QComboBox(); self.audio.addItem(T("AAC (překódovat)"), "aac"); self.audio.addItem(T("Kopie původního zvuku"), "copy")
        self.abr = QSpinBox(); self.abr.setRange(64, 512); self.abr.setSingleStep(32); self.abr.setSuffix(" kb/s")
        self.atracks = QComboBox(); self.atracks.addItem(T("Všechny zvukové stopy"), "all"); self.atracks.addItem(T("Jen první stopa"), "first")
        self.subs = QCheckBox(T("Ukládat titulky (jen kontejner TS)"))
        f.addRow(T("Zvuk"), self.audio)
        f.addRow(T("Datový tok zvuku"), self.abr)
        f.addRow(T("Zvukové stopy"), self.atracks)
        f.addRow("", self.subs)

        self.tpl = QLineEdit(); self.tpl.setToolTip(recopts.TEMPLATE_HELP)
        self.tpl.setPlaceholderText(recopts.DEFAULT_REC["name_tpl"])
        self.tpl_prev = QLabel(""); self.tpl_prev.setObjectName("Hint")
        self.tpl.textChanged.connect(self.refresh_state)
        self.subfolder = QCheckBox(T("Každý kanál do vlastní podsložky"))
        self.seg = QSpinBox(); self.seg.setRange(0, 720); self.seg.setSuffix(" min"); self.seg.setSpecialValueText(T("nedělit"))
        self.reconnect = QCheckBox(T("Automaticky obnovit spojení při výpadku streamu"))
        f.addRow(T("Název souboru"), self.tpl)
        f.addRow("", self.tpl_prev)
        f.addRow("", self.subfolder)
        f.addRow(T("Dělit soubor po"), self.seg)
        f.addRow("", self.reconnect)

        self.summary = QLabel(""); self.summary.setObjectName("Chip")
        f.addRow(T("Shrnutí"), self.summary)

        for w in (self.encoder, self.container, self.rc, self.audio, self.preset, self.scale, self.fps):
            w.currentIndexChanged.connect(self.refresh_state)
        self.subs.toggled.connect(self.refresh_state)
        self.profile.activated.connect(self.on_profile)
        self.fill_profiles()
        self.set(cfg["rec_opts"])

    # -------------------------------------------------------------- profily
    def fill_profiles(self, select=None):
        self.profile.blockSignals(True)
        self.profile.clear()
        self.profile.addItem(T("– vlastní nastavení –"), "")
        for n in recopts.BUILTIN_PROFILES:
            self.profile.addItem(n, n)
        for n in self.cfg["rec_profiles"]:
            self.profile.addItem("★ " + n, n)
        i = self.profile.findData(select) if select else 0
        self.profile.setCurrentIndex(max(i, 0))
        self.profile.blockSignals(False)

    def on_profile(self, *_):
        n = self.profile.currentData()
        if n:
            self.set(recopts.profile_opts(n, self.cfg["rec_profiles"]), keep_profile=True)

    def save_profile(self):
        name, ok = QInputDialog.getText(self, T("Uložit profil"), T("Název profilu:"))
        if ok and name.strip():
            self.cfg["rec_profiles"][name.strip()] = self.get()
            self.cfg.save()
            self.fill_profiles(name.strip())

    def del_profile(self):
        n = self.profile.currentData()
        if n in self.cfg["rec_profiles"]:
            del self.cfg["rec_profiles"][n]
            self.cfg.save()
            self.fill_profiles()
        else:
            QMessageBox.information(self, "TV Watch", T("Smazat lze jen vlastní profily (★)."))

    # -------------------------------------------------------------- hodnoty
    def set(self, opts, keep_profile=False):
        o = recopts.full(opts)
        enc = o["encoder"] if o["encoder"] in self.modes else next((m for m in ("libx265", "libx264") if m in self.modes), self.modes[0])
        self.blockSignals(True)
        for w in (self.encoder, self.container, self.rc, self.audio, self.atracks, self.preset, self.scale, self.fps):
            w.blockSignals(True)
        self.encoder.setCurrentIndex(max(self.encoder.findData(enc), 0))
        self.container.setCurrentIndex(max(self.container.findData(o["container"]), 0))
        self.rc.setCurrentIndex(max(self.rc.findData(o["rc"]), 0))
        self.quality.setValue(o["quality"]); self.bitrate.setValue(o["bitrate"])
        self.preset.setCurrentIndex(max(self.preset.findData(o["preset"]), 0))
        self.scale.setCurrentIndex(max(self.scale.findData(o["scale"]), 0))
        self.fps.setCurrentIndex(max(self.fps.findData(o["fps"]), 0))
        self.deint.setChecked(o["deinterlace"])
        self.audio.setCurrentIndex(max(self.audio.findData(o["audio"]), 0))
        self.abr.setValue(o["audio_bitrate"])
        self.atracks.setCurrentIndex(max(self.atracks.findData(o["audio_tracks"]), 0))
        self.subs.setChecked(o["subs"])
        self.tpl.setText(o["name_tpl"]); self.subfolder.setChecked(o["subfolder"])
        self.seg.setValue(o["seg_minutes"]); self.reconnect.setChecked(o["reconnect"])
        for w in (self.encoder, self.container, self.rc, self.audio, self.atracks, self.preset, self.scale, self.fps):
            w.blockSignals(False)
        self.blockSignals(False)
        if not keep_profile:
            self.profile.setCurrentIndex(0)
        self.refresh_state()

    def get(self):
        return recopts.full({
            "encoder": self.encoder.currentData(), "container": self.container.currentData(),
            "rc": self.rc.currentData(), "quality": self.quality.value(), "bitrate": self.bitrate.value(),
            "preset": self.preset.currentData(), "scale": self.scale.currentData(), "fps": self.fps.currentData(),
            "deinterlace": self.deint.isChecked(), "audio": self.audio.currentData(),
            "audio_bitrate": self.abr.value(), "audio_tracks": self.atracks.currentData(),
            "subs": self.subs.isChecked(), "name_tpl": self.tpl.text().strip() or recopts.DEFAULT_REC["name_tpl"],
            "subfolder": self.subfolder.isChecked(), "seg_minutes": self.seg.value(),
            "reconnect": self.reconnect.isChecked()})

    def refresh_state(self, *_):
        o = self.get()
        copy = o["encoder"] == "copy"
        byr = o["rc"] == "bitrate"
        for w in (self.rc, self.preset, self.scale, self.fps, self.deint):
            w.setEnabled(not copy)
        self.row_q.setVisible(not byr); self.row_b.setVisible(byr)
        self.row_q_lbl.setVisible(not byr); self.row_b_lbl.setVisible(byr)
        self.row_q.setEnabled(not copy); self.row_b.setEnabled(not copy)
        q = self.quality.value()
        self.q_lab.setText("%d  (%s)" % (q, T("vysoká") if q <= 22 else T("střední") if q <= 28 else T("nízká")))
        gb = self.bitrate.value() * 3600 / 8 / 1_000_000
        self.est.setText(T("≈ %.1f GB / hodinu (video)") % gb)
        self.abr.setEnabled(o["audio"] == "aac")
        self.subs.setEnabled(o["container"] == "ts")
        if o["container"] != "ts" and self.subs.isChecked():
            self.subs.setChecked(False)
        if o["container"] == "mp4" and o["audio"] == "copy":
            self.container.setToolTip(T("MP4 neumí kopii DVB zvuku – použije se MKV."))
        else:
            self.container.setToolTip("")
        path, ext = recopts.make_out_path(o, {"name": "ČT 1"}, "", "Zprávy", False)
        self.tpl_prev.setText(T("Příklad: ") + os.path.basename(path))
        self.summary.setText(recopts.describe(o))


class RecordDialog(QDialog):
    """Rychlý dialog „Nahrát s parametry“: profil + délka; podrobnosti po rozkliknutí."""

    def __init__(self, app, ch, prog=None, parent=None):
        super().__init__(parent or app)
        self.app, self.ch = app, ch
        self.setWindowTitle(T("Nahrát"))
        self.setMinimumWidth(720)
        v = QVBoxLayout(self); v.setSpacing(12); v.setContentsMargins(20, 18, 20, 18)
        t = QLabel(ch["name"]); t.setObjectName("Title"); v.addWidget(t)
        if prog:
            s = QLabel("%s  %s–%s" % (prog[2], datetime.fromtimestamp(prog[0]).strftime("%H:%M"), datetime.fromtimestamp(prog[1]).strftime("%H:%M")))
            s.setObjectName("Sub"); v.addWidget(s)
        self.opts = RecOptionsWidget(app.cfg, app.modes)
        self.opts.setVisible(False)
        # délka
        box = QFrame(); box.setObjectName("Card")
        bl = QVBoxLayout(box); bl.setContentsMargins(16, 12, 16, 12)
        self.grp = QButtonGroup(self)
        self.r_open = QRadioButton(T("Až do ručního zastavení")); self.r_open.setChecked(True)
        row = QHBoxLayout(); self.r_min = QRadioButton(T("Na dobu")); self.mins = QSpinBox(); self.mins.setRange(1, 1440); self.mins.setValue(60); self.mins.setSuffix(" min")
        row.addWidget(self.r_min); row.addWidget(self.mins); row.addStretch()
        cur, _ = app.now_next(ch)
        self.r_prog = QRadioButton(T("Do konce aktuálního pořadu")); self.prog_end = cur
        for r in (self.r_open, self.r_min, self.r_prog):
            self.grp.addButton(r)
        bl.addWidget(self.r_open); bl.addLayout(row)
        if cur:
            self.r_prog.setText(T("Do konce pořadu: %s") % cur[2])
            bl.addWidget(self.r_prog)
        if prog:
            self.r_open.setVisible(False)
            self.r_prog.setVisible(False); self.r_min.setVisible(False); self.mins.setVisible(False)
        v.addWidget(box)
        self.more = QPushButton(T("Upřesnit parametry ▾")); self.more.setCheckable(True)
        self.more.toggled.connect(self.toggle_more)
        v.addWidget(self.more)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame); sa.setWidget(self.opts)
        sa.setVisible(False); sa.setMinimumHeight(380); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.sa = sa
        v.addWidget(sa)
        row = QHBoxLayout(); row.addStretch()
        c = QPushButton(T("Zrušit")); c.clicked.connect(self.reject)
        ok = QPushButton(T("Spustit nahrávání")); ok.setObjectName("Primary"); ok.clicked.connect(self.accept)
        row.addWidget(c); row.addWidget(ok)
        v.addLayout(row)

    def toggle_more(self, on):
        self.sa.setVisible(on); self.opts.setVisible(on)
        self.more.setText(T("Upřesnit parametry ▴") if on else T("Upřesnit parametry ▾"))
        self.adjustSize()

    def result_opts(self):
        return self.opts.get() if self.more.isChecked() else recopts.full(self.app.cfg["rec_opts"])

    def result_minutes(self):
        if self.r_min.isChecked():
            return self.mins.value()
        if self.r_prog.isChecked() and self.prog_end:
            return max(1, int((self.prog_end[1] + self.app.cfg["epg_pad_after"] * 60 - time.time()) / 60))
        return None


def fmt_size(n):
    return "%.1f GB" % (n / 1073741824) if n >= 1073741824 else "%.0f MB" % (n / 1048576)


class RecordingsPage(QWidget):
    """Probíhající nahrávky, plán, pravidla pro série a hotové soubory."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        top_v = QVBoxLayout(self); top_v.setContentsMargins(0, 0, 0, 0); top_v.setSpacing(12)
        t = QLabel(T("Nahrávky")); t.setObjectName("H1"); top_v.addWidget(t)
        h = QHBoxLayout(); h.setSpacing(20); top_v.addLayout(h, 1)

        left = QVBoxLayout(); left.setSpacing(10)
        left.addWidget(self.head(T("Probíhá")))
        self.active_box = QVBoxLayout(); self.active_box.setSpacing(8)
        wrap = QWidget(); wrap.setLayout(self.active_box)
        left.addWidget(wrap)
        left.addWidget(self.head(T("Naplánováno")))
        self.sched = QListWidget(); self.sched.setObjectName("Panel"); self.sched.setMinimumHeight(120)
        left.addWidget(self.sched, 1)
        row = QHBoxLayout()
        self.b_new = QPushButton(T("＋ Nový plán…")); self.b_new.clicked.connect(self.new_schedule)
        self.b_rm = QPushButton(T("Smazat vybrané")); self.b_rm.clicked.connect(self.remove_sched)
        row.addWidget(self.b_new); row.addWidget(self.b_rm); row.addStretch()
        left.addLayout(row)
        left.addWidget(self.head(T("Pravidla pro série")))
        self.rules = QListWidget(); self.rules.setObjectName("Panel"); self.rules.setMinimumHeight(90)
        left.addWidget(self.rules, 1)
        left.setContentsMargins(0, 0, 0, 0); self.active_box.setContentsMargins(0, 0, 0, 0)
        lw = QWidget(); lw.setLayout(left); lw.setMaximumWidth(460); lw.setMinimumWidth(380)
        h.addWidget(lw)

        right = QVBoxLayout(); right.setSpacing(10)
        top = QHBoxLayout(); top.addWidget(self.head(T("Hotové nahrávky"))); top.addStretch()
        self.folder_lbl = QLabel(""); self.folder_lbl.setObjectName("Hint"); top.addWidget(self.folder_lbl)
        right.addLayout(top)
        self.files = QListWidget(); self.files.setObjectName("Panel"); self.files.itemDoubleClicked.connect(lambda *_: self.play())
        right.addWidget(self.files, 1)
        row = QHBoxLayout()
        for text, fn, name in ((T("Přehrát"), self.play, "Primary"), (T("Otevřít složku"), self.open_folder, ""),
                               (T("Smazat"), self.delete, ""), (T("Obnovit"), self.refresh, "")):
            b = QPushButton(text); b.clicked.connect(fn)
            if name: b.setObjectName(name)
            row.addWidget(b)
        row.addStretch()
        right.addLayout(row)
        h.addLayout(right, 1)

        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(1000)
        self.cards = {}

    def head(self, text):
        l = QLabel(text); l.setObjectName("H2"); return l

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    # --------------------------------------------------------- obsah
    def refresh(self):
        self.refresh_active(); self.refresh_plan(); self.refresh_files()

    def refresh_active(self):
        while self.active_box.count():
            it = self.active_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.cards = {}
        if not self.app.recs:
            l = QLabel(T("Právě nic nenahrávám.")); l.setObjectName("Sub"); self.active_box.addWidget(l)
            return
        for r in self.app.recs:
            c = QFrame(); c.setObjectName("Card")
            cl = QHBoxLayout(c); cl.setContentsMargins(14, 10, 14, 10)
            dot = QLabel("●"); dot.setObjectName("Rec")
            tv = QVBoxLayout(); tv.setSpacing(0)
            nm = QLabel(r.ch["name"] + ((" – " + r.title) if r.title else "")); nm.setStyleSheet("font-weight: 600;")
            info = QLabel(""); info.setObjectName("Sub")
            tv.addWidget(nm); tv.addWidget(info)
            stop = QPushButton(T("Zastavit")); stop.setObjectName("RecOn")
            stop.clicked.connect(lambda _, rr=r: self.app.stop_recording(rr))
            cl.addWidget(dot); cl.addLayout(tv, 1); cl.addWidget(stop)
            self.active_box.addWidget(c)
            self.cards[id(r)] = (r, info)
        self.tick()

    def tick(self):
        now = time.time()
        for r, info in self.cards.values():
            e = int(now - r.start); m, s = divmod(e, 60); h, m = divmod(m, 60)
            size = ""
            try:
                folder = os.path.dirname(r.path.replace("%%", "%"))
                if "%" not in r.path:
                    size = "  •  " + fmt_size(os.path.getsize(r.path))
                elif os.path.isdir(folder):
                    size = "  •  " + fmt_size(sum(os.path.getsize(os.path.join(folder, f)) for f in os.listdir(folder)
                                              if os.path.getmtime(os.path.join(folder, f)) >= r.start - 2))
            except Exception:
                pass
            left = ""
            if r.deadline:
                rem = max(0, int(r.deadline - now)); left = "  •  " + T("zbývá %d min") % (rem // 60 + (1 if rem % 60 else 0))
            info.setText("%02d:%02d:%02d%s%s  •  %s" % (h, m, s, size, left, recopts.describe(r.opts)))

    def refresh_plan(self):
        self.sched.clear(); self.rules.clear()
        for s in sorted(self.app.cfg["schedules"], key=lambda x: x["start"]):
            dt = datetime.fromisoformat(s["start"])
            it = QListWidgetItem("%s   %s%s   (%d min)" % (dt.strftime("%a %d.%m. %H:%M"), s["name"], (" – " + s["title"]) if s.get("title") else "", s["minutes"]))
            it.setData(Qt.ItemDataRole.UserRole, s)
            self.sched.addItem(it)
        for rl in self.app.cfg["series_rules"]:
            it = QListWidgetItem("%s  •  %s" % (rl["title"], rl["name"]))
            it.setData(Qt.ItemDataRole.UserRole, rl)
            self.rules.addItem(it)

    def new_schedule(self):
        self.app.open_schedule(self.app.current)
        self.refresh_plan()

    def remove_sched(self):
        c = self.app.cfg
        it = self.sched.currentItem()
        if it:
            s = it.data(Qt.ItemDataRole.UserRole)
            c["schedules"] = [x for x in c["schedules"] if x != s]
        it = self.rules.currentItem()
        if it:
            s = it.data(Qt.ItemDataRole.UserRole)
            c["series_rules"] = [x for x in c["series_rules"] if x != s]
        c.save(); self.refresh_plan()

    def refresh_files(self):
        folder = self.app.cfg["rec_dir"]
        self.folder_lbl.setText(folder)
        self.files.clear()
        files = []
        for root, _, names in os.walk(folder):
            for n in names:
                if n.lower().endswith((".ts", ".mkv", ".mp4")):
                    files.append(os.path.join(root, n))
        if not files:
            it = QListWidgetItem(T("Zatím žádné nahrávky.")); it.setFlags(Qt.ItemFlag.NoItemFlags); self.files.addItem(it)
        for p in sorted(files, key=os.path.getmtime, reverse=True)[:500]:
            try:
                it = QListWidgetItem("%s\n%s  •  %s" % (os.path.relpath(p, folder), fmt_size(os.path.getsize(p)),
                                                          datetime.fromtimestamp(os.path.getmtime(p)).strftime("%d.%m.%Y %H:%M")))
            except OSError:
                continue
            it.setData(Qt.ItemDataRole.UserRole, p)
            self.files.addItem(it)

    def sel(self):
        it = self.files.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def play(self):
        p = self.sel()
        if p:
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def open_folder(self):
        os.makedirs(self.app.cfg["rec_dir"], exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.app.cfg["rec_dir"]))

    def delete(self):
        p = self.sel()
        if p and QMessageBox.question(self, T("Smazat"), T("Opravdu smazat?") + "\n" + os.path.basename(p)) == QMessageBox.StandardButton.Yes:
            try:
                os.remove(p)
            except Exception as e:
                QMessageBox.warning(self, "Error", str(e))
            self.refresh_files()
