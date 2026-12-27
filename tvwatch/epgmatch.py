"""Párování kanálů s programem (EPG). Stejná pravidla má Android verze (EpgMatch.kt) – měnit v obou.

Zásady:
- český program má přednost, potom slovenský; cizí jen pro kanály z dané země,
- nic se neodhaduje podle začátku názvu (dřív „Óčko“ dostalo program „Óčko Black“),
- program kanálu je vždy z jediného zdroje, různé stanice se nemíchají dohromady.
"""
import functools
import re
import unicodedata

QUAL = {"hd", "fhd", "uhd", "sd", "4k", "hq", "hevc", "h265", "h264", "1080p", "720p", "576p", "540p", "480p", "360p"}
FEEDS = {"", "sd", "hd", "fhd", "uhd", "4k", "czechia", "czechrepublic", "slovakia", "cz", "sk"}
PRE = ("televizia", "televize", "tv")
SUF = ("television", "televizia", "televize", "channel", "tv")

# název kanálu -> jiné názvy téže stanice v EPG (zkouší se v tomto pořadí)
ALIASES = {
    "ctd": ("ctdecko", "ctdctart"), "ctdecko": ("ctd", "ctdctart"), "ctart": ("ctdctart",), "ctdctart": ("ctdecko", "ctart"),
    "ct4": ("ctsport",), "ctsport": ("ct4",), "ct4sport": ("ctsport",),
    "jednotka": ("stv1", "rtvs1", "stvr1", "rtvsjednotka", "stvrjednotka"), "stvr1": ("jednotka",), "rtvs1": ("jednotka",),
    "stvrjednotka": ("jednotka",), "rtvsjednotka": ("jednotka",),
    "dvojka": ("stv2", "rtvs2", "stvr2", "rtvsdvojka", "stvrdvojka"), "stvr2": ("dvojka",), "rtvs2": ("dvojka",),
    "stvrdvojka": ("dvojka",), "rtvsdvojka": ("dvojka",),
    "stvr24": ("rtvs24", "24"), "rtvs24": ("stvr24", "24"), "24": ("rtvs24", "stvr24"),
    "sport": ("rtvssport", "stvrsport"), "stvrsport": ("rtvssport", "sport"), "rtvssport": ("sport", "stvrsport"),
    "novainternational": ("novaint", "novaintl"), "primafamily": ("prima",),
    "vychodoceska": ("v1tv", "v1"), "v1": ("v1tv",),
    "nationalgeographic": ("ngc", "natgeo"), "natgeo": ("nationalgeographic", "ngc"),
    "nationalgeographicwild": ("ngcwild", "natgeowild"), "natgeowild": ("nationalgeographicwild", "ngcwild"),
    "investigationdiscovery": ("id",), "eurosport": ("eurosport1",), "eurosport1": ("eurosport",),
    "crimeandinvestigation": ("crimeandinv",), "klasik": ("markizaklasik",), "jojplus": ("plus",),
    "cnninternational": ("cnn", "cnnintleurope"), "cnn": ("cnnintleurope",),
}


CANON = {"cinemax1": "cinemax", "discoverytlc": "tlc"}


@functools.lru_cache(maxsize=60000)
def norm(s):
    """„ČT 1 HD (1080p) Ⓢ“ -> „ct1“"""
    s = "".join(c for c in (s or "") if unicodedata.category(c) != "So")       # Ⓢ, Ⓖ … z Free-TV
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[\(\[].*?[\)\]]", " ", s).replace("+", " plus ")
    s = "".join(w for w in re.split(r"[\W_]+", s) if w and w not in QUAL)
    s = s.replace("slagr", "slager")
    return CANON.get(s, s)


@functools.lru_cache(maxsize=60000)
def loose(k):
    """Bez slov TV / Televize / Channel: „tvnova“ -> „nova“, „polartv“ -> „polar“."""
    for p in PRE:
        if k.startswith(p) and len(k) - len(p) >= 3:
            k = k[len(p):]
            break
    for p in SUF:
        if k.endswith(p) and len(k) - len(p) >= 3:
            k = k[:-len(p)]
            break
    return k


_ID_CC = re.compile(r"\.([a-z]{2})$", re.I)


def split_id(tid):
    """„CT1.cz@SD“ -> („CT1“, „CZ“, „sd“)"""
    base, _, feed = (tid or "").strip().partition("@")
    m = _ID_CC.search(base)
    cc = m.group(1).upper() if m else ""
    return (base[:m.start()] if m else base), ("UK" if cc == "GB" else cc), feed.strip().lower()


def countries_for(country, tid):
    """Pořadí zemí, ve kterých se program hledá. Česko a Slovensko: vždy nejdřív česky, pak slovensky."""
    cc = (country or "").strip().upper().split(";")[0]
    cc = "UK" if cc == "GB" else cc
    idcc = split_id(tid)[1]
    if idcc in ("CZ", "SK"):
        cc = idcc
    if cc in ("CZ", "SK"):
        return ("CZ", "SK", "")
    if cc:
        return (cc, "")
    return (idcc, "") if idcc else ("CZ", "SK", "")


def chan_keys(name, tid, country=""):
    """Klíče kanálu od nejjistějšího: [(stupeň, klíč, jen_pro_zemi)]"""
    out, seen = [], set()

    def add(tier, k, only=""):
        if len(k) >= 2 and (k, only) not in seen:
            seen.add((k, only))
            out.append((tier, k, only))
    base, idcc, feed = split_id(tid)
    names = [norm(name)]
    if base and feed in FEEDS and names[0] != "ctdctart":      # ČT:D/ČT art má společný program (den + večer)
        # „Cinemax.cz@Romania“ je jiná verze kanálu – id se nepoužije
        names.append(norm(base))
    for k in names:
        add(0, k); add(0, loose(k))
    for k in names:
        cc = (idcc or country or "").upper()
        if cc in ("CZ", "SK") and k.endswith(cc.lower()) and len(k) >= 5:
            add(1, k[:-2], cc)                 # „Prima Krimi SK“ -> „primakrimi“, ale jen ze slovenského EPG
    for k in names:
        for a in ALIASES.get(k, ()) or ALIASES.get(loose(k), ()):
            add(2, a)
    return out


def epg_keys(eid, names):
    ks = []
    for k in [norm(re.sub(r"[()\[\]]", " ", n)) for n in [split_id(eid)[0], *names]]:      # „France 24 (FR)“ ≠ „France 24“
        for x in (k, loose(k)):
            if len(x) >= 2 and x not in ks:
                ks.append(x)
    return ks
