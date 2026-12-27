import hashlib
import json
import logging
import os
import queue
import subprocess
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QImage, QImageReader

from .config import UA, LOGO_DIR, EPG_DIR, CACHE_DIR, HEALTH_FILE
from .epg import EpgData, parse_xmltv
from .m3u import parse_m3u
from . import media

log = logging.getLogger("tvwatch")


class Loader(QThread):
    done = pyqtSignal(list, str, bool, list)

    def __init__(self, label, src):
        super().__init__()
        self.label, self.src = label, src

    def run(self):
        try:
            if self.src.startswith("file://") or os.path.exists(self.src):
                with open(self.src.replace("file:///", "/" if os.name != "nt" else "").replace("file://", ""),
                          "r", encoding="utf-8", errors="ignore") as f:
                    data = f.read()
            else:
                req = urllib.request.Request(self.src, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read().decode("utf-8", "ignore")
            chans, epg = parse_m3u(data)
            self.done.emit(chans, self.label, True, epg)
        except Exception as e:
            log.warning("Loader %s: %s", self.label, e)
            self.done.emit([], "%s: %s" % (self.label, e), False, [])


class ModeProbe(QThread):
    """Zjisti dostupne nahravaci rezimy (skutecny test HW enkoderu) mimo GUI vlakno."""
    done = pyqtSignal(list, list)

    def __init__(self, ffmpeg, gpu):
        super().__init__()
        self.ffmpeg, self.gpu = ffmpeg, gpu

    def run(self):
        try:
            modes, notes = media.detect_modes(self.ffmpeg, self.gpu)
        except Exception as e:
            log.exception("probe")
            modes, notes = [media.MODE_COPY], [str(e)]
        self.done.emit(modes, notes)


class LogoWorker(QThread):
    """Stahuje, dekóduje a zmenšuje loga mimo okno. Loga z mezipaměti mají přednost před stahováním."""
    ready = pyqtSignal(str, QImage)
    SIZE = 96

    def __init__(self):
        super().__init__()
        self.q = queue.PriorityQueue()
        self.seen = set()
        self._stop = False
        self._n = 0

    @staticmethod
    def path_for(url):
        return os.path.join(LOGO_DIR, hashlib.md5(url.encode()).hexdigest() + ".img")

    def request(self, url):
        if url and url.startswith("http") and url not in self.seen:
            self.seen.add(url)
            self._n += 1
            self.q.put((0 if os.path.exists(self.path_for(url)) else 1, self._n, url))

    def _one(self):
        while not self._stop:
            try:
                _, _, url = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            p = self.path_for(url)
            try:
                if not os.path.exists(p):
                    req = urllib.request.Request(url, headers={"User-Agent": UA})
                    with urllib.request.urlopen(req, timeout=6) as r:
                        data = r.read(3_000_000)
                    with open(p, "wb") as f:
                        f.write(data)
                rd = QImageReader(p)
                rd.setDecideFormatFromContent(True)
                sz = rd.size()
                if sz.isValid() and max(sz.width(), sz.height()) > self.SIZE:
                    rd.setScaledSize(sz.scaled(self.SIZE, self.SIZE, Qt.AspectRatioMode.KeepAspectRatio))
                img = rd.read()
                if not img.isNull() and not self._stop:
                    self.ready.emit(url, img)
            except Exception:
                pass

    def run(self):
        os.makedirs(LOGO_DIR, exist_ok=True)
        ts = [threading.Thread(target=self._one, daemon=True) for _ in range(3)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()

    def stop(self):
        self._stop = True


class EpgWorker(QThread):
    """groups = [(země, [adresy])]. Pro Česko a Slovensko se doplňují i další zdroje, dokud některý kanál nemá program;
    u ostatních zemí stačí první fungující adresa. Párování kanálů proběhne tady, okno na něj nečeká."""
    done = pyqtSignal(object, str)

    def __init__(self, groups, chans=(), ttl=6 * 3600, force=False):
        super().__init__()
        self.groups, self.chans, self.ttl, self.force = groups, list(chans), ttl, force
        self._stop = False

    def stop(self):
        self._stop = True

    def fetch(self, url):
        """Stáhne soubor do mezipaměti (po částech, ne celý do paměti) a vrátí cestu."""
        os.makedirs(EPG_DIR, exist_ok=True)
        cache = os.path.join(EPG_DIR, hashlib.md5(url.encode()).hexdigest() + ".bin")
        if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < self.ttl and not self.force:
            return cache
        tmp = cache + ".part"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            n = 0
            with urllib.request.urlopen(req, timeout=40) as r, open(tmp, "wb") as f:
                while True:
                    if self._stop:
                        raise OSError("zrušeno")
                    c = r.read(262144)
                    if not c:
                        break
                    n += len(c)
                    if n > 60_000_000:
                        raise ValueError("soubor EPG je příliš velký")
                    f.write(c)
            if not n:
                raise ValueError("prázdná odpověď")
            os.replace(tmp, cache)
            return cache
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            if os.path.exists(cache) and not self._stop:
                return cache
            raise

    def run(self):
        now = time.time()
        total = EpgData()
        ok, errs = 0, []
        for cc, urls in self.groups:
            for url in urls:
                if self._stop:
                    return
                path = None
                try:
                    path = self.fetch(url)
                    names, progs = parse_xmltv(path, now - 2 * 3600, now + 4 * 86400)
                    if not progs:
                        raise ValueError("prázdný EPG")
                    total.add(cc, names, progs)
                    ok += 1
                    log.info("EPG %s: %d kanálů", url, len(progs))
                    if cc not in ("CZ", "SK") or not total.unmatched(self.chans, cc):
                        break
                except Exception as e:
                    errs.append("%s: %s" % (url, e))
                    log.warning("EPG %s: %s", url, e)
                    if path and isinstance(e, (SyntaxError, ValueError, EOFError)):      # vadný soubor příště znovu stáhnout
                        try:
                            os.remove(path)
                        except OSError:
                            pass
        if ok:
            n = sum(1 for c in self.chans if total.id_for(c))
            self.done.emit(total, "EPG: %d/%d kanálů má program" % (n, len(self.chans)))
        else:
            self.done.emit(None, "EPG se nepodařilo načíst" + ((" (" + errs[-1] + ")") if errs else ""))


class HealthWorker(QThread):
    """Paralelní kontrola, zda stream odpovídá. Výsledky se průběžně hlásí a ukládají do HEALTH_FILE."""
    progress = pyqtSignal(int, int)
    partial = pyqtSignal(dict)
    done = pyqtSignal(dict)

    def __init__(self, urls, workers=24, timeout=6):
        super().__init__()
        self.urls = list(urls)
        self.workers = max(2, min(128, int(workers)))
        self.timeout = max(2, min(30, int(timeout)))
        self._stop = False
        self.throttle = False      # true = přehrává se video: jen 2 souběžné kontroly a pauzy mezi nimi

    @staticmethod
    def plays(text, base, timeout, depth=0):
        """Playlist nestačí: musí z něj jít stáhnout i kousek videa (nefunkční kanály často vrací playlist bez obrazu)."""
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        if any(l.startswith("#EXT-X-KEY") and ("SAMPLE-AES" in l or "widevine" in l.lower() or "playready" in l.lower()) for l in lines):
            return False                                    # chráněné vysílání, které přehrávač neumí
        variants = [lines[i + 1] for i, l in enumerate(lines[:-1]) if l.startswith("#EXT-X-STREAM-INF") and not lines[i + 1].startswith("#")]
        if variants:
            return depth < 2 and any(HealthWorker._variant(urljoin(base, v), timeout, depth) for v in variants[:2])
        segs = [l for l in lines if not l.startswith("#")]
        if not segs:
            return False
        req = urllib.request.Request(urljoin(base, segs[-1]), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return len(r.read(1500)) >= 188 and not (r.headers.get("Content-Type") or "").lower().startswith("text/html")

    @staticmethod
    def _variant(url, timeout, depth):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                text, base = r.read(400_000).decode("utf-8", "replace"), r.geturl()
            return HealthWorker.plays(text, base, timeout, depth + 1)
        except (OSError, ValueError):
            return False

    @staticmethod
    def check(url, timeout=6):
        """True = funguje, False = nefunguje, None = nelze ověřit (rtmp, udp, rtsp …)."""
        if not url.lower().startswith(("http://", "https://")):
            return None
        for attempt in (0, 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    ctype = (r.headers.get("Content-Type") or "").lower()
                    chunk = r.read(4096)
                    if b"#EXTM3U" in chunk[:512] or b"#EXT-X" in chunk:
                        text, base = (chunk + r.read(400_000)).decode("utf-8", "replace"), r.geturl()
                    else:
                        if not chunk or ".m3u8" in url.lower() or "mpegurl" in ctype:
                            return False
                        return not ctype.startswith("text/html")
                if HealthWorker.plays(text, base, timeout):
                    return True
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 404, 410, 451):
                    return False
            except Exception:
                pass
        return False

    def run(self):
        res, batch, n = {}, {}, 0
        total = len(self.urls)
        ex = ThreadPoolExecutor(max_workers=self.workers)
        todo = iter(self.urls)
        pending = {}
        try:
            while not self._stop:
                limit = 2 if self.throttle else self.workers
                while len(pending) < limit:
                    u = next(todo, None)
                    if u is None:
                        break
                    try:
                        pending[ex.submit(self.check, u, self.timeout)] = u
                    except RuntimeError:      # program se ukončuje
                        return
                if not pending:
                    break
                done, _ = wait(list(pending), timeout=0.5, return_when=FIRST_COMPLETED)
                for fut in done:
                    u = pending.pop(fut)
                    try:
                        r = fut.result()
                    except Exception:
                        r = False
                    n += 1
                    if r is not None:
                        res[u] = r
                        batch[u] = r
                    if n % 40 == 0 or n == total:
                        self.progress.emit(n, total)
                        if batch:
                            self.partial.emit(dict(batch)); batch.clear()
                if self.throttle:
                    time.sleep(0.2)
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        if batch:
            self.partial.emit(dict(batch))
        save_health(res)
        self.done.emit(res)

    def stop(self):
        self._stop = True


def load_health():
    """Vrátí (health{url:bool}, ts{url:float}); čte starý (bool) i nový ([ok, ts]) formát."""
    health, ts = {}, {}
    try:
        with open(HEALTH_FILE) as f:
            raw = json.load(f)
        for u, v in raw.items():
            if isinstance(v, list):
                health[u] = bool(v[0]); ts[u] = float(v[1]) if len(v) > 1 else 0.0
            else:
                health[u] = bool(v); ts[u] = 0.0
    except Exception:
        pass
    return health, ts


def save_health(res):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        old = {}
        if os.path.exists(HEALTH_FILE):
            with open(HEALTH_FILE) as f:
                old = json.load(f)
        now = time.time()
        for u, ok in res.items():
            old[u] = [bool(ok), now]
        with open(HEALTH_FILE, "w") as f:
            json.dump(old, f)
    except Exception:
        log.exception("save_health")


class FfmpegJob(QThread):
    """Spusti ffmpeg, ukonci ho zpravou 'q'. Signal se posila jen pri necekanem konci."""
    ended = pyqtSignal(str)

    def __init__(self, cmd, log_path):
        super().__init__()
        self.cmd, self.log_path = cmd, log_path
        self._running = True
        self._proc = None

    def run(self):
        try:
            os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
            with open(self.log_path, "w") as lg:
                self._proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                              stderr=lg, **media.popen_kwargs())
                while self._running and self._proc.poll() is None:
                    time.sleep(0.3)
                if self._proc.poll() is None:
                    try:
                        self._proc.stdin.write(b"q")
                        self._proc.stdin.flush()
                    except Exception:
                        pass
                    try:
                        self._proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self._proc.kill()
                    return
            if self._running:
                try:
                    with open(self.log_path) as f:
                        lines = [l for l in f.read().strip().splitlines() if l.strip()]
                except Exception:
                    lines = []
                self.ended.emit("ffmpeg skončil (%s): %s" % (self._proc.returncode, lines[-1] if lines else "bez výstupu"))
        except Exception as e:
            log.exception("FfmpegJob")
            if self._running:
                self.ended.emit("Chyba: %s" % e)

    def stop(self):
        self._running = False


class DirectJob(QThread):
    ended = pyqtSignal(str)

    def __init__(self, url, path):
        super().__init__()
        self.url, self.path = url, path
        self._running = True

    def run(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            if ".m3u8" in self.url.lower():
                self.ended.emit("Pro nahrávání HLS streamů je potřeba ffmpeg")
                return
            req = urllib.request.Request(self.url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r, open(self.path, "wb") as f:
                while self._running:
                    c = r.read(16384)
                    if not c:
                        break
                    f.write(c)
            if self._running:
                self.ended.emit("Nahrávání skončilo.")
        except Exception as e:
            if self._running:
                self.ended.emit("Chyba nahrávání: %s" % e)

    def stop(self):
        self._running = False
