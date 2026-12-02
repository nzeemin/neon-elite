# Circle Drawing in ZX Spectrum 128K Elite

This document describes how the original Z80 disassembly (`elite.asm`)
draws circles — used both for system markers on the Short Range/Galactic map
and for the sun/planet discs in the 3D flight view. It is a description of the
**original Spectrum code**; the Neon port and how it maps onto it is
described in the last section.

## Where circles are used

Two call sites feed the same shared engine:

- **`PrintCircleMap`** — draws the small outline circle marking a system on
  the Short Range Chart, centred on the map cursor. Always unfilled.
- **`PrnSunPlanet`** (via `CalcPrnCrdSun`) — draws the sun or a planet as a
  filled or outlined disc in the 3D flight view, with the apparent radius and
  screen position computed from the ship-relative 3D coordinates.
- **`PrnExplodeObj`** also reuses `PrnCircle_Fill` for explosion effects.

## Data model

All state is held in a small set of global variables, filled in by the caller
before the shared drawing engine runs:

| Variable | Meaning |
|---|---|
| `CircleCrdX`, `CircleCrdY` | Screen-space centre of the circle (bytes) |
| `CircleCrdXlow/med/high`, `CircleCrdYlow/med/high`, `CircleCrdZlow/med/high` | 24-bit fixed-point ship-relative 3D coordinates, used only by the flight-view path (`CalcPrnCrdSun`) to derive `CircleCrdX/Y` and the apparent radius via a simple front/rear/left/right-view projection |
| `CircleRadius` | Radius in pixels |
| `CircleFlg` | 4 flag bits (see below) |
| `FillCircle` | `0` = outline only, `1` = filled disc |

`CircleFlg` bits, read by `PrnCircle_Clip`:

```
bit 0:  0 = X offset negative, 1 = X offset positive
bit 1:  0 = Y offset negative, 1 = Y offset positive
bit 2:  whether the X extent needs clipping against the viewport edge
bit 3:  whether the Y extent needs clipping against the viewport edge
```

(The Neon port's `CircleFlg`/`CircleCrdX`/`CircleCrdY`/`CircleRadius` carry
the same names and the same bit semantics 1:1.)

## Entry points and dispatch

```
PrnCircle_Fill:                  PrnCircle_NoFill:
  radius < 9 -> return early       radius < 9 -> return early
  FillCircle = 0                   FillCircle = 1
  \_______________  ______________/
                  \/
            PrnCircle_Clip
                  |
      compute screen centre (CircleCrdX_prn/Y_prn)
      from CircleCrdX/Y + the sign bits in CircleFlg,
      decide whether X and/or Y clipping is required
                  |
      dispatch to one of 6 specialised half-circle
      routines, split by edge-clipping need and by
      up/down half:
        half_NoClip_Up   / half_NoClip_Down
        half_lClip_Up    / half_lClip_Down   (left-edge clip)
        half_rClip_Up    / half_rClip_Down   (right-edge clip)
```

Circles smaller than radius 9 are rejected outright by `PrnCircle_Fill`/
`PrnCircle_NoFill` — anything that small is presumably drawn elsewhere as a
fixed small sprite (a single "dot", not worth running the general algorithm
for).

Splitting into an **up half** and a **down half** (rather than the more usual
4-way or 8-way symmetric midpoint-circle sweep) lets each half run as a
simple top-to-bottom scan with no separate quadrant-mirroring logic — the
routine just walks scanlines away from the centre row in one direction,
plotting a symmetric left/right pixel pair on each row, until it runs off the
circle's vertical extent or (if the clipped variant) the viewport edge.

## The midpoint/Bresenham stepping

Each half routine keeps the running error term and step deltas in the
**alternate register set** (`hl'`, `bc'`, `e'`), reached via `exx`. This
frees the primary registers entirely for screen addressing (row pointer,
pixel byte, left/right column) without spilling any circle-stepping state to
memory — a standard Z80 technique for keeping a tight inner loop free of
memory traffic.

The stepping itself is the classic midpoint-circle recurrence: the error term
accumulates the "y-step" contribution every row, and periodically (when it
crosses zero) also applies an "x-step" contribution that widens or narrows
the left/right pixel pair for the next row(s). This is exactly mirrored in
the Neon port's `halfNoClipNoFill` (the R5/`NoClipE`/`NoClipC` registers there
are the direct PDP-11 equivalents of `hl'`/`e'`/`bc'`).

## The span-fill trick (filled circles only)

For filled discs, each scanline needs a run of set bits between the left and
right edge, not just two endpoint pixels. Doing this with a counted loop
would be slow for wide rows near the circle's equator, so the original code
uses a well-known Z80 speed trick: **abusing `PUSH AF` as a 2-byte-per-
instruction memory filler, entered by a self-modified relative jump.**

Roughly:

1. Compute how many bytes of screen memory the span covers on this row.
2. Turn that byte count into an offset and **patch the operand byte of a
   `JR $` instruction in place** (`ld (loc_8151+1), a`) so it will jump into
   the middle of a run of sixteen back-to-back `PUSH AF` instructions —
   landing exactly far enough in that only the remaining `PUSH AF`s execute
   to fill the needed number of bytes.
3. Temporarily repoint `SP` at the *destination* screen address (`ld sp, hl`)
   so each `PUSH AF` writes straight into screen memory instead of a real
   stack, decrementing "SP" (the screen pointer) by 2 per push.
4. Jump into the patched offset; the cascade of pushes fills the row; `SP` is
   restored to the real stack afterward.

