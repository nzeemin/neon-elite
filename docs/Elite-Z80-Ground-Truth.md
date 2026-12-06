# Elite (ZX Spectrum 128K) Ground Truth

Facts about the original game measured on a live ZEsarUX session (tape
`ELITE128.TAP`, 128k machine) while debugging the Neon port. Everything here
was read from the running emulator unless marked "from source". Tooling and
pitfalls: `ZESARUX-Remote-Control.md`. Port-side status: `Port-Status-and-Bug-Log.md`.

All addresses are runtime Z80 addresses (hex). `x-elite-zx/elite.asm` has one
`org 6048h`, so IDA auto-labels (`loc_E348` = `E348`) are real addresses and
`label+N` xrefs give offsets from a routine start. Confirm any address with
the emulator's `disassemble` command rather than counting bytes.

## Routines and variables

| Name | Address | Notes |
|------|---------|-------|
| `objPrnObj` | `E175` | `PUSH IY; CALL E7F3; ...; CALL E923; (E19A) CALL E2F1; PrintObject` |
| `CalcMatrixRotate` | `E7F3` | builds `MatrixRotate` from slot orientation |
| `CalcVisibleVerges` | `E923` | `E929` is `EX (SP),IX` (+6), not the entry |
| `MakeTablPrnCrdVertex` | `E2F1` | called right after `CalcVisibleVerges` returns to `E19A` |
| `RotateCrdN_Normal` | `EA03` | `CALL E52A` then position add + `dFactor` scale |
| `RotateCrdN` | `E52A` | plain rotate (no `VertexIncFactor`), used for normals |
| `ScalarMultVectors16_8` | `E9AE` | dot product, `Mult_HL_EC_A` at `E9E4` |
| `TestVergesVisible` | `E33D` | |
| `SetShip4Intro` | `F5D5` | runs before the `PC=7000h` breakpoint on this tape; a breakpoint here never fires |
| `AdrSlotObj` | `E917` | word, slot address (6159 for the intro ship) |
| `IY_dFactor` | `E919` | byte, blueprint field 13 (Cobra = 1) |
| `AddNormalCrdX/Y/Z` | `E91A/E91C/E91E` | words, rotated normal + position |
| `NormalCrdX/Y/Z` | `E920/E921/E922` | bytes, raw rotated normal |
| `VergesVisible` | `E2AC` | 16 bytes, 1 per face (0/1) |
| `MatrixRotate` | `E2BC` | 24 bytes, see below |
| `DistanceToObj` | `E2E0` | |

`CalcVisibleVerges` per-face loop (13 faces for Cobra, 4-byte normal records,
`ix` advances by 4): three `CALL EA03` at `E96A/E973/E97C` (X,Y,Z), then
`E986 PUSH IX; E988 LD IY,E91A; E98C LD IX,E920; E990 CALL E9AE; E993 POP IX;
E995 POP IY; E997 POP DE; E998 XOR A; E999 SLA H; E99B JR NC; E99D INC A;
E99E LD (DE),A`. At `E995` `IX` is the real per-face normal pointer (at `E993`
it is still the temporary `E920`), so **face index = (IX - 65FE)/4** (normals
table starts at `65FE` for the Cobra).

**Visibility rule (confirmed):** bit 7 of the dot-product `H` set (negative)
-> `SLA H` sets carry -> `INC A` -> visible. Face 0 had `HL=8007` and
`VergesVisible[0]=1`.

## Object slot (`ix` = 6159 for the intro ship, `objMissile`)

- Position, uniform 3 bytes per axis `[mag_lo, mag_hi, sign]`: X at `+0..+2`,
  Y at `+3..+5`, Z at `+6..+8`. Intro ship: Z mag `0x0200` (bytes `00 02`),
  sign `00`. `RotateCrdN_Normal` reads these through a stack-swapped `ix`,
  `inc ix` x3 per axis; the pointer restarts at the slot address for every
  face.
- Orientation, one byte per component, packed sign+mag (bit 7 sign, 0-127
  magnitude), stored at **even** offsets only: V1 = `+0A,+0C,+0E`,
  V2 = `+10,+12,+14`, V3 = `+16,+18,+1A`. `CalcMatrixRotate` overwrites V3 on
  every call.
- `SetShip4Intro` copies the 9-byte `SKO4Intro` (`58 44 41 98 64 CB 5A A7 D1`)
  with `inc de / ldi` per byte, which skips every other byte and produces the
  even-offset layout above.
- Blueprint pointer at `+23h/+24h` (`6490` for the Cobra trader header).

## `MatrixRotate` (24 bytes)

