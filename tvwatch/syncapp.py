"""Napojení synchronizace a serveru pro nahrávání na okno aplikace."""
import logging
import os
import secrets
import subprocess
import threading
import time
from datetime import datetime

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices

from . import bridge, cloud, recopts, recserver as R, remote
from .config import IS_WIN
from .i18n import T
from .sync import Sync

log = logging.getLogger("tvwatch")


def keep_awake(on, _p={}):
    """Počítač se serverem nesmí usnout, jinak by nenahrál. Displej zhasnout může."""
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
        except Exception:
            log.info("uspání počítače nejde pozdržet")
        return
    p = _p.pop("p", None)
    if on:
        if p and p.poll() is None:
            _p["p"] = p
            return
        try:                    # „cat“ skončí sám, jakmile skončí TV Watch
            _p["p"] = subprocess.Popen(["systemd-inhibit", "--what=sleep:idle", "--who=TV Watch", "--why=Server pro nahrávání", "cat"],
                                       stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            log.info("systemd-inhibit není k dispozici, uspání počítače nejde pozdržet")
    elif p:
        p.stdin.close()


class SyncApp(QObject):
    synced = pyqtSignal(object, str)        # (změněné klíče, chyba)
    logged = pyqtSignal(str)                # zpráva po přihlášení
    changed = pyqtSignal()                  # stav se změnil, stránky se mají obnovit
    _soon = pyqtSignal(int)
    _found = pyqtSignal(object)
    _open = pyqtSignal(str)
    _push = pyqtSignal()
    _lan = pyqtSignal(object)               # změny, které přišly přímo po síti

    def __init__(self, app):
        super().__init__(app)
        self.app, self.cfg = app, app.cfg
        self.sync = Sync(self.cfg)
        self.state = self.sync.state
        self.me = self.state.dev
        self.state.rec_only = bool(self.cfg["share_only_rec"])
        self.msg = ""
        self.logged.connect(self.on_logged)
        self.login_id, self.cancel = None, threading.Event()
        self.busy = self.again = False
        self.stopping = threading.Event()
        self.extra, self.found, self.scanned, self.scanning = {}, {}, 0.0, False
        self.up_thread, self.up_now = None, None
        self.applying = False
        self.ordered = set()                # (adresa kanálu, začátek) pořadů, které má nahrát jiný počítač
        self.changed.connect(self.on_changed)
        if self.state.fresh:
            self.seed()
        self.t_soon = QTimer(self); self.t_soon.setSingleShot(True); self.t_soon.timeout.connect(self.now)
        self.t_push = QTimer(self); self.t_push.setSingleShot(True); self.t_push.setInterval(700); self.t_push.timeout.connect(self.push)
        self._soon.connect(self.soon)
        self._found.connect(self.on_found)
        self._open.connect(self.on_open)
        self.synced.connect(self.on_synced)
        self._lan.connect(self.on_lan)
        self.state.changed = lambda: self._soon.emit(4000)
        self._push.connect(self.t_push.start)
        self.cfg.on_save = self._push.emit
        self.tick = QTimer(self); self.tick.timeout.connect(self.on_tick); self.tick.start(5000)
        self.push()
        self.apply_role()
        self.soon(1500)

    @property
    def serving(self):
        return bool(self.cfg["server"])

    def seed(self):
        """První propojení: co už tu je, se přidá k ostatním, ale nic v cloudu nepřebije."""
        if self.state.rec_only:
            return
        self.state.put_many(bridge.collect(self.cfg), seed=True)
        n = len(self.cfg["recent"])
        for i, c in enumerate(self.cfg["recent"]):
            self.state.items.setdefault("seen:" + c["url"], [n - i, bridge.chan(c)])
        self.state.save()

    def set_rec_only(self, on):
        """Jen nahrávky: seznamy, oblíbené a vzhled zůstanou každému jeho."""
        if on == self.state.rec_only:
            return
        from .state import only_rec
        with self.state.lock:
            self.state.items = only_rec(self.state.items)
            self.state.rec_only = on
            self.state.save()
        self.cfg["share_only_rec"] = on
        self.sync.forget()
        self.seed()

    def pair(self, host, port, pin):
        if self.sync.target() is None:      # připojení PINem je pro další lidi v domácnosti
            self.set_rec_only(True)

        def job():
            try:
                diff = self.sync.pair(host, port, pin)
                self._lan.emit(diff)
                self.logged.emit(T("Počítač je připojený k serveru %s.") % self.sync.server()[1]["name"])
            except (cloud.CloudError, TypeError) as e:
                self.logged.emit(str(e))
        threading.Thread(target=job, daemon=True).start()

    def on_lan(self, diff):
        self.take(diff)
        self.changed.emit()

    def on_open(self, u):
        QDesktopServices.openUrl(QUrl(u))

    def on_changed(self):
        self.ordered = {(j["ch"]["url"], int(j["start"])) for i, j in self.state.all("job").items() if (self.state.get("done:" + i) or {}).get("st") not in ("ok", "err")}

    # ------------------------------------------------------------ synchronizace
    def push(self):
        """Změny v nastavení přenese do společného stavu."""
        if not self.applying and not self.state.rec_only:
            d = bridge.changes(self.cfg, self.state)
            if d:
                self.state.put_many(d)

    def soon(self, ms=4000):
        if not self.t_soon.isActive() or self.t_soon.remainingTime() > ms:
            self.t_soon.start(ms)

    def now(self):
        if self.busy:
            self.again = True
            return
        self.busy = True

        def job():
            diff, err = set(), ""
            try:
                sid, _s = self.sync.server()
                if sid and sid != self.me:
                    diff |= self.sync.exchange(sid) or set()
                diff |= self.sync.run()
            except cloud.CloudError as e:
                err = str(e)
            except Exception as e:
                log.exception("synchronizace")
                err = str(e)
            if not self.stopping.is_set():
                self.synced.emit(diff, err)
        threading.Thread(target=job, daemon=True).start()

    def on_synced(self, diff, err):
        self.busy = False
        if err:
            log.info("synchronizace: %s", err)
        elif self.sync.target():
            self.cfg["cloud_synced"] = int(time.time())
        self.take(diff)
        if self.again:
            self.again = False
            self.soon(300)
        self.changed.emit()

    def take(self, diff):
        if not diff:
            return
        self.applying = True
        try:
            hit = set() if self.state.rec_only else bridge.apply(self.cfg, self.state, diff)
            if hit:
                self.cfg.save()
                self.app.on_shared(hit)
        finally:
            self.applying = False
        self.serve()

    def from_device(self, d):
        """Zařízení ve stejné síti poslalo svůj stav (volá se z vlákna serveru)."""
        from . import state as st
        diff = self.state.take([st.parse(d)])
        if diff:
            self.synced_lan(diff)
        return self.state.file()

    def synced_lan(self, diff):
        self._soon.emit(2000)               # ať se o změně dozví i cloud
        self._lan.emit(diff)

    def on_tick(self):
        page = self.app.stack.currentWidget() is self.app.page_rec and self.app.isVisible()
        wait = 45 if self.serving or page else 300
        if not self.busy and (self.sync.target() or self.sync.server()[0]) and time.monotonic() - self.sync.last > wait:
            self.sync.last = time.monotonic()
            self.now()
        self.serve()

    # ------------------------------------------------------------ přihlášení ke cloudu
    def login(self, sid):
        if self.login_id:
            self.cancel.set()
            return
        svc = self.sync.services[sid]
        self.login_id, self.msg = sid, ""
        self.cancel.clear()

        def job():
            try:
                svc.login(self._open.emit, self.cancel)
                msg = T("%s je připojený.") % svc.title
            except cloud.CloudError as e:
                msg = str(e)
            except Exception as e:
                log.exception("přihlášení")
                msg = str(e)
            self.login_id = None
            self.logged.emit(msg)
            self._soon.emit(100)
        threading.Thread(target=job, daemon=True).start()

    def on_logged(self, msg):
        self.msg = msg
        self.app.set_status(msg)
        self.changed.emit()

    def logout(self, sid):
        self.sync.services[sid].logout()
        self.changed.emit()

    # ------------------------------------------------------------ role serveru
    def apply_role(self):
        rm = self.app.remote
        on = self.serving
        rm.dev = self.me
        self.app.remote_pin()               # ať PIN existuje dřív, než ho bude chtít vlákno serveru
        rm.control = bool(self.cfg["remote_enabled"])
        rm.on_sync = self.from_device if on else None
        rm.file_for = self.file_for
        if on and not (self.cfg["server_key"] and self.cfg["server_since"]):
            self.cfg["server_key"] = self.cfg["server_key"] or secrets.token_urlsafe(24)
            self.cfg["server_since"] = int(time.time())
            self.cfg.save()
        rm.key = self.cfg["server_key"] if on else ""
        if on or rm.control:
            rm.start()
        else:
            rm.stop()
        keep_awake(on)
        if on:
            self.scanned = 0.0
            self.announce()
            self.serve()
        else:
            self.cfg["server_since"] = 0
        if not on and self.state.get("srv:" + self.me):
            d = {"srv:" + self.me: None}
            d.update({"vid:" + i: None for i, v in self.state.all("vid").items() if v.get("srv") == self.me})
            self.state.put_many(d)

    def announce(self):
        v = {"name": self.app.remote_name().replace("TV Watch – ", ""), "ips": remote.local_ips(), "port": remote.HTTP_PORT, "key": self.cfg["server_key"], "since": self.cfg["server_since"], "ts": int(time.time())}
        o = self.state.get("srv:" + self.me) or {}
        if {**o, "ts": 0} != {**v, "ts": 0} or v["ts"] - o.get("ts", 0) > 6 * 3600:
            self.state.put("srv:" + self.me, v)

    def file_for(self, vid):
        v = self.state.get("vid:" + vid)
        if not v or v.get("srv") != self.me:
            return None
        root = os.path.realpath(self.cfg["rec_dir"])
        p = os.path.realpath(os.path.join(root, v["file"]))
        return p if p.startswith(root + os.sep) else None

    def serve(self):
        """Vyřídí nové a zrušené požadavky, zveřejní nahrávky a pohlídá cloud."""
        if not self.serving:                # nahrávky ostatních počítačů zůstávají jen na nich
            return
        self.announce()
        sid, s = self.sync.server()
        if sid != self.me:              # server je jen jeden a uživatel ho mezitím zapnul jinde
            self.cfg["server"] = False
            self.cfg["schedules"] = [x for x in self.cfg["schedules"] if not x.get("job")]
            self.cfg.save()
            self.apply_role()
            self.app.set_status(T("Serverem pro nahrávání je teď %s.") % s["name"])
            self.changed.emit()
            return
        self.requests()
        if time.time() - self.scanned > 600 or self.extra:
            self.rescan()
        self.uploads()

    def requests(self):
        app, now = self.app, time.time()
        planned = {s["job"]: s for s in self.cfg["schedules"] if s.get("job")}
        running = {r.job_id: r for r in app.recs if r.job_id}
        pad_b, pad_a = self.cfg["epg_pad_before"] * 60, self.cfg["epg_pad_after"] * 60
        out, save = {}, False
        for what, i, j in R.plan(self.state, planned, running, now, pad_a):
            if what == "add":
                ch = app.channel_for(j["ch"])
                start = j["start"] - pad_b
                self.cfg["schedules"].append({
                    "name": ch["name"], "url": ch["url"], "tvg_id": ch.get("tvg_id", ""), "alts": list(ch.get("alts") or []),
                    "start": datetime.fromtimestamp(start).isoformat(), "minutes": int((j["stop"] + pad_a - start + 59) // 60),
                    "title": str(j.get("title") or "")[:200], "epg_start": j["start"], "job": i,
                    "opts": dict(recopts.full(self.cfg["rec_opts"]), seg_minutes=0)})      # jeden soubor, ať jde přehrát na dálku celý
                out["done:" + i] = {"st": "plan", "msg": "", "vid": ""}
                save = True
            elif what == "late":
                out["done:" + i] = {"st": "err", "msg": "Server byl v době vysílání vypnutý.", "vid": ""}
            elif i in running:
                app.stop_recording(running[i])
            else:
                self.cfg["schedules"] = [s for s in self.cfg["schedules"] if s.get("job") != i]
                save = True
        if out:
            self.state.put_many(out)
        if save:
            self.cfg.save()
            app.page_rec.refresh_plan()
            app.check_schedule()

    def rec_started(self, rec):
        if rec.job_id:
            self.state.put("done:" + rec.job_id, {"st": "rec", "msg": "", "vid": ""})
            self.soon(300)

    def rec_saved(self, rec, msg=""):
        """Soubor je dopsaný. Bez obsahu = nahrání se nepovedlo."""
        path = rec.path
        ok = "%" not in path and os.path.isfile(path) and os.path.getsize(path) > 0
        vid = ""
        if ok:
            try:
                vid = R.vid_of(os.path.relpath(path, self.cfg["rec_dir"]))
            except ValueError:              # Windows: jiný disk (složka se mezitím změnila)
                pass
            else:
                self.extra[vid] = {"name": rec.title or rec.ch["name"], "ch": rec.ch["name"], "dur": int(time.time() - rec.start)}
        if rec.job_id and self.state.get("job:" + rec.job_id):
            self.state.put("done:" + rec.job_id, {"st": "ok" if ok else "err", "msg": "" if ok else (msg or "Kanál se nepodařilo nahrát."), "vid": vid})
        self.scanned = 0.0
        if self.serving:
            self.rescan()

    def rescan(self):
        if self.scanning:
            return
        self.scanning, self.scanned = True, time.time()
        folder = self.cfg["rec_dir"]
        skip = {os.path.realpath(r.path) for r in self.app.recs} | {os.path.realpath(p) for p in self.app.closing_paths}
        seg = [os.path.basename(r.path).split("%")[0] for r in self.app.recs if "%" in r.path]

        def busy(p):
            return os.path.realpath(p) in skip or any(s and os.path.basename(p).startswith(s) for s in seg)

        def job():
            try:
                f = R.scan(folder, busy) if os.path.isdir(folder) else None      # odpojený disk: nic se neodhlašuje
            except OSError:
                f = None
            if not self.stopping.is_set():
                self._found.emit(f)
        threading.Thread(target=job, daemon=True).start()

    def on_found(self, found):
        self.scanning = False
        if found is None or not self.serving:
            return
        extra = {i: x for i, x in self.extra.items() if i in found}
        for i in extra:
            self.extra.pop(i)
        d = R.publish(self.state, self.me, self.cfg["rec_dir"], found, extra)
        gone = [v for k, v in ((k, self.state.get(k)) for k, x in d.items() if x is None and k.startswith("vid:")) if v and v.get("cloud")]
        if gone:
            threading.Thread(target=lambda: [self._drop(v) for v in gone], daemon=True).start()
        if d:
            self.state.put_many(d)
            self.changed.emit()

    # ------------------------------------------------------------ nahrávky v cloudu (jen na požádání)
    def _drop(self, v):
        try:
            self.sync.services[v["cloud"]].delete("%s/%s" % (cloud.VIDEO_DIR, v["cfile"]))
            return True
        except (cloud.CloudError, KeyError) as e:
            log.info("mazání z cloudu: %s", e)
            return False

    def uploads(self):
        up, rm, old = R.uploads(self.state, self.me, self.cfg["server_days"], time.time())
        if old:
            self.state.put_many({"up:" + i: None for i in old})
        if (up or rm) and self.sync.target() and not (self.up_thread and self.up_thread.is_alive()):
            self.up_thread = threading.Thread(target=self._uploads, args=(up, rm), daemon=True)
            self.up_thread.start()

    def _set(self, i, **kw):
        v = self.state.get("vid:" + i)
        if v:
            self.state.put("vid:" + i, {**v, **kw})

    def _uploads(self, up, rm):
        for i in rm:
            v = self.state.get("vid:" + i)
            if v and self._drop(v):
                self._set(i, cloud="", cfile="", pct=0)
        for i in up:
            v, svc, path = self.state.get("vid:" + i), self.sync.target(), self.file_for(i)
            if not v or not svc or not path:
                continue
            name = R.cloud_name(i, v["name"], os.path.splitext(path)[1].lower())
            last = [time.time(), 0]

            def prog(a, b, i=i, last=last):
                if self.stopping.is_set() or not self.state.get("up:" + i):
                    raise cloud.Stopped()
                p = int(a * 100 / max(1, b))
                if p > last[1] and time.time() - last[0] > 15:
                    last[:] = [time.time(), p]
                    self._set(i, pct=max(1, p))
            self.up_now = i
            try:
                self._set(i, pct=1)
                svc.upload("%s/%s" % (cloud.VIDEO_DIR, name), path, prog)
                self._set(i, cloud=svc.id, cfile=name, ct=int(time.time()), pct=0, err="")
            except cloud.Stopped:
                self._set(i, pct=0)
            except Exception as e:
                log.warning("nahrávání do cloudu: %s", e)
                self._set(i, pct=0, err=str(e)[:200] or "Nahrání do cloudu se nepovedlo.")
            self.up_now = None

    # ------------------------------------------------------------ požadavky z tohoto počítače
    def other_server(self):
        """Server, který není tenhle počítač: (id, údaje) nebo (None, None)."""
        i, s = self.sync.server()
        return (i, s) if i != self.me else (None, None)

    def order(self, ch, p):
        sid, s = self.other_server()
        if not sid:
            return ""
        for i, j in self.state.all("job").items():
            if j["ch"]["url"] == ch["url"] and j["start"] == int(p[0]):
                return T("Pořad už je na serveru naplánovaný.")
        self.state.put("job:" + R.new_id(), R.make_job(ch, p[2], p[0], p[1], sid, self.state.name))
        self.soon(200)
        self.changed.emit()
        return T("Nahraje %s: %s") % (s["name"], p[2])

    def want_cloud(self, vid, on):
        d, v = {"up:" + vid: True if on else None}, self.state.get("vid:" + vid)
        if on and v and v.get("err"):
            d["vid:" + vid] = {**v, "err": ""}
        self.state.put_many(d)
        self.soon(200)
        self.changed.emit()

    def stop(self):
        self.stopping.set()
        self.cancel.set()
        self.cfg.on_save = None
        self.push()
        keep_awake(False)
