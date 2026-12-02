# Trading in ZX Spectrum 128K Elite

This document describes how the trading system works in the original ZX
Spectrum 128K Elite, as implemented in the Z80 code (`elite.asm`,
IDA disassembly). It covers the market data model, procedural price/stock
generation, the Market Prices / Buy / Sell / Inventory screens, the quantity
entry engine, the cash system, and the legal-status side effects.

## The 17 commodities

The market always trades the same 17 goods, indexed 0–16 (0x00–0x10):

| Idx | Good | Unit |
|----:|------|------|
| 0x00 | Food | t |
| 0x01 | Textiles | t |
| 0x02 | Radioactives | t |
| 0x03 | Slaves | t |
| 0x04 | Liquor & Wines | t |
| 0x05 | Luxuries | t |
| 0x06 | Narcotics | t |
| 0x07 | Computers | t |
| 0x08 | Machinery | t |
| 0x09 | Alloys | t |
| 0x0A | Firearms | t |
| 0x0B | Furs | t |
| 0x0C | Minerals | t |
| 0x0D | Gold | kg |
| 0x0E | Platinum | kg |
| 0x0F | Gem-Stones | g |
| 0x10 | Alien Items | t |

Good names are printed via the message system: message code `0xD0 + index`
(see `PrnOneProduct`). The unit suffix is chosen by `sub_B06F` purely from
the index: `0x00–0x0C` and `0x10` print `t`, `0x0D–0x0E` print `kg`, `0x0F`
prints `g`.

**Alien Items are never for sale**: at the very end of `GenerateProductPrice`
the freshly generated quantity for the last slot is overwritten with zero
(`ld hl, PilotPlProdAlienIt / ld (hl), b` with `b = 0` after the loop).
The player can only *hold* them (scooped in combat) and sell them.

## Market state and where it lives

Three parallel 17-entry tables:

| Table | Contents | Storage |
|---|---|---|
| `PilotPlanetProduct` | station stock, one byte per good, 0–63 (`0` = not traded here) | **inside the commander data block** (offset +75), so the current market survives a save/load |
| `ProductPrice` | station price, one 16-bit word per good, in 0.1 Cr units | scratch RAM, regenerated on demand |
| `PilotCargo` | the player's hold, one byte per good | commander data block (offset +24) |

One more byte matters: `PilotRnd` (commander data offset +23) — the random
byte the whole market was generated from. Because both `PilotRnd` and the
stock table are saved with the commander, a loaded game can rebuild the
exact same prices via the `GenerateAnotherPrice` entry point (used by
`InitGame`), which regenerates from the stored `PilotRnd` instead of drawing
a fresh random number.

## Procedural generation: `GenerateProductPrice`

Called on arrival after every hyperspace jump (from `sub_D6B3`), so the
market re-rolls once per jump and then stays fixed while docked.

```
GenerateProductPrice:
    PilotRnd = RndWord          ; capture one fresh random byte
GenerateAnotherPrice:           ; alt entry: reuse the saved PilotRnd
    for each of the 17 goods ...
```

Each good has a 4-byte template in `TableBasePrice`:

```
byte 0  base price     (E)
byte 1  economy factor (D): bits 0-4 = gradient multiplier,
                            bit 7   = gradient sign
byte 2  base quantity  (B)
byte 3  random mask    (C)
```

Per good, with `economy = PlanetEconomy` (0–7) and `rnd = PilotRnd`:

1. **Gradient** = `(D & 0x1F) * economy` (computed by repeated addition in a
   `djnz` loop; zero if the multiplier is zero).
2. **Quantity** = `(baseQty + (rnd & mask)) ± gradient`, where the sign is
   taken from bit 7 of `D` (bit clear ⇒ the gradient is negated via
   `inc a / neg`, i.e. *subtracted*). A negative result is clamped to 0
   (`bit 7,a / xor a`), then masked with `and 0x3F` → final range 0–63.
3. **Price** = `(basePrice + (rnd & mask)) ± gradient`, with the **opposite**
   sign convention (the `jr z`/`jr nz` around the negate is inverted
   relative to the quantity path). The 8-bit result is then shifted left
   twice into a 16-bit value (`sla c / rl b` ×2), i.e. **multiplied by 4**,
   and stored in `ProductPrice` in 0.1 Cr units. So an 8-bit internal price
   of `0x13` displays as `19×4/10 = 7.6 Cr`.

The same single random byte (`PilotRnd`) seasons *every* good on the station
— goods differ only via their per-good `mask`, base values, and economy
gradient. This is the classic Elite market: agricultural worlds sell cheap
food and buy machinery dear, and the one shared random byte produces the
per-station "fluctuation" around the economy-driven baseline.

