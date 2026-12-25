2026. 12. 14. (월) 01:23:00 KST

# Preregistration: blind-3 task 8, rcmm (Philips RC-MM sender and receiver)

Written before the first simulation and not changed after results are seen.

- Started (UTC): 2026-12-13T16:20:19Z (session start, `date -u` at the first command)
- Branch `blind3/fw-rcmm`, base `c65265b3`. Firmware `firmware/rcmm.pe`, hart 0 only
  (`test_rcmm.py` loads with `harts = 1`, so one hart must do both directions).

## Documents read before this file

docs/sources.tsv (rcmm row), docs/isa3.md, docs/architecture.md (Structure to Predictive
launcher), docs/pblock.md (section list and the pulse sub-module G8 only; the prereg list
named docs/su.md, renamed to docs/pblock.md before the freeze), tools/peasm.py header,
test/Makefile, test/test.py Bench, test/fw_host.py `load`, test/late_check.py header,
test/rcmm_model.py, test/test_rcmm.py, heldout/judge_rules_blind3.md, test/README.md.

Leak check (code-level): `grep -i "rc-mm|rcmm|36 kHz|carrier|infrared|\bIR\b"` over the
allowed chip documents: none. No line of the allowed documents describes RC-MM or an IR
carrier; the only RC-MM text is the model and test written by the other session.

## Plan A (chosen): plain firmware, no Protocol Block

- Sender: `tset 694` (694 ticks = 27.76 us, 36.02 kHz, -0.06 % from 27.78 us) and one
  `twait` per carrier period; in a mark period `high P0`, a `djnz` delay, `low P0`
  (about 174 ticks high, 25 % duty); a space period is a bare `twait`. Runs: header 15 + 10,
  per symbol 6 + 10/16/22/28 (two bits MSB first from the value left aligned in r1:r2:r3),
  closing mark 6. A0h after the closing mark, then about 125 empty periods (3.47 ms) of
  signal free time before the idle loop runs again.
- Receiver: idle loop polls the host FIFO (`rxb.nb`) and P1 (`shin`). Marks and spaces are
  measured with a counting loop of 100 ticks (4 us per count, 8 bits). Windows (slightly
  wider than the model's, so the boundary cases have margin): header mark 310..520 us,
  data mark 92..264 us, spaces centre +- 60 us, end of message 1000 us of high line. A
  bad sequence is drained (wait for 1 ms quiet) and not reported.
- Setting registers used: none (0 setting bytes).

## Plan B (if A fails on timing)

The carrier from the pulse sub-module `pe_pulse` (G8: PER = 1389 clocks, WID about
347 clocks) through the Protocol Block lanes, gated by the firmware per run; or the
fractional tick generator (`tfn/tfk/tfm`) for an exact 27.78 us period. Expected not to be
needed: +- 1 % carrier tolerance is wide against 694 vs 694.44 ticks.

## Predictions

| Part | Will pass | Partly | Will not | Probability |
|---|---|---|---|---|
| Sender (`test_rcmm_tx`, `test_rcmm_tx_args`) | carrier, duty, burst sizes, distances, A0 order, free time, E1 | first try may miss the duty or free time by a constant | | 85 % pass both after at most 2 fixes |
| Receiver (`test_rcmm_rx`, `test_rcmm_rx_boundary`) | the four clean messages, the three negatives | the boundary at header -85 us (331.7 us) and spaces -50/+50 us | | 75 % pass both after at most 3 fixes |
| `test_rcmm_model` | model only | | | 99 % |

Overall: pass (all 5 tests) 75 %, partial 22 %, fail 3 %.

## Tolerances expected

- Carrier period: 27.76 us every period (exact tick grid), error -0.06 %, far inside +- 1 %.
- Duty: 174/694 = 25.1 % (model window 18..35 %).
- Burst distances: integer numbers of 694-tick periods, error <= 0.06 % x 34 periods =
  0.02 period (window +- 0.5 period).
- Receiver: measurement quantum 4 us plus about 1 count of loop phase per edge.

## Size expected

Firmware about 120 words (60 to 180), 0 setting bytes. The free-time wait blocks the
receiver for 3.5 ms after each sent message; a host request arriving during a received
message waits until its end (both outside the tests).
