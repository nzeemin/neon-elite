"""Convert a PNG into raw Neon 2bpp screen data.

Usage: python tools/png2raw.py [in.png] [out.raw]
       (defaults: neon-cockpit.png -> ELHUD.raw, both in the repo root)

Neon screen layout (see CLAUDE.md, Architecture): 2 bits per pixel,
8 pixels per word, pixel 0 (leftmost) in bits 0-1; a row of 256 pixels is
32 words = 64 bytes (SCRSTRD). Words are stored little-endian, rows top to
bottom, so the file can be copied word by word to SCRTOP + Y*SCRSTRD.
The image width must be a multiple of 8.

Colour mapping: RGB -> 2-bit colour index (edit COLOURS for another palette).
Colour 1 is what the game draws its lines with (052525 = 8 pixels of 1).
"""
import os
import sys
from PIL import Image

COLOURS = {
    (0, 0, 0): 0,          # black: background
    (198, 198, 198): 1,    # white: lines, text, gauge bars
    (198, 0, 0): 2,        # red: gauge backgrounds
}

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def convert(src, dst):
    im = Image.open(src).convert('RGB')
    w, h = im.size
    if w % 8:
        raise SystemExit('%s: width %d is not a multiple of 8' % (src, w))
    px = im.load()
    out = bytearray()
    unknown = {}
    for y in range(h):
        for x0 in range(0, w, 8):
            word = 0
            for i in range(8):
                rgb = px[x0 + i, y]
                c = COLOURS.get(rgb)
                if c is None:
                    unknown[rgb] = unknown.get(rgb, 0) + 1
                    c = 0
                word |= c << (2 * i)
            out += bytes((word & 0xFF, word >> 8))
    if unknown:
        raise SystemExit('%s: colours not in COLOURS (pixel counts): %s' % (src, unknown))
    with open(dst, 'wb') as f:
        f.write(out)
    print('%s: %dx%d -> %s, %d bytes (%d words per row)' % (
        os.path.basename(src), w, h, os.path.basename(dst), len(out), w // 8))


if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'neon-cockpit.png')
    dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'ELHUD.raw')
    convert(src, dst)
