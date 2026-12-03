import os
import sys
import shutil
import subprocess

from .config import UA, IS_WIN

from . import recopts

# klíč kodeku -> (popisek, rodina, backend)
ENCODERS = {
    "copy": ("Kopie obrazu (bez překódování)", "copy", "copy"),
    "libx265": ("H.265 – CPU (x265)", "hevc", "x"),
    "libx264": ("H.264 – CPU (x264)", "h264", "x"),
    "hevc_vaapi": ("H.265 – GPU (VAAPI)", "hevc", "vaapi"),
    "h264_vaapi": ("H.264 – GPU (VAAPI)", "h264", "vaapi"),
    "hevc_amf": ("H.265 – AMD (AMF)", "hevc", "amf"),
    "h264_amf": ("H.264 – AMD (AMF)", "h264", "amf"),
    "hevc_nvenc": ("H.265 – NVIDIA (NVENC)", "hevc", "nvenc"),
    "h264_nvenc": ("H.264 – NVIDIA (NVENC)", "h264", "nvenc"),
    "hevc_qsv": ("H.265 – Intel (QSV)", "hevc", "qsv"),
    "h264_qsv": ("H.264 – Intel (QSV)", "h264", "qsv"),
}
BACKENDS = ["amf", "nvenc", "qsv", "x"] if IS_WIN else ["vaapi", "nvenc", "x"]
MODE_COPY = "copy"


def encoder_label(k):
    return ENCODERS.get(k, (k,))[0]


def popen_kwargs():
    """Na Windows nezobrazovat konzoli ffmpeg."""
    return {"creationflags": 0x08000000} if IS_WIN else {}


def find_ffmpeg(custom=""):
    if custom and os.path.exists(custom):
        return custom
    exe = "ffmpeg.exe" if IS_WIN else "ffmpeg"
    bases = []
    if getattr(sys, "frozen", False):
        bases.append(os.path.dirname(sys.executable))
        if getattr(sys, "_MEIPASS", None):
            bases.append(sys._MEIPASS)
    bases.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for b in bases:
        for rel in (("ffmpeg", "bin", exe), ("ffmpeg", exe), (exe,)):
            p = os.path.join(b, *rel)
            if os.path.exists(p):
                return p
    return shutil.which("ffmpeg")


def list_gpus():
    res = []
    d = "/dev/dri"
    if IS_WIN or not os.path.isdir(d):
        return res
    for p in sorted(os.listdir(d)):
        if not p.startswith("renderD"):
            continue
        drv = vendor = ""
        base = "/sys/class/drm/%s/device" % p
        try:
            drv = os.path.basename(os.readlink(base + "/driver"))
        except Exception:
            pass
        try:
            with open(base + "/vendor") as f:
                vendor = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}.get(f.read().strip(), "")
        except Exception:
            pass
        res.append((os.path.join(d, p), "%s %s (%s)" % (vendor or "GPU", drv, p)))
    return res


def pick_gpu(pref=""):
    gpus = list_gpus()
    if pref and any(p == pref for p, _ in gpus):
        return pref
    for p, label in gpus:
        if "AMD" in label or "amdgpu" in label:
            return p
    return gpus[0][0] if gpus else None


_SPEED = {  # preset -> parametr enkodéru
    "x": {"fast": "veryfast", "balanced": "faster", "quality": "medium"},
    "nvenc": {"fast": "p2", "balanced": "p4", "quality": "p6"},
    "amf": {"fast": "speed", "balanced": "balanced", "quality": "quality"},
    "qsv": {"fast": "veryfast", "balanced": "medium", "quality": "slower"},
}


def video_args(enc, o, gpu_pref=""):
    """Vrátí (argumenty před -i, argumenty videa vč. filtrů) pro daný enkodér a volby."""
    if enc == "copy":
        return [], ["-c:v", "copy"]
    fam, be = ENCODERS[enc][1], ENCODERS[enc][2]
    q, kb = int(o["quality"]), int(o["bitrate"])
    byr = o["rc"] == "bitrate"
    sp = _SPEED.get(be, {}).get(o["preset"], "")
    vf = []
    if o["deinterlace"]:
        vf.append("yadif")
    if o["scale"] != "orig":
        vf.append("scale=-2:%s" % o["scale"])
    if o["fps"] != "orig":
        vf.append("fps=%s" % o["fps"])
    pre, v = [], ["-c:v", enc]
    rate = ["-b:v", "%dk" % kb, "-maxrate", "%dk" % int(kb * 1.5), "-bufsize", "%dk" % (kb * 2)]
    if be == "vaapi":
        pre = ["-vaapi_device", pick_gpu(gpu_pref) or "/dev/dri/renderD128"]
        vf += ["format=nv12", "hwupload"]
        v += rate if byr else ["-qp", str(q)]
    elif be == "amf":
        v += ["-usage", "transcoding", "-quality", sp]
        v += (["-rc", "vbr_peak"] + rate) if byr else ["-rc", "cqp", "-qp_i", str(q), "-qp_p", str(q + 2), "-qp_b", str(q + 2)]
    elif be == "nvenc":
        v += ["-preset", sp]
        v += (["-rc", "vbr"] + rate) if byr else ["-rc", "constqp", "-qp", str(q)]
    elif be == "qsv":
        v += ["-preset", sp]
        v += rate if byr else ["-global_quality", str(q)]
    else:  # x264 / x265
        v += ["-preset", sp]
        v += rate if byr else ["-crf", str(q)]
        if fam == "hevc":
            v += ["-tag:v", "hvc1"] if recopts.effective_container(o) == "mp4" else []
        v += ["-pix_fmt", "yuv420p"]
    if vf:
        v = ["-vf", ",".join(vf)] + v
    return pre, v


