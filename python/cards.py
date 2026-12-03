"""Turn Ruuvi Cloud records into display-ready card dicts (see 08-ui-design.md §5, §13).

QML gets strings and number arrays only; all formatting lives here.
Pure functions, no I/O, unit-tested in test_cards.py.
"""
import calendar
import math
import time

from decode import FORMAT_NAMES, try_decode

# key: (caption, unit, decimals, scale)
FIELD_INFO = {
    "temperature": ("TEMP", " °C", 1, 1),
    "humidity": ("HUMIDITY", " %", 1, 1),
    "pressure": ("PRESSURE", " hPa", 1, 0.01),
    "co2": ("CO₂", " ppm", 0, 1),
    "pm10": ("PM 1.0", " µg/m³", 1, 1),
    "pm25": ("PM 2.5", " µg/m³", 1, 1),
    "pm40": ("PM 4.0", " µg/m³", 1, 1),
    "pm100": ("PM 10.0", " µg/m³", 1, 1),
    "voc": ("VOC", "", 0, 1),
    "nox": ("NOX", "", 0, 1),
    "luminosity": ("LIGHT", " lx", 0, 1),
}

FIELDS_BY_FORMAT = {
    0x05: ["temperature", "humidity", "pressure"],
    0xC5: ["temperature", "humidity", "pressure"],
    0x06: ["temperature", "humidity", "pressure", "co2", "pm25", "voc", "nox", "luminosity"],
    0xE1: ["temperature", "humidity", "pressure", "co2", "pm10", "pm25", "pm40", "pm100",
           "voc", "nox", "luminosity"],
}

ALERT_NAMES = {
    "temperature": ("Temperature", " °C"), "humidity": ("Humidity", " %"),
    "pressure": ("Pressure", " hPa"), "humidityAbsolute": ("Absolute humidity", " g/m³"),
    "dewPoint": ("Dew point", " °C"), "signal": ("Signal", " dBm"), "movement": ("Movement", ""),
    "battery": ("Battery", " V"), "offline": ("Offline", " s"), "luminosity": ("Light", " lx"),
    "voc": ("VOC", ""), "nox": ("NOX", ""), "co2": ("CO₂", " ppm"), "pm10": ("PM 1.0", " µg/m³"),
    "pm25": ("PM 2.5", " µg/m³"), "pm40": ("PM 4.0", " µg/m³"), "pm100": ("PM 10.0", " µg/m³"),
    "aqi": ("Air quality index", ""), "sound": ("Sound", " dB"), "soundInstant": ("Sound", " dB"),
    "soundAverage": ("Sound avg", " dB"), "soundPeak": ("Sound peak", " dB"),
}

DETAIL_LABEL = {"temperature": "Temperature", "humidity": "Humidity",
                "pressure": "Pressure", "luminosity": "Light"}

NEVER = "1970-01-01T00:00:00.000Z"
DASH = "—"


def fmt(field, value, unit=True):
    if value is None:
        return DASH
    caption, u, dec, scale = FIELD_INFO[field]
    s = "%.*f" % (dec, value * scale)
    if s.startswith("-") and float(s) == 0:
        s = s[1:]
    return s + (u if unit else "")


def number(v):
    """float(v), or None for missing / non-numeric values (API fields are not trusted)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def offset(sensor, key):
    return number(sensor.get(key)) or 0


def calibrate(decoded, sensor, apply_offsets):
    """Copy of decoded with the sensor's offsets added (temperature °C, humidity %, pressure Pa)."""
    d = dict(decoded)
    if not apply_offsets:
        return d
    for field, key in (("temperature", "offsetTemperature"), ("humidity", "offsetHumidity"),
                       ("pressure", "offsetPressure")):
        off = offset(sensor, key)
        if d.get(field) is not None and off:
            d[field] = d[field] + off
    return d


def latest(sensor):
    """(timestamp, decoded, measurement) of the newest decodable measurement, or (None, None, None)."""
    best = (None, None, None)
    for m in sensor.get("measurements") or []:
        if not isinstance(m, dict):
            continue
        d = try_decode(m.get("data") or "")
        ts = number(m.get("timestamp"))
        if d is None or ts is None:
            continue
        ts = int(ts)
        if best[0] is None or ts > best[0]:
            best = (ts, d, m)
    return best


def _alert_text(a):
    name, unit = ALERT_NAMES.get(a.get("type"), (a.get("type") or "?", ""))
    lo, hi = number(a.get("min")), number(a.get("max"))
    if a.get("type") == "pressure":
        lo = None if lo is None else lo / 100.0
        hi = None if hi is None else hi / 100.0
    if a.get("type") == "movement":
        rng = "any movement"
    elif lo is None and hi is None:
        rng = ""
    else:
        rng = "%s … %s%s" % (_num(lo), _num(hi), unit)
    if not a.get("enabled"):
        state = "off"
    elif a.get("triggered"):
        at = a.get("triggeredAt") or NEVER
        state = "TRIGGERED" + ("" if at == NEVER else " since " + _iso_short(at))
    else:
        state = "on"
    desc = a.get("description") or ""
    label = name + (" – " + desc if desc else "")
    return {"label": label, "value": (rng + "  " if rng else "") + state,
            "triggered": bool(a.get("enabled") and a.get("triggered"))}


def _num(v):
    if v is None:
        return "?"
    return ("%.2f" % v).rstrip("0").rstrip(".")


