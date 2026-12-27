import os
import sys
import json

APP_ID = "tvwatch"
APP_NAME = "TV Watch"
VERSION = "6.1"
IS_WIN = sys.platform.startswith("win")

HOME = os.path.expanduser("~")
if IS_WIN:
    CFG_DIR = os.path.join(os.environ.get("APPDATA", HOME), "TVWatch")
    CACHE_DIR = os.path.join(os.environ.get("LOCALAPPDATA", HOME), "TVWatch", "cache")
    DEFAULT_REC_DIR = os.path.join(HOME, "Videos", "TV_Recordings")
else:
    CFG_DIR = os.path.join(HOME, ".config", "tvwatch")
    CACHE_DIR = os.path.join(HOME, ".cache", "tvwatch")
    DEFAULT_REC_DIR = os.path.join(HOME, "TV_Recordings")
CFG_FILE = os.path.join(CFG_DIR, "config.json")
OLD_FAV_FILE = os.path.join(HOME, ".tvwatch_fav.json")
LOGO_DIR = os.path.join(CACHE_DIR, "logos")
EPG_DIR = os.path.join(CACHE_DIR, "epg")
TS_DIR = os.path.join(CACHE_DIR, "timeshift")
LOG_FILE = os.path.join(CACHE_DIR, "log.txt")
HEALTH_FILE = os.path.join(CACHE_DIR, "health.json")
SHOT_DIR = os.path.join(HOME, "Pictures", "TV_Screenshots")
AUTOSTART_FILE = os.path.join(HOME, ".config", "autostart", "tvwatch.desktop")
UA = "Mozilla/5.0 (X11; Linux x86_64)" if not IS_WIN else "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

BASE = "https://iptv-org.github.io/iptv/countries/%s.m3u"
COUNTRIES = {
    "Česko": "cz", "Slovensko": "sk", "Velká Británie": "uk", "Německo": "de",
    "Rakousko": "at", "Polsko": "pl", "Francie": "fr", "Španělsko": "es",
    "Itálie": "it", "USA": "us",
}
EXTRA = {"Free-TV (svět)": "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"}
EPG_DEFAULTS = [
    "https://epgshare01.online/epgshare01/epg_ripper_%s1.xml.gz",   # %s = velké písmeno země (CZ, SK, DE …)
    "https://iptv-epg.org/files/epg-%s.xml.gz",
    "https://xmltv.live/epg/%s.xml.gz",
]
SRC_CUSTOM = "⊕ "

# Motivy jsou stejné jako v AudioForge a NewsForge.
ACCENTS = {"Podle motivu": "", "Tyrkysová": "#14b8a6", "Modrá": "#3b82f6", "Fialová": "#8b5cf6",
           "Zelená": "#10b981", "Oranžová": "#f59e0b", "Růžová": "#ec4899", "Červená": "#ef4444"}
THEMES = {
    "Tmavý": dict(bg="#0d1014", side="#11151a", panel="#161b21", card="#1c222a", border="#262d36",
                  fg="#e8ebf0", dim="#8a94a3", hover="#232a33", seg="#12171c", sel="#123a3a",
                  accent="#14b8a6", accent2="#0ea5e9", ok="#22c55e", warn="#f59e0b", danger="#ef4444", dark="1"),
    "Světlý": dict(bg="#f3f5f8", side="#ffffff", panel="#ffffff", card="#f0f3f6", border="#dde3ea",
                   fg="#141a22", dim="#5f6b7a", hover="#e8edf2", seg="#e9eef3", sel="#d5f0ec",
                   accent="#0d9488", accent2="#0284c7", ok="#16a34a", warn="#d97706", danger="#dc2626", dark=""),
    "Mušle": dict(bg="#f4f2f8", side="#ece9f4", panel="#ffffff", card="#f4f1f9", border="#ddd7e8",
                  fg="#1c1e35", dim="#6a6782", hover="#e8e3f2", seg="#ebe7f4", sel="#e1ddf3",
                  accent="#3d4a8f", accent2="#7b5aa6", ok="#17876a", warn="#c07812", danger="#c0334f",
                  dark="", nacre="1"),
    "Retro": dict(bg="#1d1d2b", side="#232334", panel="#29293d", card="#323249", border="#45455f",
                  fg="#e6e6ef", dim="#9c9cb6", hover="#3b3b56", seg="#232334", sel="#1f4a2b",
                  accent="#2ee62e", accent2="#c9a63a", ok="#2ee62e", warn="#e6b422", danger="#ef4444", dark="1"),
    "Jantar": dict(bg="#12100c", side="#17140f", panel="#1f1b14", card="#28231a", border="#3a3224",
                   fg="#f3ead9", dim="#a89a80", hover="#332c20", seg="#17140f", sel="#46320e",
                   accent="#f59e0b", accent2="#ea580c", ok="#84cc16", warn="#f59e0b", danger="#ef4444", dark="1"),
    "Neon": dict(bg="#0e0a18", side="#130d21", panel="#1a122c", card="#221839", border="#33254f",
                 fg="#f1ebff", dim="#9d8fc0", hover="#2d2049", seg="#130d21", sel="#471e49",
                 accent="#ec4899", accent2="#8b5cf6", ok="#22d3ee", warn="#fbbf24", danger="#f43f5e", dark="1"),
}
THEME_ORDER = list(THEMES)


def accent_color(theme, accent):
    """Barva zvýraznění: vlastní, nebo (výchozí) podle motivu jako v ostatních aplikacích."""
    return ACCENTS.get(accent) or THEMES.get(theme, THEMES["Tmavý"])["accent"]


