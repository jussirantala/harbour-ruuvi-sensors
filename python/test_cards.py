import unittest

import cards

TAG = "0512FC5394C37C0004FFFC040CAC364200CDCBB8334C884F"          # 24.3 °C, 53.49 %, 100044 Pa
AIR = "E1170C5668C79E0065007004BD11CA00C90A0213E0ACFFFFFFDECDEE01FFFFFFFFFFCBB8334C884F"


def sensor(name, data, ts=1000, **kw):
    s = {"sensor": "CB:B8:33:4C:88:4F", "name": name, "owner": "me@example.com",
         "offsetTemperature": 0, "offsetHumidity": 0, "offsetPressure": 0,
         "measurements": [{"gwmac": "C8:25:2D:8E:9C:2C", "rssi": -60, "timestamp": ts, "data": data}],
         "subscription": {"maxHistoryDays": 10}}
    s.update(kw)
    return s


class Cards(unittest.TestCase):
    def test_tag_card(self):
        c = cards.make_card(sensor("Sauna", TAG), "me@example.com")
        self.assertEqual(c["hero"]["value"], "24.3 °C")
        self.assertIsNone(c["hero2"])
        self.assertEqual([x["value"] for x in c["cells"]], ["53.5 %", "1000.4 hPa"])
        self.assertEqual(c["chips"], [])
        self.assertEqual(c["ts"], 1000)
        self.assertEqual(c["sparkNote"], "Collecting history…")

    def test_air_card_has_all_fields(self):
        c = cards.make_card(sensor("Bedroom", AIR))
        self.assertEqual(c["hero2"]["value"], "201 ppm")
        self.assertEqual(len(c["cells"]), 9)
        self.assertEqual(c["cells"][-1], {"label": "LIGHT", "value": "13027 lx"})
        self.assertIn("CALIBRATING", c["chips"])

    def test_offsets(self):
        s = sensor("x", TAG, offsetTemperature=-1.0, offsetPressure=100)
        self.assertEqual(cards.make_card(s)["hero"]["value"], "23.3 °C")
        self.assertEqual(cards.make_card(s)["cells"][1]["value"], "1001.4 hPa")
        self.assertEqual(cards.make_card(s, apply_offsets=False)["hero"]["value"], "24.3 °C")

    def test_newest_measurement_wins(self):
        s = sensor("x", TAG, ts=10)
        s["measurements"].append({"timestamp": 20, "data": AIR})
        s["measurements"].append({"timestamp": 30, "data": "garbage"})
        self.assertEqual(cards.make_card(s)["ts"], 20)

    def test_no_measurements(self):
        s = sensor("x", TAG)
        s["measurements"] = []
        c = cards.make_card(s)
        self.assertEqual(c["hero"]["value"], "—")
        self.assertEqual(c["ts"], 0)

    def test_shared_and_alert(self):
        s = sensor("x", TAG, owner="other@example.com",
                   alerts=[{"type": "temperature", "min": -10, "max": 20, "enabled": True,
                            "triggered": True, "triggeredAt": "2026-12-03T05:00:00.000Z"}])
        c = cards.make_card(s, "me@example.com")
        self.assertEqual(c["chips"], ["ALERT", "SHARED"])
        self.assertTrue(c["alerts"][0]["value"].startswith("-10 … 20 °C  TRIGGERED since"))

    def test_no_history_plan(self):
        s = sensor("x", TAG, subscription={"maxHistoryDays": 0})
        self.assertEqual(cards.make_card(s)["sparkNote"], "No history on this plan")

    def test_sort(self):
        a = cards.make_card(sensor("b", TAG))
        b = cards.make_card(sensor("A", TAG))
        c = cards.make_card(sensor("z", TAG, alerts=[{"type": "humidity", "enabled": True,
                                                      "triggered": True}]))
        self.assertEqual([x["name"] for x in cards.sort_cards([a, b, c])], ["z", "A", "b"])

    def test_buckets(self):
        now = 100 * 3600
        pts = [(now - 30 * 60, {"temperature": 20.0}), (now - 20 * 60, {"temperature": 22.0}),
               (now - 5 * 3600 - 1, {"temperature": 10.0}), (now - 30 * 3600, {"temperature": 99.0})]
        r = cards.buckets(pts, "temperature", 24, 1, now=now)
        self.assertEqual(len(r["buckets"]), 24)
        self.assertEqual(r["buckets"][-1], 21.0)
        self.assertEqual(r["buckets"][18], 10.0)
        self.assertEqual(r["points"], 3)
        self.assertEqual((r["min"], r["max"]), ("10.0 °C", "21.0 °C"))
        p = cards.buckets([(now - 10, {"pressure": 101325})], "pressure", 24, 1, now=now)
        self.assertEqual(p["buckets"][-1], 1013.25)


if __name__ == "__main__":
    unittest.main()
