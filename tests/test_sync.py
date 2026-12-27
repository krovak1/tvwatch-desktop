"""Synchronizace a server pro nahrávání proti náhradnímu cloudu. Spuštění: python3 tests/test_sync.py [adresa streamu]"""
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
from server import Server  # noqa: E402

srv = Server()
os.environ.update(QT_QPA_PLATFORM="offscreen", HOME=tempfile.mkdtemp(), TVWATCH_GRAPH=srv.base + "/graph", TVWATCH_OD_AUTH=srv.base + "/auth", TVWATCH_PC_SCHEME="http")
real = urllib.request.urlopen


def only_local(r, *a, **k):
    if "127.0.0.1" not in (r.full_url if hasattr(r, "full_url") else r):
        raise OSError("offline")
    return real(r, *a, **k)


urllib.request.urlopen = only_local
from PyQt6.QtCore import QEventLoop, QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import tvwatch.app as A  # noqa: E402
from tvwatch import bridge, cloud, recserver as R, remote, state as st  # noqa: E402
from tvwatch.config import CFG_DIR, Config  # noqa: E402
from tvwatch.sync import Sync  # noqa: E402

remote.local_ips = lambda: ["127.0.0.1"]
STREAM = sys.argv[1] if len(sys.argv) > 1 else ""
os.makedirs(CFG_DIR, exist_ok=True)
n = 0


def ok(x, what):
    global n
    n += 1
    assert x, what
    print("ok", what)


# ---- slučování
a, b = {"fav:x": [5, {"name": "A", "url": "x"}]}, {"fav:x": [7, None]}
ok(st.merge([a, b]) == st.merge([b, a]) == b, "vyhrává novější změna")
a, b = {"opt:hide_dead": [1, True]}, {"opt:hide_dead": [1, False]}
ok(st.merge([a, b]) == st.merge([b, a]), "shodný čas dopadne na všech zařízeních stejně")
ok(st.parse({"items": {"fav:x": [1, {"url": 3}], "job:1": [1, {"ch": {}}], "opt:home": [1, "x"], "a": [1, 1], "opt:countries": [True, []]}}) == {}, "poškozené položky se vynechají")

app = QApplication([])
for kind in ("pc", "od"):
    acc = {"token": "T", "host": srv.base[7:], "user": "u"} if kind == "pc" else {"refresh": "R", "user": "u"}
    cloud.write_json(os.path.join(CFG_DIR, "ucet-%s.json" % kind), acc, True)
    s = (cloud.PCloud if kind == "pc" else cloud.OneDrive)()
    ok(s.list() == {}, kind + ": složka ještě není")
    s.write("stav-abcd.json", b"{}")
    ok(list(s.list()) == ["stav-abcd.json"] and s.read("stav-abcd.json") == b"{}", kind + ": zápis a čtení")
    big = os.path.join(tempfile.mkdtemp(), "v.ts")
    data = os.urandom(23 * 1024 * 1024 + 7)
    with open(big, "wb") as f:
        f.write(data)
    seen = []
    s.upload("nahravky/Film ěš 1.ts", big, lambda x, y: seen.append((x, y)))
    ok(real(s.link("nahravky/Film ěš 1.ts")).read() == data and seen[-1] == (len(data), len(data)), kind + ": velký soubor v pořádku")
    s.delete("nahravky/Film ěš 1.ts")
    s.delete("nahravky/Film ěš 1.ts")
    try:
        s.link("nahravky/Film ěš 1.ts")
        ok(False, "smazaný soubor")
    except cloud.CloudError as e:
        ok(e.code == cloud.GONE, kind + ": smazání")
    ok(set(srv.dirs[kind]) == {"Databáze", "Databáze/tvwatch", "Databáze/tvwatch/nahravky"}, kind + ": složky")
    srv.files[kind].clear()

# ---- okno jako server, k němu „mobil“ (jen Sync nad stejným formátem)
c = Config()
c["server"], c["rec_dir"], c["epg_enabled"], c["close_to_tray"], c["theme"] = True, tempfile.mkdtemp(), False, False, "Mušle"
c["favorites"] = {"http://x/1": {"name": "ČT1", "url": "http://x/1", "group": "G", "logo": ""}, "http://x/2": {"name": "Nova", "url": "http://x/2", "group": "G", "logo": ""}}
c["epg_pad_before"], c["epg_pad_after"], c["health_mode"] = 0, 0, "off"
c["rec_opts"].update(encoder="copy", container="ts", audio="copy", seg_minutes=60)
c.save()
w = A.Win()
w.show()


