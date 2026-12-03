#!/usr/bin/env python3
"""TV Watch 1.0 – moderní IPTV přehrávač (PyQt6)."""
import sys
import re
import json
import os
import time
import shutil
import hashlib
import queue
import subprocess
import threading
import urllib.request
from datetime import datetime

from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QUrl, QEvent, QDateTime, QSize, QByteArray
from PyQt6.QtGui import QIcon, QPixmap, QShortcut, QKeySequence, QDesktopServices, QAction
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QListWidget, QListWidgetItem, QLineEdit,
    QComboBox, QVBoxLayout, QHBoxLayout, QSlider, QPushButton, QLabel, QMenu,
    QFrame, QDialog, QFormLayout, QDialogButtonBox, QCheckBox, QFileDialog,
    QInputDialog, QMessageBox, QSpinBox, QDateTimeEdit, QButtonGroup, QAbstractItemView
)
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtMultimediaWidgets import QVideoWidget

APP_ID = "tvwatch"
APP_NAME = "TV Watch"
VERSION = "1.0"

CFG_DIR = os.path.expanduser("~/.config/tvwatch")
CFG_FILE = os.path.join(CFG_DIR, "config.json")
OLD_FAV_FILE = os.path.expanduser("~/.tvwatch_fav.json")
CACHE_DIR = os.path.expanduser("~/.cache/tvwatch/logos")
SHOT_DIR = os.path.expanduser("~/Pictures/TV_Screenshots")
UA = "Mozilla/5.0 (X11; Linux x86_64)"

BASE = "https://iptv-org.github.io/iptv/countries/%s.m3u"
COUNTRIES = {
    "Česko": "cz", "Slovensko": "sk", "Velká Británie": "uk", "Německo": "de",
    "Rakousko": "at", "Polsko": "pl", "Francie": "fr", "Španělsko": "es",
    "Itálie": "it", "USA": "us",
}
EXTRA = {"Free-TV (svět)": "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"}

MODE_COPY, MODE_VAAPI, MODE_AMF, MODE_X265 = "copy", "vaapi", "amf", "x265"
MODE_LABELS = {
    MODE_COPY: "Kopie streamu (.ts)",
    MODE_VAAPI: "H.265 – AMD GPU (VAAPI)",
    MODE_AMF: "H.265 – AMD GPU (AMF)",
    MODE_X265: "H.265 – CPU (x265)",
}
QUALITY = {"Vysoká": 22, "Střední": 26, "Nízká": 30}
ACCENTS = {"Modrá": "#3b82f6", "Fialová": "#8b5cf6", "Zelená": "#10b981",
           "Oranžová": "#f59e0b", "Růžová": "#ec4899", "Červená": "#ef4444"}
THEMES = {
    "Tmavý": dict(bg="#0b0d14", panel="#11141d", card="#171b27", border="#232a3b",
                  fg="#e5e7eb", dim="#8b93a7", hover="#1d2335"),
    "Světlý": dict(bg="#f3f4f8", panel="#ffffff", card="#f0f2f7", border="#d9dce6",
                   fg="#1f2430", dim="#6b7280", hover="#e6e9f2"),
}
DEFAULT_CFG = {
    "theme": "Tmavý", "accent": "Modrá", "volume": 70, "muted": False,
    "source": "Česko", "last_channel": None, "autoplay_last": False,
    "auto_reconnect": True, "rec_mode": None, "rec_quality": "Střední",
    "rec_dir": os.path.expanduser("~/TV_Recordings"), "always_on_top": False,
    "geometry": "", "playlists": [], "favorites": {}, "recent": [], "schedules": [],
}
SRC_CUSTOM = "⊕ "


def build_style(theme, accent):
    t = THEMES.get(theme, THEMES["Tmavý"])
    a = ACCENTS.get(accent, ACCENTS["Modrá"])
    css = """
    QWidget { color: @fg@; font-family: 'Inter','Segoe UI','Noto Sans',sans-serif; font-size: 13px; }
    QMainWindow, QDialog, QWidget#Root { background: @bg@; }
    QLabel { background: transparent; }
    QFrame#Sidebar { background: @panel@; border-right: 1px solid @border@; }
    QFrame#Card { background: @panel@; border: 1px solid @border@; border-radius: 14px; }
    QLabel#Brand { font-size: 17px; font-weight: 700; }
    QLabel#Title { font-size: 17px; font-weight: 700; }
    QLabel#Sub { color: @dim@; font-size: 12px; }
    QLabel#Hint { color: @dim@; font-size: 11px; }
    QLabel#Rec { color: #ef4444; font-weight: 700; }
    QComboBox, QLineEdit, QSpinBox, QDateTimeEdit {
        background: @card@; border: 1px solid @border@; border-radius: 10px; padding: 8px 12px; }
    QComboBox:hover, QLineEdit:hover, QLineEdit:focus, QSpinBox:hover, QDateTimeEdit:hover { border-color: @accent@; }
    QComboBox::drop-down { border: 0; width: 22px; }
    QComboBox QAbstractItemView { background: @panel@; border: 1px solid @border@;
        selection-background-color: @accent@; selection-color: white; outline: 0; }
    QPushButton { background: @card@; border: 1px solid @border@; border-radius: 10px; padding: 8px 14px; }
    QPushButton:hover { border-color: @accent@; background: @hover@; }
    QPushButton:pressed { background: @accent@; color: white; }
    QPushButton:checked { background: @accent@; color: white; border-color: @accent@; }
    QPushButton#Primary { background: @accent@; color: white; border: none; font-weight: 600; }
    QPushButton#Primary:hover { background: @accent@; }
    QPushButton#Icon { padding: 8px 11px; font-size: 15px; }
    QPushButton#RecOn { background: #dc2626; color: white; border: none; font-weight: 700; }
    QPushButton#Tab { background: transparent; border: none; border-radius: 8px; padding: 7px 12px; color: @dim@; }
    QPushButton#Tab:hover { background: @hover@; }
    QPushButton#Tab:checked { background: @accent@; color: white; }
    QListWidget { background: transparent; border: none; outline: 0; }
    QListWidget::item { padding: 8px; border-radius: 10px; margin: 1px 2px; }
    QListWidget::item:hover { background: @hover@; }
    QListWidget::item:selected { background: @accent@; color: white; }
    QSlider::groove:horizontal { height: 5px; background: @border@; border-radius: 2px; }
    QSlider::sub-page:horizontal { background: @accent@; border-radius: 2px; }
    QSlider::handle:horizontal { background: white; border: 2px solid @accent@; width: 12px; height: 12px;
        margin: -6px 0; border-radius: 8px; }
    QScrollBar:vertical { background: transparent; width: 9px; margin: 2px; }
    QScrollBar::handle:vertical { background: @border@; border-radius: 4px; min-height: 30px; }
    QScrollBar::handle:vertical:hover { background: @dim@; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QMenu { background: @panel@; border: 1px solid @border@; border-radius: 10px; padding: 6px; }
    QMenu::item { padding: 7px 22px; border-radius: 6px; }
    QMenu::item:selected { background: @accent@; color: white; }
    QMenu::separator { height: 1px; background: @border@; margin: 5px 8px; }
    QToolTip { background: @panel@; color: @fg@; border: 1px solid @border@; padding: 4px; }
    QVideoWidget { background: #000; }
    """
    for k, v in t.items():
        css = css.replace("@%s@" % k, v)
    return css.replace("@accent@", a)


