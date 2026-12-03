"""Backend state machine with a fake API and a temp store (no threads, no network)."""
import os
import shutil
import stat
import tempfile
import time
import unittest

import backend
import client

TAG = "0512FC5394C37C0004FFFC040CAC364200CDCBB8334C884F"
TAG2 = "0512FC5394C37C0004FFFC040CAC364200CECBB8334C884F"     # next sequence number


def dense():
    return {"sensors": [{
        "sensor": "CB:B8:33:4C:88:4F", "name": "Sauna", "owner": "me@example.com",
        "offsetTemperature": 0, "offsetHumidity": 0, "offsetPressure": 0,
        "measurements": [{"gwmac": "X", "rssi": -50, "timestamp": int(time.time()), "data": TAG}],
        "subscription": {"maxHistoryDays": 10}, "alerts": []}]}


class FakeApi:
    def __init__(self):
        self.token = None
        self.fail = None
        self.calls = []

    def _maybe_fail(self):
        if self.fail:
            raise self.fail

    def sensors_dense(self):
        self.calls.append("dense")
        self._maybe_fail()
        return dense()

    def user(self):
        self.calls.append("user")
        self._maybe_fail()
        return {"email": "me@example.com"}

    def history(self, mac, since, until=None, limit=0, mode="sparse"):
        self.calls.append("history")
        self._maybe_fail()
        now = int(time.time())
        return {"measurements": [{"timestamp": now - 600, "data": TAG},
                                 {"timestamp": now - 7200, "data": TAG2}]}

    def register(self, email):
        self.calls.append("register")
        self._maybe_fail()

    def verify(self, email, code):
        self.calls.append("verify")
        self._maybe_fail()
        self.token = "NEW"
        return {"email": email, "accessToken": "NEW"}


class BackendTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.events = []
        backend.send = lambda *a: self.events.append(a)
        self.api = FakeApi()
        self.b = backend.Backend(backend.Store(self.dir), self.api)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def ev(self, name):
        return [e for e in self.events if e[0] == name]

    def test_pairing_flow(self):
        self.b.settings.update(backend.DEFAULT_SETTINGS)
        self.b._job_verify("ABCD")
        self.assertEqual(self.ev("pairing")[-1][1], "error")       # no email yet
        self.b._job_register("me@example.com")
        self.assertEqual(self.ev("pairing")[-1][1], "code")
        self.b._job_verify("ABCD")
        self.assertEqual(self.ev("pairing")[-1][1], "done")
        self.assertEqual(self.ev("state")[-1][1], "ok")
        p = os.path.join(self.dir, "token.json")
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
        cards = self.ev("sensors")[-1][1]
        self.assertEqual(cards[0]["name"], "Sauna")
        self.assertIsNotNone(cards[0]["spark"])                   # sparkline fetched
        self.assertEqual(cards[0]["sparkNote"], "")

    def test_wrong_code_text(self):
        self.b._job_register("me@example.com")
        self.api.fail = client.ApiError(403, "ER_TOKEN_EXPIRED", "x", "ER_SUB_INVALID_CODE")
        self.b._job_verify("ZZZZ")
        self.assertIn("wrong", self.ev("pairing")[-1][2])

    def test_offline_then_cached_start(self):
        self.api.token = "T"
        self.b._job_refresh(True)
        self.api.fail = client.NetworkError("down")
        self.b._job_refresh(True)
        self.assertEqual(self.ev("state")[-1][1], "offline")
        self.assertTrue(self.ev("sensors")[-1][2])               # cached flag
        # a new process starts from the cache, before any network call
        events = []
        backend.send = lambda *a: events.append(a)
        api2 = FakeApi()
        b2 = backend.Backend(backend.Store(self.dir), api2)
        b2.thread = object()                                     # do not start the worker
        b2.start()
        self.assertEqual(api2.calls, [])

    def test_unauthorized_goes_to_pairing(self):
        self.api.token = "T"
        self.b.store.save("token.json", {"token": "T"}, private=True)
        self.api.fail = client.ApiError(401, "ER_UNAUTHORIZED", "no")
        self.b._job_refresh(True)
        self.assertEqual(self.ev("state")[-1][1], "pairing")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "token.json")))

    def test_throttled_pauses(self):
        self.api.token = "T"
        self.api.fail = client.ApiError(429, "ER_THROTTLED", "slow")
        self.b._job_refresh(False)
        self.assertEqual(self.ev("state")[-1][1], "limited")
        n = len(self.api.calls)
        self.b.state = "limited"
        self.b._job_tick()
        self.assertEqual(len(self.api.calls), n)

    def test_history_job(self):
        self.api.token = "T"
        self.b.settings["cardGraphs"] = False
        self.b._job_refresh(True)
        self.b._job_history("CB:B8:33:4C:88:4F", "humidity", 168)
        h = self.ev("history")[-1]
        self.assertEqual(h[2:4], ("humidity", 168))
        self.assertEqual(len(h[4]["buckets"]), 28)

    def test_sign_out(self):
        self.api.token = "T"
        self.b._job_refresh(True)
        self.b._job_signout()
        self.assertEqual(self.ev("state")[-1][1], "pairing")
        self.assertEqual(os.listdir(self.dir), [])


if __name__ == "__main__":
    unittest.main()
