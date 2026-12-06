# Port Status and Bug Log

State of the port (as of 2026-12-02): intro ship, hyperjump tunnel and
no-fill circle clipping; what was fixed and why, what was ruled out, and what
is still open. Companion docs: `CLAUDE.md` (workflow/gotchas),
`Elite-Z80-Ground-Truth.md` (capturing ground truth from the real Spectrum
game in Emu80 over MCP; `ZESARUX-Remote-Control.md` is the older ZEsarUX
route), `NeonBTL-Debugger.md` (headless Neon runs), `spectrum-elite/` (Z80
algorithm notes).

## Where things stand

- **2026-12-06: docking computer (key C), plan steps 1-2.** Key C sets
  `ControlKey3` bit 7; `FMNext` (Z80 `GoDocking` loc_70CF) takes and clears
  it, and docks through `FMEsc` when the station is near (`CoriolisNear`),
  the computer is fitted, in flight, no hyperjump pending and the station
  not hostile (slot +33. bit 2); `AutoDocking` = 1 shows "Docking
  Computers On" in the tunnel's phase B, cleared in `LaunchState`.
  `GoDocking` is skipped while `InFreeSpace`. Checked headless: C without
  the computer does nothing; with it (poked) the tunnel with the blinking
  message, then Pilot Info. `NewJumpDockingCrdObj` (all docking paths,
  in `FMEsc`): the sun relative to the station, kept for the next launch;
  Emu80 capture (dock right after launch) SunCrd 27 08 01 2A 4D 8F 86 8B
  85 + station Z 8002 -> 27 08 01 2A 4C 8F 86 88 85, the Neon gives the
  same bytes. The Esc docking shortcut is removed; refusals checked
  headless (no computer, station far, hostile, hyperjump countdown). Not
  ported: buying the computer. Fixed on the way: Pilot Info ran
  the equipment together ("Docking Computersfront Pulse Laser") --
  `PrnMsgSPifNZ` returned after the name, the Z80
  `PrintMessage_SP_ifAnotZero` falls into `sub_D1A6` (CR/LF, X = 5).
- **2026-12-06: flight message line, core engine.** `SetPrnMsgOnVS`
  (after the view title / on menu screens), `PrnMsgOnVS`,
  `SetMsg4PrnViewScr` / `SetMsgColNum` (= `loc_D4B8`),
  `ResetBattleMessages` (`LaunchState`, `HyperspaceBegin`), and the
  contiguous 9-entry table `MissileJammed`..`NoFuel` (ELCOD2; the Z80's
  8th entry is `FlgPrnNumber`/`DigitsInNumber`, here a dummy word). A
  message shows for 11 frames (old `msgTimeLife` 14..4) then a 3-frame gap,
  text row 0Eh, views only -- checked headless: "Incoming Missile" (78h,
  col 7) in exactly 11 consecutive frames, "Fuel Leak!" (1Fh, col 0Ah).
  Raised: `ShipLaunchMisile` (enemy missile), `CargoFound`, `NoFuel`
  (`SetFuelZero`, "Fuel Leak!"), `DestDeviceCargo` (`HeavyDamage`:
  `nMsgDamage` 6Ch+e / CCh+e, nothing while msgNumber = FDh; checked:
  "Fuel Scoops Destroyed"), GoJump C0h "Hyperspace -- <name>" (21 frames,
  col 5) and C1h "Hyperspace Range ?" (col 6). The damage print moves the
  cursor 3 columns right unless nMsgDamage = 73h (Z80 `inc (A80D)` x3;
  A80D = `CrdXPrnSymbol`, confirmed in Emu80: D4D1 `ld (A80D), hl`). `SetSecondaryMsg` (odd blink
  frames): "Energy Low" (bank 4 < 9Fh, cloak off), fuel scooping (+1 fuel
  and "Fuel Scoops On" per message cycle; checked 40 -> 42 in 20 frames),
  docking computer (`AutoDocking`, never set yet), the mission timer
  (`msgTimePause`; no missions). Not ported yet: `SetAtrViewScr`,
  `PrintIndDanger`, FX_Beep, `SetAtrCocpitDevice`, the missile/bounty/
  rating setters (plan: `docs/Flight-Message-Line-Plan.md`).
- **2026-12-06: hyperjump from space (key H in flight).** Literal ports in
  ELCOD2: `GoJump` (H branch; target = system nearest the map cursor via
  `SearchNearPlanet`, ELCOD3 under `BANKUI`), `PrnCountdownJump` (from
  `PrnMsgOnViewScr`, now also called on menu screens; digits at text
  (1,1), cells cleared first on menus), `HyperspaceBegin` + `sub_D65A`
  (fuel, legal status / 2), `JumpArrive` = `sub_D6B3` (system data,
  market, sun/planet high bytes from `PlanetData0-2`, station slot next to
  the planet, aggression test outside galaxy 1), `JumpLand` = `loc_D814`,
  `JumpTunnel` = `sub_79A3` (view path after `ProcessLaserECM`).
  `JumpKeyFlg` (= `byte_7C39`) blocks the collision docking until the
  next arrival, as on the ZX. Docked H = `JumpDocked` (ELCOD3): "DOCKED"
  message, a ~0.7 s busy pause, Pilot Info -- the old confirm-prompt
  shortcut `Cmd_H_HyperJump` is gone. Not ported: sound, witchspace (`RndWord` = F9h jumps normally), G,
  missions, `CalcStarsForTonnel`, `PilotPlanetData`. Checked headless
  (Lave -> Zaonce, 5.6 LY): countdown in a view and on a menu screen,
  the tunnel, the new planet, fuel bar. Compared with the ZX (Emu80,
  `Elite-Z80-Ground-Truth.md` "Hyperjump arrival"): `SunCrd`, `PlanetCrd`
  and station slot +00..+1D identical for Zaonce (Z-offset branch). Not
  yet covered: the X-offset branch (`PlanetData2` bit 0 = 0) and the
  galaxy > 1 aggression test.
- **2026-12-06: shield damage and energy.** Literal ports in ELCOD2:
  `Damage2Pilot` (Z80 A572), `DecEnergyPlayer`, `DecEnergyShieldFR`,
  `HeavyDamage`, `SetFuelZero`, `EnergyRecovery`, new `IntensityDamage`.
  Called every flight frame as in the Z80: GameMain calls `Damage2Pilot`
  on the menu-screen path (after MoveAllObjects / Process_LaserECM), and on
  the view path `Process_MissBombEPod` falls into it (after
  UpdateAllIndicators, before PrintCompass) -- IDA lists no xref for the
  fall-through, so it first looked menu-only. Emu80, Fight-Front SNA: hit in
  the front view (return 732B), front shield damage 7. `HeavyDamage` `HeavyDamage` maps the Z80 save-layout index to the Neon
  variables (table `HDEquip`; cargo = `PilotCargo` + n-5); no escape pod
  byte on the Neon; messages, `SetAtrCocpitDevice`, `NoFuel`, the
  `msgNumber` = FDh check and `SetIndStation` not ported. Headless:
  WhatOnScreen poked to 5 in flight, DamageFrontShield = 30h at
  `Damage2Pilot`: ShieldFront A0 -> 0, bank 1 A0 -> 70h, next frame 71h.

- **2026-12-05: docking at the station gate.** `CollisionWithObj` sets
  `ManualDocking` (Z80 `DA15`); `FlightMain` (`FMNext`, Z80 `GoDocking`)
  clears it and runs the docking sequence (`FMDock` -> the `FMEsc` code:
  docking tunnel, then docked). `LaunchState` clears it. Emu80 check on the
  CoriolisClose SNA: written at `EB0F` in frame 22 (station Z = 9B < A0h,
  gate square), the old note "docks in frame 21" was off by one. Scenario
  14 extended to frame 22 (`expect ManualDocking` 00/01); its
  `frame22.png` is the docked screen (the next ZX stop came after docking),
  so new scenario keyword `no_picture 22` makes it numbers only. Headless:
  `ManualDocking` poked in flight -> tunnel -> Commander screen. Not
  ported: `byte_7C39` (a jump key blocks docking; no jump in flight yet),
  the docking computer. Esc still docks at once (shortcut).

