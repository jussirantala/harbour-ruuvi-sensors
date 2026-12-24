"""Turn Ruuvi Cloud records into display-ready card dicts.

QML gets strings and number arrays only; all formatting lives here.
Pure functions, no I/O, unit-tested in test_cards.py.
"""
import calendar
import math
import time

from decode import FORMAT_NAMES, try_decode

# key: (unit, decimals, scale). Labels are field keys; QML translates them
# (fieldCaption / labelText in harbour-ruuvi-sensors.qml).
FIELD_INFO = {
    "temperature": (" °C", 1, 1),
    "humidity": (" %", 1, 1),
    "pressure": (" hPa", 1, 0.01),
    "co2": (" ppm", 0, 1),
    "pm10": (" µg/m³", 1, 1),
    "pm25": (" µg/m³", 1, 1),
    "pm40": (" µg/m³", 1, 1),
    "pm100": (" µg/m³", 1, 1),
    "voc": ("", 0, 1),
    "nox": ("", 0, 1),
    "luminosity": (" lx", 0, 1),
}

FIELDS_BY_FORMAT = {
    0x05: ["temperature", "humidity", "pressure"],
    0xC5: ["temperature", "humidity", "pressure"],
    0x06: ["temperature", "humidity", "pressure", "co2", "pm25", "voc", "nox", "luminosity"],
    0xE1: ["temperature", "humidity", "pressure", "co2", "pm10", "pm25", "pm40", "pm100",
           "voc", "nox", "luminosity"],
}

# Alert type -> unit suffix for the range text. The type itself is the label code;
# QML translates it (labelText).
ALERT_UNITS = {
    "temperature": " °C", "humidity": " %", "pressure": " hPa", "humidityAbsolute": " g/m³",
    "dewPoint": " °C", "signal": " dBm", "movement": "", "battery": " V", "offline": " s",
    "luminosity": " lx", "voc": "", "nox": "", "co2": " ppm", "pm10": " µg/m³",
    "pm25": " µg/m³", "pm40": " µg/m³", "pm100": " µg/m³", "aqi": "",
    "sound": " dB", "soundInstant": " dB", "soundAverage": " dB", "soundPeak": " dB",
}

NEVER = "1970-01-01T00:00:00.000Z"
DASH = "—"


def fmt(field, value, unit=True):
    if value is None:
        return DASH
    u, dec, scale = FIELD_INFO[field]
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
    measurements = sensor.get("measurements")
    for m in measurements if isinstance(measurements, list) else []:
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
    """Alert as codes; QML builds the display text (alertLabel / alertValue)."""
    kind = str(a.get("type") or "?")
    unit = ALERT_UNITS.get(kind, "")
    lo, hi = number(a.get("min")), number(a.get("max"))
    if kind == "pressure":
        lo = None if lo is None else lo / 100.0
        hi = None if hi is None else hi / 100.0
    if kind == "movement":
        rng, rng_code = "", "movement_any"
    elif lo is None and hi is None:
        rng, rng_code = "", ""
    else:
        rng, rng_code = "%s … %s%s" % (_num(lo), _num(hi), unit), ""
    if not a.get("enabled"):
        state, since = "off", ""
    elif a.get("triggered"):
        at = a.get("triggeredAt") or NEVER
        state = "triggered"
        since = "" if at == NEVER else _iso_short(at)
    else:
        state, since = "on", ""
    return {"label": kind, "desc": a.get("description") or "",
            "range": rng, "rangeCode": rng_code, "state": state, "since": since,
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

    raw_alerts = sensor.get("alerts")
    alerts = [_alert_text(a) for a in (raw_alerts if isinstance(raw_alerts, list) else [])
              if isinstance(a, dict)]
    chips = []
    if any(a["triggered"] for a in alerts):
        chips.append("ALERT")
    if d.get("calibrating"):
        chips.append("CALIBRATING")
    owner = str(sensor.get("owner") or "")
    shared = bool(my_email and owner and owner.lower() != my_email.lower())
    if shared:
        chips.append("SHARED")

    hero = {"label": "temperature", "value": fmt("temperature", d.get("temperature"))}
    hero2 = None
    rest = [f for f in fields if f != "temperature"]
    if "co2" in fields:
        hero2 = {"label": "co2", "value": fmt("co2", d.get("co2"))}
        rest = [f for f in rest if f != "co2"]
    cells = [{"label": f, "value": fmt(f, d.get(f))} for f in rest]

    details = [{"label": f, "value": fmt(f, d.get(f))} for f in fields]
    if raw:
        if raw.get("voltage") is not None:
            details.append({"label": "battery", "value": "%.3f V" % raw["voltage"]})
        if raw.get("txPower") is not None:
            details.append({"label": "tx_power", "value": "%d dBm" % raw["txPower"]})
        if raw.get("movementCounter") is not None:
            details.append({"label": "movements", "value": str(raw["movementCounter"])})
        for ax in ("accelX", "accelY", "accelZ"):
            if raw.get(ax) is not None:
                details.append({"label": "accel_" + ax[-1].lower(), "value": "%.3f g" % raw[ax]})
        if raw.get("sequence") is not None:
            details.append({"label": "measurement_number", "value": str(raw["sequence"])})
        details.append({"label": "data_format", "value": FORMAT_NAMES.get(fmt_id, "?")})
    if meas:
        if meas.get("rssi") is not None:
            details.append({"label": "signal", "value": "%s dBm" % meas["rssi"]})
        if meas.get("gwmac"):
            details.append({"label": "gateway", "value": str(meas["gwmac"])})
    offs = [(offset(sensor, "offsetTemperature"), "%+.2f °C"), (offset(sensor, "offsetHumidity"), "%+.2f %%"),
            (offset(sensor, "offsetPressure") / 100.0, "%+.2f hPa")]
    if any(o for o, _ in offs):
        details.append({"label": "calibration" if apply_offsets else "calibration_not_applied",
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
        "fields": [{"key": f, "label": f} for f in fields],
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
    """Note code; QML translates it (noteText)."""
    if hist_days == 0:
        return "no_history_plan"
    if spark is None or spark.get("points", 0) < 2:
        return "collecting_history"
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
    scale = FIELD_INFO[field][2]
    return {
        "buckets": [None if v is None else round(v * scale, 3) for v in vals],
        "min": fmt(field, min(real)) if real else DASH,
        "max": fmt(field, max(real)) if real else DASH,
        "points": used,
    }
