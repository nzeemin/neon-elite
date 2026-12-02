# Object Slot Lifecycle in ZX Spectrum *Elite*

This document describes how the ZX Spectrum version of *Elite* turns a
static ship blueprint (see the ship data format document) into a live,
in-play object instance — the slot template, the spawn routine, the small
random-number generator used to scatter freshly-spawned objects, and the
specialised path used to spawn the rotating ship shown on the title screen.
Based on a full disassembly of the game.

## 1. Slots vs. blueprints

A ship's static data block (vertex/edge/normal tables, header) never moves
and is never written to — it's read-only geometry and stats shared by every
instance of that ship type. Everything that changes moment-to-moment for a
*specific* ship currently in play (its position, orientation, speed,
current energy, status flags) lives in a separate, per-instance **object
slot**. Spawning an object means: find a free slot, and populate it from
both a fixed reset template and the chosen ship's own static blueprint data.

## 2. The reset template: `PatternObject`

`PatternObject` is a fixed 31-byte (`0x1F`) block that gets copied wholesale
into a slot at the start of every spawn, via a plain `ldir`. It resets a new
object to a known baseline before any ship-specific or randomised data is
layered on top:

- Position (X/Y/Z, each a 2-byte magnitude plus a separate 1-byte sign) is
  preset to a fixed `(0x3200, 0, 0x3200, 0, 0x3200, 0)` — an arbitrary
  placeholder far from the origin, immediately overwritten by whatever
  spawn logic actually places the object (see §3, §5).
- A handful of fields are preset to `0xFF` — the conventional "none"/"no
  target" sentinel value used elsewhere in the object-slot format (e.g. "no
  parent object", "no active target").
- One field (`+0x12`) is preset to `0x7F` — a maximum/full value for
  whichever status field that byte represents.
- Everything else in the template is zero.

## 3. Populating a slot: `SetObjInSlot`

`SetObjInSlot` takes a ship-type number (`a`) and a slot address (`ix`), and
does the actual instantiation:

1. Look up the chosen ship type in `AdrDataShips` (the pointer table
   described in the ship data document) and store the resulting blueprint
   address into the slot (`ix+0x23`/`ix+0x24`) — this is the *only* link
   between a slot and its static geometry/stats; nothing else about the
   blueprint is copied into the slot itself.
2. Copy the full 31-byte `PatternObject` template into the slot (§2).
3. Copy a handful of fields **from the blueprint into the slot**, seeding
   the instance's current state from the type's maximums: the blueprint's
   maximum energy becomes the slot's current energy, some blueprint flag
   bits are copied into a slot status byte, another blueprint field
   (launch-capability bits) is packed together with three bits of the flags
   byte into a further status byte, and the blueprint's maximum speed,
   halved, becomes the slot's initial current speed.
4. Set one status bit unconditionally (`set 6, (ix+0x20)`).
5. **Randomise starting position, X and Y only** (never Z): call the PRNG
   (§4) to fill the X and Y position bytes the `PatternObject` template had
   just zeroed a moment before. The two *low* bytes of X and Y position are
   always re-rolled to a fresh 8-bit random value; the two *high* bytes are
   only re-rolled (to a small 0-7 range) if a particular bit in one of the
   status bytes copied from the blueprint in step 3 is clear — meaning some
   ship types spawn scattered across a wider area than others, controlled
   by a flag baked into that ship type's own static data rather than by the
   spawn call site.
6. One further PRNG call has its result bit-rotated into two separate
   1-bit-wide fields (the sign bits of the X and Y position), via two
   `rra`/`rr` pairs sharing a single random byte across both fields.

The net effect: every freshly-spawned object (a newly-launched missile, a
scattered group of asteroids, cargo canisters ejected from a destroyed ship,
and so on) gets its own small random scatter around whatever base position
the caller subsequently sets, without needing a fresh PRNG call site
per-caller.

## 4. The random number generator: `IntRnd_A2`

The jitter above (and various other "roll a random byte" needs elsewhere in
the game — laser-fire timing, enemy AI decisions) all go through one tiny,
shared generator. Its entire state is a single 16-bit word (seeded at
assembly time to a fixed non-zero value), and each call advances it with:

```
hl = state
a = h ; adc a,a   (double h, with carry in from a's own previous value)
b = a
a = adc(a, l)    ; double l, folding in carry from the h step
h = a
l = b
state = hl
```

i.e. a 16-bit value is doubled with carry propagating from the low byte
into the high byte and back around — a simple additive/shift-based
generator, not a table lookup or anything hardware-derived. Being purely a
function of how many times it's been called, its output at any point in the
game depends entirely on the exact sequence of PRNG-consuming calls that
happened before it, with no direct tie to elapsed real time or frame count.

## 5. The intro title-screen ship: `SetShip4Intro`

The rotating ship shown on the game's title screen goes through a dedicated,
much more deterministic spawn path rather than the general-purpose one used
for in-flight objects:

1. It always targets one specific, fixed slot (the same slot otherwise used
   for the player's own missile — reused here since it's never needed for
   both purposes at once).
2. Calls `SetObjInSlot` exactly as above — meaning the PRNG-driven X/Y
   position jitter from §3 does still get applied at this point.
3. **Immediately overwrites the position anyway**: X and Y are explicitly
   zeroed (undoing whatever `SetObjInSlot` just randomised into them a few
   instructions earlier), and Z is set to a fixed value (`0x0200`) — putting
   the intro ship at a fixed, repeatable distance directly ahead, with no
   randomised placement surviving from the general-purpose spawn path.
4. Clears one status bit that `SetObjInSlot` had just set (`res 6,
   (ix+0x20)`) — the intro-display context apparently doesn't want whatever
   that bit signals for a normal in-flight object.
5. Copies a **fixed 9-byte orientation seed**, `SKO4Intro`, into the slot's
   orientation-vector fields — giving the title-screen ship a consistent,
   non-randomised starting attitude every time the game boots, which then
   evolves frame-by-frame under the game's regular incremental-rotation
   update (see the 3D rendering document) using a fixed rotation-angle
   input, rather than anything seeded by the PRNG.

The combination of a fixed starting position, fixed starting orientation,
and a fixed per-frame rotation angle means the intro ship's animation is, by
design, fully deterministic from one boot of the game to the next — any
apparent run-to-run variation in exactly how long the loading process took
does not, in itself, change what the title-screen ship does once it starts
rotating.

## 6. How a spawn request gets here: `CallFunctionObj` / `ShipSetObject`

Both the general in-flight spawner and the intro path are ultimately
reached through one dispatcher, `CallFunctionObj`, which reads a packed byte
(low nibble = which spawn "function" to run — random ship, missile,
cargo/mineral canister, escape pod, the title-screen ship, etc.; high nibble
= which ship type, for the calls where that's meaningful) and jumps to the
matching handler. Most in-flight spawn handlers go through `ShipSetObject`,
a small wrapper that first calls `FindSlot4Obj` to locate a free slot before
handing off to `SetObjInSlot` — `SetShip4Intro`, by contrast, skips slot
search entirely and always uses its one hardcoded slot, since only one
title-screen ship is ever shown at a time.
