# 433 MHz OOK baseband codes: remote control and Manchester sensor frames

| File | Role | Words |
|---|---|---|
| `firmware/ook.pe` | The data line of an OOK (on-off keying) transmitter or receiver module, 1 = carrier on. Hart 0 sends, hart 1 receives; each picks the code from the data memory. Remote code: the 1:3 / 3:1 pulse code of EV1527 and PT2262 encoders, sync 1:31, 24 pulse bits most significant first, repeated; the receiver measures every high and low, finds the sync by its ratio (no fixed T), checks the 1:3 / 3:1 ratios and reports a code when two words in a row are the same, once per transmission. Manchester: IEEE 802.3 direction (a 1 rises in the middle of its cell), preamble of 16 ones, a 0, length, bytes least significant bit first, 8-bit sum; the receiver locks on the preamble and re-times every bit on its middle edge. | 285 of 512 (hart 1 from word 103) |

No RTL change: `tset`/`tsetr`/`twait` grids for sending, `waitp.to` time-outs counted in units for the pulse widths, the host FIFO. Checked in simulation only, not on a board.

## Sources

| Source | Used for |
|---|---|
| rc-switch library (github.com/sui77/rc-switch, `RCSwitch.cpp`), protocol 1 | pulse length 350 us; sync 1 high + 31 low, 0 = 1 high + 3 low, 1 = 3 high + 1 low (in pulse lengths); bits sent most significant first, the sync after each word, the word repeated; PT2262 tri-state digits as two bits (0 = 00, F = 01, 1 = 11). This is an open-source implementation of the EV1527/PT2262 format, a secondary source: the EV1527 data sheet could not be fetched and the PT2262 data sheet found (Princeton Technology, short form) has no waveform figures |
| IEEE 802.3 Clause 7.3.1.1 as quoted in `docs/architecture.md` | Manchester direction: first half of a cell the complement of the bit, second half the bit |
| this firmware | the Manchester frame (16 ones, 0, length, bytes LSB first, sum). Oregon Scientific v2.1/v3 sensors use Manchester OOK at 1024 bit/s with their own nibble format, which is not modelled; the frame here is a general one |

## Pins

| Constant | Default | Use |
|---|---|---|
| `TX` | P0 | to the OOK transmitter's data input, low when idle |
| `RX` | P1 | from the OOK receiver's data output. Assemble with `RX` = 0 for a loopback on one chip |

## Host interface and data memory

| Code | Host to hart 0 | Hart 1 to host |
|---|---|---|
| Remote | 3 bytes (bits 23..16, 15..8, 7..0), then R (words to send) | 3 bytes of a code seen twice in a row |
| Manchester | n (1 to 31), then n bytes | n, then n bytes of a frame with a right sum |

| Address | Use |
|---|---|
| `0x00` TMODE, `0x01` RMODE | 0 remote code, 1 Manchester (read once at start) |
| `0x02` TCNT | transmissions sent |
| `0x03` RCNT | codes or frames reported |
| `0x04` RERR | pulses with a wrong ratio or a glitch, a missing middle edge, a wrong sum or length |
| `0x05` RWRD | remote: words received |
| `0x06`-`0x08` | remote: the last word |
| `0x09` | remote: equal words in a row - 1 (0xFF after a pause) |
| `0x20`-`0x3F` | Manchester bytes received (frame buffer) |

## Timing

Remote code: one pulse length T is `TH:TL` ticks (8,750: 350 us). Each edge of the sender is one tick after a period boundary: a 0 is exactly T high and 3 T low, a 1 3 T high and T low, the sync T high and 31 T low. The receiver counts highs and lows in units of `U` ticks (625: 25 us); a low of 8 times the high before it is a sync (recognized after 8 T, not at its end, so a word is reported without waiting for the next transmission); a bit needs the longer part at least twice the shorter. A low of 512 units (12.8 ms) ends a transmission, so the same code sent again later is reported again.

Manchester: half a bit `MHH:MHL` ticks (12,207: 1024 bit/s); every edge, including the last one of a frame, comes two ticks after a half-cell boundary. The receiver waits three quarters of a bit (`MQH:MQL`) after each middle edge, reads the first half of the next cell (its complement) and then needs the middle edge within half a bit.

