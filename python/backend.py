"""PyOtherSide backend for Ruuvi Sensors.

One worker thread does all network I/O, one request at a time. QML calls the
public methods (they only queue work); results come back as events:
  ("state", name, code, arg)      name: pairing | loading | ok | offline | limited
  ("busy", bool)
  ("sensors", [card, ...], cached)
  ("history", mac, field, hours, {buckets, min, max, points, note, noteDetail})
  ("pairing", step, code, arg)    step: email | code | done | error
  ("user", email)
  ("settings", {applyOffsets, cardGraphs})
Codes are translated in QML (harbour-ruuvi-sensors.qml stateText/pairingText);
arg is "", a string, a [time, count] list, or {code, message} for API errors.
Refresh policy: latest values every 5 min while the
app runs (also in the background under the cover), 1 min retry when offline,
5 min pause when rate limited; card graphs at most every 30 min per sensor.
"""
import json
import os
import queue
import threading
import time
import traceback

try:
    import pyotherside
except ImportError:              # plain python3 (tests, command line)
    pyotherside = None

import cards
import client
from decode import dedupe, try_decode

APP = "harbour-ruuvi-sensors"
DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
                        APP, APP)
REFRESH_OK = 300
REFRESH_OFFLINE = 60
REFRESH_LIMITED = 300
SPARK_EVERY = 1800
HISTORY_LIMIT = 10000
DEFAULT_SETTINGS = {"applyOffsets": True, "cardGraphs": True}


def send(*args):
    if pyotherside is not None:
        pyotherside.send(*args)


def hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


class Store:
    """JSON files in the app's private data dir, all mode 0600 (token, account email, cache)."""

    def __init__(self, base=DATA_DIR):
        self.base = base

    def path(self, name):
        return os.path.join(self.base, name)

    def load(self, name, default):
        try:
            with open(self.path(name)) as f:
                obj = json.load(f)
        except (OSError, ValueError):
            return default
        return obj if type(obj) is type(default) else default

    def save(self, name, obj):
        os.makedirs(self.base, mode=0o700, exist_ok=True)
        tmp = self.path(name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.fchmod(fd, 0o600)            # also when a stale .tmp with other bits exists
        with os.fdopen(fd, "w") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, self.path(name))

    def remove(self, name):
        try:
            os.remove(self.path(name))
        except OSError:
            pass


def _email_of(record):
    """The account email from a /user, /verify or token.json record, or None if it is missing or not text."""
    email = record.get("email") if isinstance(record, dict) else None
    return email if isinstance(email, str) and email else None


