"""Kontrola funkčnosti kanálů na simulovaných vysíláních."""
import http.server
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
M, TS = "#EXTM3U\n#EXT-X-TARGETDURATION:4\n", b"\x47" + b"\0" * 5000
PAGES = {
    "/live.m3u8": M + "#EXTINF:4,\nold.ts\n#EXTINF:4,\nseg.ts\n", "/seg.ts": TS,
    "/master.m3u8": "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nsub/v.m3u8\n", "/sub/v.m3u8": M + "#EXTINF:4,\n/seg.ts\n",
    "/half.m3u8": "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nnic.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=2\nlive.m3u8\n",
    "/novideo.m3u8": M + "#EXTINF:4,\nchybi.ts\n", "/empty.m3u8": M, "/drm.m3u8": M + '#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x"\n#EXTINF:4,\nseg.ts\n',
    "/htmlseg.m3u8": M + "#EXTINF:4,\npage\n", "/page": "<html>" + "x" * 3000, "/stream.php?ch=Nova": M + "#EXTINF:4,\nseg.ts\n", "/stream.php?ch=Mrtva": M + "#EXTINF:4,\nchybi.ts\n",
    "/raw": TS, "/tiny.m3u8": M + "#EXTINF:4,\nmale.ts\n", "/male.ts": b"nic"}
EXPECT = {"/live.m3u8": True, "/master.m3u8": True, "/half.m3u8": True, "/novideo.m3u8": False, "/empty.m3u8": False, "/drm.m3u8": False, "/htmlseg.m3u8": False,
          "/page": False, "/stream.php?ch=Nova": True, "/stream.php?ch=Mrtva": False, "/raw": True, "/tiny.m3u8": False, "/nic.m3u8": False, "/redir": True}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/redir":
            self.send_response(302); self.send_header("Location", "/sub/v.m3u8"); self.end_headers()
            return
        b = PAGES.get(self.path)
        self.send_response(404 if b is None else 200)
        self.send_header("Content-Type", "text/html" if self.path in ("/page",) else "application/octet-stream")
        self.end_headers()
        try:
            self.wfile.write(b.encode() if isinstance(b, str) else b or b"")
        except OSError:
            pass


def serve():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % s.server_port


if __name__ == "__main__":
    from tvwatch.workers import HealthWorker
    base = serve()
    for p, e in EXPECT.items():
        r = HealthWorker.check(base + p, 3)
        print("ok" if r is e else "CHYBA", p, r)
        assert r is e
    print("Hotovo")
