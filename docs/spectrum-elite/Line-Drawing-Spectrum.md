# Line Drawing in ZX Spectrum *Elite*

This document describes, in detail, how the ZX Spectrum version of *Elite* draws the
straight lines that make up its wireframe 3D graphics — ship silhouettes, the
compass, the space station, planet/sun circles, and so on. It covers the whole
path from "here are two points in screen space" down to the individual bytes
written into screen memory, based on a full disassembly of the game.

## 1. Screen memory layout

The ZX Spectrum's bitmap screen occupies `$4000`–`$57FF` (6144 bytes) and uses the
well-known "third-interleaved" addressing scheme rather than a simple linear
row-major layout. The screen is split into three horizontal thirds of 64 pixel
rows each:

- Third 0: `$4000`–`$47FF` (pixel rows 0–63)
- Third 1: `$4800`–`$4FFF` (pixel rows 64–127)
- Third 2: `$5000`–`$57FF` (pixel rows 128–191)

Within a third, a byte's address encodes the coordinates as
`0100 0TT LLL CCC CCCCC`, where `TT` selects the third (2 bits), `LLL` is the
pixel row *within* a character cell (0–7), `CCC` is the character row within
the third (0–7), and the trailing 5 bits are the byte column (0–31, i.e.
`X >> 3`). This is what makes moving one pixel down the screen a non-trivial
address change in most cases — only every 8th row is a simple `+1` to the high
byte; the rest of the time incrementing Y means jumping the low byte by
`0x20` (next character row) or, at a third boundary, recomputing the high byte
entirely.

The game also maintains an off-screen **buffer** the same size and shape,
addressed the same way but with bit 7 of the high byte set — i.e. the same
third/row/column bit layout, just relocated into high memory (`$C000`
upward). All line-drawing happens into this buffer first; the finished frame
is then copied to the real screen at `$4000` in one step (see §7). Toggling
between "compute a screen address" and "compute a buffer address" throughout
the renderer is done by patching a single bit in a self-modifying operand
(`set 7,h` / `res 7,h`, or the `(hl)` memory-operand equivalent) rather than
by branching, since the address arithmetic is otherwise identical either way.

## 2. Coordinate encoding

By the time a line reaches the drawing code, both endpoints have already been
through 3D rotation and perspective projection, and are expressed as
**printed coordinates**: a byte pair `(X, Y)` per point, where `H`=X, `L`=Y in
the `hl`/`de` register pairs passed around. These aren't plain 0–255/0–191
screen coordinates in the usual sense — they still carry sign information
from the projection stage, encoded so that:

- `X < 0x80` is one horizontal half of the printable area, `X >= 0x80` the
  other (checked via `cp 80h`);
- `Y < 0x40` is one vertical half, `Y >= 0x40` the other (checked via
  `cp 40h`).

This split point (`0x80` for X, `0x40` for Y) is used throughout the clipping
and address-computation code as a implicit "sign bit" test on an otherwise
plain byte value, letting a single `cp`+`jr c` do double duty as both a
range check and a sign check.

## 3. Entry point: `PrnLineInBuf_clip`

Every line drawn by the game — ship edges, the compass needle, orbit circles,
everything — funnels through `PrnLineInBuf_clip`. Its inputs are:

- `hl` — first point `(X1, Y1)`
- `de` — second point `(X2, Y2)`
- `c` — a 4-bit quadrant hint: bits 0–1 for point 1, bits 2–3 for point 2

It starts with two cheap trivial-reject checks (`x1=y2=0xFF` or `x2=y1=0xFF`,
values used elsewhere to mean "don't print this vertex"), then builds a
richer **quadrant code** for each point describing which of the screen's four
outer regions (if any) that point falls outside of:

```
0,b = 1  if X2 >= 0x80
1,b = 1  if Y2 >= 0x40
0,c = 1  if X1 >= 0x80
1,c = 1  if Y1 >= 0x40
```

