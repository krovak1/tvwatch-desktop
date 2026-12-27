"""Náhradní Microsoft Graph a pCloud na jedné místní adrese."""
import http.server
import json
import re
import threading
import urllib.parse


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=0):
        super().__init__(("0.0.0.0" if port else "127.0.0.1", port), H)
        self.files, self.dirs, self.n, self.log, self.fail, self.parts = {"od": {}, "pc": {}}, {"od": set(), "pc": set()}, 0, [], None, {}
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.server_port}"

    def put(self, kind, path, data):
        self.n += 1
        self.files[kind][path] = (data, self.n)
        return self.n


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def out(self, o, code=200, headers=()):
        b = o if isinstance(o, bytes) else json.dumps(o).encode()
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def go(self):
        s, u = self.server, urllib.parse.urlsplit(self.path)
        p, q = urllib.parse.unquote(u.path), dict(urllib.parse.parse_qsl(u.query))
        data = self.body()
        s.log.append((self.command, p))
        if s.fail and s.fail(self.command, p):
            return self.out({"error": {"message": "zkouška"}}, 503, [("Retry-After", "0")])
        if p == "/auth/token":
            f = dict(urllib.parse.parse_qsl(data.decode()))
            if f.get("refresh_token") == "stary":
                return self.out({"error": "invalid_grant", "error_description": "vypršelo"}, 400)
            return self.out({"access_token": "A", "refresh_token": "R2", "expires_in": 3600})
        if p.startswith("/dl/"):
            kind, path = p[4:6], p[7:]
            return self.out(s.files[kind][path][0])
        if p.startswith("/up/"):                    # nahrávání po částech
            a, b, size = map(int, re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", self.headers["Content-Range"]).groups())
            buf = s.parts.setdefault(p[4:], bytearray())
            assert a == len(buf) and len(data) == b - a + 1, (a, len(buf))
            buf += data
            if len(buf) == size:
                s.put("od", p[4:], bytes(s.parts.pop(p[4:])))
            return self.out({}, 202)
        if p.startswith("/graph"):
            return self.graph(p[6:], data)
        return self.pcloud(p.strip("/"), {**q, **(dict(urllib.parse.parse_qsl(data.decode())) if self.headers.get("Content-Type", "").startswith("application/x-www") else {})}, data)

    do_GET = do_POST = do_PUT = do_DELETE = go

    def graph(self, p, data):
        s = self.server
        if self.headers.get("Authorization") != "Bearer A":
            return self.out({"error": {"message": "auth"}}, 401)
        if p == "/me/drive":
            return self.out({"owner": {"user": {"displayName": "Zkouška"}}})
        m = re.fullmatch(r"/me/drive/root(?::/(.*?):)?(/children|/content|/createUploadSession)?", p)
        path, act = m[1] or "", m[2]
        if act == "/children" and self.command == "POST":
            d = (path + "/" + json.loads(data)["name"]).strip("/")
            if d in s.dirs["od"]:
                return self.out({"error": {"message": "exists"}}, 409)
            s.dirs["od"].add(d)
            return self.out({"id": d}, 201)
        if act == "/children":
            if path not in s.dirs["od"]:
                return self.out({"error": {"message": "itemNotFound"}}, 404)
            return self.out({"value": [{"name": f.rsplit("/", 1)[1], "cTag": str(n), "file": {}} for f, (_b, n) in s.files["od"].items() if f.rsplit("/", 1)[0] == path]})
        if act == "/createUploadSession":
            assert path.rsplit("/", 1)[0] in s.dirs["od"], path
            return self.out({"uploadUrl": f"http://{self.headers['Host']}/up/" + urllib.parse.quote(path)})
        if self.command == "DELETE":
            return self.out(b"", 204) if s.files["od"].pop(path, None) else self.out({"error": {"message": "itemNotFound"}}, 404)
        if act == "/content":
            assert path.rsplit("/", 1)[0] in s.dirs["od"], path
            return self.out({"cTag": str(s.put("od", path, data))}, 201)
        if path in s.files["od"]:
            return self.out({"id": path, "@microsoft.graph.downloadUrl": f"http://{self.headers['Host']}/dl/od/" + urllib.parse.quote(path)})
        return self.out({"id": path}) if path in s.dirs["od"] else self.out({"error": {"message": "itemNotFound"}}, 404)

    def pcloud(self, method, q, data):
        s = self.server
        if q.get("access_token") != "T":
            return self.out({"result": 2094, "error": "Invalid 'access_token' provided."})
        if method == "userinfo":
            return self.out({"result": 0, "email": "zkouska@example.org"})
        path = q.get("path", "").strip("/")
        if method == "createfolderifnotexists":
            assert "/" not in path or path.rsplit("/", 1)[0] in s.dirs["pc"], path
            s.dirs["pc"].add(path)
            return self.out({"result": 0, "metadata": {"folderid": sorted(s.dirs["pc"]).index(path) + 1}})
        if method == "listfolder":
            if path not in s.dirs["pc"]:
                return self.out({"result": 2005, "error": "Directory does not exist."})
            return self.out({"result": 0, "metadata": {"contents": [{"name": f.rsplit("/", 1)[1], "isfolder": False, "hash": n} for f, (_b, n) in s.files["pc"].items() if f.rsplit("/", 1)[0] == path]}})
        if method == "getfilelink":
            if path not in s.files["pc"]:
                return self.out({"result": 2009, "error": "File not found."})
            return self.out({"result": 0, "hosts": [self.headers["Host"]], "path": "/dl/pc/" + urllib.parse.quote(path)})
        if method == "deletefile":
            return self.out({"result": 0} if s.files["pc"].pop(path, None) else {"result": 2009, "error": "File not found."})
        if method == "uploadfile":
            d = sorted(s.dirs["pc"])[int(q["folderid"]) - 1] if "folderid" in q else path
            b = data.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            return self.out({"result": 0, "metadata": [{"hash": s.put("pc", d + "/" + q["filename"], b)}]})
        return self.out({"result": 1000})
