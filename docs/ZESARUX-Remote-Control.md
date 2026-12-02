# Driving ZEsarUX Remotely via ZRCP

This describes how to control a running ZEsarUX session over its Remote
Command-Line Protocol (ZRCP) — a plain-text TCP protocol that lets an
external process fully drive the emulator: set breakpoints, step, read/write
memory and registers, and inspect the screen. The intended workflow is: a
human starts (and, when needed, un-pauses) the emulator; everything else —
setting breakpoints, resuming execution, capturing state — is driven
remotely over the socket.

## 1. Starting the emulator

Launch with the remote protocol enabled from the start, so it's available
the instant the emulator comes up:

```
zesarux.exe --enable-remoteprotocol --remoteprotocol-port 10000 --machine 128k --tape "SOMETAPE.TAP"
```

To catch execution at a specific point right from boot (rather than
connecting after the fact and hoping nothing important already ran),
pre-arm a breakpoint on the command line too:

```
zesarux.exe --enable-remoteprotocol --remoteprotocol-port 10000 --machine 128k ^
  --enable-breakpoints --brkp-always --set-breakpoint 1 "PC=7000H" --tape "SOMETAPE.TAP"
```

- `--brkp-always` matters specifically for a condition that's already true
  at the very first instant (like `PC=0` at reset) — breakpoints normally
  only fire on a false→true *transition*, and a condition that's true
  before monitoring even starts never gets to transition, so it silently
  never fires without this flag. For a condition reached partway through
  execution (like `PC=7000H` after boot/load), it's not required, but
  doesn't hurt to include.
