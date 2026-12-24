"""Decoder tests against the test vectors printed in the Ruuvi format docs.
Run: cd python && python3 -m unittest -v
"""
import unittest

from decode import decode, dedupe, find_payload, try_decode

MAC = "CB:B8:33:4C:88:4F"


class NonTextPayload(unittest.TestCase):
    def test_numbers_and_lists_are_not_payloads(self):
        for raw in (-1, 10 ** 30, [300], 5.5, {"a": 1}):
            self.assertIsNone(try_decode(raw))


class RawV2(unittest.TestCase):
    def test_valid(self):
        d = decode("0512FC5394C37C0004FFFC040CAC364200CDCBB8334C884F")
        self.assertEqual(d["format"], 5)
        self.assertAlmostEqual(d["temperature"], 24.3)
        self.assertEqual(d["pressure"], 100044)
        self.assertAlmostEqual(d["humidity"], 53.49)
        self.assertAlmostEqual(d["accelX"], 0.004)
        self.assertAlmostEqual(d["accelY"], -0.004)
        self.assertAlmostEqual(d["accelZ"], 1.036)
        self.assertEqual(d["txPower"], 4)
        self.assertAlmostEqual(d["voltage"], 2.977)
        self.assertEqual(d["movementCounter"], 66)
        self.assertEqual(d["sequence"], 205)
        self.assertEqual(d["mac"], MAC)

    def test_maximum(self):
        d = decode("057FFFFFFEFFFE7FFF7FFF7FFFFFDEFEFFFECBB8334C884F")
        self.assertAlmostEqual(d["temperature"], 163.835)
        self.assertEqual(d["pressure"], 115534)
        self.assertAlmostEqual(d["humidity"], 163.835)
        self.assertAlmostEqual(d["accelZ"], 32.767)
        self.assertEqual(d["txPower"], 20)
        self.assertAlmostEqual(d["voltage"], 3.646)
        self.assertEqual(d["movementCounter"], 254)
        self.assertEqual(d["sequence"], 65534)

    def test_minimum(self):
        d = decode("058001000000008001800180010000000000CBB8334C884F")
        self.assertAlmostEqual(d["temperature"], -163.835)
        self.assertEqual(d["pressure"], 50000)
        self.assertEqual(d["humidity"], 0)
        self.assertAlmostEqual(d["accelX"], -32.767)
        self.assertEqual(d["txPower"], -40)
        self.assertAlmostEqual(d["voltage"], 1.6)
        self.assertEqual(d["sequence"], 0)

    def test_invalid(self):
        d = decode("058000FFFFFFFF800080008000FFFFFFFFFFFFFFFFFFFFFF")
        for k in ("temperature", "humidity", "pressure", "accelX", "accelY", "accelZ",
                  "voltage", "txPower", "movementCounter", "sequence", "mac"):
            self.assertIsNone(d[k], k)

    def test_inside_advertisement(self):
        # Gateway docs example (history page). Its printed pressure, 150787, is a
        # docs bug: 0xC663 + 50000 = 100787 Pa, and the RAWv2 range ends at 115534.
        # Its txPower, -32, is also wrong: power bits 0x8376 -> tx code 22 -> +4 dBm,
        # the same encoding the official RAWv2 vector (0xAC36 -> 4 dBm) uses.
        d = decode("0201061BFF99040515EF481EC6630038001003F08376502051F4C6462C3EB4")
        self.assertAlmostEqual(d["temperature"], 28.075)
        self.assertAlmostEqual(d["humidity"], 46.155)
        self.assertEqual(d["pressure"], 100787)
        self.assertAlmostEqual(d["accelX"], 0.056)
        self.assertAlmostEqual(d["accelY"], 0.016)
        self.assertAlmostEqual(d["accelZ"], 1.008)
        self.assertEqual(d["movementCounter"], 80)
        self.assertAlmostEqual(d["voltage"], 2.651)
        self.assertEqual(d["txPower"], 4)
        self.assertEqual(d["sequence"], 8273)
        self.assertEqual(d["mac"], "F4:C6:46:2C:3E:B4")


