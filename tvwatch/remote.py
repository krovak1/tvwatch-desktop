"""Vzdálené ovládání TV Watch z mobilní aplikace v téže Wi-Fi síti.

- HTTP API (port 47801), každý požadavek kromě /api/hello vyžaduje hlavičku X-Pin se shodným PINem.
- UDP vyhledávání (port 47800): mobil pošle broadcast "TVWATCH?", PC odpoví JSON s názvem a portem.
Komunikace je nešifrovaná (HTTP) a určená jen pro domácí síť, přístup chrání PIN.
"""
import json
import logging
import hmac
import mimetypes
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from PyQt6.QtCore import QObject, pyqtSignal

log = logging.getLogger("tvwatch")
HTTP_PORT = 47801
UDP_PORT = 47800


class Req:
    """Požadavek z vlákna serveru, který se vyřídí v hlavním (Qt) vlákně."""

    def __init__(self, op, data):
        self.op, self.data = op, data
        self.ev = threading.Event()
        self.res = {"ok": False, "error": "timeout"}


def local_ips():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.append(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    return ips


class RemoteServer(QObject):
    request = pyqtSignal(object)

    def __init__(self, get_pin, get_name, version, parent=None):
        super().__init__(parent)
        self.get_pin, self.get_name, self.version = get_pin, get_name, version
        self.httpd = None
        self.udp = None
        self.running = False
        self.control = True          # ovládání z mobilu (PIN); server pro nahrávání běží i bez něj
        self.dev = ""                # označení tohoto počítače ve společném stavu
        self.key = ""                # klíč ostatních zařízení uživatele, znají ho jen ze společného stavu
        self.on_sync = None          # (stav druhého zařízení) -> náš stav
        self.file_for = lambda vid: None

    # ------------------------------------------------------------ start / stop
    def start(self):
        if self.running:
            return True
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def _pin(self):
                """Připojení dalšího zařízení k serveru; po špatném PINu chvíli počkat, ať ho nejde rychle uhodnout."""
                p = self.headers.get("X-Pin", "")
                if p and hmac.compare_digest(p.encode(), outer.get_pin().encode()):
                    return True
                if p:
                    time.sleep(1.5)
                return False

            def _key(self, k):
                return bool(outer.key) and hmac.compare_digest(k.encode(), outer.key.encode())

            def _file(self, path):
                """Nahrávka po částech (Range), aby šlo při přehrávání přeskakovat."""
                if not path or not os.path.isfile(path):
                    return self._send(404, {"ok": False, "error": "not found"})
                size = os.path.getsize(path)
                a, b, code = 0, size - 1, 200
                rng = self.headers.get("Range", "")
                if rng.startswith("bytes=") and "," not in rng:
                    x, _, y = rng[6:].partition("-")
                    try:
                        a, b = (int(x), min(int(y), size - 1) if y else size - 1) if x else (max(0, size - int(y)), size - 1)
                    except ValueError:
                        a, b = 0, size - 1
                    if a > b or a >= size:
                        self.send_response(416); self.send_header("Content-Range", "bytes */%d" % size); self.end_headers()
                        return
                    code = 206
                self.send_response(code)
                ext = os.path.splitext(path)[1].lower()
                self.send_header("Content-Type", {".ts": "video/mp2t", ".mkv": "video/x-matroska"}.get(ext) or mimetypes.guess_type(path)[0] or "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(b - a + 1))
                if code == 206:
                    self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
                self.end_headers()
                if self.command == "HEAD":
                    return
                try:
                    with open(path, "rb") as f:
                        f.seek(a)
                        left = b - a + 1
                        while left > 0:
                            d = f.read(min(262144, left))
                            if not d:
                                break
                            self.wfile.write(d)
                            left -= len(d)
                except OSError:
                    pass                 # přehrávač spojení zavřel (přeskočení, konec)

            def _handle(self, body):
                u = urlparse(self.path)
                path = u.path.rstrip("/")
                if path == "/api/hello":
                    return self._send(200, {"app": "tvwatch", "name": outer.get_name(), "version": outer.version, "dev": outer.dev})
                if path == "/api/sync":
                    if not outer.on_sync or not (self._key(self.headers.get("X-Key", "")) or self._pin()):
                        return self._send(403, {"ok": False, "error": "bad key"})
                    try:
                        return self._send(200, outer.on_sync(json.loads(body.decode("utf-8"))))
                    except ValueError:
                        return self._send(400, {"ok": False, "error": "bad json"})
                if path.startswith("/rec/"):
                    if not self._key(parse_qs(u.query).get("k", [""])[0]):
                        return self._send(403, {"ok": False, "error": "bad key"})
                    return self._file(outer.file_for(path.split("/")[2]))
                if not outer.control or self.headers.get("X-Pin", "") != outer.get_pin():
                    return self._send(401, {"ok": False, "error": "bad pin"})
                op = path[len("/api/"):] if path.startswith("/api/") else ""
                if op not in ("state", "channels", "play", "cmd", "cast"):
                    return self._send(404, {"ok": False, "error": "unknown"})
                data = {k: v[0] for k, v in parse_qs(u.query).items()}
                if body:
                    try:
                        data.update(json.loads(body.decode("utf-8")))
                    except Exception:
                        return self._send(400, {"ok": False, "error": "bad json"})
                r = Req(op, data)
                outer.request.emit(r)
                r.ev.wait(8)
                self._send(200, r.res)

            def do_GET(self):
                self._handle(b"")

            do_HEAD = do_GET

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                if n > 20_000_000:
                    return self._send(413, {"ok": False, "error": "too big"})
                self._handle(self.rfile.read(n) if n else b"")

        try:
            self.httpd = ThreadingHTTPServer(("0.0.0.0", HTTP_PORT), H)
            self.httpd.daemon_threads = True
            threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        except Exception as e:
            log.warning("Vzdálené ovládání: server nelze spustit: %s", e)
            self.httpd = None
            return False
        self.running = True
        threading.Thread(target=self._udp_loop, daemon=True).start()
        return True

    def stop(self):
        self.running = False
        try:
            if self.httpd:
                self.httpd.shutdown()
                self.httpd.server_close()
        except Exception:
            pass
        self.httpd = None
        try:
            if self.udp:
                self.udp.close()
        except Exception:
            pass
        self.udp = None

    def _udp_loop(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", UDP_PORT))
            self.udp = s
        except Exception as e:
            log.warning("Vzdálené ovládání: UDP vyhledávání nelze spustit: %s", e)
            return
        while self.running:
            try:
                data, addr = s.recvfrom(256)
            except Exception:
                break
            if data.strip() == b"TVWATCH?":
                msg = json.dumps({"app": "tvwatch", "name": self.get_name(), "port": HTTP_PORT, "version": self.version, "server": bool(self.on_sync)})
                try:
                    s.sendto(msg.encode("utf-8"), addr)
                except Exception:
                    pass