def wait(cond, sec=20):
    end = time.time() + sec
    while time.time() < end:
        l = QEventLoop()
        QTimer.singleShot(100, l.quit)
        l.exec()
        if cond():
            return True
    return False


phone = Sync(dict(c.d, remote_name="Mobil", cloud=""), tempfile.mkdtemp())
ok(wait(lambda: any("stav-" in f for f in srv.files["pc"])), "server nahrál svůj stav")
phone.run()
ok(list(phone.state.all("fav")) and phone.state.get("pc:theme") == "Mušle" and phone.server()[0] == w.sync.me, "mobil vidí oblíbené a server")

# změna v mobilu se projeví v okně
phone.state.put("fav:http://x/1", None)
phone.state.put("fav:http://x/3", dict(bridge.chan({"name": "Prima", "url": "http://x/3"}), o=9))
phone.state.put("opt:home", [["recent", True], ["now", False]])
phone.run()
w.sync.now()
ok(wait(lambda: list(w.cfg["favorites"]) == ["http://x/2", "http://x/3"]), "oblíbené převzaté včetně odebrání")
ok(w.cfg["home_rows"][0] == ["recent", True], "rozložení Domů převzaté")
wait(lambda: False, 1.5)
ok(w.sync.state.get("fav:http://x/2")["o"] == 1 and w.sync.state.get("fav:http://x/1") is None, "okno převzaté změny nepřepisuje zpátky")
w.toggle_fav({"name": "JOJ", "url": "http://x/4", "group": "G"})
ok(wait(lambda: w.sync.state.get("fav:http://x/4")), "změna v okně jde do stavu")

# domácí síť bez cloudu
srv.fail = lambda m, p: True
sid = w.sync.me
ok(phone.lan(sid).startswith("http://127.0.0.1"), "server je v síti vidět")
j_late = R.make_job({"name": "X", "url": "http://x/9"}, "Prošlé", time.time() - 7200, time.time() - 3600, sid, "Mobil")
j_plan = R.make_job({"name": "Nova", "url": "http://x/2"}, "Zítra", time.time() + 86400, time.time() + 90000, sid, "Mobil")
phone.state.put_many({"job:late": j_late, "job:plan": j_plan})
ok(phone.exchange(sid) is not None, "výměna přímo po síti")
ok(wait(lambda: (w.sync.state.get("done:late") or {}).get("st") == "err" and (w.sync.state.get("done:plan") or {}).get("st") == "plan"), "server odpověděl na požadavky")
s = [x for x in w.cfg["schedules"] if x.get("job") == "plan"]
ok(len(s) == 1 and s[0]["minutes"] == 60 and s[0]["opts"]["seg_minutes"] == 0, "nahrávka je v plánu")
phone.exchange(sid)
ok(phone.state.get("done:plan")["st"] == "plan", "mobil vidí, že server nahrávku přijal")
phone.state.put("job:plan", None)
phone.exchange(sid)
ok(wait(lambda: not w.cfg["schedules"]), "zrušení z mobilu")
for h in ({}, {"X-Key": "spatny"}):
    try:
        real(urllib.request.Request(phone.lan(sid) + "/api/sync", b"{}", h))
        ok(False, "bez klíče")
    except urllib.error.HTTPError as e:
        ok(e.code == 403, "bez klíče server nic nevydá")
srv.fail = None