class Backend:
    def __init__(self, store=None, api=None):
        self.store = store or Store()
        self.api = api or client.Client()
        self.jobs = queue.Queue()
        self.thread = None
        self.active = True
        self.state = None
        self.next_refresh = 0
        self.limited_until = 0
        self.email = None
        self.pending_email = None
        self.settings = dict(DEFAULT_SETTINGS)
        self.cache = {"dense": None, "ts": 0, "sparks": {}}
        self.points = {}                 # mac -> (fetched_at, hours, [(ts, decoded)])

    # ------------------------------------------------------------------ QML API
    def start(self):
        if self.thread is not None:
            return
        self.settings.update(self.store.load("settings.json", {}))
        tok = self.store.load("token.json", {})
        if tok.get("token"):
            self.api.token = tok["token"]
        self.email = _email_of(tok)
        self.cache.update(self.store.load("cache.json", {}))
        send("settings", self.settings)
        if self.email:
            send("user", self.email)
        if self.cache.get("dense"):
            try:
                self._publish(cached=True)
            except Exception:           # unusable cache must not stop the app from starting
                traceback.print_exc()
                self.cache = {"dense": None, "ts": 0, "sparks": {}}
                self.store.remove("cache.json")
        if self.api.token:
            self._set_state("loading", "updating")
        else:
            self._set_state("pairing", "not_signed_in")
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.jobs.put(("tick",))         # first refresh now, not after the 15 s idle timeout

    def set_active(self, active):
        """Foreground changes only speed up the next poll; background polling continues."""
        self.active = bool(active)
        if self.active:
            self.jobs.put(("tick",))

    def refresh(self):
        self.jobs.put(("refresh", True))

    def register(self, email):
        self.jobs.put(("register", email.strip()))

    def verify(self, code):
        self.jobs.put(("verify", code.strip()))

    def use_token(self, token):
        self.jobs.put(("token", token.strip()))

    def history(self, mac, field, hours):
        self.jobs.put(("history", mac, field, int(hours)))

    def set_setting(self, key, value):
        if key in DEFAULT_SETTINGS:
            self.settings[key] = value
            self.store.save("settings.json", self.settings)
            send("settings", self.settings)
            if self.cache.get("dense"):
                self._publish(cached=self.state != "ok")
            if key == "applyOffsets" and self.api.token:
                self.jobs.put(("refresh", True))    # card graphs were computed with the old setting

    def sign_out(self):
        self.jobs.put(("signout",))

    # ------------------------------------------------------------------ worker
    def _run(self):
        while True:
            try:
                job = self.jobs.get(timeout=15)
            except queue.Empty:
                job = ("tick",)
            try:
                getattr(self, "_job_" + job[0])(*job[1:])
            except Exception as e:      # keep the worker alive whatever happens
                traceback.print_exc()
                self._internal_error(job, e)

    def _internal_error(self, job, e):
        if job[0] in ("register", "verify", "token"):
            send("pairing", "error", "internal_error", str(e))
        elif job[0] == "history":
            send("history", job[1], job[2], job[3], {"buckets": [], "min": "—", "max": "—", "points": 0,
                                                     "note": "api_error", "noteDetail": str(e)})
        elif job[0] in ("refresh", "tick"):
            self.next_refresh = time.time() + REFRESH_OFFLINE
            self._set_state("offline", "api_error", {"code": "internal_error", "message": str(e)})

    def _job_tick(self):
        now = time.time()
        if (self.api.token and self.state != "pairing"
                and now >= self.next_refresh and now >= self.limited_until):
            self._job_refresh(False)

    def _job_refresh(self, force):
        if not self.api.token:
            self._set_state("pairing", "not_signed_in")
            return
        if time.time() < self.limited_until:
            return
        send("busy", True)
        try:
            dense = self.api.sensors_dense()
            if not self.email:
                try:
                    self.email = _email_of(self.api.user())
                    if self.email:
                        self._save_token()
                        send("user", self.email)
                except (client.ApiError, client.NetworkError):
                    pass                # the email is optional; keep the fresh sensors
            self.cache["dense"] = dense
            self.cache["ts"] = int(time.time())
            self.store.save("cache.json", self.cache)
            self.next_refresh = time.time() + REFRESH_OK
            self._publish(cached=False)
            self._ok_state()
            if self.settings.get("cardGraphs"):
                self._refresh_sparks(force)
        except client.ApiError as e:
            self._api_error(e)
            if self.cache.get("dense"):
                self._publish(cached=True)
        except client.NetworkError:
            self.next_refresh = time.time() + REFRESH_OFFLINE
            ts = self.cache.get("ts")
            self._set_state("offline", "offline_from" if ts else "offline_no_data", hm(ts) if ts else "")
            if self.cache.get("dense"):
                self._publish(cached=True)
        finally:
            send("busy", False)

    def _refresh_sparks(self, force):
        sparks = self.cache.setdefault("sparks", {})
        changed = False
        for s in self._sensors():
            mac = s.get("sensor")
            if not mac or cards.history_days(s) == 0:
                continue
            old = sparks.get(mac)
            if old and not force and time.time() - old.get("fetched", 0) < SPARK_EVERY:
                continue
            try:
                pts = self._fetch_points(mac, 24)
            except client.NetworkError:
                break
            except client.ApiError as e:
                if e.throttled or e.unauthorized:
                    self._api_error(e)
                    break
                continue
            sp = cards.buckets(pts, "temperature", 24, 1, sensor=s,
                               apply_offsets=self.settings["applyOffsets"])
            sp["fetched"] = int(time.time())
            sparks[mac] = sp
            changed = True
            self._publish(cached=False)
        if changed:
            self.store.save("cache.json", self.cache)

    def _fetch_points(self, mac, hours):
        now = time.time()
        have = self.points.get(mac)
        if have and have[1] >= hours and now - have[0] < 600:
            return have[2]
        d = self.api.history(mac, now - hours * 3600, limit=HISTORY_LIMIT)
        pts = []
        measurements = d.get("measurements") if isinstance(d, dict) else None
        for m in measurements if isinstance(measurements, list) else []:
            if not isinstance(m, dict):
                continue
            dec = try_decode(m.get("data") or "")
            ts = cards.number(m.get("timestamp"))
            if dec is not None and ts is not None:
                pts.append((int(ts), dec))
        pts = dedupe(pts)
        self.points[mac] = (now, hours, pts)
        return pts

    def _job_history(self, mac, field, hours):
        s = next((x for x in self._sensors() if x.get("sensor") == mac), {})
        if cards.history_days(s) == 0:
            send("history", mac, field, hours, {"buckets": [], "min": "—", "max": "—", "points": 0,
                                                "note": "no_history_plan", "noteDetail": ""})
            return
        send("busy", True)
        try:
            pts = self._fetch_points(mac, hours)
            bh = 1 if hours <= 24 else 6
            r = cards.buckets(pts, field, hours, bh, sensor=s,
                              apply_offsets=self.settings["applyOffsets"])
            r["note"] = "" if r["points"] >= 2 else "not_enough_history"
            r["noteDetail"] = ""
            send("history", mac, field, hours, r)
        except client.ApiError as e:
            self._api_error(e)
            send("history", mac, field, hours, {"buckets": [], "min": "—", "max": "—", "points": 0,
                                                "note": "api_error", "noteDetail": e.message})
        except client.NetworkError:
            send("history", mac, field, hours, {"buckets": [], "min": "—", "max": "—", "points": 0,
                                                "note": "offline", "noteDetail": ""})
        finally:
            send("busy", False)

    # ------------------------------------------------------------------ sign-in
    def _job_register(self, email):
        if "@" not in email:
            send("pairing", "error", "enter_email", "")
            return
        try:
            self.api.register(email)
            self.pending_email = email
            send("pairing", "code", "code_sent", "")
        except client.ApiError as e:
            send("pairing", "error", self._sign_in_code(e), self._api_detail(e))
        except client.NetworkError:
            send("pairing", "error", "no_connection", "")

    def _job_verify(self, code):
        if not self.pending_email:
            send("pairing", "error", "send_code_first", "")
            return
        try:
            d = self.api.verify(self.pending_email, code)
            self.email = _email_of(d) or self.pending_email
            self._signed_in()
        except client.ApiError as e:
            send("pairing", "error", self._sign_in_code(e), self._api_detail(e))
        except client.NetworkError:
            send("pairing", "error", "no_connection", "")

    def _job_token(self, token):
        if not token:
            send("pairing", "error", "paste_token_first", "")
            return
        old = self.api.token
        self.api.token = token
        try:
            self.email = _email_of(self.api.user())
            self._signed_in()
        except client.ApiError as e:
            self.api.token = old
            send("pairing", "error", "token_not_accepted", e.message)
        except client.NetworkError:
            self.api.token = old
            send("pairing", "error", "no_connection", "")
        except Exception:
            self.api.token = old
            raise

    def _signed_in(self):
        self._save_token()
        self.pending_email = None
        if self.email:
            send("user", self.email)
        send("pairing", "done", "done", "")
        self._set_state("loading", "updating")
        self._job_refresh(True)

    def _job_signout(self):
        self.api.token = None
        self.email = None
        self.store.remove("token.json")
        self.store.remove("cache.json")
        self.cache = {"dense": None, "ts": 0, "sparks": {}}
        self.points = {}
        send("sensors", [], False)
        send("user", "")
        self._set_state("pairing", "signed_out")

    @staticmethod
    def _api_detail(e):
        return {"code": e.code, "message": e.message}

    @staticmethod
    def _sign_in_code(e):
        sub = e.sub_code or ""
        if sub == "ER_SUB_INVALID_CODE":
            return "wrong_code"
        if sub in ("ER_SUB_CODE_USED", "ER_SUB_CODE_EXPIRED"):
            return "code_used"
        if sub == "ER_SUB_TOO_MANY_ATTEMPTS" or e.throttled:
            return "too_many_attempts"
        return "api_error"

    # ------------------------------------------------------------------ helpers
    def _save_token(self):
        self.store.save("token.json", {"token": self.api.token, "email": self.email})

    def _api_error(self, e):
        if e.unauthorized:
            self.api.token = None
            self.store.remove("token.json")
            self._set_state("pairing", "sign_in_expired")
        elif e.throttled:
            self.limited_until = time.time() + REFRESH_LIMITED
            self.next_refresh = self.limited_until
            self._set_state("limited", "rate_limited", hm(self.limited_until))
        else:
            self.next_refresh = time.time() + REFRESH_OFFLINE
            self._set_state("offline", "api_error", self._api_detail(e))

    def _ok_state(self):
        self._set_state("ok", "updated", [hm(self.cache["ts"]), len(self._sensors())])

    def _sensors(self):
        d = self.cache.get("dense")
        sensors = d.get("sensors") if isinstance(d, dict) else None
        return [x for x in sensors if isinstance(x, dict)] if isinstance(sensors, list) else []

    def _publish(self, cached):
        sparks = self.cache.get("sparks") or {}
        graphs = self.settings.get("cardGraphs")
        out = []
        for s in self._sensors():
            sp = sparks.get(s.get("sensor")) if graphs else None
            c = cards.make_card(s, self.email, self.settings["applyOffsets"], sp)
            if not graphs:
                c["sparkNote"] = ""
            out.append(c)
        send("sensors", cards.sort_cards(out), bool(cached))

    def _set_state(self, name, code, arg=""):
        self.state = name
        send("state", name, code, arg)


