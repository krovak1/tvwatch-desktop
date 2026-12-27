import sys
import os
import faulthandler
import re
import json
import math
import time
import shutil
import logging
import subprocess
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler

from PyQt6.QtCore import (Qt, QTimer, QUrl, QEvent, QSize, QByteArray, pyqtSignal)
from PyQt6.QtGui import QIcon, QPixmap, QShortcut, QKeySequence, QAction, QBrush, QColor, QCursor
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QListWidget, QListWidgetItem, QLineEdit, QComboBox,
    QVBoxLayout, QHBoxLayout, QGridLayout, QSlider, QPushButton, QLabel, QMenu, QFrame,
    QFileDialog, QInputDialog, QMessageBox, QButtonGroup, QAbstractItemView, QSystemTrayIcon,
    QProgressBar, QStackedWidget, QAbstractButton
)
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaMetaData
from PyQt6.QtMultimediaWidgets import QVideoWidget

from .config import (APP_ID, APP_NAME, VERSION, IS_WIN, Config, set_autostart, BASE, COUNTRIES, EXTRA,
                     EPG_DEFAULTS, SRC_CUSTOM, SHOT_DIR, TS_DIR, CACHE_DIR, LOG_FILE, HEALTH_FILE, HOME)
from .i18n import T, set_lang
from .style import build_style
from .icons import icon, tint, render
from .widgets import ChannelDelegate, NavButton, Elided, HostPage, channel_tile
from .hub import SourceHub
from .sourcesui import SourcesDialog, FilterDialog, CountryDialog, sort_options
from . import sources as S
from .config import THEMES, ACCENTS, THEME_ORDER, accent_color
from .m3u import merge_duplicates
from .epg import EpgData
from . import media
from .media import MODE_COPY
from . import recopts
from .epgview import EpgPage
from .homepage import HomePage
from .recui import RecordingsPage, RecordDialog
from .workers import load_health, Loader, LogoWorker, EpgWorker, HealthWorker, FfmpegJob, DirectJob, ModeProbe
from .dialogs import SettingsDialog, ScheduleDialog
from .remote import RemoteServer
from .syncapp import SyncApp
from . import bridge, cloud, home

log = logging.getLogger("tvwatch")
UR = Qt.ItemDataRole.UserRole


def mode_label(m):
    return media.encoder_label(m)


def app_icon():
    ic = QIcon.fromTheme(APP_ID)
    if not ic.isNull():
        return ic
    here = os.path.dirname(os.path.abspath(__file__))
    dirs = [os.path.join(here, ".."), here, "/usr/share/icons/hicolor/256x256/apps"]
    if getattr(sys, "frozen", False):
        dirs = [getattr(sys, "_MEIPASS", ""), os.path.dirname(sys.executable)] + dirs
    for d in dirs:
        for n in ("tvwatch.png", "tvwatch.ico"):
            p = os.path.join(d, n)
            if os.path.exists(p):
                return QIcon(p)
    return QIcon()


def brand_pixmap(size):
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(here, "tvwatch.svg"), encoding="utf-8") as f:
            return render(f.read(), size)
    except OSError:
        return app_icon().pixmap(size, size)


HOME_PAGE = 5


class Rec:
    def __init__(self, ch, job, start, deadline, path, title="", opts=None):
        self.opts = opts or recopts.full()
        self.ch, self.job, self.start, self.deadline, self.path, self.title = ch, job, start, deadline, path, title
        self.job_id, self.tries, self.url_idx = "", 0, 0         # požadavek z jiného zařízení, pokusy o navázání po výpadku


