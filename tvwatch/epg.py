import calendar
import gzip
import io
import re
import time
import xml.etree.ElementTree as ET

from .epgmatch import chan_keys, countries_for, epg_keys


def parse_xmltv_time(s):
    m = re.match(r"\s*(\d{12,14})\s*([+-]\d{4})?", s or "")
    if not m:
        return 0
    try:
        t = calendar.timegm(time.strptime(m.group(1).ljust(14, "0"), "%Y%m%d%H%M%S"))
    except ValueError:
        return 0
    off = m.group(2)
    if off:
        sign = 1 if off[0] == "+" else -1
        t -= sign * (int(off[1:3]) * 3600 + int(off[3:5]) * 60)
    return t


class EpgData:
    """Program z více zdrojů. Každá stanice zdroje má vlastní klíč (eid), zdroje se nemíchají."""

    def __init__(self):
        self.progs = {}       # eid -> [(začátek, konec, název, popis, kategorie)]
        self._index = {}      # (země, klíč názvu) -> [eid, …] v pořadí zdrojů
        self._idc = {}
        self._n = 0

    def count(self):
        return len(self.progs)

    def add(self, cc, names, progs):
        """Přidá jeden zdroj (země „CZ“, „SK“ …, prázdná = vlastní zdroj)."""
        self._n += 1
        for xid, lst in progs.items():
            eid = "%d:%s" % (self._n, xid)
            self.progs[eid] = lst
            for k in epg_keys(xid, names.get(xid, ())):
                self._index.setdefault((cc, k), []).append(eid)
        self._idc.clear()

    def id_for(self, ch):
        key = (ch.get("tvg_id") or "", ch.get("name") or "", ch.get("country") or "")
        if key not in self._idc:
            self._idc[key] = self._find(*key)
        return self._idc[key]

    def _find(self, tid, name, country):
        keys = chan_keys(name, tid, country)
        ccs = countries_for(country, tid)
        for tier in (0, 1, 2):
            for cc in ccs:
                for t, k, only in keys:
                    if t == tier and (not only or only == cc):
                        r = self._index.get((cc, k))
                        if r:
                            return r[0]
        return None

    def unmatched(self, chans, cc):
        return sum(1 for c in chans if countries_for(c.get("country"), c.get("tvg_id"))[0] == cc and not self.id_for(c))

    def now_next(self, ch, ts):
        eid = self.id_for(ch)
        if not eid:
            return None, None
        cur = nxt = None
        for p in self.progs[eid]:
            if p[0] <= ts < p[1]:
                cur = p
            elif p[0] > ts:
                nxt = p
                break
        return cur, nxt

    def programs(self, ch):
        eid = self.id_for(ch)
        return self.progs.get(eid, []) if eid else []

    def upcoming(self, ch, ts, limit=80):
        return [p for p in self.programs(ch) if p[1] > ts][:limit]

    def search(self, text, ts, limit=200):
        q = text.lower().strip()
        res = []
        for eid, lst in self.progs.items():
            for p in lst:
                if p[1] > ts and q in p[2].lower():
                    res.append((eid, p))
        res.sort(key=lambda x: x[1][0])
        return res[:limit]


def _text(el, tag):
    """Text prvku česky, jinak slovensky, jinak první uvedený."""
    best, rank = "", 9
    for x in el.findall(tag):
        t = (x.text or "").strip()
        if not t:
            continue
        lang = (x.get("lang") or "").lower()[:2]
        r = 0 if lang == "cs" else 1 if lang == "sk" else 2
        if r < rank:
            best, rank = t, r
    return best


def parse_xmltv(src, ts_min, ts_max):
    """Čte XMLTV průběžně (i .gz). Vrátí (názvy {id: [názvy]}, program {id: [...]}).
    Soubor poškozený uprostřed se využije aspoň po místo chyby."""
    f = io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else open(src, "rb")
    names, progs = {}, {}
    try:
        head = f.read(2); f.seek(0)
        stream = gzip.GzipFile(fileobj=f) if head == b"\x1f\x8b" else f
        root = None
        try:
            for ev, el in ET.iterparse(stream, events=("start", "end")):
                if ev == "start":
                    if root is None:
                        root = el
                    continue
                if el.tag == "channel":
                    cid = el.get("id")
                    if cid:
                        names[cid] = [d.text for d in el.findall("display-name") if d.text]
                elif el.tag == "programme":
                    st, sp, cid = parse_xmltv_time(el.get("start")), parse_xmltv_time(el.get("stop")), el.get("channel")
                    if cid and sp >= ts_min and 0 < st <= ts_max and sp > st:
                        progs.setdefault(cid, []).append((st, sp, _text(el, "title"), _text(el, "desc")[:1500], _text(el, "category")))
                else:
                    continue
                root.clear()          # hotové prvky hned uvolnit, jinak paměť roste s celým souborem
        except (ET.ParseError, EOFError, OSError):
            if not progs:
                raise
    finally:
        f.close()
    now = time.time()
    out = {}
    for cid, lst in progs.items():
        lst.sort()
        clean = []
        for p in lst:
            if not clean or p[0] >= clean[-1][1] - 60:      # zdvojené a překrývající se pořady vynechat
                clean.append(p)
        if clean[-1][1] > now or ts_max < now:
            out[cid] = clean
    return names, out
