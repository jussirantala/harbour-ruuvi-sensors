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
        self.assertEqual(c["sparkNote"], "collecting_history")

    def test_air_card_has_all_fields(self):
        c = cards.make_card(sensor("Bedroom", AIR))
        self.assertEqual(c["hero2"]["value"], "201 ppm")
        self.assertEqual(len(c["cells"]), 9)
        self.assertEqual(c["cells"][-1], {"label": "luminosity", "value": "13027 lx"})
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
        a = c["alerts"][0]
        self.assertEqual((a["label"], a["range"], a["state"]), ("temperature", "-10 … 20 °C", "triggered"))
        self.assertTrue(a["since"])

    def test_no_history_plan(self):
        s = sensor("x", TAG, subscription={"maxHistoryDays": 0})
        self.assertEqual(cards.make_card(s)["sparkNote"], "no_history_plan")

    def test_sort(self):
        a = cards.make_card(sensor("b", TAG))
        b = cards.make_card(sensor("A", TAG))
        c = cards.make_card(sensor("z", TAG, alerts=[{"type": "humidity", "enabled": True,
                                                      "triggered": True}]))
        self.assertEqual([x["name"] for x in cards.sort_cards([a, b, c])], ["z", "A", "b"])

    def test_format6_card(self):
        c = cards.make_card(sensor("Air", "06170C5668C79E007000C90501D9FFCD004C884F"))
        self.assertEqual(c["format"], "Format 6")
        self.assertEqual(c["hero2"]["value"], "201 ppm")
        self.assertEqual([x["label"] for x in c["cells"]],
                         ["humidity", "pressure", "pm25", "voc", "nox", "luminosity"])

    def test_invalid_values_show_dash(self):
        c = cards.make_card(sensor("x", "058000FFFFFFFF800080008000FFFFFFFFFFFFFFFFFFFFFF",
                                   offsetTemperature=1.0))
        self.assertEqual(c["hero"]["value"], "—")
        self.assertEqual([x["value"] for x in c["cells"]], ["—", "—"])
        labels = [x["label"] for x in c["details"]]
        self.assertNotIn("battery", labels)
        self.assertNotIn("measurement_number", labels)

    def test_missing_and_odd_api_fields(self):
        # None / string / garbage where numbers are expected must not break the card.
        s = {"sensor": "AA:BB:CC:DD:EE:FF", "offsetTemperature": None, "offsetHumidity": "0.5",
             "offsetPressure": "n/a",
             "measurements": [None, {"timestamp": "bad", "data": TAG},
                              {"timestamp": "1000", "data": TAG}, {"timestamp": 2000}],
             "alerts": [None, {"type": "temperature", "min": "x", "max": 30, "enabled": True,
                               "triggered": True, "triggeredAt": 12345}]}
        c = cards.make_card(s)
        self.assertEqual(c["name"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(c["ts"], 1000)
        self.assertEqual(c["hero"]["value"], "24.3 °C")
        self.assertEqual(c["cells"][0]["value"], "54.0 %")          # 53.49 + 0.5
        self.assertEqual(c["historyDays"], -1)                       # no subscription info
        a = c["alerts"][0]
        self.assertEqual((a["range"], a["state"], a["since"]), ("? … 30 °C", "triggered", "12345"))
        self.assertEqual(c["chips"], ["ALERT"])

    def test_empty_sensor(self):
        c = cards.make_card({})
        self.assertEqual((c["name"], c["mac"], c["ts"]), ("?", "", 0))
        self.assertEqual(c["hero"]["value"], "—")

    def test_history_days(self):
        self.assertEqual(cards.history_days({"subscription": {"maxHistoryDays": 0}}), 0)
        self.assertEqual(cards.history_days({"subscription": {"maxHistoryDays": "30"}}), 30)
        self.assertIsNone(cards.history_days({"subscription": None}))
        self.assertIsNone(cards.history_days({}))

    def test_pressure_alert_in_hpa(self):
        s = sensor("x", TAG, alerts=[{"type": "pressure", "min": 95000, "max": 105000,
                                     "enabled": False}])
        a = cards.make_card(s)["alerts"][0]
        self.assertEqual((a["range"], a["state"]), ("950 … 1050 hPa", "off"))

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