class DemoApi:
    """RUUVI_SENSORS_DEMO=1 or an empty DEMO file in the data dir (sailjail drops env): fixture data from the format docs, no network. For screenshots and UI tests."""

    def __init__(self):
        self.token = "demo"

    def _m(self, data, age):
        return [{"gwmac": "C8:25:2D:8E:9C:2C", "rssi": -61, "timestamp": int(time.time()) - age,
                 "data": data}]

    def sensors_dense(self):
        sub = {"maxHistoryDays": 10}
        base = {"offsetTemperature": 0, "offsetHumidity": 0, "offsetPressure": 0,
                "owner": "demo@example.com", "subscription": sub, "alerts": []}
        tag = "0512FC5394C37C0004FFFC040CAC364200CDCBB8334C884F"
        air = "E1170C5668C79E0065007004BD11CA00C90A0213E0ACFFFFFFDECDEE00FFFFFFFFFFCBB8334C884E"
        out = [dict(base, sensor="CB:B8:33:4C:88:4F", name="Living room", measurements=self._m(tag, 120)),
               dict(base, sensor="CB:B8:33:4C:88:4E", name="Bedroom air", measurements=self._m(air, 30)),
               dict(base, sensor="F4:C6:46:2C:3E:B4", name="Sauna", owner="friend@example.com",
                    measurements=self._m("0201061BFF99040515EF481EC6630038001003F08376502051F4C6462C3EB4",
                                         5400),
                    alerts=[{"type": "temperature", "min": 0, "max": 25, "enabled": True,
                             "triggered": True, "triggeredAt": "2026-12-03T05:00:00.000Z"}]),
               dict(base, sensor="D1:00:00:00:00:01", name="Garage (free plan)",
                    subscription={"maxHistoryDays": 0}, measurements=self._m(tag, 600))]
        return {"sensors": out}

    def user(self):
        return {"email": "demo@example.com"}

    def register(self, email):
        return {}

    def verify(self, email, code):
        self.token = "demo"
        return {"email": "demo@example.com", "accessToken": "demo"}

    def history(self, mac, since, until=None, limit=0, mode="sparse"):
        import math
        now = int(time.time())
        pts = []
        for i in range(0, 24 * 7 * 6):
            ts = now - i * 600
            if ts < since:
                break
            t = int((21 + 2 * math.sin(ts / 9000.0)) / 0.005)
            co2 = 600 + int(300 * (1 + math.sin(ts / 20000.0)))
            if mac.endswith("4E"):
                hexs = "E1%04X5668C79E0065007004BD11CA%04X0A0213E0ACFFFFFF%06X00FFFFFFFFFFCBB8334C884E" % (
                    t & 0xFFFF, co2, i)
            else:
                hexs = "05%04X5394C37C0004FFFC040CAC3642%04XCBB8334C884F" % (t & 0xFFFF, i)
            pts.append({"timestamp": ts, "data": hexs})
        return {"measurements": pts}


backend = Backend(api=DemoApi(), store=Store(os.path.join(DATA_DIR, "demo"))) \
    if os.environ.get("RUUVI_SENSORS_DEMO") or os.path.exists(os.path.join(DATA_DIR, "DEMO")) else Backend()
