"""Decode Ruuvi sensor payloads (hex strings) into plain dicts.

Formats (first payload byte):
  0x05 RAWv2, 0xC5 Cut-RAWv2 (RuuviTag), 0x06 BLE4 and 0xE1 Extended v1 (Ruuvi Air).
Specs: https://docs.ruuvi.com/communication/bluetooth-advertisements/

Rules followed:
  * "Not available" values (largest unsigned / smallest signed / all bits set) become None.
  * The payload may come bare ("05...") or inside a whole advertisement
    ("0201061BFF9904" + "05..."); the manufacturer record is located, not assumed.
  * Every result has "format" (int) and "mac" (str or None). Fields that the
    format does not carry are simply absent.
No Qt / PyOtherSide imports: this module is unit-tested with plain python3.
"""
import math

MANUFACTURER = b"\x99\x04"      # 0x0499 little-endian

_LEN = {0x05: 24, 0xC5: 18, 0x06: 20, 0xE1: 40}
FORMAT_NAMES = {0x05: "RAWv2", 0xC5: "Cut-RAWv2", 0x06: "Format 6", 0xE1: "Extended v1"}


class DecodeError(ValueError):
    pass


def _u16(b, i):
    return (b[i] << 8) | b[i + 1]


def _s16(b, i):
    v = _u16(b, i)
    return v - 0x10000 if v & 0x8000 else v


def _u24(b, i):
    return (b[i] << 16) | (b[i + 1] << 8) | b[i + 2]


def _temp(b, i):
    v = _s16(b, i)
    return None if v == -32768 else round(v * 0.005, 3)


def _hum(b, i):
    v = _u16(b, i)
    return None if v == 0xFFFF else round(v * 0.0025, 4)


def _pres(b, i):
    v = _u16(b, i)
    return None if v == 0xFFFF else v + 50000


def _tenth(b, i):
    v = _u16(b, i)
    return None if v == 0xFFFF else round(v * 0.1, 1)


def _mac(b):
    if all(x == 0xFF for x in b):
        return None
    return ":".join("%02X" % x for x in b)


def _nine_bit(byte, flags, bit):
    v = (byte << 1) | ((flags >> bit) & 1)
    return None if v == 0x1FF else v


def _power(b, i):
    p = _u16(b, i)
    volt_raw, tx_raw = p >> 5, p & 0x1F
    return (None if volt_raw == 0x7FF else round((volt_raw + 1600) / 1000.0, 3),
            None if tx_raw == 0x1F else -40 + 2 * tx_raw)


def _lux_log(code):
    if code == 0xFF:
        return None
    delta = math.log(65536) / 254
    return round(math.exp(code * delta) - 1, 2)


def find_payload(raw):
    """bytes of the Ruuvi payload (starting at the format byte) inside raw."""
    if isinstance(raw, str):
        s = raw.strip().replace(" ", "")
        if s[:2].lower() == "0x":
            s = s[2:]
        try:
            raw = bytes.fromhex(s)
        except ValueError:
            raise DecodeError("not hex")
    if not isinstance(raw, (bytes, bytearray)):
        raise DecodeError("not a string or bytes")
    raw = bytes(raw)
    if raw and raw[0] in _LEN and len(raw) >= _LEN[raw[0]]:
        return raw[:_LEN[raw[0]]]
    # Walk the AD structures: [len][type][data...]
    i = 0
    while i + 1 < len(raw):
        n = raw[i]
        if n == 0:
            break
        rec = raw[i + 1:i + 1 + n]
        if len(rec) >= 4 and rec[0] == 0xFF and rec[1:3] == MANUFACTURER:
            body = rec[3:]
            if body and body[0] in _LEN and len(body) >= _LEN[body[0]]:
                return body[:_LEN[body[0]]]
            raise DecodeError("unsupported or short Ruuvi payload")
        i += 1 + n
    # Last resort: search for the manufacturer id anywhere.
    j = raw.find(b"\xFF" + MANUFACTURER)
    if j >= 0:
        body = raw[j + 3:]
        if body and body[0] in _LEN and len(body) >= _LEN[body[0]]:
            return body[:_LEN[body[0]]]
    raise DecodeError("no Ruuvi payload found")