class CutRawV2(unittest.TestCase):
    # The docs print these vectors with a leading 0x05; the C5 layout is meant.
    def test_valid(self):
        d = decode("C512FC5394C37CAC364200CDCBB8334C884F")
        self.assertEqual(d["format"], 0xC5)
        self.assertAlmostEqual(d["temperature"], 24.3)
        self.assertEqual(d["pressure"], 100044)
        self.assertAlmostEqual(d["humidity"], 53.49)
        self.assertEqual(d["txPower"], 4)
        self.assertAlmostEqual(d["voltage"], 2.977)
        self.assertEqual(d["movementCounter"], 66)
        self.assertEqual(d["sequence"], 205)
        self.assertEqual(d["mac"], MAC)
        self.assertNotIn("accelX", d)

    def test_invalid(self):
        d = decode("C58000FFFFFFFFFFFFFFFFFFFFFFFFFFFFFF")
        for k in ("temperature", "humidity", "pressure", "voltage", "txPower",
                  "movementCounter", "sequence", "mac"):
            self.assertIsNone(d[k], k)


class Format6(unittest.TestCase):
    def test_valid(self):
        d = decode("06170C5668C79E007000C90501D9FFCD004C884F")
        self.assertAlmostEqual(d["temperature"], 29.5)
        self.assertEqual(d["pressure"], 101102)
        self.assertAlmostEqual(d["humidity"], 55.3)
        self.assertAlmostEqual(d["pm25"], 11.2)
        self.assertEqual(d["co2"], 201)
        self.assertEqual(d["voc"], 10)
        self.assertEqual(d["nox"], 2)
        self.assertAlmostEqual(d["luminosity"], 13026.67, places=1)
        self.assertEqual(d["sequence"], 205)
        self.assertFalse(d["calibrating"])
        self.assertEqual(d["macTail"], "4C:88:4F")

    def test_maximum(self):
        d = decode("067FFF9C40FFFE27109C40FAFAFEFFFF074C8F4F")
        self.assertEqual(d["co2"], 40000)
        self.assertEqual(d["voc"], 500)
        self.assertEqual(d["nox"], 500)
        self.assertAlmostEqual(d["luminosity"], 65535.0, places=1)
        self.assertTrue(d["calibrating"])

    def test_invalid(self):
        # Every "not available" pattern; flags 0xFF also sets the VOC/NOX low bits (-> 0x1FF).
        d = decode("068000" + "FF" * 17)
        for k in ("temperature", "humidity", "pressure", "pm25", "co2", "voc", "nox",
                  "luminosity", "mac", "macTail"):
            self.assertIsNone(d[k], k)
        self.assertEqual(d["sequence"], 255)       # 8-bit counter, no sentinel

    def test_voc_nox_low_bits_from_flags(self):
        base = "06170C5668C79E007000C90501D9FFCD%02X4C884F"
        d = decode(base % 0x40)
        self.assertEqual((d["voc"], d["nox"]), (11, 2))
        d = decode(base % 0x80)
        self.assertEqual((d["voc"], d["nox"]), (10, 3))
        self.assertFalse(d["calibrating"])

    def test_inside_advertisement(self):
        payload = "06170C5668C79E007000C90501D9FFCD004C884F"
        d = decode("020106" + "17FF9904" + payload)
        self.assertEqual(d["format"], 6)
        self.assertEqual(d["co2"], 201)
        self.assertIsNone(d["mac"])
        self.assertEqual(d["macTail"], "4C:88:4F")

    def test_negative_temperature(self):
        d = decode("06FC185668C79E007000C90501D9FFCD004C884F")     # 0xFC18 = -1000
        self.assertAlmostEqual(d["temperature"], -5.0)