(the incoming quadrant hint in `c` is merged in as a base value, then these
bits are added on top). Each point's 2-bit code is then run through
**`TablQuadrant`**, a 4-row lookup (`db 0,4,2,3 / 0,4,6,5 / 0,8,2,1 / 0,8,6,7`)
that maps the raw sign-quadrant bits onto one of the game's clip-region codes
(`0` = on-screen, `1`/`2`/`4`/`8` and combinations = off-screen in a specific
direction, used so that a later shift/OR can combine "which side is point 1
off on" with "which side is point 2 off on" into one number).

Three cases follow:

1. **Both points on-screen** (`b`'s quadrant code and `c`'s quadrant code are
   both 0): skip straight to drawing.
2. **One point on-screen, one off**: fall through to `PrnLine_OneCrdClip`,
   which clips the line against a single edge (see §6).
3. **Both points off-screen**: the two points' individual quadrant codes are
   combined (`b*8 + c`, offset and looked up in a second 16-row region of
   the same `TablQuadrant` table) to decide whether the line can *possibly*
   cross the screen at all. If the lookup says no, the whole line is
   discarded with no pixels drawn. If it says yes, `PrnLine_TwoCrdClip`
   clips against two edges before drawing.

## 4. Computing the deltas: `CalcVars4Line` / `CalcDeltaCrdLine`

Once it's established that (some portion of) the line needs to be drawn,
`CalcVars4Line` computes the classic Bresenham quantities from the two
endpoints: absolute `|dX|`, `|dY|`, which axis is the "major" one (the one
that changes every step), and the direction of travel on each axis (left/right,
up/down). All of this is packed into a single flags byte, `b`:

```
bit 7 = 1  dX doesn't fit in a byte (> 0xFF) -- shouldn't normally happen once clipped
bit 6 = 1  dY doesn't fit in a byte
bit 4 = 1  dX >= dY  (X is the major axis)
bit 3 = 1  X2 is left of X1
bit 2 = 1  Y2 is below Y1
bit 1 = sign of X2
bit 0 = sign of Y2
```

The minor axis's per-step increment is then computed by `CalcDeltaCrdLine`,
which delegates to `CalcDeltaCrdLine2` — a small binary long-division loop
that computes `minorDelta / majorDelta` as an 8-bit fixed-point fraction by
repeated shift-and-compare-and-subtract (non-restoring division), the
standard 8-bit trick for getting a Bresenham error-term increment without a
real division instruction. The result, `c`, is the amount added to a
fractional accumulator on every step of the major axis; when it overflows,
the minor axis takes a step too.

## 5. Finding the first pixel: `CalcFirstAdr4Line`

`CalcFirstAdr4Line` turns the starting point and the direction flags computed
above into a concrete starting address and pixel mask, doing the actual
third-interleaved address arithmetic described in §1. It works entirely in
the **shadow register set** — it `push`es the working values, `exx`s into the
alternate registers, does its computation there, and `exx`s back — so the
caller's own `bc`/`de` are left completely undisturbed; the real results
(starting address in `hl'`, pixel bitmask and step data in `d'`/`e'`, and a
row count in `b'`) only become visible to the caller after *it* also does an
`exx`.

The core of the routine recovers actual `X`/`Y` values from the sign-coded
deltas: `X = 0x7F ± dX` and `Y = 0x3F ± dY` (add if the corresponding sign bit
is clear, subtract if set) — reconstructing the ZX bitmap-column math from a
127/63-centered reference point rather than from 0. From there it splits `X`
into "byte column" (`X >> 3`) and "bit within byte" (`X & 7`, turned into an
actual one-hot pixel mask via a small shift loop), and `Y` into third,
character-row, and pixel-row-within-character-row via the standard
third-interleaved bit shuffle, finally OR-ing in the buffer/screen selector
bit at a self-modified operand (`loc_F115: or 0C0h`, patched elsewhere to
`0x40`/`0xC0` depending on whether the destination is the real screen or the
off-screen buffer).

## 6. Clipping: `PrnLine_OneCrdClip` and `PrnLine_TwoCrdClip`

When one or both endpoints fall outside the visible area, the game doesn't
compute a generic line/rectangle intersection, and it doesn't walk off-screen
pixels either. `PrnLine_OneCrdClip` starts at the on-screen end and only
shortens the length: a second `CalcVars4Line` between the view centre
(`8040h`) and the off-screen point, compared with the real line's fraction
(and refined with `CalcDeltaCrdLine` when needed), gives the number of steps
before the edge.

`PrnLine_TwoCrdClip` (both ends off) first decides which edge the line
enters through: with A = 1 (from the `TablQuadrant` reject table) from one
or two `CalcVars4Line` passes against `8040h`; with A = 2 from a small
decision tree on the two quadrant codes (H = 0..3, after possibly swapping
the two points), again checked with two `CalcVars4Line` passes. It may still
draw nothing (`loc_F040`). Otherwise it moves point2 onto that edge
(`loc_F042`: Y = 3Fh, X shifted by `Mult_C_hiAmulCadd80` or
`CalcDeltaCrdLine`; `loc_F080`: X = 7Fh, Y shifted), flipping its sign bit if
the shift crossed the centre, and finishes like the one-end case
(`CalcFirstAdr4Line`, `PrnLine_OneCrdClip`). `VarForClipLine1`/`2` hold the
packed (B, C) results between passes. The Neon port is literal and
pixel-exact (`x-elite-zx/Lines2Clip/`).

## 7. Drawing the pixels: the four stepping routines

Once a starting address, pixel mask, and per-step deltas are known, the
actual pixel-by-pixel walk is done by one of four near-identical routines,
selected according to which axis is major and which direction the line runs:

- `PrnLineDown2Up_vert` / `PrnLineDown2Up_hor`
- `PrnLineUp2Down_vert` / `PrnLineUp2Down_hor`

("vert"/"hor" refers to whether Y or X is the major, once-per-step axis; "Up2Down"/"Down2Up"
to whether the line is being walked with Y increasing or decreasing.) The
choice between these four, and the choice of `inc`/`dec` on the stepping
axis within each, is made not by a runtime branch but by **patching opcode
bytes directly into the routines' own code** before the loop starts —
`PrnLineInBuf_clip` computes which case applies from the direction flags and
pokes the literal byte `0x2C` (`inc l`) or `0x2D` (`dec l`) into the
appropriate slot (there are eight such poke sites across the four routines,
one per direction case), then jumps into whichever routine matches. This
avoids a conditional branch inside the hot per-pixel loop entirely — the
loop's own body is different machine code depending on direction, decided
once, before the loop starts.

Each iteration of a stepping routine:

1. Reads the current byte, ORs in the pixel bit (`c`), writes it back.
2. Decrements the line-length counter `d`; returns once it reaches zero.
3. Adds the fractional increment (`e`) to a running fractional accumulator;
   if that overflows, rotates the pixel bit (`rrc c`) one position and, if
   *that* carries out, jumps to the boundary-crossing code below instead of
   continuing in the same byte — i.e. the minor axis has taken a step,
   crossing into the next byte column or row.

**Boundary crossing** ("group of 8"): because of the third-interleaved
layout, advancing one pixel row is *not* a uniform `+1`/`-1` to a linear
address. Most of the time (within a single character cell) it's `L +/- 0x20`.
But every 8th row, the routines instead reload `b=8` and adjust the high byte
by `+/-7` and the low byte by `-/+0x20`, with a further carry-driven `-b`
correction to the high byte if that 8-row group also crosses a third
boundary. This is the standard ZX bitmap "next scanline" logic, appearing
identically in all four stepping routines (mirrored for their respective
directions).

## 8. Persistence: how drawn content survives to the next frame

The off-screen buffer described in §1 is not simply zeroed between frames.
`ClearScrBuffer` — called at the start of every frame before new geometry is
drawn into the buffer — fills it with a carefully chosen repeating byte
pattern rather than plain zero, and that pattern **already contains the
screen border**: a full horizontal line (solid across the middle columns,
blank at the two edge columns) at both the top and the bottom of the 3D
viewport, and a single vertical pixel down each of the two edge columns for
every row in between. Because this exact pattern is written fresh every
single frame as a side effect of "clearing" the buffer, the border never has
to be separately preserved or redrawn — it's simply regenerated as part of
clearing, then carried along automatically when the finished buffer is
copied to the real screen (`CopyBuf2Screen`, which — like the drawing code
itself — copies only the two thirds of the screen that make up the 3D
viewport, leaving the third third, where the cockpit panel lives, untouched
between frames).
