"""Ruuvi Cloud User API client (https://network.ruuvi.com). Read-only except the sign-in calls.

Plain urllib, one request at a time (callers serialise), 15 s timeout, two
retries on network errors and 5xx for GET requests (POST /register is not
retried: a repeat would mail a second code). Envelope:
  {"result":"success","data":{...}}  or  {"result":"error","error":..,"code":..,"sub_code":..}

Command line (for testing without the app):
  python3 client.py --token-file FILE dump > out.json
  python3 client.py register EMAIL ; python3 client.py verify EMAIL CODE
"""
import http.client
import json
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://network.ruuvi.com"
USER_AGENT = "harbour-ruuvi-sensors/0.2 (Sailfish OS)"
TIMEOUT = 15
RETRIES = 2
RETRY_WAIT = 5


class ApiError(Exception):
    """The server answered with an error envelope (or a non-JSON error)."""

    def __init__(self, http, code, message, sub_code=None):
        Exception.__init__(self, "%s %s: %s" % (http, code, message))
        self.http = http
        self.code = code
        self.sub_code = sub_code
        self.message = message

    @property
    def unauthorized(self):
        return self.http == 401 or self.code == "ER_UNAUTHORIZED"

    @property
    def throttled(self):
        return self.http == 429 or self.code == "ER_THROTTLED"


class NetworkError(Exception):
    """No usable answer: DNS, connection, TLS, timeout, or repeated 5xx."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The API never redirects; refusing keeps the bearer token from following one elsewhere."""

    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    def __init__(self, token=None, base=BASE, opener=None):
        self.token = token
        self.base = base.rstrip("/")
        self._open = opener or urllib.request.build_opener(_NoRedirect).open

    # ------------------------------------------------------------------ low level
    def request(self, method, path, params=None, body=None, auth=True, retry=True):
        url = self.base + path
        if params:
            q = {k: ("true" if v is True else "false" if v is False else v)
                 for k, v in params.items() if v is not None}
            url += "?" + urllib.parse.urlencode(q)
        data = None
        headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if auth and self.token:
            headers["Authorization"] = "Bearer " + self.token
        last = None
        for attempt in range(RETRIES + 1 if method == "GET" and retry else 1):
            if attempt:
                time.sleep(RETRY_WAIT)
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with self._open(req, timeout=TIMEOUT) as r:
                    return self._parse(r.status, r.read())
            except urllib.error.HTTPError as e:
                raw = e.read() if hasattr(e, "read") else b""
                if e.code >= 500:
                    last = NetworkError("HTTP %d" % e.code)
                    continue
                return self._parse(e.code, raw)
            except (urllib.error.URLError, socket.timeout, OSError, http.client.HTTPException) as e:
                last = NetworkError(str(getattr(e, "reason", e)) or type(e).__name__)
        raise last

    @staticmethod
    def _parse(status, raw):
        try:
            j = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            if status == 429:
                raise ApiError(429, "ER_THROTTLED", "Too many requests")
            raise ApiError(status, "ER_BAD_RESPONSE", "Response was not JSON")
        if not isinstance(j, dict):
            raise ApiError(status, "ER_BAD_RESPONSE", "Unexpected response")
        if status == 429:
            raise ApiError(429, j.get("code") or "ER_THROTTLED", j.get("error") or "Too many requests",
                           j.get("sub_code"))
        if j.get("result") == "success" and status < 400:
            return j.get("data")
        raise ApiError(status, j.get("code") or "ER_UNKNOWN", j.get("error") or "HTTP %d" % status,
                       j.get("sub_code"))

    # ------------------------------------------------------------------ sign-in
    def register(self, email):
        return self.request("POST", "/register", body={"email": email}, auth=False)

    def verify(self, email, code):
        d = self.request("GET", "/verify", {"token": code.strip(), "email": email}, auth=False,
                         retry=False)
        if not isinstance(d, dict) or not d.get("accessToken"):
            raise ApiError(200, "ER_BAD_RESPONSE", "No access token in the answer")
        self.token = d["accessToken"]
        return d

    # ------------------------------------------------------------------ reads
    def user(self):
        return self.request("GET", "/user")

    def sensors_dense(self):
        return self.request("GET", "/sensors-dense", {"measurements": True, "alerts": True,
                                                       "sharedToMe": True})

    def history(self, mac, since, until=None, limit=2000, mode="sparse"):
        # Newest first: when the server cuts the answer at `limit`, the oldest points go.
        return self.request("GET", "/get", {"sensor": mac, "since": int(since),
                                            "until": None if until is None else int(until),
                                            "limit": limit, "sort": "desc", "mode": mode})

    def subscription(self):
        return self.request("GET", "/subscription")


def _main(argv):
    import os
    tok = None
    if len(argv) > 2 and argv[1] == "--token-file":
        tok = open(os.path.expanduser(argv[2])).read().strip()
        try:
            tok = json.loads(tok).get("token", tok)
        except ValueError:
            pass
        argv = argv[:1] + argv[3:]
    c = Client(tok)
    cmd = argv[1] if len(argv) > 1 else "dump"
    try:
        if cmd == "register":
            out = c.register(argv[2])
        elif cmd == "verify":
            out = c.verify(argv[2], argv[3])
        elif cmd == "dump":
            out = {"user": c.user(), "sensorsDense": c.sensors_dense()}
        elif cmd == "history":
            out = c.history(argv[2], time.time() - 24 * 3600)
        else:
            print(__doc__)
            return 1
    except ApiError as e:
        print(json.dumps({"http": e.http, "code": e.code, "sub_code": e.sub_code, "error": e.message}))
        return 2
    except NetworkError as e:
        print("network error: %s" % e, file=sys.stderr)
        return 3
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
