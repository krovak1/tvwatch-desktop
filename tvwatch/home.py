"""Výběr pořadů a kanálů pro stránku Domů. Bez Qt, pravidla jsou stejná jako v TV Watch pro Android."""
import re
import unicodedata
from datetime import datetime, timedelta
from functools import lru_cache

LIMIT = 24
SOON = 45 * 60                      # „začíná za chvíli“
W = r"(?:^|[^a-z0-9])(?:%s)(?:$|[^a-z0-9])"
# žánr podle programu, v pořadí, v jakém se zkouší (na textu bez diakritiky)
GENRES = [(k, re.compile(x)) for k, x in (
    ("sport", r"sport|fotbal|futbal|football|soccer|hokej|hockey|tenis|tennis|atletik|cyklist|biatlon|lyzov"),
    ("kids", r"detsk|deti|pohadk|rozpravk|kids|children|animovan|cartoon"),
    ("docs", r"dokument|documentar|prirod|cestopis|nature"),
    ("series", r"serial|series|sitcom|soap|telenovel"),
    ("film", W % "film|filmy|movie|movies|kino|drama|komedie|thriller|western"),
    ("news", r"zprav|spravod|news|publicist|aktualit"),
    ("music", r"hudb|hudobn|music|koncert"))]
# když program žánr neuvádí, rozhodne zaměření kanálu
CHANNELS = [(k, re.compile(x)) for k, x in (
    ("sport", r"sport|arena"),
    ("kids", r"decko|ct ?:d|jojko|disney|nick|minimax|kids|junior|" + W % "rik"),
    ("docs", r"docu|dokument|discovery|history|viasat|spektrum|national geo|nat geo|travel"),
    ("film", r"cinema|film|kino|movie"),
    ("news", r"news|zpravy|ta3|cnn|24(?:$|[^0-9])"),
    ("music", r"ocko|music|hudba|slagr|rebel|mtv|" + W % "hit"))]


def plain(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))


@lru_cache(maxsize=4096)
def _match(s, chan):
    s = plain(s)
    return next((k for k, r in (CHANNELS if chan else GENRES) if r.search(s)), "")


def genre(name, p):
    g = _match(p[4], False) if p[4] else _match(name, True)
    return "" if g == "film" and p[1] - p[0] < 3600 else g


def greeting(h):
    return "Dobré ráno" if 5 <= h < 9 else "Dobré dopoledne" if 9 <= h < 12 else "Dobré odpoledne" if 12 <= h < 18 \
        else "Dobrý večer" if 18 <= h < 23 else "Dobrou noc"


def evening(now):
    """(začátek okna, konec okna, je to zítra) – hlavní vysílací čas; pozdě večer se nabídne už zítřek."""
    d = datetime.fromtimestamp(now)
    tomorrow = (d.hour, d.minute) >= (21, 30)
    if tomorrow:
        d += timedelta(days=1)
    a = d.replace(hour=19, minute=45, second=0, microsecond=0).timestamp()
    return a, a + 2 * 3600, tomorrow


def order(favs, recent, chans, dead):
    """Kanály v pořadí, v jakém se nabízejí: oblíbené, naposledy sledované, pak Česko, Slovensko a ostatní."""
    live = {}
    for c in chans:
        live[c["url"]] = c
        for u in c.get("alts") or ():
            live.setdefault(u, c)
    rest = sorted((c for c in chans if not dead(c["url"])), key=lambda c: {"CZ": 0, "SK": 1}.get((c.get("country") or "").upper(), 2))
    out, seen = [], set()
    for c in list(favs) + list(recent) + rest:
        c = live.get(c["url"], c)
        if c["url"] not in seen and not dead(c["url"]):
            seen.add(c["url"])
            out.append(c)
    return out


ROWS = ("now", "fav", "soon", "rec", "evening", "late", "film", "series", "sport", "kids", "docs", "news", "music", "plan", "recent")
GENRE_ROWS = ("film", "series", "sport", "kids", "docs", "news", "music")


def layout(saved):
    """[(řada, zapnuto)]: uložené pořadí, neznámé řady se vynechají a nové přidají na své místo."""
    out = [(k, bool(on)) for k, on in (x for x in saved or [] if isinstance(x, (list, tuple)) and len(x) == 2) if k in ROWS]
    have = {k for k, _ in out}
    for i, k in enumerate(ROWS):
        if k not in have:
            out.insert(i if not out else min(i, len(out)), (k, True))
    return out


def shelves(favs, recent, chans, dead, programs, eid, now):
    """dead(adresa) = kanál teď nefunguje nebo není ověřený; na Domů se neukáže v žádné řadě.
    [(klíč, položky)]; položka je (kanál, pořad nebo None). Prázdné řady se vynechají."""
    e0, e1, tomorrow = evening(now)
    rows = {k: [] for k in ("now", "soon", "evening", "late") + GENRE_ROWS}
    used = set()                                   # stanice ve více kvalitách se ukáže jednou
    for ch in order(favs, recent, chans, dead):
        e = eid(ch)
        if not e or e in used:
            continue
        used.add(e)
        best = late = None
        soon, count = False, {}
        for p in programs(ch):
            if p[1] <= now:
                continue
            if p[0] > now + 86400 and p[0] >= e1 + 2.5 * 3600:
                break
            if p[0] <= now:
                rows["now"].append((ch, p))
            elif p[0] <= now + SOON and not soon:
                soon = True
                rows["soon"].append((ch, p))
            if e0 <= p[0] < e1 and (best is None or p[1] - p[0] > best[1] - best[0]):
                best = p                           # hlavní pořad večera = nejdelší v hlavním čase
            if e1 <= p[0] < e1 + 2.5 * 3600 and (late is None or p[1] - p[0] > late[1] - late[0]):
                late = p
            if p[0] < now + 86400:
                g = genre(ch["name"], p)
                if g and count.get(g, 0) < 3:      # nejvýš tři pořady z jednoho kanálu, ať je z čeho vybírat
                    count[g] = count.get(g, 0) + 1
                    rows[g].append((ch, p))
        if best:
            rows["evening"].append((ch, best))
        if late:
            rows["late"].append((ch, late))
    for k in ("soon",) + GENRE_ROWS:
        rows[k].sort(key=lambda x: x[1][0])
    live = {c["url"]: c for c in chans}
    favs, recent = ([c for c in l if not dead(live.get(c["url"], c)["url"])] for l in (favs, recent))
    res = [("now", rows["now"]), ("fav", [(live.get(c["url"], c), None) for c in favs]), ("soon", rows["soon"]),
           ("tomorrow" if tomorrow else "evening", rows["evening"]), ("late", rows["late"])] + [(k, rows[k]) for k in GENRE_ROWS] + \
          [("recent", [(live.get(c["url"], c), None) for c in recent])]
    return [(k, v[:LIMIT]) for k, v in res if v]