Real values live at **odd** offsets; even offsets hold other copies. Write order
in `CalcMatrixRotate`: offsets `1, 17, 3, 15, 7, 5, 9, 11, 13`. Per output axis
row the used elements are `[cross-term, V2.axis, V1.axis]`, and `RotateCrdN`
computes `new = X*cross + Y*V2.axis + Z*V1.axis` (term k uses the vertex's
axis-k magnitude, sign from the vertex flags byte rotated left by k-1 bits
XOR the matrix element's own sign bit). Neon's compact 9-byte `MatrixRotate`
holds the same 9 values in row-major `[cross, V2, V1]` x X/Y/Z order.

Pass B bytes: `7E 49 81 C2 F3 4F | 81 87 7E 5D F3 55 | F2 E5 F2 B7 F3 33 | tail`
-> odd offsets `49 C2 4F | 87 5D 55 | E5 B7 33` = rows X,Y,Z.

## Two passes before the first interrupt (important)

`RotateIntroObj` is called from two sites in `BeginGame` (`BeginGame+3D` and
`+80`). Within the zero-interrupt window right after `PC=7000h` there are two
full `CalcMatrixRotate`/`CalcVisibleVerges` passes with different orientations.
Both show the same shadow registers (`AF'=ffb1`, `HL'=0305`), so shadow
registers cannot tell them apart. Pin the pass with
`PEEK(0E2BDH)` (= `MatrixRotate+1`).

| | Pass A (first) | Pass B (second, the one that stays on screen) |
|--|----------------|-----------------------------------------------|
| `PEEK(E2BD)` | `54` | `49` |
| V1 bytes | `56 4D 3A` = (86, 77, 58) | `4F 55 33` = (79, 85, 51) |
| V2 bytes | `AD 63 C2` = (-45, 99, -66) | `C2 5D B7` = (-66, 93, -55) |
| V3 (written by CalcMatrixRotate) | not recorded | `49 87 E5` |
| `MatrixRotate` first 18 bytes | `7E 54 81 AD F3 56 81 97 7E 63 F3 4D F2 DD F2 C2 F3 3A` | `7E 49 81 C2 F3 4F 81 87 7E 5D F3 55 F2 E5 F2 B7 F3 33` |
| `VergesVisible[0..12]` | not captured | `1 0 1 0 1 1 1 0 1 1 0 0 0` |

(In the decoded V2 column, bytes above 127 are negative: `AD` = -(0x2D) = -45,
`C2` = -66, `B7` = -55.)

Pass A is most likely the first `RotateIntroObj` call, pass B the second (one
more rotation step). **Pass B is what the real game keeps drawing.** Both
differ from raw `SKO4Intro` = V1 (88,68,65), V2 (-24,100,-75).

### Pass B per-face data (pinned with `PEEK(E2BD)=49`)

Captured at `E995`. `N` = `NormalCrd` bytes decoded (sign bit 7), `Add` =
`AddNormalCrd` words decoded (sign = bit 7 of the high byte, magnitude =
remaining 15 bits). `HL` = dot product before `SLA H`.

| Face | IX | N (X,Y,Z) | Add (X,Y,Z) | HL | Visible |
|------|----|-----------|-------------|----|---------|
| 1 | 6602 | -14, +25, -1 | -7, +12, +255 | 0000 | 0 |
| 3 | 660A | -13, +24, 0 | -6, +12, +256 | 0001 | 0 |
| 5 | 6612 | -16, +17, -5 | -8, +8, +253 | 8004 | 1 |
| 7 | 661A | -43, +38, +3 | -21, +19, +257 | 0008 | 0 |
| 8 | 661E | -9, +34, -45 | -4, +17, +233 | 8027 | 1 |
| 9 | 6622 | -24, -26, -16 | -12, -13, +248 | 800D | 1 |

Raw bytes (`E91A..E922`, 9 bytes) for cross-checking: face 1 `07800C00FF008E1981`,
face 3 `06800C0000018D1800`, face 5 `08800800FD00901185`, face 7
`158013000101AB2603`, face 8 `04801100E9008922AD`, face 9 `0C800D80F800989A90`.

### Pass A data (partial)

Face 1 (pinned by matrix `7E54...`): `HL=8002` (visible), raw
`04800E00FE00891C84`.

Face 0, `HL=8007`, raw `00001000FB00012189` = N (+1, +33, -9), Add
(0, +16, +251): captured without a matrix pin, matches Neon when Neon is fed the
pass A orientation exactly, so it is almost certainly pass A. Pass B face 0
was not captured.

## Blueprint (Cobra Mk III)

- `d_Cobra1` (trader) header is 23 bytes: counts 28 vertices / 38 edges /
  13 normals, `dFactor` (field 13) = 1. Its vertex/edge/normal offsets
  (`2Eh`, `0D6h`, `16Eh`) are `d_Cobra2`'s offsets plus a header length, i.e.
  the trader **shares `d_Cobra2`'s (pirate's) geometry**; `ELSHIP.MAC` does the
  same with one `Ship_Cobra_*` table set.
- Normal record = 4 bytes: `|X|, |Y|, |Z|, flags`; flags bit 7/6/5 =
  X/Y/Z negative, low 5 bits = cull distance (`1Fh` = always test). Face 0 =
  `00 3E 1F 1F` = (0, 62, 31). Neon's `Ship_Cobra_Normals` matches
  `elite.asm` byte for byte (13 entries, same order).

## Capture recipes

Pin pass B, face N: `set-breakpoint 24 PC=E995H and IX=<65FE+4N>H and PEEK(0E2BDH)=49H`,
resume once from the `PC=7000H` park, then `read-memory E91AH 9`,
`read-memory E2BCH 24`, `get-registers` (`HL` = dot product). Then check
`HL'=0305` and the matrix prefix before trusting the data. One emulator
restart per face (chaining forward drifts into later frames).

Full-pass check: breakpoint `E19AH` (return into `objPrnObj` after
`CalcVisibleVerges`), then `read-memory E2ACH 16` for `VergesVisible` and
`read-memory E2BCH 24` for the matrix.

To read the orientation entering a pass: breakpoint `E7F3H`, `read-memory
6159H 41`, bytes at `+0A,+0C,+0E` (V1), `+10,+12,+14` (V2).

## Emu80 capture of the intro (2026-12-01)

Emu80 (MCP server, `x-emu80qt/zx/ELITE128.TAP`) reproduces the game exactly;
the 128 reference frames in `x-elite-zx/Intro/` (01..128.PNG) come from it. Useful
addresses: intro loop `71A2` (`call 745F` ClearScrBuffer, `call 7248`,
`call DFDD` RotateIntroObj, `call 7398` CopyBuf2Screen); `RotateIntroObj` =
`DFDD` (`DD5D` = rotate x3, `E791` = CorrAxirY_SKO, `DCA3` = CorrAxisVector);
`PrintObject` edge loop `E738`, `PrnLineInBuf_clip` = `EE10`,
`CalcPrnCrdVertex` = `E5CB`, `TablCrdPrnVertex` = `E222` (3 bytes/vertex),
`PointTablCrdPrn` = `E2E2`, `WhatOnScreen` = `7041` (0 during the intro),
squares tables `BE00` (lo n^2) / `BF00` (hi n^2) -- exact squares.
Emu80 screenshot 365x288: Spectrum paper at offset (50,40). Running to `71A8`
after `CopyBuf2Screen` gives a clean screenshot of the finished frame.

