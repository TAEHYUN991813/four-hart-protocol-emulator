# Result, blind round 4, pick mbus: pass

| | |
|---|---|
| Result | **pass**: all 12 tests of `frozen/test_mbus.py` pass (10 on the chip, 2 of the model alone) |
| Start | 2026-12-23 00:52:25 UTC |
| First test passed | `test_mbus_snd_nke`, 01:03:31 UTC |
| All tests passed for the first time | 04:40:14 UTC, 3 h 47 min 49 s after the start |
| Firmware | `firmware/mbus.pe`, 138 words, 1 hart (hart 0 of core 0), written by 00:56 UTC and not changed after that (MD5 `3ca30ead95bd74fff07abd9a248c6ee2`) |
| Units used | the hart timer with its prescaler; no Protocol Block, tick generator, FIFO or CRC |
| Test commit | `e942ea3d7ef93a5f88e3437c577f036fd57e4a9c` |

Most of the time to the full pass was simulation: 1.2 s of chip time at up to 25 s of computing per ms, two runs at a time (four from 06:48 UTC on, as the coordinator of the round allowed then). The first version of the firmware passed every test it was given. `failures_r4_mbus.md` holds the two planted bugs whose forecast was wrong.

## Frozen tests

Each test ran in a run of its own (`./run sim test_mbus <name>`). The end time is that of the run.

| Test | Result | Chip time | End (UTC) |
|---|---|---|---|
| `test_mbus_snd_nke` | PASS | 25.1 ms | 01:03 |
| `test_mbus_faults` | PASS | 100.9 ms | 01:40 |
| `test_mbus_rsp_variable` | PASS | 66.6 ms | 02:04 |
| `test_mbus_addresses` | PASS | 89.3 ms | 02:32 |
| `test_mbus_foreign_telegram` | PASS | 38.7 ms | 02:46 |
| `test_mbus_repeat_after_time_limit` | PASS | 101.3 ms | 03:20 |
| `test_mbus_fcb` | PASS | 79.3 ms | 03:53 |
| `test_mbus_2400` | PASS | 75.5 ms | 04:23 |
| `test_mbus_300` | PASS | 599.0 ms | 04:35 |
| `test_mbus_rsp_fixed` | PASS | 52.7 ms | 04:40 |
| `test_mbus_model` (no chip) | PASS | | 04:35 |
| `test_mbus_model_bugs` (no chip) | PASS | | 04:35 |

Measured by the master model in these runs: the answer starts 12.50 to 12.52 bit times after the telegram (source: 11 to 330 + 50 ms, p.25), and every edge is within 0.0007 bit of its grid (the test allows 1/16). The late flag stayed 0.

## Boundary tests (`extra/test_mbus_edge.py`)

| Test | Edge of what the source allows | Result | Chip time |
|---|---|---|---|
| `test_mbus_edge_longest_answer` | RSP_UD with 252 user data bytes, L = 255 (p.22, Fig. 13): 261 characters without a pause | PASS | 312.6 ms |
| `test_mbus_edge_longest_foreign` | long frame to slave 9 with L = 255 whose user data repeat a SND_NKE to this slave, and at once after it a real one: one answer | PASS | 312.6 ms |
| `test_mbus_edge_gaps` | a telegram straight after the stop bit of an answer, after a telegram to slave 9, to 255 and after a long frame to slave 9; a telegram cut off after 1, 2, 3 and 4 characters, the next one 12 bit times later | PASS | 128.1 ms |
| `test_mbus_edge_every_fault` | start, parity and stop bit and two data bits, each wrong in each of the five characters of a SND_NKE (p.26): 25 telegrams, 14 bit times apart, no answer | PASS | 193.2 ms |
| `test_mbus_edge_long_faults` | long frames built to end in the characters of a SND_NKE to this slave: one whole to slave 9 and five to this slave with a fault (L fields, second start character, check sum, stop character); a frame with L = 2 and a SND_NKE straight after it: no answer | PASS | 134.9 ms |
| `test_mbus_edge_addresses` | slave 0, the unconfigured one (p.24): silent on 1, 251, 252, 255; answers 0 and 254 with A = 0 | PASS | 63.0 ms |
| `test_mbus_edge_start_inside` | the hart starts inside a telegram to slave 9, right before a SND_NKE in its user data; the next telegram comes 11 bit times after it | PASS | 33.0 ms |
| `test_mbus_edge_break` | break of 50 ms (p.56) that begins in the answer; the SND_NKE after it is answered | PASS | 74.3 ms |
| `test_mbus_edge_baud_error` | master's bits 4 % short and 4 % long (own figure) | PASS | 59.8 ms |
| `test_mbus_edge_4800` | rate of Fig. 24 | PASS | 19.8 ms |
| `test_mbus_edge_1200` | rate of Fig. 24 | PASS | 77.0 ms |
| `test_mbus_edge_600` | rate of Fig. 24 | PASS | 153.2 ms |
| `test_mbus_edge_choices` | own choices, below: REQ_UD2 with FCV = 0; a character more than the telegram has | PASS | 80.1 ms |

