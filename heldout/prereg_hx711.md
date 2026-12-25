2026. 12. 14. (월) 00:51:15 KST
# Pre-registration, blind round 3, pick 7: hx711 (firmware firmware/hx711.pe)

Started (UTC): 2026-12-13T15:50:03Z (first command of the session). Written before any simulation of this task.

Note: the pre-registered reading list names docs/su.md; before the freeze it was renamed docs/pblock.md (same document), which is what was read.

Read before this file: docs/sources.tsv (hx711 row), test/hx711_model.py, test/test_hx711.py,
docs/isa3.md, docs/architecture.md (Pins, Timing, Instructions, Flags, Encoding), the header of
tools/peasm.py, test/README.md, test/Makefile, the UART part of test/test_su_chip.py.

## Plan A (chosen)

Plain bit-bang on hart 0, no Protocol Block: PD_SCK (P0) driven with low/high, DOUT (P1) read with
shin MSB first. Half period from the hart timer: tset 10 (400 ns), PD_SCK high about 400 ns then
low about 400 ns; DOUT sampled just before the falling edge (about 300 ns after the model changes it,
T2 0.1 us + 2-flop synchronizer 40 ns). Ready wait: waitp DOUT,0, then a full 400 ns twait before
the first rising edge (T1 >= 0.1 us). G pulses = 24 sampled + (G-24) unsampled. SLEEP: high P0,
tset 2000 (80 us) twait, then A0. WAKE: low P0, A0. Command check with cmpi/jc/jnc.

## Plan B (if A fails)

Same bit-bang but timing by counted instruction loops (djnz) instead of tset/twait, or the
Protocol Block in clocked mode (pblock.md, clock on P0, RX lane P1, 24-bit words) if the bit-bang
cannot meet the T rules. Not expected to be needed.

## Per feature

| Feature | Expect | Probability |
|---|---|---|
| DOUT ready wait (waitp, T1) | works | 92 % |
| 24-bit read MSB first, A0 D2 D1 D0 | works | 88 % |
| 25/26/27 pulses selecting input and gain | works | 90 % |
| Power down (> 60 us high) and wake reset | works | 92 % |
| Error answers E1/E0 with no pulse | works | 95 % |
| All five tests pass in the first three runs | | 75 % |

Rows of the documents seen for this: none of the docs describes HX711 (no docs/hx711.md); the
model and test file are the only HX711 text read besides the data sheet clauses quoted in the model.

PD_SCK high time limit expected: data sheet T3 0.2 us to 50 us, power down after 60 us. Chip side:
40 ns tick, so high time can be set from about 80 ns up to 65535 ticks; the firmware uses about
440 ns high (inside T3 with margin both ways). Boundary tests planned: high time near 0.2 us
(tset 5 or 6, 200 to 240 ns) and near 50 us (tset ~1200, ~48 us), both inside the limit, plus
the outside cases expected to be caught by the model (high < 0.2 us, high > 50 us).

Setting registers used: none (no pbwrite; no Protocol Block, no tick generator, no delay line).
Only the hart timer period (tset).

Firmware words expected: 50 to 70.

Risk noted: a READ that arrives late in a 300 us conversion period whose data is already waiting
could put pulses across the period boundary; the tests read right after DOUT falls, so not
expected to show.