def probe_encoder(ff, enc, gpu_pref=""):
    """Skutečně zkusí zakódovat pár snímků. Vrátí (ok, poslední řádek chyby)."""
    o = recopts.full({"encoder": enc})
    pre, v = video_args(enc, o, gpu_pref)
    cmd = [ff, "-hide_banner", "-loglevel", "error"] + pre + \
          ["-f", "lavfi", "-i", "color=c=black:s=640x360:r=25:d=1"] + v + ["-frames:v", "5", "-f", "null", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=25, **popen_kwargs())
        if r.returncode == 0:
            return True, ""
        lines = [l for l in (r.stderr or "").strip().splitlines() if l.strip()]
        return False, lines[-1] if lines else "kód %s" % r.returncode
    except Exception as e:
        return False, str(e)


def detect_modes(ff, gpu_pref=""):
    """Vrátí (seznam dostupných enkodérů, poznámky). HW enkodéry se ověřují skutečným testem."""
    if not ff:
        return ["copy"], ["ffmpeg nenalezen"]
    try:
        enc_out = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True,
                                 timeout=15, **popen_kwargs()).stdout
    except Exception as e:
        return ["copy"], [str(e)]
    ok_list, notes = [], []
    for fam in ("hevc", "h264"):
        for be in BACKENDS:
            key = next((k for k, v in ENCODERS.items() if v[1] == fam and v[2] == be), None)
            if not key:
                continue
            if (" %s " % key) not in enc_out:
                if be in ("vaapi", "amf"):
                    notes.append("%s: tento ffmpeg ho neobsahuje" % key)
                continue
            if be == "x":
                ok_list.append(key)
                continue
            ok, err = probe_encoder(ff, key, gpu_pref)
            if ok:
                ok_list.append(key)
            else:
                notes.append("%s nefunguje: %s" % (key, err))
    return ok_list + ["copy"], notes


def build_record_cmd(ff, url, out, o, gpu_pref="", segmented=False):
    """Složí příkaz ffmpeg podle voleb. `out` = cesta (u segmentace strftime vzor)."""
    enc = o["encoder"]
    cont = recopts.effective_container(o)
    pre, v = video_args(enc, o, gpu_pref)
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error"]
    if url.lower().startswith("http"):
        cmd += ["-user_agent", UA]
        if o["reconnect"]:
            cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
    cmd += pre + ["-i", url, "-map", "0:v:0?"]
    cmd += ["-map", "0:a:0?"] if o["audio_tracks"] == "first" else ["-map", "0:a?"]
    if o["subs"] and cont == "ts":
        cmd += ["-map", "0:s?"]
    cmd += v
    if o["audio"] == "copy":
        cmd += ["-c:a", "copy"]
    else:
        cmd += ["-c:a", "aac", "-b:a", "%dk" % int(o["audio_bitrate"])]
    if o["subs"] and cont == "ts":
        cmd += ["-c:s", "copy"]
    fmt = {"mkv": "matroska", "mp4": "mp4", "ts": "mpegts"}[cont]
    mp4opts = ["-movflags", "+frag_keyframe+empty_moov+default_base_moof"] if cont == "mp4" else []
    if segmented and o["seg_minutes"] > 0:
        cmd += ["-f", "segment", "-segment_time", str(int(o["seg_minutes"]) * 60), "-segment_format", fmt,
                "-reset_timestamps", "1", "-strftime", "1"]
        if mp4opts:
            cmd += ["-segment_format_options", "movflags=+frag_keyframe+empty_moov+default_base_moof"]
    else:
        cmd += mp4opts + ["-f", fmt]
    return cmd + [out]


def build_timeshift_cmd(ff, url, folder, minutes):
    n = max(8, int(minutes * 60 / 4))
    return [ff, "-y", "-hide_banner", "-loglevel", "error"] + (["-user_agent", UA] if url.lower().startswith("http") else []) + ["-i", url,
            "-map", "0:v:0?", "-map", "0:a?", "-c", "copy", "-f", "hls", "-hls_time", "4",
            "-hls_list_size", str(n), "-hls_flags", "delete_segments+omit_endlist",
            "-hls_segment_filename", os.path.join(folder, "seg_%05d.ts"), os.path.join(folder, "index.m3u8")]
