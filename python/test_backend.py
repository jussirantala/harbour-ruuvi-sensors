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
        self.assertEqual(self.ev("pairing")[-1][1:3], ("code", "code_sent"))
        self.b._job_verify("ABCD")
        self.assertEqual(self.ev("pairing")[-1][1:3], ("done", "done"))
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
        self.assertEqual(self.ev("pairing")[-1][:3], ("pairing", "error", "wrong_code"))

    def test_offline_then_cached_start(self):
        self.api.token = "T"
        self.b._job_refresh(True)
        self.api.fail = client.NetworkError("down")
        self.b._job_refresh(True)
        self.assertEqual(self.ev("state")[-1][1:3], ("offline", "offline_from"))
        self.assertTrue(self.ev("sensors")[-1][2])               # cached flag
        # a new process starts from the cache, before any network call
        events = []
        backend.send = lambda *a: events.append(a)
        api2 = FakeApi()
        b2 = backend.Backend(backend.Store(self.dir), api2)
        b2._run = lambda: None                                   # no real worker thread
        b2.start()
        self.assertEqual(api2.calls, [])
        published = [e for e in events if e[0] == "sensors"]
        self.assertEqual(published[0][1][0]["name"], "Sauna")
        self.assertTrue(published[0][2])

    def test_unauthorized_goes_to_pairing(self):
        self.api.token = "T"
        self.b.store.save("token.json", {"token": "T"})
        self.api.fail = client.ApiError(401, "ER_UNAUTHORIZED", "no")
        self.b._job_refresh(True)
        self.assertEqual(self.ev("state")[-1][1], "pairing")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "token.json")))

    def test_throttled_pauses(self):
        self.api.token = "T"
        self.api.fail = client.ApiError(429, "ER_THROTTLED", "slow")
        self.b._job_refresh(False)
        self.assertEqual(self.ev("state")[-1][1:3], ("limited", "rate_limited"))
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

    def test_files_private(self):
        open(os.path.join(self.dir, "cache.json.tmp"), "w").close()
        os.chmod(os.path.join(self.dir, "cache.json.tmp"), 0o644)     # stale temp file
        self.api.token = "T"
        self.b._job_refresh(True)
        self.b.set_setting("applyOffsets", False)
        self.b._save_token()
        for name in ("token.json", "cache.json", "settings.json"):
            mode = stat.S_IMODE(os.stat(os.path.join(self.dir, name)).st_mode)
            self.assertEqual(mode, 0o600, name)
        sub = os.path.join(self.dir, "new")
        backend.Store(sub).save("x.json", {})
        self.assertEqual(stat.S_IMODE(os.stat(sub).st_mode) & 0o077, 0)

    def test_start_queues_first_refresh(self):
        self.b.store.save("token.json", {"token": "T", "email": "me@example.com"})
        self.b._run = lambda: None                              # no real worker thread
        self.b.start()
        self.assertEqual(self.api.token, "T")
        self.assertEqual(self.ev("state")[-1][1], "loading")
        self.assertEqual(self.b.jobs.get_nowait(), ("tick",))
        self.b._job_tick()
        self.assertIn("dense", self.api.calls)
        self.assertEqual(self.ev("state")[-1][1], "ok")

    def test_start_with_corrupt_files(self):
        for name, text in (("token.json", "[1]"), ("cache.json", "{not json"),
                           ("settings.json", "\"x\"")):
            with open(os.path.join(self.dir, name), "w") as f:
                f.write(text)
        self.b._run = lambda: None
        self.b.start()
        self.assertIsNone(self.api.token)
        self.assertEqual(self.ev("state")[-1][1], "pairing")
        self.assertEqual(self.b.settings, backend.DEFAULT_SETTINGS)

    def test_offline_without_cache(self):
        self.api.token = "T"
        self.api.fail = client.NetworkError("down")
        self.b._job_refresh(True)
        state = self.ev("state")[-1]
        self.assertEqual(state[1:3], ("offline", "offline_no_data"))
        self.assertEqual(self.ev("sensors"), [])
        self.assertEqual(self.ev("busy")[-1], ("busy", False))

    def test_server_error_keeps_cards_marked_cached(self):
        self.api.token = "T"
        self.b._job_refresh(True)
        self.api.fail = client.ApiError(400, "ER_INVALID_FORMAT", "bad")
        self.b._job_refresh(True)
        self.assertEqual(self.ev("state")[-1][1:3], ("offline", "api_error"))
        self.assertTrue(self.ev("sensors")[-1][2])
        self.assertEqual(len(self.ev("sensors")[-1][1]), 1)

    def test_refresh_resumes_after_rate_limit(self):
        self.api.token = "T"
        self.api.fail = client.ApiError(429, "ER_THROTTLED", "slow")
        self.b._job_refresh(False)
        self.api.fail = None
        self.b.limited_until = self.b.next_refresh = time.time() - 1
        self.b._job_tick()
        self.assertEqual(self.ev("state")[-1][1], "ok")

    def test_inactive_app_keeps_polling(self):
        self.api.token = "T"
        self.b.state = "ok"
        self.b.set_active(False)                                  # e.g. backgrounded under the cover
        self.b._job_tick()
        self.assertIn("dense", self.api.calls)                   # refreshes continue

    def test_background_respects_limit_and_schedule(self):
        self.api.token = "T"
        self.b.state = "ok"
        self.b.set_active(False)
        self.b.next_refresh = time.time() + 60                   # offline retry / 5 min schedule
        self.b._job_tick()
        self.assertEqual(self.api.calls, [])
        self.b.next_refresh = 0
        self.b.limited_until = time.time() + 60                  # rate-limit pause
        self.b._job_tick()
        self.assertEqual(self.api.calls, [])

    def test_no_poll_without_token_or_while_pairing(self):
        self.b.state = "ok"
        self.b._job_tick()
        self.assertEqual(self.api.calls, [])                     # no token
        self.api.token = "T"
        self.b.state = "pairing"
        self.b._job_tick()
        self.assertEqual(self.api.calls, [])                     # pairing state, no token use

    def test_unexpected_dense_shape(self):
        self.api.token = "T"
        self.api.sensors_dense = lambda: ["not", "a", "dict"]
        self.b._job_refresh(True)
        self.assertEqual(self.ev("sensors")[-1][1], [])
        state = self.ev("state")[-1]
        self.assertEqual(state[1], "ok")
        self.assertEqual(state[2], "updated")
        self.assertEqual(state[3][1], 0)                         # 0 sensors

    def test_malformed_measurements_and_alerts(self):
        self.api.token = "T"
        bad = dense()
        bad["sensors"][0]["measurements"] = 5
        bad["sensors"][0]["alerts"] = 7
        worse = dense()["sensors"][0]
        worse["sensor"] = "X"
        worse["measurements"] = [{"timestamp": int(time.time()), "data": -1}]
        bad["sensors"].append(worse)
        self.api.sensors_dense = lambda: bad
        self.b._job_refresh(True)
        self.assertEqual(self.ev("state")[-1][1], "ok")
        self.assertEqual(len(self.ev("sensors")[-1][1]), 2)

    def test_start_survives_unusable_cache(self):
        self.b.store.save("cache.json", {"dense": {"sensors": [{"sensor": "A", "measurements": 5}]},
                                         "ts": 1, "sparks": 3})
        self.b.start()
        self.assertIsNotNone(self.b.thread)
        self.assertIsNone(self.b.cache["dense"])

    def test_history_with_bad_points_shape(self):
        self.api.token = "T"
        self.b._job_refresh(True)
        self.api.history = lambda *a, **k: {"measurements": 5}
        self.b._job_history("CB:B8:33:4C:88:4F", "temperature", 168)
        self.assertEqual(self.ev("history")[-1][4]["note"], "not_enough_history")

    def test_internal_errors_go_to_the_right_screen(self):
        self.b._internal_error(("verify", "ABCD"), ValueError("boom"))
        self.assertEqual(self.events[-1][:3], ("pairing", "error", "internal_error"))
        self.b._internal_error(("history", "M", "temperature", 24), ValueError("boom"))
        self.assertEqual(self.ev("history")[-1][4]["note"], "api_error")
        self.b._internal_error(("refresh", True), ValueError("boom"))
        self.assertEqual(self.ev("state")[-1][1:3], ("offline", "api_error"))

    def test_offsets_setting_queues_refresh(self):
        self.api.token = "T"
        self.b.set_setting("cardGraphs", False)
        self.assertTrue(self.b.jobs.empty())
        self.b.set_setting("applyOffsets", False)
        self.assertEqual(self.b.jobs.get_nowait(), ("refresh", True))

    def test_odd_user_answers(self):
        self.api.token = "T"
        for odd in ("x", ["a"], {"email": 5}, None):
            self.api.user = lambda odd=odd: odd
            self.b.email = None
            self.b._job_refresh(True)
            self.assertEqual(self.ev("state")[-1][1], "ok")
            self.assertIsNone(self.b.email)

    def test_user_network_error_keeps_fresh_sensors(self):
        self.api.token = "T"
        def down():
            raise client.NetworkError("down")
        self.api.user = down
        self.b._job_refresh(True)
        self.assertEqual(self.ev("state")[-1][1], "ok")
        self.assertEqual(len(self.b.cache["dense"]["sensors"]), 1)

    def test_token_sign_in_with_odd_user_answer_restores_token(self):
        self.api.token = "OLD"
        self.api.user = lambda: (_ for _ in ()).throw(ValueError("boom"))
        with self.assertRaises(ValueError):
            self.b._job_token("NEW")
        self.assertEqual(self.api.token, "OLD")

    def test_bad_token_keeps_old_one(self):
        self.api.token = "OLD"
        self.api.fail = client.ApiError(401, "ER_UNAUTHORIZED", "Bad token")
        self.b._job_token("NEW")
        self.assertEqual(self.api.token, "OLD")
        self.assertEqual(self.ev("pairing")[-1][1:], ("error", "token_not_accepted", "Bad token"))

    def test_token_sign_in(self):
        self.b._job_token("PASTED")
        self.assertEqual(self.ev("pairing")[-1][1], "done")
        self.assertEqual(self.ev("user")[0], ("user", "me@example.com"))
        self.assertEqual(self.b.store.load("token.json", {})["token"], "PASTED")

    def test_sign_in_input_checks(self):
        self.b._job_register("not-an-email")
        self.b._job_token("")
        self.assertEqual([e[1] for e in self.ev("pairing")], ["error", "error"])
        self.assertEqual(self.api.calls, [])
        self.api.fail = client.NetworkError("down")
        self.b._job_register("me@example.com")
        self.assertEqual(self.ev("pairing")[-1][2], "no_connection")

    def test_history_on_free_plan_and_offline(self):
        self.api.token = "T"
        self.b.settings["cardGraphs"] = False
        self.b._job_refresh(True)
        mac = "CB:B8:33:4C:88:4F"
        self.b.cache["dense"]["sensors"][0]["subscription"] = {"maxHistoryDays": 0}
        self.b._job_history(mac, "temperature", 24)
        self.assertEqual(self.ev("history")[-1][4]["note"], "no_history_plan")
        self.assertNotIn("history", self.api.calls)
        self.b.cache["dense"]["sensors"][0]["subscription"] = {"maxHistoryDays": 10}
        self.api.fail = client.NetworkError("down")
        self.b._job_history(mac, "temperature", 24)
        self.assertEqual(self.ev("history")[-1][4]["note"], "offline")

    def test_setting_republishes(self):
        self.api.token = "T"
        self.b._job_refresh(True)
        n = len(self.ev("sensors"))
        self.b.set_setting("cardGraphs", False)
        self.b.set_setting("unknown", 1)
        self.assertEqual(len(self.ev("sensors")), n + 1)
        self.assertEqual(self.ev("sensors")[-1][1][0]["sparkNote"], "")
        self.assertEqual(self.b.store.load("settings.json", {}),
                         {"applyOffsets": True, "cardGraphs": False})

    def test_sign_out(self):
        self.api.token = "T"
        self.b._job_refresh(True)
        self.b._job_signout()
        self.assertEqual(self.ev("state")[-1][1], "pairing")
        self.assertEqual(os.listdir(self.dir), [])


if __name__ == "__main__":
    unittest.main()
