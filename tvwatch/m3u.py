import re
import unicodedata


def norm_name(n):
    n = unicodedata.normalize("NFKD", (n or "").lower())
    n = "".join(c for c in n if not unicodedata.combining(c))
    n = re.sub(r"[\(\[].*?[\)\]]", "", n)
    n = re.sub(r"\b(hd|fhd|uhd|sd|4k|hq|hevc|h265|1080p|720p|576p|480p)\b", "", n)
    return re.sub(r"[\W_]+", "", n)


_ATTR = re.compile(r'([\w-]+)="([^"]*)"')
_Q4K = re.compile(r"\b(4k|uhd|2160p?)\b", re.I)
_QFHD = re.compile(r"\b(fhd|1080[pi]?)\b", re.I)
_QHD = re.compile(r"\b(hd|720p?)\b", re.I)
_QSD = re.compile(r"\b(sd|576p?|480p?|360p?|240p?)\b", re.I)


def detect_quality(name, url=""):
    """Vrátí '4K' / 'FHD' / 'HD' / 'SD' nebo '' (neuvedeno) podle názvu a URL."""
    t = "%s %s" % (name or "", (url or "")[-60:])
    for q, rx in (("4K", _Q4K), ("FHD", _QFHD), ("HD", _QHD), ("SD", _QSD)):
        if rx.search(t):
            return q
    return ""


def parse_m3u(text):
    """Vrati (kanaly, seznam EPG url z hlavicky)."""
    out, cur, epg = [], None, []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXTM3U"):
            m = re.search(r'(?:x-tvg-url|url-tvg)="([^"]*)"', line, re.I)
            if m:
                epg = [u.strip() for u in re.split(r"[,\s]+", m.group(1)) if u.strip()]
        elif line.startswith("#EXTINF"):
            attrs = {k.lower(): v for k, v in _ATTR.findall(line)}
            name = line.rsplit(",", 1)[-1].strip() if "," in line else ""
            name = name or attrs.get("tvg-name", "")
            cur = {"name": name or "Neznámý kanál", "group": (attrs.get("group-title", "").split(";")[0].strip()) or "Ostatní",
                   "logo": attrs.get("tvg-logo", ""), "tvg_id": attrs.get("tvg-id", ""),
                   "country": attrs.get("tvg-country", "").split(";")[0].strip().upper(),
                   "lang": attrs.get("tvg-language", "").split(";")[0].strip().lower()}
        elif line.startswith("#EXTGRP:") and cur is not None:
            cur["group"] = line.split(":", 1)[1].strip() or cur["group"]
        elif line and not line.startswith("#") and cur:
            cur["url"] = line
            cur["quality"] = detect_quality(cur["name"], line)
            out.append(cur)
            cur = None
    return out, epg


def merge_duplicates(chans, health=None):
    """Sloučí kanály se stejným normalizovaným názvem; ostatní URL jdou do 'alts'."""
    health = health or {}
    groups, order = {}, []
    for c in chans:
        k = (norm_name(c["name"]) or c["url"]) + "|" + (c.get("country") or "")
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(c)
    res = []
    for k in order:
        g = groups[k]

        qrank = {"4K": 0, "FHD": 1, "HD": 2, "": 3, "SD": 4}

        def score(c):
            h = health.get(c["url"])
            return (0 if h is True else (1 if h is None else 2), qrank.get(c.get("quality", ""), 3))
        first_name = g[0]["name"]
        g = sorted(g, key=score)
        main = dict(g[0])
        main["name"] = first_name
        main["alts"] = [c["url"] for c in g[1:] if c["url"] != main["url"]]
        main["srcs"] = sorted({x for c in g for x in c.get("srcs", [])})
        res.append(main)
    return res