- **2026-12-05: Game Over.** `FlightMain` ends each frame at `FMNext`:
  `PlayerGameOver` <> 0 (a crash, the sun) runs `FMGameOver` (Z80 GameMain
  `loc_732B`): speed 0, `CopyScaner2Scr`, `SetShipwreck` (all slots empty,
  `ObjSpawn` 16h cargo + 15h two alloys at the player: new
  `SetPlayerCargo`/`SetPlayerAlloys`, `SetPlayerObj`, `RndDirectionObj`),
  the cockpit after a menu, 30 frames of the wreck with "Game Over"
  (group 2 message 9), a clear view, `ClearAroundObj`, then the title
  screen (`START2`, fresh stack). Deviations: no sound, 25 cleared frames
  for the Z80's 50 halts, no `BlockControl`, the commander is not reset
  [GROW]. New scenario 20 (`ShipwreckSet`, numbers only): CoriolisCrash
  line 20 -> `SetShipwreck` -> Shipwreck line 0, slots and seed (2C95 ->
  29F5) exact. Pitfall found: a step that draws changes the slot -- the
  draw writes the third axis back (`CalcMatrixRotate`, `OPObj`), so a
  state captured before the first draw must be checked without drawing.
  Headless: game over forced in flight (poke `PlayerGameOver`), wreck and
  text shown, then the intro.

- **2026-12-05: `CollisionWithObj`.** Literal port (Z80 EA53) called by
  `ObjMoveAll` after `ObjMove` (`loc_DBA3`): within the collision distance
  (blueprint +1; B4h for small objects; +100h for a missile aimed at the
  player) on X, Y, Z -- Z80 quirk kept: X/Y compare only the low words, the
  high bytes +2/+5 are not checked -- a small object is scooped or rammed,
  the station docks (`ManualDocking`), damages the front shield or kills
  (`PlayerGameOver` = 0Fh), anything else is rammed (50h damage, slot
  freed). Also `OffTargetMissiles` (the player's missile lock part not
  ported) and `AddFoundCargo` (no message). Scenario 11 gained frame 20
  (no ZX picture: the old note "collision in frame 21" was wrong; the
  `731C` stop after frame 20 still comes before the Game Over check):
  Z = 9E < A0h, hostile station, `PlayerGameOver` 0F; 9/9. Scenario 12
  sets `PlayerGameOver` 0F (the game-over loop; else the debris at the
  player would be rammed). `runscen.py` skips pictures for frames with no
  ZX screenshot; `tools/scen_pass.png` regenerated for the new palette.
  Shield damage: see `Damage2Pilot` above. `PilotFreeCargo` is 0 (the
  market does not keep it), so scooping rams.

- **2026-12-05: radar (scanner) works.** `PrintObjScaner` +
  `CopyScaner2Scr` (Z80 same names), called after the view in `FlightMain`
  and the scenario steps; `FlgObjNear` from `ObjMoveAll`
  (`CalcFlgObjNear`). Closed forms replace the Z80 screen-byte walk: column
  123+X / 124-|X|, row 165-Z, stick of |Y|, marker x-2..x. The clean
  scanner is restored from the HUD picture (a stray intro-frame dot at
  79,176 was removed from `neon-cockpit.png`). Z80 quirk kept: for |X| = 4
  the byte-step count is 0 and `djnz` runs 256 times, moving the dot one
  pixel row (down for X > 0, up for X < 0) -- found by scenarios 8 and 16.
  Scenario 12 (Shipwreck) masks the radar: the Z80 game-over loop does not
  call `PrintObjScaner`, so its radar stays frozen. The scanner mask is gone
  from `HUD_MASKS`; still masked: bars, missiles, condition, compass,
  station "S".
- **2026-12-05: scenarios check the HUD.** `ScnStart` draws the cockpit
  (`CLS` + `DrawHUD`); `runscen.py` compares rows 128-191 by colour class
  outside `scencmp.HUD_MASKS` (bars, missiles, condition disk, scanner
  contents, compass, station "S": not ported). All 19 scenarios: HUD
  exact. Remove a mask when its routine is ported (docs/Scenario-Tests.md).
- **2026-12-05: sun/planet in all four views.** `CalcPrnCrdSun` was front
  only; now a table `CPCViews` gives per view the depth axis (Z front/rear,
  X left/right) and its required sign, and the horizontal axis (X / Z)
  with which sign means the right half (Z80 `loc_75D3` rear, `loc_7601`
  left, `loc_76AD` right). The depth's sign bit is cleared for the
  division and radius, as the Z80 stores `CircleCrdZhigh`/`XHigh` & 7Fh.
  Scenario 19 PlanetLeft 3/3; front scenarios 2, 9, 13, 16, 17 unchanged.
  Rear and right views have no sun/planet scenario yet.
- **2026-12-05: view title ("Front View" etc.).** `PrnMsgOnViewScr`
  (Z80 `PrnMsgOnViewScr`/`PrnTxtOnViewScr`): every frame after
  `PrnSunPlanet`, in views 0-3, message 60h+view then AFh at text column
  0Ah, row 1, XOR like the Z80 buffer print. In `FlightMain`, and in
  `StepFlight` behind `TitleOn`: scenarios 13-18 set it and no longer mask
  the title (`mask_rect 80 8 176 15` removed); all pictures exact. Not
  ported: `SetPrnMsgOnVS` (timed message line at row 0Eh, countdown,
  danger indicator). The scenario result line now resets the text cursor.
- **2026-12-05: flight loop (`FlightMain`).** Key `1` docked ->
  `LaunchState` -> `FlightMain`, the in-flight branch of the Z80 `GameMain`,
  one pass per frame: keys (hold latch `FLHOLD`, `KeyCtrl_Move` x
  `FLTICK`), `CalcAngSpeed4Prn`, `CalcCrdSunPlanet`, `CalcCrdCoriolis`; in a
  view: clear, `PrnSunPlanet`, `ObjMoveAll`, `DrawAllSlots`,
  `ProcessLaserECM`; on an info screen (4+) objects move, nothing is drawn.
  Keys: N/M, S/X, Space, /, A fire, E ECM, 1-4 views, I/O/P/K/L/Enter info
  screens (map cursor keys on the maps), Esc = dock at once (test
  convenience: `IndDanger` = 0, Pilot Info; a second launch flips the
  moved sun again). Checked headless: front view planet + crosshair, laser
  beams, rear view station, info screen and back, roll, Esc. `FLY_TEST`
  now just calls `Cmd_1_Launch`. Missing: stars, HUD, scanner,
  indicators, compass, page flipping (flicker), docking, collisions with
  the player, hyperjump from flight, laser hits.
- **2026-12-05: Saturn loading picture.** `ELBSAT.MAC` (the BBC Elite
  loader Saturn, first written for the UKNC) adapted to the Neon: 2bpp
  `PlotPixel` into the ELBOOT screen area (game rows = area rows 8-199,
  Y clip 192), `SatClear`, ring loop fix. ELBOOT calls it after the
  palette, before `LOAMAI`; the picture stays until the game clears the
  screen (no key wait). Symbols renamed to be unique in 6 chars (ELBOOT
  has no `-ysl`); `-yus` added to the ELBOOT assembly. Verified headless:
  disc, ring with occlusion and stars, then the intro.
- **2026-12-05: overlays everywhere, picture inside ELCOD5.** The cockpit
  picture is now plain `.BYTE` data (`ELHUD.MAC`, label `HUDPIC`) at the
  start of ELCOD5; `ELHUD.LZS`, `HUDLEN`, `HUDMAP`, `ELOVL` and the
  one-image build mode are gone. Scenario builds use the overlays too
  (no ELCOD3 stubs): `ScnStart` maps 3D, the HUD calls in `ELCODT.MAC` are
  wrapped in `BANKHUD` ... `BANK3D` (`ScnScaner`). Same sizes; game runs
  headless; scenarios 3, 13, 17, 18 pass.
- **2026-12-05: HUD overlay `ELCOD5.MAC`.** Scanner, `DrawHUD`,
  indicators and compass/altitude/temperature (~2 KB) moved out of ELCOD2
  into the HUD 8K block, after the cockpit picture (assembled at 100000 +
  `HUDLEN`; ELBOOT unpacks picture + code from one LZS, `ELC5LZ.MAC`).
  `BANKHUD` ... `BANK3D` around the per-frame HUD calls and `DrawHUD`;
  `HUDPIC`/`HUDMAP` let the same code read the picture at 100000 (overlay)
  or 120000 (one image). `FlgObjNear`, `JDriveReady2/3`, `FuelScoopsOn`,
  `CoriolisNear` stay in core. Core now ends 057672 (23482 bytes); free:
  UI 1576, 3D 872, HUD 2508 bytes. Headless flight/dock run fine;
  scenarios 13 and 17 pass (HUD pixel-exact, one image).
