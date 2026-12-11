#!/usr/bin/env python3
"""Render text evidence into a plain PNG without any third-party library."""
import sys, zlib, struct

def text_bitmap(lines, width=960):
    lh, ch = 18, 8
    h = lh * (len(lines) + 2)
    rows = bytearray(width * h * 3)
    for li, line in enumerate(lines):
        y0 = lh * (li + 1)
        for ci, ch_ in enumerate(line[: width // ch]):
            x0 = ci * ch
            for px in range(5):
                for py in range(2):
                    o = ((y0 + py + 6) * width + x0 + px + 1) * 3
                    rows[o:o+3] = b"\x10\x10\x10"
    return bytes(rows), width, h

def png(path, lines):
    raw, w, h = text_bitmap(lines)
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = b"".join(b"\x00" + raw[y*w*3:(y+1)*w*3] for y in range(h))
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(idat)) + chunk(b"IEND", b"")
    open(path, "wb").write(data)

if __name__ == "__main__":
    out, arg = sys.argv[1], sys.argv[2]
    text = open(arg[1:], "r", errors="replace").read() if arg.startswith("@") else arg
    png(out, text.splitlines() or ["(empty)"])
    print(out)
