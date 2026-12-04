import re
"""Katalog zdrojů (playlistů) a jejich nastavení. Bez závislosti na Qt."""
import hashlib

FREETV = "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"
IPTVORG = "https://iptv-org.github.io/iptv/"

COUNTRY_NAMES = {
    "CZ": "Česko", "SK": "Slovensko", "DE": "Německo", "AT": "Rakousko", "PL": "Polsko", "HU": "Maďarsko",
    "UK": "Velká Británie", "GB": "Velká Británie", "US": "USA", "FR": "Francie", "ES": "Španělsko", "IT": "Itálie",
    "CH": "Švýcarsko", "NL": "Nizozemsko", "BE": "Belgie", "DK": "Dánsko", "SE": "Švédsko", "NO": "Norsko",
    "FI": "Finsko", "IE": "Irsko", "PT": "Portugalsko", "GR": "Řecko", "TR": "Turecko", "UA": "Ukrajina",
    "RU": "Rusko", "RO": "Rumunsko", "BG": "Bulharsko", "HR": "Chorvatsko", "SI": "Slovinsko", "RS": "Srbsko",
    "CA": "Kanada", "AU": "Austrálie", "IN": "Indie", "JP": "Japonsko", "KR": "Korea", "CN": "Čína",
    "BR": "Brazílie", "MX": "Mexiko", "AR": "Argentina", "CL": "Chile", "AL": "Albánie", "BA": "Bosna a Hercegovina",
    "BY": "Bělorusko", "LT": "Litva", "LV": "Lotyšsko", "EE": "Estonsko", "MK": "Severní Makedonie", "AE": "SAE",
    "SA": "Saúdská Arábie", "EG": "Egypt", "IR": "Írán", "IL": "Izrael", "NZ": "Nový Zéland", "MT": "Malta",
}
IPTV_COUNTRIES = ["cz", "sk"] + [k.lower() for k in COUNTRY_NAMES if k not in ("CZ", "SK", "GB")]
IPTV_LANGS = {"ces": "Čeština", "slk": "Slovenština", "eng": "Angličtina", "deu": "Němčina", "pol": "Polština",
              "hun": "Maďarština", "fra": "Francouzština", "spa": "Španělština", "ita": "Italština", "rus": "Ruština"}
IPTV_CATS = {"news": "Zprávy", "sports": "Sport", "movies": "Filmy", "series": "Seriály", "music": "Hudba",
             "kids": "Děti", "documentary": "Dokumenty", "entertainment": "Zábava", "science": "Věda",
             "education": "Vzdělávání", "culture": "Kultura", "family": "Rodina", "cooking": "Vaření",
             "travel": "Cestování", "weather": "Počasí", "animation": "Animované"}

CAT_RECOMMENDED = "Doporučené"
CAT_COUNTRY = "Země (iptv-org)"
CAT_LANG = "Jazyky (iptv-org)"
CAT_TOPIC = "Kategorie (iptv-org)"
CAT_BIG = "Velké seznamy"
CAT_CUSTOM = "Vlastní zdroje"
CATEGORY_ORDER = [CAT_RECOMMENDED, CAT_COUNTRY, CAT_LANG, CAT_TOPIC, CAT_BIG, CAT_CUSTOM]


def norm_cc(c):
    c = (c or "").strip().upper()
    return "UK" if c == "GB" else c


def country_choices():
    """[(KOD, název)] všech nabízených zemí, Česko a Slovensko první, zbytek podle abecedy."""
    rest = sorted(((k, v) for k, v in COUNTRY_NAMES.items() if k not in ("CZ", "SK", "GB")), key=lambda kv: kv[1].lower())
    return [("CZ", COUNTRY_NAMES["CZ"]), ("SK", COUNTRY_NAMES["SK"])] + rest


def selected_countries(cfg):
    return {norm_cc(c) for c in (cfg["countries"] or [])}


def browsed_countries(cfg):
    return {norm_cc(c) for c in (cfg["countries_browsed"] or [])}


def country_source_id(cc):
    return "iptvorg-cc-" + norm_cc(cc).lower()


def country_name(code):
    return COUNTRY_NAMES.get((code or "").upper(), (code or "").upper() or "—")


def custom_id(name, url):
    return "c-" + hashlib.md5(("%s|%s" % (name, url)).encode("utf-8")).hexdigest()[:8]


def catalog():
    """Vestavěné zdroje: [{id, name, url, cat, cc, lang, default, note}]"""
    items = [dict(id="freetv", name="Free-TV (svět, ~2 200 kanálů)", url=FREETV, cat=CAT_RECOMMENDED, default=True,
                  note="Kurátorský seznam volně dostupných TV; obsahuje i Česko a Slovensko, kódy zemí a EPG ID.")]
    for cc in IPTV_COUNTRIES:
        items.append(dict(id="iptvorg-cc-" + cc, name=country_name(cc), url=IPTVORG + "countries/%s.m3u" % cc,
                          cat=CAT_COUNTRY, cc=cc.upper(), default=cc in ("cz", "sk"),
                          note="iptv-org – kanály dané země."))
    for code, nm in IPTV_LANGS.items():
        items.append(dict(id="iptvorg-lang-" + code, name=nm, url=IPTVORG + "languages/%s.m3u" % code,
                          cat=CAT_LANG, lang=code, default=False, note="iptv-org – kanály podle jazyka."))
    for code, nm in IPTV_CATS.items():
        items.append(dict(id="iptvorg-cat-" + code, name=nm, url=IPTVORG + "categories/%s.m3u" % code,
                          cat=CAT_TOPIC, default=False, note="iptv-org – kanály podle tématu (celý svět)."))
    items.append(dict(id="iptvorg-all", name="iptv-org – všechny kanály", url=IPTVORG + "index.m3u", cat=CAT_BIG,
                      default=False, note="Desetitisíce kanálů z celého světa. Načítání i kontrola funkčnosti potrvá déle."))
    return items


def all_sources(cfg):
    """Vestavěné + vlastní zdroje s příznakem enabled.
    Free-TV je zapnutý vždy, seznamy zemí iptv-org se zapínají automaticky podle vybraných zemí."""
    en = cfg["sources_enabled"] or {}
    want = selected_countries(cfg) | browsed_countries(cfg)
    res = []
    for s in catalog():
        s = dict(s); s["builtin"] = True
        if s["id"] == "freetv":
            s["enabled"] = True
        elif s["cat"] == CAT_COUNTRY:
            s["enabled"] = norm_cc(s.get("cc")) in want
        else:
            s["enabled"] = bool(en.get(s["id"], s.get("default", False)))
        res.append(s)
    for c in cfg["sources_custom"]:
        s = dict(c); s.update(builtin=True and False, cat=CAT_CUSTOM)
        s["enabled"] = bool(en.get(s["id"], True))
        res.append(s)
    return res


def raw_url(u):
    """Odkaz na stránku souboru na GitHubu (…/blob/…) převede na přímý odkaz na obsah (raw)."""
    u = (u or "").strip()
    m = re.match(r"^https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/(?:blob|raw)/(.+)$", u)
    if m:
        return "https://raw.githubusercontent.com/%s/%s/%s" % (m.group(1), m.group(2), m.group(3).split("#")[0])
    m = re.match(r"^https?://gist\.github\.com/([^/]+)/([0-9a-f]+)/?$", u)
    if m:
        return "https://gist.githubusercontent.com/%s/%s/raw" % (m.group(1), m.group(2))
    return u
