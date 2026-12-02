# Ship and Object Data in ZX Spectrum *Elite*

This document describes the data format used for every object in the ZX
Spectrum version of *Elite* that has 3D wireframe geometry — not just player
ships, but the space station, missiles, cargo canisters, escape pods, and
asteroids too. It's based on a full disassembly of the game. Where useful,
it's compared against the well-documented BBC Micro/Acorn Electron original
([elite.bbcelite.com's ship blueprint deep dive](https://elite.bbcelite.com/deep_dives/ship_blueprints.html)),
since the two versions share the same underlying design — but the Spectrum
port lays a number of fields out differently, and those differences are
called out explicitly rather than assumed away.

## 1. The object header (23 bytes)

Every object begins with a fixed 23-byte header:

| Field | Size | Meaning |
|---|---|---|
| `field_0` | 1 | Cargo bay presence/type |
| `field_1` | 1 | Collision distance (X/Y/Z), fixed-point |
| `field_2` | 1 | Laser-fire chance (halved for non-Elite-rated ships) |
| `field_3` | 1 | Vertex count |
| `field_4` | 1 | Edge count |
| `field_5` | 1 | Normal (face) count |
| `field_6` | 1 | Maximum speed |
| `field_7` | 1 | Maximum energy |
| `field_8` | 2 | Bounty, in Cr |
| `field_A` | 1 | What this object can launch (missiles, escape pod, etc.) |
| `field_B` | 1 | "Geometric size" — distance beyond which the object is drawn as a single dot instead of a wireframe |
| `field_C` | 2 | Byte offset (from the object's own base address) to the vertex table |
| `field_E` | 2 | Byte offset to the edge table |
| `field_10` | 2 | Byte offset to the normal table |
| `field_12` | 1 | Flags |
| `field_13` | 1 | Unknown/misc |
| `field_14` | 1 | Unknown/misc |
| `field_15` | 2 | Combat rating score awarded for destroying this object |

Compared to the BBC original's 20-byte header, the concepts largely line up
(vertex/edge/face counts, bounty, a visibility-distance-for-dot-rendering
field, launchable-craft bits) but the **byte order and sizes differ
throughout**, and the Spectrum header is 3 bytes longer — notably because it
carries an *explicit, separate* combat-rating-score field (`field_15`) in
addition to the monetary bounty (`field_8`), where the BBC version has only
the one bounty value doing both jobs. The Spectrum version also stores each
table offset as a full 16-bit byte offset rather than the BBC's packed
single-byte-plus-shared-high-byte scheme — there's no equivalent in the
Spectrum data of the BBC trick where one ship's blueprint can reference
another ship's geometry tables directly; every Spectrum object has its own
independent vertex/edge/normal tables immediately following its header.

## 2. Vertex format (6 bytes per vertex)

| Byte | Meaning |
|---|---|
| 0 | `\|X\|` magnitude |
| 1 | `\|Y\|` magnitude |
| 2 | `\|Z\|` magnitude |
| 3 | Bits 7-5: sign of X/Y/Z; bits 4-0: distance-cull threshold (`0x1F` = always compute) |
| 4 | Low nibble: face 1 index; high nibble: face 2 index |
| 5 | Low nibble: face 3 index; high nibble: face 4 index |

This matches the BBC original almost exactly, including the detail that's
easy to miss on a first read: bytes 4 and 5 aren't single face-index bytes
each — they're each a **nibble-packed pair**, so a vertex can reference up to
four different faces (the game's own visibility check, `TestVergesVisible`,
takes exactly this kind of nibble-packed byte and tests the low nibble
first, falling back to the high nibble only if the low nibble's face turns
out to be invisible).

## 3. Edge format (4 bytes per edge)

| Byte | Meaning |
|---|---|
| 0 | Distance-cull threshold (same `0x1F` bypass convention as vertices) |
| 1 | Start vertex index |
| 2 | End vertex index |
| 3 | Low nibble: face 1 index; high nibble: face 2 index |

This is the same set of fields as the BBC original's edge format, but in a
**different byte order**: the BBC layout puts the face-pair byte immediately
after the distance byte, then the two vertex indices; the Spectrum layout
puts the two vertex indices right after the distance byte, with the
face-pair byte last.

## 4. Normal (face) format (4 bytes per normal)

| Byte | Meaning |
|---|---|
| 0 | `\|X\|` magnitude |
| 1 | `\|Y\|` magnitude |
| 2 | `\|Z\|` magnitude |
| 3 | Bits 7-5: sign of X/Y/Z; bits 4-0: distance-cull threshold |

Identical in spirit and layout to the BBC "face" record (magnitude/sign
normal vector plus a visibility-distance cutoff) — the Spectrum disassembly
just calls this table "normals" rather than "faces," though it's the same
data serving the same backface-culling role.

## 5. Complete object list

Every object with 3D geometry, and its `field_3`/`field_4`/`field_5` counts
(vertices / edges / normals):

| Object | Vertices | Edges | Normals |
|---|---|---|---|
| Coriolis station | 16 | 28 | 14 |
| Missile | 17 | 24 | 9 |
| Escape pod | 4 | 6 | 4 |
| Alloys (cargo canister) | 4 | 4 | 0 |
| Cargo (canister) | 10 | 15 | 7 |
| Minerals (cargo canister) | 4 | 6 | 4 |
| Asteroid (type 2) | 9 | 21 | 14 |
| Asteroid (type 1, "hermit") | 9 | 21 | 14 |
| Viper | 15 | 20 | 7 |
| Cobra Mk III (trader) | 28 | 38 | 13 |
| Python (trader) | 11 | 26 | 13 |
| Python (pirate) | 11 | 26 | 13 |
| Cobra Mk III (pirate) | 28 | 38 | 13 |
| Asp Mk II | 19 | 28 | 12 |
| Fer-de-Lance | 19 | 27 | 10 |
| Thargoid | 20 | 26 | 10 |
| Sidewinder | 10 | 15 | 7 |
| Krait | 17 | 21 | 6 |
| Thargon | 10 | 15 | 7 |

(19 distinct data blocks in total; as with the BBC original, the trader and
pirate variants of the Cobra Mk III — and likewise the two Python entries —
are separate table entries with identical vertex/edge/normal counts, since
each faction variant is its own independent blueprint rather than a shared
one reused with a different paint job.)

The `Alloys` canister is notable as the only object with **zero normals** —
a flat, four-vertex/four-edge shape with backface culling simply switched
off (`CalcVisibleVerges` treats a zero normal count as "every face always
visible" and skips the culling test entirely for it), consistent with it
being a small tumbling piece of debris rather than a solid hull, where
culling wouldn't meaningfully change its appearance.

## 6. What actually points at this data

A single jump table, `AdrDataShips`, lists all 19 objects as
`(jp opcode byte, address, class byte)` triples — the `jp` opcode byte is a
leftover of an older calling convention rather than something executed
directly; only the address and class byte are read. The class byte groups
objects into five tiers (`0`–`4`), used elsewhere to influence which ships
are eligible to spawn as random traffic or pirates at a given point in the
game, separate from anything in the object's own header.
