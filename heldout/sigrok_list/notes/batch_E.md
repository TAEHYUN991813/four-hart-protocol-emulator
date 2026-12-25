<!-- Notes on the problems seen and on the shared tools while doing batch E (checking conditions 1~5 of the existing rows and judging iec) (sub3 subagent, 2026-12-26) -->
# Batch E notes

- Results: `EXISTING_rows.md` (29 existing rows + 2 tool rows), `notes/iec.md` (iec: run_row PASS, judge_row AGREES, the copy with the bug FAIL).
- run_row.sh, judge_row.py: no problem to fix was found. iec ran as it was on the first run.
- Difference between the definition of (R) in plan section 4 and the records: the plan wrote (R) as "a row where the board capture in the v4 replay read the same values with the same decoder", but there are rows that are not in v4 stage B (129 run) and rows that got only an own judgement (`sigrok=none`) on the board. dali, i2s, ir_nec, ir_rc5, ir_rc6, morse, pwm, qi, rc_encode, rgb_led_ws281x, spdif and wiegand have not a single sigrok judgement line on the v4 board (the replays of rest1·rest2 are all own judgements). The (R) of these rows is only the decoding of the simulation VCD (GATE/allproto_board_20261216/expect).
- pwm: `decoded` of `expect/101_servo.json` is an empty list. sigrok `pwm` gave nothing on the simulation VCD, so (2) is written as none. This differs from the prediction "works" of row 18 in plan section 4.
- ook: by the records the chip does not drive the wire (plan.tsv line 26, edge_rx.pe only receives). The answer to "condition 1 needs checking", which row 16 of plan section 4 left, is "none".
- The places where (4) was looked for are `test/controls*.sh` (firmware lines only), `test/fw_controls/`, `firmware/*_bug*.pe`, `evidence/controls_e80d7aa8_20261225/controls.tsv`, `docs/flexibility.md` and `heldout/`. RTL controls were not counted.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