- **2026-12-05: overlays live.** ELBOOT allocates 7 blocks (5 = ELCOD3,
  6 = ELCOD4) and unpacks the overlays in `SETHUD`; `BTVARS` 12 words at
  001750 (+`UR4BAK`, `C3UR4`, `C4UR4`); `EXIT` restores UR4. Core maps the
  bank with `BANKUI`/`BANK3D` at `START2`, `Cmd_1_Launch`, `FMEsc` and
  around the flight-loop info-screen/map-key calls. `!compilelink.bat`
  runs `tools/ovlbuild.py` (one image when `SCENARIO` is set). Headless:
  intro, Commander, launch, galactic/short-range charts in flight, rear
  view with station, dock, market, relaunch; scenario 13 passes. Two
  ovlbuild bugs found on the way: (1) core cut from 001000 instead of 002000
  (`START`), so ELBOOT unpacked it 1000 too high -- crash at 002002;
  (2) the map's "High limit" is the last word's address, so the RAW lost
  ELCOD3's last word (`JMP PrintNumber_A` offset = 0 -> HALT at 114730 on
  `I` in flight). Now cut to high limit + 2.
- **2026-12-05: `BLDOVL` switch and `tools/ovlbuild.py`.** ELCOD1.MAC
  tail: scenario data and STACK moved into core, then the ELCOD3/ELCOD4
  stubs (`.INC`, or the RETURN list in scenario builds), the 100000 check,
  padding and the overlay. Three builds give core 001000-063476 (25918
  bytes, LZS 17407), ELCOD3 100000-114726 (6614, LZS 4612), ELCOD4
  100000-116226 (7318, LZS 5510); shared symbols agree. The one-image
  build is unchanged (high limit 116656), scenario 13 passes. Not run yet:
  ELBOOT does not load the overlays, core does not switch banks.
- **2026-12-05: overlay export markers, `tools/ovlgen.py`.** 25 ELCOD3
  and 29 ELCOD4 labels marked `; !!EXPORT!!` (line before the label);
  ovlgen writes stub includes `ELCOD3.INC`/`ELCOD4.INC` (placeholders or
  addresses from a listing) and checks core/overlay references. To pass the
  checks: the core-written 3D variables (`ObjSlot_*`, `TablCrd/SgnPrnVertex`,
  `ZD_*`, `CNA_*`, `AngleLR/DU`) moved to ELCOD2; `IntroMain` RETURNs to
  `START2`, which jumps to `BeginGame` (no ELCOD4->ELCOD3 jump);
  `IntroShips` moved to ELCOD4. Not used by the build yet.
- **2026-12-05: `ELCOD4.MAC`, the 3D overlay group.** The 3D pipeline
  (from `ObjSlot_*` to `CorrOrthogonalizeV2`, out of ELCOD2; the `SHF_*`/
  `MAX*` constants stay there), the title screen (out of ELCOD3) and the
  ship blueprints (`ELSHIP.MAC`, now included by ELCOD4) are grouped in one
  file, ~7.3 KB (100206-116616). No overlay logic yet: the program is still
  one image. Core (ELCOD1 + ELCODT + ELCOD2) now ends at 063256, ELCOD3 is
  063256-100206 (~6.5 KB). Scenario builds include ELCOD4 (stub
  `BeginGame` = `JMP EXIT` instead of `IntroMain`) and end at 110102 with
  the largest data. Intro frames 1-8 exact, scenario 13 passes.
- **2026-12-05: docked key loop moved to `ELCOD3.MAC`.** `BeginGame`,
  `GameMain` and `AdrFunctions` now follow the intro there; the scenario
  stub `IntroMain` became `JMP EXIT` (`RunScenario` loops and never reaches
  it). ELCOD3 = 072374-107644, ~6.7 KB; scenario builds end at 107562.
  Old/new builds give identical screens for Commander info, local map,
  hyperjump + market, launch, Esc docking and the galaxy map; scenario 13
  passes.
- **2026-12-05: more UI-only code moved to `ELCOD3.MAC`.** Market price
  generation (`GenerateProductPrice`/`GenerateAnotherPrice`, `TableBasePrice`,
  the `Mkt*` scratch), the system search (`SearchNearPlanet` ...
  `ISqrt`, `SaveHL_1`), `GenerateInfoPlanet`, and the number printers
  `PrnCASHxxxx`/`PrintCashPilot`/`PrintNumber_HLDE`/`PrintXXLightYears`/
  `PrintGalaxyNum`. Shared state stays in ELCOD2. Scenario builds stub the
  labels ELCOD2 still calls (BeginGame, `Cmd_H_HyperJump`, the group-1
  control-code table). ELCOD3 is now ~6.4 KB (073026-107644); scenario
  builds end at 110214 (~3.9 KB free with the largest data). Checked: pilot
  info, market, planet info, both maps, the hyperjump prompt, jump and the
  new market are pixel-identical to the build before the move; scenario 13
  passes.
