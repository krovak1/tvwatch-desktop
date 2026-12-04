"""Načítání a sloučení více zdrojů (playlistů) s lokální mezipamětí."""
import json
import logging
import os
import time
import urllib.request

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from .config import UA, CACHE_DIR
from .m3u import parse_m3u
from . import sources as S

log = logging.getLogger("tvwatch")
SRC_CACHE = os.path.join(CACHE_DIR, "sources")


class SrcLoader(QThread):
    done = pyqtSignal(str, list, list, str)   # id, kanály, EPG z hlavičky, chyba

    def __init__(self, sid, src):
        super().__init__()
        self.sid, self.src = sid, src

    def run(self):
        try:
            if self.src.startswith("file://") or os.path.exists(self.src):
                path = self.src.replace("file:///", "/" if os.name != "nt" else "").replace("file://", "")
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    data = f.read()
            else:
                req = urllib.request.Request(S.raw_url(self.src), headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=25) as r:
                    data = r.read().decode("utf-8", "ignore")
            chans, epg = parse_m3u(data)
            if not chans:
                raise ValueError("v seznamu nejsou žádné kanály")
            self.done.emit(self.sid, chans, epg, "")
        except Exception as e:
            log.warning("Zdroj %s: %s", self.sid, e)
            self.done.emit(self.sid, [], [], str(e))


class SourceHub(QObject):
    progress = pyqtSignal(int, int, str)     # hotovo, celkem, název
    source_done = pyqtSignal(str)
    finished = pyqtSignal()

    MAX_PARALLEL = 4

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.data = {}      # sid -> {"chans","epg","ts","err"}
        self.queue, self.running = [], {}
        self.total = self.done_n = 0

    # ------------------------------------------------------------ zdroje
    def sources(self):
        return S.all_sources(self.cfg)

    def enabled(self):
        return [s for s in self.sources() if s["enabled"]]

    def by_id(self, sid):
        return next((s for s in self.sources() if s["id"] == sid), None)

    def busy(self):
        return bool(self.queue or self.running)

    def status(self, sid):
        d = self.data.get(sid)
        if not d:
            return {"n": 0, "ts": 0, "err": ""}
        return {"n": len(d["chans"]), "ts": d["ts"], "err": d["err"]}

    # ------------------------------------------------------------ cache
    def _cpath(self, sid):
        return os.path.join(SRC_CACHE, sid + ".json")

    def load_cache(self, sids=None):
        n = 0
        for s in self.enabled():
            if sids is not None and s["id"] not in sids:
                continue
            try:
                with open(self._cpath(s["id"]), "r", encoding="utf-8") as f:
                    d = json.load(f)
                self.data[s["id"]] = {"chans": d["chans"], "epg": d.get("epg", []), "ts": d.get("ts", 0), "err": ""}
                n += 1
            except Exception:
                pass
        return n

    def _save_cache(self, sid):
        try:
            os.makedirs(SRC_CACHE, exist_ok=True)
            d = self.data[sid]
            with open(self._cpath(sid), "w", encoding="utf-8") as f:
                json.dump({"ts": d["ts"], "epg": d["epg"], "chans": d["chans"]}, f, ensure_ascii=False)
        except Exception:
            log.exception("cache zdroje %s", sid)

    def drop_cache(self, sid):
        self.data.pop(sid, None)
        try:
            os.remove(self._cpath(sid))
        except OSError:
            pass

    # ------------------------------------------------------------ načítání
    def refresh(self, sids=None):
        """Zařadí zdroje do fronty (None = všechny zapnuté)."""
        want = [s["id"] for s in self.enabled() if sids is None or s["id"] in sids]
        want = [w for w in want if w not in self.queue and w not in self.running]
        if not want:
            if not self.busy():
                self.finished.emit()
            return
        if not self.busy():
            self.total = self.done_n = 0
        self.queue += want
        self.total += len(want)
        self._pump()

    def _pump(self):
        while self.queue and len(self.running) < self.MAX_PARALLEL:
            sid = self.queue.pop(0)
            src = self.by_id(sid)
            if not src:
                self.done_n += 1
                continue
            t = SrcLoader(sid, src["url"])
            t.done.connect(self._on_done)
            self.running[sid] = t
            t.start()
        if not self.running and not self.queue:
            self.finished.emit()

    def _on_done(self, sid, chans, epg, err):
        t = self.running.pop(sid, None)
        if t:
            t.wait(1000)
        src = self.by_id(sid)
        if err:
            old = self.data.get(sid)
            if old:
                old["err"] = err          # ponecháme starší data z mezipaměti
            else:
                self.data[sid] = {"chans": [], "epg": [], "ts": 0, "err": err}
        else:
            if src and src.get("epg"):
                epg = list(epg) + [u.strip() for u in src["epg"].split(",") if u.strip()]
            self.data[sid] = {"chans": chans, "epg": epg, "ts": time.time(), "err": ""}
            self._save_cache(sid)
        self.done_n += 1
        self.progress.emit(self.done_n, self.total, src["name"] if src else sid)
        self.source_done.emit(sid)
        self._pump()

    # ------------------------------------------------------------ sloučení
    def collect(self):
        """Vrátí (kanály ze všech zapnutých zdrojů bez duplicitních URL, EPG URL z hlaviček)."""
        out, by_url, epgs = [], {}, []
        for s in self.enabled():
            d = self.data.get(s["id"])
            if not d:
                continue
            for u in d["epg"]:
                if u not in epgs:
                    epgs.append(u)
            for c in d["chans"]:
                u = c["url"]
                if u in by_url:
                    if s["id"] not in by_url[u]["srcs"]:
                        by_url[u]["srcs"].append(s["id"])
                    continue
                ch = dict(c)
                ch["srcs"] = [s["id"]]
                ch["src"] = s["name"]
                if not ch.get("country") and s.get("cc"):
                    ch["country"] = s["cc"]
                if not ch.get("lang") and s.get("lang"):
                    ch["lang"] = s["lang"]
                by_url[u] = ch
                out.append(ch)
        return out, epgs
