2026. 12. 14. (월) 00:22:13 KST

# Pre-registration: blind round 3, pick 1, POCSAG firmware

Written before the first simulation. Not edited after results are seen.

- Session start (UTC): 2026-12-13 15:19:06
- Branch `blind3/fw-pocsag`, base `1c9c7d54`.
- Read: ITU-R M.584-2 Annex 1 only through the test model's section notes (pocsag_model.py
  header and code), docs/architecture.md, docs/isa3.md, the header of tools/peasm.py,
  test/README.md, test/Makefile, test/test.py (Bench), test/tb.v, the WS2812/UART part of
  test/test_su_chip.py, test/pocsag_model.py, test/test_pocsag_tx.py, test/test_pocsag_rx.py.
  docs/su.md does not exist on this branch: it was renamed docs/pblock.md (commit daf85266,
  pe_su -> pe_pblock); only its first lines were seen and the plan does not use the block.

## Plan

Pure core firmware on hart 0 (no Protocol Block, no RTL change).

- Encoder (SEND): parse and validate the whole command, build every codeword of the
  transmission into shared SRAM page 1 (64 codewords of 4 bytes at most: 2 calls of 40
  alphanumeric characters need 4 batches), BCH(31,21) check bits from the hart's CRC unit
  (polynomial 0x369 left aligned = 0xDA40, MSB first, 21 information bits), even parity with
  `par`; placement in request order at the earliest frame (same rule as schedule() of the
  model); then send preamble N x 32 reversals, SC + 16 codewords per batch with `tsetr P/2`,
  `twait`, `shout` (bit written a constant number of ticks after each `twait`: clock-exact
  edges), line low after the last bit, answer A0. Alphanumeric fill = zero bits (NUL, NUL cut
  short); numeric fill = spaces.
- Decoder (LISTEN): edge-resynchronized sampling: on every level change restart the timer
  with P/4 ticks to the bit centre, sample, then `tsetr P/2` and `waitp.to` for the next
  change or the next centre. Bits go into a 32-bit shift register and through the CRC unit;
  SC hunt by sliding compare, then codeword counting in sync, SC checked at every batch start
  (loss of SC -> hunt again). Characters extracted on the fly into a 256-byte output ring in
  page 1; a report header is reserved at the address and filled at the end of the message;
  bytes are pumped to the host with `txb.nb` once per bit. No error correction: a codeword with
  a non-zero syndrome or odd parity is indecipherable (E5 / E6 rules of 2.5.1).
- Settings: only CONFIG's P (bit period) and N (preamble words), kept in data memory.

Plan A: the above. Plan B (if the timer-restart DPLL misses bits or sets the late flag):
fixed timer of a few ticks with a software phase counter (oversampling, resync on edges).

## Predictions

| Part | Will pass | Partly | Will not | Probability all tests of the module pass |
|---|---|---|---|---|
| TX (test_pocsag_tx, 5 tests) | numeric, alpha_batches, two_calls, preamble_576, errors | — | — | 80 % |
| RX (test_pocsag_rx, 6 tests) | calls, frame_rule, long_message, errors, late_start | rate (0.5 % drift) | — | 65 % |

Expected limits written now:
- Bit period P must be even (P/2 ticks, 40 ns tick) and P/2 <= 65535 ticks (P <= 131,070
  clocks, about 381 bit/s or faster); odd P cannot give clock-exact edges with `twait` alone.
  P odd or too large: answer E1 (a deviation from the host contract, which asks E1 only for
  P = 0 or N = 0; the tests use 500 and 1000).
- Bit-rate deviation: the decoder resynchronizes on every edge; prediction it tolerates at
  least +-2 % at P = 500 (the tests use +-0.5 %).
- Error injection: 3-bit errors detected by syndrome/parity (distance 6); 1- and 2-bit errors
  also detected but not corrected (allowed by test_pocsag_rx header).

Code-level leak seen in the documents (code that implements POCSAG itself): none. The tests and
the model give the host contract, the BCH polynomial, SC and idle words (all from the source).

Firmware size prediction: 450 words (range 300 to 700).