## Cash

The credit balance is held in two 16-bit words in the commander block:

- `PilotCash1` — fractional part in **0.1 Cr units** (0–9999 ⇒ 0.0–999.9 Cr)
- `PilotCash2` — **whole thousands** of credits

Four helpers manipulate it:

| Routine | Action |
|---|---|
| `DecCASH` | subtract `DE` (0.1 Cr units) from `PilotCash1`, borrowing 1 from `PilotCash2` (= 10000 tenths) when needed; carry set = insufficient funds |
| `DecCASH_1000` | subtract `DE` whole thousands from `PilotCash2` |
| `IncCASH` | add `DE` (0.1 Cr units), carrying into `PilotCash2` past 999.9 |
| `IncCASH_1K` | add whole thousands |

Crucially, trading routines never compute `price × quantity` as a single
multiplication — they call `DecCASH`/`IncCASH` **once per unit** inside a
`djnz` loop. This sidesteps 16-bit overflow entirely (the priciest good at
maximum quantity would overflow a 16-bit product) at the cost of a few
hundred cycles nobody notices.

## Screen plumbing: the walking pointers

All four trade screens share one iteration protocol, reset by `sub_B52E`:

```
byte_AF30  current good index (0-16)
word_AF31  -> player's hold entry     (starts at PilotRnd,       pre-incremented by 1 per row)
word_AF33  -> station price entry     (starts at ProductPrice-2, pre-incremented by 2 per row)
word_AF35  -> station stock entry     (starts at PilotPlanetGov, pre-incremented by 1 per row)
```

Each pointer deliberately starts one entry *before* its table and is stepped
at the top of every loop iteration, so the same "advance, then use" code
serves every row including the first.

Two shared row printers sit on top of this:

- **`PrnOneProduct`** — one Market Prices / Buy row: name, unit, price
  (4-digit field, printed as `nnn.n` via `PrintNumber_HL` with carry set),
  then stock as `nn` + unit — or a literal `-` when the stock byte is 0
  (returns carry set = "not traded here").
- **`sub_AFB9`** — one Inventory / Sell row: name + held quantity; prints
  nothing and returns carry if the player holds none.

## Market Prices screen (`Cmd_K_MarketPrice`)

Read-only: header, then a 17-row loop of `PrnOneProduct`. No input beyond
"any key to leave". Prices shown are exactly the words in `ProductPrice` —
there is no per-view re-rolling; what you see is what you'll pay until the
next jump.

## The quantity entry engine (`sub_B333`)

One routine handles every "how many?" question in the game (Buy Cargo, Sell
Cargo, Equip Ship item selection). Its interface:

