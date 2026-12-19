import hashlib
import json
import logging
import os
import queue
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

from PyQt6.QtCore import QThread, pyqtSignal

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
    ready = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        self.q = queue.Queue()
        self.seen = set()
        self._stop = False

    @staticmethod
    def path_for(url):
        return os.path.join(LOGO_DIR, hashlib.md5(url.encode()).hexdigest() + ".img")

    def request(self, url):
        if url and url.startswith("http") and url not in self.seen:
            self.seen.add(url)
            self.q.put(url)

    def run(self):
        os.makedirs(LOGO_DIR, exist_ok=True)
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


class EpgWorker(QThread):
    """groups = seznam skupin alternativ; z kazde skupiny se vezme prvni fungujici URL."""
    done = pyqtSignal(object, str)

    def __init__(self, groups, ttl=6 * 3600, force=False):
        super().__init__()
        self.groups, self.ttl, self.force = groups, ttl, force

    def fetch(self, url):
        os.makedirs(EPG_DIR, exist_ok=True)
        cache = os.path.join(EPG_DIR, hashlib.md5(url.encode()).hexdigest() + ".bin")
        fresh = os.path.exists(cache) and time.time() - os.path.getmtime(cache) < self.ttl and not self.force
        if fresh:
            with open(cache, "rb") as f:
                return f.read()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read(200_000_000)
            with open(cache, "wb") as f:
                f.write(data)
            return data
        except Exception:
            if os.path.exists(cache):
                with open(cache, "rb") as f:
                    return f.read()
            raise

    def run(self):
        now = time.time()
        total = EpgData()
        ok_urls, errs = [], []
        for alts in self.groups:
            for url in alts:
                try:
                    data = self.fetch(url)
                    part = parse_xmltv(data, now - 2 * 3600, now + 4 * 86400)
                    if part.count() == 0:
                        raise ValueError("prázdný EPG")
                    total.merge(part)
                    ok_urls.append(url)
                    break
                except Exception as e:
                    errs.append("%s: %s" % (url, e))
                    log.warning("EPG %s: %s", url, e)
        if ok_urls:
            self.done.emit(total, "EPG: %d kanálů s programem" % total.count())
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
                if not chunk:
                    return False
                if ".m3u8" in url.lower() or "mpegurl" in ctype:
                    return b"#EXTM3U" in chunk[:512] or b"#EXT-X" in chunk
                return not ctype.startswith("text/html")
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
