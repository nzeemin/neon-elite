# Scenario tests

A scenario replays a piece of real ZX Elite play on the Neon port and checks
it frame by frame against Emu80 captures: numbers (state bytes after each
frame) and pictures (the 3D view, pixel for pixel).

## Pieces

| Piece | Where | Job |
|---|---|---|
| `scenarios/NN-Name.txt` | repo | the scenario: step routine, initial state, per-frame sets and expects |
| `tools/scen2mac.py` | repo | `NN-Name.txt` -> `SCENnn.MAC` (MACRO-11 data, `nn` = the two-digit number at the start of the file name); takes the file or a number; `--all` regenerates every `scenarios/NN-*.txt`. The generated files are not committed (`.gitignore`): `runscen.py` regenerates its file on every run; for a plain `!compilelink.bat` with `SCENARIO = n`, run `python tools/scen2mac.py n` first |
| `RunScenario` (`SCENARIO = n`) | `ELCODT.MAC` | loads the state, runs the frames, counts mismatches |
| `Step<Name>` routines | `ELCODT.MAC`, "SCENARIO STEP ROUTINES" (scenario builds only) | one game frame of the ported pieces: move, clear view, draw |
| `tools/runscen.py` | repo | generate, build, run headless, compare screenshots, report |
| `scenarios/Name/frameNN.png` (+ `trace.txt`) | repo | a capture: ZX frames, 256x192 crops, `NN` = frame number, and the capture data scenarios are generated from. A folder without a number; each capture is stored once and shared by the scenarios that name it with `capture Name` |

## Scenario file format

The file is `scenarios/NN-Name.txt`; `NN` (01..99, unique) from the file
name is the scenario number (`SCENARIO = NN`, `SCENNN.MAC`). There is no `id`
directive and no `frames_dir` (both are errors).
Plain text, one directive per line, `#` starts a comment, hex bytes.

```
step StepPlanet                 # Neon step routine (global label)
capture PlanetFlight            # required: frames + trace.txt in
                                #   scenarios/PlanetFlight
frames 33                       # number of frames
wait 60                         # optional: debugger cf per frame (default 60)
mask_xor_frame 18               # optional: ZX frame that shows only the
                                #   view title; XORed out of every ZX frame
mask_rect 80 8 176 15           # optional, repeatable: x0 y0 x1 y1 (view
                                #   coords, inclusive) ignored in both images
no_picture 22                   # optional: frames compared by numbers only
                                #   (their ZX picture shows something else;
                                #   frames with no frameNN.png are skipped too)
init SunCrd 27 08 01 2A 4D 8F A2 89 85
init WhatOnScreen 00
frame 1
set HighAngleLR 00              # before the step
expect PlanetCrd 00 00 00 00 00 00 40 7F 01   # after the step
frame 2
...
```

- `init LABEL bytes...`: copied once before frame 1.
- `frame N`: starts ZX frame N. Numbers must rise but may skip (scenario 3
  checks 1-12, every 2nd to 30, every 5th, every 2nd 60-70); `frames` is the count of `frame` lines.
  Each listed frame is one key press on the Neon and is compared with
  `frameNN.png` of its own number. Its `set` records are applied before the step
  routine, its `expect` records compared after it. A frame that skips others
  must therefore `set` the whole state it needs.
- `LABEL` is a Neon label (byte or word variable, or a record); bytes go to
  `LABEL`, `LABEL+1`, ... A word variable takes its low byte first.
  `LABEL+n` is allowed (offset in decimal).
- A frame with no `expect` checks nothing (pictures only).
- **Limit: 8 KB of test data** (`ScnInit` + `ScnData`, as counted by
  `scen2mac.py`, which refuses more). Check fewer frames or smaller records
  rather than raising it.
  The program itself has grown to ~101000, so with the build's 120000 limit only about 7.5 KB fit with the UI screens in. Scenario builds therefore leave `ELCOD3.MAC` out (`.IF EQ SCENARIO` in `ELCOD1.MAC`; the UI symbols the rest of the code calls become stubs on one `RETURN`), which gives ~4.9 KB back: the 8 KB data limit holds again. A new call from game code into `ELCOD3.MAC` needs its label added to that stub list. Since 2026-12-05 the stars block is left out of scenario builds too (`PrintStars` = `RETURN`), and the big scenarios were trimmed (3, 4, 7, 15, 18: fewer `expect` records, constant `set`s moved to `init`) so the largest one is ~5 KB: in practice keep a new scenario at about 5 KB, the room left under 120000.