class Config:
    def __init__(self):
        self.d = json.loads(json.dumps(DEFAULT_CFG))
        try:
            with open(CFG_FILE, "r", encoding="utf-8") as f:
                self.d.update(json.load(f))
        except Exception:
            if os.path.exists(OLD_FAV_FILE):
                try:
                    with open(OLD_FAV_FILE, "r", encoding="utf-8") as f:
                        for u in json.load(f):
                            self.d["favorites"][u] = {"name": u.rsplit("/", 1)[-1][:40] or u,
                                                      "url": u, "group": "Ostatní", "logo": ""}
                except Exception:
                    pass

    def __getitem__(self, k):
        return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v

    def save(self):
        try:
            os.makedirs(CFG_DIR, exist_ok=True)
            tmp = CFG_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.d, f, ensure_ascii=False, indent=1)
            os.replace(tmp, CFG_FILE)
        except Exception as e:
            print("Chyba ukládání konfigurace:", e)


def parse_m3u(text):
    out, cur = [], None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            name = line.rsplit(",", 1)[-1].strip() if "," in line else ""
            g = re.search(r'group-title="([^"]*)"', line, re.I)
            lg = re.search(r'tvg-logo="([^"]*)"', line, re.I)
            cur = {"name": name or "Neznámý kanál", "group": (g.group(1) if g else "") or "Ostatní",
                   "logo": lg.group(1) if lg else ""}
        elif line and not line.startswith("#") and cur:
            cur["url"] = line
            out.append(cur)
            cur = None
    return out


def find_vaapi_device():
    if not os.path.isdir("/dev/dri"):
        return None
    for p in sorted(os.listdir("/dev/dri")):
        if p.startswith("renderD"):
            return os.path.join("/dev/dri", p)
    return None


def available_modes():
    ff = shutil.which("ffmpeg")
    if not ff:
        return [MODE_COPY], None
    try:
        enc = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        enc = ""
    m = []
    if "hevc_vaapi" in enc and find_vaapi_device():
        m.append(MODE_VAAPI)
    if "hevc_amf" in enc and sys.platform.startswith("win"):
        m.append(MODE_AMF)
    if "libx265" in enc:
        m.append(MODE_X265)
    return m + [MODE_COPY], ff


def build_ffmpeg_cmd(ff, url, path, mode, qp):
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-user_agent", UA]
    aud = ["-c:a", "aac", "-b:a", "160k"]
    mp = ["-map", "0:v:0?", "-map", "0:a?"]
    if mode == MODE_VAAPI:
        cmd += ["-vaapi_device", find_vaapi_device(), "-i", url] + mp + \
               ["-vf", "format=nv12,hwupload", "-c:v", "hevc_vaapi", "-qp", str(qp)] + aud
    elif mode == MODE_AMF:
        cmd += ["-i", url] + mp + ["-c:v", "hevc_amf", "-rc", "cqp", "-qp_i", str(qp), "-qp_p", str(qp + 2)] + aud
    elif mode == MODE_X265:
        cmd += ["-i", url] + mp + ["-c:v", "libx265", "-preset", "veryfast", "-crf", str(qp), "-tag:v", "hvc1"] + aud
    else:
        cmd += ["-i", url, "-c", "copy", "-f", "mpegts"]
    return cmd + [path]


