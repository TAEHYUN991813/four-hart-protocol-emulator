2026. 12. 14. (월) 00:27:19 KST (`date` at the time of writing; 2026-12-13T15:27:19Z)

# Pre-registration, blind round 3, pick 3: SeaTalk 1 firmware (`firmware/seatalk1.pe`)

Started (UTC): 2026-12-13T15:23:57Z (first command of the session). Written before any
simulation of this pick; not edited after results are seen.

## Read so far

- Test model `test/seatalk1_model.py`, tests `test/test_seatalk1_tx.py`, `test/test_seatalk1_rx.py`
  (host contract SEND 02 W L D.., LISTEN 03 C), `heldout/judge_rules_blind3.md`.
- `docs/architecture.md` (pins, timing, instructions, encodings), `docs/isa3.md`, the header of
  `tools/peasm.py`, `test/README.md`, `test/Makefile`, `Bench` in `test/test.py`, `test/tb.v`,
  `test/fw_host.py` (`load`, `Host`, `Edges`, used by the tests).
- `docs/su.md` does not exist on this branch: commit `daf85266` renamed it to `docs/pblock.md`
  (94 % similar, "names of the unit after its function, RTL logic unchanged"). That file is read
  in its place, so far only its headings and the table "Protocols and speeds".
- Not read: `src/`, other firmware, other protocols' pages and tests.

## Relevant row of the documents

- `docs/pblock.md`, "Protocols and speeds": `UART | firmware | (per bit by the hart)`. No row
  for SeaTalk, for 9-bit characters or for a wired-OR talker with read-back.
- `docs/architecture.md`: the pins are a wired AND of the harts' drives (`rel` = open drain
  release), `waitp.to` gives up at the end of the timer period with Z = 1, `tset` takes 12 bits
  (4095 ticks), one tick = 40 ns.

## Plan

Plan A (chosen first): software only, hart 0, no Protocol Block, no settings bytes.
- Bit time 4800 baud = 10,416.67 clocks = 5,208.33 ticks; a half bit `tset 2604` (error
  0.17 tick per half, 0.07 % over 11 bits).
- SEND: read W, L and all L bytes (store at most 18), check 3 <= L <= 18 and L = 3 + (D2 & 0x0F),
  else E1. Idle wait: `waitp P0,1`, then (10 + W) bit times counted as pairs of `waitp.to P0,0`
  half periods (2605 ticks); a low restarts the count. Send each bit at a half-period
  boundary (`low`/`rel`), and on a 1 read the line back at the middle (`shin`): low means a
  collision, stop, count R, idle wait again, send the whole datagram again. Answer A0 R.
- LISTEN: `waitp P0,0` on a start, `tset` half bit, sample start, 8 data bits (`shin.lsb`),
  the command bit, at the middles; a datagram collector in data memory (command character
  starts a new one and cancels the old, stray characters ignored, length from the attribute);
  report A1 L D.. when whole; after C reports A0.

Plan B (if A fails on timing or a hart cannot do both reading and reporting in time): split
receive into hart 1 (characters into a ring in data memory) and reporting into hart 0, or use
the Protocol Block in table mode with `od` for the transmit edges (settings through `pbwrite`).

## Predictions

| Direction | Will pass | Partial | Will not pass |
|---|---|---|---|
| Transmit (`test_seatalk1_tx`, 4 tests) | 80 % | 15 % (collision retry or the 10 + W boundary needs a second try) | 5 % |
| Receive (`test_seatalk1_rx`, 3 tests) | 85 % | 12 % (cancel rule or report timing) | 3 % |

- Baud-rate deviation: the receiver samples at the middle from the start edge, so +-2 % moves
  the last sample (command bit, 9.5 bit times in) by about 0.19 bit: expected to pass.
  The transmitter's own error is 0.07 % per character.
- Error injection (collision): detected at the middle of the first 1-bit this chip sends where
  the other sends 0 (bit 7 of A4 vs 24, bit 0 of 21 vs 20); expected R = 1 in (a) and (b), 0 in (c).
- Errors: E1 for L = 2, 19, attribute mismatch, short; E0 for unknown; expected to pass first time.

## Settings

Configuration registers used: none (no `pbwrite`, no `LINE_W`, no `DATA_W`). Setting bytes: 0.
Timer: `tset` only, `tpre` 0.

## Size

Firmware words expected: 110 to 160.