def decode(raw):
    b = find_payload(raw)
    f = b[0]
    if f == 0x05:
        volt, tx = _power(b, 13)
        ax, ay, az = (_s16(b, i) for i in (7, 9, 11))
        return {
            "format": f,
            "temperature": _temp(b, 1),
            "humidity": _hum(b, 3),
            "pressure": _pres(b, 5),
            "accelX": None if ax == -32768 else ax / 1000.0,
            "accelY": None if ay == -32768 else ay / 1000.0,
            "accelZ": None if az == -32768 else az / 1000.0,
            "voltage": volt,
            "txPower": tx,
            "movementCounter": None if b[15] == 0xFF else b[15],
            "sequence": None if _u16(b, 16) == 0xFFFF else _u16(b, 16),
            "mac": _mac(b[18:24]),
        }
    if f == 0xC5:
        volt, tx = _power(b, 7)
        return {
            "format": f,
            "temperature": _temp(b, 1),
            "humidity": _hum(b, 3),
            "pressure": _pres(b, 5),
            "voltage": volt,
            "txPower": tx,
            "movementCounter": None if b[9] == 0xFF else b[9],
            "sequence": None if _u16(b, 10) == 0xFFFF else _u16(b, 10),
            "mac": _mac(b[12:18]),
        }
    if f == 0x06:
        flags = b[16]
        co2 = _u16(b, 9)
        return {
            "format": f,
            "temperature": _temp(b, 1),
            "humidity": _hum(b, 3),
            "pressure": _pres(b, 5),
            "pm25": _tenth(b, 7),
            "co2": None if co2 == 0xFFFF else co2,
            "voc": _nine_bit(b[11], flags, 6),
            "nox": _nine_bit(b[12], flags, 7),
            "luminosity": _lux_log(b[13]),
            "sequence": b[15],
            "calibrating": bool(flags & 1),
            "mac": None,             # only 3 bytes; the full MAC comes from the API record
            "macTail": _mac(b[17:20]),
        }
    if f == 0xE1:
        flags = b[28]
        co2 = _u16(b, 15)
        lux = _u24(b, 19)
        seq = _u24(b, 25)
        return {
            "format": f,
            "temperature": _temp(b, 1),
            "humidity": _hum(b, 3),
            "pressure": _pres(b, 5),
            "pm10": _tenth(b, 7),
            "pm25": _tenth(b, 9),
            "pm40": _tenth(b, 11),
            "pm100": _tenth(b, 13),
            "co2": None if co2 == 0xFFFF else co2,
            "voc": _nine_bit(b[17], flags, 6),
            "nox": _nine_bit(b[18], flags, 7),
            "luminosity": None if lux == 0xFFFFFF else round(lux * 0.01, 2),
            "sequence": None if seq == 0xFFFFFF else seq,
            "calibrating": bool(flags & 1),
            "mac": _mac(b[34:40]),
        }
    raise DecodeError("unsupported format 0x%02X" % f)


def try_decode(raw):
    try:
        return decode(raw)
    except (DecodeError, IndexError, TypeError):
        return None


# Seconds within which the same (format, sequence) counts as one measurement
# relayed by several gateways. Sequence numbers wrap (format 06 after 256
# measurements, 05 after 65536), so equal numbers further apart are new readings.
DEDUPE_WINDOW = 60


def dedupe(points, window=DEDUPE_WINDOW):
    """points: [(timestamp, decoded)] -> same, sorted by time, relayed copies dropped.
    A point is a copy when the same (format, sequence) was kept less than
    `window` seconds earlier; points without a sequence number are kept."""
    kept_at = {}
    out = []
    for ts, d in sorted(points, key=lambda p: p[0]):
        if d.get("sequence") is not None:
            key = (d.get("format"), d.get("sequence"))
            if key in kept_at and ts - kept_at[key] < window:
                continue
            kept_at[key] = ts
        out.append((ts, d))
    return out