DEFAULT_CFG = {
    "lang": "cs", "theme": "Tmavý", "accent": "Podle motivu", "ui_v": 4, "volume": 70, "muted": False,
    "source": "Česko", "last_channel": None, "autoplay_last": False,
    "auto_reconnect": True, "rec_mode": None, "rec_quality": "Střední",
    "rec_dir": DEFAULT_REC_DIR, "always_on_top": False,
    "geometry": "", "playlists": [], "favorites": {}, "recent": [],
    "schedules": [], "series_rules": [],
    "gpu": "", "seg_minutes": 60, "min_free_gb": 2,
    "epg_enabled": True, "epg_custom": "", "epg_pad_before": 1, "epg_pad_after": 5,
    "merge_dups": True, "hide_dead": True,
    "close_to_tray": True, "start_minimized": False, "timeshift_minutes": 30,
    "ffmpeg_path": "",
    "rec_opts": None, "rec_profiles": {}, "nav_page": 0,
    "sources_enabled": None, "sources_custom": [], "filter": {}, "lists": {}, "list_current": "",
    "update_on_start": True, "health_mode": "all", "health_ttl": 0, "health_workers": 12, "health_timeout": 6, "hw_decode": True,
    "epg_countries": "cz,sk",
    "countries": ["CZ", "SK"], "countries_browsed": [], "advanced_filters": False,
    "cloud": "", "cloud_synced": 0, "server": False, "server_key": "", "server_since": 0, "share_only_rec": False, "server_days": 14, "home_rows": [], "trouble": {},
    "remote_enabled": True, "remote_pin": "", "remote_name": "",
}


class Config:
    on_save = None          # synchronizace se tu dozví o změně nastavení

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
                            self.d["favorites"][u] = {"name": u.rsplit("/", 1)[-1][:40] or u, "url": u,
                                                      "group": "Ostatní", "logo": ""}
                except Exception:
                    pass
        self._migrate()

    def _migrate(self):
        """Starý formát (rec_mode + rec_quality, jeden zdroj) -> nový."""
        from . import recopts, sources
        if self.d.get("ui_v", 0) < 4:               # nový vzhled: barva podle motivu (jako ostatní aplikace)
            self.d["accent"] = "Podle motivu"
            self.d["ui_v"] = 4
        if self.d.get("theme") not in THEMES:
            self.d["theme"] = "Tmavý"
        if self.d.get("sources_enabled") is None:
            old = self.d.get("source")
            en = {s["id"]: s.get("default", False) for s in sources.catalog()}
            by_name = {s["name"]: s["id"] for s in sources.catalog()}
            if old in by_name:
                en[by_name[old]] = True
            for pl in self.d.get("playlists", []) or []:
                cid = sources.custom_id(pl["name"], pl["url"])
                if not any(c["id"] == cid for c in self.d["sources_custom"]):
                    self.d["sources_custom"].append({"id": cid, "name": pl["name"], "url": pl["url"], "cc": "", "epg": ""})
                en[cid] = True
            self.d["sources_enabled"] = en
        if not self.d.get("rec_opts"):
            old = self.d.get("rec_mode")
            enc = {"x265": "libx265", "vaapi": "hevc_vaapi", "amf": "hevc_amf", "nvenc": "hevc_nvenc",
                   "qsv": "hevc_qsv", "copy": "copy"}.get(old, "libx265")
            q = {"Vysoká": 22, "Střední": 26, "Nízká": 30}.get(self.d.get("rec_quality"), 26)
            self.d["rec_opts"] = recopts.full({
                "encoder": enc, "quality": q, "container": "ts" if enc == "copy" else "mkv",
                "audio": "copy" if enc == "copy" else "aac", "seg_minutes": self.d.get("seg_minutes", 0)})
        else:
            self.d["rec_opts"] = recopts.full(self.d["rec_opts"])

    def __getitem__(self, k):
        return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v

    def get(self, k, default=None):
        return self.d.get(k, default)

    def save(self):
        try:
            os.makedirs(CFG_DIR, exist_ok=True)
            tmp = CFG_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.d, f, ensure_ascii=False, indent=1)
            os.replace(tmp, CFG_FILE)
            if self.on_save:
                self.on_save()
        except Exception as e:
            print("Chyba ukládání konfigurace:", e)


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _win_run_command():
    if getattr(sys, "frozen", False):
        return '"%s" --minimized' % sys.executable
    pyw = sys.executable
    if pyw.lower().endswith("python.exe"):
        pyw = pyw[:-10] + "pythonw.exe"
    run = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run.py")
    return '"%s" "%s" --minimized' % (pyw, run)


def set_autostart(on):
    try:
        if IS_WIN:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, "TVWatch", 0, winreg.REG_SZ, _win_run_command())
                else:
                    try:
                        winreg.DeleteValue(k, "TVWatch")
                    except FileNotFoundError:
                        pass
        elif on:
            os.makedirs(os.path.dirname(AUTOSTART_FILE), exist_ok=True)
            with open(AUTOSTART_FILE, "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nType=Application\nName=TV Watch\nExec=tvwatch --minimized\n"
                        "Icon=tvwatch\nX-GNOME-Autostart-enabled=true\nTerminal=false\n")
        elif os.path.exists(AUTOSTART_FILE):
            os.remove(AUTOSTART_FILE)
    except Exception as e:
        print("Autostart:", e)


def autostart_enabled():
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as k:
                winreg.QueryValueEx(k, "TVWatch")
                return True
        except Exception:
            return False
    return os.path.exists(AUTOSTART_FILE)