## SCENnn.MAC (generated)

```
ScnStep:   .WORD StepPlanet
ScnFrames: .WORD 33.
ScnInit:   records
ScnData:   per frame: set records, .WORD 0, expect records, .WORD 0
```

A record is `.WORD dest, len` + `len` bytes + `.EVEN`; a list ends with
`.WORD 0`. Bytes are written in octal (default radix), lengths and counts
in decimal with a dot.

`SCENARIO = 0` (the committed default) means no scenario: the build starts on
the intro. `SCENARIO = n` runs scenario n, whose `SCENnn.MAC` is included by a
pair of lines at the end of `ELCOD1.MAC` (after `ELSHIP.MAC`: the data is
only read in normal memory mode; all code and data must stay below 120000,
where `MMODE5` maps the screen, and an assembly-time check after `STACK`
fails the build otherwise):

```
.IF EQ SCENARIO-2.
.INCLUDE /SCEN02.MAC/
.ENDC
```

A new scenario needs a new number and a new such pair. The number is written
decimal with a dot (`SCENARIO-8.`): the default radix is octal, so a bare `8`
or `9` fails to assemble (`runscen.py` writes `SCENARIO = n.` too). `runscen.py` refuses to
build when the pair for the number is missing.

## Result screen

After the last frame `RunScenario` clears the screen and prints three
numbers: mismatching frames, first bad frame, first bad record (1-based
index among that frame's `expect` records). The first bad frame is the
run step (1 = first listed frame), not the ZX frame number. `0 0 0` = all numbers matched.
After the result screen a key restarts the scenario (it loops forever and
never enters the game). `runscen.py` checks the screen against
`tools/scen_pass.png`.

## Picture comparison

ZX: pixels of the view inside the box (x 9..246, y 1..126) of
`frameNN.png`; Neon: the screenshot taken after frame N, mapped with
`(x, y) = ((px-320)/2, (py-66)/2 - 7)` (see `docs/NeonBTL-Debugger.md`).
Masks apply to both. A frame passes when the pixel sets are equal.

## Adding a scenario

1. Capture in Emu80 (recipes in `docs/Elite-Z80-Ground-Truth.md`): frames
   plus the state needed for `init`/`set`/`expect`.
2. Port the pieces, add a `Step<Name>` routine.
3. Put the frame PNGs and `trace.txt` in a capture folder `scenarios/Name/`
   (no number; reuse an existing capture when it fits). Write
   `scenarios/NN-Name.txt` with a new number NN (usually generated from the
   capture's `trace.txt`, with `capture Name`), add the `.IF EQ SCENARIO-n.`
   pair at the end of `ELCOD1.MAC` and commit the `.txt` (not `SCENnn.MAC`,
   which is generated and ignored).
4. `python tools/runscen.py NN` (or the `.txt` path).

## Scenarios

Planned ones (SNAs to prepare): `docs/Scenario-Wishlist.md`.

| Scenario | No. | Step | Frames | Checks |
|---|---|---|---|---|
| `PlanetProj` | 1 | `StepPlanetProj` | `PlanetFlight`, 33 | projection only: `PlanetCrd` set per frame, `CircleCrdY/X/Flg/Radius` expected |
| `PlanetFlight` | 2 | `StepPlanet` | `PlanetFlight`, 33 | motion: controls set per frame, `SunCrd`/`PlanetCrd` expected |
| `RearLaunch` | 3 | `StepRearDraw` | `RearLaunch`, 70 captured, 32 checked (1-12, 14-30 step 2, 35-55 step 5, 60-70 step 2) | rear-view drawing of station + Python from slot data: slots 0-1 set per frame (slot 2 is always empty), V3 bytes expected; numbers and pictures pass |
| `RearStation` | 4 | `StepRearStation` | `RearLaunch`, 70 | station motion (`ObjMove`): slot 0 starts from trace line 0 and is expected whole (39 bytes) after frames 1-5 and every 5th (pictures every frame); the Python's slot is set from the trace. Note: a `trace.txt` line holds the slots in two 64-byte blocks (`6048`, `6088`), and line k is the state after frame k |
| `CoriolisRight` | 5 | `StepRearStation` | `CoriolisRight`, 20 | right view (X = depth, Z = screen X, mirrored), ship stopped: station moves (`ObjMove`), slot 0 expected whole after every frame; the two off-view Pythons are set from the trace |
| `CoriolisRightAI` | 6 | `StepAllMove` | `CoriolisRight`, 20 | same capture, every slot moves by itself (`ObjMoveAll`: `ReactionObject` schedule + `ObjMove`); all slots, `IntRndSeed` and `FrameCounter` expected after every frame |
| `CoriolisPythonRight` | 7 | `StepAllMove` | `CoriolisPythonRight`, 40 | station plus a visible Python in slot 3 (4 slots); all objects move, AI out of range. All slots expected at 1-5 and every 5th, seed and `FrameCounter` every frame |
| `PythonAttackRight` | 8 | `StepAllMove` | `PythonAttackRight`, 60 | as 7 with slot 3 poked aggressive (`+21` = 24): `MoveObject` turns it, `PlayerPirate` makes all slots aggressive; frame 16 the station launches a Viper into slot 4 (`ShipSetShip`). One continuous run: seed and `FrameCounter` every frame, all 7 slots at 15-18, 20 and every 5th |
| `SunFront` | 9 | `StepSunPlanet` | `SunFront`, 40 | filled sun near the centre of the front view while the ship rolls (LR 0F from frame 3); `SunCrd`/`PlanetCrd` expected |
| `SunFrontEdges` | 10 | `StepSunPlanet` | `SunFront2`, 8 of 45 | sun crossing the top edge (1-7) and, rolled round, the bottom edge (22-31); each checked frame sets `SunCrd`/`PlanetCrd` from the previous trace line, so frames can be skipped |
| `CoriolisCrash` | 11 | `StepAllMove` | `CoriolisCrash`, 9 of 20 | flying into the station at speed 22h: its edges clipped as it fills the front view; each frame sets the 5 slots, seed, `FrameCounter`, `PlayerPirate` from the previous line; frame 20 (numbers only, no ZX picture): `CollisionWithObj` kills the player (`PlayerGameOver` 0F) |
| `Shipwreck` | 12 | `StepAllMove` | `Shipwreck`, 9 of 30 | the Game Over loop (`init PlayerGameOver 0F`): cargo and two alloys pieces drift apart; same per-frame setting; "Game Over" text masked |
| `PlanetClose` | 13 | `StepFlight` | `PlanetClose`, 47 | the planet fills the front view; pitching (DU 0F from frame 3) its edge rises from the bottom (4-20), then the far Coriolis is a 2x2 dot (40-47); sun, planet and 4 slots move; circle values checked at 17-23 (bug #26) |
| `CoriolisClose` | 14 | `StepFlight` | `CoriolisClose`, 22 | flying into the station gate at speed 5 (station `+21` poked to 00: not hostile): the spinning gate grows until it fills the front view, edges clipped on all sides; frame 22: `CollisionWithObj` sets `ManualDocking` (numbers only, `no_picture 22`: the ZX picture is the docked screen); slots every 2nd frame |
| `CoriolisLaunch` | 15 | `StepFlight` | `CoriolisLaunch`, 37 | Coriolis-close SNA (station hostile: the player fired at it), speed poked to 0: the station launches Vipers (slots 2, 3, 4 at frames 25, 29, 33) that fly at the player and past; frame 38 a Viper hits the player (collision not ported). Slots, `SunCrd`, `PlanetCrd` at 4-24 every 4th and 25-37 every 2nd (from 25); speed/angles set once by `init` |
| `SunOnEdge` | 16 | `StepFlight` | `SunOnEdge`, 44 | SunOnEdge SNA: the small sun (radius 0Ch) on the left edge of the front view; frames 1-2 still, then roll LR = 0F: it swings off the left edge, round the bottom edge and onto the right edge (frames ~25-33). Filled clip paths at the side edges (`ClipRFill`/`ClipLFill`). Slots every 8th frame |
| `Fight` | 17 | `StepFlight` | `Fight`, 60 | Fight SNA near the big sun (lines plot with XOR, bug #28), a Cobra pirate passes by and the two pirates fire enemy laser beams (frames 9, 17, 21; `OPLaserP`/`OPLaserG`). 30/30 pictures, numbers pass |
| `Laser` | 18 | `StepFlight` | `Laser`, 40 | CoriolisBehind SNA (front view, speed 0Fh), the player holds A (`FC11` bit 0 poked before every frame): pulse-laser beams every other frame and the crosshair (`ProcessLaserECM`, `FireLaser`, `PrnLaser`; `init LaserECMOn 01` makes `StepFlight` call them, older scenarios were captured with `7313` NOP'd). `TempLaser`/`ByteEA50`, seed and `FrameCounter` expected every frame; slots, `SunCrd`, `PlanetCrd` at 6-36 every 6th and 40; speed/angles set once by `init`. 40/40 pictures, numbers pass |
| `PlanetLeft` | 19 | `StepFlight` | `PlanetLeft`, 3 | Planet-Left SNA (left view, speed 0), the big planet disk crossing the view's left edge and the title, a far dot; `TitleOn`. 3 frames (the view barely changes). `CalcPrnCrdSun` side views (`CPCViews`). 3/3 pictures, numbers pass |
| `ShipwreckSet` | 20 | `StepShipwreck` | `CoriolisCrash`, frame 20 (no picture) | `SetShipwreck` from the crash state (CoriolisCrash line 20) to the Game Over start (Shipwreck line 0): slots cleared, cargo + two alloys at the player, seed 2C95 -> 29F5; numbers only, no drawing (a draw writes the third axis back into the slot) |

**View title (2026-12-05):** `StepFlight` scenarios 13-18 set `init TitleOn 01`
(`PrnMsgOnViewScr` after `PrnSunPlanet`) and compare the title area too; the
older scenarios keep `mask_rect 80 8 176 15`.

## HUD comparison (2026-12-05)

`ScnStart` clears the screen and draws the cockpit picture once (`DrawHUD`);
the step routines clear only the view (rows 0-127), so the HUD stays.
`runscen.py` then compares rows 128-191 of every frame by colour class
(`scencmp.hud_compare`): ZX black / white / red / yellow = 0 / 1 / 2 / 3,
Neon background / cyan / magenta = 0 / 1 / 2 (no yellow yet). It prints
`hud K/N exact`, and per frame the first differing pixels as
`(x, y, zx_class, neon_class)`.

Masked by default (`scencmp.HUD_MASKS`, ZX pixels, inclusive), because these
parts move and are not ported yet; remove a rectangle when its routine is
ported, and every scenario then checks that part:

| Rectangle | Part | Routine |
|---|---|---|
| 24,129 - 63,191 | left bars FS AS FU CT LT AL, missiles | `UpdateAllIndicators`, `PrintMissiles` |
| 192,129 - 231,191 | right bars SP RL DC, energy 1-4 | `UpdateAllIndicators` |
| 64,133 - 82,154 | condition disk | `PrintIndDanger` |
| 168,133 - 191,157 | compass (compared for `StepFlight`) | `PrintCompass` |
| 174,172 - 191,191 | space station "S" | `SetIndStation` |

Everything else (frame, labels, scanner ellipse) must match exactly.
The scanner (radar, `PrintObjScaner`) is compared since 2026-12-05: every
step routine draws it (`StepScanSlots` for the steps without `ObjMoveAll`),
except the sun/planet-only steps (`StepPlanetProj`, `StepSunPlanet`,
`StepPlanet`: scenarios 1, 2, 9, 10), which keep no slots and mask it with
`hud_mask_rect 66 140 180 191`.
The compass (`PrintCompass`, ported 2026-12-05) depends only on the sun,
planet and station data the scenarios load: `StepFlight` runs it after the
scanner, as `GameMain`, and `runscen.py` drops the compass mask for
`StepFlight` scenarios (`scencmp.COMPASS_MASK`, `hud_compare(unmask=)`); the
other steps keep it masked. The bars stay masked everywhere: the captures
hold no indicator values (shields, energy, temperature, altitude).
All 19 scenarios pass the HUD check with these masks. Scenario-file line
`hud_mask_rect x0 y0 x1 y1` masks more for one scenario.