- Breakpoints set via the command line are enabled by default — there's no
  `--enable-breakpoint <n>` CLI flag, only `--set-breakpoint` (which arms
  it) and `--disable-breakpoint` (which doesn't).
- `--snap file.z80` (loading a snapshot at startup) is more reliable than
  issuing `snapshot-load` over the socket at runtime — the latter has been
  observed to crash the emulator outright. Prefer `--snap`/`--tape` on the
  command line, or `smartload` (see §6) if the user is loading it
  interactively.
- If loading from tape, ZEsarUX's fast-load kicks in automatically and
  completes near-instantly — by the time a connection is established,
  execution may already be well past the loading screen. There's no way to
  pause *before* the auto-load without avoiding `--tape`/`--snap` on the
  command line entirely and loading interactively instead once connected.

If the emulator was already running and you just need remote access turned
on, enable it from its own menu (Settings → Advanced → Enable Remote
Protocol, or equivalent) — the port becomes reachable once that's done.

## 2. Connecting

Plain TCP, no handshake beyond the initial banner text. From PowerShell:

```powershell
$client = New-Object System.Net.Sockets.TcpClient("127.0.0.1", 10000)
$stream = $client.GetStream()
Start-Sleep -Milliseconds 300
$buf = New-Object byte[] 65536
$n = $stream.Read($buf, 0, $buf.Length)
Write-Output "BANNER: $([System.Text.Encoding]::ASCII.GetString($buf, 0, $n))"

$bytes = [System.Text.Encoding]::ASCII.GetBytes("get-registers`n")
$stream.Write($bytes, 0, $bytes.Length)
Start-Sleep -Milliseconds 300
$n2 = $stream.Read($buf, 0, $buf.Length)
Write-Output "REGS: $([System.Text.Encoding]::ASCII.GetString($buf, 0, $n2))"

$client.Close()
```

A short `Start-Sleep` after every write is necessary — there's no
"wait for response" primitive, and reading too early just returns nothing
or a partial/stale buffer. Each command's response ends with a fresh
`command>` prompt, which is a reasonable (if crude) marker that the
response is complete if you need to parse output programmatically.

**Do not define PowerShell `function`s in these scripts.** In at least one
harness environment, script blocks containing a `function` definition
reliably fail with an opaque `EPERM ... uv_spawn` error, even though
functionally-identical inline code (no `function` keyword) runs fine.
Prefer writing everything inline, or repeating small blocks of code, over
factoring out a reusable helper function.

## 3. Numeric values: everything defaults to decimal

This is the single most common source of silently-wrong results. Every
ZRCP command that takes a numeric value — breakpoint conditions,
`read-memory` addresses — parses a bare number as **decimal** unless it has
an explicit suffix. Writing `PC=E923` (no suffix) either errors outright
(if the value happens to contain a letter, making it an invalid decimal
literal) or, worse, silently parses as something else entirely and no error
is raised.

Always suffix hex values with `H`:

```
set-breakpoint 1 PC=E923H
read-memory E923H 16
```

(`read-memory 59683 16` — the decimal equivalent of `E923H` — also works;
either convention is fine as long as it's consistent and deliberate.)

## 4. Breakpoints

Setting a breakpoint at runtime (as opposed to via the `--set-breakpoint`
CLI flag) is a **two-step** process — neither the global switch nor
`set-breakpoint` alone is sufficient:

```
enable-breakpoints          # global switch, only needs doing once per session
set-breakpoint 1 PC=E923H   # define the condition
enable-breakpoint 1         # arm this specific slot
```

`get-breakpoints` lists all 100 slots' current state (`Enabled 1: PC=E923H`,
`Disabled 2: None`, ...) — useful for confirming a breakpoint actually took
before relying on it.

**The "parked exactly on the breakpoint" trap**: if execution is currently
sitting at the exact address a breakpoint is watching, simply resuming can
re-trigger it immediately without the CPU actually advancing (registers,
including `R`, come back identical across the "resume"). If you need to
continue past a breakpoint you're currently stopped at, either:
- disable it first (if you don't need to hit it again), or
- catch the *next* occurrence naturally, since by the time execution loops
  back around to that address again, real work will have happened in
  between.

**Reliable "first genuine call to routine X" procedure** — useful for
capturing state at a well-defined point rather than an arbitrary moment
mid-execution:

1. Arm a breakpoint at a known-early, always-reached point (e.g. the
   program's actual entry point after loading, not the ROM reset vector).
2. Once hit, disable that breakpoint and arm a new one at the real target.
3. Resume (see §5) — the first hit here reflects the state *before* the
   target routine has done any work this call (useful as a "before"
   baseline, but not generally what you want for "post-computation"
   results).
4. Resume again — the second hit reflects a fully-completed prior call's
   results, which is usually the meaningful capture point.

## 5. Resuming execution — and the native debug-menu trap

When a CLI-armed breakpoint fires, ZEsarUX opens its own native "Debug CPU
(brk cnd)" popup window inside the emulator. While that's open, `run` and
`enter-cpu-step` both fail (`Error. Can not enter cpu step mode. You can try
closing the menu`) — the socket commands genuinely can't drive past it while
it's up.

**In practice, neither dismissal method is 100% reliable on its own** — this
is the single most time-consuming friction point in driving ZEsarUX
remotely. What's actually been observed across many sessions:

- `close-all-menus` is the more consistently effective one for the "Debug
  CPU (brk cnd)" popup specifically, *even though it often prints* `ERROR.
  Can not close all menus` *and still successfully dismisses the popup and
  resumes execution anyway* — the error text does not mean the command
  failed. Don't treat that error as fatal; check `get-registers`/
  `get-text-overlay` afterward to see what actually happened before retrying.
- `send-keys-ascii 100 27` (Escape) sometimes works when `close-all-menus`
  doesn't, and vice versa — if one doesn't move the PC, try the other before
  assuming the emulator is stuck.
- Sending Escape when no popup is actually open opens the regular Main Menu
  instead, which *also* halts execution — `close-all-menus` reliably
  dismisses the plain Main Menu (as opposed to the debug popup, where it's
  merely usually reliable).
- **Always verify a resume actually did what you think** — compare
  `get-registers` before and after (PC changed? `R` register advanced?
  shadow registers changed?) rather than assuming success from the absence
  of an error, since a "successful-looking" response can still mean nothing
  actually executed.

Confirm which popup (if any) is open with `get-text-overlay`, which returns
whatever menu text is currently displayed, before deciding which dismissal
method to try.

### Resuming does not reliably advance "one breakpoint hit"

If the same breakpoint condition can fire many times in a tight loop (e.g.
once per iteration of an inner loop that runs 13+ times per frame), a single
resume call can silently skip past **multiple** pending hits — sometimes
landing on the very next occurrence, sometimes 2-3 occurrences later,
sometimes running an entire extra frame before stopping again. This isn't
predictable enough to count on. Two consequences:

- **Don't assume "I resumed once, so I'm at iteration N+1."** Verify which
  iteration you're actually at from data that uniquely identifies it (e.g.
  a loop pointer register, not just "the count of resumes I've sent").
- **For guaranteed single-frame precision, prefer a compound breakpoint
  condition that pins the exact state you want** (see §4a) over a chain of
  plain `PC=` breakpoints and repeated resumes — it sidesteps the skip
  problem entirely, at the cost of usually needing a fresh restart per
  target rather than being able to chain forward from where you already are.

## 4a. Compound breakpoint conditions — pinning an exact loop iteration

`set-breakpoint` conditions aren't limited to a bare `PC=`. ZEsarUX supports
a real expression language — register comparisons combined with `and`/`or`,
plus `PEEK(addr)`/`PEEKW(addr)` to read memory directly in the condition:

```
set-breakpoint 1 PC=E995H and IX=6602H
set-breakpoint 1 PC=E995H and IX=6602H and PEEK(0E2BDH)=49H
```

This is the reliable way to catch one *specific* iteration of a loop that
runs many times per frame (e.g. "the 2nd of 13 face computations, in this
specific frame, not an earlier or later one with different data") — far more
robust than counting resumes. Two things worth knowing:

- **A loop or routine can run more times before "the real" state you care
  about than you'd expect** — e.g. a per-frame computation might genuinely
  execute twice (an earlier throwaway/warm-up pass, then the one that
  actually produces what you see on screen) even though both share the same
  "zero interrupts elapsed since boot" shadow-register signature (see §7a).
  If a `PC=X and IX=Y` condition fires but the data doesn't match what you
  expected, add a `PEEK(addr)=val` clause checking some other known-good
  value from that state (a matrix constant, a table entry) to pin the
  *specific* occurrence you actually want, not just any occurrence matching
  the loop-position condition alone.
- Numeric literals inside a condition follow the same decimal-by-default
  rule as everywhere else in ZRCP (§3) — `PEEK(E2BDH)` needs the `H` suffix
  same as any other address.

## 6. Loading software interactively

If you don't want to fight the command-line loading quirks, connect first
and drive the load from a cold `PC=0` breakpoint:

```
smartload elite128.z80
```

or for a tape image, `smartload some.tap` (same auto-detection as choosing
"Smart load" from the menu). As with the CLI flags, `.z80` snapshot loading
has been observed to be less reliable than tape loading — if a snapshot
load doesn't respond or the emulator becomes unresponsive, that's a known
failure mode, not necessarily something wrong with your command.

## 6a. Verifying "this is genuinely the state I think it is"

When hand-tracing game logic, it matters a lot whether a captured register/
memory snapshot is really from the frame or call you intend, not a
superficially-similar one. A few techniques, roughly in order of how
strong the guarantee is:

- **Shadow registers as a "no interrupts since boot" check.** Right after
  connecting with a fresh boot and no resumes yet, note `AF'`/`BC'`/`HL'`/
  `DE'` from `get-registers`. If, after some breakpoint-catching sequence,
  those shadow values still match, no interrupt (and therefore no video
  frame) has elapsed since boot — a strong, reliable signal *for that one
  check*.
  **This does NOT generalize to "still on the same pass/call" for later
  comparisons.** Shadow registers are only swapped by specific `EX AF,AF'`/
  `EXX`-type instructions, which don't necessarily execute on every
  loop iteration or every internal sub-pass of a routine — two genuinely
  different calls (e.g. an early throwaway pass vs. the real one) can share
  an identical shadow signature. Once you've resumed past the initial catch,
  don't treat a shadow-register match alone as proof you're looking at the
  same call you were before.
- **A memory value that's unique to the state you want** (§4a's `PEEK`
  clause) is a much stronger guarantee than any register-based heuristic,
  precisely because it's checking the actual data you care about, not a
  proxy for it.
