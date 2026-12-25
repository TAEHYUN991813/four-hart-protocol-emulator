2026-12-14 00:56:48 KST (월)

# Pre-registration: blind-3 task 6, tm1638 (firmware)

Started (UTC): 2026-12-13T15:54:51Z (first command of the session, `date -u`).
Written before any simulation of firmware/tm1638.pe. Not edited after results are seen.

## Plan A (chosen): plain bit-bang with the hart timer
- Pins: P0 STB, P1 CLK, P2 DIO. STB and CLK driven push-pull high at start (`high`), DIO
  written with `shout.lsb` (push-pull) one tick after each CLK fall, released with `rel`
  before the key bytes and at the end of every transfer.
- One half period = `tset 15` = 15 ticks = 600 ns, so CLK period 1.2 us (0.83 MHz, under
  Fmax 1 MHz), each phase 600 ns (PWCLK >= 400 ns). `tset` again at the start of every
  transfer so a gap waiting for host bytes never makes a `twait` late.
- Key bytes: `shin.lsb` one tick after each CLK rise (device output settles <= 300 ns after
  the fall, 600 ns before the rise).
- Twait: 4 half periods (2.4 us) from the 8th rise of 42h to the first fall of BYTE1; DIO
  released 600 ns after that 8th rise.
- STB: low 1.2 us before the first CLK fall; high 1.8 us after the last rise; high for
  >= 1.2 us between transfers.
- Host parser reads all argument bytes of a request first (data into data memory 0xA0..),
  then checks them and answers E1h without any transfer, or does the transfers and A0h.
  Unknown first byte: E1h (not tested).

## Plan B (not chosen unless A fails): Protocol Block shift unit (docs/pblock.md) as an
LSB-first serial shifter with CLKC idle high. Not chosen: timing rules of TM1638 are slow
(1 MHz), bit-bang meets them with margin and needs no setting register.

## Expected outcome per feature
| Feature | Expect | Probability |
|---|---|---|
| Command bytes 40h/44h/42h/80h-8Fh/C0h-CFh, LSB first | works | 95 % |
| Auto-increment write (40h + C0h|addr + n bytes in one STB period) | works | 92 % |
| Fixed-address write (44h + C0h|addr + 1 byte) | works | 93 % |
| Brightness / display control 80h|c | works | 95 % |
| Key scan read (42h + 4 bytes in one STB period) | works | 88 % |
| DIO direction change and Twait >= 2 us | works | 88 % |
| E1h argument checks with no transfer | works | 90 % |
| Whole module test_tm1638 passing on first run | partial (some timing/late fix needed) | 45 % first run, 90 % within the time box |
Overall outcome: pass 85 %, partial 10 %, fail 5 %.

## Rows of the documents used
- docs/architecture.md: Instructions table (`low high rel`, `shout[.lsb][.od]`, `shin[.lsb]`,
  `tset`/`twait`, `rxb`/`txb`, `ld`/`st [ra]`, `djnz`, `call` one level), Timing (tick 40 ns,
  late flag of `twait`), Load/store address space (0xA0..0xFF data memory), Pins (wired AND).
- docs/isa3.md: not needed (no `.h`, `waitm`).
- docs/pblock.md: only for plan B; no row used.
- test/test.py Bench, test/test_tm1638.py header (host FIFO contract), test/tm1638_model.py.

## Clock and wait limits expected
- Shortest legal half period on this chip: 10 ticks = 400 ns (PWCLK) and period >= 25 ticks
  (1 us) -> fastest legal CLK about 1 MHz with halves of 13 ticks; chosen 15 ticks (600 ns).
- Twait 2.4 us; tCLK-STB 1.8 us; PWSTB >= 1.2 us; setup ~560 ns, hold ~640 ns.
- Code between two `twait` <= ~10 ticks (< 15): no late flag expected.

## Setting registers
None (no Protocol Block register written; plan A uses only hart pin registers and timer).

## Firmware words
Expected 110 to 160 words.