Frame 1 (first `RotateIntroObj` after `SetShip4Intro`; slot before it holds
raw `SKO4Intro`, Z = 0x0200):

| Stage | V1 | V2 | V3 |
|-------|----|----|----|
| after `RotateCrdNSCO` x3 | `56 4D 3A` | `AE 61 C2` | `56 97 DD` |
| after `CorrAxirY_SKO` | | `AD 62 C1` | |
| after both `CorrAxisVector` | `56 4D 3A` | `AD 63 C2` | |
| after `CalcMatrixRotate` | | | `54 97 DD` |

`MatrixRotate` odd bytes `54 AD 56 | 97 63 4D | DD C2 3A`, `DistanceToObj` = 2,
`VergesVisible` = `1111111011000` (+ `01 01 01` padding), `TablCrdPrnVertex`
(X,Y,sign) for vertices 0-27:
`231300 0d1600 031100 240602 2c1101 290202 101001 262001 2f0303 130203 131103
011901 1a0503 120703 0d0803 030d03 001501 081303 0d1103 160d03 181500 1c1900
230603 250203 260303 0e1301 131701 101701`.

## Hyperjump tunnel (Emu80 capture, 2026-12-02)

`sub_79A3` (`79A3`) draws it; it runs inside one call while `FlgJumpDocking`
(`A80B`) = 1. Triggered from the intro loop for the capture: at `71A8` write
`A80B` = 01, `InFreeSpace` (`7061`) = 00, push return `71AB`, PC = `79A3`. Each
frame ends with `call CopyBuf2Screen` at `7A2B`; stopping at the NEXT `7A2B`
shows the previous frame finished. Depth table `byte_7AE0` (16 bytes,
`1E 21 23 26 28 2B 2D 30 32 35 37 3A 3C 3F 41 44`), frame counter `byte_7ADF`
(starts `42h` = 66 frames), radius = `Stars_Div_C_A0_B`(1, depth), rings with
radius < 4 skipped. The buffer clear redraws the view box: x 8 and 247, rows
0 and 127. Frames saved as `x-elite-zx/HyperJump/01..66.PNG`.

Circle settings: the Z80's default circle constants are the 3D-view ones;
`PrintCircleMap` patches 32 sites (`AdrProcCircle`, `byte_7C4A` = 20h) with
`Data4CircleMap`, draws, and restores `Data4CircleEngine`. Squares tables
`BE00`/`BF00` are exact lo/hi(n^2).

## Station launch (Emu80 capture, 2026-12-02)

Docked keys: `1` = Launch (Front View), 2 = Buy cargo, 3 = Sell cargo,
`4` = **Equip Ship** (not launch; its "Item?" prompt swallows view keys, so
reload the tape if you land there). `LaunchDocking` (`7B1E`-ish, see
`elite.asm`) -> `BeginLaunch` draws the cockpit, then:

1. one `PrnDockingTonnel` with no copy to screen,
2. loop `7BD3` x `24h` = 36 frames: ClearScrBuffer, `PrintStars`,
   `PrnDockingTonnel` (concentric rings growing out), `CopyBuf2Screen`
   (call at `7BDD`),
3. loop `7BE5` x `0Bh` = 11 frames: same plus `CalcCrdSunPlanet` and
   `PrnSunPlanet` (the planet arc), `CopyBuf2Screen` call at `7BF5`.

`x-elite-zx/Launch/01..47.PNG` (256x192 crops): 1-36 = first loop,
37-47 = second loop. Frame N = screenshot at the NEXT `CopyBuf2Screen` call
(the stop happens before the copy, so the screen shows the previous frame);
frame 47 is taken at `7BFB` (after the loop). The view title "Front View"
is drawn the whole time, the cockpit is already there.

Recipe: load tape, `run_for 25000` with bp `71A8`, `bp_clear`, tap `n`,
`run_for 2000`, tap `space`, `run_for 3000` (Commander screen), set bps
`7BDD`, `7BF5`, tap `1`, `run_for 3000` (stops at the first `7BDD` = frame
1 pending; the stacked `BC` high byte = remaining count, `24h` first), then
`run_to 7BDD` + screenshot for frames 1-35, `run_to 7BF5` + screenshot for
36-46. For frame 47 stop at `7BFB`, then put a breakpoint at `0x7398`
(`CopyBuf2Screen`, first call from `GameMain`) and screenshot there: a
screenshot at `7BFB` itself is taken before the raster reaches the bottom
rows and still shows frame 46 at row 127. Stars are reproducible: three
launches gave the same `DataStars`, even with different intro timing.

## Space scene right after launch (Emu80 dump, 2026-12-02)

Taken at `7BFB` (end of `LaunchDocking`, after frame 47 of `Launch/`, before
`BlockControl` is cleared and `GameMain` takes over). Same recipe as the
launch capture with only a breakpoint at `7BFB`. Front view, nothing in
any slot except the station (behind), planet straight ahead, sun behind.

Player / cockpit (`7041..707C`; each indicator byte is preceded by its
"shown on screen" copy):

| Addr | Name | Value | Notes |
|---|---|---|---|
| `7041` | `WhatOnScreen` | 00 | front view |
| `7042` | `HighAngleLR` | 00 | roll, bit 7 sign, 00..0F |
| `7043` | `HighAngleDU` | 00 | pitch, bit 7 sign, 00..0F |
| `7044` | `HighDeltaSpeed` | 07 | speed, 00..1F |
| `7046/7048` | `ShieldFront/Rear` | A0/A0 | bar values (full = A0) |
| `704A` | `Fuel` | A0 | bar value |
| `704C/704E` | `Temperature`/`TempLaser` | 00/00 | |
| `7050` | `Altitude` | A0 | |
| `7052` | `Speed` | 41 | bar value |
| `7054..705A` | `ShieldUnit1..4` | A0 x4 | energy banks |
| `705C/705E` | `RotateLR/DU` | 15/15 | indicator centre |
| `7060` | `Missile` | 00 | |
| `7061` | `InFreeSpace` | 00 | |
| `7062` | `IndDanger` | 04 | green, in flight |
| `7063` | `RndWord` | 7A2A | RNG state at this point |
| `707B` | `TypeOfPrint` | 00 | |
| `707C` | `BlockControl` | 00 | only set to 1 by docking; `7BFB` clears it again |

