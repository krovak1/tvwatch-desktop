"""Výběr pořadů a kanálů pro stránku Domů. Bez Qt, pravidla jsou stejná jako v TV Watch pro Android."""
import re
from datetime import datetime, timedelta

LIMIT = 24
SOON = 45 * 60                      # „začíná za chvíli“
FILM = re.compile(r"\b(film|filmy|movie|movies|feature film|kino)\b", re.I)
SPORT = re.compile(r"\b(sport|sporty|sports|fotbal|futbal|football|soccer|hokej|hockey|tenis|tennis)\b", re.I)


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
        if c["url"] not in seen:
            seen.add(c["url"])
            out.append(c)
    return out


ROWS = ("now", "rec", "fav", "evening", "film", "sport", "soon", "recent")


def layout(saved):
    """[(řada, zapnuto)]: uložené pořadí, neznámé řady se vynechají a nové přidají na své místo."""
    out = [(k, bool(on)) for k, on in (x for x in saved or [] if isinstance(x, (list, tuple)) and len(x) == 2) if k in ROWS]
    have = {k for k, _ in out}
    for i, k in enumerate(ROWS):
        if k not in have:
            out.insert(i if not out else min(i, len(out)), (k, True))
    return out


def shelves(favs, recent, chans, dead, programs, eid, now):
    """[(klíč, položky)]; položka je (kanál, pořad nebo None). Prázdné řady se vynechají."""
    e0, e1, tomorrow = evening(now)
    rows = {k: [] for k in ("now", "soon", "evening", "film", "sport")}
    used = set()                                   # stanice ve více kvalitách se ukáže jednou
    for ch in order(favs, recent, chans, dead):
        e = eid(ch)
        if not e or e in used:
            continue
        used.add(e)
        best = None
        soon = False
        for p in programs(ch):
            if p[1] <= now:
                continue
            if p[0] > now + 86400 and p[0] >= e1:
                break
            if p[0] <= now:
                rows["now"].append((ch, p))
            elif p[0] <= now + SOON and not soon:
                soon = True
                rows["soon"].append((ch, p))
            if e0 <= p[0] < e1 and (best is None or p[1] - p[0] > best[1] - best[0]):
                best = p                           # hlavní pořad večera = nejdelší v hlavním čase
            if p[0] < now + 86400 and p[4]:
                if FILM.search(p[4]) and p[1] - p[0] >= 3600:
                    rows["film"].append((ch, p))
                elif SPORT.search(p[4]):
                    rows["sport"].append((ch, p))
        if best:
            rows["evening"].append((ch, best))
    for k in ("soon", "film", "sport"):
        rows[k].sort(key=lambda x: x[1][0])
    live = {c["url"]: c for c in chans}
    res = [("now", rows["now"]), ("fav", [(live.get(c["url"], c), None) for c in favs]),
           ("tomorrow" if tomorrow else "evening", rows["evening"]), ("film", rows["film"]), ("sport", rows["sport"]),
           ("soon", rows["soon"]), ("recent", [(live.get(c["url"], c), None) for c in recent])]
    return [(k, v[:LIMIT]) for k, v in res if v]