## Tests

`test/test_ook.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_ook

The models are written from the sources above, not from the firmware: the pulse train of a word with its sync, tri-state digits, Manchester cells and frames, a decoder of a recorded line that takes every high and low as exactly 1, 3 or 31 T, and senders with jitter on every pulse. Most tests run at 1/10 of the times (T = 35 us, 10,240 bit/s); two run at the default times.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `d4ef761`, two simulations sharing a machine at load 23 of 32):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_ook_model` | the models alone: tri-state digits, 1:3/3:1 pulses and the 1:31 sync, Manchester cells and the start of a frame | PASS | | 0 s |
| `test_ook_code_tx` | hart 0 at T = 35 us (1/10): code A53C0F three times, then the tri-state code 0F1F0F1F0F1F (pulse bits 1D1D1D) once | PASS | both decoded by the model, most significant bit first; every high and low exactly 1,750, 5,250 or 54,250 clocks (1, 3, 31 T; the sync that ends a transmission longer, as the line then idles); late flags 0; 285 words | 130 s |
| `test_ook_code_rx` | hart 1 at T = 35 us with +-10 % jitter on every pulse, unit 2.48 us: 5A0F31 three times; 123456 once; 123456 twice; a pause and 5A0F31 twice; FFFFFF with bit 5 as a 1:1 pulse, twice; 0F0F0F at T x 0.7 and 707070 at T x 1.4, twice each | PASS | reports `5a0f31` (once for three words), nothing for the single 123456, `123456` for two, `5a0f31` again after the pause, nothing for the 1:1 words (RERR counted), `0f0f0f` and `707070`; late flags 0 | 405 s |
| `test_ook_manch_tx` | hart 0 at 10,240 bit/s (1/10): a frame of 3 bytes | PASS | 16 ones, the 0, `03 12 AB FF` and the sum `BF` in IEEE 802.3 cells as the model makes them; every edge on the 2,442-clock half-bit grid, the last one of the frame included | 54 s |
| `test_ook_manch_rx` | hart 1 at 10,240 bit/s, x1, x1.05, x0.95; a wrong sum; a preamble of 5 ones; a cell without its middle edge; a good frame after them | PASS | the 3 frames reported; the wrong sum and the missing middle edge counted (RERR 2); the short preamble not taken; the last frame reported | 165 s |
| `test_ook_realtime` | both harts at the default times (T = 350 us, unit 25 us), receiver on the sender's pin: code C3965A, two words | PASS | both words decoded by the model with every high and low exactly 17,500, 52,500 or 542,500 clocks (1, 3, 31 T); the code reported once; late flags 0 | 447 s |
| `test_ook_manch_realtime` | both harts at 1024 bit/s, receiver on the sender's pin: a frame of 2 bytes | PASS | `02 4F C0` taken back; every edge on the 24,414-clock half-bit grid | 227 s |

## Controls

Each control is a copy of `ook.pe` with one planted bug, run with `OOK_FW=<path>`.

All three fail at the check they aim at.

| Planted bug | Test | First failure |
|---|---|---|
| A 0 sent as T high and 2 T low (one `twait` left out) | `test_ook_code_tx` | a pulse of 1,750 / 3,500 clocks: not 1:3 |
| Every equal word reported (the check for the second word left out) | `test_ook_code_rx` | three words of 5A0F31 reported twice (`5a 0f 31 5a 0f 31`) |
| Manchester cells inverted (`jnc` for `jc` in `mbyte`) | `test_ook_manch_tx` | the cells differ from the model's |

## Limits

- Remote code: 24 pulse bits only (no 12-bit HT12E or other protocols of rc-switch), no rolling codes; the sync must be at least 8 times its high part.
- Manchester: the frame format is this firmware's own; no Oregon Scientific nibble decoding, no checksum other than the 8-bit sum.
- The RF part (433.92 MHz carrier, ASK modulation, receiver squelch) is outside the chip.
- Simulation only: no board, no gate-level run.