Sun and planet: 9 bytes each, per axis `low, med, hi` with bit 7 of `hi`
= sign (24-bit sign-magnitude). `PrnSunPlanet` copies each into
`CircleCrdXlow` (`74B4`) and projects it (`CalcPrnCrdSun`, `751F`); the sun
is a filled circle, the planet an unfilled one (plain circle, no meridians).

| Addr | Object | X | Y | Z |
|---|---|---|---|---|
| `7065` `SunCrd` | sun | +0x010827 (`27 08 01`) | -0x0F4D2A (`2A 4D 8F`) | -0x0589A2 (`A2 89 85`), behind |
| `706E` `PlanetCrd` | planet | 0 | 0 | +0x017F50 (`50 7F 01`) |

`BeginLaunch` sets the planet to Z = 0x018000 (X = Y = 0) and flips the sign
of `SunCrdZ_hi`; 11 frames of `CalcCrdSunPlanet` at speed 7 move it 0xB0
closer (16 per frame). Last circle drawn (`7C3A..7C3D`): `CircleCrdY` 00,
`CircleCrdX` 00, `CircleFlg` 0F, `CircleRadius` 6B (107) - the planet, centred,
crossing the left/right edges of the view (screen x 21..235).

Station slot `objCoriolis` (`6048`, 27h bytes; behind, not drawn):
`00 00 00 | 00 00 00 | F0 00 80` (X 0, Y 0, Z -0x00F0), orientation bytes
`+0E` = `+12` = `+16` = 7F, `+1D` C0, `+20` 40, `+22` F0, blueprint pointer
`+23/24` = 6A9D (Coriolis). Set by `BeginLaunch` (`ld ix,6048`).

Stars: `DataStars` (`A46C`), 16 records of 5 bytes
`Xh Yh speed Xl Yl` (`Xh`/`Yh` bit 7 = sign, magnitude 8.8 pixels from the
view centre). Star vars: `StarsAngleLR/DU` `99F7/99F8` 00/00,
`AdrDataStar` `99FB`, `StarsSpeed` `99FD` 04 (= `HighDeltaSpeed`/2 + 1),
`StarsPrevViewScr` `9A03` 00, `StarsNumPrn` `9A08` 10, `StarsRndCrd` `9A09` 55,
`StarsFastScroll` `9965` 00. Print buffer `StarsAdrPrnData` (`9A0A`, 16 x
`addr lo, addr hi, pixel byte`) points into the off-screen buffer at `C000`,
which uses the **Spectrum interleaved layout** (y = bits 12-11 : 7-5 : 10-8
of the offset). Screen pixel = (128 + Xh, 63 - Yh) for positive Y and
(128 + Xh, 63 + Yh) for negative Y (`Xh` signed the same way).

| # | raw | X | Y | speed | pixel |
|---|---|---|---|---|---|
| 0 | `90 11 30 D5 DE` | -16.83 | +17.87 | 30 | 112,46 |
| 1 | `26 16 0E 51 61` | +38.32 | +22.38 | 0E | 166,41 |
| 2 | `9B 05 EE 13 24` | -27.07 | +5.14 | EE | 101,58 |
| 3 | `96 10 3E 91 7D` | -22.57 | +16.49 | 3E | 106,47 |
| 4 | `4C 22 C6 D7 94` | +76.84 | +34.58 | C6 | 204,29 |
| 5 | `13 9C 19 6A 0C` | +19.41 | -28.05 | 19 | 147,91 |
| 6 | `94 08 86 5D 00` | -20.36 | +8.00 | 86 | 108,55 |
| 7 | `82 0F 42 63 1D` | -2.39 | +15.11 | 42 | 126,48 |
| 8 | `12 0D 2E 78 AB` | +18.47 | +13.67 | 2E | 146,50 |
| 9 | `A9 15 F6 25 ED` | -41.14 | +21.93 | F6 | 87,42 |
| 10 | `43 12 D6 54 59` | +67.33 | +18.35 | D6 | 195,45 |
| 11 | `29 80 CB 4D 6E` | +41.30 | -0.43 | CB | 169,127 (?) |
| 12 | `AF 9C 87 48 18` | -47.28 | -28.09 | 87 | 81,91 |
| 13 | `93 24 26 A7 97` | -19.65 | +36.59 | 26 | 109,27 |
| 14 | `30 13 A6 86 46` | +48.52 | +19.27 | A6 | 176,44 |
| 15 | `0F 87 35 5E 4E` | +15.37 | -7.30 | 35 | 143,70 |

**Negative-zero Y (star 11) is an original quirk, keep it.**
`StarCrd2AdrPrn` (`A2EF`) builds the buffer address from row
`h = 3Fh - Yh` (Y positive) or `h = 3Fh + Yh` with `set 3,d` (Y negative,
+0800h = lower half of the 128-row view); only bits 0-5 of `h` are used.
So negative Y gives row `64 + ((3Fh + Yh) & 3Fh)`: `Yh` = 1..3Fh lands on
rows 64..126 (= 63 + Yh), but `Yh` = 0 lands on row **127**, the view's
bottom border. `PrnStarsInBuff` (`A272`) XORs the pixel, so the star
punches a hole in the border line. Star 11 (`Yh` = 80h, Y = -0.43) sits
there in `Launch/44..47` (hole at x 166, 167, 168, 169), moving one pixel
right per frame while `Yl` grows too slowly to reach `Yh` = 1. X has no
such case: `80h - Xh` / `80h + Xh` is a plain 8-bit column, -0 and +0
both give x 128.
The stars came out the same in two separate launch runs (same tape, same
key timing), so they are reproducible from this state.