The same cases, but for the three that have no model side (`longest_answer`, `start_inside`, `choices`), also pass against the slave model of `frozen/mbus_model.py` (`MBUS_SIDE=model`), so they ask nothing that the model of the source does not do.

## Planted bugs (`extra/mbus_controls.py`)

One place of a copy of the firmware is changed. The first seven were named in the preregistration with the test that must fail.

| Bug | Test named for it before the run | Outcome |
|---|---|---|
| `parity`: parity bit not checked | `test_mbus_faults` | FAIL as named: "parity bit of the A field inverted: the slave sends where no answer is due" |
| `early`: answer 3 bit times earlier | `test_mbus_snd_nke` | FAIL as named: "the answer starts 9.516 bit times after the telegram, under 11" |
| `addr255`: 255 answered in place of 254 | `test_mbus_addresses` | FAIL as named: "SND_NKE to 255: the slave sends where no answer is due" |
| `nopause`: no time limit inside a telegram | `test_mbus_repeat_after_time_limit` | FAIL as named: "the same telegram repeated: no answer within 330 bit times + 50 ms" |
| `lfield`: L one too small | `test_mbus_rsp_fixed` | FAIL as named: "68 12 12 68 ... is no valid telegram" |
| `stopbit`: stop bit not checked | `test_mbus_faults` | **PASS, not caught** (`failures_r4_mbus.md`) |
| `nofollow`: long frame not followed by its L field | `test_mbus_foreign_telegram` | **PASS, not caught** (`failures_r4_mbus.md`) |
| `stopbit2`: as `stopbit` | `test_mbus_edge_every_fault` | FAIL as named: "character 0: stop bit a space: the slave sends where no answer is due" |
| `nofollow2`: as `nofollow` | `test_mbus_edge_long_faults` | FAIL as named: "long frame to 9 that ends in 10 40 05 45 16: the slave sends where no answer is due" |
| `resync`: 1 bit time of mark in place of 10 after a fault | `test_mbus_edge_long_faults` | FAIL as named: "long frame, first L field one more: the slave sends where no answer is due" |

Five of the seven preregistered bugs fail the frozen test named for them. The last three rows were added on the same day, each with its test written down before its run: `nofollow2` and `resync` at 01:04 UTC, `stopbit2` at 07:31 UTC after the result of `stopbit`.

## Choices where the source is open

- REQ_UD2 with FCV = 0 (4Bh, 6Bh) gets the RSP_UD: p.23, 27 and 29 describe it, Table 1 does not list it.
- A character straight after a telegram to this slave cancels the answer. p.26 gives the number of characters as a check for long and control frames only; the slave model of the tests answers there.
- A pause of more than 10.5 bit times inside a telegram ends it; a shorter one is accepted, though p.21 forbids the master any pause.
- After a fault, and after the start of the hart, 10 bit times of mark must pass before a telegram is accepted. The longest mark inside a telegram is 9 (FEh: 7 data bits, parity, stop).

## Not done

- The functions p.26 makes optional: SND_UD and REQ_UD1 to this slave (no answer), secondary addressing (address 253, chapter 7), change of the bit rate by telegram (6.4.1; the rate is an assembly constant, `MB_PRE`), more than one RSP_UD telegram, collision detection (6.7.2, "strongly recommended for pure software UART").
- 19200 and 38400 Baud, which Fig. 24 lists as suggestions.
- More than 96 user data bytes need `MB_DATA` = 0x20 and the first 128 bytes written with `FRAME_W`, as `test_mbus_edge_longest_answer` does: `DATA_W` does not reach 0x20 to 0x9F.
- The accuracy of the master's bits that a slave must bear is not in the source (p.21 points to WG4N86R2.DOC). The 4 % of `test_mbus_edge_baud_error` is my own figure.

## Deviations from the rules of the round

- One simulation too many: at 01:05:09 UTC a run of the boundary tests against the slave model (`MBUS_SIDE=model`, 9 s) was started while two chip simulations ran, so three ran at once.
- At 00:59 UTC an `ls` of `out/` with a pattern also listed the first 20 entries of the `test/` folder of the running simulation's work copy, `out/.w.*`, which `./run` makes from its run tree: names of make files only, no file was opened.
- One tool output (`read/architecture.md`, too long to show) was stored by the environment outside the work folder. It was not opened there; the file was read again in parts from `read/`.
