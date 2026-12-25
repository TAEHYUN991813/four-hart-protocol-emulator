# Result: round 4, cbm_iec (Commodore serial bus device)

**Result: pass.** All 14 frozen tests pass with one firmware file.

| | |
|---|---|
| Start | 2026-12-23T00:58:13Z |
| First simulation of the firmware | 2026-12-23T01:04:04Z |
| First time all frozen tests had passed with the same firmware | 2026-12-23T03:07:42Z (2 h 09 min after the start) |
| Firmware | `firmware/cbm_iec.pe`, MD5 `ab363c07629c369405adcfa622e4cc2a`, commit `0db3f032` |
| Size | 205 words of 1,024, one hart (hart 0 of core 0), five bytes of data memory; no Protocol Block, no tick generator |
| Frozen tests | commit `e05d42f2c68ecf3a49cd889ecaeb5459f42d8fd2`, unchanged |

All runs, the edge tests and the controls included, ended at 2026-12-23T04:20:34Z.

One frozen test failed on its first run (`talk_range`), by an error of the firmware; see F1 in
[failures_r4_cbm_iec.md](failures_r4_cbm_iec.md).

## Frozen tests (RTL, Icarus 11)

| Test | Result | First run |
|---|---|---|
| `test_cbm_iec_model`, `test_cbm_iec_model_controls` (no chip) | pass | pass |
| `test_cbm_iec_attention` | pass | pass |
| `test_cbm_iec_listen`, `_listen_range`, `_listen_holdoff` | pass | pass |
| `test_cbm_iec_talk` | pass | pass |
| `test_cbm_iec_talk_range` | pass | **fail** (F1) |
| `test_cbm_iec_frame_error` | pass | pass, first run after the F1 fix |
| `test_cbm_iec_not_addressed`, `_two_listeners`, `_listen_to_device` | pass | pass |
| `test_cbm_iec_atn_interrupts`, `_session` | pass | pass, first run after the F1 fix |

The runs of the final file: `talk_range`, `frame_error`, `atn_interrupts`, `session` from 01:43:46Z; the two model
tests, `attention`, `listen`, `talk` from 02:18:10Z; the other five from 02:39:03Z, ended 03:07:42Z.

## Times of the chip at the pins, over the frozen and the edge tests (us)

| Symbol | Limit (Guide p. 365) | Firmware sets | Measured |
|---|---|---|---|
| TAT | 1000 max. | at once | 0.13 to 4.43 when DATA was high |
| TF | 0 to 1000 | at once | 0.49 to 0.51 |
| TYE | 200 min. | 250 | 251.0 (from the chip's own release; longer with a second listener) |
| TEI | 80 min. (note 5) | 100 | 100.2 |
| TDC | 0 min. | at once | 0.47 |
| TDA | 80 min. | 100 | 101.5 |
| TNE | 200 max. | 40 | 40.2 |
| TRY | 60 max. | 30 | 30.3 |
| TS | 20 min., 60 by the mark of note 4 | 70 | 71.6 |
| TV | 60 min. (note 4) | 65 | 65.4 |
| TBB | 100 min. | 110 | 111.7 to 116.0 |
| frame error | after 1000 | 1024 | 1024.8 |
| TFR | 60 min. | 70 | not shorter than 60 (the model records only a violation) |

TH is 0.5 us, and 251 us for the first command byte of an attention: the chip takes a rise of CLK for ready to send
only after CLK has stayed high for 250 us, because a talker that ATN cut may let go of CLK before the controller
takes it. TH has no maximum.

## Edge tests (`extra/test_cbm_iec_edge.py`)

Judged by the frozen models. All cases but `host_asleep` also pass with the model device in the chip's place
(`test_cbm_iec_edge_model`).

| Test | What | Result |
|---|---|---|
| `listen_limits` | talker at TNE 0 and 200, TS and TV 20 and 400, TBB 100 and 2000, TRY 0 and 60, TR 20 and 1000 | pass |
| `talk_limits` | listener at TH 0 and 3000, TF 0 and 1000, TYE 200 and 1500, TEI 60 and 1500, TTK 20 and 100; TS at least 60 | pass |
| `frame_error_time` | the listener has its whole 1000 us, after a last bit 0 and a last bit 1 | pass, 1024.8 us |
| `talk_cut` | ATN at ready to send, after 0 to 7 bits, before data accepted, in the EOI response, between bytes: the cut byte comes first after the next TALK, none lost or doubled | pass |
| `listen_cut` | ATN in the same phases of a byte to the chip | pass |
| `host_asleep` | the host does not read while five attentions come; a report that waits over a change of ATN | pass |
| `byte_values` | one 1 and one 0 in every place, both ways | pass |
| `addresses` | addresses 4, 15 and 16 against their neighbours | pass |
| `talker_cut_by_atn` | another talker lets go of CLK 5 and 50 us after ATN, the controller takes it 20 and 200 us after ATN | pass (second version, F2) |
| `two_listeners_eoi` | the other listener answers EOI on its own at 200 and 300 us | pass |
| `one_attention` | two LISTEN under one ATN; TALK for another device ends the chip's turn; UNLISTEN, UNTALK, TALK under one ATN | pass |

## Planted-bug controls (`extra/make_bugs_cbm_iec.py`)

The tests were named before the first control ran (preregistration and its addendum).

| Copy | Change | Test named | Result |
|---|---|---|---|
| `tv` | TV 50 us | `test_cbm_iec_talk` | fails: `TV = 50.04 us, G p. 365 allows 60` |
| `tye` | EOI timeout 190 us | `test_cbm_iec_listen_range` | fails: `DATA pulled low 190.8 us after ready for data` |
| `rfd` | does not wait for the line DATA to be high | `test_cbm_iec_listen_to_device` | fails: `not accepted by the second listener` |
| `hold` | report before data accepted | `test_cbm_iec_listen_holdoff` | fails: `no data accepted within 1000 us` (second version, F3) |
| `drop` | a byte that ATN cut is forgotten | `test_cbm_iec_edge_talk_cut` | fails at the first cut |
| `gap` | no wait for a stable CLK after ATN | `test_cbm_iec_edge_talker_cut_by_atn` | passed the first version of the test (F2), fails the second: `the listener does not hold DATA low` |

## Choices where the interface or the source is open

- A byte that was not accepted (cut by ATN, or a frame error) stays in the chip and is sent first after the next TALK. A
  controller that reads one byte per TALK cuts the next byte every time.
- After a byte with EOI the listener releases DATA after 70 us ("system line release", Figure 6-4) and takes the next
  byte only after an attention, as the reference device does.
- The chip does not answer ATN before the host has given the address.

## Not done, not shown

- TPR (byte-acknowledge, 60 us for an external talker by note 4): in the table, but in no diagram; not measured.
- The external decoder named in the frozen test's docstring was not run; it is not in the work folder.
- RTL simulation only, with ideal edges: no gate level, no board, no real cable. The firmware allows 4 us for DATA to
  rise before it looks for data accepted.
- Edge tests for the addresses other than 4, 8, 15, 16 and 30 were not run.
- SRQ and RESET of the bus are not used.

## Files read outside the plan of the preregistration

None of the project beyond the list there. Outside the folder I looked only at `/proc` and `ps` (machine load, and which
simulator processes were mine, by their working folder). The log of the failed `talk_range` run shows two file names
and one line of `late_check.py` in its traceback. The logs of all runs are in the folder's `out/` (not committed).
