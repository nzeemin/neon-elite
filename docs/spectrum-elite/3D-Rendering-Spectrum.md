# 3D Rendering and Rotation in ZX Spectrum *Elite*

This document describes, in detail, how the ZX Spectrum version of *Elite*
takes a 3D object's stored geometry and orientation and turns it into a
wireframe drawing on screen — the rotation matrix, per-vertex and per-normal
transforms, backface culling, and perspective projection. It is based on a
full disassembly of the game.

## 1. Object data format

Every ship, station, and other 3D object is described by a fixed data block:
a 23-byte header, followed by a vertex table, an edge table, and a normal
table (each addressed via a byte offset stored in the header).

**Header** fields include the vertex/edge/normal counts, the byte-offsets to
each of those three tables (relative to the object's own base address), a
"geometric size" distance beyond which the object collapses to a single
point, a collision-radius, and a couple of gameplay fields (cargo bay
presence, laser-fire chance, top speed/energy, bounty, rating points).

**Vertex record** (6 bytes): `|X|, |Y|, |Z|` as unsigned magnitudes, one
byte whose top 3 bits are the sign of X/Y/Z and whose bottom 5 bits are a
distance-cull threshold (a value of `0x1F` in those 5 bits means "always
compute this vertex, regardless of distance"), and two more bytes naming the
indices of the two faces (normals) that meet at this vertex.

**Edge record** (4 bytes): a distance-cull byte (same convention as above),
the indices of its two endpoint vertices, and a byte packing two face
indices into its high/low nibbles (the two faces the edge borders).

**Normal record** (4 bytes): `|X|, |Y|, |Z|` magnitudes plus a sign/cull
byte, same layout as a vertex record minus the two face-index bytes.

An object's current world position and orientation are *not* part of this
static data block — they live in a separate, per-instance "object slot"
(one per ship/object currently in play), which also holds the object's
speed, distance-to-collision tracking, and various status flags. The slot
stores orientation as **three vectors** (nine bytes: three 2-byte
sign-magnitude values per vector) rather than as Euler angles — effectively
two rows of a 3×3 rotation matrix plus redundancy used for renormalization
(see §7).

## 2. Building the rotation matrix: `CalcMatrixRotate`

Before anything is rotated, `CalcMatrixRotate` builds a working 3×3 rotation
matrix (`MatrixRotate`) from the object's stored orientation vectors. Each
matrix element is a **cross-multiplication of two pairs of the stored
orientation components** — e.g. one element is computed from
`(ix+0Ch)*(ix+14h) - (ix+0Eh)*(ix+12h)`-style combinations — using the same
approximate table-based multiplication described in §8 (`Mult_HL_B_C`), with
explicit sign-XOR tracking rather than relying on two's-complement
arithmetic. The result populates all nine matrix element bytes plus a few
extra slots (`MatrixRotate+1`, `+3`, etc.) that later routines read directly
by row.

## 3. Backface culling: `CalcVisibleVerges`

With the matrix built, `CalcVisibleVerges` computes, for every normal in the
object's normal table, whether the face it represents is pointing toward or
away from the viewer, and records a simple `0`/`1` flag per normal in the
`VergesVisible` array.

For each normal:

1. Skip it (record garbage/leave stale) if its distance-cull value exceeds
   `DistanceToObj`, unless the cull byte is exactly `0x1F` (always visible).
2. Rotate the normal by the current matrix, one axis at a time, via
   `RotateCrdN_Normal` (in turn calling `RotateCrdN`, described in §4) — each
   call also returns the **sum of the rotated normal component and the
   object's own world-position component** on that axis (`AddNormalCrdX/Y/Z`),
   in addition to the purely-rotated normal itself (`NormalCrdX/Y/Z`).
3. Take the **dot product** of those two 3-vectors — `(position+normal)` and
   `normal` itself — via `ScalarMultVectors16_8`.
4. The sign of that dot product decides visibility: if the top bit of the
   result is set (checked via `sla h` and testing the carry it produces),
   the face is recorded as visible; otherwise it's invisible. This is the
   standard "does the surface normal point toward the camera" backface test,
   just computed in sign-magnitude form rather than two's complement.

`ScalarMultVectors16_8` computes each of the three per-axis products via
`Mult_HL_EC_A` (again built on the squares-table trick), then combines all
three sign-magnitude partial sums via `AddSign_HL_DE`, which implements
proper signed addition on this sign-magnitude representation: XOR the signs
to detect same-sign vs. opposite-sign addition, then either add the
magnitudes directly or subtract the smaller from the larger and take the
sign of the larger.

## 4. Rotating a single coordinate: `RotateCrdN`

`RotateCrdN` is the workhorse called (directly or via `RotateCrdN_Normal`,
which wraps it and additionally adds in the object's world position) once
per output axis, for every vertex and every normal that needs transforming.
It computes one row of the classic
`out = row·X + row·Y + row·Z` rotation-matrix multiply:

- Three products, each between one component of the input vector and one
  element of the current matrix row, computed via `Mult_A_hiB_C`
  (`((b+c)/2)² − ((b-c)/2)²`, the same squares-table approximation used
  throughout — see §8), with sign tracked separately via XOR of the two
  operands' sign bits.
- The three signed partial products are summed via repeated calls to
  `AddSign_L_E` (a single-byte-precision sibling of `AddSign_HL_DE`).
- As a side effect, each of the three per-term products is also stashed into
  a scratch area at `MatrixRotate+0x12` onward — reused by a handful of
  other routines that need the same intermediate products without
  recomputing them.

`RotateCrdN_Vertex` is a small variant used specifically for near objects
(distance-to-object below 4 units): before rotating, the raw vertex
magnitudes are pre-shifted left as far as they can go without overflowing (a
"visible increase factor" computed by counting leading zero bits, see §6),
so that close-up objects retain precision instead of drawing as a tiny
cluster of nearly-identical rotated coordinates.

## 5. Per-vertex pipeline: `MakeTablPrnCrdVertex` / `CalcPrnCrdVertex` / `RotateCrdVertex`

Before any lines are drawn, every vertex the object could possibly need is
rotated and projected once, and the result cached, via
`MakeTablPrnCrdVertex`:

1. **Cheap skip**: a vertex is skipped entirely (no rotation/projection
   done) unless at least one of its two adjacent faces (looked up via
   `TestVergesVisible`, §3's `VergesVisible` flags, with the standard
   "check the first face, fall back to the second if the first is
   invisible" logic) is currently visible. This means the expensive
   per-vertex rotation math below only ever runs for vertices that actually
   matter for this frame.
2. **`RotateCrdVertex`** rotates the vertex's three coordinates through the
   matrix (`RotateCrdN`, once per axis) — with one further optimization:
   `VisiblePrevVertex` lets a vertex whose raw `|X|,|Y|,|Z|,sign` bytes are
   *identical* to the previous vertex just processed skip re-rotating from
   scratch and instead reuse the previous result via `RotateCrdN_equ_Prev`
   (some ships share duplicate vertex positions across different parts of
   their geometry).
3. **`CalcPrnCrdVertex`** takes the rotated, object-local coordinate and adds
   the object's own world-position coordinate on each axis
   (`AddCrdNobj_CrdNvertex`), producing a coordinate relative to the
   player/viewpoint. It then performs the actual **perspective projection**:
   a genuine division (`Div_C_DEc_HLa`, a 9-iteration shift-and-subtract
   binary long division, not another table approximation) of X/Z and Y/Z,
   selecting one of two divide-and-offset formulas depending on which of
   the four view screens (front/rear vs. left/right) is currently active.
4. The resulting printed `(X,Y)` coordinate and a sign/visibility byte are
   cached into `TablCrdPrnVertex`, a flat array indexed by vertex number (3
   bytes per entry: 2 coordinate bytes + 1 sign/visibility byte, the latter
   readable later via `GetPrnCrdVertex`'s "bit 7 set = don't print this
   vertex" convention — set when a vertex's projected position or depth
   makes it invalid to draw, e.g. behind the camera).

## 6. Handling very close objects

`CalcPrnCrdVertex` starts by checking `DistanceToObj`: if it's below 4, the
object is close enough that the standard fixed-precision rotation would lose
too much accuracy, so it first computes a `VertexIncFactor` — the number of
left-shifts a vertex's raw (unrotated) coordinates can tolerate before any
bit would be shifted out of a byte — and pre-scales the vertex by that
amount before handing it to the near-object variant of the rotation code
(`RotateCrdN_Vertex`). Beyond that distance, or once the shift factor hits
zero, it falls back to the standard path (`RotateCrdVertex`).

## 7. Keeping the axes orthogonal: `CorrAxirY_SKO` / `CorrAxisVector`

Because the object's orientation is accumulated frame-by-frame by repeatedly
composing small incremental rotations (see the game's per-frame rotation
application, which adjusts the stored orientation vectors directly rather
than reconstructing them from angles each time), small arithmetic errors
gradually accumulate and the stored axis vectors slowly drift out of being
perpendicular and unit-length. Two corrective routines run after every
rotation update: `CorrAxirY_SKO` re-derives the Y axis vector to be exactly
perpendicular to the (already-updated) X axis, and `CorrAxisVector`
renormalizes a vector's length back toward 1 using the same squares-table
machinery used everywhere else in this pipeline (via `Sqr_HL_wordAdrIX`,
`Sqrt_H_HL`, and `CaclNormalVector`, which divides each component by the
computed length). Both are called on the object's orientation vectors after
every incremental rotation, before the matrix is rebuilt for that frame.

## 8. Drawing the visible edges: `PrintObject`

With every needed vertex's printed coordinate cached, `PrintObject` walks
the object's edge table once, four bytes at a time:

1. Skip the edge if its distance-cull value says it's too far away to
   bother with (again, `0x1F` bypasses this check).
2. Skip the edge if `TestVergesVisible` says neither of its two bordering
   faces is currently visible.
3. Otherwise, fetch both endpoint vertices' cached printed coordinates and
   sign bytes via `GetPrnCrdVertex` — skipping the edge if either endpoint
   turns out to be non-printable (e.g. one end is behind the camera) — pack
   the two vertices' sign bits into a combined quadrant code, and hand the
   two printed coordinate pairs off to the line-drawing routine
   (`PrnLineInBuf_clip`) to actually rasterize the edge.

Because visibility is tested per-edge against the *same* `VergesVisible`
flags computed once per frame in §3, an edge between two faces where at
least one is front-facing gets drawn even if the other is back-facing —
wireframe rendering shows silhouette and near-side edges, not a strict
"only truly hidden-line-removed" result.

## 9. `TestVergesVisible`: the face-visibility lookup

Both the per-vertex skip (§5) and the per-edge skip (§8) go through the same
small helper. Its input is a byte packing two face indices, one per nibble:
it checks `VergesVisible[low nibble]` first, and only if that face is
invisible does it fall back to checking `VergesVisible[high nibble]`. A
vertex or edge is treated as potentially visible as soon as *either* of its
associated faces is front-facing.

## 10. Approximate multiplication (used throughout)

None of the rotation, dot-product, or matrix-building code above uses a
general-purpose multiply. Instead, every product of two signed 8-bit
magnitudes is computed via the identity
`b*c = ((b+c)/2)² − ((b-c)/2)²`, using a precomputed 256-entry table of
squares (indexed by an 8-bit value, split into low/high result bytes across
two adjacent 256-byte-aligned table pages) and a couple of shifts/adds
around it. Every routine in this document that needs to multiply two
components — matrix construction, coordinate rotation, dot products — goes
through this same handful of primitives (`Mult_HL_B_C`, `Mult_A_hiB_C`,
`Mult_HL_EC_A`), all differing only in which of the byte/word operand
shapes they accept, not in the underlying technique. The one place genuine
division is used instead is the perspective-divide step in §5
(`Div_C_DEc_HLa`), which really does need a quotient rather than a product.