class ExtendedV1(unittest.TestCase):
    def test_valid(self):
        d = decode("E1170C5668C79E0065007004BD11CA00C90A0213E0ACFFFFFFDECDEE01FFFFFFFFFFCBB8334C884F")
        self.assertEqual(d["format"], 0xE1)
        self.assertAlmostEqual(d["temperature"], 29.5)
        self.assertEqual(d["pressure"], 101102)
        self.assertAlmostEqual(d["humidity"], 55.3)
        self.assertAlmostEqual(d["pm10"], 10.1)
        self.assertAlmostEqual(d["pm25"], 11.2)
        self.assertAlmostEqual(d["pm40"], 121.3)
        self.assertAlmostEqual(d["pm100"], 455.4)
        self.assertEqual(d["co2"], 201)
        self.assertEqual(d["voc"], 20)
        self.assertEqual(d["nox"], 4)
        self.assertAlmostEqual(d["luminosity"], 13027.0)
        self.assertEqual(d["sequence"], 14601710)
        self.assertTrue(d["calibrating"])
        self.assertEqual(d["mac"], MAC)

    def test_maximum(self):
        d = decode("E17FFF9C40FFFE27102710271027109C40FAFADC28F0FFFFFFFFFFFE3FFFFFFFFFFFCBB8334C884F")
        self.assertAlmostEqual(d["pm100"], 1000.0)
        self.assertEqual(d["co2"], 40000)
        self.assertEqual(d["voc"], 500)
        self.assertEqual(d["nox"], 500)
        self.assertAlmostEqual(d["luminosity"], 144284.0)
        self.assertEqual(d["sequence"], 16777214)

    def test_invalid(self):
        d = decode("E18000FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFFFFFFFFFFFFFFFFFF")
        for k in ("temperature", "humidity", "pressure", "pm10", "pm25", "pm40", "pm100",
                  "co2", "voc", "nox", "luminosity", "sequence", "mac"):
            self.assertIsNone(d[k], k)

    def test_voc_nox_low_bits_from_flags(self):
        base = "E1170C5668C79E0065007004BD11CA00C90A0213E0ACFFFFFFDECDEE%02XFFFFFFFFFFCBB8334C884F"
        d = decode(base % 0x41)
        self.assertEqual((d["voc"], d["nox"]), (21, 4))
        self.assertTrue(d["calibrating"])
        d = decode(base % 0x80)
        self.assertEqual((d["voc"], d["nox"]), (20, 5))
        self.assertFalse(d["calibrating"])

    def test_short_payload_rejected(self):
        self.assertIsNone(try_decode("E1170C5668C79E0065007004BD11CA00C90A0213E0AC"))

    def test_inside_extended_advertisement(self):
        payload = "E1170C5668C79E0065007004BD11CA00C90A0213E0ACFFFFFFDECDEE01FFFFFFFFFFCBB8334C884F"
        adv = "020106" + "2BFF9904" + payload
        self.assertEqual(decode(adv)["co2"], 201)


class Misc(unittest.TestCase):
    def test_garbage(self):
        self.assertIsNone(try_decode("nothex"))
        self.assertIsNone(try_decode("0201061BFF9904FF00"))
        self.assertIsNone(try_decode(""))
        self.assertIsNone(try_decode(None))
        self.assertIsNone(try_decode("0512FC"))                     # too short
        self.assertIsNone(try_decode("051"))                        # odd number of hex digits
        self.assertIsNone(try_decode("03" + "00" * 13))             # old format 3: unsupported

    def test_hex_prefix_spaces_and_bytes(self):
        d = decode("0x05 12FC 5394 C37C 0004 FFFC 040C AC36 4200 CDCB B833 4C88 4F")
        self.assertAlmostEqual(d["temperature"], 24.3)
        d = decode(bytes.fromhex("0512FC5394C37C0004FFFC040CAC364200CDCBB8334C884F"))
        self.assertEqual(d["mac"], MAC)

    def test_payload_length(self):
        self.assertEqual(len(find_payload("0512FC5394C37C0004FFFC040CAC364200CDCBB8334C884F00")), 24)

    def test_dedupe(self):
        a = {"format": 5, "sequence": 1}
        b = {"format": 5, "sequence": 2}
        pts = dedupe([(20, a), (10, a), (30, b), (40, {"format": 5, "sequence": None})])
        self.assertEqual([p[0] for p in pts], [10, 30, 40])

    def test_dedupe_keeps_wrapped_sequence(self):
        # Format 06 counts to 255 and wraps: the same number minutes apart is a new reading.
        a = {"format": 6, "sequence": 7}
        pts = dedupe([(0, a), (5, a), (600, a), (610, a), (1200, a)])
        self.assertEqual([p[0] for p in pts], [0, 600, 1200])

    def test_dedupe_formats_apart(self):
        pts = dedupe([(0, {"format": 5, "sequence": 1}), (1, {"format": 0xE1, "sequence": 1})])
        self.assertEqual(len(pts), 2)


if __name__ == "__main__":
    unittest.main()