## Planet-only flight trace (Emu80 capture, 2026-12-02)

Reference for the planet-only space port: `scenarios/PlanetFlight/frame01..33.png`
(view crop) plus `trace.txt` (per frame: LR, DU, speed, SunCrd, PlanetCrd,
CircleCrdY/X/Flg/Radius). Frame 01 follows the launch end state above.

Recipe:
1. Reload the tape, launch as in "Station launch" (stop at `0x7BFB`).
2. NOP three calls in `GameMain` (`mem_write` `"000000"`): `0x728D`
   (`CalcAngSpeed4Prn`, so poked angles/speed stay), `0x730A` (stars),
   `0x7313` (laser/crosshair).
3. Breakpoint `0x731C` (`call CopyBuf2Screen`). Per frame: `run_to 0x731C`,
   `screen`, `mem_read 0x7042` and `0x7C3A`. At the stop the buffer is not
   copied yet, so the screenshot shows the **previous** frame: data of stop
   k pairs with the screenshot of stop k+1.
4. Poke controls between stops: `0x7042` = HighAngleLR (roll),
   `0x7043` = HighAngleDU (pitch), bit 7 = direction, low bits = rate.

Controls: 01-04 straight (speed 07, Z drops 10h per frame); 05-06 DU 08;
07-18 DU 0F (planet climbs and leaves the top, Y hi reaches 01 at 18);
19-22 DU 8F (comes back from the top); 23-28 roll LR 0F (centre moves left,
`Flg` 0F to 0E); 29-33 DU 8F. The sun never appears in the view; its Z goes
negative at frame 33 (`6B 59 80`). Pitch changes Y/Z only, roll X/Y only
(Z steps exactly by speed during the roll).

## Rear view after launch (Emu80 capture, 2026-12-02)

`x-elite-zx/RearLaunch/01..70.PNG` + `trace.txt` (per frame: station slot
`6048`, ship slot `606F`, 39 bytes each, and `7041..7044`). Recipe: launch
as in "Station launch" (stop at `7BFB`), NOP `730A` (stars) and `7313`
(crosshair), tap `2` (Rear View), breakpoint `731C`; same pairing rule as
the planet trace (data of stop k = screenshot of stop k+1). No keys held.

What happens: frame 1 shows only the station's slot (station Z 4Eh), the
station rolls every frame and recedes 1Ah per frame (Z 4Eh..850h over 70
frames, about 50 px wide at the end). A ship is launched from the station
into slot 1 (`606F`) at frame 4, flies out right behind us (big in frames
5-14), leaves the view about frame 29 and is a dot near the bottom edge in
68-70. Slots from `6096` on stayed empty.

**Full-state recapture: `scenarios/RearLaunch/`** (use this one).
Same recipe; frame 0 = first `731C` stop after the view switch, frame k
data = stop k+1, picture k = screenshot at stop k+2. `state0.txt` = frame-0
dump of `6000..61FF`, `7000..70FF`, `E2AC..E2FB`; `trace.txt` = frames
0..70, each `7041` (64 bytes: view, angles, speed, `RndWord`, `SunCrd`,
`PlanetCrd`) and `6048..60C7` (slots 0-2). Pictures equal `x-elite-zx/RearLaunch`
shifted by one frame (new k = old k+1, 69/69 identical), so the run is
reproducible. `RndWord` = 7A2A at frame 0; ship in slot 1 from frame 4;
slot 2 and later stay empty (a stale intro-ship slot at `6159` and the
pointer tables never change). `mem_read` takes `len` up to 4096.

**Speed after launch is 0Ch, not 7.** `7044` (`HighDeltaSpeed`) reads 07 at
`7BFB`, but the first `CalcAngSpeed4Prn` in `GameMain` sets it from
`DeltaSpeed` = 0Cxxh. (The planet trace poked 07 with that call NOPed.)

## Coriolis in the right view (Emu80 capture, 2026-12-02)

`scenarios/CoriolisRight/`: start from `x-elite-zx/ELITE128-Coriolis-Right.SNA`
(`emu_load file=...`), NOP `730A` (stars) and `7313` (crosshair), breakpoint
`731C`. `trace.txt` lines 0..21 (state after frame k: `7041` 64 bytes,
`6048..60C7`, `ED35` = `IntRnd_A2` seed word, `DA0E` = `FrameCounter`),
`frame00..20.png` (frame k's picture), `state0.txt` (stop 0: `6000..61FF`,
`7000..70FF`, `E2AC..E2FB`). Captured with `tools/emu80.py` (a Python client
for the Emu80 MCP server: screenshots and dumps go to files, not the chat).
The SNA is saved mid-frame (PC `FEFE`, slots 0-1 already moved, slot 2 not):
loaded with `autorun=false` it equals stop 0 except slot 2 `+10h`, same seed
and `FrameCounter` -- stop 0 completes that frame, no frame is skipped.

What is there: `WhatOnScreen` = 3 (right view), speed 0 (`HighDeltaSpeed`
00, objects come 2 closer in Z per frame), no turning. Slot 0 = Coriolis at
X +0BA9, Y +0004, Z +0578..054E, rolling (`+1D` = C0), partly visible at the
left edge. Slots 1 and 2 = two Python traders (`68E6`), far away and outside
the view, both steered (`+20` = C0), so their `ReactionObject` runs; the seed
changes only a few times (`7967` until frame 9, then `9160`, ...).

## Coriolis and Python in the right view (Emu80 captures, 2026-12-02)

`scenarios/CoriolisPythonRight/` from `x-elite-zx/ELITE128-CoriolisAndPython-Right.SNA`,
same recipe as "Coriolis in the right view", 40 frames; `trace.txt` also has
`60C8` (28 bytes) so slots 0-3 are complete. Slot 3 (`60BD`) is the visible
Python (X +0B4F, Z +010E); slots 1-2 Pythons are off-view. No AI action:
nobody within `TestObjInRadius`, nobody aggressive.