class Win(QMainWindow):
    vod_ready = pyqtSignal(str, str, str)

    def __init__(self):
        super().__init__()
        self.cfg = Config()
        set_lang(self.cfg["lang"])
        self.setWindowTitle("%s %s" % (APP_NAME, VERSION))
        self.setWindowIcon(app_icon())
        self.resize(1560, 920)
        self.setMinimumSize(1240, 700)

        self.raw_channels, self.channels = [], []
        self.header_epg = []
        self.epg = EpgData()
        self._eid_map = None
        self.health, self.health_ts = load_health()
        self.hub = SourceHub(self.cfg)
        self.hub.progress.connect(self.on_hub_progress)
        self.hub.finished.connect(self.on_hub_finished)
        self._auto_done = False
        self._health_after = False
        self.loader, self.old_loaders = None, []
        self.epg_worker = None
        self.health_worker = None
        self.probe = None
        self.current = None
        self.urls, self.url_idx = [], 0
        self.tab = "all"
        self.retries = 0              # pokusy o obnovení od posledního úspěšného přehrávání
        self.want_play = False        # uživatel chce, aby kanál hrál (ne pauza / zastaveno)
        self._recovering = False
        self._frames = 0; self._frames_seen = 0
        self._last_frame = time.time(); self._good_since = 0.0; self._last_pos_ms = -1
        self.closing_paths = set()    # soubory, které se ještě dopisují
        self.vod, self._vod_pos, self._vod_saved = None, 0, 0.0      # přehrávaná nahrávka ze serveru
        self._closing_jobs = []       # nahrávání a timeshift, které se ještě ukládají
        self._epg_again = False
        self.recs = []
        self._disk_warned = False
        self._tick_n = 0
        self.ts_job, self.ts_active = None, False
        self.mini = False
        self._normal_geo = None
        self._quitting = False
        self.tray = None
        self._ni_cache = {}
        self._logo_cache = {}
        self._icon_cache = {}          # logo URL -> QIcon (zmenšená ikona se vytvoří jen jednou)
        self._logo_pending = set()
        self._logo_timer = QTimer(self); self._logo_timer.setSingleShot(True); self._logo_timer.timeout.connect(self.apply_logos)
        self._search_timer = QTimer(self); self._search_timer.setSingleShot(True); self._search_timer.timeout.connect(self.refilter)
        self._last_move = time.time()
        self._last_pos = None
        self._prev_page = 0
        self._search_act = None
        self.delegate = None

        self.ffmpeg = media.find_ffmpeg(self.cfg["ffmpeg_path"])
        self.modes = [MODE_COPY]

        self.player = QMediaPlayer()
        self.audio = QAudioOutput()
        self.player.setAudioOutput(self.audio)
        self.audio.setVolume(self.cfg["volume"] / 100)
        self.audio.setMuted(self.cfg["muted"])
        self.remote_init()
        self.player.errorOccurred.connect(self.on_player_error)
        self.player.playbackStateChanged.connect(self.on_state)
        self.player.mediaStatusChanged.connect(self.on_media_status)
        self.player.positionChanged.connect(self.on_position)
        self.player.durationChanged.connect(self.on_duration)

        self._recover_timer = QTimer(self); self._recover_timer.setSingleShot(True); self._recover_timer.timeout.connect(self._do_recover)
        self._watch = QTimer(self); self._watch.timeout.connect(self.watch_stream); self._watch.start(1000)
        self.logos = LogoWorker()
        self.logos.ready.connect(self.on_logo)
        self.logos.start()

        self.rec_timer = QTimer(self); self.rec_timer.timeout.connect(self.tick_rec)
        self.sched_timer = QTimer(self); self.sched_timer.timeout.connect(self.check_schedule); self.sched_timer.start(10000)
        self.hide_timer = QTimer(self); self.hide_timer.setSingleShot(True); self.hide_timer.timeout.connect(self.hide_controls)
        self.sleep_timer = QTimer(self); self.sleep_timer.setSingleShot(True); self.sleep_timer.timeout.connect(self.on_sleep)
        self.epg_timer = QTimer(self); self.epg_timer.timeout.connect(self.update_epg_now); self.epg_timer.start(30000)
        self.epg_refresh_timer = QTimer(self); self.epg_refresh_timer.timeout.connect(lambda: self.refresh_epg()); self.epg_refresh_timer.start(3 * 3600 * 1000)
        self.ts_poll = QTimer(self); self.ts_poll.timeout.connect(self.poll_timeshift)
        self.stats_timer = QTimer(self); self.stats_timer.timeout.connect(self.update_stats)
        self.ui_timer = QTimer(self); self.ui_timer.timeout.connect(self.poll_ui); self.ui_timer.start(200)

        self._vod_last = 0
        self._drops = []
        self.vod_ready.connect(self.on_vod_ready)
        self.build_ui()
        self.apply_theme()
        self.setup_shortcuts()
        self.setup_tray()
        if self.cfg["geometry"]:
            self.restoreGeometry(QByteArray.fromHex(self.cfg["geometry"].encode()))
        if self.cfg["always_on_top"]:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        QTimer.singleShot(100, self.startup_load)
        self.start_probe()
        self.sync = SyncApp(self)
        self.sync.changed.connect(self.on_sync_changed)

    # ------------------------------------------------------------ detekce enkoderu
    def start_probe(self):
        self.ffmpeg = media.find_ffmpeg(self.cfg["ffmpeg_path"])
        if self.probe and self.probe.isRunning():
            return
        self.probe = ModeProbe(self.ffmpeg, self.cfg["gpu"])
        self.probe.done.connect(self.on_modes)
        self.probe.start()

    def on_modes(self, modes, notes):
        self.modes = modes
        o = self.cfg["rec_opts"]
        if o["encoder"] not in modes:
            o["encoder"] = "libx265" if "libx265" in modes else modes[0]
        self.mode_notes = notes
        if notes:
            log.info("Enkodery: %s", "; ".join(notes))
            self.set_status("ℹ " + notes[0])
        if not self.ffmpeg:
            self.set_status("ffmpeg nenalezen – dostupná jen kopie, bez timeshiftu.")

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

    def mkicon(self, name, slot=None, tip="", obj="Icon", white=False, size=20):
        b = self.mkbtn("", slot, tip, obj)
        b.setIconSize(QSize(size, size))
        self.set_btn_icon(b, name, white)
        return b

    def style_overlay(self):
        """V okně je ovládání součástí panelu přehrávače, na celé obrazovce plave tmavé přes video."""
        fs = bool(getattr(self, "_fs_on", False))
        for w in (self.controls, self.seek_row):
            w.setProperty("fs", fs)
            for x in [w] + w.findChildren(QWidget):
                x.style().unpolish(x); x.style().polish(x)
        self.video.setStyleSheet("background: #000;" if fs else "")

    def cur_theme(self):
        return THEMES.get(self.cfg["theme"], THEMES["Tmavý"])

    def cur_accent(self):
        return accent_color(self.cfg["theme"], self.cfg["accent"])

    def set_btn_icon(self, b, name, white=False, color=None):
        b.setProperty("_ic", (name, white, color))
        t = self.cur_theme()
        if b.objectName() == "Play":
            color = "#ffffff"
        col = color or ("#ffffff" if white and getattr(self, "_fs_on", False) else tint(name, t))
        b.setIcon(icon(name, col, b.iconSize().width() or 20))

    def refresh_icons(self):
        for b in self.findChildren(QPushButton):
            v = b.property("_ic")
            if v:
                self.set_btn_icon(b, *v)
        t = self.cur_theme()
        if getattr(self, "_search_act", None):
            self._search_act.setIcon(icon("search", tint("search", t), 18))
        self.delegate.set_theme(t, self.cur_accent())
        self.lst.viewport().update()
        self.page_epg.apply_theme(t, self.cur_accent())
        self.page_home.apply_theme(t, self.cur_accent(), bool(ACCENTS.get(self.cfg["accent"])))
        self.style_overlay()
        self.set_np_logo(self.current)
        self.idle_ic.setPixmap(icon("tv", t["dim"], 72).pixmap(72, 72))

    def row_info(self, ch):
        url = ch["url"]
        c = self._ni_cache.get(url)
        if c is None:
            cur, _ = self.now_next(ch)
            c = self._ni_cache[url] = cur
        cur = c
        prog = None
        sub = self.grp(ch)
        if cur:
            sub = cur[2]
            prog = (time.time() - cur[0]) / max(1, cur[1] - cur[0])
        alts = ch.get("alts")
        return dict(fav=url in self.cfg["favorites"], dead=self.health.get(url) is False, sub=sub,
                    progress=prog, alts=(len(alts) + 1) if alts else 0)

    @staticmethod
    def clean(txt):
        return txt.lstrip("★🕘🔴⏹ ").strip()

    def _framed(self, w, m):
        """Vloží widget do obalu s okraji (karta „plave“ na pozadí jako ve Strážci)."""
        box = QWidget(); box.setObjectName("FrameBox")
        l = QVBoxLayout(box); l.setContentsMargins(*m); l.setSpacing(0)
        l.addWidget(w)
        box.setFixedWidth(w.maximumWidth() + m[0] + m[2])
        return box

    MARG = (24, 8, 24, 16)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit_controls()

    def fit_controls(self):
        """V úzkém okně zůstanou jen důležitá tlačítka, nic se nepřekrývá."""
        if not hasattr(self, "btn_fs"):
            return
        w = 9999 if getattr(self, "_fs_on", False) else self.width() - 212 - 376 - 80
        self.vol_label.setVisible(w > 660)
        self.live_lbl.setVisible(w > 660 and not self.ts_active and not self.vod)
        self.btn_shot.setVisible(w > 600); self.btn_recopt.setVisible(w > 600)

    def on_search_text(self, *_):
        if self.stack.currentIndex() != 0 and self.search.text():
            self.set_page(0)
        self._search_timer.start(180)          # až po dopsání, ne při každém písmenu

    def build_ui(self):
        root = QWidget(); root.setObjectName("Root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)

        # ---------------- levé menu (stejné jako AudioForge a NewsForge)
        self.nav = QWidget(); self.nav.setObjectName("Sidebar"); self.nav.setFixedWidth(212)
        self.nav.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        nv = QVBoxLayout(self.nav); nv.setContentsMargins(13, 18, 13, 12); nv.setSpacing(2)
        brand_row = QHBoxLayout()
        logo = QLabel(); logo.setPixmap(brand_pixmap(38))
        bt = QVBoxLayout(); bt.setSpacing(0)
        brand = QLabel(APP_NAME); brand.setObjectName("Brand")
        bsub = QLabel(T("televize a program")); bsub.setObjectName("BrandSub")
        bt.addWidget(brand); bt.addWidget(bsub)
        brand_row.addWidget(logo); brand_row.addSpacing(6); brand_row.addLayout(bt, 1)
        nv.addLayout(brand_row); nv.addSpacing(14)
        self.nav_group = QButtonGroup(self); self.nav_btns = []
        self.rec_label = QLabel(""); self.rec_label.setObjectName("Rec"); self.rec_label.hide()
        self.rec_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for i, (page, txt, ic) in enumerate(((HOME_PAGE, T("Domů"), "home"), (0, T("Televize"), "tv"), (1, T("Program"), "guide"), (2, T("Nahrávky"), "film"),
                                       (3, T("Zdroje"), "globe"), (4, T("Nastavení"), "settings"))):
            if page == 4:
                nv.addStretch(); nv.addWidget(self.rec_label); nv.addSpacing(6)
            b = NavButton(txt, ic)
            b.setToolTip("%s  (Ctrl+%d)" % (txt, i + 1))
            b.page = page
            b.clicked.connect(lambda _, k=page: self.set_page(k))
            self.nav_group.addButton(b); self.nav_btns.append(b); nv.addWidget(b)
        ver = QLabel("v" + VERSION); ver.setObjectName("Version")
        nv.addWidget(ver)
        h.addWidget(self.nav)
        right = QVBoxLayout(); right.setContentsMargins(0, 0, 0, 0); right.setSpacing(0)
        h.addLayout(right, 1)

        # ---------------- horní lišta: hledání, stav, nástroje
        self.headbar = QWidget()
        hv = QVBoxLayout(self.headbar); hv.setContentsMargins(24, 14, 24, 4); hv.setSpacing(6)
        row = QHBoxLayout(); row.setSpacing(8)
        self.search = QLineEdit(); self.search.setObjectName("Search")
        self._search_act = self.search.addAction(icon("search", "#8b93a7", 18), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setPlaceholderText(T("Hledat kanál"))
        self.search.setToolTip("Ctrl+F")
        self.search.setClearButtonEnabled(True); self.search.setFixedWidth(340); self.search.setMinimumHeight(36)
        self.search.textChanged.connect(self.on_search_text)
        row.addWidget(self.search)
        self.status = Elided(T("Připraveno")); self.status.setObjectName("Muted")
        row.addSpacing(8); row.addWidget(self.status, 1)
        self.btn_sources = self.mkbtn("", self.open_countries, T("Vyberte země, jejichž kanály chcete vidět"))
        self.btn_sources.setIconSize(QSize(18, 18)); self.set_btn_icon(self.btn_sources, "globe")
        self.btn_filter = self.mkbtn("", self.open_filters, T("Podrobné filtry"))
        self.btn_filter.setIconSize(QSize(18, 18)); self.set_btn_icon(self.btn_filter, "filter")
        self.btn_sort = self.mkicon("sort", self.sort_menu, T("Řazení kanálů"), "IconBox", size=21)
        self.btn_update = self.mkicon("refresh", self.update_sources, T("Aktualizovat zdroje a zkontrolovat funkčnost kanálů"), "IconBox", size=21)
        self.head_tools = [self.btn_sources, self.btn_filter, self.btn_sort]
        for b in self.head_tools + [self.btn_update]:
            row.addWidget(b)
        hv.addLayout(row)
        self.upd_bar = QProgressBar(); self.upd_bar.setTextVisible(False); self.upd_bar.setFixedHeight(3)
        sp = self.upd_bar.sizePolicy(); sp.setRetainSizeWhenHidden(True); self.upd_bar.setSizePolicy(sp); self.upd_bar.hide()
        hv.addWidget(self.upd_bar)
        right.addWidget(self.headbar)
        h = QHBoxLayout(); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        right.addLayout(h, 1)

        # ---------------- kanály
        self.sidebar = QWidget(); self.sidebar.setFixedWidth(352)
        s = QVBoxLayout(self.sidebar); s.setContentsMargins(0, 0, 0, 0); s.setSpacing(9)
        row = QHBoxLayout()
        t1 = QLabel(T("Televize")); t1.setObjectName("H1"); row.addWidget(t1); row.addStretch()
        self.count = QLabel(""); self.count.setObjectName("Muted"); row.addWidget(self.count)
        s.addLayout(row)
        tabs = QHBoxLayout(); tabs.setSpacing(6)
        self.tab_group = QButtonGroup(self)
        for key, text in (("all", T("Všechny")), ("fav", self.clean(T("★ Oblíbené"))), ("lists", T("Seznamy")), ("recent", self.clean(T("🕘 Nedávné")))):
            b = self.mkbtn(text, None, "", "Tab", True)
            b.setChecked(key == "all")
            b.clicked.connect(lambda _, k=key: self.set_tab(k))
            self.tab_group.addButton(b); tabs.addWidget(b)
        tabs.addStretch()
        s.addLayout(tabs)

        self.list_row = QWidget()
        lr = QHBoxLayout(self.list_row); lr.setContentsMargins(0, 0, 0, 0); lr.setSpacing(4)
        self.list_cb = QComboBox(); self.list_cb.currentIndexChanged.connect(self.on_list_changed)
        self.list_menu_btn = self.mkicon("more", None, T("Správa seznamů"), "IconBox")
        lm = QMenu(self)
        lm.addAction(T("Nový seznam…"), self.new_list)
        lm.addAction(T("Přejmenovat…"), self.rename_list)
        lm.addAction(T("Smazat seznam"), self.delete_list)
        lm.addSeparator()
        lm.addAction(T("Exportovat seznam do M3U…"), self.export_list)
        lm.addAction(T("Exportovat zobrazené kanály do M3U…"), self.export_visible)
        self.list_menu_btn.setMenu(lm)
        lr.addWidget(self.list_cb, 1); lr.addWidget(self.list_menu_btn)
        s.addWidget(self.list_row); self.list_row.hide()
        self.list_info = QLabel(""); self.list_info.setObjectName("Hint"); self.list_info.setWordWrap(True)
        s.addWidget(self.list_info); self.list_info.hide()
        self.group_cb = QComboBox(); self.group_cb.currentIndexChanged.connect(self.refilter)
        s.addWidget(self.group_cb)

        self.lst = QListWidget(); self.lst.setObjectName("Channels")
        self.lst.setIconSize(QSize(38, 38))
        self.delegate = ChannelDelegate(self.row_info, self.lst)
        self.lst.setItemDelegate(self.delegate)
        self.lst.setMouseTracking(True)
        self.lst.setUniformItemSizes(True)
        self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lst.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.lst.itemClicked.connect(self.on_item_clicked)
        self.lst.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.lst.customContextMenuRequested.connect(self.show_context_menu)
        self.lst.model().rowsMoved.connect(self.on_rows_moved)
        s.addWidget(self.lst, 1)
        self.upd_label = QLabel(""); self.upd_label.setObjectName("Hint"); self.upd_label.hide()
        s.addWidget(self.upd_label)
        self.sidebar_box = self._framed(self.sidebar, (24, 6, 0, 16)); h.addWidget(self.sidebar_box)

        # ---------------- hlavní oblast
        self.main = QWidget()
        self.mainv = QVBoxLayout(self.main); self.mainv.setContentsMargins(*self.MARG); self.mainv.setSpacing(8)

        self.stack = QStackedWidget()
        self.mainv.addWidget(self.stack, 1)

        # ---- stránka 0: přehrávač
        self.page_player = QWidget()
        pv = QVBoxLayout(self.page_player); pv.setContentsMargins(0, 0, 0, 0); pv.setSpacing(12)
        self.pv = pv
        self.stage = QFrame(); self.stage.setObjectName("Stage"); self.stage.setProperty("idle", True)
        self.stage_grid = QGridLayout(self.stage); self.stage_grid.setContentsMargins(0, 0, 0, 0)
        self.video = QVideoWidget()
        self.video.setMouseTracking(True)
        self.video.installEventFilter(self)
        self.player.setVideoOutput(self.video)
        self.video.videoSink().videoFrameChanged.connect(self.on_frame)
        self.stage_grid.addWidget(self.video, 0, 0)
        # než se něco pustí: karta místo černé plochy
        self.idle = QFrame(); self.idle.setObjectName("Idle")
        iv = QVBoxLayout(self.idle); iv.setSpacing(8); iv.addStretch()
        self.idle_ic = QLabel(); self.idle_ic.setAlignment(Qt.AlignmentFlag.AlignCenter); iv.addWidget(self.idle_ic)
        for txt, ob in ((T("Vyberte kanál"), "H2"), (T("Klikněte na kanál v seznamu vlevo"), "Muted")):
            l = QLabel(txt); l.setObjectName(ob); l.setAlignment(Qt.AlignmentFlag.AlignCenter); iv.addWidget(l)
        iv.addStretch()
        self.stage_grid.addWidget(self.idle, 0, 0); self.video.hide()
        self.fs_title = QLabel(""); self.fs_title.setObjectName("FsTitle"); self.fs_title.hide()
        self.stage_grid.addWidget(self.fs_title, 0, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        # panel přehrávače: co běží a ovládání
        self.deck = QFrame(); self.deck.setObjectName("Deck")
        self.deckv = QVBoxLayout(self.deck); self.deckv.setContentsMargins(16, 14, 16, 10); self.deckv.setSpacing(8)
        self.topbar = QWidget()
        t = QHBoxLayout(self.topbar); t.setContentsMargins(0, 0, 0, 0); t.setSpacing(14)
        self.np_logo = QLabel(); self.np_logo.setFixedSize(62, 62)
        self.np_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.addWidget(self.np_logo)
        tv = QVBoxLayout(); tv.setSpacing(3)
        n = QHBoxLayout()
        self.np_title = QLabel(T("Vyberte kanál")); self.np_title.setObjectName("Name")
        self.np_sub = QLabel(""); self.np_sub.setObjectName("Muted")
        n.addWidget(self.np_title); n.addSpacing(6); n.addWidget(self.np_sub); n.addStretch()
        tv.addLayout(n)
        self.epg_label = Elided(""); self.epg_label.setObjectName("Sub")
        tv.addWidget(self.epg_label)
        self.epg_bar = QProgressBar(); self.epg_bar.setRange(0, 1000); self.epg_bar.setTextVisible(False)
        self.epg_bar.setFixedHeight(5); self.epg_bar.hide()
        tv.addWidget(self.epg_bar)
        t.addLayout(tv, 1)
        self.deckv.addWidget(self.topbar)

        # ovládání jako překryv přes video
        self.controls_wrap = QWidget(); self.controls_wrap.setObjectName("OverlayWrap")
        cwl = QVBoxLayout(self.controls_wrap); cwl.setContentsMargins(0, 0, 0, 0); cwl.setSpacing(8)
        self.cwl = cwl
        self.seek_row = QFrame(); self.seek_row.setObjectName("OverlayBar")
        sr = QHBoxLayout(self.seek_row); sr.setContentsMargins(12, 6, 12, 6)
        self.btn_back = self.mkicon("back30", lambda: self.seek_rel(-30000), "-30 s", "Icon", True)
        self.btn_fwd = self.mkicon("fwd30", lambda: self.seek_rel(30000), "+30 s", "Icon", True)
        self.btn_live = self.mkbtn("● LIVE", self.go_live, "", "LiveBtn")
        self.seekbar = QSlider(Qt.Orientation.Horizontal)
        self.seekbar.sliderMoved.connect(lambda v: self.player.setPosition(v))
        for b in (self.btn_back, self.seekbar, self.btn_fwd, self.btn_live):
            sr.addWidget(b, 1 if b is self.seekbar else 0)
        self.seek_row.hide()
        cwl.addWidget(self.seek_row)

        self.controls = QFrame(); self.controls.setObjectName("OverlayBar")
        c = QHBoxLayout(self.controls); c.setContentsMargins(0, 0, 0, 0); c.setSpacing(4)
        self.controls_l = c
        self.btn_prev = self.mkicon("prev", self.prev_channel, T("Předchozí kanál (P)"), "Icon", True)
        self.btn_play = self.mkicon("play", self.toggle_play, T("Přehrát / pauza (mezerník)"), "Play", True, 22)
        self.btn_next = self.mkicon("next", self.next_channel, T("Další kanál (N)"), "Icon", True)
        c.addWidget(self.btn_prev); c.addWidget(self.btn_play); c.addWidget(self.btn_next)
        c.addSpacing(8)
        self.live_lbl = QLabel("● LIVE"); self.live_lbl.setObjectName("LiveTag")
        c.addWidget(self.live_lbl)
        c.addStretch()
        self.btn_mute = self.mkicon("vol", self.toggle_mute, T("Ztlumit (M)"), "Icon", True)
        self.vol = QSlider(Qt.Orientation.Horizontal); self.vol.setRange(0, 100)
        self.vol.setValue(self.cfg["volume"]); self.vol.setFixedWidth(100)
        self.vol.valueChanged.connect(self.set_volume)
        self.vol_label = QLabel("%d%%" % self.cfg["volume"]); self.vol_label.setFixedWidth(38)
        c.addWidget(self.btn_mute); c.addWidget(self.vol); c.addWidget(self.vol_label)
        c.addSpacing(8)
        self.btn_rec = self.mkbtn(self.clean(T("🔴 Nahrát")), self.toggle_recording, "Ctrl+R", "RecBtn")
        self.btn_rec.setIconSize(QSize(14, 14)); self.set_btn_icon(self.btn_rec, "rec", color="#ef4444")
        self.btn_recopt = self.mkicon("sliders", self.record_with_options, T("Nahrát s parametry…"), "Icon", True)
        self.btn_shot = self.mkicon("camera", self.screenshot, T("Snímek obrazovky (S)"), "Icon", True)
        self.btn_fav = self.mkicon("star", self.toggle_current_fav, T("Oblíbený (Ctrl+D)"), "Icon", True)
        self.btn_cc = self.mkicon("captions", None, T("Zvuková stopa a titulky"), "Icon", True)
        self.btn_cc.setMenu(self.build_track_menu())
        more = self.mkicon("more", None, T("Další možnosti"), "Icon", True)
        more.setMenu(self.build_more_menu())
        self.btn_fs = self.mkicon("fullscreen", self.toggle_fs, T("Celá obrazovka (F)"), "Icon", True)
        for b in (self.btn_rec, self.btn_recopt, self.btn_shot, self.btn_fav, self.btn_cc, more, self.btn_fs):
            c.addWidget(b)
        cwl.addWidget(self.controls)
        pv.addWidget(self.stage, 1)
        self.deckv.addWidget(self.controls_wrap)
        pv.addWidget(self.deck)
        self.stack.addWidget(self.page_player)

        # ---- stránka 1: program, stránka 2: nahrávky
        self.page_epg = EpgPage(self)
        self.page_epg.play_requested.connect(self.play_from_page)
        self.stack.addWidget(self.page_epg)
        self.page_rec = RecordingsPage(self)
        self.stack.addWidget(self.page_rec)
        # ---- stránka 3: zdroje, stránka 4: nastavení
        self.page_src = HostPage(lambda: SourcesDialog(self.hub, self.cfg, self), self.after_sources, lambda: self.set_page(0))
        self.page_set = HostPage(lambda: SettingsDialog(self.cfg, self.modes, self), self.after_settings, lambda: self.set_page(0))
        self.stack.addWidget(self.page_src); self.stack.addWidget(self.page_set)
        # ---- stránka 5: Domů (v menu první)
        self.page_home = HomePage(self)
        self.stack.addWidget(self.page_home)
        self.stats_label = QLabel(""); self.stats_label.setObjectName("Hint"); self.stats_label.hide()
        self.mainv.addWidget(self.stats_label)
        h.addWidget(self.main, 1)
        self.set_np_logo(None)
        self.update_mute_icon()
        self.update_overlay_state()
        self.update_source_buttons()
        self.refill_lists()
        self.set_page(HOME_PAGE)

    def build_track_menu(self):
        m = QMenu(self)
        self.audio_menu = m.addMenu("🔈 " + T("Zvuková stopa"))
        self.audio_menu.aboutToShow.connect(lambda: self.fill_tracks(self.audio_menu, False))
        self.sub_menu = m.addMenu("💬 " + T("Titulky"))
        self.sub_menu.aboutToShow.connect(lambda: self.fill_tracks(self.sub_menu, True))
        return m

    def build_more_menu(self):
        m = QMenu(self)
        m.addAction(T("Nahrávky…"), self.open_recordings)
        m.addAction(T("Plánované nahrávání…"), self.open_schedule)
        m.addAction(T("Program (EPG)…"), self.open_epg)
        m.addSeparator()
        sm = m.addMenu(T("Časovač vypnutí"))
        for mins in (0, 15, 30, 60, 90, 120):
            sm.addAction(T("Vypnuto") if mins == 0 else "%d min" % mins, lambda mm=mins: self.set_sleep(mm))
        self.act_stats = QAction("📊 " + T("Statistiky streamu (I)"), self, checkable=True)
        self.act_stats.triggered.connect(self.toggle_stats)
        m.addAction(self.act_stats)
        self.act_ts = QAction("⏪ " + T("Timeshift (experimentální)"), self, checkable=True)
        self.act_ts.triggered.connect(lambda: self.toggle_timeshift())
        m.addAction(self.act_ts)
        self.act_top = QAction("📌 " + T("Vždy nahoře"), self, checkable=True)
        self.act_top.setChecked(self.cfg["always_on_top"]); self.act_top.triggered.connect(self.set_on_top)
        m.addAction(self.act_top)
        m.addAction("🗗 " + T("Mini přehrávač (W)"), self.toggle_mini)
        m.addSeparator()
        m.addAction("🔄 " + T("Aktualizovat zdroje a funkčnost"), self.update_sources)
        m.addAction("🩺 " + T("Zkontrolovat funkčnost kanálů"), self.start_health)
        m.addAction("🔄 " + T("Aktualizovat EPG"), lambda: self.refresh_epg(True))
        m.addAction("⏹ " + T("Zastavit všechna nahrávání"), self.stop_all_recordings)
        m.addAction("🖥 " + T("Otevřít v externím přehrávači"), self.open_external)
        m.addAction("📤 " + T("Exportovat oblíbené (M3U)…"), self.export_favs)
        m.addSeparator()
        m.addAction("⚙ " + T("Nastavení…"), self.open_settings)
        m.addAction("ℹ " + T("O aplikaci"), self.about)
        m.addAction(T("Ukončit"), self.quit_app)
        return m

    def apply_theme(self):
        QApplication.instance().setStyleSheet(build_style(self.cfg["theme"], self.cfg["accent"]))
        if self.delegate is not None:
            self.refresh_icons()

    def setup_shortcuts(self):
        def sc(key, fn):
            try:
                q = QShortcut(QKeySequence(key), self); q.activated.connect(fn)
            except Exception:
                log.exception("shortcut %s", key)
        sc("F", self.toggle_fs); sc("F11", self.toggle_fs); sc("Esc", self.exit_special)
        sc("Space", self.key_space); sc("M", self.toggle_mute)
        sc("N", self.next_channel); sc("P", self.prev_channel)
        sc("S", self.screenshot); sc("Ctrl+R", self.toggle_recording)
        sc("Ctrl+D", self.toggle_current_fav); sc("Ctrl+F", lambda: self.search.setFocus())
        sc("Ctrl+Up", lambda: self.vol.setValue(self.vol.value() + 5))
        sc("Ctrl+Down", lambda: self.vol.setValue(self.vol.value() - 5))
        sc("T", lambda: self.act_top.trigger()); sc("Ctrl+Q", self.quit_app)
        sc("W", self.toggle_mini); sc("I", lambda: self.act_stats.trigger()); sc("G", self.open_epg)
        sc("Return", self.play_selected); sc("Enter", self.play_selected)
        sc(Qt.Key.Key_MediaTogglePlayPause, self.toggle_play); sc(Qt.Key.Key_MediaPlay, self.toggle_play)
        sc(Qt.Key.Key_MediaNext, self.next_channel); sc(Qt.Key.Key_MediaPrevious, self.prev_channel)
        sc(Qt.Key.Key_VolumeMute, self.toggle_mute)

        for i, b in enumerate(self.nav_btns):
            sc("Ctrl+%d" % (i + 1), lambda k=b.page: self.set_page(k))

    def key_space(self):
        w = QApplication.focusWidget()
        if self.stack.currentIndex() != 0 and isinstance(w, QAbstractButton):
            w.click()                  # v nastavení mezerník zaškrtává
        else:
            self.toggle_play()

    def setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        menu = QMenu()
        menu.addAction(T("Zobrazit okno"), self.show_window)
        menu.addAction(T("Zastavit všechna nahrávání"), self.stop_all_recordings)
        menu.addSeparator()
        menu.addAction(T("Ukončit"), self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self.show_window() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.setToolTip(APP_NAME)
        self.tray.show()

    def show_window(self):
        self.showNormal(); self.raise_(); self.activateWindow()

    # ------------------------------------------------------------ zdroje / nacitani
    def rebuild_channels(self):
        if self.cfg["merge_dups"]:
            self.channels = merge_duplicates(self.raw_channels, self.health)
        else:
            self.channels = list(self.raw_channels)
        self._eid_map = None

    # ------------------------------------------------------------ zdroje a aktualizace
    def update_source_buttons(self):
        cc = list(S.selected_countries(self.cfg))
        label = ", ".join(sorted(cc, key=lambda x: (x not in ("CZ", "SK"), x))[:4]) + ("…" if len(cc) > 4 else "")
        self.btn_sources.setText(" " + T("Země") + (" · " + label if label else ""))
        a = self.filter_active()
        self.btn_filter.setText(" " + T("Filtry") + (" · %d" % a if a else ""))
        self.btn_filter.setProperty("active", bool(a))
        self.btn_filter.style().unpolish(self.btn_filter); self.btn_filter.style().polish(self.btn_filter)
        self.btn_sort.setProperty("active", (self.cfg["filter"] or {}).get("sort", "list") != "list")
        self.btn_sort.style().unpolish(self.btn_sort); self.btn_sort.style().polish(self.btn_sort)

    def startup_load(self):
        """Hned zobrazí kanály z mezipaměti, na pozadí zdroje aktualizuje a ověří funkčnost."""
        n = self.hub.load_cache()
        if n:
            self.apply_sources()
        if self.cfg["update_on_start"] or not n:
            self.update_sources()
        elif self.cfg["health_mode"] != "off":
            self.start_health()

    def update_sources(self, *_ignored):
        if not self.hub.enabled():
            self.set_status(T("Není zapnutý žádný zdroj kanálů – otevřete Zdroje."))
            return
        self._health_after = self.cfg["health_mode"] != "off"
        self.upd_label.show(); self.upd_bar.show(); self.upd_bar.setRange(0, 0)
        self.upd_label.setText(T("Aktualizuji zdroje…"))
        self.hub.refresh()

    def on_hub_progress(self, done, total, name):
        self.upd_bar.setRange(0, max(1, total)); self.upd_bar.setValue(done)
        self.upd_label.setText(T("Zdroje %d/%d: %s") % (done, total, name))

    def on_hub_finished(self):
        self.apply_sources(final=True)
        bad = [s["name"] for s in self.hub.enabled() if self.hub.status(s["id"])["err"]]
        msg = T("Načteno %d kanálů ze %d zdrojů") % (len(self.raw_channels), len(self.hub.enabled()))
        if bad:
            msg += " • ⚠ " + T("nenačteno: %s") % ", ".join(bad[:3])
        self.set_status(msg)
        if self._health_after and self.raw_channels:
            self._health_after = False
            self.start_health()
        else:
            self.upd_label.hide(); self.upd_bar.hide()

    def apply_sources(self, final=False):
        chans, epgs = self.hub.collect()
        self.raw_channels, self.header_epg = chans, epgs
        index = {c["url"]: c for c in chans}
        stores = [self.cfg["favorites"]] + list(self.cfg["lists"].values())
        for st in stores:
            for u, f in st.items():
                c = index.get(u)
                if c:
                    f.update(name=c["name"], group=c["group"], logo=c["logo"], tvg_id=c.get("tvg_id", ""),
                             country=c.get("country", ""), lang=c.get("lang", ""), quality=c.get("quality", ""),
                             srcs=c.get("srcs", []))
        self.rebuild_channels()
        self.refill_lists()
        self.rebuild_groups()
        self.refilter()
        self.update_source_buttons()
        if self.channels:
            self.refresh_epg()
            if not self._auto_done:
                self._auto_done = True
                if self.cfg["autoplay_last"] and not self.current and self.cfg["last_channel"]:
                    self.play_channel(self.cfg["last_channel"])

    def open_countries(self):
        old = S.selected_countries(self.cfg)
        d = CountryDialog(old, self)
        if not d.exec():
            return
        codes = d.values() or ["CZ", "SK"]
        self.cfg["countries"] = codes
        self.cfg.save()
        self.hub.load_cache()
        new = S.selected_countries(self.cfg) - old
        ids = {S.country_source_id(c) for c in new}
        self.apply_sources()
        if ids:
            self._health_after = self.cfg["health_mode"] != "off"
            self.upd_label.show(); self.upd_bar.show(); self.upd_bar.setRange(0, 0)
            self.hub.refresh(ids)

    def open_sources(self):
        self.set_page(3)

    def after_sources(self, d, changed):
        if not changed and not d.refresh_ids:
            return
        self.hub.load_cache()
        self.update_source_buttons()
        ids = d.refresh_ids & {s["id"] for s in self.hub.enabled()}
        self.apply_sources()
        if ids:
            self._health_after = self.cfg["health_mode"] != "off"
            self.upd_label.show(); self.upd_bar.show(); self.upd_bar.setRange(0, 0)
            self.hub.refresh(ids)

    def open_filters(self):
        d = FilterDialog(self, self)
        if d.exec():
            self.cfg["filter"] = d.values()
            self.cfg.save()
            self.update_source_buttons()
            self.refilter()

    def sort_menu(self):
        m = QMenu(self)
        cur = (self.cfg["filter"] or {}).get("sort", "list")
        for k, tx in sort_options(self.cfg["advanced_filters"] or cur == "source"):
            a = m.addAction(tx); a.setCheckable(True); a.setChecked(k == cur)
            a.triggered.connect(lambda _=False, key=k: self.set_sort(key))
        m.exec(self.btn_sort.mapToGlobal(self.btn_sort.rect().bottomLeft()))

    def set_sort(self, key):
        f = dict(self.cfg["filter"] or {})
        f["sort"] = key
        self.cfg["filter"] = f
        self.cfg.save()
        self.update_source_buttons()
        self.refilter()

    def in_scope(self, ch, scope):
        """Patří kanál do vybraných zemí? Kanály vlastních zdrojů bez země se zobrazí vždy."""
        cc = S.norm_cc(ch.get("country"))
        if cc:
            return cc in scope
        return any(str(x).startswith("c-") for x in ch.get("srcs", []))

    def filter_active(self):
        f = self.cfg["filter"] or {}
        n = sum(1 for k in ("srcs", "countries", "groups", "langs", "quality") if f.get(k))
        n += 1 if f.get("status", "all") != "all" else 0
        n += sum(1 for k in ("epg", "logo", "novod") if f.get(k))
        return n

    def passes_filter(self, ch, f):
        if f.get("srcs") and not (set(ch.get("srcs", [])) & set(f["srcs"])):
            return False
        if f.get("countries") and (ch.get("country") or "") not in f["countries"]:
            return False
        if f.get("groups") and (ch.get("group") or "Ostatní") not in f["groups"]:
            return False
        if f.get("langs") and (ch.get("lang") or "") not in f["langs"]:
            return False
        if f.get("quality") and (ch.get("quality") or "") not in f["quality"]:
            return False
        st = f.get("status", "all")
        if st != "all":
            h = self.health.get(ch["url"])
            if (st == "ok" and h is not True) or (st == "dead" and h is not False) or \
               (st == "notdead" and h is False) or (st == "unknown" and h is not None):
                return False
        if f.get("logo") and not ch.get("logo"):
            return False
        if f.get("novod") and (ch.get("group") or "").lower().startswith("vod"):
            return False
        if f.get("epg") and self.epg.count() and not self.epg.id_for(ch):
            return False
        return True

    # ------------------------------------------------------------ seznamy kanálů
    def cur_list(self):
        """('u', název) pro vlastní seznam, ('c', KOD) pro seznam země, (None, None) když nic."""
        d = self.list_cb.currentData()
        if not d or ":" not in d:
            return (None, None)
        k, v = d.split(":", 1)
        return (k, v)

    def cur_user_list(self):
        k, v = self.cur_list()
        return v if k == "u" and v in self.cfg["lists"] else None

    def refill_lists(self):
        cur = self.cfg["list_current"] or ""
        counts = {}
        for c in self.channels:
            cc = S.norm_cc(c.get("country"))
            if cc:
                counts[cc] = counts.get(cc, 0) + 1
        self.list_cb.blockSignals(True)
        self.list_cb.clear()
        for n, content in self.cfg["lists"].items():
            self.list_cb.addItem("★ %s  (%d)" % (n, len(content)), "u:" + n)
        done = set()
        n = counts.get("CZ", 0) + counts.get("SK", 0)
        self.list_cb.addItem("Seznam CZ + SK – Česko a Slovensko%s" % ("  (%d)" % n if n else ""), "c:CZSK")
        for cc, name in S.country_choices():
            if cc in done:
                continue
            done.add(cc)
            n = counts.get(cc, 0)
            self.list_cb.addItem("Seznam %s – %s%s" % (cc, name, "  (%d)" % n if n else ""), "c:" + cc)
        idx = -1
        for i in range(self.list_cb.count()):
            d = self.list_cb.itemData(i)
            if cur == d or (":" not in cur and d == "u:" + cur):
                idx = i
                break
        if idx < 0:
            idx = 0 if self.cfg["lists"] else self.list_cb.findData("c:CZSK")
        self.list_cb.setCurrentIndex(max(idx, 0))
        self.list_cb.blockSignals(False)
        k, v = self.cur_list()
        if k:
            self.cfg["list_current"] = "%s:%s" % (k, v)

    def update_list_info(self, total, shown):
        show = self.tab == "lists"
        self.list_info.setVisible(show)
        if not show:
            return
        k, v = self.cur_list()
        if k == "c":
            ccs = ["CZ", "SK"] if v == "CZSK" else [v]
            ok = sum(1 for c in self.pool() if self.health.get(c["url"]) is True)
            dead = sum(1 for c in self.pool() if self.health.get(c["url"]) is False)
            names = " + ".join(S.country_name(c) for c in ccs)
            if not total:
                errs = [self.hub.status(S.country_source_id(c)) for c in ccs]
                bad = next((e["err"] for e in errs if e["err"]), "")
                msg = T("Kanály země se načítají… (%s)") % names if not bad else T("Zdroj země %s se nepodařilo načíst: %s") % (names, bad[:60])
            else:
                msg = T("%s: %d kanálů · funkčních %d · nefunkčních %d") % (names, total, ok, dead)
                if shown != total:
                    msg += T(" · zobrazeno %d") % shown
            self.list_info.setText(msg)
        elif k == "u":
            self.list_info.setText(T("Vlastní seznam: %d kanálů. Přidáte je pravým tlačítkem na kanálu, nebo přetažením.") % total
                                   if total else T("Seznam je prázdný. Kanál přidáte pravým tlačítkem na kanálu v záložce Vše, nebo přetažením."))
        else:
            self.list_info.setText(T("Vytvořte vlastní seznam (⋯ vpravo) nebo vyberte seznam země."))

    def on_list_changed(self, *_):
        k, v = self.cur_list()
        if k:
            self.cfg["list_current"] = "%s:%s" % (k, v)
            self.cfg.save()
        if k == "c" and v != "CZSK":
            self.ensure_country_loaded(v)
        self.rebuild_groups(); self.refilter()

    def ensure_country_loaded(self, cc):
        """Seznam jiné země než vybrané: zdroj se sám zapne, stáhne a ověří."""
        if cc in S.selected_countries(self.cfg) or cc in S.browsed_countries(self.cfg):
            return
        br = [c for c in self.cfg["countries_browsed"] if S.norm_cc(c) != cc] + [cc]
        self.cfg["countries_browsed"] = br[-5:]
        self.cfg.save()
        self.hub.load_cache()
        self.apply_sources()
        self.set_status(T("Načítám kanály země %s…") % S.country_name(cc))
        self._health_after = self.cfg["health_mode"] != "off"
        self.upd_label.show(); self.upd_bar.show(); self.upd_bar.setRange(0, 0)
        self.hub.refresh({S.country_source_id(cc)})

    def new_list(self, ch=None):
        name, ok = QInputDialog.getText(self, T("Nový seznam"), T("Název seznamu:"))
        name = name.strip()
        if not ok or not name:
            return None
        if name in self.cfg["lists"]:
            self.set_status(T("Seznam s tímto názvem už existuje."))
            return name
        self.cfg["lists"][name] = {}
        self.cfg["list_current"] = "u:" + name
        if isinstance(ch, dict):
            self.add_to_list(name, ch, quiet=True)
        self.cfg.save(); self.refill_lists()
        self.rebuild_groups(); self.refilter()
        return name

    def rename_list(self):
        old = self.cur_user_list()
        if not old:
            self.set_status(T("Seznamy zemí nejdou přejmenovat – jen vlastní seznamy (★)."))
            return
        name, ok = QInputDialog.getText(self, T("Přejmenovat seznam"), T("Nový název:"), text=old)
        name = name.strip()
        if ok and name and name != old and name not in self.cfg["lists"]:
            self.cfg["lists"] = {(name if k == old else k): v for k, v in self.cfg["lists"].items()}
            self.cfg["list_current"] = "u:" + name
            self.cfg.save(); self.refill_lists(); self.rebuild_groups(); self.refilter()

    def delete_list(self):
        old = self.cur_user_list()
        if old and QMessageBox.question(
                self, T("Smazat seznam"), T("Smazat seznam „%s“ (kanály se nesmažou)?") % old) == QMessageBox.StandardButton.Yes:
            del self.cfg["lists"][old]
            self.cfg["list_current"] = ""
            self.cfg.save(); self.refill_lists(); self.rebuild_groups(); self.refilter()

    def add_to_list(self, name, ch, quiet=False):
        keep = {k: ch.get(k, "") for k in ("name", "url", "group", "logo", "tvg_id", "country", "lang", "quality")}
        keep["srcs"] = ch.get("srcs", [])
        keep["alts"] = ch.get("alts", [])
        self.cfg["lists"].setdefault(name, {})[ch["url"]] = keep
        self.cfg.save()
        if not quiet:
            self.set_status(T("„%s“ přidán do seznamu „%s“") % (ch["name"], name))
        if self.tab == "lists":
            self.refilter()

    def remove_from_list(self, name, ch):
        self.cfg["lists"].get(name, {}).pop(ch["url"], None)
        self.cfg.save()
        if self.tab == "lists":
            self.refilter()

    def write_m3u(self, chans, title):
        path, _ = QFileDialog.getSaveFileName(self, T("Exportovat do M3U"), os.path.join(HOME, "%s.m3u8" % re.sub(r"[^\w\-]+", "_", title)),
                                              "M3U (*.m3u8 *.m3u)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("#EXTM3U\n")
                for c in chans:
                    f.write('#EXTINF:-1 tvg-id="%s" tvg-logo="%s" group-title="%s",%s\n%s\n' % (
                        c.get("tvg_id", ""), c.get("logo", ""), c.get("group", ""), c["name"], c["url"]))
            self.set_status(T("Uloženo %d kanálů: %s") % (len(chans), path))
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, str(e))

    def export_list(self):
        k, v = self.cur_list()
        if k:
            self.write_m3u(self.pool(), v)

    def export_visible(self):
        self.write_m3u([self.lst.item(i).data(UR) for i in range(self.lst.count())], "kanaly")

    def wanted_cc(self):
        cc = {x.strip().lower() for x in self.cfg["epg_countries"].split(",") if x.strip()}
        for src in self.hub.enabled():
            if src.get("cc"):
                cc.add(src["cc"].lower())
        for st in [self.cfg["favorites"]] + list(self.cfg["lists"].values()):
            for ch in st.values():
                if ch.get("country"):
                    cc.add(ch["country"].lower())
        return cc

    def epg_groups(self):
        """[(země, [adresy])] – Česko a Slovensko první, cizí programy jen pro země, které jsou v seznamu kanálů."""
        groups, seen = [], set()
        want = {S.norm_cc(c) for c in self.wanted_cc()} | {"CZ", "SK"}
        for cc in sorted(want, key=lambda c: ({"CZ": 0, "SK": 1}.get(c, 2), c)):
            urls = [u % (cc if "epgshare" in u else cc.lower()) for u in EPG_DEFAULTS]
            if cc == "UK":
                urls.append(EPG_DEFAULTS[1] % "gb")
            groups.append((cc, urls)); seen.update(urls)
        other = 0
        for u in self.header_epg:
            if "epgshare01" in u or "epg_ripper_" in u:
                continue               # soubory zemí už máme; ALL_SOURCES a spol. jsou obří a cizojazyčné
            other += 1
            if u not in seen and other <= 8:
                groups.append(("", [u])); seen.add(u)
        for u in self.cfg["epg_custom"].split(","):
            if u.strip() and u.strip() not in seen:
                groups.append(("", [u.strip()])); seen.add(u.strip())
        return groups

    def refresh_epg(self, force=False):
        if not self.cfg["epg_enabled"] or self._quitting:
            return
        if self.epg_worker and self.epg_worker.isRunning():
            self._epg_again = True     # mezitím přibyly kanály – po dokončení se načte ještě jednou
            return
        self._epg_again = False
        scope = S.selected_countries(self.cfg) | S.browsed_countries(self.cfg)
        chans = [c for c in self.channels if self.in_scope(c, scope)]
        self.epg_worker = EpgWorker(self.epg_groups(), chans, force=force)
        self.epg_worker.done.connect(self.on_epg)
        self.epg_worker.start()
        self.set_status("EPG…")

    def on_epg(self, data, msg):
        if data is not None:
            self.epg = data
            self._eid_map = None
            self.apply_series_rules()
            self.refresh_item_texts()
            self.update_epg_now()
            if self.stack.currentIndex() == 1:
                self.page_epg.reload()
        self.set_status(msg)
        if self._epg_again:
            QTimer.singleShot(1500, self.refresh_epg)

    def now_next(self, ch):
        if not self.cfg["epg_enabled"] or not self.epg.count():
            return None, None
        return self.epg.now_next(ch, time.time())

    def update_epg_now(self):
        if not self.current:
            self.page_home.later()
            return
        cur, nxt = self.now_next(self.current)
        if cur:
            a = datetime.fromtimestamp(cur[0]).strftime("%H:%M"); b = datetime.fromtimestamp(cur[1]).strftime("%H:%M")
            txt = "%s: %s (%s–%s)" % (T("Teď"), cur[2], a, b)
            if nxt:
                txt += "   •   %s: %s (%s)" % (T("Dál"), nxt[2], datetime.fromtimestamp(nxt[0]).strftime("%H:%M"))
            self.epg_label.setText(txt)
            self.epg_bar.setValue(int(1000 * (time.time() - cur[0]) / max(1, cur[1] - cur[0])))
            self.epg_bar.show()
            self.fs_title.setText("%s  –  %s" % (self.current["name"], cur[2]))
        else:
            self.epg_label.setText("")
            self.epg_bar.hide()
            self.fs_title.setText(self.current["name"])
        self.refresh_item_texts()

    def chan_for_eid(self, eid):
        if self._eid_map is None:
            self._eid_map = {}
            for ch in self.channels:
                e = self.epg.id_for(ch)
                if e:
                    self._eid_map.setdefault(e, ch)
        return self._eid_map.get(eid)

    def epg_rows(self, text, channel):
        now = time.time()
        if text:
            rows = []
            for eid, p in self.epg.search(text, now):
                ch = self.chan_for_eid(eid)
                if ch:
                    rows.append((ch, p))
            return rows
        if channel:
            return [(channel, p) for p in self.epg.upcoming(channel, now)]
        return []

    def not_playable(self, url):
        """Pro Domů: kanál neprošel kontrolou, ještě není ověřený, nebo se při sledování v posledních dnech sekal."""
        if time.time() - self.cfg["trouble"].get(url, 0) < 3 * 86400:
            return True
        h = self.health.get(url)
        return h is False or h is None and self.cfg["health_mode"] == "all"

    def note_drop(self, final=False):
        """Kanál, který nejde pustit nebo během deseti minut třikrát vypadne, se na pár dní přestane nabízet na Domů."""
        now = time.time()
        self._drops = [t for t in self._drops if now - t < 600] + [now]
        if (final or len(self._drops) >= 3) and self.current and not self.vod:
            self.cfg["trouble"] = {u: t for u, t in self.cfg["trouble"].items() if now - t < 3 * 86400}
            self.cfg["trouble"][self.current["url"]] = int(now)
            self.cfg.save()

    def home_channels(self):
        scope = S.selected_countries(self.cfg)
        return [c for c in self.channels if self.in_scope(c, scope)]

    def show_in_guide(self, ch, p=None):
        self.set_page(1)
        self.page_epg.show_program(ch, p)

    def open_epg(self):
        self.set_page(1)
        if self.current:
            QTimer.singleShot(50, lambda: self.page_epg.grid.scroll_to_row(self.current["url"]))

    def add_epg_schedule(self, ch, p, opts=None):
        now = time.time()
        pb, pa = self.cfg["epg_pad_before"] * 60, self.cfg["epg_pad_after"] * 60
        start = p[0] - pb
        minutes = math.ceil((p[1] + pa - max(start, now)) / 60)
        if minutes <= 0:
            return "–"
        if any(s.get("epg_start") == p[0] and s["url"] == ch["url"] for s in self.cfg["schedules"]):
            return T("Nahrávka naplánována: %s") % p[2]
        if start <= now:
            self.start_recording(ch, minutes, p[2], opts)
        else:
            e = {"name": ch["name"], "url": ch["url"], "tvg_id": ch.get("tvg_id", ""),
                 "start": datetime.fromtimestamp(start).isoformat(), "minutes": minutes,
                 "title": p[2], "epg_start": p[0]}
            if opts:
                e["opts"] = opts
            self.cfg["schedules"].append(e)
            self.cfg.save()
        self.page_rec.refresh_plan()
        return T("Nahrávka naplánována: %s") % p[2]

    def add_series_rule(self, ch, p):
        rule = {"title": p[2], "url": ch["url"], "name": ch["name"], "tvg_id": ch.get("tvg_id", ""), "country": ch.get("country", "")}
        if rule not in self.cfg["series_rules"]:
            self.cfg["series_rules"].append(rule)
        self.add_epg_schedule(ch, p)
        self.apply_series_rules()
        self.cfg.save()
        return T("Série přidána: %s") % p[2]

    def apply_series_rules(self):
        if not self.cfg["series_rules"] or not self.epg.count():
            return
        now = time.time()
        pb = self.cfg["epg_pad_before"] * 60
        changed = False
        for rl in self.cfg["series_rules"]:
            pseudo = {"name": rl["name"], "tvg_id": rl.get("tvg_id", ""), "country": rl.get("country", "")}
            for p in self.epg.upcoming(pseudo, now, 600):
                if p[2].casefold() == rl["title"].casefold() and p[0] - pb > now:
                    if not any(s.get("epg_start") == p[0] and s["url"] == rl["url"] for s in self.cfg["schedules"]):
                        self.add_epg_schedule({"name": rl["name"], "url": rl["url"], "tvg_id": rl.get("tvg_id", "")}, p)
                        changed = True
        if changed:
            self.cfg.save()

    # ------------------------------------------------------------ seznam kanalu
    def pool(self):
        if self.tab == "fav":
            return list(self.cfg["favorites"].values())
        if self.tab == "lists":
            k, v = self.cur_list()
            if k == "c":
                ccs = {"CZ", "SK"} if v == "CZSK" else {v}
                return [c for c in self.channels if S.norm_cc(c.get("country")) in ccs]
            return list(self.cfg["lists"].get(v, {}).values()) if k == "u" else []
        if self.tab == "recent":
            return self.cfg["recent"]
        return self.channels

    def grp(self, ch):
        if self.tab in ("fav", "lists"):
            return ch.get("ugroup") or ch.get("group") or "Ostatní"
        return ch["group"]

    def set_tab(self, key):
        self.tab = key
        self.list_row.setVisible(key == "lists")
        self.rebuild_groups()
        self.refilter()

    def rebuild_groups(self):
        groups = sorted({self.grp(c) for c in self.pool()})
        prev = self.group_cb.currentData()
        self.group_cb.blockSignals(True)
        self.group_cb.clear()
        self.group_cb.addItem(T("Všechny skupiny"), None)
        for g in groups:
            self.group_cb.addItem(g, g)
        self.group_cb.setCurrentIndex(max(self.group_cb.findData(prev), 0))
        self.group_cb.blockSignals(False)

    def item_text(self, ch):
        favs = self.cfg["favorites"]
        star = "★ " if ch["url"] in favs else ""
        dead = "✖ " if self.health.get(ch["url"]) is False else ""
        cur, _ = self.now_next(ch)
        sub = ("▶ " + cur[2]) if cur else self.grp(ch)
        alts = "  ⧉%d" % (len(ch.get("alts", [])) + 1) if ch.get("alts") else ""
        return "%s%s%s\n%s%s" % (dead, star, ch["name"], sub, alts)

    def refilter(self, *_):
        q = self.search.text().lower().strip()
        g = self.group_cb.currentData()
        cur_url = self.current["url"] if self.current else None
        hide_dead = self.cfg["hide_dead"]
        f = self.cfg["filter"] or {}
        active = self.filter_active()
        rows = []
        pool = self.pool()
        scope = S.selected_countries(self.cfg) if self.tab == "all" else None
        for ch in pool:
            if scope and not self.in_scope(ch, scope):
                continue
            if g and self.grp(ch) != g:
                continue
            if q and q not in ch["name"].lower() and q not in ch["group"].lower() and q not in S.country_name(ch.get("country", "")).lower() \
                    and q != (ch.get("country") or "").lower():
                continue
            dead = self.health.get(ch["url"]) is False
            if hide_dead and dead and (self.tab == "all" or (self.tab == "lists" and self.cur_list()[0] == "c")):
                continue
            if active and not self.passes_filter(ch, f):
                continue
            rows.append(ch)
        order = f.get("sort", "list")
        if order == "name":
            rows.sort(key=lambda c: c["name"].lower())
        elif order == "name_desc":
            rows.sort(key=lambda c: c["name"].lower(), reverse=True)
        elif order == "country":
            rows.sort(key=lambda c: (S.country_name(c.get("country", "")).lower(), c["name"].lower()))
        elif order == "group":
            rows.sort(key=lambda c: (self.grp(c).lower(), c["name"].lower()))
        elif order == "source":
            rows.sort(key=lambda c: (c.get("src") or "", c["name"].lower()))
        elif order == "status":
            rows.sort(key=lambda c: (0 if self.health.get(c["url"]) is True else (1 if self.health.get(c["url"]) is None else 2), c["name"].lower()))
        elif order == "quality":
            rk = {"4K": 0, "FHD": 1, "HD": 2, "": 3, "SD": 4}
            rows.sort(key=lambda c: (rk.get(c.get("quality", ""), 3), c["name"].lower()))
        self.page_home.later()
        self.update_list_info(len(pool), len(rows))
        self.lst.setUpdatesEnabled(False)
        self.lst.clear()
        for ch in rows:
            it = QListWidgetItem(self.item_text(ch))
            it.setData(UR, ch)
            self.set_item_icon(it, ch)
            self.lst.addItem(it)
            if ch["url"] == cur_url:
                self.lst.setCurrentItem(it)
        self.lst.setUpdatesEnabled(True)
        txt = T("%d kanálů") % len(rows)
        if active or g or q:
            total = len([c for c in pool if not scope or self.in_scope(c, scope)])
            txt = T("%d z %d kanálů") % (len(rows), total)
        self.count.setText(txt)
        can_drag = (self.tab == "fav" or (self.tab == "lists" and self.cur_user_list())) and not q and not g and not active and order == "list"
        self.lst.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove if can_drag
                                 else QAbstractItemView.DragDropMode.NoDragDrop)

    def refresh_item_texts(self):
        self._ni_cache.clear()
        self.page_home.later()
        self.lst.viewport().update()

    def on_rows_moved(self, *_):
        if self.tab not in ("fav", "lists") or (self.tab == "lists" and not self.cur_user_list()):
            return
        order = [self.lst.item(i).data(UR)["url"] for i in range(self.lst.count())]
        store = self.cfg["favorites"] if self.tab == "fav" else self.cfg["lists"].setdefault(self.cur_user_list(), {})
        new = {u: store[u] for u in order if u in store}
        for u, v in store.items():
            new.setdefault(u, v)
        if self.tab == "fav":
            self.cfg["favorites"] = new
        else:
            self.cfg["lists"][self.cur_user_list()] = new
        self.cfg.save()

    def set_item_icon(self, it, ch):
        logo = ch.get("logo")
        if not logo:
            return
        ic = self._icon_cache.get(logo)
        if ic is not None:
            it.setIcon(ic)
        else:
            self.logos.request(logo)       # načte i zmenší se mimo okno

    def apply_logos(self):
        pend, self._logo_pending = self._logo_pending, set()
        if not pend:
            return
        self.lst.setUpdatesEnabled(False)
        for i in range(self.lst.count()):
            it = self.lst.item(i)
            lg = it.data(UR).get("logo")
            if lg in pend:
                it.setIcon(self._icon_cache[lg])
        self.lst.setUpdatesEnabled(True)

    def on_logo(self, url, img):
        pm = QPixmap.fromImage(img)
        if pm.isNull():
            return
        self._logo_cache[url] = pm
        self._icon_cache[url] = QIcon(pm)
        self._logo_pending.add(url)
        if not self._logo_timer.isActive():
            self._logo_timer.start(300)  # ikony do seznamu se doplní najednou, jedním průchodem
        if self.current and self.current.get("logo") == url:
            self.set_np_logo(self.current)
        if self.stack.currentIndex() == 1:
            self.page_epg.grid.viewport().update()
        self.page_home.later()

    def logo_pixmap(self, ch):
        url = ch.get("logo")
        if not url:
            return None
        pm = self._logo_cache.get(url)
        if pm is None:
            self.logos.request(url)
        return pm

    def set_np_logo(self, ch):
        self.np_logo.setPixmap(channel_tile(ch, self.logo_pixmap(ch) if ch else None, 62, self.cur_theme()))

    def prog_flag(self, ch, p):
        for r in self.recs:
            if r.ch["url"] == ch["url"] and r.start <= p[1] and (r.deadline or 1e18) >= p[0]:
                return 2
        for sc in self.cfg["schedules"]:
            if sc["url"] == ch["url"] and sc.get("epg_start") == p[0]:
                return 1
        if (ch["url"], int(p[0])) in self.sync.ordered:
            return 1
        return 0

    def on_item_clicked(self, it):
        if it:
            self.play_channel(it.data(UR))

    def play_selected(self):
        if self.stack.currentIndex() == HOME_PAGE:
            self.page_home.activate()
        if self.stack.currentIndex() != 0:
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

    # ------------------------------------------------------------ prehravani
    def play_channel(self, ch, vod=None):
        if not ch:
            return
        self.save_vod_pos()
        if self.ts_active:
            self.stop_timeshift()
        self.current = ch
        self.vod = vod
        self._drops = []
        self.seek_row.setVisible(bool(vod)); self.btn_live.setVisible(not vod); self.fit_controls()
        self.btn_rec.setEnabled(not vod); self.btn_recopt.setEnabled(not vod); self.act_ts.setEnabled(not vod)
        if self.stack.currentIndex() != 0 and not self.isFullScreen():
            self.set_page(0)
        self.urls = [ch["url"]] + list(ch.get("alts", []))
        self.url_idx = 0
        self.retries = 0
        self._good_since = 0.0
        self.open_url(self.urls[0])
        self.np_title.setText(ch["name"])
        self.np_sub.setText(self.grp(ch))
        self.set_np_logo(ch)
        if self.idle.isVisibleTo(self.stage):
            self.idle.hide(); self.video.show()
            self.stage.setProperty("idle", False)
            self.stage.style().unpolish(self.stage); self.stage.style().polish(self.stage)
        if not vod:
            rec = [c for c in self.cfg["recent"] if c["url"] != ch["url"]]
            keep = {k: ch.get(k) for k in ("name", "url", "group", "logo", "tvg_id", "alts", "country")}
            self.cfg["recent"] = [keep] + rec[:29]
            self.cfg["last_channel"] = keep
            self.cfg.save()
            if not self.sync.state.rec_only:
                self.sync.state.put("seen:" + ch["url"], bridge.chan(ch))
        self.setWindowTitle("%s – %s" % (ch["name"], APP_NAME))
        self.set_status(T("▶ Přehrávám: %s") % ch["name"])
        self.update_fav_button()
        self.update_epg_now()
        self.update_rec_button()
        if self.tab == "recent":
            self.refilter()

    def open_url(self, url):
        """Otevře adresu vždy načisto. Qt opakované nastavení stejné adresy ignoruje, proto se zdroj nejdřív zruší."""
        self._recover_timer.stop()
        self._recovering = False
        self.want_play = True
        self._last_frame = time.time(); self._last_pos_ms = -1; self._frames_seen = self._frames
        self.player.stop()
        self.player.setSource(QUrl())
        self.player.setSource(url if isinstance(url, QUrl) else QUrl(url))
        self.player.play()

    def resume(self):
        if not self.current:
            return
        self.want_play = True
        self._last_frame = time.time()
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PausedState:
            self.player.play()
        elif self.ts_active:
            self.player.play()
        else:
            self.retries = 0
            self.open_url(self.urls[self.url_idx])

    def pause(self):
        self.want_play = False
        self._recover_timer.stop(); self._recovering = False
        self.player.pause()

    def stop_play(self):
        self.want_play = False
        self._recover_timer.stop(); self._recovering = False
        self.player.stop()

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState or self._recovering:
            self.pause()
        else:
            self.resume()

    def on_state(self, st):
        hw = getattr(self, "health_worker", None)
        if hw is not None:       # při přehrávání se kontrola kanálů zpomalí, ať nebere procesor videu
            hw.throttle = (st == QMediaPlayer.PlaybackState.PlayingState)
        self.set_btn_icon(self.btn_play, "pause" if st == QMediaPlayer.PlaybackState.PlayingState else "play", True)

    def on_frame(self, *_):
        self._frames += 1

    def watch_stream(self):
        """Hlídač: když má kanál hrát, ale obraz ani zvuk se nehýbe, spojení se obnoví."""
        now = time.time()
        if not self.current or not self.want_play or self._recovering or self.ts_active:
            self._last_frame = now
            return
        pos = self.player.position()
        moved = self._frames != self._frames_seen if self.player.hasVideo() else (pos > 0 and pos != self._last_pos_ms)
        if moved:
            self._frames_seen, self._last_pos_ms = self._frames, pos
            self._last_frame = now
            self._good_since = self._good_since or now
            if now - self._good_since > 20:
                self.retries = 0           # hraje stabilně, počítadlo pokusů od nuly
            if now - self._good_since > 300 and self.cfg["trouble"].pop(self.current["url"], None):
                self.cfg.save()            # pět minut bez výpadku: zase se nabízí
        elif now - self._last_frame > (10 if self._good_since else 20):
            self.recover(T("obraz se zastavil"))

    def on_media_status(self, st):
        M = QMediaPlayer.MediaStatus
        if not self.current:
            return
        if st in (M.LoadingMedia, M.StalledMedia, M.BufferingMedia):
            self.set_status(T("⏳ Načítám / buffer: %s") % self.current["name"])
        elif st == M.EndOfMedia and self.want_play and not self.ts_active:
            d = self.player.duration()
            if d > 0 and self.player.isSeekable():
                self.want_play = False                  # skončilo běžné video, ne živé vysílání
                self.save_vod_pos(done=True)
            else:
                self.recover(T("vysílání se přerušilo"))
        elif st in (M.BufferedMedia, M.LoadedMedia):
            if self.vod and self._vod_pos and self.player.isSeekable():
                self.player.setPosition(self._vod_pos); self._vod_pos = 0
            self.set_status(T("▶ Přehrávám: %s") % self.current["name"])

    def on_player_error(self, error, message):
        if self.current and self.want_play and not self.ts_active:
            self.recover(message or T("chyba streamu"))

    def recover(self, why):
        """Naplánuje obnovení: stejná adresa, potom záložní, s prodlužující se pauzou. Jeden výpadek = jeden pokus,
        i když přehrávač ohlásí víc chyb najednou."""
        if self._recovering:
            return
        played = bool(self._good_since)
        self._good_since = 0.0
        self.note_drop()
        auto = self.cfg["auto_reconnect"]
        n = len(self.urls)
        limit = (3 * n if auto else n - 1)
        if self.retries >= limit:
            self.want_play = False
            self.health[self.urls[0]] = False
            self.note_drop(final=True)
            self.player.stop()
            self.set_status("⚠️ %s – %s" % (self.current["name"], T("kanál teď nejde přehrát (%s)") % why))
            return
        self.retries += 1
        if not (auto and played and self.retries == 1):      # hrál a vypadl: nejdřív zkusit stejnou adresu
            self.url_idx = (self.url_idx + 1) % n
        self._recovering = True
        self.set_status("⚠️ %s – %s %d/%d…" % (why, T("obnovuji spojení"), self.retries, limit))
        self._recover_timer.start(min(8000, 500 * 2 ** (self.retries - 1)))

    def _do_recover(self):
        self._recovering = False
        if self.vod:
            self._vod_pos = self._vod_last
        if self.current and self.want_play and not self.ts_active:
            self.open_url(self.urls[self.url_idx])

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
        self.set_btn_icon(self.btn_mute, "mute" if self.audio.isMuted() or v == 0 else "vol-low" if v < 50 else "vol", True)

    def set_status(self, text):
        self.status.setText(text)

    def screenshot(self):
        img = self.video.videoSink().videoFrame().toImage()
        if img.isNull():
            self.set_status(T("Není co fotit – nejdřív pusťte kanál."))
            return
        os.makedirs(SHOT_DIR, exist_ok=True)
        name = re.sub(r"[\W_]+", "_", self.current["name"]) if self.current else "tv"
        p = os.path.join(SHOT_DIR, "%s_%s.png" % (name, time.strftime("%Y%m%d_%H%M%S")))
        img.save(p)
        self.set_status(T("📷 Snímek uložen: %s") % p)

    # ------------------------------------------------------------ stopy / statistiky
    def fill_tracks(self, menu, subs):
        menu.clear()
        tracks = self.player.subtitleTracks() if subs else self.player.audioTracks()
        active = self.player.activeSubtitleTrack() if subs else self.player.activeAudioTrack()
        if subs:
            a = menu.addAction(T("Vypnuto")); a.setCheckable(True); a.setChecked(active < 0)
            a.triggered.connect(lambda: self.player.setActiveSubtitleTrack(-1))
        if not tracks and not subs:
            menu.addAction(T("Žádná")).setEnabled(False)
        for i, tr in enumerate(tracks):
            try:
                lang = tr.stringValue(QMediaMetaData.Key.Language)
                title = tr.stringValue(QMediaMetaData.Key.Title)
            except Exception:
                lang = title = ""
            a = menu.addAction(" ".join(x for x in (title, lang) if x) or "#%d" % (i + 1))
            a.setCheckable(True); a.setChecked(i == active)
            a.triggered.connect(lambda _, k=i: (self.player.setActiveSubtitleTrack(k) if subs else self.player.setActiveAudioTrack(k)))

    def toggle_stats(self):
        on = self.act_stats.isChecked()
        self.stats_label.setVisible(on)
        if on:
            self.stats_timer.start(2000); self.update_stats()
        else:
            self.stats_timer.stop()

    def update_stats(self):
        parts = []
        try:
            sz = self.video.videoSink().videoSize()
            if sz.isValid():
                parts.append("%d×%d" % (sz.width(), sz.height()))
            md = self.player.metaData()

            def val(k):
                v = md.value(k)
                return getattr(v, "name", v)
            for key, fmt in ((QMediaMetaData.Key.VideoCodec, "%s"), (QMediaMetaData.Key.VideoFrameRate, "%s fps")):
                v = val(key)
                if v:
                    parts.append(fmt % (round(v, 1) if isinstance(v, float) else v))
            vb = md.value(QMediaMetaData.Key.VideoBitRate)
            if vb:
                parts.append("%.1f Mb/s" % (int(vb) / 1e6))
            ac = val(QMediaMetaData.Key.AudioCodec)
            if ac:
                parts.append("audio %s" % ac)
        except Exception as e:
            parts.append(str(e))
        self.stats_label.setText("📊 " + (" • ".join(str(p) for p in parts) if parts else "—"))

    # ------------------------------------------------------------ timeshift
    def toggle_timeshift(self):
        if self.ts_active:
            self.stop_timeshift()
            if self.current:
                self.play_channel(self.current)
            return
        if not self.ffmpeg or not self.current:
            self.act_ts.setChecked(False)
            self.set_status("Timeshift: potřebuje ffmpeg a vybraný kanál.")
            return
        self.ts_dir = os.path.join(TS_DIR, "%d" % int(time.time() * 1000))      # vlastní složka, starý timeshift se může ještě ukončovat
        os.makedirs(self.ts_dir, exist_ok=True)
        cmd = media.build_timeshift_cmd(self.ffmpeg, self.urls[self.url_idx], self.ts_dir, self.cfg["timeshift_minutes"])
        self.ts_job = FfmpegJob(cmd, os.path.join(CACHE_DIR, "timeshift.log"))
        self.ts_job.ended.connect(self.on_ts_ended)
        self.ts_job.start()
        self.ts_active = True
        self._recover_timer.stop(); self._recovering = False
        self.player.stop()
        self.set_status("Timeshift: připravuji buffer…")
        self.ts_poll.start(1000)

    def on_ts_ended(self, msg):
        if self.ts_active:                 # ffmpeg skončil – vrátit se na živé vysílání, ne zůstat viset
            self.stop_timeshift()
            self.play_channel(self.current)
            self.set_status("Timeshift: " + msg)

    def poll_timeshift(self):
        idx = os.path.join(self.ts_dir, "index.m3u8")
        try:
            with open(idx) as f:
                ok = f.read().count(".ts") >= 2
        except OSError:
            ok = False
        if ok:
            self.ts_poll.stop()
            self.open_url(QUrl.fromLocalFile(idx))
            self.seek_row.show()
            self.set_status("⏪ Timeshift aktivní")

    def stop_timeshift(self):
        self.ts_poll.stop()
        self.player.stop()
        if self.ts_job:
            self.finish_job(self.ts_job, lambda d=self.ts_dir: shutil.rmtree(d, ignore_errors=True))
            self.ts_job = None
        self.ts_active = False
        self.act_ts.setChecked(False)
        self.seek_row.hide()

    def finish_job(self, job, then=None):
        """Ukončí ffmpeg na pozadí (až 10 s dopisuje soubor); okno na něj nečeká."""
        def done():
            if job in self._closing_jobs:
                self._closing_jobs.remove(job)
            if then:
                then()
        self._closing_jobs.append(job)
        job.finished.connect(done)
        job.stop()
        if job.isFinished():
            done()

    def on_position(self, pos):
        if (self.ts_active or self.vod) and not self.seekbar.isSliderDown():
            self.seekbar.setValue(pos)
        if self.vod and pos > 1000 and not self._vod_pos:
            self._vod_last = pos
            if time.time() - self._vod_saved > 60:
                self.save_vod_pos()

    def on_duration(self, dur):
        self.seekbar.setRange(0, max(0, dur))

    # ------------------------------------------------------------ nahrávky ze serveru
    def save_vod_pos(self, done=False):
        """Místo, kde se skončilo, je společné: dokoukat jde i na jiném zařízení."""
        if self.vod and self._vod_last > 5000:
            self._vod_saved = time.time()
            d = int(self.player.duration() / 1000)
            s = int(self._vod_last / 1000)
            self.sync.state.put("pos:" + self.vod, [0 if done or d and s > d * .96 else s, d])

    def play_vod(self, vid):
        """Najde, odkud nahrávka půjde přehrát (server v síti, nebo cloud), a pustí ji."""
        self.set_status(T("Hledám nahrávku…"))

        def job():
            try:
                res = self.sync.sync.play_url(vid)
            except cloud.CloudError as e:
                res = (None, str(e))
            except Exception as e:
                res = (None, str(e))
            self.vod_ready.emit(vid, res[0] or "", res[1])
        threading.Thread(target=job, daemon=True).start()

    def on_vod_ready(self, vid, url, info):
        v = self.sync.state.get("vid:" + vid) or {}
        if not url:
            self.set_status("⚠ " + T(info))
            return
        self.play_channel({"name": v.get("name") or T("Nahrávka"), "url": url, "group": T("Nahrávka ze serveru") if info == "server" else T("Nahrávka z cloudu"),
                           "logo": "", "tvg_id": "", "country": "", "alts": []}, vod=vid)
        self._vod_pos = self._vod_last = ((self.sync.state.get("pos:" + vid) or [0])[0]) * 1000
        self._vod_saved = time.time()

    def channel_for(self, c):
        """Kanál z požadavku jiného zařízení: když ho tady máme, použijí se i jeho záložní adresy."""
        url = c.get("url")
        for x in self.channels:
            if x["url"] == url or url in (x.get("alts") or ()):
                return x
        return bridge.back(c)

    def on_shared(self, hit):
        """Jiné zařízení změnilo společné nastavení nebo seznamy."""
        if "theme" in hit:
            self.apply_theme()
        if "src" in hit:
            self.hub.load_cache()
            self.apply_sources()
            self.update_sources()
        elif "chan" in hit:
            self.rebuild_channels(); self.refill_lists(); self.rebuild_groups(); self.refilter()
        self.update_fav_button()
        self.page_home.later()

    def on_sync_changed(self):
        self.page_rec.on_sync()
        self.page_epg.on_sync()
        self.page_home.later()
        d = self.page_set.d
        if d is not None:
            d.refresh_cloud()

    def seek_rel(self, ms):
        self.player.setPosition(max(0, min(self.player.duration(), self.player.position() + ms)))

    def go_live(self):
        self.player.setPosition(self.player.duration())

    # ------------------------------------------------------------ oblibene
    def update_fav_button(self):
        on = bool(self.current and self.current["url"] in self.cfg["favorites"])
        self.set_btn_icon(self.btn_fav, "star-fill" if on else "star", color="#f5b301" if on else "#ffffff")
        self.btn_fav.setChecked(False)

    def toggle_fav(self, ch):
        u = ch["url"]
        favs = self.cfg["favorites"]
        if u in favs:
            del favs[u]
        else:
            favs[u] = {"name": ch["name"], "url": u, "group": ch["group"], "logo": ch.get("logo", ""),
                       "tvg_id": ch.get("tvg_id", ""), "alts": ch.get("alts", [])}
        self.cfg.save()
        self.rebuild_groups()
        self.refilter()
        self.update_fav_button()

    def toggle_current_fav(self):
        if self.current:
            self.toggle_fav(self.current)

    def set_user_group(self, ch):
        favs = self.cfg["favorites"]
        if ch["url"] not in favs:
            self.toggle_fav(ch)
        existing = sorted({f.get("ugroup") for f in favs.values() if f.get("ugroup")})
        txt, ok = QInputDialog.getItem(self, APP_NAME, T("Přesunout do vlastní skupiny…"), [""] + existing, 0, True)
        if ok:
            favs[ch["url"]]["ugroup"] = txt.strip()
            self.cfg.save(); self.rebuild_groups(); self.refilter()

    def export_favs(self):
        favs = list(self.cfg["favorites"].values())
        if not favs:
            return
        p, _ = QFileDialog.getSaveFileName(self, "M3U", os.path.join(HOME, "oblibene.m3u"), "M3U (*.m3u)")
        if p:
            with open(p, "w", encoding="utf-8") as f:
                f.write("#EXTM3U\n")
                for c in favs:
                    f.write('#EXTINF:-1 tvg-id="%s" tvg-logo="%s" group-title="%s",%s\n%s\n' %
                            (c.get("tvg_id", ""), c.get("logo", ""), c.get("ugroup") or c["group"], c["name"], c["url"]))

    def show_context_menu(self, pos):
        it = self.lst.itemAt(pos)
        if not it:
            return
        ch = it.data(UR)
        menu = QMenu(self)
        a_play = menu.addAction(T("▶ Přehrát"))
        a_fav = menu.addAction(T("Odebrat z oblíbených") if ch["url"] in self.cfg["favorites"] else T("★ Přidat do oblíbených"))
        a_grp = menu.addAction(T("Přesunout do vlastní skupiny…"))
        sub = menu.addMenu(T("Přidat do seznamu"))
        list_acts = {}
        for ln, content in self.cfg["lists"].items():
            act = sub.addAction(("✓ " if ch["url"] in content else "") + ln)
            list_acts[act] = ln
        sub.addSeparator()
        a_newlist = sub.addAction(T("Nový seznam…"))
        a_unlist = menu.addAction(T("Odebrat z tohoto seznamu")) if (self.tab == "lists" and self.cur_user_list()) else None
        a_epg = menu.addAction(T("📺 Program kanálu…"))
        a_rec = menu.addAction(T("🔴 Nahrát tento kanál"))
        a_recopt = menu.addAction(T("Nahrát s parametry…"))
        a_sched = menu.addAction(T("⏰ Naplánovat nahrávání…"))
        a_copy = menu.addAction(T("Kopírovat URL streamu"))
        a = menu.exec(self.lst.mapToGlobal(pos))
        if a == a_play: self.play_channel(ch)
        elif a == a_fav: self.toggle_fav(ch)
        elif a == a_grp: self.set_user_group(ch)
        elif a in list_acts:
            ln = list_acts[a]
            if ch["url"] in self.cfg["lists"][ln]:
                self.remove_from_list(ln, ch)
            else:
                self.add_to_list(ln, ch)
        elif a == a_newlist: self.new_list(ch)
        elif a_unlist is not None and a == a_unlist: self.remove_from_list(self.cur_user_list(), ch)
        elif a == a_epg: self.open_epg()
        elif a == a_rec: self.start_recording(ch)
        elif a == a_recopt: self.record_with_options(ch)
        elif a == a_sched: self.open_schedule(ch)
        elif a == a_copy: QApplication.clipboard().setText(ch["url"])

    # ------------------------------------------------------------ nahravani
    def rec_for(self, ch):
        for r in self.recs:
            if r.ch["url"] == ch["url"]:
                return r
        return None

    def toggle_recording(self):
        if not self.current:
            self.set_status(T("Nejprve vyberte kanál."))
            return
        r = self.rec_for(self.current)
        if r:
            self.stop_recording(r)
        else:
            self.start_recording(self.current)

    def start_recording(self, ch, minutes=None, title="", opts=None, job_id=""):
        if self.rec_for(ch):
            return False
        o = recopts.full(opts or self.cfg["rec_opts"])
        if o["encoder"] not in self.modes:
            o["encoder"] = "libx265" if "libx265" in self.modes else MODE_COPY
        seg = o["seg_minutes"] if self.ffmpeg else 0
        path, ext = recopts.make_out_path(o, ch, self.cfg["rec_dir"], title, bool(seg))
        if not self.ffmpeg:
            path = os.path.splitext(path)[0] + ".ts"
        try:
            os.makedirs(os.path.dirname(path).replace("%%", "%"), exist_ok=True)
        except OSError as e:
            self.set_status("⚠ %s" % e)
            return False
        if self.ffmpeg:
            cmd = media.build_record_cmd(self.ffmpeg, ch["url"], path, o, self.cfg["gpu"], bool(seg))
            job = FfmpegJob(cmd, os.path.join(CACHE_DIR, "rec_%d.log" % int(time.time() * 1000)))
        else:
            job = DirectJob(ch["url"], path)
        rec = Rec(ch, job, time.time(), time.time() + minutes * 60 if minutes else None, path, title, o)
        rec.job_id = job_id
        job.ended.connect(lambda msg, r=rec: self.on_rec_ended(r, msg))
        job.start()
        self.recs.append(rec)
        self.rec_timer.start(1000)
        self.update_rec_button()
        self.page_rec.refresh_active()
        self.page_epg.grid.viewport().update()
        self.set_status("🔴 %s: %s (%s)" % (T("Nahrávání"), ch["name"], recopts.describe(o)))
        self.sync.rec_started(rec)
        return True

    def record_with_options(self, ch=None):
        ch = ch if isinstance(ch, dict) else self.current
        if not ch:
            self.set_status(T("Nejprve vyberte kanál."))
            return
        if self.rec_for(ch):
            self.stop_recording(self.rec_for(ch))
            return
        d = RecordDialog(self, ch, None, self)
        if d.exec():
            self.start_recording(ch, d.result_minutes(), "", d.result_opts())

    def stop_recording(self, rec):
        if rec in self.recs:
            self.recs.remove(rec)

        self.closing_paths.add(rec.path)

        def saved():
            self.closing_paths.discard(rec.path)
            self.sync.rec_saved(rec)
            if not self._quitting:
                self.page_rec.refresh_files()
                self.set_status(T("✅ Nahrávání ukončeno. Uloženo do: %s") % self.cfg["rec_dir"])
        self.set_status(T("Ukládám nahrávku…"))
        self.finish_job(rec.job, saved)
        self.after_rec_change()

    def stop_all_recordings(self):
        for r in list(self.recs):
            self.stop_recording(r)

    def on_rec_ended(self, rec, msg):
        if rec not in self.recs:
            return
        self.recs.remove(rec)
        self.closing_paths.add(rec.path)
        left = (rec.deadline or 0) - time.time()
        retry = left > 60 and rec.tries < 20 and not self._quitting

        def saved():
            self.closing_paths.discard(rec.path)
            self.sync.rec_saved(rec, msg) if not (retry and rec.job_id) else self.sync.rescan()
        self.finish_job(rec.job, saved)       # vlákno ještě dobíhá, objekt musí do té doby existovat
        self.after_rec_change()
        if retry:                      # vysílání vypadlo uprostřed plánované nahrávky: navázat dalším souborem
            QTimer.singleShot(min(30000, 3000 * (rec.tries + 1)), lambda: self.resume_recording(rec))
        self.set_status("%s: %s" % (rec.ch["name"], msg))
        log.warning("rec ended %s: %s", rec.ch["name"], msg)

    def resume_recording(self, rec):
        left = (rec.deadline - time.time()) / 60
        if left < .5 or self._quitting or self.rec_for(rec.ch):
            return
        if rec.job_id and not self.sync.state.get("job:" + rec.job_id):
            return                     # mezitím zrušeno z mobilu
        urls = [rec.ch["url"]] + list(rec.ch.get("alts") or [])
        ch = dict(rec.ch, url=urls[1], alts=urls[2:] + urls[:1]) if len(urls) > 1 else rec.ch
        if self.start_recording(ch, left, rec.title, rec.opts, rec.job_id):
            self.recs[-1].tries = rec.tries + 1

    def after_rec_change(self):
        if not self.recs:
            self.rec_timer.stop()
            self.set_rec_text("")
        self.update_rec_button()
        self.page_rec.refresh_active()
        self.page_rec.refresh_files()
        self.page_epg.grid.viewport().update()

    def update_rec_button(self):
        on = bool(self.current and self.rec_for(self.current))
        self.btn_rec.setText(self.clean(T("⏹ Zastavit") if on else T("🔴 Nahrát")))
        self.set_btn_icon(self.btn_rec, "stop" if on else "rec", color="#ffffff" if on else "#ef4444")
        self.btn_rec.setObjectName("RecOn" if on else "RecBtn")
        self.btn_rec.style().unpolish(self.btn_rec); self.btn_rec.style().polish(self.btn_rec)

    def tick_rec(self):
        now = time.time()
        self._tick_n += 1
        for r in list(self.recs):
            if r.deadline and now >= r.deadline:
                self.stop_recording(r)
        if not self.recs:
            return
        e = int(now - self.recs[0].start)
        m, s = divmod(e, 60); h, m = divmod(m, 60)
        t = "%02d:%02d:%02d" % (h, m, s)
        self.set_rec_text("%s REC%s %s" % ("●" if e % 2 == 0 else "○",
                                                " ×%d" % len(self.recs) if len(self.recs) > 1 else "", t))
        if self.current:
            r = self.rec_for(self.current)
            if r:
                e2 = int(now - r.start); m, s = divmod(e2, 60); h, m = divmod(m, 60)
                self.btn_rec.setText("%02d:%02d:%02d" % (h, m, s))
        if self._tick_n % 10 == 0:
            self.check_disk()

    def check_disk(self):
        try:
            folder = self.cfg["rec_dir"] if os.path.isdir(self.cfg["rec_dir"]) else HOME
            free = shutil.disk_usage(folder).free / 1e9
        except Exception:
            return
        lim = self.cfg["min_free_gb"]
        if lim and free < lim:
            self.stop_all_recordings()
            self.set_status(T("⚠️ Dochází místo na disku – nahrávání zastaveno."))
            self.notify(T("⚠️ Dochází místo na disku – nahrávání zastaveno."))
        elif lim and free < 2 * lim and not self._disk_warned:
            self._disk_warned = True
            self.set_status(T("⚠️ Málo místa na disku (%.1f GB).") % free)
            self.notify(T("⚠️ Málo místa na disku (%.1f GB).") % free)

    def notify(self, msg):
        if self.tray:
            self.tray.showMessage(APP_NAME, msg, QSystemTrayIcon.MessageIcon.Warning, 6000)

    def check_schedule(self):
        now = datetime.now()
        due = [s for s in self.cfg["schedules"] if datetime.fromisoformat(s["start"]) <= now]
        if not due:
            return
        self.cfg["schedules"] = [s for s in self.cfg["schedules"] if s not in due]
        self.cfg.save()
        for s in due:
            end = datetime.fromisoformat(s["start"]).timestamp() + s["minutes"] * 60
            remain = (end - time.time()) / 60
            if remain <= 0.5:
                continue
            ch = {"name": s["name"], "url": s["url"], "group": "", "logo": "", "tvg_id": s.get("tvg_id", ""), "alts": s.get("alts") or []}
            self.start_recording(ch, remain, s.get("title", ""), s.get("opts"), s.get("job", ""))
            self.notify("🔴 %s: %s" % (s["name"], s.get("title", "")))

    # ------------------------------------------------------------ zdravi kanalu
    def start_health(self, *_):
        if self.health_worker and self.health_worker.isRunning():
            return
        mode = self.cfg["health_mode"]
        index = {c["url"]: c for c in self.raw_channels}
        keep = set(self.cfg["favorites"]) | {u for l in self.cfg["lists"].values() for u in l}
        scope = S.selected_countries(self.cfg) | S.browsed_countries(self.cfg)
        index = {u: c for u, c in index.items() if u in keep or self.in_scope(c, scope)}
        urls = [u for u in index if u in keep] if mode == "fav" else \
            [u for u in index if u in keep] + [u for u in index if u not in keep]
        ttl = self.cfg["health_ttl"] * 60
        if ttl:
            now = time.time()
            urls = [u for u in urls if now - self.health_ts.get(u, 0) > ttl]
        if not urls:
            self.upd_label.hide(); self.upd_bar.hide()
            return
        self.upd_label.show(); self.upd_bar.show(); self.upd_bar.setRange(0, len(urls)); self.upd_bar.setValue(0)
        self.upd_label.setText(T("Kontrola funkčnosti kanálů 0/%d") % len(urls))
        w = HealthWorker(urls, self.cfg["health_workers"], self.cfg["health_timeout"])
        w.throttle = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        w.progress.connect(self.on_health_progress)
        w.partial.connect(self.on_health_partial)
        w.done.connect(self.on_health)
        self.health_worker = w
        w.start()

    def on_health_progress(self, a, b):
        self.upd_bar.setRange(0, b); self.upd_bar.setValue(a)
        self.upd_label.setText(T("Kontrola funkčnosti kanálů %d/%d") % (a, b))

    def on_health_partial(self, res):
        self.health.update(res)
        now = time.time()
        for u in res:
            self.health_ts[u] = now
        self.lst.viewport().update()
        self.page_home.later()

    def on_health(self, res):
        self.health.update(res)
        now = time.time()
        for u in res:
            self.health_ts[u] = now
        ok = sum(1 for v in res.values() if v)
        self.set_status(T("Kontrola dokončena: %d funkčních, %d nefunkčních.") % (ok, len(res) - ok))
        self.upd_label.hide(); self.upd_bar.hide()
        self.rebuild_channels()
        self.rebuild_groups()
        self.refilter()

    # ------------------------------------------------------------ dialogy / menu
    # ------------------------------------------------------------ vzdálené ovládání z mobilu
    def remote_pin(self):
        if not self.cfg["remote_pin"]:
            import random
            self.cfg["remote_pin"] = "%06d" % random.SystemRandom().randrange(1000000)
            self.cfg.save()
        return self.cfg["remote_pin"]

    def remote_name(self):
        import socket
        return self.cfg["remote_name"] or ("TV Watch – " + socket.gethostname())

    def remote_init(self):
        self.remote = RemoteServer(self.remote_pin, self.remote_name, VERSION, self)
        self.remote.request.connect(self.on_remote)
        self.apply_remote()

    def apply_remote(self):
        if hasattr(self, "sync"):          # při spouštění se volá ještě před synchronizací
            self.sync.apply_role()

    def remote_state(self):
        c = self.current
        return {"ok": True, "name": self.remote_name(),
                "current": ({"name": c["name"], "url": c["url"], "logo": c.get("logo", ""), "group": c.get("group", "")} if c else None),
                "playing": self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState,
                "volume": int(self.cfg["volume"]), "muted": bool(self.audio.isMuted()), "fullscreen": self.isFullScreen()}

    def on_remote(self, r):
        try:
            d, op = r.data, r.op
            if op == "state":
                r.res = self.remote_state()
            elif op == "channels":
                scope = S.selected_countries(self.cfg)
                allc = str(d.get("all", "")) in ("1", "true")
                favs = set(self.cfg["favorites"])
                out = [{"name": c["name"], "url": c["url"], "group": c.get("group", ""), "logo": c.get("logo", ""),
                        "country": c.get("country", ""), "fav": c["url"] in favs}
                       for c in self.channels if allc or self.in_scope(c, scope) or c["url"] in favs]
                r.res = {"ok": True, "channels": out}
            elif op in ("play", "cast"):
                url = str(d.get("url", ""))
                if not url.startswith(("http://", "https://", "rtmp://", "rtsp://", "udp://")):
                    r.res = {"ok": False, "error": "bad url"}
                else:
                    ch = next((c for c in self.channels if c["url"] == url), None)
                    if ch is None:
                        ch = {"name": str(d.get("name") or url)[:120], "url": url, "group": T("Z mobilu"), "logo": str(d.get("logo") or ""),
                              "tvg_id": "", "country": "", "src": "remote", "srcs": ["remote"], "quality": "", "alts": []}
                    self.play_channel(ch)
                    r.res = self.remote_state()
            elif op == "cmd":
                cmd = str(d.get("cmd", ""))
                if cmd == "toggle": self.toggle_play()
                elif cmd == "pause": self.pause()
                elif cmd == "play": self.resume()
                elif cmd == "stop": self.stop_play()
                elif cmd == "next": self.next_channel()
                elif cmd == "prev": self.prev_channel()
                elif cmd == "mute": self.toggle_mute()
                elif cmd == "fullscreen": self.toggle_fs()
                elif cmd == "volume":
                    self.vol.setValue(max(0, min(100, int(d.get("value", 50)))))
                elif cmd == "vol_up": self.vol.setValue(min(100, self.vol.value() + 5))
                elif cmd == "vol_down": self.vol.setValue(max(0, self.vol.value() - 5))
                else:
                    r.res = {"ok": False, "error": "unknown cmd"}
                    return
                r.res = self.remote_state()
        except Exception as e:
            log.exception("remote")
            r.res = {"ok": False, "error": str(e)}
        finally:
            r.ev.set()

    def open_settings(self):
        self.set_page(4)

    def pick_theme(self, theme=None, accent=None):
        """Motiv z Nastavení se ukáže hned."""
        if theme:
            self.cfg["theme"] = theme
        if accent:
            self.cfg["accent"] = accent
        self.cfg.save()
        self.apply_theme()

    def after_settings(self, d, changed):
        if not changed:
            return
        self.apply_remote()
        self.start_probe()
        self.rebuild_channels(); self.refilter()
        self.refresh_epg()
        self.set_status(T("Nastavení uloženo."))
        if d.lang0 != self.cfg["lang"]:
            QMessageBox.information(self, APP_NAME, T("Jazyk se změní po restartu aplikace."))

    def open_recordings(self):
        self.set_page(2)

    def open_schedule(self, ch=None):
        ch = ch if isinstance(ch, dict) else self.current
        ScheduleDialog(self.cfg, ch, self).exec()

    def set_sleep(self, mins):
        self.sleep_timer.stop()
        if mins:
            self.sleep_timer.start(mins * 60000)

    def on_sleep(self):
        self.stop_play()

    def set_on_top(self, on):
        self.cfg["always_on_top"] = bool(on)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, bool(on))
        self.show()

    def open_external(self):
        if not self.current:
            return
        cands = ["mpv", "vlc"]
        if IS_WIN:
            for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
                cands.append(os.path.join(base, "VideoLAN", "VLC", "vlc.exe"))
                cands.append(os.path.join(base, "mpv", "mpv.exe"))
        for exe in cands:
            p = exe if os.path.isabs(exe) and os.path.exists(exe) else shutil.which(exe)
            if p:
                subprocess.Popen([p, self.urls[self.url_idx]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
        self.set_status("Nenalezen mpv ani VLC.")

    def about(self):
        QMessageBox.about(self, APP_NAME, "<b>%s %s</b><br>IPTV přehrávač v PyQt6.<br><br>"
                          "F fullscreen • Mezerník pauza • M ztlumit • N/P kanály • S snímek • Ctrl+R nahrávat • "
                          "Ctrl+D oblíbený • G program • I statistiky • W mini • T vždy nahoře • Ctrl+↑/↓ hlasitost" %
                          (APP_NAME, VERSION))

    # ------------------------------------------------------------ fullscreen / mini
    def set_fullscreen(self, on):
        self._fs_on = on
        self.fit_controls()
        if on:
            self._prev_page = self.stack.currentIndex()
            self.stack.setCurrentIndex(0)
        for w in (self.sidebar_box, self.nav, self.headbar, self.deck, self.stats_label):
            w.setVisible(not on and (w is not self.stats_label or self.act_stats.isChecked()))
        if on:
            self.mainv.setContentsMargins(0, 0, 0, 0)
            self.mainv.setSpacing(0)
            self.stage.setObjectName("StageFs"); self.stage.setStyleSheet("QFrame#StageFs { background: #000; }")
            self.deckv.removeWidget(self.controls_wrap)
            self.controls_l.setContentsMargins(14, 10, 14, 10)
            self.stage_grid.addWidget(self.controls_wrap, 0, 0, Qt.AlignmentFlag.AlignBottom)
            self.cwl.setContentsMargins(40, 0, 40, 32)
            self.controls_wrap.raise_()
            self.fs_title.setText(self.current["name"] if self.current else "")
            self.showFullScreen()
        else:
            self.stage.setObjectName("Stage"); self.stage.setStyleSheet("")
            self.stage_grid.removeWidget(self.controls_wrap)
            self.deckv.addWidget(self.controls_wrap)
            self.controls_l.setContentsMargins(0, 0, 0, 0)
            self.cwl.setContentsMargins(0, 0, 0, 0)
            self.mainv.setContentsMargins(*self.MARG); self.mainv.setSpacing(8)
            self.video.unsetCursor()
            self.showNormal()
            self.set_page(self._prev_page)
        self.set_btn_icon(self.btn_fs, "exit-fullscreen" if on else "fullscreen", True)
        self.refresh_icons(); self.style_overlay()
        self._last_move = time.time()
        self.show_overlay(True)

    def toggle_fs(self):
        if self.mini:
            self.toggle_mini()
        self.set_fullscreen(not self.isFullScreen())

    def toggle_mini(self):
        if not self.mini:
            if self.isFullScreen():
                self.set_fullscreen(False)
            self._normal_geo = self.saveGeometry()
            self._mini_page = self.stack.currentIndex()
            self.stack.setCurrentIndex(0)
            self.mini = True
            for w in (self.sidebar_box, self.nav, self.headbar, self.deck, self.stats_label):
                w.hide()
            self.mainv.setContentsMargins(0, 0, 0, 0); self.mainv.setSpacing(0)
            self.controls_wrap.hide()
            self.setMinimumSize(320, 180)
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
            self.show(); self.resize(480, 270)
        else:
            self.mini = False
            flags = self.windowFlags() & ~Qt.WindowType.FramelessWindowHint
            if not self.cfg["always_on_top"]:
                flags &= ~Qt.WindowType.WindowStaysOnTopHint
            self.setWindowFlags(flags)
            for w in (self.sidebar_box, self.nav, self.headbar, self.deck):
                w.show()
            self.stats_label.setVisible(self.act_stats.isChecked())
            self.mainv.setContentsMargins(*self.MARG); self.mainv.setSpacing(8)
            self.setMinimumSize(1240, 700)
            self.show()
            if self._normal_geo:
                self.restoreGeometry(self._normal_geo)
            self.set_page(getattr(self, "_mini_page", 0))
        self.show_overlay(True)

    def exit_special(self):
        if self.isFullScreen():
            self.set_fullscreen(False)
        elif self.mini:
            self.toggle_mini()

    def hide_controls(self):
        self.show_overlay(False)

    def set_rec_text(self, t):
        self.rec_label.setText(t)
        self.rec_label.setVisible(bool(t))

    def set_page(self, i):
        cur = self.stack.currentWidget()
        if isinstance(cur, HostPage) and self.stack.currentIndex() != i:
            cur.leave()                            # změny se při odchodu ze stránky samy uloží
        nxt = self.stack.widget(i)
        if isinstance(nxt, HostPage):
            nxt.open()
        self.stack.setCurrentIndex(i)
        nxt.setFocus()
        if not (self.isFullScreen() or self.mini):
            self.sidebar_box.setVisible(i == 0)       # seznam kanálů jen u přehrávače, ostatní stránky mají celou šířku
        for b in self.head_tools:
            b.setVisible(i == 0)
        for b in self.nav_btns:
            b.setChecked(b.page == i)
        if i == 2:
            self.page_rec.refresh()
        self.show_overlay(True)

    def play_from_page(self, ch):
        if not (self.current and self.current["url"] == ch["url"] and self.want_play):   # co už hraje, se nespouští znovu
            self.play_channel(ch)
        self.set_page(0)

    def update_overlay_state(self):
        self.fit_controls()

    def show_overlay(self, on):
        if self.stack.currentIndex() != 0:
            return
        fs = self.isFullScreen()
        self.controls_wrap.setVisible((on or not fs) and not self.mini)
        self.fs_title.setVisible(on and fs)
        if fs:
            if on:
                self.video.unsetCursor()
            else:
                self.video.setCursor(Qt.CursorShape.BlankCursor)

    def poll_ui(self):
        """Ovládání přes video se samo schová; ukáže se pohybem myši nebo při pauze."""
        if self.stack.currentIndex() != 0 or not self.isVisible() or not self.isFullScreen():
            return
        now = time.time()
        pos = QCursor.pos()
        over = self.stage.rect().contains(self.stage.mapFromGlobal(pos))
        if pos != self._last_pos and over:
            self._last_move = now
        self._last_pos = pos
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        busy = QApplication.activePopupWidget() is not None or self.controls_wrap.underMouse() \
            or self.seekbar.isSliderDown() or self.vol.isSliderDown()
        show = (not playing) or busy or (over and now - self._last_move < 2.8)
        if show != self.controls_wrap.isVisible():
            self.show_overlay(show)

    def eventFilter(self, obj, ev):
        if obj is self.video:
            t = ev.type()
            if t == QEvent.Type.MouseButtonDblClick:
                if self.mini:
                    self.toggle_mini()
                else:
                    self.toggle_fs()
                return True
            elif t == QEvent.Type.MouseButtonPress and self.mini and ev.button() == Qt.MouseButton.LeftButton:
                wh = self.windowHandle()
                if wh:
                    wh.startSystemMove()
                return True
            elif t == QEvent.Type.Wheel:
                self.vol.setValue(self.vol.value() + (5 if ev.angleDelta().y() > 0 else -5)); return True
        return super().eventFilter(obj, ev)

    # ------------------------------------------------------------ ukonceni
    def quit_app(self):
        self._quitting = True
        self.close()

    def closeEvent(self, event):
        if not self._quitting and self.tray and self.cfg["close_to_tray"]:
            self.pause()
            self.hide()
            if self.recs or self.cfg["schedules"] or self.cfg["series_rules"] or self.cfg["server"]:
                self.tray.showMessage(APP_NAME, T("TV Watch běží na pozadí"), QSystemTrayIcon.MessageIcon.Information, 3000)
            event.ignore()
            return
        self._quitting = True
        if self.health_worker and self.health_worker.isRunning():
            self.health_worker.stop()
        self.save_vod_pos()
        self.stop_all_recordings()
        if self.ts_active:
            self.stop_timeshift()
        self.sync.stop()
        self.cfg["geometry"] = bytes(self.saveGeometry().toHex()).decode()
        self.cfg.save()
        self.stop_play()
        self._watch.stop()
        self.logos.stop()
        self.hub.queue.clear()
        if self.epg_worker:
            self.epg_worker.stop()
        self.hide()
        for j in list(self._closing_jobs):          # nahrávky se musí v pořádku uzavřít
            j.wait(12000)
        shutil.rmtree(TS_DIR, ignore_errors=True)
        for t in [self.probe, self.health_worker, self.logos, self.epg_worker, *self.hub.running.values()]:
            if t:
                t.wait(1500)
        event.accept()
        QApplication.quit()


def setup_logging():
    os.makedirs(CACHE_DIR, exist_ok=True)
    h = RotatingFileHandler(LOG_FILE, maxBytes=500_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)

    def hook(et, ev, tb):
        log.error("Neosetřená výjimka", exc_info=(et, ev, tb))
        sys.__excepthook__(et, ev, tb)
    sys.excepthook = hook


def main():
    setup_logging()
    cloud.setup_tls()
    try:                             # tvrdý pád (ovladač, ffmpeg) zanechá stopu v crash.log
        crash = open(os.path.join(CACHE_DIR, "crash.log"), "a", encoding="utf-8")
        crash.write("--- %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), VERSION)); crash.flush()
        faulthandler.enable(crash)
    except Exception:
        log.exception("crash.log")
    if not Config()["hw_decode"]:
        os.environ["QT_FFMPEG_DECODING_HW_DEVICE_TYPES"] = ","
    sys.setswitchinterval(0.002)     # častější předávání GIL: okno a video nečekají na vlákna na pozadí
    args = sys.argv[1:]
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(app_icon())
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("cz.marek.tvwatch")
        except Exception:
            pass

    name = "tvwatch-%s" % (os.getuid() if hasattr(os, "getuid") else os.environ.get("USERNAME", "user"))
    sock = QLocalSocket()
    sock.connectToServer(name)
    if sock.waitForConnected(300):
        sock.write(b"show"); sock.flush(); sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.listen(name)

    hidden = "--minimized" in args or Config()["start_minimized"]
    w = Win()
    if w.tray:
        app.setQuitOnLastWindowClosed(False)

    def on_conn():
        c = server.nextPendingConnection()
        if c:
            c.waitForReadyRead(200)
            w.show_window()
    server.newConnection.connect(on_conn)

    if not (hidden and w.tray):
        w.show()
    code = app.exec()
    logging.shutdown()
    sys.stdout and sys.stdout.flush()
    os._exit(code)                   # vlákna čekající na síť už nesmí ukončení zdržet ani shodit