def _iso_short(iso):
    # "2026-12-03T05:12:00.000Z" -> "03.12. 07:12" in local time
    try:
        epoch = calendar.timegm(time.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S"))
        return time.strftime("%d.%m. %H:%M", time.localtime(epoch))
    except (ValueError, OverflowError, TypeError):
        return str(iso)


def make_card(sensor, my_email=None, apply_offsets=True, spark=None):
    ts, raw, meas = latest(sensor)
    fmt_id = raw["format"] if raw else None
    fields = FIELDS_BY_FORMAT.get(fmt_id, ["temperature", "humidity", "pressure"])
    d = calibrate(raw, sensor, apply_offsets) if raw else {}

    alerts = [_alert_text(a) for a in (sensor.get("alerts") or []) if isinstance(a, dict)]
    chips = []
    if any(a["triggered"] for a in alerts):
        chips.append("ALERT")
    if d.get("calibrating"):
        chips.append("CALIBRATING")
    owner = str(sensor.get("owner") or "")
    shared = bool(my_email and owner and owner.lower() != my_email.lower())
    if shared:
        chips.append("SHARED")

    hero = {"label": FIELD_INFO["temperature"][0], "value": fmt("temperature", d.get("temperature"))}
    hero2 = None
    rest = [f for f in fields if f != "temperature"]
    if "co2" in fields:
        hero2 = {"label": FIELD_INFO["co2"][0], "value": fmt("co2", d.get("co2"))}
        rest = [f for f in rest if f != "co2"]
    cells = [{"label": FIELD_INFO[f][0], "value": fmt(f, d.get(f))} for f in rest]

    details = [{"label": DETAIL_LABEL.get(f, FIELD_INFO[f][0]), "value": fmt(f, d.get(f))}
               for f in fields]
    if raw:
        if raw.get("voltage") is not None:
            details.append({"label": "Battery", "value": "%.3f V" % raw["voltage"]})
        if raw.get("txPower") is not None:
            details.append({"label": "TX power", "value": "%d dBm" % raw["txPower"]})
        if raw.get("movementCounter") is not None:
            details.append({"label": "Movements", "value": str(raw["movementCounter"])})
        for ax in ("accelX", "accelY", "accelZ"):
            if raw.get(ax) is not None:
                details.append({"label": "Acceleration " + ax[-1], "value": "%.3f g" % raw[ax]})
        if raw.get("sequence") is not None:
            details.append({"label": "Measurement #", "value": str(raw["sequence"])})
        details.append({"label": "Data format", "value": FORMAT_NAMES.get(fmt_id, "?")})
    if meas:
        if meas.get("rssi") is not None:
            details.append({"label": "Signal", "value": "%s dBm" % meas["rssi"]})
        if meas.get("gwmac"):
            details.append({"label": "Gateway", "value": str(meas["gwmac"])})
    offs = [(offset(sensor, "offsetTemperature"), "%+.2f °C"), (offset(sensor, "offsetHumidity"), "%+.2f %%"),
            (offset(sensor, "offsetPressure") / 100.0, "%+.2f hPa")]
    if any(o for o, _ in offs):
        details.append({"label": "Calibration" + ("" if apply_offsets else " (not applied)"),
                        "value": ", ".join(f % o for o, f in offs if o)})

    hist_days = history_days(sensor)
    return {
        "mac": str(sensor.get("sensor") or ""),
        "name": str(sensor.get("name") or sensor.get("sensor") or "?"),
        "ts": ts or 0,
        "format": FORMAT_NAMES.get(fmt_id, ""),
        "chips": chips,
        "shared": shared,
        "alert": "ALERT" in chips,
        "hero": hero,
        "hero2": hero2,
        "cells": cells,
        "fields": [{"key": f, "label": DETAIL_LABEL.get(f, FIELD_INFO[f][0])} for f in fields],
        "details": details,
        "alerts": alerts,
        "historyDays": hist_days if hist_days is not None else -1,
        "spark": spark,
        "sparkNote": spark_note(hist_days, spark),
    }


def history_days(sensor):
    """maxHistoryDays of the sensor's plan as int, or None when the API does not say."""
    sub = sensor.get("subscription")
    days = number(sub.get("maxHistoryDays")) if isinstance(sub, dict) else None
    return None if days is None else int(days)


def spark_note(hist_days, spark):
    if hist_days == 0:
        return "No history on this plan"
    if spark is None or spark.get("points", 0) < 2:
        return "Collecting history…"
    return ""


def sort_cards(cards):
    return sorted(cards, key=lambda c: (not c["alert"], c["name"].lower(), c["mac"]))


def buckets(points, field, hours, bucket_hours, now=None, sensor=None, apply_offsets=True):
    """points: [(ts, decoded)] -> {"buckets": [float|None], "min": str, "max": str, "points": n}"""
    now = int(now if now is not None else time.time())
    n = int(hours // bucket_hours)
    span = bucket_hours * 3600
    start = now - n * span
    sums = [0.0] * n
    cnt = [0] * n
    used = 0
    for ts, d in points:
        if sensor is not None:
            d = calibrate(d, sensor, apply_offsets)
        v = d.get(field)
        if v is None or ts < start or ts > now:
            continue
        i = min(int((ts - start) // span), n - 1)
        sums[i] += v
        cnt[i] += 1
        used += 1
    vals = [(sums[i] / cnt[i]) if cnt[i] else None for i in range(n)]
    real = [v for v in vals if v is not None]
    scale = FIELD_INFO[field][3]
    return {
        "buckets": [None if v is None else round(v * scale, 3) for v in vals],
        "min": fmt(field, min(real)) if real else DASH,
        "max": fmt(field, max(real)) if real else DASH,
        "points": used,
    }