- **A pointer register that should advance predictably** (e.g. a loop index
  or table pointer) can be used to positively identify *which* iteration
  you landed on after a resume, even when the resume itself skipped an
  unpredictable number of hits (§5) — read it back and compute the actual
  position (`(ptr - table_base) / stride`) rather than trusting the resume
  count. Cross-check by reading a few bytes at that computed address and
  confirming they match the data you expect to find there.

## 6b. The screen's rightmost column may not be visible

If you're reading printed values off the emulator's screen via a
`get-ocr`/screenshot workflow (as opposed to reading memory directly), be
aware the *actual visible display* in some capture/screenshot setups can
crop the last column of the emulated screen. A two-digit number whose
second digit lands exactly in that hidden column silently displays as if it
were one digit shorter — e.g. `65` reads as `5`. This is very easy to
mistake for a real numeric bug in whatever you're debugging. If values you
read off-screen look suspiciously small/wrong compared to what you compute
independently, check whether the display is being cropped before assuming
the underlying program is wrong — prefer wrapping printed output well
before the physical screen edge (leave a safety margin of a few characters)
over relying on the display's own end-of-line wrap.

## 7. Checking machine/paging state

- `get-current-machine` — confirms which machine profile is active (e.g.
  `ZX Spectrum+ 128k`). Useful after a `set-machine` call, since that can be
  flaky over the socket — verify rather than assume it took.
