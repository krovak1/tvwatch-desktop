"""Server pro nahrávání: rozhoduje, co s požadavky ostatních zařízení, a zveřejňuje hotové nahrávky. Bez Qt."""
import hashlib
import os
import re
import secrets
import time

EXT = (".ts", ".mkv", ".mp4")


def new_id():
    return "%x%s" % (int(time.time() * 1000), secrets.token_hex(2))


def make_job(ch, title, start, stop, srv, by):
    return {"ch": {k: ch.get(k) or ("" if k != "alts" else []) for k in ("name", "url", "tvg_id", "country", "alts", "logo", "group")},
            "title": title, "start": int(start), "stop": int(stop), "srv": srv, "by": by}


def vid_of(rel):
    return hashlib.sha1(rel.replace("\\", "/").encode("utf-8", "replace")).hexdigest()[:14]


def cloud_name(vid, name, ext):
    """Jméno v cloudu: čitelné a bez znaků, které některý cloud neumí."""
    s = re.sub(r"[^\w\- ]+", "", name, flags=re.UNICODE).strip()[:80] or "nahravka"
    return "%s %s%s" % (s, vid[:6], ext)


def plan(state, planned, running, now, pad_a):
    """[(úkon, id, požadavek)] pro požadavky určené tomuto serveru. Úkony: add, late, cancel."""
    out = []
    jobs = state.all("job")             # server je jen jeden; převezme i požadavky určené tomu předchozímu
    for i, j in jobs.items():
        d = state.get("done:" + i)
        if i in planned or i in running or d and d.get("st") in ("ok", "err"):
            continue
        out.append(("add" if j["stop"] + pad_a - now > 30 else "late", i, j))
    for i in list(planned) + list(running):
        if i not in jobs:
            out.append(("cancel", i, None))
    return out


def scan(folder, busy, limit=500):
    """{id: (relativní cesta, velikost, čas)} hotových nahrávek; právě zapisované se vynechají."""
    files = []
    for root, _d, names in os.walk(folder):
        for n in names:
            p = os.path.join(root, n)
            if n.lower().endswith(EXT) and not busy(p):
                try:
                    s = os.stat(p)
                except OSError:
                    continue
                if s.st_size > 0:
                    files.append((s.st_mtime, os.path.relpath(p, folder), s.st_size))
    files.sort(reverse=True)
    return {vid_of(r): (r, n, t) for t, r, n in files[:limit]}


def publish(state, me, folder, found, extra):
    """Změny stavu, které zveřejní nahrávky ze složky. extra: {id: údaje z nahrávání (název, kanál, délka)}."""
    d = {}
    have = {i: v for i, v in state.all("vid").items() if v.get("srv") == me}
    for i, (rel, size, t) in found.items():
        o = have.get(i)
        if o and o.get("size") == size and i not in extra:
            continue
        name = os.path.splitext(os.path.basename(rel))[0].replace("_", " ")
        d["vid:" + i] = {**(o or {"name": name, "ch": "", "dur": 0, "cloud": "", "cfile": ""}), "srv": me, "file": rel.replace("\\", "/"),
                         "size": size, "t": int(t), **extra.get(i, {})}
    for i, v in have.items():
        if i not in found:                      # soubor zmizel z disku; kopie v cloudu se uklidí s ním
            d["vid:" + i] = None
            if state.get("up:" + i):
                d["up:" + i] = None
    return d


def uploads(state, me, days, now):
    """(co nahrát, co z cloudu smazat, čemu vypršela lhůta)"""
    up, rm, old = [], [], []
    for i, v in state.all("vid").items():
        if v.get("srv") != me:
            continue
        want = state.get("up:" + i)
        if want and v.get("cloud") and days and now - (v.get("ct") or now) > days * 86400:
            old.append(i)
        elif want and not v.get("cloud") and not v.get("err"):
            up.append(i)
        elif not want and v.get("cloud"):
            rm.append(i)
    return up, rm, old
