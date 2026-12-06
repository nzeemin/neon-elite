# NeonBTL console debugger — recipe for this project

`x-neonbtl-debugger/neonbtldebug.exe` is the NeonBTL core with a stdin/stdout
command prompt (full command list: `x-neonbtl-debugger/README.md`). It runs the
real `System.dsk`, so Claude can test the built game without the GUI emulator.

## Build + disk + boot (verified 2026-12-01)

Work in a scratch dir, not the repo (the debugger writes `trace.log` to cwd).
Don't touch `x-neonbtl\System.dsk` — that's the user's GUI disk.

```sh
# 1. build (PowerShell, repo root): cmd /c 'call ".\!compilelink.bat"'
#    last line SUCCESS; on failure it prints the error lines from the .LST
# 2. fresh disk in $WORK (same as !runneonbtl.bat, minus the GUI launch)
cp x-neonbtl-debugger/pk11.rom  $WORK/
cp x-neonbtl/SystemOrig.dsk     $WORK/System.dsk
cp ELITE.SAV ELCODE.LZS         $WORK/
cd $WORK
/c/bin/rt11dsk.exe a System.dsk ELITE.SAV
/c/bin/rt11dsk.exe a System.dsk ELCODE.LZS
# 3. boot
printf 'diskfd0 attach System.dsk\ncf1200\nscreen boot.png\nq\n' \
  | neonbtldebug.exe --ram:512 | iconv -f UTF-16LE -t UTF-8
```

- Use `--ram:512` (the default; `tools/runscen.py` uses it too). With
  `--ram:1024` the headless debugger shows an empty game view once ELBOOT
  unpacks the HUD into its 8K block (GET8K then returns blocks 0234xx-0236xx
  instead of 0034xx-0036xx, and `memsave` does not contain the written
  block), although the GUI emulator runs the same build fine at 1024 KB
  (2026-12-03) -- a debugger-side difference, not a game bug.
- Output is UTF-16LE when piped; pipe through `iconv`.
- `System.dsk` autostarts `ELITE` (startup script ends with `.ELITE`). After
  `cf1200` the game is loaded and idle in `WTKEY` (`START2`) on the Saturn
  loading picture; one key (`k SPACE`, `cf300`) starts the title screen.
  Scenario builds (`runscen.py`) run their test before `START2`, no key.
- `statesave booted.st` right after boot; later runs: attach disk +
  `stateload booted.st` to skip the ~24 s boot. **A saved state holds the
  old code in RAM** — after every rebuild, boot fresh (`cf1200`) again.

## Driving the game

- `k SPACE` + `cf100` advances one `WTKEY` screen; `screen FILE.png`
  (832x600, lines doubled) to view it. Read the PNG to inspect it.
- Game code runs in **USER** mode, the OS/keyboard idle loop in HALT mode.
  Breakpoints on game code need the `U` postfix: `b055054U`, then `c`.
  Addresses come from `ELCOD1.lst` (column 2 is the octal address).
- `r` registers, `m ADDR` memory (in the current mode's map), `l8` last 8
  instructions — handy to see who called the breakpointed routine.
- `d`/`m` page output and eat queued lines; use `D` or add blank lines.

## Comparing a frame with the Spectrum

- Neon screenshot (832x600): one Neon pixel = 2x2 PNG pixels. Since the
  2026-12-06 screen change (stride 68, `WINLFT = 5`, `WINTOP = 36`,
  `VIEWX = 2`, `VIEWY = 20`) the Spectrum paper pixel (x,y) is
  ((px-176)/2, (py-112)/2), i.e. (0,0) is at PNG (176,112) =
  (2*(16*WINLFT+4*VIEWX), 2*(WINTOP+VIEWY)) (`NEON_X0`/`NEON_Y0` in
  `tools/scencmp.py`). the 320-px area is
  PNG 96..~730 (the window shows up to Neon px ~365, the last few margin
  pixels are hidden). Before: `WINLFT = 10`, origin PNG (320,80) -- older
  compare scripts in scratch folders still use 320. Line pixels have
  green > 100; the background is black.
- For numbers rather than pictures: break at `WTKEY` (`b2170U` as of 2026-12-06;
  check `ELCOD1.LST`), `memsave`, and decode with the USER map
  (UR0..UR6 = 340,400,...,640; physical = UR*256 + offset). Resolve label
  addresses from `ELCOD1.lst` -- they move on every rebuild.

## Sanity check

Current `START2:` test: each key press shows the next intro frame; frames
1-128 must match `x-elite-zx/Intro/01.PNG`..`128.PNG` pixel for pixel.