`scenarios/PythonAttackRight/`: the same SNA with slot 3 `+21` (`60DE`) poked
20 -> 24 (aggressive) after loading. Slot 3 runs `MoveObjToPlayer` and
turns (`+1D`/`+1E` change every 4th frame), `PlayerPirate` = 1 makes slots
0-2 aggressive from frame 2, slot 1 decelerates (`+1C` = FE). Frame 16:
the station launches a Viper (`6E1B`, energy 8Ch) into slot 4; no other
spawn up to frame 61. Recaptured for that with 60 frames and all 7 slots
(`6048..6158` in five blocks) plus `F2C9` (`RotateSKOobj` toggle) and
`DA14` (`PlayerPirate`); slots 0-3 identical to the first capture.
Spawn addresses: `AdrDataShips` = `6180` (19 x 4 bytes: `C3`, blueprint
word, class), `SetObjInSlot` = `F2FB`, `PatternObject` = `F2A1`,
`byte_F2C9` = `F2C9`. `ReactionObject` reaches `CallFunctionObj` through
`CallFunction_Obj`, which saves `ix`/`iy`, so the launching slot carries on
normally in that frame. Measured in
frame 5 at `MoveObject` (`F9FA`, `ld d,a` at `FA33`): slot 1 deltaCrd in
`0948 8EC1 95B4`, normalized `2AAF C3DA E3D0`, `LenVector` `1BD5`,
h/l/d = 7D/07/8E.

## Sun in the front view (Emu80 capture, 2026-12-02)

`scenarios/SunFront/` from `x-elite-zx/ELITE128-Sun-Front.SNA` (`autorun=false`):
NOP `728D` (`CalcAngSpeed4Prn`), `730A` (stars), `7313` (crosshair);
breakpoint `731C`; `7042`/`7043` poked before each frame (frames 1-2 still,
3-40 roll LR = 0F: N/M; S/X pitch moves the sun out of the view at once).
`trace.txt` line k = after frame k: `7041` (4), `SunCrd` `7065`, `PlanetCrd`
`706E`, `Circle` `7C3A` (4), slots `6048` (156), seed, `FrameCounter`.
Frame 00 still shows stars (the NOPs act from frame 1). Speed 0 but the sun
still comes 2 closer per frame. The sun (radius about 10) circles the centre
and never touches an edge; the planet is behind; the station and Pythons in
the slots are not in the view.

`scenarios/SunFront2/`: same recipe from `ELITE128-Sun-Front2.SNA` (sun
crossing the top edge), frame 1 still, 2-45 roll LR = 0F: the sun swings
down the left side and crosses the bottom edge around frames 22-31.

## Planet filling the front view (Emu80 capture, 2026-12-03)

`scenarios/PlanetClose/` from `x-elite-zx/ELITE128-Planet-close-Front.SNA`,
same recipe as "Sun in the front view" (NOP `728D`/`730A`/`7313`, controls
poked into `7042/7043` before each frame), DU = 0F from frame 3 (S/X pitch;
rolling with N/M keeps the planet off the edges). 48 frames: the planet
centre starts on screen with the whole view inside the circle (nothing
drawn), the edge rises from the bottom (4-20), from frame 17 the centre
is far above (`CircleCrdY` 91..C9, radius FF, flags 07) and from 21 the
Z80 returns at `loc_7D48` without drawing; the dot from frame 40 is the
far Coriolis (slot 0, Z ~ 9900h). Trace lines as for the sun capture.

## Station gate up close, docking (Emu80 capture, 2026-12-03)

`scenarios/CoriolisClose/` from `x-elite-zx/ELITE128-Coriolis-close-Front.SNA`
with the station's `+21` (`6069`) poked 04 -> 00, same recipe as the planet
capture (controls 0, speed 5), trace lines with all 7 slots (`6048`, 273
bytes), `F2C9` and `DA14`. Slot 0 Coriolis (X -18h, Y +16h, Z 01A3h falling
by 0Ch per frame; nose `+0A/+0C/+0E` = 14/8F/FE), slot 1 Python far off.
The gate fills the view by frame 13; in frame 21 the ship docks: the view
is cleared, the docking tunnel runs, frame 22 is the Commander screen.
Without the poke the station is hostile (`+21` bit 2) and the same approach
ends in Game Over: `CollisionWithObj` (`loc_EAD8`) kills the player on a
hostile station whatever the angle. Docking condition there, inside the
collision box (`iy+1`): nose `+0E` bit 7 set, Z positive, not hostile, and
2 x `+0A`, 2 x `+0C` (8-bit) < 3Ch -> `ManualDocking` = 1; >= DCh kills,
in between damages the front shield.

## Sun on the side edges (Emu80 capture, 2026-12-03)

`scenarios/SunOnEdge/` from `x-elite-zx/ELITE128-SunOnEdge-Front.SNA`, same
capture recipe as `CoriolisClose` (no pokes), 72 frames: 1-2 still, then roll
LR = 0F. Sun radius 0Ch (`7C3A` flags 0C-0F); it leaves the left edge, goes
round via the bottom edge, is on the right edge around frames 25-33 and back
on the left around 56 (one full turn of the roll in ~55 frames). Filled
side-edge clipping in the Z80: `CalcAddr_rClip` with `FillCircle` = 0 parks
`l` on column 31 (`or 1Fh`, not patched for the map) with c = 0;
`half_rClip_Fill` fills the bytes strictly between `e` and `l`;
`half_lClip_Fill` fills from `e` (column 1) up to `l`.

## Station launching Vipers (Emu80 capture, 2026-12-03)

`scenarios/CoriolisLaunch/` from `x-elite-zx/ELITE128-Coriolis-close-Front.SNA`
(station `+21` = 04: hostile, the player had fired at it) with the speed
`7044` poked to 0, capture script as for `CoriolisClose`, 60 frames. Vipers
(`6E1B`) leave the gate into slots 2, 3, 4 at frames 25, 29, 33 (after
renumbering), `PlayerPirate` goes to 1; frame 38 the slot-3 Viper reaches
Z = 2Eh and hits the player (energy 0; `CollisionWithObj`). Emu80 stopped
twice at `731C` after frame 12 with identical state (no game frame in
between); that stop and its stale picture were removed and the rest
renumbered (noted in `trace.txt`).

