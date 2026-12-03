"""Parametry nahrávání a profily (bez závislosti na Qt)."""
import os
import re
import time

DEFAULT_REC = {
    "encoder": "libx265",      # copy | libx265 | libx264 | hevc_vaapi | h264_nvenc | ...
    "container": "mkv",        # mkv | mp4 | ts
    "rc": "quality",           # quality (CRF/QP) | bitrate
    "quality": 26,             # 16 (nejlepší) … 40 (nejmenší)
    "bitrate": 4000,           # kbit/s
    "preset": "fast",          # fast | balanced | quality (rychlost kódování)
    "scale": "orig",           # orig | 1080 | 720 | 576 | 480
    "fps": "orig",             # orig | 25 | 30 | 50
    "deinterlace": False,
    "audio": "aac",            # aac | copy
    "audio_bitrate": 160,
    "audio_tracks": "all",     # all | first
    "subs": False,             # titulky jen pro kontejner TS (kopie)
    "name_tpl": "{channel}_{date}_{time}",
    "subfolder": False,
    "seg_minutes": 0,
    "reconnect": True,
}

BUILTIN_PROFILES = {
    "Archiv – H.265 (doporučeno)": dict(encoder="libx265", container="mkv", rc="quality", quality=26, preset="fast"),
    "Vysoká kvalita": dict(encoder="libx265", container="mkv", rc="quality", quality=21, preset="balanced", audio_bitrate=256),
    "Úsporně – 720p": dict(encoder="libx265", container="mkv", rc="quality", quality=30, scale="720", audio_bitrate=128),
    "Kompatibilní – H.264 MP4": dict(encoder="libx264", container="mp4", rc="quality", quality=23, preset="fast"),
    "Kopie streamu (bez překódování)": dict(encoder="copy", container="ts", audio="copy", audio_tracks="all"),
}

CONTAINERS = {"mkv": "Matroska (.mkv)", "mp4": "MP4 (.mp4, fragmentovaný)", "ts": "MPEG-TS (.ts)"}
SCALES = {"orig": "Původní", "1080": "1080p", "720": "720p", "576": "576p", "480": "480p"}
FPS = {"orig": "Původní", "25": "25", "30": "30", "50": "50"}
PRESETS = {"fast": "Rychlé (nízká zátěž)", "balanced": "Vyvážené", "quality": "Kvalitní (vyšší zátěž)"}
TEMPLATE_HELP = "{channel} {title} {date} {time} {year} {month} {day} {enc}"


def full(opts=None):
    o = dict(DEFAULT_REC)
    if opts:
        o.update({k: v for k, v in opts.items() if k in DEFAULT_REC})
    return o


def profile_opts(name, user_profiles=None):
    if user_profiles and name in user_profiles:
        return full(user_profiles[name])
    if name in BUILTIN_PROFILES:
        return full(BUILTIN_PROFILES[name])
    return full()


def safe(s, maxlen=60):
    s = re.sub(r"[^\w\-]+", "_", s or "", flags=re.UNICODE).strip("_")
    return s[:maxlen] or ""


def effective_container(o):
    """MP4 neumí kopii MP2/AC3 zvuku z DVB – při kopii zvuku se použije MKV."""
    c = o["container"]
    if c == "mp4" and o["audio"] == "copy":
        return "mkv"
    return c


def make_out_path(o, ch, folder, title="", segmented=False, now=None):
    """Vrátí (cesta, přípona). Při segmentaci obsahuje strftime vzor (% ostatní escapováno)."""
    now = now or time.time()
    ext = effective_container(o)
    tm = time.localtime(now)
    if segmented:
        date_s, time_s = "%Y%m%d", "%H%M%S"
    else:
        date_s, time_s = time.strftime("%Y%m%d", tm), time.strftime("%H%M%S", tm)
    enc = "copy" if o["encoder"] == "copy" else o["encoder"].replace("lib", "")
    vals = {"channel": safe(ch.get("name", "")) or "kanal", "title": safe(title), "date": date_s, "time": time_s,
            "year": time.strftime("%Y", tm), "month": time.strftime("%m", tm), "day": time.strftime("%d", tm),
            "enc": enc}
    try:
        name = (o["name_tpl"] or DEFAULT_REC["name_tpl"]).format(**vals)
    except (KeyError, IndexError, ValueError):
        name = DEFAULT_REC["name_tpl"].format(**vals)
    name = re.sub(r"_+", "_", name).strip("_") or "nahravka"
    if segmented:
        # escapuj procenta mimo naše tokeny a doplň časovou značku, aby se segmenty nepřepisovaly
        name = name.replace("%", "%%").replace("%%Y%%m%%d", "%Y%m%d").replace("%%H%%M%%S", "%H%M%S")
        if "%H%M%S" not in name:
            name += "_%Y%m%d_%H%M%S" if "%Y%m%d" not in name else "_%H%M%S"
    d = folder
    if o["subfolder"]:
        d = os.path.join(folder, vals["channel"])
    if segmented:
        d = d.replace("%", "%%")
    return os.path.join(d, "%s.%s" % (name, ext)), ext


def describe(o):
    if o["encoder"] == "copy":
        v = "kopie obrazu"
    else:
        v = o["encoder"].replace("lib", "").replace("_", " ")
        v += " CRF/QP %d" % o["quality"] if o["rc"] == "quality" else " %d kb/s" % o["bitrate"]
    if o["scale"] != "orig":
        v += " %sp" % o["scale"]
    return "%s • %s" % (v, effective_container(o).upper())
