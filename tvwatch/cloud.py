"""OneDrive (Microsoft Graph) a pCloud: přihlášení v prohlížeči a soubory ve složce Databáze/tvwatch. Bez Qt.

Obě registrace patří Marku Chromému (stejné jako v AudioForge, NewsForge a Kinosálu). Jsou veřejné a tajný klíč se nepoužívá.
Přihlášení je v souboru čitelném jen pro uživatele, ne v systémové klíčence: zamčená KWallet by po startu zdržovala nebo shodila okno.
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import CFG_DIR, VERSION

APP = "TV Watch"
UA = "TVWatch/" + VERSION
CLOUD_DIR = "Databáze/tvwatch"
VIDEO_DIR = "nahravky"          # nahrávky poslané k přehrání mimo domov

OD_CLIENT = "e42f2a6e-a6ac-4eb8-8a51-2e8083291ecc"
OD_AUTH = os.environ.get("TVWATCH_OD_AUTH", "https://login.microsoftonline.com/common/oauth2/v2.0")
OD_SCOPE = "Files.ReadWrite offline_access"
GRAPH = os.environ.get("TVWATCH_GRAPH", "https://graph.microsoft.com/v1.0")
PC_CLIENT = "FP1Y84oXQ18"
PC_PORT = 53682                 # návratová adresa je u registrace napevno
PC_HOSTS = ("api.pcloud.com", "eapi.pcloud.com")
PC_SCHEME = os.environ.get("TVWATCH_PC_SCHEME", "https")
JS = {"Content-Type": "application/json"}
AUTH, GONE = 401, 404


def write_json(path, d, private=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, threading.get_ident())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, path)


def setup_tls():
    """Čerstvé Windows nemají některé kořenové certifikáty (OneDrive pak hlásí chybu), proto se přidají i přibalené."""
    try:
        import ssl

        import certifi
        ca, make = certifi.where(), ssl.create_default_context

        def context(*a, **kw):
            c = make(*a, **kw)
            c.load_verify_locations(ca)
            return c
        context()
        ssl._create_default_https_context = context
    except Exception:       # certifi není nainstalované, stačí systémové
        pass


class CloudError(Exception):
    def __init__(self, msg, code=0):
        super().__init__(msg)
        self.code, self.retry = code, None


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def request(url, data=None, headers=None, method=None, timeout=40):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(20_000_000)
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read(20000))
            x = j.get("error")
            m = j.get("error_description") or (x.get("message") if isinstance(x, dict) else x) or ""
        except (ValueError, AttributeError):
            m = ""
        err = CloudError(str(m).splitlines()[0] if m else f"Cloud odpověděl chybou {e.code}.", e.code)
        err.retry = e.headers.get("Retry-After")
        raise err from None
    except OSError as e:
        raise CloudError("Nejde se připojit k internetu nebo ke cloudu.") from e


PAGE = """<!doctype html><html lang=cs><meta charset=utf-8><title>%s</title>
<body style="font:18px sans-serif;background:#0d1014;color:#e8ebf0;display:grid;place-items:center;height:90vh;text-align:center">
<div><h2 id=m>Dokončuji přihlášení…</h2>Pak se můžete vrátit do %s.</div>
<script>var q=location.hash.slice(1)||location.search.slice(1);history.replaceState(null,'','/');
fetch('/cb',{method:'POST',body:q}).then(function(r){document.getElementById('m').textContent=r.ok?'Hotovo, cloud je připojený.':'Přihlášení se nepovedlo.'})
.catch(function(){document.getElementById('m').textContent='Přihlášení se nepodařilo předat aplikaci.'})</script>""" % (APP, APP)


def browser_login(make_url, port, open_url, cancel, timeout=900):
    """Otevře přihlašovací stránku a počká na odpověď na místní adrese."""
    got, done, state = {}, threading.Event(), _b64(secrets.token_bytes(16))

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body, ctype):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if urllib.parse.urlsplit(self.path).path != "/":
                return self.send_error(404)
            return self._send(PAGE.encode(), "text/html; charset=utf-8")

        def do_POST(self):
            q = self.rfile.read(min(20000, int(self.headers.get("Content-Length") or 0))).decode()
            f = {k: v[0] for k, v in urllib.parse.parse_qs(q).items()}
            if not secrets.compare_digest(f.get("state", "").encode(), state.encode()):
                return self.send_error(400)
            got.update(f)
            self._send(b"ok", "text/plain")
            return done.set()

    try:
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    except OSError as e:
        raise CloudError(f"Port {port} pro přihlášení je obsazený. Neběží právě přihlášení v jiné aplikaci?") from e
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        open_url(make_url(srv.server_port, state))
        end = time.monotonic() + timeout
        while not done.wait(.3):
            if cancel.is_set():
                raise CloudError("")
            if time.monotonic() > end:
                raise CloudError("Přihlášení nebylo dokončeno včas.")
        time.sleep(.3)          # ať prohlížeč stihne dostat odpověď
    finally:
        srv.shutdown()
        srv.server_close()
    if "error" in got:
        raise CloudError(got.get("error_description") or "Přístup nebyl povolen.")
    return got, srv.server_port


class Body:
    """Tělo požadavku čtené po blocích, ať se celá nahrávka nedrží v paměti. Zastavení ohlásí chybou."""

    def __init__(self, head, path, tail, size, progress, start=0, length=None):
        self.head, self.tail, self.size, self.progress = head, tail, size, progress
        self.f = open(path, "rb")
        self.f.seek(start)
        self.left = size - start if length is None else length
        self.sent = start

    def read(self, n=65536):
        if self.head:
            b, self.head = self.head[:n], self.head[n:]
            return b
        if self.left > 0:
            b = self.f.read(min(n, self.left))
            if b:
                self.left -= len(b)
                self.sent += len(b)
                if self.progress:
                    self.progress(self.sent, self.size)
                return b
        b, self.tail = self.tail[:n], self.tail[n:]
        return b

    def close(self):
        self.f.close()


class Stopped(Exception):
    pass


class Service:
    def __init__(self):
        self.file = os.path.join(CFG_DIR, f"ucet-{self.id}.json")
        self.lock = threading.RLock()
        try:
            with open(self.file, encoding="utf-8") as f:
                self.acc = json.load(f)
        except (OSError, ValueError):
            self.acc = {}

    def _save(self, acc):
        self.acc = acc
        write_json(self.file, acc, private=True)

    @property
    def user(self):
        return self.acc.get("user", "")

    def logged(self):
        return bool(self.acc)

    def logout(self):
        self.acc = {}
        if os.path.exists(self.file):
            os.remove(self.file)


class OneDrive(Service):
    id, title = "od", "OneDrive"

    def __init__(self):
        super().__init__()
        self._acc = (None, 0)

    def login(self, open_url, cancel):
        ver = _b64(secrets.token_bytes(48))

        def url(port, state):
            return OD_AUTH + "/authorize?" + urllib.parse.urlencode({
                "client_id": OD_CLIENT, "response_type": "code", "redirect_uri": f"http://localhost:{port}", "response_mode": "query",
                "scope": OD_SCOPE, "state": state, "code_challenge": _b64(hashlib.sha256(ver.encode()).digest()),
                "code_challenge_method": "S256", "prompt": "select_account"})
        q, port = browser_login(url, 0, open_url, cancel)
        t = self._token({"grant_type": "authorization_code", "code": q.get("code", ""), "redirect_uri": f"http://localhost:{port}", "code_verifier": ver})
        self._save({"refresh": t["refresh_token"], "user": ""})
        try:
            u = (self.api("/me/drive?$select=owner").get("owner") or {}).get("user") or {}
            self._save({**self.acc, "user": u.get("email") or u.get("displayName") or ""})
        except CloudError:
            pass                # jméno je jen pro přehled

    def _token(self, d):
        t = json.loads(request(OD_AUTH + "/token", urllib.parse.urlencode({"client_id": OD_CLIENT, "scope": OD_SCOPE, **d}).encode()))
        self._acc = (t["access_token"], time.time() + int(t.get("expires_in", 3600)) - 120)
        return t

    def token(self):
        with self.lock:
            if not self.acc:
                raise CloudError("OneDrive není připojený.", AUTH)
            if time.time() > self._acc[1]:
                try:
                    t = self._token({"grant_type": "refresh_token", "refresh_token": self.acc["refresh"]})
                except CloudError as e:
                    if e.code == 400:
                        raise CloudError("Přihlášení k OneDrivu vypršelo, připojte ho znovu.", AUTH) from e
                    raise
                if t.get("refresh_token"):
                    self._save({**self.acc, "refresh": t["refresh_token"]})
            return self._acc[0]

    def api(self, url, data=None, method=None, headers=None):
        u = url if url.startswith(GRAPH + "/") else GRAPH + url
        for n in range(4):
            try:
                return json.loads(request(u, data, {"Authorization": "Bearer " + self.token(), **(headers or {})}, method) or b"{}")
            except CloudError as e:
                if e.code == 401 and n == 0 and self.acc:
                    self._acc = (None, 0)
                elif e.code in (429, 503, 504) and n < 3:
                    time.sleep(min(30, int(e.retry) if str(e.retry).isdigit() else 2 ** n))
                else:
                    raise
        raise CloudError("OneDrive neodpovídá.")

    @staticmethod
    def _p(path):
        return "/me/drive/root:/" + urllib.parse.quote(path) + ":"

    def list(self):
        """{jméno: označení verze}; složka, která ještě není, je prázdná."""
        out, url = {}, self._p(CLOUD_DIR) + "/children?$top=200&$select=name,cTag,file"
        try:
            while url:
                d = self.api(url)
                out.update({i["name"]: i.get("cTag") or "" for i in d.get("value", []) if "file" in i})
                url = d.get("@odata.nextLink")
        except CloudError as e:
            if e.code != GONE:
                raise
        return out

    def read(self, name):
        u = self.api(self._p(f"{CLOUD_DIR}/{name}")).get("@microsoft.graph.downloadUrl")
        if not u:
            raise CloudError("Soubor se nepodařilo stáhnout.")
        return request(u)

    PART = 10 * 1024 * 1024         # násobek 320 KiB, jak to Graph vyžaduje

    def link(self, name):
        u = self.api(self._p(f"{CLOUD_DIR}/{name}")).get("@microsoft.graph.downloadUrl")
        if not u:
            raise CloudError("Soubor v cloudu není.", GONE)
        return u

    def delete(self, name):
        try:
            self.api(self._p(f"{CLOUD_DIR}/{name}"), method="DELETE")
        except CloudError as e:
            if e.code != GONE:
                raise

    def upload(self, name, local, progress=None):
        self._dirs(f"{CLOUD_DIR}/{name}".rpartition("/")[0])
        d = self.api(self._p(f"{CLOUD_DIR}/{name}") + "/createUploadSession",
                     json.dumps({"item": {"@microsoft.graph.conflictBehavior": "replace"}}).encode(), "POST", JS)
        size, at = os.path.getsize(local), 0
        while at < size:
            n = min(self.PART, size - at)
            for k in range(6):
                body = Body(b"", local, b"", size, progress, at, n)
                req = urllib.request.Request(d["uploadUrl"], data=body, method="PUT", headers={
                    "User-Agent": UA, "Content-Length": str(n), "Content-Range": f"bytes {at}-{at + n - 1}/{size}"})
                try:
                    urllib.request.urlopen(req, timeout=300).close()
                    break
                except OSError as e:
                    code = getattr(e, "code", 0)
                    if code == 416 and k:       # část už tam je z předchozího pokusu
                        break
                    if k == 5 or 400 <= code < 500 and code not in (408, 429):
                        raise CloudError(f"Nahrávání na OneDrive selhalo ({e})") from e
                    time.sleep(min(30, 2 ** k))
                finally:
                    body.close()
            at += n

    def _dirs(self, path):
        cur = ""
        for part in path.split("/"):
            top = self._p(cur) if cur else "/me/drive/root"
            cur = f"{cur}/{part}".strip("/")
            try:
                self.api(self._p(cur) + "?$select=id")
            except CloudError as e:
                if e.code != GONE:
                    raise
                try:
                    self.api(top + "/children", json.dumps({"name": part, "folder": {}, "@microsoft.graph.conflictBehavior": "fail"}).encode(), "POST", JS)
                except CloudError as x:
                    if x.code != 409:           # 409: mezitím ji založilo jiné zařízení
                        raise

    def write(self, name, data):
        self._dirs(CLOUD_DIR)
        return self.api(self._p(f"{CLOUD_DIR}/{name}") + "/content", data, "PUT", JS).get("cTag") or ""


class PCloud(Service):
    id, title = "pc", "pCloud"

    def login(self, open_url, cancel):
        q, _ = browser_login(lambda _p, state: "https://my.pcloud.com/oauth2/authorize?" + urllib.parse.urlencode(
            {"client_id": PC_CLIENT, "response_type": "token", "redirect_uri": f"http://localhost:{PC_PORT}/", "state": state}), PC_PORT, open_url, cancel)
        # účet je buď v Evropě, nebo v USA; token se nesmí poslat nikam jinam
        host = q.get("hostname") or PC_HOSTS[q.get("locationid") == "2"]
        if host not in PC_HOSTS or not q.get("access_token"):
            raise CloudError("pCloud nevrátil platné přihlášení.")
        self._save({"token": q["access_token"], "host": host, "user": ""})
        try:
            self._save({**self.acc, "user": self.api("userinfo").get("email", "")})
        except CloudError:
            self.logout()
            raise

    def _check(self, d):
        r = d.get("result", -1)
        if r in (1000, 2000, 2094, 2095):
            raise CloudError("Přihlášení k pCloudu vypršelo, připojte ho znovu.", AUTH)
        if r == 2008:
            raise CloudError("V pCloudu není místo.")
        if r:
            raise CloudError(d.get("error") or f"pCloud: chyba {r}", GONE if r in (2002, 2005, 2009, 2010, 2055) else r)
        return d

    def api(self, method, **kw):
        if not self.acc:
            raise CloudError("pCloud není připojený.", AUTH)
        body = urllib.parse.urlencode({"access_token": self.acc["token"], **kw}).encode()
        for n in range(4):
            d = json.loads(request(f"{PC_SCHEME}://{self.acc['host']}/{method}", body))
            if d.get("result") in (4000, 5000, 5001) and n < 3:
                time.sleep(2 ** n)
                continue
            return self._check(d)
        raise CloudError("pCloud neodpovídá.")

    def list(self):
        try:
            c = self.api("listfolder", path="/" + CLOUD_DIR)["metadata"].get("contents", [])
        except CloudError as e:
            if e.code == GONE:
                return {}
            raise
        return {i["name"]: str(i.get("hash") or i.get("modified")) for i in c if not i.get("isfolder")}

    def read(self, name):
        d = self.api("getfilelink", path=f"/{CLOUD_DIR}/{name}")
        return request(f"{PC_SCHEME}://{d['hosts'][0]}{d['path']}")

    def link(self, name):
        d = self.api("getfilelink", path=f"/{CLOUD_DIR}/{name}")
        return f"{PC_SCHEME}://{d['hosts'][0]}{d['path']}"

    def delete(self, name):
        try:
            self.api("deletefile", path=f"/{CLOUD_DIR}/{name}")
        except CloudError as e:
            if e.code != GONE:
                raise

    def _dirs(self, path):
        fid, cur = 0, ""
        for part in path.split("/"):
            cur += "/" + part
            fid = self.api("createfolderifnotexists", path=cur)["metadata"]["folderid"]
        return fid

    def upload(self, name, local, progress=None):
        folder, _, fn = f"{CLOUD_DIR}/{name}".rpartition("/")
        fid, size, bd = self._dirs(folder), os.path.getsize(local), "----tvwatch" + secrets.token_hex(12)
        head = (f"--{bd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{fn}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode()
        tail = f"\r\n--{bd}--\r\n".encode()
        q = urllib.parse.urlencode({"folderid": fid, "filename": fn, "nopartial": 1, "access_token": self.acc["token"]})
        last = None
        for k in range(4):
            body = Body(head, local, tail, size, progress)
            req = urllib.request.Request(f"{PC_SCHEME}://{self.acc['host']}/uploadfile?{q}", body, {
                "Content-Type": f"multipart/form-data; boundary={bd}", "Content-Length": str(len(head) + size + len(tail)), "User-Agent": UA}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    d = json.load(r)
            except (OSError, ValueError) as e:
                last = e
                time.sleep(2 ** k)
                continue
            finally:
                body.close()
            if d.get("result") in (4000, 5000, 5001):
                time.sleep(2 ** k)
                continue
            self._check(d)
            return
        raise CloudError(f"Nahrávání do pCloudu se nepodařilo ({last})")

    def write(self, name, data):
        fid = self._dirs(CLOUD_DIR)
        bd = "----tvwatch" + secrets.token_hex(12)
        body = (f"--{bd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{bd}--\r\n".encode()
        # parametry v adrese: pCloud je potřebuje znát dřív, než začne číst obsah
        q = urllib.parse.urlencode({"folderid": fid, "filename": name, "nopartial": 1, "access_token": self.acc["token"]})
        d = self._check(json.loads(request(f"{PC_SCHEME}://{self.acc['host']}/uploadfile?{q}", body, {"Content-Type": f"multipart/form-data; boundary={bd}"}, "POST")))
        m = (d.get("metadata") or [{}])[0]
        return str(m.get("hash") or m.get("modified") or "")
