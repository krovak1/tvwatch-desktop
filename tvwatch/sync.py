"""Synchronizace stavu přes pCloud nebo OneDrive a po domácí síti přímo se serverem. Bez Qt."""
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request

from . import cloud, state as st
from .config import CFG_DIR

OFF = "off"


def read_json(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return d


class Sync:
    def __init__(self, cfg, folder=None):
        self.cfg = cfg
        self.dir = folder or os.path.join(CFG_DIR, "sync")
        os.makedirs(self.dir, exist_ok=True)
        self.state = st.State(self.dir, cfg["remote_name"] or socket.gethostname())
        self.services = {s.id: s for s in (cloud.PCloud(), cloud.OneDrive())}
        self.lock = threading.Lock()
        self.last, self.error, self.ok = 0.0, "", float(cfg["cloud_synced"] or 0)
        self._lan = {}                      # server -> (adresa, kdy ověřeno); prázdná adresa = odsud nevidět

    def forget(self):
        """Příště se všechny soubory z cloudu přečtou znovu."""
        try:
            os.remove(os.path.join(self.dir, "verze.json"))
        except OSError:
            pass

    def target(self):
        """Zvolený cloud, jinak ten připojený; pCloud má přednost, stejně jako v AudioForge."""
        c = self.cfg["cloud"]
        if c == OFF:
            return None
        s = self.services.get(c)
        return s if s and s.logged() else next((x for x in self.services.values() if x.logged()), None)

    # ------------------------------------------------------------ cloud
    def run(self):
        """Stáhne změny ostatních a nahraje vlastní. Vrací změněné klíče. Volat z pracovního vlákna."""
        svc = self.target()
        if svc is None:
            return set()
        with self.lock:
            self.last = time.monotonic()
            try:
                diff = self._run(svc)
            except cloud.CloudError as e:
                self.error = str(e)
                raise
            self.error, self.ok = "", time.time()
            return diff

    def _run(self, svc):
        ix = os.path.join(self.dir, "verze.json")
        idx, me = read_json(ix, {}) or {}, svc.id + ":" + svc.user
        if idx.get("cloud") != me:          # jiný cloud: všechno se přečte a nahraje znovu
            idx = {"cloud": me, "v": {}}
        own = f"stav-{self.state.dev}.json"
        there, seen, new = svc.list(), idx["v"], []
        for n in [n for n in seen if n not in there]:
            seen.pop(n)
        for n, tag in there.items():
            if n == own or not st.NAME.fullmatch(n) or tag and seen.get(n) == tag:
                continue
            try:
                new.append(st.parse(json.loads(svc.read(n).decode("utf-8"))))
            except (ValueError, AttributeError):
                continue                    # poškozený soubor jiného zařízení ostatní nezdrží
            seen[n] = tag
        diff = self.state.take(new)
        # vlastní soubor obsahuje i převzaté změny: když jiné zařízení skončí, nic se neztratí
        text = json.dumps(self.state.file(), ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
        mark = st.hash_of(text)
        if own not in there or idx.get("sent") != mark:
            svc.write(own, text)
            idx["sent"] = mark
        cloud.write_json(ix, idx)
        return diff

    # ------------------------------------------------------------ domácí síť
    @staticmethod
    def discover(sec=2.5):
        """Počítače s TV Watch v síti: [(název, adresa, port)]"""
        found, s = {}, socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        with s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.settimeout(.4)
            end = time.monotonic() + sec
            for _ in range(2):
                try:
                    s.sendto(b"TVWATCH?", ("255.255.255.255", 47800))
                except OSError:
                    pass
            while time.monotonic() < end:
                try:
                    b, a = s.recvfrom(2000)
                    d = json.loads(b.decode("utf-8"))
                    if d.get("app") == "tvwatch" and d.get("server"):
                        found[a[0]] = (str(d.get("name") or a[0]), a[0], int(d.get("port") or 47801))
                except (OSError, ValueError):
                    pass
        return list(found.values())

    def pair(self, host, port, pin):
        """První spojení se serverem PINem; klíč pro další spojení přijde ve společném stavu. Vrací změněné klíče."""
        body = json.dumps(self.state.file(), ensure_ascii=False).encode()
        req = urllib.request.Request("http://%s:%d/api/sync" % (host, port), body, {"X-Pin": pin, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return self.state.take([st.parse(json.loads(r.read(20_000_000)))])
        except urllib.error.HTTPError as e:
            raise cloud.CloudError("Špatný PIN." if e.code == 403 else "Server odpověděl chybou %d." % e.code) from None
        except (OSError, ValueError):
            raise cloud.CloudError("Server není v síti vidět. Běží na něm TV Watch a pouští ho firewall?") from None

    def server(self):
        """(id, údaje) serveru pro nahrávání. Je jen jeden: platí ten zapnutý naposledy."""
        return max(self.state.all("srv").items(), key=lambda x: (x[1].get("since") or 0, x[0]), default=(None, None))

    def lan(self, sid, max_age=60):
        """Adresa serveru, když je odsud (na stejné síti) vidět, jinak prázdná."""
        a, t = self._lan.get(sid, ("", 0))
        if time.time() - t < max_age:
            return a
        s, found = self.state.get("srv:" + (sid or "")) or {}, ""
        for ip in s.get("ips") or ():
            u = "http://%s:%d" % (ip, s.get("port") or 0)
            try:
                with urllib.request.urlopen(u + "/api/hello", timeout=1.5) as r:
                    if json.loads(r.read(4000)).get("dev") == sid:        # v cizí síti může mít stejnou adresu někdo jiný
                        found = u
                        break
            except (OSError, ValueError):
                pass
        self._lan[sid] = (found, time.time())
        return found

    def exchange(self, sid):
        """Rovnou si vymění stav se serverem v síti. Vrací změněné klíče, None = server odsud není vidět."""
        u = self.lan(sid)
        if not u:
            return None
        body = json.dumps(self.state.file(), ensure_ascii=False).encode()
        req = urllib.request.Request(u + "/api/sync", body, {"X-Key": self.state.get("srv:" + sid)["key"], "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return self.state.take([st.parse(json.loads(r.read(20_000_000)))])
        except (OSError, ValueError):
            self._lan.pop(sid, None)
            return None

    def play_url(self, vid):
        """Odkud nahrávku přehrát: doma přímo ze serveru, jinde z cloudu. Vrací (adresa, "server"|"cloud") nebo (None, důvod)."""
        v = self.state.get("vid:" + vid)
        if not v:
            return None, "Nahrávka už na serveru není."
        u = self.lan(v["srv"])
        if u:
            return "%s/rec/%s/%s?k=%s" % (u, vid, os.path.splitext(v["file"])[1].lstrip(".") or "ts", self.state.get("srv:" + v["srv"])["key"]), "server"
        if v.get("cloud"):
            svc = self.services.get(v["cloud"])
            if not svc or not svc.logged():
                return None, "Připojte %s, nahrávka je uložená tam." % (svc.title if svc else "cloud")
            return svc.link("%s/%s" % (cloud.VIDEO_DIR, v["cfile"])), "cloud"
        return None, "Server odsud není vidět a nahrávka není v cloudu."