This trades code size (16 `push af` opcodes sitting there unused most of the
time) for raw fill speed — there's no loop-counter overhead, no per-iteration
branch, just straight-line pushes. It's one of the more famous idioms in
1980s Z80 graphics code, and Elite's circle filler is a well-known example of
it in the wild.

## Sharing one routine between the map and the 3D engine screen

`PrintCircleMap` calls the shared circle engine for the local map, and also
prepares it to be reused immediately afterward by the 3D flight-view sun/
planet renderer, **without duplicating the drawing code** — by patching a
set of small constants baked into the routine as immediate operands:

```
byte_7C4A:        db 20h          ; patch count = 32 bytes
Data4CircleMap:   db 60h,60h,80h,80h,80h,80h,7Fh,1Fh, ...   ; 32 bytes
Data4CircleEngine:db 40h,40h,78h,78h,78h,88h,78h,77h, ...   ; 32 bytes
AdrProcCircle:    dw loc_7D1A+1, loc_7D33+1, loc_7D39+1, ...  ; 32 addresses
```

`PrintCircleMap` first points `SP` at `AdrProcCircle` (the 32 destination
addresses) and `HL` at `Data4CircleMap`, then loops `pop de` / `ldi` 32 times
— each iteration pops one destination address off the fake "stack" and
copies one byte from the data table to it. This patches 32 individual
immediate-operand bytes scattered through the shared drawing code, calls
`PrnCircle_NoFill` to draw the map marker, then **immediately repeats the
same patch loop using `Data4CircleEngine` instead**, repointing those same 32
bytes to the 3D engine's viewport constants before returning — so a later
call to `PrnCircle_Fill` from the flight-view sun/planet code draws correctly
sized/positioned discs for that screen instead.

Looking at the actual patched values (screen-coordinate-sized numbers like
`0x60`, `0x80`, `0x7F`, `0x40`, `0x78`), these are **viewport clipping-
boundary and dimension constants** — the local map occupies a smaller
sub-window than the full 3D engine view, so the same clipping comparisons
inside the Bresenham loop need different boundary values depending on which
screen is active. It is not a blend-mode (OR vs XOR) switch — every circle in
this engine is plotted with a plain `OR` into screen memory, consistently,
regardless of which of the two constant sets is currently patched in.

## Clip path dispatch (`PrnCircle_Clip` tail)

Before any drawing, `PrnCircle_Clip` classifies the circle against the view
(map rows 24..190, 3D view rows 0..127; side edges at x = 8 and 247).
`b`/`c` are the centre's distance from the view centre (`78h`/`40h` biased),
`d` the radius. All tests are 8-bit with Z80 wrap and carry; the squared
terms use `SqrDEA` (16-bit). Paths:

| Case | Z80 entry | Drawing |
|------|-----------|---------|
| Fully inside | `half_NoClip_Up/Down` | two-sided outline loop |
| Crosses both side edges only | `loc_7E1E` / `sub_7E14` | `CalcCatet` finds the edge row, `half_rClip_NoFill` walks the edge part, then jumps into the two-sided loop (`loc_878F`/`loc_87D1`) |
| Crosses one side edge | `sub_7EAE` / `loc_7EB8` | `CalcAddr_rClip`/`_lClip` park one point on the edge; `half_rClip`/`half_lClip_NoFill` plot one side until the counter reaches `A'` |
| Crosses top/bottom edge only | `sub_7F5F` | start on the edge row at the chord ends, run the ordinary loop away from the edge |
| Top/bottom + both sides | `sub_7E60` / `loc_7E6A` | start on the edge row (`Fill_Up`/`Fill_Down` pick the direction), then like both-sides |
| Top/bottom + one side (corner) | `sub_7ED8` / `loc_7EE2` | edge row chord end on one side, other point parked on the side edge |

The `sub_*` entries are taken when the centre is beyond the edge (`b`/`c`
re-biased first, `A' = 0`), the `loc_*` ones when it is inside (`A' = b - 77h`).
`A'` (and, for `loc_7EE2`/`sub_7ED8`, its carry) travels to the plotting loop
in `AF'` — `ex af,af'` is part of the algorithm, not just a scratch save.

## The Neon port

The Neon circle code in `ELCOD2.MAC` is a literal port of the above for the
no-fill case, verified pixel for pixel against Emu80 captures
(`x-elite-zx/Circles/`, 14 clip cases; `x-elite-zx/HyperJump/`, 66 tunnel
frames; the local-map marker):

- Z80 labels keep their address as the name: `loc_7E1E` -> `L7E1E`,
  `sub_7EAE` -> `sub7EAE`, `half_rClip_NoFill` -> `ClipRHalf`,
  `half_lClip_NoFill` -> `ClipLHalf`, `CalcAddr_rClip` -> `CalcAddrrClip`.
- `hl'` / `bc'` / `e'` = `R5` / `NoClipC` / `NoClipE`. The 8-bit
  `inc c` / `inc e` are `INCB`, so the counters wrap like the Z80.
- `AF'` is modelled by `ZC_Ap` (the value) and `ZC_F2` (its carry);
  `SwapAF` stores the new pair and returns the old carry in `ZC_Cin`.
- The map/engine patching is `PatchCircleProc` with Neon-specific tables
  (row limits `CircleYtop`/`CircleYbot`, edge columns `ZC_LCol2`/`ZC_RCol2`,
  `ZC_RX`, and the `L803A` operand) instead of the Z80's 32 byte sites.
- Not ported yet: the filled variants (`PrnCircle_Fill`, `Fill_Up`/
  `Fill_Down` fill branches, `PrnCircle_Clip_2/_3`, `CalcAddr_*_2`).