- **In:** `HL` = a *validation/transaction callback* (stored in `word_B472`).
- **Out:** carry clear and `byte_B471` = the entered 1–2 digit number, or
  carry set = aborted (`A = 2` specifically means "Enter with nothing
  typed").

Flow:

1. Wait for a key. `Enter` with no digits → abort with `A=2`. Keys below
   `'1'` are ignored; `0xFE` (the backspace key code) is ignored at this
   point; anything above `'9'` aborts.
2. First digit: store it in `byte_B471`, echo it, then **call the callback
   immediately**. Carry back from the callback aborts the entry.
3. Wait for a second key. `Enter` → done (1-digit value stands). Digit:
   compute `byte_B471 = old*10 + digit` (via the classic `add a,a / add
   a,a / add a,a / add a,c` ×10 sequence), echo it, **call `sub_B423`
   (rollback — see below), then call the callback again** with the 2-digit
   total. `0xFE` (backspace) also triggers `sub_B423` and restarts the whole
   entry from step 1.

The odd-looking "call the callback after every digit" design is not just
validation — in this game **the callback performs the actual transaction**
(cash deduction, stock/hold update). Typing `1` executes a purchase of 1 on
the spot; typing a following `0` must therefore first *undo* that purchase
before executing a purchase of 10. That undo is the snapshot/rollback pair:

- **`sub_B402` (snapshot)** — saves `PilotCash1`, `PilotCash2`, the current
  good's stock byte, the current good's hold byte, and `PilotFreeCargo` into
  `word_B46A/B46C/byte_B46E/byte_B46F/byte_B470`. Every transaction callback
  calls this first.
- **`sub_B423` (rollback)** — restores all five. Called by `sub_B333`
  between digits and on backspace, and by every failure path.

So the invariant is: after any digit, game state reflects a *committed*
purchase/sale of the value typed so far; the rollback squares things away
whenever that value is about to change or the entry is abandoned.

## Buying (`Cmd_2_BuyCargo` → `sub_B3A1`)

The Buy screen loops over all 17 goods; for each good actually traded here
(`PrnOneProduct` returned carry clear) it saves the print cursor
(`SaveCrdPrn`), shows the prompt `QUANTITY OF <good>/<unit>?` (`sub_B444`)
on the bottom two rows, and runs `sub_B333` with callback **`sub_B3A1`**:

1. `sub_B402` — snapshot.
2. Stock check: `stock -= qty`; borrow ⇒ fail with message `0xB0`
   (quantity unavailable).
3. Cash: `djnz` loop calling `DecCASH` once per unit at this good's price;
   carry ⇒ fail with message `0xC5` (insufficient cash).
4. Hold-space check via `sub_B09D` (does this good occupy a cargo bay
   slot? — only tonne-unit goods do): if so, `PilotFreeCargo -= qty`;
   borrow ⇒ fail with `0xCE` (no room).
5. Hold: `PilotCargo[good] += qty`; 8-bit overflow ⇒ fail with `0xCE`.
6. `SetLegalStatCargo` — see below.

Every failure funnels into `loc_B3E8`: print the message code at X=3
followed by `?`, then `sub_B423` to roll the whole attempt back. After the
prompt, the saved cursor is restored (`sub_B0DE`) and the loop moves to the
next good; after the 17th good the screen tail-jumps to the Inventory.

A curiosity at the top of `Cmd_2_BuyCargo`: while mission 1 is active the
Buy screen is replaced by a special mission pitch (deliver contraband) —
accepting it (`Y`) wipes the hold, grants the Large Cargo Bay, and sets a
"mission cargo aboard" flag in `PilotExtWeapon` bit 5, which subsequently
locks the player out of the Buy screen until the mission resolves.

## Selling (`sub_B4B0` → `sub_B501`)

The Sell screen (`SELL CARGO` header, printed with the danger indicator via
`PrnMess_A_Inidcator`) loops over the 17 goods using `sub_AFB9`, which
silently skips goods the player doesn't hold. For each held good: save
cursor, same `sub_B444` prompt, `sub_B333` with callback **`sub_B501`**:

1. `sub_B402` — snapshot.
2. Hold check: `PilotCargo[good] -= qty`; borrow ⇒ fail with `0xB0`.
3. `sub_B09D`: if a tonne-unit good, `PilotFreeCargo += qty` (space freed).
4. Cash: `djnz` loop calling `IncCASH` once per unit at the station price.

Two asymmetries versus buying are worth noting:

- **Selling does not add stock back to the market.** `PilotPlanetProduct`
  is untouched; the station will not resell what you dumped on it.
- **Selling has no legal-status consequence.** Only *acquiring* contraband
  is a crime (see next section) — offloading it is fine.

The sell prompt's abort handling uses `sub_B333`'s return code: `A=1`
(callback rejected) re-prompts the same good, `A=2` (bare Enter) moves on to
the next good. After the loop: two pauses, then tail-jump to Inventory.

## Legal status (`SetLegalStatCargo`)

Called only from the buy path, with `A` = good index and `B` = quantity
bought:

| Good | Penalty added to `PilotLegalStatus` |
|---|---|
| Slaves (0x03) | qty × 4 |
| Narcotics (0x06) | qty × 4 |
| Firearms (0x0A) | qty × 2 |
| anything else | none |

The result saturates at `0xFF`. The status bands are: `0` clean,
`0x01–0x31` offender, `0x32+` fugitive — which is what the police Vipers
react to out in space.

## Inventory (`Cmd_Ent_Inventory`)

Displays `PilotFreeCargo` (remaining bay capacity, in the header line) and
then the 17-row `sub_AFB9` loop — held goods only. It doubles as the landing
screen for both the Buy and Sell flows, which tail-jump here so the player
immediately sees the effect of their trades.

## Summary of the trading loop

1. Jump to a system ⇒ `GenerateProductPrice` rolls one random byte and
   builds 17 (price, stock) pairs from the economy type.
2. `Market Prices` shows them; `Buy` commits purchases digit-by-digit under
   a snapshot/rollback protocol, charging per-unit and flagging contraband;
   `Sell` is the mirror image minus market feedback and legality.
3. The market stays frozen until the next jump; stock *depletion* from your
   purchases is real and persists (it lives in the saved commander data),
   so you cannot buy the same cheap goods twice.