## Coriolis crash and Game Over debris (Emu80 capture, 2026-12-02)

One run from `x-elite-zx/ELITE128-Coriolis-crashing.SNA` (`autorun=false`):
NOP `730A`, `7313` (GameMain stars, crosshair) and `735A` (`PrintStars` in
the Game Over loop). `scenarios/CoriolisCrash/`: breakpoint `731C`, lines
0..20 (station Z drops 2Eh per frame at speed 22h); the collision happens in
frame 21 and `731C` is not reached again until the game restarts.
`scenarios/Shipwreck/`: Game Over loop (`7354` `ld b,1Eh`; `loc_7356`:
`ClearScrBuffer`, `PrintStars`, `MoveAllObjects`, `Process_LaserECM`, "Game
Over" text, `CopyBuf2Screen` at `7377`); line 0 at `7356` (after
`SetShipwreck`), line k at the k-th `7377` stop; frame 30's picture at
`737D`. Wreck: slot 1 Cargo (`63E5`), slots 2-3 Alloys (`68A7`), speed 0.
Slot 4 is a Viper (`6E1B`) in the crash run and empty (energy 0) after it.
`PlayerPirate` = `DA14` (1 in this SNA, stays 1).
Trace lines: `7041` (4), slots `6048` (8 x 27h bytes), `ED35`, `DA0E`.

## Circle clipping captures (Emu80, 2026-12-02)

Variables: `CircleCrdY` `7C3A` (c), `CircleCrdX` `7C3B` (b), `CircleFlg` `7C3C`
(e), `CircleRadius` `7C3D` (d), `CircleCrdY_temp` `7C3E`, `FillCircle` `7C49`.
Entry `PrnCircle_NoFill_NoRadius` = `7D04` (returns with `ei`).

