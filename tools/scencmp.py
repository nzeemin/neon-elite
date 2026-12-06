"""Picture comparison for scenario tests (see docs/Scenario-Tests.md)."""
from PIL import Image

X0, Y0, X1, Y1 = 9, 1, 246, 126      # view box inside the ZX 256x192 crop
# PNG position of game pixel (0, 0) in a debugger screenshot (832x600,
# 2x2 PNG pixels per Neon pixel; window columns are 16 px):
# x = 2 * (16 * WINLFT + 4 * VIEWX), y = 2 * (WINTOP + VIEWY)
# (ELBOOT.MAC, ELCOD1.MAC).
NEON_X0 = 2 * (16 * 5 + 4 * 2)
NEON_Y0 = 2 * (36 + 20)


def neon_pts(path, x0=284, y0=66, x1=794):
    im = Image.open(path).convert('RGB')
    P = set()
    for py in range(y0, 600):
        for px in range(x0, x1):
            r, g, b = im.getpixel((px, py))
            if g > 100:   # ship lines are cyan/green; background pure blue
                P.add(((px - x0) // 2, (py - y0) // 2))
    return P


def neon_view(path):
    N = neon_pts(path, x0=NEON_X0, y0=NEON_Y0, x1=NEON_X0 + 512)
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


# ---- HUD (cockpit, rows 128-191) -------------------------------------------
# Colour classes: 0 background, 1 white/cyan, 2 red/magenta, 3 yellow (no Neon
# colour yet). Compared per pixel, outside HUD_MASKS (the moving parts not
# ported yet) and the scenario's own hud_mask_rect lines.
HUD_Y0, HUD_Y1 = 128, 191
# (x0, y0, x1, y1) in ZX pixels, inclusive; drop one when its part is ported
HUD_MASKS = [
    (24, 129, 63, 191),     # left bars FS AS FU CT LT AL + missiles (UpdateAllIndicators, PrintMissiles)
    (192, 129, 231, 191),   # right bars SP RL DC + energy 1-4 (UpdateAllIndicators)
    (64, 133, 82, 154),     # condition disk (PrintIndDanger)
    (168, 133, 191, 157),   # compass (PrintCompass)
    (174, 172, 191, 191),   # space station "S" (SetIndStation)
]


def _zx_class(c):
    r, g, b = c[:3]
    if r > 150 and g > 150 and b > 150:
        return 1
    if r > 150 and g > 150:
        return 3
    if r > 150:
        return 2
    return 0


def _neon_class(c):
    r, g, b = c[:3]
    if g > 100:
        return 1
    if r > 100:
        return 2
    return 0


COMPASS_MASK = (168, 133, 191, 157)


def hud_compare(neon_png, zx_png, rects=(), unmask=()):
    """Return the list of (x, y, zx_class, neon_class) that differ.
    unmask: HUD_MASKS entries to compare after all (parts the step draws)."""
    zx = Image.open(zx_png).convert('RGB')
    ne = Image.open(neon_png).convert('RGB')
    masks = [m for m in HUD_MASKS if m not in unmask] + list(rects)
    d = []
    for y in range(HUD_Y0, HUD_Y1 + 1):
        for x in range(256):
            if any(in_rect((x, y), r) for r in masks):
                continue
            a = _zx_class(zx.getpixel((x, y)))
            b = _neon_class(ne.getpixel((NEON_X0 + 2 * x, NEON_Y0 + 2 * y)))
            if a != b:
                d.append((x, y, a, b))
    return d
