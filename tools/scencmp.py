"""Picture comparison for scenario tests (see docs/Scenario-Tests.md)."""
from PIL import Image

X0, Y0, X1, Y1 = 9, 1, 246, 126      # view box inside the ZX 256x192 crop


def neon_pts(path, x0=284, y0=66, x1=794):
    im = Image.open(path).convert('RGB')
    P = set()
    for py in range(y0, 478):
        for px in range(x0, x1):
            r, g, b = im.getpixel((px, py))
            if g > 100:   # ship lines are cyan/green; background pure blue
                P.add(((px - x0) // 2, (py - y0) // 2))
    return P


def neon_view(path):
    N = {(x, y - 7) for x, y in neon_pts(path, x0=320, x1=832)}
    return {p for p in N if Y0 <= p[1] <= Y1 and X0 <= p[0] <= X1}


def zx_view(path):
    im = Image.open(path).convert('RGB')
    return {(x, y) for y in range(Y0, Y1 + 1) for x in range(X0, X1 + 1)
            if im.getpixel((x, y))[0] > 150}


def in_rect(p, r):
    return r[0] <= p[0] <= r[2] and r[1] <= p[1] <= r[3]


def compare_frame(neon_png, zx_png, mask_zx=None, rects=()):
    """Return (extra, missing): Neon-only / ZX-only pixel lists."""
    R = zx_view(zx_png)
    if mask_zx is not None:
        R ^= mask_zx
    N = neon_view(neon_png)
    for r in rects:
        R = {p for p in R if not in_rect(p, r)}
        N = {p for p in N if not in_rect(p, r)}
    return sorted(N - R), sorted(R - N)