class Loader(QThread):
    done = pyqtSignal(list, str, bool)

    def __init__(self, label, src):
        super().__init__()
        self.label, self.src = label, src

    def run(self):
        try:
            if self.src.startswith("file://") or self.src.startswith("/"):
                with open(self.src.replace("file://", ""), "r", encoding="utf-8", errors="ignore") as f:
                    data = f.read()
            else:
                req = urllib.request.Request(self.src, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read().decode("utf-8", "ignore")
            self.done.emit(parse_m3u(data), self.label, True)
        except Exception as e:
            self.done.emit([], f"{self.label}: {e}", False)


class LogoWorker(QThread):
    ready = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        self.q = queue.Queue()
        self.seen = set()
        self._stop = False

    @staticmethod
    def path_for(url):
        return os.path.join(CACHE_DIR, hashlib.md5(url.encode()).hexdigest() + ".img")

    def request(self, url):
        if url and url.startswith("http") and url not in self.seen:
            self.seen.add(url)
            self.q.put(url)

    def run(self):
        os.makedirs(CACHE_DIR, exist_ok=True)
        while not self._stop:
            try:
                url = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            p = self.path_for(url)
            try:
                if not os.path.exists(p):
                    req = urllib.request.Request(url, headers={"User-Agent": UA})
                    with urllib.request.urlopen(req, timeout=6) as r:
                        data = r.read(1_000_000)
                    with open(p, "wb") as f:
                        f.write(data)
                self.ready.emit(url, p)
            except Exception:
                pass

    def stop(self):
        self._stop = True


class RecorderThread(QThread):
    status_signal = pyqtSignal(str)

    def __init__(self, url, path, mode, qp, ff):
        super().__init__()
        self.url, self.path, self.mode, self.qp, self.ff = url, path, mode, qp, ff
        self._running = True
        self._proc = None

    def run(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            if self.ff:
                self._proc = subprocess.Popen(build_ffmpeg_cmd(self.ff, self.url, self.path, self.mode, self.qp),
                                              stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.PIPE, text=True)
                while self._running and self._proc.poll() is None:
                    time.sleep(0.3)
                if self._proc.poll() is None:
                    try:
                        self._proc.stdin.write("q")
                        self._proc.stdin.flush()
                    except Exception:
                        pass
                    try:
                        self._proc.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        self._proc.kill()
                elif self._running:
                    err = (self._proc.stderr.read() or "").strip().splitlines()
                    self.status_signal.emit("Chyba nahrávání (ffmpeg): " + (err[-1] if err else str(self._proc.returncode)))
                    return
            else:
                if ".m3u8" in self.url.lower():
                    self.status_signal.emit("Pro nahrávání HLS streamů nainstalujte ffmpeg")
                    return
                req = urllib.request.Request(self.url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=20) as r, open(self.path, "wb") as f:
                    while self._running:
                        c = r.read(16384)
                        if not c:
                            break
                        f.write(c)
            if self._running:
                self.status_signal.emit("Nahrávání skončilo.")
        except Exception as e:
            if self._running:
                self.status_signal.emit(f"Chyba nahrávání: {e}")

    def stop(self):
        self._running = False


# ------------------------------------------------------------------ dialogy
class SettingsDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nastavení")
        self.cfg = cfg
        self.setMinimumWidth(460)
        f = QFormLayout(self)
        self.theme = QComboBox(); self.theme.addItems(list(THEMES)); self.theme.setCurrentText(cfg["theme"])
        self.accent = QComboBox(); self.accent.addItems(list(ACCENTS)); self.accent.setCurrentText(cfg["accent"])
        self.recdir = QLineEdit(cfg["rec_dir"])
        b = QPushButton("…"); b.clicked.connect(self.browse)
        row = QHBoxLayout(); row.addWidget(self.recdir, 1); row.addWidget(b)
        self.auto = QCheckBox("Při startu pustit poslední kanál"); self.auto.setChecked(cfg["autoplay_last"])
        self.recon = QCheckBox("Automaticky se znovu připojit po chybě"); self.recon.setChecked(cfg["auto_reconnect"])
        f.addRow("Motiv", self.theme)
        f.addRow("Akcentní barva", self.accent)
        f.addRow("Složka nahrávek", row)
        f.addRow(self.auto)
        f.addRow(self.recon)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "Složka nahrávek", self.recdir.text())
        if d:
            self.recdir.setText(d)

    def apply(self):
        c = self.cfg
        c["theme"], c["accent"] = self.theme.currentText(), self.accent.currentText()
        c["rec_dir"] = self.recdir.text().strip() or DEFAULT_CFG["rec_dir"]
        c["autoplay_last"], c["auto_reconnect"] = self.auto.isChecked(), self.recon.isChecked()


class ScheduleDialog(QDialog):
    def __init__(self, cfg, channel, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Plánované nahrávání")
        self.cfg, self.channel = cfg, channel
        self.setMinimumWidth(480)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Kanál: %s" % (channel["name"] if channel else "– nejdřív vyberte kanál –")))
        f = QFormLayout()
        self.start = QDateTimeEdit(QDateTime.currentDateTime().addSecs(600)); self.start.setCalendarPopup(True)
        self.start.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.mins = QSpinBox(); self.mins.setRange(1, 600); self.mins.setValue(60); self.mins.setSuffix(" min")
        f.addRow("Začátek", self.start); f.addRow("Délka", self.mins)
        v.addLayout(f)
        self.lst = QListWidget(); self.lst.setMaximumHeight(140)
        v.addWidget(QLabel("Naplánováno:")); v.addWidget(self.lst)
        r = QHBoxLayout()
        add = QPushButton("＋ Naplánovat"); add.setObjectName("Primary"); add.clicked.connect(self.add)
        rm = QPushButton("Smazat vybrané"); rm.clicked.connect(self.remove)
        cl = QPushButton("Zavřít"); cl.clicked.connect(self.accept)
        r.addWidget(add); r.addWidget(rm); r.addStretch(); r.addWidget(cl)
        v.addLayout(r)
        self.refresh()

    def refresh(self):
        self.lst.clear()
        for s in sorted(self.cfg["schedules"], key=lambda x: x["start"]):
            dt = datetime.fromisoformat(s["start"])
            it = QListWidgetItem("%s  •  %s  •  %d min" % (dt.strftime("%d.%m. %H:%M"), s["name"], s["minutes"]))
            it.setData(Qt.ItemDataRole.UserRole, s)
            self.lst.addItem(it)

    def add(self):
        if not self.channel:
            return
        dt = self.start.dateTime().toPyDateTime()
        self.cfg["schedules"].append({"name": self.channel["name"], "url": self.channel["url"],
                                      "start": dt.isoformat(), "minutes": self.mins.value()})
        self.cfg.save(); self.refresh()

    def remove(self):
        it = self.lst.currentItem()
        if it:
            s = it.data(Qt.ItemDataRole.UserRole)
            self.cfg["schedules"] = [x for x in self.cfg["schedules"] if x != s]
            self.cfg.save(); self.refresh()


class RecordingsDialog(QDialog):
    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nahrávky")
        self.folder = folder
        self.setMinimumSize(560, 420)
        v = QVBoxLayout(self)
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        r = QHBoxLayout()
        for text, fn, name in (("▶ Přehrát", self.play, "Primary"), ("📁 Složka", self.open_folder, ""),
                               ("🗑 Smazat", self.delete, ""), ("Zavřít", self.accept, "")):
            b = QPushButton(text); b.clicked.connect(fn)
            if name:
                b.setObjectName(name)
            r.addWidget(b)
        v.addLayout(r)
        self.refresh()

    def refresh(self):
        self.lst.clear()
        try:
            files = [os.path.join(self.folder, f) for f in os.listdir(self.folder)
                     if f.lower().endswith((".ts", ".mkv", ".mp4"))]
        except Exception:
            files = []
        for p in sorted(files, key=os.path.getmtime, reverse=True):
            mb = os.path.getsize(p) / 1048576
            it = QListWidgetItem("%s   (%.1f MB)" % (os.path.basename(p), mb))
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
        if p and QMessageBox.question(self, "Smazat", "Opravdu smazat?\n" + os.path.basename(p)) == \
                QMessageBox.StandardButton.Yes:
            try:
                os.remove(p)
            except Exception as e:
                QMessageBox.warning(self, "Chyba", str(e))
            self.refresh()


# ------------------------------------------------------------------ hlavní okno
class Win(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = Config()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1420, 860)
        self.channels, self.groups = [], []
        self.loader, self.old_loaders = None, []
        self.current = None
        self.tab = "all"
        self.retries = 0
        self.recorder, self.rec_channel, self.rec_deadline, self.rec_start = None, None, None, 0
        self.modes, self.ffmpeg = available_modes()
        if self.cfg["rec_mode"] not in self.modes:
            self.cfg["rec_mode"] = self.modes[0]

        self.player = QMediaPlayer()
        self.audio = QAudioOutput()
        self.player.setAudioOutput(self.audio)
        self.audio.setVolume(self.cfg["volume"] / 100)
        self.audio.setMuted(self.cfg["muted"])
        self.player.errorOccurred.connect(self.on_player_error)
        self.player.playbackStateChanged.connect(self.on_state)
        self.player.mediaStatusChanged.connect(self.on_media_status)

        self.logos = LogoWorker()
        self.logos.ready.connect(self.on_logo)
        self.logos.start()

        self.rec_timer = QTimer(self); self.rec_timer.timeout.connect(self.tick_rec)
        self.sched_timer = QTimer(self); self.sched_timer.timeout.connect(self.check_schedule); self.sched_timer.start(10000)
        self.hide_timer = QTimer(self); self.hide_timer.setSingleShot(True); self.hide_timer.timeout.connect(self.hide_controls)
        self.sleep_timer = QTimer(self); self.sleep_timer.setSingleShot(True); self.sleep_timer.timeout.connect(self.on_sleep)

        self.build_ui()
        self.apply_theme()
        self.setup_shortcuts()
        if self.cfg["geometry"]:
            self.restoreGeometry(QByteArray.fromHex(self.cfg["geometry"].encode()))
        if self.cfg["always_on_top"]:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        QTimer.singleShot(100, lambda: self.load(self.src.currentText()))

    # ---------- UI
    def mkbtn(self, text, slot=None, tip="", name="", checkable=False):
        b = QPushButton(text)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if tip:
            b.setToolTip(tip)
        if name:
            b.setObjectName(name)
        b.setCheckable(checkable)
        if slot:
            b.clicked.connect(slot)
        return b

    def build_ui(self):
        root = QWidget(); root.setObjectName("Root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)

        # sidebar
        self.sidebar = QFrame(); self.sidebar.setObjectName("Sidebar"); self.sidebar.setFixedWidth(370)
        s = QVBoxLayout(self.sidebar); s.setContentsMargins(14, 14, 14, 10); s.setSpacing(10)
        head = QHBoxLayout()
        logo = QLabel(); logo.setPixmap(app_icon().pixmap(30, 30))
        brand = QLabel(APP_NAME); brand.setObjectName("Brand")
        head.addWidget(logo); head.addWidget(brand); head.addStretch()
        head.addWidget(self.mkbtn("⚙", self.open_settings, "Nastavení", "Icon"))
        s.addLayout(head)

        row = QHBoxLayout()
        self.src = QComboBox(); self.fill_sources()
        self.src.currentTextChanged.connect(self.on_source)
        plus = self.mkbtn("＋", None, "Přidat vlastní seznam", "Icon")
        pm = QMenu(self)
        pm.addAction("Přidat seznam z URL…", self.add_playlist_url)
        pm.addAction("Přidat seznam ze souboru…", self.add_playlist_file)
        pm.addAction("Odebrat aktuální vlastní seznam", self.remove_playlist)
        plus.setMenu(pm)
        row.addWidget(self.src, 1); row.addWidget(plus)
        s.addLayout(row)

        self.search = QLineEdit(); self.search.setPlaceholderText("🔍  Hledat kanál…  (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refilter)
        s.addWidget(self.search)

        tabs = QHBoxLayout(); tabs.setSpacing(4)
        self.tab_group = QButtonGroup(self)
        for key, text in (("all", "Všechny"), ("fav", "★ Oblíbené"), ("recent", "🕘 Nedávné")):
            b = self.mkbtn(text, None, "", "Tab", True)
            b.setChecked(key == "all")
            b.clicked.connect(lambda _, k=key: self.set_tab(k))
            self.tab_group.addButton(b); tabs.addWidget(b)
        s.addLayout(tabs)

        self.group_cb = QComboBox(); self.group_cb.currentIndexChanged.connect(self.refilter)
        s.addWidget(self.group_cb)

        self.lst = QListWidget()
        self.lst.setIconSize(QSize(38, 38))
        self.lst.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.lst.itemClicked.connect(self.on_item_clicked)
        self.lst.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.lst.customContextMenuRequested.connect(self.show_context_menu)
        s.addWidget(self.lst, 1)
        self.count = QLabel(""); self.count.setObjectName("Hint")
        s.addWidget(self.count)
        h.addWidget(self.sidebar)

        # hlavní část
        self.main = QWidget()
        m = QVBoxLayout(self.main); m.setContentsMargins(16, 14, 16, 14); m.setSpacing(10)

        self.topbar = QWidget()
        t = QHBoxLayout(self.topbar); t.setContentsMargins(2, 0, 2, 0)
        self.np_logo = QLabel(); self.np_logo.setFixedSize(42, 42)
        t.addWidget(self.np_logo)
        tv = QVBoxLayout(); tv.setSpacing(0)
        self.np_title = QLabel("Vyberte kanál"); self.np_title.setObjectName("Title")
        self.np_sub = QLabel("Klikněte na kanál v seznamu vlevo"); self.np_sub.setObjectName("Sub")
        tv.addWidget(self.np_title); tv.addWidget(self.np_sub)
        t.addLayout(tv, 1)
        self.rec_label = QLabel(""); self.rec_label.setObjectName("Rec")
        t.addWidget(self.rec_label)
        m.addWidget(self.topbar)

        self.video = QVideoWidget()
        self.video.setMouseTracking(True)
        self.video.installEventFilter(self)
        self.player.setVideoOutput(self.video)
        m.addWidget(self.video, 1)

        self.status = QLabel("Připraveno"); self.status.setObjectName("Sub")
        self.status.setWordWrap(True)
        m.addWidget(self.status)

        # nahrávací lišta
        self.rec_panel = QFrame(); self.rec_panel.setObjectName("Card")
        rp = QHBoxLayout(self.rec_panel); rp.setContentsMargins(12, 6, 12, 6)
        rp.addWidget(QLabel("Nahrávání"))
        self.cb_mode = QComboBox()
        for md in self.modes:
            self.cb_mode.addItem(MODE_LABELS[md], md)
        self.cb_mode.setCurrentIndex(max(self.cb_mode.findData(self.cfg["rec_mode"]), 0))
        self.cb_mode.currentIndexChanged.connect(self.on_rec_settings)
        self.cb_q = QComboBox(); self.cb_q.addItems(list(QUALITY)); self.cb_q.setCurrentText(self.cfg["rec_quality"])
        self.cb_q.currentIndexChanged.connect(self.on_rec_settings)
        rp.addWidget(self.cb_mode, 1); rp.addWidget(self.cb_q)
        if not self.ffmpeg:
            w = QLabel("ffmpeg nenalezen"); w.setStyleSheet("color:#f59e0b;"); rp.addWidget(w)
        m.addWidget(self.rec_panel)

        # ovládání
        self.controls = QFrame(); self.controls.setObjectName("Card")
        c = QHBoxLayout(self.controls); c.setContentsMargins(12, 8, 12, 8); c.setSpacing(8)
        self.btn_prev = self.mkbtn("⏮", self.prev_channel, "Předchozí kanál (P)", "Icon")
        self.btn_play = self.mkbtn("⏸", self.toggle_play, "Přehrát / pauza (mezerník)", "Primary")
        self.btn_play.setMinimumWidth(54)
        self.btn_next = self.mkbtn("⏭", self.next_channel, "Další kanál (N)", "Icon")
        self.btn_rec = self.mkbtn("🔴 Nahrát", self.toggle_recording, "Nahrávat (Ctrl+R)")
        self.btn_shot = self.mkbtn("📷", self.screenshot, "Snímek obrazovky (S)", "Icon")
        self.btn_fav = self.mkbtn("☆", self.toggle_current_fav, "Oblíbený (Ctrl+D)", "Icon")
        for b in (self.btn_prev, self.btn_play, self.btn_next, self.btn_rec, self.btn_shot, self.btn_fav):
            c.addWidget(b)
        c.addStretch()
        self.btn_mute = self.mkbtn("🔊", self.toggle_mute, "Ztlumit (M)", "Icon")
        self.vol = QSlider(Qt.Orientation.Horizontal); self.vol.setRange(0, 100)
        self.vol.setValue(self.cfg["volume"]); self.vol.setFixedWidth(120)
        self.vol.valueChanged.connect(self.set_volume)
        self.vol_label = QLabel("%d%%" % self.cfg["volume"]); self.vol_label.setFixedWidth(38)
        c.addWidget(self.btn_mute); c.addWidget(self.vol); c.addWidget(self.vol_label)
        more = self.mkbtn("⋯", None, "Další možnosti", "Icon")
        self.more_menu = QMenu(self)
        self.more_menu.addAction("🎞  Nahrávky…", self.open_recordings)
        self.more_menu.addAction("⏰  Plánované nahrávání…", self.open_schedule)
        sm = self.more_menu.addMenu("😴  Časovač vypnutí")
        for mins in (0, 15, 30, 60, 90, 120):
            sm.addAction("Vypnuto" if mins == 0 else "%d min" % mins, lambda mm=mins: self.set_sleep(mm))
        self.act_top = QAction("📌  Vždy nahoře", self, checkable=True)
        self.act_top.setChecked(self.cfg["always_on_top"]); self.act_top.triggered.connect(self.set_on_top)
        self.more_menu.addAction(self.act_top)
        self.more_menu.addAction("🖥  Otevřít v externím přehrávači", self.open_external)
        self.more_menu.addAction("📤  Exportovat oblíbené (M3U)…", self.export_favs)
        self.more_menu.addSeparator()
        self.more_menu.addAction("⚙  Nastavení…", self.open_settings)
        self.more_menu.addAction("ℹ  O aplikaci", self.about)
        more.setMenu(self.more_menu)
        c.addWidget(more)
        self.btn_fs = self.mkbtn("⛶", self.toggle_fs, "Celá obrazovka (F)", "Icon")
        c.addWidget(self.btn_fs)
        m.addWidget(self.controls)
        h.addWidget(self.main, 1)
        self.update_mute_icon()

    def fill_sources(self):
        cur = self.src.currentText() if self.src.count() else self.cfg["source"]
        self.src.blockSignals(True)
        self.src.clear()
        self.src.addItems(list(COUNTRIES) + list(EXTRA) + [SRC_CUSTOM + p["name"] for p in self.cfg["playlists"]])
        i = self.src.findText(cur)
        self.src.setCurrentIndex(max(i, 0))
        self.src.blockSignals(False)

    def apply_theme(self):
        QApplication.instance().setStyleSheet(build_style(self.cfg["theme"], self.cfg["accent"]))

    def setup_shortcuts(self):
        def sc(key, fn):
            q = QShortcut(QKeySequence(key), self); q.activated.connect(fn)
        sc("F", self.toggle_fs); sc("F11", self.toggle_fs); sc("Esc", self.exit_fs)
        sc("Space", self.toggle_play); sc("M", self.toggle_mute)
        sc("N", self.next_channel); sc("P", self.prev_channel)
        sc("S", self.screenshot); sc("Ctrl+R", self.toggle_recording)
        sc("Ctrl+D", self.toggle_current_fav); sc("Ctrl+F", lambda: self.search.setFocus())
        sc("Ctrl+Up", lambda: self.vol.setValue(self.vol.value() + 5))
        sc("Ctrl+Down", lambda: self.vol.setValue(self.vol.value() - 5))
        sc("T", lambda: self.act_top.trigger()); sc("Ctrl+Q", self.close)
        sc("Return", self.play_selected); sc("Enter", self.play_selected)

    # ---------- zdroje / načítání
    def source_url(self, label):
        if label in EXTRA:
            return EXTRA[label]
        if label in COUNTRIES:
            return BASE % COUNTRIES[label]
        for p in self.cfg["playlists"]:
            if SRC_CUSTOM + p["name"] == label:
                return p["url"]
        return None

    def on_source(self, label):
        self.cfg["source"] = label
        self.cfg.save()
        self.load(label)

    def load(self, label):
        url = self.source_url(label)
        if not url:
            return
        self.set_status("Načítám seznam '%s'…" % label)
        if self.loader is not None:
            try:
                self.loader.done.disconnect(self.loaded)
            except TypeError:
                pass
            self.old_loaders.append(self.loader)
        self.old_loaders = [t for t in self.old_loaders if t.isRunning()]
        self.loader = Loader(label, url)
        self.loader.done.connect(self.loaded)
        self.loader.start()

    def loaded(self, chans, label, ok):
        self.channels = chans
        if ok and chans:
            self.set_status("Načteno %d kanálů" % len(chans))
        else:
            self.set_status("⚠️ Nepodařilo se načíst: %s" % label)
        for ch in chans:
            if ch["url"] in self.cfg["favorites"]:
                self.cfg["favorites"][ch["url"]].update(name=ch["name"], group=ch["group"], logo=ch["logo"])
        self.rebuild_groups()
        self.refilter()
        if self.cfg["autoplay_last"] and not self.current and self.cfg["last_channel"]:
            self.play_channel(self.cfg["last_channel"])

    def add_playlist_url(self):
        name, ok = QInputDialog.getText(self, "Nový seznam", "Název:")
        if not ok or not name.strip():
            return
        url, ok = QInputDialog.getText(self, "Nový seznam", "URL M3U:")
        if ok and url.strip():
            self.cfg["playlists"].append({"name": name.strip(), "url": url.strip()})
            self.cfg.save(); self.fill_sources()
            self.src.setCurrentText(SRC_CUSTOM + name.strip())

    def add_playlist_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Soubor M3U", os.path.expanduser("~"),
                                              "Playlisty (*.m3u *.m3u8);;Vše (*)")
        if path:
            name = os.path.splitext(os.path.basename(path))[0]
            self.cfg["playlists"].append({"name": name, "url": path})
            self.cfg.save(); self.fill_sources()
            self.src.setCurrentText(SRC_CUSTOM + name)

    def remove_playlist(self):
        label = self.src.currentText()
        if not label.startswith(SRC_CUSTOM):
            self.set_status("Vestavěné seznamy nelze odebrat.")
            return
        self.cfg["playlists"] = [p for p in self.cfg["playlists"] if SRC_CUSTOM + p["name"] != label]
        self.cfg.save(); self.fill_sources(); self.load(self.src.currentText())

    # ---------- seznam kanálů
    def pool(self):
        if self.tab == "fav":
            return list(self.cfg["favorites"].values())
        if self.tab == "recent":
            return self.cfg["recent"]
        return self.channels

    def set_tab(self, key):
        self.tab = key
        self.rebuild_groups()
        self.refilter()

    def rebuild_groups(self):
        groups = sorted({c["group"] for c in self.pool()})
        prev = self.group_cb.currentData()
        self.group_cb.blockSignals(True)
        self.group_cb.clear()
        self.group_cb.addItem("Všechny skupiny", None)
        for g in groups:
            self.group_cb.addItem(g, g)
        i = self.group_cb.findData(prev)
        self.group_cb.setCurrentIndex(max(i, 0))
        self.group_cb.blockSignals(False)

    def refilter(self, *_):
        q = self.search.text().lower().strip()
        g = self.group_cb.currentData()
        favs = self.cfg["favorites"]
        cur_url = self.current["url"] if self.current else None
        self.lst.setUpdatesEnabled(False)
        self.lst.clear()
        n = 0
        for ch in self.pool():
            if g and ch["group"] != g:
                continue
            if q and q not in ch["name"].lower() and q not in ch["group"].lower():
                continue
            star = "★ " if ch["url"] in favs else ""
            it = QListWidgetItem("%s%s\n%s" % (star, ch["name"], ch["group"]))
            it.setData(Qt.ItemDataRole.UserRole, ch)
            self.set_item_icon(it, ch)
            self.lst.addItem(it)
            if ch["url"] == cur_url:
                self.lst.setCurrentItem(it)
            n += 1
        self.lst.setUpdatesEnabled(True)
        self.count.setText("%d kanálů" % n)

    def set_item_icon(self, it, ch):
        logo = ch.get("logo")
        if not logo:
            return
        p = LogoWorker.path_for(logo)
        if os.path.exists(p):
            pm = QPixmap(p)
            if not pm.isNull():
                it.setIcon(QIcon(pm.scaled(38, 38, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation)))
                return
        self.logos.request(logo)

    def on_logo(self, url, path):
        pm = QPixmap(path)
        if pm.isNull():
            return
        ic = QIcon(pm.scaled(38, 38, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        for i in range(self.lst.count()):
            it = self.lst.item(i)
            if it.data(Qt.ItemDataRole.UserRole).get("logo") == url:
                it.setIcon(ic)
        if self.current and self.current.get("logo") == url:
            self.np_logo.setPixmap(pm.scaled(42, 42, Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation))

    def on_item_clicked(self, it):
        if it:
            self.play_channel(it.data(Qt.ItemDataRole.UserRole))

    def play_selected(self):
        if isinstance(self.focusWidget(), QLineEdit) and not self.lst.currentItem():
            return
        it = self.lst.currentItem()
        if it:
            self.on_item_clicked(it)

    def step_channel(self, d):
        n = self.lst.count()
        if not n:
            return
        r = (self.lst.currentRow() + d) % n if self.lst.currentRow() >= 0 else 0
        self.lst.setCurrentRow(r)
        self.on_item_clicked(self.lst.item(r))

    def next_channel(self): self.step_channel(1)
    def prev_channel(self): self.step_channel(-1)

    # ---------- přehrávání
    def play_channel(self, ch):
        if not ch:
            return
        self.current = ch
        self.retries = 0
        self.player.setSource(QUrl(ch["url"]))
        self.player.play()
        self.np_title.setText(ch["name"])
        self.np_sub.setText(ch["group"])
        self.np_logo.clear()
        if ch.get("logo"):
            p = LogoWorker.path_for(ch["logo"])
            if os.path.exists(p):
                pm = QPixmap(p)
                if not pm.isNull():
                    self.np_logo.setPixmap(pm.scaled(42, 42, Qt.AspectRatioMode.KeepAspectRatio,
                                                     Qt.TransformationMode.SmoothTransformation))
            else:
                self.logos.request(ch["logo"])
        rec = [c for c in self.cfg["recent"] if c["url"] != ch["url"]]
        self.cfg["recent"] = [dict(ch)] + rec[:29]
        self.cfg["last_channel"] = dict(ch)
        self.cfg.save()
        self.setWindowTitle("%s – %s" % (ch["name"], APP_NAME))
        self.set_status("▶ Přehrávám: %s" % ch["name"])
        self.update_fav_button()
        if self.tab == "recent":
            self.refilter()

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        elif self.current:
            self.player.play()

    def on_state(self, st):
        self.btn_play.setText("⏸" if st == QMediaPlayer.PlaybackState.PlayingState else "▶")
        if st == QMediaPlayer.PlaybackState.PlayingState:
            self.retries = 0

    def on_media_status(self, st):
        M = QMediaPlayer.MediaStatus
        if st in (M.LoadingMedia, M.StalledMedia, M.BufferingMedia) and self.current:
            self.set_status("⏳ Načítám / buffer: %s" % self.current["name"])
        elif st in (M.BufferedMedia, M.LoadedMedia) and self.current:
            self.set_status("▶ Přehrávám: %s" % self.current["name"])

    def on_player_error(self, error, message):
        if not self.current:
            return
        if self.cfg["auto_reconnect"] and self.retries < 3:
            self.retries += 1
            self.set_status("⚠️ Chyba (%s) – pokus o obnovení %d/3…" % (message or "stream", self.retries))
            ch = self.current
            QTimer.singleShot(3000, lambda: self.reconnect(ch))
        else:
            self.set_status("⚠️ Chyba přehrávání: %s" % (message or "neznámá"))

    def reconnect(self, ch):
        if self.current and self.current["url"] == ch["url"]:
            self.player.setSource(QUrl(ch["url"]))
            self.player.play()

    def set_volume(self, v):
        self.audio.setVolume(v / 100)
        self.vol_label.setText("%d%%" % v)
        self.cfg["volume"] = v
        if v > 0 and self.audio.isMuted():
            self.toggle_mute()
        self.update_mute_icon()

    def toggle_mute(self):
        self.audio.setMuted(not self.audio.isMuted())
        self.cfg["muted"] = self.audio.isMuted()
        self.update_mute_icon()

    def update_mute_icon(self):
        v = self.vol.value()
        self.btn_mute.setText("🔇" if self.audio.isMuted() or v == 0 else "🔉" if v < 50 else "🔊")

    def set_status(self, text):
        self.status.setText(text)

    def screenshot(self):
        img = self.video.videoSink().videoFrame().toImage()
        if img.isNull():
            self.set_status("⚠️ Není co fotit – nejdřív pusťte kanál.")
            return
        os.makedirs(SHOT_DIR, exist_ok=True)
        name = re.sub(r"[\W_]+", "_", self.current["name"]) if self.current else "tv"
        p = os.path.join(SHOT_DIR, "%s_%s.png" % (name, time.strftime("%Y%m%d_%H%M%S")))
        img.save(p)
        self.set_status("📷 Snímek uložen: %s" % p)

    # ---------- oblíbené
    def update_fav_button(self):
        on = bool(self.current and self.current["url"] in self.cfg["favorites"])
        self.btn_fav.setText("★" if on else "☆")
        self.btn_fav.setChecked(on)

    def toggle_fav(self, ch):
        u = ch["url"]
        favs = self.cfg["favorites"]
        if u in favs:
            del favs[u]
        else:
            favs[u] = {"name": ch["name"], "url": u, "group": ch["group"], "logo": ch.get("logo", "")}
        self.cfg.save()
        self.refilter()
        self.update_fav_button()

    def toggle_current_fav(self):
        if self.current:
            self.toggle_fav(self.current)

    def export_favs(self):
        favs = list(self.cfg["favorites"].values())
        if not favs:
            self.set_status("Nemáte žádné oblíbené kanály.")
            return
        p, _ = QFileDialog.getSaveFileName(self, "Exportovat oblíbené", os.path.expanduser("~/oblibene.m3u"), "M3U (*.m3u)")
        if p:
            with open(p, "w", encoding="utf-8") as f:
                f.write("#EXTM3U\n")
                for c in favs:
                    f.write('#EXTINF:-1 tvg-logo="%s" group-title="%s",%s\n%s\n' %
                            (c.get("logo", ""), c["group"], c["name"], c["url"]))
            self.set_status("Exportováno %d kanálů do %s" % (len(favs), p))

    def show_context_menu(self, pos):
        it = self.lst.itemAt(pos)
        if not it:
            return
        ch = it.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        a_play = menu.addAction("▶ Přehrát")
        a_fav = menu.addAction("Odebrat z oblíbených" if ch["url"] in self.cfg["favorites"] else "★ Přidat do oblíbených")
        a_rec = menu.addAction("🔴 Nahrát tento kanál")
        a_sched = menu.addAction("⏰ Naplánovat nahrávání…")
        a_copy = menu.addAction("Kopírovat URL streamu")
        a_ext = menu.addAction("Otevřít v externím přehrávači")
        a = menu.exec(self.lst.mapToGlobal(pos))
        if a == a_play: self.play_channel(ch)
        elif a == a_fav: self.toggle_fav(ch)
        elif a == a_rec: self.start_recording(ch)
        elif a == a_sched: self.open_schedule(ch)
        elif a == a_copy:
            QApplication.clipboard().setText(ch["url"]); self.set_status("Zkopírováno: %s" % ch["name"])
        elif a == a_ext: self.open_external(ch)

    # ---------- nahrávání
    def on_rec_settings(self, *_):
        self.cfg["rec_mode"] = self.cb_mode.currentData()
        self.cfg["rec_quality"] = self.cb_q.currentText()
        self.cfg.save()

    def toggle_recording(self):
        if self.recorder and self.recorder.isRunning():
            self.stop_recording()
        elif self.current:
            self.start_recording(self.current)
        else:
            self.set_status("⚠️ Nejprve vyberte kanál.")

    def start_recording(self, ch, minutes=None):
        if self.recorder and self.recorder.isRunning():
            self.set_status("⚠️ Už se nahrává – nejdřív zastavte aktuální nahrávání.")
            return
        mode = self.cb_mode.currentData()
        qp = QUALITY[self.cb_q.currentText()]
        ext = "ts" if mode == MODE_COPY else "mkv"
        safe = re.sub(r"[\W_]+", "_", ch["name"]).strip("_") or "kanal"
        suffix = "" if mode == MODE_COPY else "_h265"
        path = os.path.join(self.cfg["rec_dir"], "%s_%s%s.%s" % (safe, time.strftime("%Y%m%d_%H%M%S"), suffix, ext))
        self.recorder = RecorderThread(ch["url"], path, mode, qp, self.ffmpeg)
        self.recorder.status_signal.connect(self.on_recorder_status)
        self.recorder.start()
        self.rec_channel = ch
        self.rec_start = time.time()
        self.rec_deadline = time.time() + minutes * 60 if minutes else None
        self.rec_timer.start(1000)
        self.rec_panel.setEnabled(False)
        self.btn_rec.setText("⏹ Zastavit")
        self.btn_rec.setObjectName("RecOn"); self.restyle(self.btn_rec)
        self.set_status("🔴 Nahrávám %s (%s) → %s" % (ch["name"], MODE_LABELS[mode], path))

    def restyle(self, w):
        w.style().unpolish(w); w.style().polish(w)

    def reset_rec_ui(self):
        self.rec_timer.stop()
        self.rec_panel.setEnabled(True)
        self.rec_label.setText("")
        self.btn_rec.setText("🔴 Nahrát")
        self.btn_rec.setObjectName(""); self.restyle(self.btn_rec)
        self.rec_deadline = None

    def stop_recording(self):
        if self.recorder:
            self.recorder.stop()
            self.recorder.wait(12000)
            self.recorder = None
        self.reset_rec_ui()
        self.set_status("✅ Nahrávání ukončeno. Uloženo do: %s" % self.cfg["rec_dir"])

    def tick_rec(self):
        e = int(time.time() - self.rec_start)
        m, s = divmod(e, 60); h, m = divmod(m, 60)
        t = "%02d:%02d:%02d" % (h, m, s)
        self.btn_rec.setText("⏹ REC %s" % t)
        blink = "●" if e % 2 == 0 else "○"
        self.rec_label.setText("%s REC %s" % (blink, t))
        if self.rec_deadline and time.time() >= self.rec_deadline:
            self.stop_recording()

    def on_recorder_status(self, msg):
        if self.recorder and not self.recorder.isRunning():
            self.recorder = None
        self.reset_rec_ui()
        self.set_status(msg)

    def check_schedule(self):
        now = datetime.now()
        due = [s for s in self.cfg["schedules"] if datetime.fromisoformat(s["start"]) <= now]
        if not due:
            return
        keep = [s for s in self.cfg["schedules"] if s not in due]
        self.cfg["schedules"] = keep
        self.cfg.save()
        for s in due:
            end = datetime.fromisoformat(s["start"]).timestamp() + s["minutes"] * 60
            remain = (end - time.time()) / 60
            if remain <= 0.5:
                continue
            if self.recorder and self.recorder.isRunning():
                self.set_status("⚠️ Plánovaná nahrávka '%s' přeskočena – běží jiná." % s["name"])
                continue
            self.start_recording({"name": s["name"], "url": s["url"], "group": "", "logo": ""}, remain)
            break

    # ---------- dialogy / menu
    def open_settings(self):
        d = SettingsDialog(self.cfg, self)
        if d.exec():
            d.apply(); self.cfg.save(); self.apply_theme()

    def open_recordings(self):
        RecordingsDialog(self.cfg["rec_dir"], self).exec()

    def open_schedule(self, ch=None):
        ch = ch if isinstance(ch, dict) else self.current
        ScheduleDialog(self.cfg, ch, self).exec()

    def set_sleep(self, mins):
        self.sleep_timer.stop()
        if mins:
            self.sleep_timer.start(mins * 60000)
            self.set_status("😴 Přehrávání se zastaví za %d min." % mins)
        else:
            self.set_status("Časovač vypnutí zrušen.")

    def on_sleep(self):
        self.player.stop()
        self.set_status("😴 Přehrávání zastaveno časovačem.")

    def set_on_top(self, on):
        self.cfg["always_on_top"] = bool(on)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, bool(on))
        self.show()

    def open_external(self, ch=None):
        ch = ch if isinstance(ch, dict) else self.current
        if not ch:
            return
        for exe in ("mpv", "vlc"):
            p = shutil.which(exe)
            if p:
                subprocess.Popen([p, ch["url"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
        self.set_status("Nenalezen mpv ani vlc.")

    def about(self):
        QMessageBox.about(self, APP_NAME, "<b>%s %s</b><br>IPTV přehrávač v PyQt6.<br><br>"
                          "Zkratky: F celá obrazovka, Mezerník pauza, M ztlumit, N/P další/předchozí, "
                          "S snímek, Ctrl+R nahrávat, Ctrl+D oblíbený, Ctrl+↑/↓ hlasitost, T vždy nahoře." %
                          (APP_NAME, VERSION))

    # ---------- fullscreen
    def is_fs(self):
        return self.isFullScreen()

    def set_fullscreen(self, on):
        for w in (self.sidebar, self.topbar, self.rec_panel, self.status):
            w.setVisible(not on)
        mg = (0, 0, 0, 0) if on else (16, 14, 16, 14)
        self.main.layout().setContentsMargins(*mg)
        if on:
            self.showFullScreen(); self.hide_timer.start(2500)
        else:
            self.showNormal(); self.controls.show(); self.hide_hint = None
            self.video.unsetCursor(); self.hide_timer.stop()
        self.controls.setVisible(True)

    def toggle_fs(self):
        self.set_fullscreen(not self.isFullScreen())

    def exit_fs(self):
        if self.isFullScreen():
            self.set_fullscreen(False)

    def hide_controls(self):
        if self.isFullScreen():
            self.controls.hide()
            self.video.setCursor(Qt.CursorShape.BlankCursor)

    def eventFilter(self, obj, ev):
        if obj is self.video:
            t = ev.type()
            if t == QEvent.Type.MouseMove and self.isFullScreen():
                self.controls.show(); self.video.unsetCursor(); self.hide_timer.start(2500)
            elif t == QEvent.Type.MouseButtonDblClick:
                self.toggle_fs(); return True
            elif t == QEvent.Type.Wheel:
                self.vol.setValue(self.vol.value() + (5 if ev.angleDelta().y() > 0 else -5)); return True
        return super().eventFilter(obj, ev)

    def closeEvent(self, event):
        if self.recorder and self.recorder.isRunning():
            self.stop_recording()
        self.cfg["geometry"] = bytes(self.saveGeometry().toHex()).decode()
        self.cfg.save()
        self.player.stop()
        self.logos.stop()
        for t in ([self.loader] if self.loader else []) + self.old_loaders + [self.logos]:
            t.wait(2000)
        event.accept()


def app_icon():
    ic = QIcon.fromTheme(APP_ID)
    if not ic.isNull():
        return ic
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, "tvwatch.png"), "/usr/share/icons/hicolor/256x256/apps/tvwatch.png"):
        if os.path.exists(p):
            return QIcon(p)
    return QIcon()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(app_icon())
    w = Win()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
