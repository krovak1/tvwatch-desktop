"""Převod mezi nastavením TV Watch a společným stavem. Bez Qt."""
from . import sources as S

KEYS = ("name", "url", "group", "logo", "tvg_id", "country")


def chan(c, **more):
    d = {k: c.get(k) or "" for k in KEYS}
    d["alts"] = list(c.get("alts") or [])
    d.update(more)
    return d


def back(v):
    d = dict(chan(v), srcs=[])
    if v.get("ugroup"):
        d["ugroup"] = v["ugroup"]
    return d


def collect(cfg):
    """Co z nastavení je společné, jako {klíč: hodnota}."""
    out = {"opt:countries": sorted(cfg["countries"]), "opt:hide_dead": bool(cfg["hide_dead"]), "pc:theme": cfg["theme"], "pc:accent": cfg["accent"]}
    if cfg["home_rows"]:
        out["opt:home"] = [[k, bool(on)] for k, on in cfg["home_rows"]]
    for i, (u, c) in enumerate(cfg["favorites"].items()):
        out["fav:" + u] = chan(c, o=i, **({"ugroup": c["ugroup"]} if c.get("ugroup") else {}))
    for n, l in cfg["lists"].items():
        out["list:" + n] = [chan(c) for c in l.values()]
    for c in cfg["sources_custom"]:
        out["own:" + c["id"]] = {k: c.get(k) or "" for k in ("name", "url", "cc", "epg")}
    kinds = {s["id"]: s["cat"] for s in S.catalog()}
    for sid, on in (cfg["sources_enabled"] or {}).items():
        if sid != "freetv" and kinds.get(sid) != S.CAT_COUNTRY and (on or sid not in kinds):
            out["src:" + sid] = bool(on)
    return out


def changes(cfg, state):
    """Rozdíl nastavení proti stavu; co z nastavení zmizelo, je None."""
    now = collect(cfg)
    d = {k: v for k, v in now.items() if state.get(k) != v}
    # údaje kanálu (logo, název) se mění s každou aktualizací zdrojů; u oblíbených rozhoduje jen výběr, pořadí a skupina
    there = sorted(state.all("fav").items(), key=lambda x: (x[1].get("o") or 0, x[1]["name"]))
    if [(u, c.get("ugroup") or "") for u, c in cfg["favorites"].items()] == [(u, v.get("ugroup") or "") for u, v in there]:
        d = {k: v for k, v in d.items() if not k.startswith("fav:")}
    for k, x in state.items.items():
        kind = k.split(":", 1)[0]
        if x[1] is not None and k not in now and (kind in ("fav", "list", "own") or kind == "src" and x[1]):
            d[k] = None if kind != "src" else False
    return d


def apply(cfg, state, diff):
    """Převezme změny ze stavu do nastavení. Vrací druhy, které se změnily."""
    kinds = {k.split(":", 1)[0] for k in diff}
    hit = set()
    if "fav" in kinds:
        cfg["favorites"] = {u: back(v) for u, v in sorted(state.all("fav").items(), key=lambda x: (x[1].get("o") or 0, x[1]["name"]))}
        hit.add("chan")
    if "list" in kinds:
        cfg["lists"] = {n: {c["url"]: back(c) for c in l if isinstance(c, dict) and c.get("url")} for n, l in sorted(state.all("list").items())}
        hit.add("chan")
    if "seen" in kinds:
        cfg["recent"] = [back(v) for v in state.all("seen").values()][:30]
        hit.add("chan")
    if "own" in kinds:
        cfg["sources_custom"] = [dict(v, id=i) for i, v in state.all("own").items()]
        hit.add("src")
    if kinds & {"src", "own"}:
        en = dict(cfg["sources_enabled"] or {})
        en.update({k[4:]: bool(state.get(k)) for k in diff if k.startswith("src:")})
        cfg["sources_enabled"] = en
        hit.add("src")
    for k, name, what in (("opt:countries", "countries", "src"), ("opt:hide_dead", "hide_dead", "chan"), ("opt:home", "home_rows", "home"),
                          ("pc:theme", "theme", "theme"), ("pc:accent", "accent", "theme")):
        v = state.get(k)
        if k in diff and v not in (None, []) and cfg[name] != v:
            cfg[name] = v
            hit.add(what)
    return hit
