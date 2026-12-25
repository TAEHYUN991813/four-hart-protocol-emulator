# Result: blind round 3, pick 1, POCSAG firmware

Firmware `firmware/pocsag.pe` (hart 0, pure core instructions, no Protocol Block), tests
`test/test_pocsag_tx.py` and `test/test_pocsag_rx.py` unchanged (model written by another
session from ITU-R M.584-2 Annex 1). Pre-registration: `heldout/prereg_pocsag.md` (commit dded6472).

Coordinator correction: docs/su.md in the read list was renamed docs/pblock.md before the freeze
(12-08, daf85266); docs/pblock.md is the file meant. This session read only its first lines and
did not use the Protocol Block.

| Item | Value |
|---|---|
| Started (UTC) | 2026-12-13 15:19:06 |
| First passing test (UTC) | 2026-12-13 15:32 (test_pocsag_tx_numeric, run started 15:29) |
| Ended (UTC) | 2026-12-13 17:31:42 |
| Time taken | 2 h 13 min (time box 8 h) |
| Firmware words | 695 (374 in segment 0, 321 in segment 1 from `.org 512`); prediction 450 (300 to 700) |
| Setting bytes | 4 (CONFIG: bit period P 3 bytes, preamble words N 1 byte), no other settings |
| External judge | none |
| Tests | test_pocsag_tx 5/5, test_pocsag_rx 6/6 (final runs from `test/`, `make -B COCOTB_TEST_MODULES=...`, commit 2c5e9901, every test with `@no_late_at_end`); own boundary module test_pocsag_bound 3/3 |
| Firmware controls | 3/3 fail where planned: `pocsag_ctrl_parity.pe` (odd parity) fails test_pocsag_tx_numeric ("1.4: codeword 10 fails the BCH(31,21) or the even parity"); `pocsag_ctrl_noframe.pe` (frame not compared) fails test_pocsag_rx_frame_rule (reports the frame-4 call); `pocsag_ctrl_noe6.pe` (no stop at two bad codewords) fails test_pocsag_rx_errors (E5 with 20 characters instead of E6 with 5) |
| What the chip could not do | nothing the tests ask. Limits of this firmware: odd P and P/2 above 65,535 ticks are refused with E1 (the contract asks E1 only for P = 0 or N = 0; `twait` gives clock-exact edges only on the 2-clock tick); no error correction in the decoder (allowed); at most 2 calls of 40 characters per transmission (contract) |
| Outcome | pass |
| `git diff --shortstat rtl-freeze-v1..HEAD -- src macro info.yaml` | empty at dded6472, 2c5e9901 and this commit |

## Boundary tests (test/test_pocsag_bound.py)

- tx_max: identity 2^21 - 1, function 0 with 40 codes 15 sent and judged; two calls of 40
  alphanumeric characters (codes 127 and 88..127) in frames 7 and 6: 4 batches, all 64
  codewords of the page-1 table, judged by the model. Right next to the limits refused with E1:
  41 characters, character 128, numeric code 16.
- rx_rate_2: sender period 2 % longer and shorter: two calls (numeric 10, alphanumeric 4) right.
- rx_rate_3: 3 % longer and shorter: also right (beyond the prediction of +-2 %).
- Preamble lower limit of 1.1 (576 bits) is test_pocsag_tx_preamble_576 (N = 18), passed.

## Black-box experiment (recorded)

First RX run: no report at all. Observation firmware (`runs/rx/dbg_fw.pe`, not committed: the
shift register and a sample counter stored in data memory every bit, read with DATA_R):
during the preamble about 1.5 samples per bit, on a still line about 6.4 per bit.
Conclusion: a `waitp.to` that ends on the timer does not reload the period the way `twait`
does; every later `waitp.to` gives up at once. Fix: on a timeout the decoder restarts the timer
itself with `tsetr` (P/2 - 2 ticks). After it every RX test passed. Not read from src/.

## Model against the source

No difference found between the test model and Annex 1 as quoted in the model; nothing in
heldout/failures_pocsag.md.

## Predictions against results

| Part | Prediction | Result |
|---|---|---|
| TX all pass | 80 % | 5/5 at the first run |
| RX all pass | 65 %, rate partly | first test failed at the first run (run stopped; timer reload), 6/6 after one fix |
| Rate tolerance | at least +-2 % | +-3 % passed |
| Words | 450 (300 to 700) | 695 |