- **2026-12-05: title screen moved to `ELCOD3.MAC`.** `IntroMain` (was the
  body of `START2`), `IntroFrame`, `PrintElite`, `NextIntroShip`,
  `IntroShips`, `SetShip4Intro`/`SKO4Intro` now sit with the UI screens
  (overlay candidate); `START2` is `JMP IntroMain`, scenario builds stub it
  as `JMP BeginGame`. The dead `TitleScreen` block ("E L I T E / TRADING /
  BASED ON GAME...") was deleted. Normal build ends at 116654 (was 117032);
  a scenario build with the biggest data (13, 5056 bytes) ends at 112100,
  ~3 KB below 120000. Intro frames 1-8 still match `x-elite-zx/Intro/`,
  scenario 13 passes.
- **2026-12-05: launch and docking tunnel.** `DockTunnel` (Z80
  `PrnDockingTonnel` / `sub_79A3` with the `LaunchDocking` settings: 8 rings
  `byte_7AF0`, `byte_7ADF` = 40h) shares the ring pass `TunRingPass` with
  `HyperTunnel`. 64 frames: 17 inside the first call (title only in the
  first), then 36 (launch, `loc_7BD3`) or 47 (docking, `loc_7B43`); launch
  ends with `DockTunTail`, 11 frames with `CalcCrdSunPlanet`/`PrnSunPlanet`
  (`loc_7BE5`). `LaunchState` no longer runs those 11 moves; `LaunchEnd` =
  InitSpeedAngle + ClearKeyBuffer. Esc in flight (stand-in for `GoDocking`)
  switches to the front view (cockpit redrawn after an info screen) and runs
  the docking tunnel. No stars in the tunnel (`CalcStarsForTonnel` and the
  `PrintStars` calls left out by choice), no sound. Verified: hyperjump still
  66/66; launch frames 18-64 vs `x-elite-zx/Launch/01..47` (rows 0-127):
  every ring/planet pixel matches, the only differences are the ZX stars and
  their XOR holes in row 127; docking rings equal the launch rings frame by
  frame. Memory: the stars block is left out of scenario builds
  (`PrintStars` = `RETURN`), else scenario 3 (7406 bytes of data) passed
  120000; free space now ~480 bytes in the normal build, ~340 in the biggest
  scenario build -- the ELCOD3 overlay is due soon.
- **2026-12-05: stars.** `PrintStars` (Z80 `PrintStars`/`CalcAndPrnStars`,
  per-view movers for front/rear and the side views with roll/pitch,
  `CalcNewStar`, `Stars_Div_A0_B` as `StDivA0B` -- the tunnel's
  `StarsDivA0B` is a different-interface copy, `Stars_Div_hl0_B` as
  `StarsDivHl0B`; XOR plotting in the back buffer) runs in `FlightMain`
  right after `PrnSunPlanet`, as in the Z80 GameMain. **Off in scenarios**
  (not called from the `Step*` routines; the captures NOP 730A anyway).
  Checked headless only: front-view stars stream outward and speed up,
  new ones appear near the centre, side/rear views show stars; no ZX
  capture to compare against. `CalcStarsForTonnel` (the hyperjump star
  burst) is not ported.
- **2026-12-05: title screen box and "---- E L I T E ----".** `IntroFrame`
  now follows the Z80 loop: `TunnelClear` (= `ClearScrBuffer`, view box),
  `PrintElite` (Z80 `Print_ELITE`, message 1Dh at X=5 Y=1), the ship, the
  copy. Frames 1-32 match `x-elite-zx/Intro/` in rows 0-127 except the
  unported second line at Y=0Eh ('Load New Commander (Y/N)?', Python loop:
  PrintMessage2 7).
- **2026-12-05: compass, altitude, cabin temperature (HUD phase 2).**
  `PrintCompass` (Z80 `PrintCompass`/`PrintCompass2`, `CompasCrdNnear/Nfar`,
  `CalcLenVectorCrd/CrdH` as `CLVCNear/Far`, `CalcTempAltitude`, `GameOver`,
  `RenewCompass` + `PrnCompass`) runs in `FlightMain` after the indicators
  (and on info screens, drawing nothing). It points at the planet when far,
  else at the station; sets `Temperature`/`FuelScoopsOn` near the sun,
  `Altitude` near the planet, `IndDanger`, `PlayerGameOver` when too close.
  Verified: launch state compass pixel-exact against `RearLaunch` frame 1;
  `StepFlight` scenarios now draw and compare the compass (13, 17, 19 exact,
  PlanetClose alone has 13 pointer positions). Altitude/temperature bars are
  not checked against the ZX yet (no capture holds them). `CLVC` returns 0
  for an all-zero vector, where the Z80 loops forever.
- **2026-12-05: cockpit bars and pointers (HUD phase 1).** `UpdateAllIndicators`
  (Z80 `UpdateAllIndicators` + `PrnInd_Type1/Type2`; same 5 bytes per row,
  computed by `IndCalc`, written by `IndWrite` as colour 1 on colour 2, ZX bits
  reversed for `PXCONV`) runs in `FlightMain` after the scanner. The 13 values
  live in the Z80 layout (shown byte, current byte) at `IndBlock`;
  `CalcAngSpeed4Prn` sets `Speed`/`RotateLR`/`RotateDU`, `LaunchState` sets
  shields/altitude/energy = A0 and `SetPilotFuel`; `DrawHUD` calls `IndForce`
  (the cockpit picture holds old bars). Headless: after launch 12 of 13 bars
  match the ZX `RearLaunch` frame 1 pixel for pixel; SP follows Space and `/`,
  RL/DC follow N/M/S/X. CT differs: the cabin temperature comes from
  `PrintCompass` (`CalcTempAltitude`), phase 2. Postponed: compass + altitude
  (phase 2), condition disk, station S, missiles (phase 3). Scenario steps
  don't run the indicators, so the HUD masks stay.
- **2026-12-05: the 3D view is drawn into a back buffer** (the second screen,
  blocks 2-3), as the Z80 does (`ClearScrBuffer` / `CopyBuf2Screen`): no more
  blank-then-redraw flicker. `TunnelClear` starts a buffered frame (`BufOn`),
  `CopyBuf2Screen` copies rows 0-127 in two 8K parts (buffer at UR5, screen at
  UR6: rows 0-119, then 120-127) and turns it off; flight loop, tunnel, intro
  and the scenario steps copy before the scanner. Verified headless: scenarios
  1, 4, 17, 18 exact (pictures, HUD, numbers), tunnel 66/66, intro frames
  1-32 ship pixels exact, launch + rear view. Stopgap until real page flipping.
- **2026-12-05: key `1` in the docked menu launches (no tunnel yet).**
  `Cmd_1_Launch` (Z80 `LaunchDocking`) calls `LaunchState` (`BeginLaunch` +
  `InitVarLaunch` + `InitSpeedAngle` minus drawing and sound; the 11
  `CalcCrdSunPlanet` frames of the tunnel's second loop still run), then
  draws one front-view frame and returns to the menu loop (flight loop =
  next step). `SunCrd` now starts in the docked state (Z +0588F2); the
  launch flips and moves it. Checked in the headless debugger: sun, planet,
  station slot and `DeltaSpeed` (0C00) equal the Emu80 dump "Space scene
  right after launch", planet arc x 21..235. `FLY_TEST` calls `LaunchState`.
  Not ported: `IndDanger` is the only new state flag; shields/energy/
  altitude, `ManualDocking`, `BlockControl` have no variables yet.
- **2026-12-02: planet-only test flight works (step 3).** `FLY_TEST = 1`:
  launch-end state, keys N/M roll, S/X pitch, Space faster, / slower, Esc
  to the intro. Controls are the Z80 `KeyCtrl_Move` (ramp, reaction,
  auto-centring) + `CalcAngSpeed4Prn` (angle/speed part), then
  `CalcCrdSunPlanet`, view clear and the planet circle. Checked by the user
  in NeonBTL: roll and pitch work (feel not ideal until real key state, see
  open items); speed keys not checked yet. The sun is drawn too (filled, also at the
  view's side edges since 2026-12-03); no stars, double buffer.
- **2026-12-02: sun/planet motion is exact.** `CalcCrdSunPlanet` /
  `CalcNewCrdObj_Pl` / `CalcNewCrdNobj` / `MultAx2Sign` (Z80 same names,
  `Mult_Ax2_sign`) move `SunCrd`/`PlanetCrd` by `HighAngleLR/DU` and
  `HighDeltaSpeed`. From the launch-end state with the ZX controls, all 33
  frames of `scenarios/PlanetFlight/trace.txt` give the ZX coordinates
  (sun and planet) and the planet frames are pixel-exact (`FLIGHT_TEST = 1`).
  Kept quirk: `Mult_Ax2_sign` rotates the carry flag into bit 0; for the
  third call that is the carry left by the X update (`CNCY`).
- **2026-12-02: sun/planet projection (front view) is exact.**
  `CalcPrnCrdSun` + `CalcOnePrnCrdSun` + `DivAEB` (Z80 `CalcPrnCrdSun`,
  `sub_76D6`, `Div_AE_B`/`Div_A0_B`) turn a 9-byte SunCrd/PlanetCrd record
  into CircleCrdY/X/Flg/Radius. All 33 records of
  `scenarios/PlanetFlight/trace.txt` give the ZX values, and the drawn
  planet matches all 33 frames pixel for pixel (`PROJ_TEST = 1`). The ZX
  prints "Front View" with XOR after the planet, so compare the ZX frame
  XOR frame 18 (empty view) with Neon. Rear/left/right views not ported
  yet (they return "cannot draw"); the abort of `sub_76D6` (pop of the
  return address) is a C=1 return here.
- **2026-12-02: line clipping with both ends off screen is pixel-exact.**
  `PrnLine_TwoCrdClip` was rewritten as a literal port (fix 23) and checked
  against 24 Emu80 screens of 5 random lines each (`x-elite-zx/Lines2Clip/`,
  `LINE_TEST = 1` in the tests area), with every branch hit (both A=1
  paths, the A=2 swap, all four edge combinations, both edges, both
  sign flips, the `loc_F040` veto). Intro Cobra 128/128 and Python 32/32
  re-checked after the change.
- **2026-12-02: second intro ship (Python) is pixel-exact.** After the
  Cobra, any key picks the next ship of the Z80 preview cycle
  (`NextIntroShip`, `nShipOnPreview` starts at 6: Python, Asp, Fer-de-Lance,
  Thargoid, Sidewinder, Krait, Viper, Cobra), which spins until Space.
  Python frames 1-32 match `x-elite-zx/IntroPython/` pixel for pixel,
  including the frames clipped at the top edge. In the real flow the other
  ships of the cycle are only reached on later runs of the title screen,
  which the port does not have yet. Title texts ("Load New Commander",
  "Press Space, Commander") are not drawn.
- **2026-12-02: non-ship 3D objects are pixel-exact.** Missile, Escape pod,
  Alloys, Cargo, Minerals, Asteroid2, Asteroid1: 16/16 frames each exact vs
  `x-elite-zx/Intro<Name>/` (`INTRO_SHIP` = 9.-15.). No bugs found, nothing to
  fix. Asteroid1 and Asteroid2 render identically on both machines.
- **2026-12-02: all other intro ships are pixel-exact.**
  `INTRO_SHIP = n` (top of the tests area; with `INTRO_STEP = 1`) forces
  the second-loop ship: 0 Asp, 1 Fer-de-Lance, 2 Thargoid, 3 Sidewinder,
  4 Krait, 5 Viper, 8. Coriolis (not in the real cycle; `IntroShips`
  has a 9th entry for it; 9.-15. are the non-ship objects). Against the Emu80 sets `x-elite-zx/IntroAsp`
  (18 frames), `IntroFDL` (17), `IntroThargoid`, `IntroSidewinder`,
  `IntroKrait`, `IntroViper` (16 each) and `IntroCoriolis` (32, every
  frame heavily line-clipped) every frame matches pixel for pixel, no
  frame offset. The Asp and Fer-de-Lance sets first came out one frame
  short (a capture-sequence slip, "frame 1" was really frame 2); they
  were recaptured and renumbered. Nothing to fix.
- **2026-12-02: no-fill circle clipping is pixel-exact.** Every path of
  `PrnCircleClip` is a literal port: no clip, both side edges (`L7E1E`),
  one side edge (`sub7EAE`/`L7EB8`), top/bottom edge only (`sub7F5F`), and
  corners (`sub7E60`/`L7E6A`, `sub7ED8`/`L7EE2`). Verified on 14 Emu80
  capture cases (`x-elite-zx/Circles/01..14.PNG`), the 66 tunnel frames and
  the local-map circle.
- **2026-12-02: filled sun, no-clip case, is pixel-exact.** `halfNoClipFill`
  (Z80 `half_NoClip_Fill`) with the fill run masks in
  `CalcLeftAddrCircle`/`CalcRightAddrCircle` (`FillCircle` = 0: left run =
  pixels right of the edge pixel, right run = pixels left of it, words in
  between set to colour 1), `PrnCircleFill` now passes the radius in `R2`;
  step `StepSunPlanet` (Z80 `PrnSunPlanet` without the nova). Scenario 9
  (`SunFront`): 40/40 frames while rolling; scenario 10 (`SunFrontEdges`): sun
  crossing the top and bottom edges, 8/8 (the row limits clip it). Not ported: `Fill_Up`/`Fill_Down`
  (a filled circle crossing both side edges fills the whole rows beyond its
  chord; Neon runs the `NoFillBuff*` dry run there), `TypeOfPrint`, the nova
  (`CorrData4Nova`).
- **2026-12-03: sun at the side edges is pixel-exact.** `ClipRFill`/`ClipLFill`
  (Z80 `half_rClip_Fill`/`half_lClip_Fill`): each row ORs the run on the
  visible side and fills up to the screen-side word (right: up to column 30,
  column 31 = `l` not written; left: from column 1); hand-over to the
  two-sided fill loop at `HNF8191`/`HNF81D1` (`loc_8191`/`loc_81D1`). The
  fill-mode edges of `CalcAddr_rClip` (l = column 31, c = 0), `CalcAddr_lClip`
  (b = FFh) and `CalcAddr_lrClip2` (c = 0, b = FFh) are ported too. Scenario 16
  (`SunOnEdge`): 44/44.
- **2026-12-02: hyperjump tunnel is pixel-exact.** `HyperTunnel` (Z80
  `sub_79A3`, hyperjump settings) matches all 66 Spectrum frames
  (`x-elite-zx/HyperJump/01..66.PNG`) pixel for pixel; it plays after the
  jump is confirmed in `Cmd_H_HyperJump`. `TUN_STEP = 1` = one frame per key.
- **2026-12-01: the intro ship is pixel-exact.** Neon frames 1-128 of the
  title-screen Cobra match the real Spectrum (`x-elite-zx/Intro/01..128.PNG`,
  128 consecutive frames captured in Emu80) pixel for pixel, including
  frames 23-28 (and the matching later frames) where edges are clipped at the top/bottom of the viewport
  (`PrnLine_OneCrdClip`). Every intermediate also matches:
  orientation, `MatrixRotate`, `VergesVisible`, `TablCrdPrnVertex`.
- Frame N on the Spectrum = the N-th `RotateIntroObj` call after
  `SetShip4Intro` (first displayed frame = pass A). The old "pass A vs pass
  B" confusion below is resolved: the intro loop at `71A2` has no `halt`, so
  both passes are ordinary consecutive frames.
- The 3D pipeline is now a literal port of the Z80 arithmetic (see fixes
  9-17). The older approximate routines (`RotateCrdN`, `RotateCrdVertex`,
  `RotateNormalVertex`, `AddNormalCrd`, the old `CalcVisibleVerges`,
  `DotProduct3`, `DivideSignMag`, `ProjectVertex`, ...), the numeric debug
  dumps and the line-drawing diagnostic markers were deleted on 2026-12-01
  (git history has them). The intro now rotates until any key, then the game
  starts (Commander info, `GameMain`). `INTRO_STEP = 1` gives one frame per
  key for comparisons. `EXIT` returns to RT-11 via `.EXIT` but nothing in
  the game calls it yet.

Object motion (2026-12-02): `ObjMove` (ELCOD2, "OBJECT MOTION") ports the
per-object path of `MoveAllObjects` for an object in flight: `ReCalcCrdObj`
(`CalcNewCrdObj_Pl`, far-away removal, `RotateAxisSCO` x3 as `RotAxisSCO`,
own turn counters `+1D/+1E`, acceleration, `CalcNewCrdObjSpeed` x3 as
`OMSpeedAxis`), then `CorrAxirY_SKO` + `CorrAxisVector` x3. Scenario 4
(`RearStation`): the Coriolis slot matches the ZX byte for byte for 70
frames, pictures 70/70. Not ported yet: `MoveMissile`.

Side views (2026-12-02): `ObjPrnIfVisible`, `DrawObject` and `ZOneVertex`
handle all four flight views as the Z80 does: depth = Z (front/rear) or X
(left/right, view bit 1, `loc_E6AA`), screen X from X or Z, views 1 and 3
mirrored (xor 2), "behind" when view bit1 ^ bit0 ^ depth sign. Scenario 5
(`CoriolisRight`) 20/20, scenario 4 still 70/70.

Crash and wreck (2026-12-02): scenarios 11 (`CoriolisCrash`, flying into
the station, 8/8) and 12 (`Shipwreck`, the Game Over loop's cargo and alloys
pieces, 9/9) pass with the existing motion code. `NZSLOTS` = 5, `ZShipMap`
has Cargo (`63E5`), Alloys (`68A7`), Viper (`6E1B`), and `DrawAllSlots` skips
slots with energy 0 (as `MoveAllObjects`). `CollisionWithObj`,
`SetShipwreck` and the Game Over loop: see 2026-12-05.

Object AI (2026-12-02, section OBJECT AI in `ELCOD2.MAC`): `ObjMoveAll`
(`MoveAllObjects` loop: `FrameCounter`, `nMissileObj`, `ReactionObject`
when `(inverse slot number xor FrameCounter) & 3 = 0`, then `ObjMove`),
`ObjReact` (`ReactionObject`), `DirectObj` (`DirectObject`), `ObjInRadius`,
`CrdDiv4`, `MoveObject`, `CalcLenVector` with `SqrWordHi`/`SqrtHHL`/`DivHLA`,
`IntRndA2` (the Z80 carry in at each call site is passed in `R0`).
Scenario 6 (`CoriolisRightAI`): all three slots, the `IntRnd_A2` seed and
`FrameCounter` match for 20 frames, pictures 20/20. That capture exercises
the schedule, the energy update and the station's `IntRnd_A2`; the Pythons
are out of `TestObjInRadius` range and not aggressive, so `MoveObject`
(and everything under it) was then verified by scenario 8
(`PythonAttackRight`: an aggressive Python steering at the player, 15
frames byte-exact incl. `LenVector`/`deltaCrd`); `PlayerPirate` /
`J_Drive_Ready4` of the slot loop are ported. `NZSLOTS` = 7, the Z80's
slot count (`FindSlot4Obj` needs it).
Ship spawning: `ObjSpawn` = `CallFunction_Obj`/`CallFunctionObj` with
function 4 `ShipSetShip` (+ `ShipSetObject`, `FindSlot4Obj`,
`SetObjInSlot`, `RotateSKOobj`, `PatternObject`, `AdrDataShips` as
`ZObjAdr`) and the no-op function 3; `IntRndA2` returns its carry out
(`R1`), which `SetObjInSlot` chains into the next call. Scenario 8 runs 60
frames: the station launches a Viper into slot 4 at frame 16, all slots
byte-exact. Still stubs (fail, NZ): functions 0 `SetRndShip`, 1
`Set3_4Targons`, 2 `SetObjMissile`, 5-9 (alloys, cargo, escape pod,
minerals, intro ship); the `FrameCounter = 0` spawn, `MoveMissile`,
explosions.

## Fixed bugs (symptom -> root cause -> fix)

| # | Symptom | Root cause | Fix |
|---|---------|-----------|-----|
| 1 | Ship drew off-center / lines misplaced | `ProjectVertex` output format did not match what `PrnLineInBuf_clip`'s fast path reconstructs (it can only rebuild specific sign directions) | `ProjectVertex` now emits raw magnitudes plus a separate sign nibble (`TablSgnPrnVertex`) like the Z80; `PrintObject` builds a real per-edge `hint` from both endpoints' signs |
| 2 | Flattened/squashed ship at some orientations | `VertexIncFactor` precision pre/post scale missing from vertex rotation | Ported `CalcVertexIncFactor`, `PreScaleMag`, `PostScaleMag` into `RotateCrdN` (iteration cap inside the loop, an earlier version hung) |
| 3 | Y axis ~4x too short after 90-degree rotation | `CrossAxisTerm` shifted `>>9` | Changed to `>>7` (verified with orthonormal unit-vector test) |
| 4 | Normal contribution over-weighted | `dFactor` (blueprint field 13) scale-down missing in `AddNormalCrd` | Added `SHF_DFACTOR` + `ANScaleMag` |
| 5 | Only a few faces ever visible, not tracking rotation | Culling sign inverted: ported as positive = visible | **Negative dot product = visible.** Confirmed on real hardware: face 0 had `HL=8007` (bit 7 of H set) and was visible; the `SLA H` carry test then does `INC A`. An earlier "identity orientation looks right" test had been masked by bugs 6 and 7 |
| 6 | Normals rotated with vertex-only precision trick | Neon reused one rotate routine for vertices and normals; Z80 uses `RotateCrdN_Vertex` (with `VertexIncFactor`) for vertices but plain `RotateCrdN` for normals | `RotateNormalVertex` = `RotateCrdVertex` with `VertexIncFactor` forced to 0; `RotateAllNormals` calls it. No visible change for face 0 (its magnitudes are small enough that scaling was lossless) but it is the correct algorithm |
| 7 | Every face after face 0 rotated the wrong normal | `RotateAllNormals` advanced the **source** pointer by 6 bytes; blueprint normal records are **4** bytes (`Xmag,Ymag,Zmag,flags`). Destination `RotatedNormals` is 6 bytes/record. Face 0 hid it (offset 0) | Source stride 4, destination stride 6. Moved culling from 7/13 to 9/13 matches and fixed the render |
| 8 | Test harness compared against a frame that never exists on hardware | Real game does **rotate-then-draw** (`RotateIntroObj`: rotate, `CorrAxirY_SKO`, 2x `CorrAxisVector`, then draw); harness drew first | Harness order changed to rotate-then-draw |
| 9 | Every multiply slightly off (orientation drifted by 1) | `SqrTable` had 55 wrong entries out of 256 (e.g. 22^2 stored as 580) | Regenerated from exact n^2; Z80 `BE`/`BF` pages verified to be exact lo/hi(n^2) |
| 10 | Ship spun the wrong way from frame 1 | `RotateCrdNSCO` negates the angle (`xor 80h`) on its first two of four `CalcNewCrdNAxis` calls; port used one sign for all four (and "fixed" it by flipping the angle bytes) | Literal angle signs, original bytes `0x94`/`0x8C` |
| 11 | Orientation rounding off | `CalcNewCrdNAxis` is `(2D +/- 2*hi(2B*angle)) >> 1` with 0xFF saturate and a specific zero-sign rule | `CombineSM` + `CalcNewCrdAxis` literal port |
| 12 | V2 renormalization wrong | `ScalarMultVectors`/`Mult_HL_A2_B2` doubles both operands and returns MINUS the dot; port halved them | Literal `ScalarMultAxis` + `CorrOrthogonalizeV2` |
| 13 | V3 / matrix cross terms had the wrong sign and were 1 off | `loc_E849` takes products of doubled magnitudes, `>>9`, sign `NOT s1` (stores V2xV1) | Literal `CrossAxisTerm` |
| 14 | Face visibility wrong (face 7) | `RotateCrdN_Normal` scale/halving and `ScalarMultVectors16_8` (16x8 products, `adc hl,hl` restore) not ported exactly | `ZCalcVisible` |
| 15 | Ship exactly half size; vertex rounding | `AddCrdNobj_CrdNvertex` doubles the rotated vertex (pulling in the fraction's top bit); near path keeps a fraction byte and never rounds; `DistanceToObj` = hi(2Z)-2 (= 2 for the intro), not 0; projection divide normalises first | `ZRotRow`, `ZMakeVertices`, `ZDiv`, Z80 `DistanceToObj` in `DrawObject` |
| 23 | Lines with both ends off screen drawn in the wrong place, or the program crashed (RT-11 trap) | `PrnLine_TwoCrdClip` port: A=2 swap path rebuilt the hint from the point code instead of the hint and did not swap B/C; `cp 0Ch` written as 14.; `cp 6` tested `b^6` instead of `(b^6)&c`; the decision tree used R2 (point2) as scratch; `CalcDeltaCrdLine` destroyed L (R3); D was ORed into the old D; the `d >= 80h` clamp wrote E; `c` was lost after `pop bc`; `LineFlags` never set before `CalcFirstAdr4Line` | Literal rewrite with Z80 register mapping (A=R0, B=R1, C=R4, DE=R2, HL=R3); 24 Emu80 screens pixel-exact |
| 16 | Lines one pixel off along their length | Z80 `PrintObject` passes HL = the edge's SECOND vertex (hint bits 0-1) and DE = the first (bits 2-3); port had them swapped, so lines were walked from the other end | Swapped in `PrintObject` |
| 17 | Clipped edges drawn as 45-degree diagonals, one pixel too long (intro frames 23-28) | `PrnLine_OneCrdClip` handed its synthetic/refined value to the stepper as the fraction increment; Z80 always steps with the original line's fraction (parked in shadow E by `CalcFirstAdr4Line`). Also Z80 `ModifyAndPrnLine` plots max(A,2)-1 pixels: the unclipped caller passes delta+1, the clip path passes A raw | `OneCrdClipFinish` restores the original fraction and passes A-1 |
| 18 | Local-map circle open at the top and bottom centre pixel | `halfNoClipNoFill` exited when the counter wrapped and drew none of the Z80's closing fills (`loc_8819`: right byte left-edge..pixel, left byte pixel..right-edge; `loc_87F4`/`loc_8808` when both ends meet in one byte); it also tested the wrap in the outer loop, which the Z80 does not | `CircFillToRight` / `CircFillFromLeft` + literal exit conditions; circle now matches the ZX pixel for pixel |
| 19 | Frame's right edge at x=251, horizontal lines overshoot by 4 px | `PrintRamk` set `#100` (pixel 3 at 2 bits/pixel) instead of `#040000` (pixel 7) | Fixed mask |
| 20 | Big circles (radius >= 120, crossing both side edges) not drawn at all | `loc_7E1E` path: `CalcCatet`, `CalcAddr_lrClip*`, `NoFillBuff*`, `half_rClip_NoFill` were stubs, and the dispatcher's register use was wrong | Literal port (`L7E1E`/`ClipBothHalf`/`CalcCatet`/`ClipRHalf`), 8-bit `inc c`/`inc e` counters (`INCB`), entry into the two-sided loop at `loc_878F`/`loc_87D1`; verified on all 66 hyperjump tunnel frames |
| 21 | Tunnel rings drawn above the 3D box (rows above SCRTOP) | `halfNoClipNoFill`'s row-limit checks used unsigned branches (`BHIS`/`BLO`), so row -1 (177777) passed the top limit; the map's top limit is 24, so it never showed there | Signed branches (`BGE`/`BLE`/`BLT`/`BGT`); tunnel re-verified with no pixels outside rows 0..127 |
| 22 | Off-centre circles crossing one side edge, or the top/bottom edge (with or without the sides), not drawn | One-side (`sub7EAE`/`L7EB8`), edge-only (`sub7F5F`) and corner (`sub7E60`/`L7E6A`, `sub7ED8`/`L7EE2`) paths were stubs; classifier tail (`L7D6B`/`L7D7E`/`L7DAE`) not literal (16-bit compares where the Z80 wraps 8-bit, carry chains lost) | Literal port incl. `CalcAddr_lClip/rClip`, `half_lClip_NoFill` (`ClipLHalf`), outline counters set by the caller (Z80 `SetVars4Circle`/`CalcAddr_noClip`), and `AF'`'s carry modelled (`SwapAF`/`ZC_F2`: `loc_7EE2`/`sub_7ED8` feed it into `CalcCatet`). All 14 capture frames (`x-elite-zx/Circles/`) pixel-exact |
| 23 | Scenario build hung at the OS prompt (game never started) | `SCEN03.MAC` (~10 KB) included in the tests area pushed the code above 100000, which `MMODE5` maps to the screen | Scenario includes moved to the end of `ELCOD1.MAC`; scenario data limited to 8 KB. Later the screen moved to 120000-157777 (UR5/UR6) and an assembly-time check keeps the program below 120000 |
| 24 | Rear view: some Coriolis lines 1 px off (scenario 3, 9 frames) | Z80 `RotateCrdN_equ_Prev` / `RotateCrdN_Vertex` shortcut for a vertex with the previous vertex's magnitudes reuses cached products and adds them as (t1,t2),(s,t3), not (t2,t1),(t3,s); `AddSign_L_E` gives zero the first operand's sign, and a zero with the other sign makes the vertex+position add return pos-1 | `ZRotRow` caches the terms per matrix row (`ZRCache`), `ZRotSel`/`ZRotPrev` port the shortcut, `ZM_VisPrev` = `VisiblePrevVertex`; vertex 0 always rotates in full (documented deviation). Scenario 3 46/46, scenario 2 and intro 128/128 still exact |
| 25 | Scenario 8: aggressive Python 2 px off from frame 5 (speed 0A+FE gave a wrong speed) | `ObjMove` called `OPBlueprint` for the speed limit, which destroys `R0` (the new speed); never hit before because the station's acceleration is 0 | Save `R0` around the call |
| 26 | Scenario 13: a planet arc drawn where the ZX draws nothing (frame 21: centre 201 rows above, R = 255) | `PrnCircleClip` `L7D48`/`L7D4C`: after the Z80's `ex af,af'` the flags are `cp 40h` on Y (carry) and `bit 3,e` (zero); the port tested the carry of the X compare (PDP-11 `BIT` keeps C) and read Z as "Y == 40h" | test the saved Y result (`R1`) and flag bit 3; only cases with bit 3 clear (\|Y\| > Z) change, so the circle/tunnel/map captures (bit 3 set) are unaffected |
| 27 | Scenario 15: slot bytes of a launched Viper differ (+26 = 20h, ZX 00) with all pictures exact | `ObjPrnIfVisible` lacked Z80 `loc_E0B5..loc_E0FA`: an aggressive steered object near the view centre (CrdX + CrdY < 20h) whose nose (+0E; side views +0A) has \|a\| >= 40h gets `res 5,(ix+26h)` (stops fleeing) | ported into `ObjPrnIfVisible` (`ObjInTarget` still not ported) |
| 28 | Scenario 17: ship edges near a big sun drawn solid where the ZX leaves gaps (same 18 edges, same endpoints) | `PrnSunPlanet` sets `TypeOfPrint` = 1 when the filled sun has radius >= 28h; `MoveAllObjects` (loc_DA29) then patches the four line loops from `or c` to `xor c`, so overlapping edges cancel. Not ported | `TypeOfPrint`, `PrnSunPlanet` (sun/planet before the objects, as GameMain), `ObjMoveAll` patches `LOPDV/LOPUV/LOPDH/LOPUH` (BIS/XOR, `!!MUT-CMD!!`). Also `PrintObject` now skips an edge whose endpoint sign byte has bit 7 (`GetPrnCrdVertex`) |
| 29 | Scenario 17: slot 0 Z drifts from the ZX (+2/frame) although the station is not in space (+22 = 0) | Z80 `CalcCrdCoriolis` (GameMain, after `CalcCrdSunPlanet`) runs `ReCalcCrdObj` on the Coriolis slot while `J_Drive_Coriolis` (7078) <> 0 or the slot is empty; not ported | `CalcCrdCoriolis` + `JDriveCoriolis` (scenario `init JDriveCoriolis FF` for the Fight SNA; the other StepFlight SNAs have 00 with the station in space); `ObjMove` split into `ReCalcCrdObj` + `OMCorr`. Pitfall met on the way: `CalcCrdSunPlanet` falls through into `CalcNewCrdObj_Pl` -- nothing may be inserted between them |
| 30 | Scenario 17: enemy laser beams missing (frames 9, 17, 21) and `IntRndSeed` one step behind from frame 9 | `objPrintLaser`/`objPrnLaser` not ported: a slot that fired (+20 bit 3) draws a beam from its projection (every `PrnObjIfVisible` exit after the projection) or, as a wireframe, from the gun vertex (field_14) to (FFh-r, r) with r = `IntRnd_A2` and the inverted signs; `MoveAllObjects` then clears bit 3 | `OPLaserP`/`OPLaserG` in `ObjPrnIfVisible`/`OPObj`, `OPSign` = full `CrdXYsign` byte, `DrawAllSlots` clears +20 bit 3 |
| 31 | Scenario 18: no crosshair or player laser beams, `IntRndSeed` wrong from frame 1 | `Process_LaserECM` (crosshair, `FireLaser` heat/fire rate, `PrnLaser` four beams to a random point, ECM timer) not ported | `ProcessLaserECM`/`FireLaser`/`PrnLaser` in ELCOD2; `ObjMoveAll` clears `DamageEnergyUnit`/`ObjInTarget`. Not ported yet: the hit path (`ObjInTarget` <> 0, FireLaser+7Dh) |
| 32 | Key 1 (launch), Rear View: the Coriolis tumbles and the docking slot turns away (the ZX station only rolls, slot facing us) | `LaunchState` set up the station slot without +25 (7F) and +26 (0C); with +26 bit 2 (station) clear, the AI (`ORF846`) takes the `DirectObj` path and steers the station like a ship | `LaunchState` writes +25 = 7F, +26 = 0C (as the ZX BeginLaunch slot); checked headless against `scenarios/RearLaunch/` |

Also done: Russian comments in `ELBOOT.MAC` and `ELCOD1.MAC` translated to
English (comments only).

## Ruled out (do not re-investigate without new evidence)

- **Cross-term sign flip** in `CrossAxisTerm` (V1xV2 vs V2xV1): tried, made
  face 9 worse, reverted. The 3 cross terms are within 1 of `-V3` of the
  static `SKO4Intro` placeholder, but that V3 is overwritten on every
  `CalcMatrixRotate` call and is not authoritative.
- **Octal `+10` offset** for `MatrixRotate`/`ObjSlot_Orient` index 8: rewritten
  as `+8.`; byte-identical output, octal parsing was already correct.
  (Both forms now use `+8.`.)
- **"V1.Z = 5 instead of 65"** in `CalcMatrixRotate`: display artifact. The
  last screen column is cropped, `65` printed as `5`. `CalcMatrixRotate` is
  correct (raw V1/V2 copies match `SKO4Intro` exactly).
- **`AddNormalCrd` "Z=253 is too large"**: position Z is 256 in `SetShip4Intro`
  (an old note said 320). Position dominating the dot product is by design:
  it approximates `dot(ObjectPosition, Normal)` for a camera at the origin.
- **`CalcVisibleVerges` dot-product math**: internally consistent with its own
  inputs; the sign test was the bug (#5), not the arithmetic.
- **Shadow registers (`AF'` etc.) as "still frame 1"**: unreliable after the
  first check (see `ZESARUX-Remote-Control.md` 6a). There are two
  `CalcVisibleVerges` passes with zero interrupts elapsed.
- **Crash `Trap to 10` inside `PrintMessageHL`** while dumping faces: caused
  by a runaway pointer loop in the dump routine corrupting memory, not by the
  print routines. Which registers survive `PrintNumber_*`/`PrintMessageHL`
  calls was never pinned down; the working dump routines save `R1`/`R2` on
  the stack around every print and keep per-call parameters in memory
  variables.

## Reference frame (real Spectrum, captured via ZEsarUX)

**Caveat: the Neon side of this section used pass A orientation, the
Spectrum side (except face 0) is pass B — the two columns below are not
comparable.** See `Elite-Z80-Ground-Truth.md` for both passes' raw data.

Neon was forced to (packed sign+mag bytes; `173` = -45, `194` = -66):
V1 = `86,77,58`, V2 = `173,99,194` (= pass A). Neon `MatrixRotate` for that
input: `211 173 86 24 99 77 92 194 58` (rows `[cross, V2.axis, V1.axis]`).
Pass B bytes to force instead: V1 = `79,85,51`, V2 = `194,93,183`.

Spectrum pass B `MatrixRotate` first 18 bytes (24-byte table, real values at
odd offsets): `7E 49 81 C2 F3 4F 81 87 7E 5D F3 55 F2 E5 F2 B7 F3 33`.

Rotated normal (X,Y,Z), Spectrum (pass B, face 0 pass A) vs Neon (pass A, after
fix #7). Neon sign byte: bit7 X, bit6 Y, bit5 Z negative:

| Face | Spectrum | Neon | Spectrum dot HL | Visible (Spec) |
|------|----------|------|-----------------|----------------|
| 0 | +1, +33, -9 | +1, +33, -9 | 8007 | 1 |
| 1 | -14, +25, -1 | +2, +25, -16 | 0000 | 0 |
| 3 | -13, +24, 0 | 0, +22, -16 | 0001 | 0 |
| 5 | -16, +17, -5 | -3, +17, -17 | 8004 | 1 |
| 7 | -43, +38, +3 | +3, +34, -48 | 0008 | 0 |
| 8 | -9, +34, -45 | -37, +44, -4 | 8027 | 1 |
| 9 | -24, -26, -16 | -26, -23, -18 | 800D | 1 |

Face 0 and face 9 agree; Y often agrees; X/Z for faces 1, 3, 5, 7, 8 do not.
Spectrum `AddNormalCrd` (X,Y,Z) for the same faces: 0:(0,16,251) 1:(-7,12,255)
3:(-6,12,256) 5:(-8,8,253) 7:(-21,19,257) 8:(-4,17,233) 9:(-12,-13,248).

## Open items
- **TODO: HUD phase 3 (postponed 2026-12-05).** Still masked in the scenario
  HUD check: condition disk (`PrintIndDanger`, `IndDanger` colours green /
  yellow / red / flashing red; also the shield/energy checks and the flash
  timer that set it), station "S" (`SetIndStation`, colour when the station
  is near), missiles (`PrintMissiles`, boxes at ZX `51E3h`, state from the
  unported `Missile`/`Missile1`). Blocked on colour: the Neon has 4 colours
  for the whole screen (no per-area palettes), already used as background,
  cyan (ZX white), magenta (ZX red). Choices: colour 3 = yellow with green
  shown as cyan, or patterns (filled/outline) instead of colours. Missiles
  also need missile handling and a capture with their values.
- **TODO: danger indicator in `SetPrnMsgOnVS` (message plan step 4).**
  The Z80 calls `PrintIndDanger` every frame right after
  `PrnCountdownJump` (views and menu screens); here it is a stub in ELCOD3
  (UI overlay), not called in flight. Move it to core (or ELCOD5 under
  `BANKHUD`), call it from `SetPrnMsgOnVS`, and draw it over the old
  picture on menu screens (overwrite, not XOR). The drawing itself waits
  for the HUD phase 3 colour choice above. Plan:
  `docs/Flight-Message-Line-Plan.md`.
- **TODO: real key state for flight controls.** The Neon keyboard only
  delivers characters (first auto-repeat after a pause, then repeats), not
  key up/down, while the Z80 `KeyCtrl_Move` needs "held this 50 Hz tick".
  The step-3 test loop (`FLY_TEST`) fakes it with a hold latch (`FLY_HOLD`
  frames per character) and runs `KeyCtrl_Move` `FLY_TICKS` times per
  frame. Proper fix: a PP-side handler that reports held keys (or reads
  the key matrix), polled from a 50 Hz timer like the Spectrum interrupt.

1. RESOLVED (all intro frames pixel-exact). **Re-run the comparison with pass B orientation.** Force V1 = `79,85,51`
   (`4F 55 33`), V2 = `194,93,183` (`C2 5D B7`) in the `START2:` block, rebuild,
   compare `VergesVisible` against `1 0 1 0 1 1 1 0 1 1 0 0 0` and the pass B
   face table in `Elite-Z80-Ground-Truth.md`. Alternative that also tests the
   rotation math: run `RotateOrient` + `CorrOrthogonalizeV2` + 2x
   `CorrAxisVector` twice from `SKO4Intro` and check V1/V2 land on the pass B
   bytes. If everything matches, no code bug remains in culling.
2. **If faces still disagree after item 1.** Hypotheses not yet tested: `MultMagByte`
   rounding vs the Z80's `Mult_A_hiB_C` (hi-byte-of-product, squares-table
   approximation), pairwise `AddSignCrdVertex` sum order vs Z80
   `AddSign_L_E`, truncation differences in `RotateCrdN`. Suggested method:
   capture Z80 term-by-term intermediates for one failing face (face 1) at a
   breakpoint inside `RotateCrdN` (E52A) with a compound condition pinned to the
   reference pass, and compare with Neon's `RCN_T1/2/3` values.
3. **Rotation direction.** RESOLVED (fix 10). Real hardware spins counter-clockwise, Neon
   clockwise. `AngleLR`/`AngleDU` were changed to the sign-flipped bytes
   (`24`, `14` octal = magnitude 20 and 12, positive; originals `0x94`/`0x8C`).
   **Untested** — user must rebuild and confirm the direction matches.
4. RESOLVED: Z is back to the native 512. **Zoom.** `SetShip4Intro` used Z = 256 (Z80 native is 512) as a deliberate
   zoom-in. Does not affect `RotatedNormals`; affects `AddNormalTable` only.
5. RESOLVED: debug scaffolding removed.
6. RESOLVED: dead code removed.
7. **Known unfixed limitation:** `PrnLine_OneCrdClip` clips only against the
   major axis boundary, so a very close/large object can draw wild stray
   lines (seen with Coriolis at close range). It now matches the Z80 for the
   intro frames; check against the Z80 (Emu80, `EE10`) before "fixing" it --
   the original may behave the same way.
8. RESOLVED (fix 23): `PrnLine_TwoCrdClip` verified against Emu80.
   Pixels lying on the ZX view box (x 8/247, rows 0/127) were not compared,
   since the test screen has no box.
9. `EXIT` leaves the game's screen area/view allocated (blank window stays
   on screen after Esc); the delete commands for the `177530` interface are
   not known yet.
10. **Circle clipping: filled variants still unported** (`*_Fill`, `FillUp`/
    `FillDown`, `PrnCircle_Clip_2/_3` fill branches, `CalcAddr_*` fill
    branches). All no-fill paths are ported and verified (14 Emu80 capture
    frames in `x-elite-zx/Circles/`, driver in `docs/Elite-Z80-Ground-Truth.md`).
11. **TODO: page flipping via Neon's display list.** Frames are drawn straight
    onto the visible screen (`CLS`, then `DrawObject`), so at real speed the
    clear and the line-by-line redraw are visible as flicker. The Spectrum
    draws into a back buffer (`ClearScrBuffer` at `C000`, `CopyBuf2Screen`).
    Plan: two screen pages, draw into the hidden one, then switch the
    display list to show it -- no copy. (Fallback if that stalls: back
    buffer in RAM + copy of the 128 viewport rows, ~8 KB per frame.)
12. RESOLVED (2026-12-05): **HUD/radar picture drawn.** `DrawHUD` copies
    `ELHUD.raw` from the `HUDUR` block (mapped at UR5; not UR4, which blanks
    the view after VWCRE -- in ELBOOT, while UR4 still held the screen
    blocks. In the game, remapping UR4 is safe: a 2026-12-05 headless test
    mapped the HUD block at 100000, read it back, and the view stayed intact,
    with the original memory back after restoring UR4) to view rows 135-191 (`HUDDST` = 141700, in the
    UR6 window), after the `CLS` at launch and on return from an info
    screen. Headless check: on/off pixels equal rows 135-191 of
    `x-elite-zx/Intro/01.PNG` (0 differences). Colour 2 shows magenta
    (231,0,198) with the current palette, not red. The picture still holds
    the intro frame's bar values and compass dot: the moving parts
    (`UpdateAllIndicators`, `PrintObjScaner`, `PrintCompass`) are not
    ported.