Capture driver, written to `5000` (bottom screen third, outside the compared
rows) and run with SP = `FFE6`, PC = `5000`:
`CD 5F 74` (ClearScrBuffer), per circle `21 c b 22 3A 7C 21 e d 22 3C 7C AF 08
CD 04 7D` (set variables, `xor a / ex af,af'` so AF' carry = 0, draw), then
`CD 98 73 F3 18 FE` (CopyBuf2Screen, park). Run ~400 ms, screenshot.
Cases (X, Y, flags, R) and the path each takes are listed in the Neon test
data (same table) and `x-elite-zx/Circles/01..14.PNG`:
1 one-side R+L (60,10,0F/0E,40); 2 one-side R lower + sub7EAE L; 3 sub7EAE R
+ sub7F5F down; 4 sub7F5F up + sub7E14 (R=250); 5-6 L7EE2 all four l/r
up/down (10,50,R=120); 7-9 L7E6A (10,50,R=160); 10-11 sub7ED8 four variants
(80,50,R=60); 12-13 sub7E60 (7C,50,R=255); 14 L7E1E left (10,10,0E,150).

## Second intro ship (Emu80 capture, 2026-12-02)

The title screen has two loops in `BeginGame`:

1. `71A2` (no `halt`): Cobra Mk III (`CallFunctionObj(79h)` = `SetShip4Intro`
   for type 7), text "Load New Commander (Y/N)?". Y opens the save/load menu.
   Any other key falls through to `71C8`, which waits for the key release.
2. `71CE`: `nShipOnPreview` (`7286`, starts at 6) += 1;
   type = `(n & 7) + 1`, + `0Ah` if < 6; `CallFunctionObj(type*16 + 9)`
   puts that ship in the intro slot (same `SKO4Intro` orientation, Z = 0x0200).
   Loop `71E5` (ClearScrBuffer, `PrnTitTxtSpace` "Press Space, Commander",
   `RotateIntroObj`, CopyBuf2Screen, **`halt`**) runs until Space or a
   joystick fire starts the game.

The ship does not change while the second loop runs; `nShipOnPreview` only
advances each time `BeginGame` runs again (after death/restart). Order
from n = 7: Python (8), Asp (0B), Fer-de-Lance (0C), Thargoid (0D),
Sidewinder (0E), Krait (0F), Viper (6), Cobra (7). On the first run the
second ship is the **Python** (`A = 89h` at `71E2`; slot blueprint pointer
`68E6`).

Capture recipe: load the tape, run to `71A8`, tap any key (not Y), run to
`71E2` (breakpoint), then run to `71EB` once (that frame has no rotation
yet). After that, each `run_to 71EB` + screenshot is the next frame
(frame N = N-th `RotateIntroObj` after `SetShip4Intro`). Taking the
screenshot at `71F1` (right after CopyBuf2Screen) catches the display
mid-refresh (dotted lines); `71EB` comes after the `halt`, so it is clean.
Frames 1-32 are saved as `x-elite-zx/IntroPython/01..32.PNG` (cropped to
the 256x192 paper; lit pixels are 192,192,192). The Neon port matches all
32 pixel for pixel (2026-12-02).

## Other intro ships (Emu80 captures, 2026-12-02)

Frames of every ship in the preview cycle, in `x-elite-zx/`, cropped like
`IntroPython/` (256x192, frame N = N-th `RotateIntroObj` after
`SetShip4Intro`):

| Dir | Ship | `nShipOnPreview` before the key | Frames |
|---|---|---|---|
| `IntroAsp` | Asp Mk II (type 0Bh) | 7 | 18 |
| `IntroFDL` | Fer-de-Lance (0Ch) | 8 | 17 |
| `IntroThargoid` | Thargoid (0Dh) | 9 | 16 |
| `IntroSidewinder` | Sidewinder (0Eh) | 0Ah | 16 |
| `IntroKrait` | Krait (0Fh) | 0Bh | 16 |
| `IntroViper` | Viper (type 6) | 4 | 16 |
| `IntroCoriolis` | Coriolis station (blueprint 0), patched | - | 32 |

Recipe: load the tape, run to `71A8`, clear breakpoints, write the pre-key
value into `7286` (`mem_write` needs `0x7286`: a digit-only string is read
as decimal), set a breakpoint at `71EB`, run, tap a key twice (the first tap
is often missed), then `run_to 71EB` once (frame 0) and `run_to 71EB` +
screenshot per frame. Cobra (type 7) is the first-loop ship (`Intro/`).

Coriolis: not in the cycle. Break at `F5DF` (the `call SetObjInSlot` inside
`SetShip4Intro`; `A` = blueprint id = type + 2) and set `A = 0` (the
`AdrDataShips` entry 0). At the intro's Z = 0x0200 the station is far
larger than the viewport, so every frame is heavily line-clipped.

### Non-ship objects (Emu80 captures, 2026-12-02)

Same format, 16 frames each, forced through `F5DF` (`A` = blueprint id):

| Dir | Object | `A` |
|---|---|---|
| `IntroMissile` | Missile | 1 |
| `IntroEscapePod` | Escape pod | 2 |
| `IntroAlloys` | Alloys | 3 |
| `IntroCargo` | Cargo canister | 4 |
| `IntroMinerals` | Minerals | 5 |
| `IntroAsteroid2` | Asteroid | 6 |
| `IntroAsteroid1` | Asteroid ("hermit") | 7 |

Recipe: load tape, `run_for 25000` with a breakpoint at `71A8`, then
`bp_clear`, `bp_set F5DF`, tap a key ONCE, `run_for 3000` until it stops at
`F5DF` (if `regs_set` says "CPU is not paused" the tap missed - reload and
redo), `regs_set af 0x0N08` (the `0x` prefix is required: `"0508"` parses as
decimal), `bp_clear`, `bp_set 71EB`, `run_to 71EB` twice, screenshot =
frame 1, then `run_to` + screenshot per frame.
`IntroAsteroid1` and `IntroAsteroid2` are pixel-identical: the hermit shares
the asteroid geometry.

## Line clipping captures (Emu80, 2026-12-02)

`PrnLineInBuf_clip` = `EE10`: HL = point1, DE = point2 (H/D = X, L/E = Y,
magnitudes from the view centre), C = hint (bits 0-1 point1, 2-3 point2:
bit 1 = X left, bit 0 = Y down; screen X = 7Fh +/- X, Y = 3Fh -/+ Y). Driver
at `5000` (SP = `FFE6`, PC = `5000`, run ~400 ms, screenshot):
`CD 5F 74`, per line `21 L H 11 E D 0E C CD 10 EE`, then
`CD 98 73 F3 18 FE`. Row 128 of the screenshot shows the driver bytes
themselves; compare rows 0-127 only. Lines are drawn into the full width
(x 0..255), outside the x 8..247 box too.
`x-elite-zx/Lines2Clip/00.PNG` = empty screen (box only), `01..12` = 5
random lines each with both ends off screen, `13..24` = 5 corner-cutting
lines each (many end in `loc_F040`, nothing drawn). The same lines are the
Neon `LTData` table (`LINE_TEST = 1`).

## Player laser capture (Emu80, 2026-12-05)

`scenarios/Laser/` from `x-elite-zx/ELITE128-CoriolisBehind.SNA` (`autorun=false`,
front view, speed 0Fh, station behind): NOP `728D` and `730A` only -- `7313`
(`call ED3F` = `Process_LaserECM`: crosshair + `FireLaser`) stays. Before each
frame `7042/7043` = 00 00 and `FC11` (`ControlKey3`) |= 1 (bit 0 = A; `FireLaser`
clears it). Breakpoint `731C`, frame k = screenshot at stop k+1. Pulse laser:
`TempLaser` (`704E`) +8 on a shot, -2 per frame, `byte_EA50` = 1 after a shot;
it fires every other frame. Trace adds `704C` (3), `EA50`, `FC11`, `7078`.

## Hyperjump arrival (Emu80, 2026-12-06)

Addresses: `SearchNearPlanet` ACB3, `FuelToPlanet` AC49, `Pilot_Fuel` A844,
`PlanetData0-2` AC0F, `plNameDest` AC40, `Pilot_CrdXTarget`/`YTarget`
A87D/A87E, `Pilot_CrdXSystem`/`YSystem` A85B/A859, `sub_D6B3` D6B3,
`loc_D814` D814, `GenerateProductPrice` AE96, `J_Drive_Coriolis` 7078.
Recipe: `ELITE128-Sun-Front.SNA` (`autorun=false`, Lave 20,173), break,
target A87D = `1E A8` (30,168), push D6B3 as return address, PC = ACB3,
iff 0, run to D814. Result (Zaonce, FuelToPlanet 38h, PlanetData
`80 B9 B8 21 1D A4`): `SunCrd` `00 00 81 00 00 01 00 00 85`, `PlanetCrd`
`00 00 81 00 00 81 00 00 04`, slot 0 `00 00 81 00 00 81 00 80 02`, +0E/+12/+16
= 7F, +1D = C0 (galaxy 1: not touched). The Neon `JumpArrive` gives the same.

## Docking: NewJumpDockingCrdObj (2026-12-06)

Fresh game, launched (key 1), in flight a few seconds; `ManualDocking`
(DA15) = 1 docks on the next frame via `GoDocking` loc_70FB. Breakpoints
7108 (entry, `ld iy, 7065`) and 7105 (after it, `jp 7AF8` =
`LaunchDocking`). Note: an exec breakpoint at the current PC keeps
stopping there -- clear it before running on.

- SunCrd (7065, 9 bytes) before: `27 08 01 2A 4D 8F 86 8B 85`
- station slot (6048, 9 bytes): `00 00 00 00 00 00 D4 02 80`
- SunCrd after: `27 08 01 2A 4C 8F 86 88 85`

`A80D` = `CrdXPrnSymbol` (PrnMsgOnVS D4D1: `ld (A80D), hl`).
