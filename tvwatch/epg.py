import calendar
import gzip
import io
import re
import time
import xml.etree.ElementTree as ET

from .m3u import norm_name


def parse_xmltv_time(s):
    m = re.match(r"\s*(\d{12,14})\s*([+-]\d{4})?", s or "")
    if not m:
        return 0
    d = m.group(1).ljust(14, "0")
    t = calendar.timegm(time.strptime(d, "%Y%m%d%H%M%S"))
    off = m.group(2)
    if off:
        sign = 1 if off[0] == "+" else -1
        t -= sign * (int(off[1:3]) * 3600 + int(off[3:5]) * 60)
    return t


class EpgData:
    def __init__(self):
        self.progs = {}
        self.names = {}
        self._idc = {}
        self._lc = None

    def count(self):
        return len(self.progs)

    def merge(self, o):
        for cid, lst in o.progs.items():
            cur = self.progs.setdefault(cid, [])
            seen = {p[0] for p in cur}
            cur.extend(p for p in lst if p[0] not in seen)
            cur.sort()
        for n, cid in o.names.items():
            self.names.setdefault(n, cid)
        self._idc.clear()
        self._lc = None

    def _build_maps(self):
        self._lc = {cid.lower(): cid for cid in self.progs}
        self._base = {}
        for cid in self.progs:
            self._base.setdefault(norm_name(cid.split(".")[0]), cid)
        self._names_sorted = [(k, v) for k, v in self.names.items() if v in self.progs and len(k) >= 3]

    def id_for(self, ch):
        key = (ch.get("tvg_id", ""), ch.get("name", ""))
        if key in self._idc:
            return self._idc[key]
        if getattr(self, "_lc", None) is None:
            self._build_maps()
        eid = None
        tid = ch.get("tvg_id") or ""
        nn = norm_name(ch.get("name", ""))
        if tid and tid in self.progs:
            eid = tid
        elif tid and tid.lower() in self._lc:
            eid = self._lc[tid.lower()]
        else:
            c = self.names.get(nn)
            if c in self.progs:
                eid = c
            elif tid:
                eid = self._base.get(norm_name(tid.split(".")[0]))
            if not eid and nn in self._base:
                eid = self._base[nn]
            if not eid and len(nn) >= 3:
                # shoda na začátek názvu ("nova" ↔ "novatv"), ale ne "ct2" ↔ "ct24" ani "nova" ↔ "novacinema"
                for k, v in self._names_sorted:
                    a_, b_ = (k, nn) if len(k) < len(nn) else (nn, k)
                    if k != nn and b_.startswith(a_) and len(b_) - len(a_) <= 3 and not b_[len(a_)].isdigit():
                        eid = v
                        break
        self._idc[key] = eid
        return eid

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
        eid = self.id_for(ch)
        if not eid:
            return []
        return [p for p in self.progs[eid] if p[1] > ts][:limit]

    def search(self, text, ts, limit=200):
        q = text.lower().strip()
        res = []
        for eid, lst in self.progs.items():
            for p in lst:
                if p[1] > ts and q in p[2].lower():
                    res.append((eid, p))
        res.sort(key=lambda x: x[1][0])
        return res[:limit]


def parse_xmltv(data, ts_min, ts_max):
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    out = EpgData()
    for _, el in ET.iterparse(io.BytesIO(data), events=("end",)):
        if el.tag == "channel":
            cid = el.get("id")
            if cid:
                out.names.setdefault(norm_name(cid), cid)
                for dn in el.findall("display-name"):
                    if dn.text:
                        out.names.setdefault(norm_name(dn.text), cid)
            el.clear()
        elif el.tag == "programme":
            st = parse_xmltv_time(el.get("start"))
            sp = parse_xmltv_time(el.get("stop"))
            cid = el.get("channel")
            if cid and sp >= ts_min and st <= ts_max and sp > st:
                t = el.find("title")
                d = el.find("desc")
                c = el.find("category")
                out.progs.setdefault(cid, []).append((
                    st, sp, (t.text or "").strip() if t is not None else "",
                    (d.text or "").strip() if d is not None else "",
                    (c.text or "").strip() if c is not None else ""))
            el.clear()
    for lst in out.progs.values():
        lst.sort()
    return out
