"""Společný stav všech zařízení. Bez Qt.

Stav je slovník {klíč: [čas změny v ms, hodnota]}, null znamená odebráno. Každé zařízení zapisuje do cloudu jen svůj soubor
stav-<zařízení>.json a čte všechny, takže se při současném zápisu nic nepřepíše. U každého klíče vyhrává novější změna.
Stejný formát má TV Watch pro Android (State.kt) a stejný princip NewsForge.

Klíče:  opt:<jméno>    společné nastavení (countries, hide_dead, home = rozložení Domů [[řada, zapnuto], …])
        pc:<jméno>     nastavení jen pro počítače, mob:<jméno> jen pro mobil
        fav:<adresa>   oblíbený kanál {name, url, group, logo, tvg_id, country, alts, o = pořadí}
        list:<název>   vlastní seznam [kanál, …]          seen:<adresa>  naposledy sledovaný kanál
        own:<id>       vlastní zdroj {name, url, cc, epg}  src:<id>       zdroj zapnutý/vypnutý
        srv:<zařízení> server pro nahrávání {name, ips, port, key, ts, since = kdy byl zapnut; platí jen ten zapnutý naposledy}
        job:<id>       požadavek na nahrání {ch, title, start, stop, srv, by}; odebráním se zruší
        done:<id>      odpověď serveru {st: plan|rec|ok|err, msg, vid}
        vid:<id>       nahrávka na serveru {srv, name, ch, file, size, t, dur, cloud, cfile, ct, pct, err}
        up:<id>        uživatel chce nahrávku v cloudu; odebráním se z cloudu smaže
        pos:<id>       kde se skončilo při přehrávání nahrávky [s, délka]
"""
import hashlib
import json
import os
import re
import secrets
import threading
import time

DAY = 86_400_000
GONE_DAYS, SEEN_MAX = 120, 40
NAME = re.compile(r"stav-([A-Za-z0-9]{4,16})\.json")
KINDS = {"opt": None, "pc": None, "mob": None, "fav": dict, "list": list, "seen": dict, "own": dict, "src": bool, "srv": dict,
         "job": dict, "done": dict, "vid": dict, "up": bool, "pos": list}
TYPES = {"opt:countries": list, "opt:hide_dead": bool, "opt:home": list, "pc:theme": str, "pc:accent": str, "mob:theme": str}


REC = {"srv", "job", "done", "vid", "up"}        # co sdílí i ten, kdo chce mít společné jen nahrávky (třeba rodič)


def only_rec(m):
    return {k: x for k, x in m.items() if k.split(":", 1)[0] in REC}


def hash_of(b):
    return hashlib.sha1(b).hexdigest()


def _rank(x):
    return x[0], x[1] is not None, json.dumps(x[1], sort_keys=True, ensure_ascii=False)


def merge(maps):
    """Sloučí stavy: vyhrává novější změna; při shodě času všude stejná, ať se zařízení nepřetahují."""
    out = {}
    for m in maps:
        for k, x in m.items():
            o = out.get(k)
            if o is None or x[0] > o[0] or x[0] == o[0] and x[1] != o[1] and _rank(x) > _rank(o):
                out[k] = x
    return out


def prune(m, now):
    """Zapomene dávno odebrané věci, staré požadavky a přebytek historie, ať soubor neroste."""
    seen = sorted((x[0] for k, x in m.items() if k.startswith("seen:") and x[1] is not None), reverse=True)
    old = seen[SEEN_MAX - 1] if len(seen) > SEEN_MAX else 0

    def keep(k, x):
        kind = k.split(":", 1)[0]
        if x[1] is None:
            return now - x[0] < GONE_DAYS * DAY
        if kind == "seen":
            return x[0] >= old
        if kind in ("job", "done"):
            return now - x[0] < 60 * DAY
        return not (kind == "pos" and now - x[0] > 365 * DAY)
    return {k: x for k, x in m.items() if keep(k, x)}


def parse(d):
    """Stav z cizího souboru; co nedává smysl, se vynechá."""
    out = {}
    items = d.get("items") if isinstance(d, dict) else None
    for k, x in (items.items() if isinstance(items, dict) else ()):
        if not (isinstance(k, str) and ":" in k and len(k) < 3000 and isinstance(x, list) and len(x) == 2 and type(x[0]) is int):
            continue
        kind, v = k.split(":", 1)[0], x[1]
        if v is not None:
            t = TYPES.get(k) or KINDS.get(kind)
            if t and type(v) is not t:
                continue
            if kind in ("fav", "seen") and not (isinstance(v.get("name"), str) and isinstance(v.get("url"), str)):
                continue
            if kind == "job" and not (isinstance(v.get("ch"), dict) and isinstance(v["ch"].get("url"), str)
                                      and all(type(v.get(q)) in (int, float) for q in ("start", "stop"))):
                continue
        out[k] = [x[0], v]
    return out


class State:
    def __init__(self, folder, name):
        self.path = os.path.join(folder, "stav.json")
        self.name = name
        self.lock = threading.RLock()
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        self.items = parse(d)
        self.dev = d.get("dev") if re.fullmatch(r"[A-Za-z0-9]{4,16}", str(d.get("dev") or "")) else secrets.token_hex(5)
        self.fresh = not d
        self.rec_only = False
        self.changed = None                 # zavolá se po změně na tomhle zařízení

    def get(self, k, default=None):
        x = self.items.get(k)
        return default if x is None or x[1] is None else x[1]

    def all(self, kind):
        """{jméno: hodnota} jednoho druhu, od nejnovější změny."""
        n = len(kind) + 1
        with self.lock:
            l = [(x[0], k[n:], x[1]) for k, x in self.items.items() if k.startswith(kind + ":") and x[1] is not None]
        return {k: v for _t, k, v in sorted(l, key=lambda q: (-q[0], q[1]))}

    def put(self, k, v, seed=False):
        """seed = hodnota z doby před propojením: cloud má přednost, dokud ji uživatel znovu nezmění."""
        return self.put_many({k: v}, seed)

    def put_many(self, d, seed=False):
        with self.lock:
            n = 0
            for k, v in d.items():
                o = self.items.get(k)
                if o is not None and o[1] == v or o is None and v is None:
                    continue
                n += 1
                self.items[k] = [1 if seed and not o else max(int(time.time() * 1000), o[0] + 1 if o else 0), v]
            if n:
                self.save()
        if n and self.changed:
            self.changed()
        return n > 0

    def save(self):
        from .cloud import write_json
        with self.lock:
            write_json(self.path, dict(self.file(), items=self.items, dev=self.dev), private=True)

    def file(self):
        """Co se posílá ostatním."""
        with self.lock:
            return {"v": 1, "device": self.name, "type": "pc", "items": only_rec(self.items) if self.rec_only else dict(self.items)}

    def take(self, remotes):
        """Převezme novější změny ostatních. Vrací klíče, jejichž hodnota se tady změnila."""
        with self.lock:
            if self.rec_only:
                remotes = [only_rec(m) for m in remotes]
            new = prune(merge([self.items, *remotes]), int(time.time() * 1000))
            diff = {k for k in new.keys() | self.items.keys() if (new.get(k) or [0, None])[1] != (self.items.get(k) or [0, None])[1]}
            if new != self.items:
                self.items = new
                self.save()
            return diff
