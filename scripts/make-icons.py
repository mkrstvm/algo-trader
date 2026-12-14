"""Draw the app icons (no image libraries): marigold rising bars on ink. Writes PNGs to
apps/web/public. Usage: python3 scripts/make-icons.py"""

import struct
import zlib
from pathlib import Path

INK = (0x0F, 0x1A, 0x24)
MARIGOLD = (0xF2, 0xA9, 0x3B)
PAPER = (0xE8, 0xE4, 0xDA)
OUT = Path(__file__).resolve().parents[1] / "apps" / "web" / "public"


def draw(size: int) -> bytes:
    px = [[INK] * size for _ in range(size)]
    # Four bars rising left to right inside the central 60% (safe for maskable icons).
    left, right, bottom = int(size * 0.24), int(size * 0.76), int(size * 0.72)
    n, gap = 4, int(size * 0.04)
    width = (right - left - gap * (n - 1)) // n
    heights = [0.18, 0.30, 0.24, 0.42]
    for i, h in enumerate(heights):
        x0 = left + i * (width + gap)
        top = bottom - int(size * h)
        colour = MARIGOLD if i == n - 1 else PAPER
        for y in range(top, bottom):
            for x in range(x0, x0 + width):
                px[y][x] = colour
    # Baseline rule.
    for y in range(bottom + gap // 2, bottom + gap // 2 + max(2, size // 96)):
        for x in range(left, right):
            px[y][x] = PAPER
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in px)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


for name, size in (("icon-192.png", 192), ("icon-512.png", 512), ("apple-touch-icon.png", 180)):
    (OUT / name).write_bytes(draw(size))
    print("wrote", name)