- `get-memory-pages` — on 128k machines, shows the current ROM/RAM bank
  mapping (e.g. `RO1 RA5 RA2 RA0`). If code you expect to be running doesn't
  match what you read at its known address, checking this first can save a
  lot of confusion — you may be looking at the wrong bank, not a real
  bug.
- `get-ocr` — a crude but effective way to confirm *what screen* is
  currently displayed without needing an actual screenshot: it OCRs the
  text characters currently on screen. Good for confirming you've reached
  the expected menu/prompt before proceeding.

## 8. Command quick reference

| Command | Purpose |
|---|---|
| `get-registers` | Current CPU register state |
| `read-memory <addr>H <len>` | Dump memory (remember the `H` suffix) |
| `get-current-machine` / `set-machine <id>` | Query/change machine profile |
| `get-memory-pages` / `get-paging-state` | 128k bank mapping |
| `enable-breakpoints` | Global breakpoint switch (once per session) |
| `set-breakpoint <n> <condition>` | Define a breakpoint's condition (supports `and`/`or`, register compares, `PEEK(addr)` — see §4a) |
| `enable-breakpoint <n>` / `disable-breakpoint <n>` | Arm/disarm a specific slot |
| `get-breakpoints` | List all slots and their state |
| `send-keys-ascii <ms> <code...>` | Send keypress(es); also resumes past a debug popup |
| `send-keys-string <ms> <text>` | Type a string |
| `get-ocr` | OCR the currently displayed screen text |
| `get-text-overlay` | Read any currently-open menu's text |
| `close-all-menus` | Dismiss the Main Menu reliably; often also dismisses the debug-break popup despite printing an `ERROR` (see §5) |
| `smartload <file>` | Interactively load a tape/snapshot, auto-detecting format |
| `quit` | Close the ZRCP connection |
