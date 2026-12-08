#!/usr/bin/env python3
"""Generate the app icon PNGs (no dependencies). Usage: make_icon.py OUTDIR"""
import math
import os
import struct
import sys
import zlib

SIZES = [86, 108, 128, 172]


def png(path, w, h, rgba):
    raw = b"".join(b"\x00" + bytes(rgba[y * w * 4:(y + 1) * w * 4]) for y in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


def rounded_box(px, py, cx, cy, hw, hh, r):
    dx = abs(px - cx) - (hw - r)
    dy = abs(py - cy) - (hh - r)
    out = math.hypot(max(dx, 0), max(dy, 0))
    return out + min(max(dx, dy), 0) - r            # signed distance



    return [d * (1 - a) + s * a for d, s in zip(dst, src)]



def in_triangle(u, v, a, b, c):
    def s(p, q, r):
        return (p[0] - r[0]) * (q[1] - r[1]) - (q[0] - r[0]) * (p[1] - r[1])
    d1, d2, d3 = s((u, v), a, b), s((u, v), b, c), s((u, v), c, a)
    neg = d1 < 0 or d2 < 0 or d3 < 0
    pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (neg and pos)


def shade(u, v):
    """Colour at normalised coords u, v in [0, 1]: blue disc, white sail, three bars."""
    col = [0, 0, 0]
    alpha = 0.0
    if math.hypot(u - 0.5, v - 0.5) - 0.48 < 0:
        t = v
        col = [10 + 20 * t, 90 + 50 * t, 150 + 60 * t]
        alpha = 1.0
        # mast
        if abs(u - 0.50) < 0.012 and 0.18 < v < 0.66:
            col = [235, 240, 245]
        # main sail and jib
        if in_triangle(u, v, (0.53, 0.20), (0.53, 0.62), (0.78, 0.62)):
            col = [250, 250, 250]
        if in_triangle(u, v, (0.47, 0.26), (0.47, 0.62), (0.28, 0.62)):
            col = [210, 225, 240]
        # hull
        if rounded_box(u, v, 0.52, 0.67, 0.25, 0.025, 0.02) < 0 and v < 0.69:
            col = [250, 190, 60]
        # bars (a reading)
        for x0, h in ((0.36, 0.06), (0.50, 0.10), (0.64, 0.08)):
            if rounded_box(u, v, x0, 0.84 - h / 2, 0.045, h / 2, 0.01) < 0:
                col = [250, 190, 60]
    return col, alpha
def render(size):
    ss = 4
    out = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            acc = [0.0, 0.0, 0.0]
            a_acc = 0.0
            for sy in range(ss):
                for sx in range(ss):
                    u = (x + (sx + 0.5) / ss) / size
                    v = (y + (sy + 0.5) / ss) / size
                    c, a = shade(u, v)
                    acc = [p + q * a for p, q in zip(acc, c)]
                    a_acc += a
            n = ss * ss
            i = (y * size + x) * 4
            if a_acc > 0:
                out[i:i + 3] = bytes(int(min(255, c / a_acc)) for c in acc)
            out[i + 3] = int(255 * a_acc / n)
    return out


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else "icons"
    for s in SIZES:
        d = os.path.join(outdir, "%dx%d" % (s, s))
        os.makedirs(d, exist_ok=True)
        png(os.path.join(d, "harbour-ruuvi-sensors.png"), s, s, render(s))


if __name__ == "__main__":
    main()