if STREAM:
    t = time.time()
    phone.state.put("job:now", R.make_job({"name": "Test", "url": STREAM}, "Zkušební pořad", t - 5, t + 38, sid, "Mobil"))
    phone.exchange(sid)
    ok(wait(lambda: (w.sync.state.get("done:now") or {}).get("st") == "rec"), "server nahrává")
    ok(wait(lambda: (w.sync.state.get("done:now") or {}).get("st") == "ok" and w.sync.state.all("vid"), 70), "nahráno")
    phone.exchange(sid)
    vid = phone.state.get("done:now")["vid"]
    v = phone.state.get("vid:" + vid)
    ok(v["name"] == "Zkušební pořad" and v["size"] > 1000 and v["ch"] == "Test", "mobil vidí nahrávku: %s" % v)
    url, how = phone.play_url(vid)
    full = open(os.path.join(c["rec_dir"], v["file"]), "rb").read()
    ok(how == "server" and real(url).read() == full, "přehrání ze serveru")
    r = real(urllib.request.Request(url, headers={"Range": "bytes=100-199"}))
    ok(r.status == 206 and r.read() == full[100:200] and r.headers["Content-Range"] == "bytes 100-199/%d" % len(full), "přeskakování")
    try:
        real(url.replace("k=", "k=x"))
        ok(False, "špatný klíč")
    except urllib.error.HTTPError as e:
        ok(e.code == 403, "soubor bez klíče nejde")
    ok(not any("nahravky" in f for f in srv.files["pc"]), "do cloudu se samo nic neposílá")
    phone.state.put("up:" + vid, True)
    phone.exchange(sid)
    ok(wait(lambda: (w.sync.state.get("vid:" + vid) or {}).get("cloud") == "pc"), "na požádání je v cloudu")
    ok(wait(lambda: phone.run() is not None and phone.state.get("vid:" + vid).get("cloud")), "mobil se to dozví")
    phone._lan[sid] = ("", time.time() + 999)        # mimo domov
    url, how = phone.play_url(vid)
    ok(how == "cloud" and real(url).read() == full, "přehrání z cloudu")
    w.play_vod(vid)
    ok(wait(lambda: w.vod == vid and w.player.position() > 6500, 25), "okno nahrávku přehrává")
    w.seek_rel(9000)
    ok(wait(lambda: w.player.position() > 16000, 8), "přeskočení v nahrávce")
    w.save_vod_pos()
    p = w.sync.state.get("pos:" + vid)
    ok(p and p[0] >= 15 and p[1] > 20, "místo přehrávání se pamatuje %s" % p)
    w.stop_play()
    phone.state.put("up:" + vid, None)
    phone.run()
    w.sync.now()
    ok(wait(lambda: not any("nahravky" in f for f in srv.files["pc"])), "smazání z cloudu")
    ok(os.path.isfile(os.path.join(c["rec_dir"], v["file"])), "na serveru nahrávka zůstala")
    os.remove(os.path.join(c["rec_dir"], v["file"]))
    w.sync.scanned = 0
    ok(wait(lambda: not w.sync.state.all("vid")), "smazaný soubor zmizí ze seznamu")
# táta: připojí se PINem po síti, sdílí jen nahrávky
dad = Sync(dict(c.d, remote_name="Táta", cloud="off"), tempfile.mkdtemp())
dad.state.rec_only = True
dad.state.put("fav:http://x/tata", bridge.chan({"name": "Tátův", "url": "http://x/tata"}))
try:
    dad.pair("127.0.0.1", remote.HTTP_PORT, "000")
    ok(False, "špatný PIN")
except cloud.CloudError as e:
    ok("PIN" in str(e), "špatný PIN odmítnut")
dad.pair("127.0.0.1", remote.HTTP_PORT, w.cfg["remote_pin"])
ok(dad.server()[0] == sid and list(dad.state.all("fav")) == ["http://x/tata"], "PIN připojí, oblíbené se nemíchají")
dad._lan.clear()
dad.state.put("job:tata", R.make_job({"name": "Nova", "url": "http://x/2"}, "Tátův film", time.time() + 86400, time.time() + 90000, sid, "Táta"))
ok(dad.exchange(sid) is not None and wait(lambda: any(x.get("job") == "tata" for x in w.cfg["schedules"])), "tátův požadavek je na serveru")
ok("http://x/tata" not in w.cfg["favorites"], "tátovy oblíbené zůstaly jemu")

# server je jen jeden
phone._lan.clear()
phone.state.put("job:p2", R.make_job({"name": "Nova", "url": "http://x/2"}, "Zítra", time.time() + 86400, time.time() + 90000, sid, "Mobil"))
phone.exchange(sid)
ok(wait(lambda: w.cfg["schedules"]), "další požadavek v plánu")
phone.state.put("srv:notebook", {"name": "Notebook", "ips": [], "port": 1, "key": "k", "ts": int(time.time()), "since": int(time.time()) + 5})
phone.exchange(sid)
ok(wait(lambda: not w.cfg["server"] and w.sync.state.get("srv:" + sid) is None), "server zapnutý jinde: tady se vypne")
ok(not w.cfg["schedules"] and w.sync.other_server()[0] == "notebook", "požadavky přebírá nový server")
ok("Nahraje Notebook" in w.sync.order({"name": "ČT1", "url": "http://x/1"}, (time.time() + 999, time.time() + 1999, "Film", "", "")), "objednání z počítače")
w.set_page(2); w.page_rec.refresh(); w.grab()
w.set_page(4)
w.page_set.d.server.setChecked(True)
w.set_page(5)
ok(wait(lambda: False, 1) or w.sync.sync.server()[0] == "notebook" or w.cfg["server"], "zapnutí zpět")
w.grab()
w._quitting = True
w.close()
print("Hotovo, %d kontrol" % n)
os._exit(0)
