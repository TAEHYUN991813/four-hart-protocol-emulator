# Result, fourth blind round, pick x10_tw523

**Result: pass**

- Start 2026-12-23 00:48:27 UTC. First time that all twelve frozen tests had passed: 2026-12-23 02:30:43 UTC.
- TEST_COMMIT `584e012e0cac0892d59c13572de9dcf795706843`; preregistration `077af289`.
- Firmware `firmware/x10_tw523.pe`: 155 words, one hart (hart 0), 11 bytes of data memory. No Protocol
  Block, tick generator, launcher or second hart.
- The first version of the firmware is the final one; no frozen test failed at any time, so there is no
  failures file. Simulator: Icarus 11, RTL, at most two runs at a time. Each test was a run of its own
  (`./run sim <module> <test>`); the module was not run as a whole.

## Frozen tests (`test_x10_tw523`)

| Test | Result | What it shows |
|---|---|---|
| `test_x10_model_references`, `_talk`, `_faults` | pass | the models, without the chip |
| `test_x10_tx_pair_dim` | pass | requests start at half cycles 0 and 50: 44 of the pair, 6 of silence; reports in 44 and 94 |
| `test_x10_tx_zc_limits` | pass | detect 0 us late rising, 100 us late falling |
| `test_x10_echo_differs` | pass | N/12 reported while B/3 is sent |
| `test_x10_rx_code` | pass | A/1 reported in half cycle 23, the first after the block |
| `test_x10_rx_falling_start` | pass | J/Status Request, start at a falling transition |
| `test_x10_rx_earliest` | pass | low 200 to 1000 us after the detect |
| `test_x10_rx_latest` | pass | low 100 to 900 us after the detect |
| `test_x10_realtime_tx` | pass | true times, TICKS_10US 250 |
| `test_x10_realtime_rx` | pass | true times, one whole block |

## Boundary tests (`extra/test_x10_tw523_edge.py`, 1/25 of the true times)

| Test | End of the range | Result |
|---|---|---|
| `test_x10_edge_tx_rising_late` | detect 100 us late rising, 0 falling [TN p.9]; start at a falling transition; all bits 1 | pass |
| `test_x10_edge_rx_mixed` | shortest receive pulse [TN p.7 Figure 9] with the detect late at one transition only; all bits 0 | pass |
| `test_x10_edge_rx_long_low` | receive pulse 8 ms long (the source gives no maximum) | pass |
| `test_x10_edge_rx_closest` | two pairs on the line 3 cycles apart [TN p.5 NOTE 1] | pass |
| `test_x10_edge_request_phase` | a request arriving at 26 times around a zero crossing: the first envelope is at most 14.2 us late (scaled time, limit 50) | pass |
| `test_x10_edge_silent_host` | three requests while the host reads nothing; the third report falls due before the last block | pass (both versions of the test, see below) |
| `test_x10_edge_dim_run` | a pair, then five blocks of Bright; the gap is exactly 3 cycles | pass |

## Planted-bug controls (`extra/make_controls_x10_tw523.py`)

The tests were named before the runs, in the preregistration and its addendum.

| Copy | One change | Test that has to fail | Result |
|---|---|---|---|
| `bug_gap` | `SILENT` 6 instead of 7 | `test_x10_tx_pair_dim` | fails: "A/Dim starts at half cycle 49, 5 half cycles after A/2; at least 6 of silence are needed" |
| `bug_sample` | `U_SAMPLE` 95 instead of 55 (950 us) | `test_x10_rx_latest` | fails: reported [], given (12, 2) |
| `bug_early` | `U_SAMPLE` 15 (150 us) | `test_x10_rx_earliest` | fails: reported [], given (10, 9) |
| `bug_echo` | the receiver is skipped while a block is being sent | `test_x10_echo_differs` | fails: reported [], given (1, 13) |
| `bug_block` | `txb` instead of `txb.nb` for the report | `test_x10_edge_silent_host` | fails: "D/Dim: half cycle 144 (block 3 of 3, position 0) is 0, not 1" |

A prediction that was wrong: the second addendum of the preregistration expected `bug_block` to pass the first
version of `test_x10_edge_silent_host` (three pairs). It failed there too, but at the end and for its timing:
only two of the three reports had come out in the two half cycles after the host began to read. The
envelopes were not touched, so the test was changed as announced (the third request is three blocks of Dim)
and both runs were repeated.

The logs of all runs are in `out/` of the working folder (not committed). One run was stopped by hand: a
second run of `bug_gap`, started by a queue after the first had already finished.

## How it works

- P0 is awaited with `waitm.to` against a register whose bit 0 toggles once per half cycle, so both
  transitions run through the same code. The transition restarts the hart timer with a period of 10 us
  (`tset TICKS_10US`), and `twait` counts 55, 100, 278, 378, 556 and 656 periods. By instruction count the
  first envelope rises about 5 ticks after the transition and is 1 ms plus 2 ticks wide [calculated].
- P2 is sampled 550 us after the detect. The detect is 0 to 100 us late, so the sample is 550 to 650 us
  after the zero crossing, inside the 500 to 700 us of [TN p.3] for every allowed detect.
- After the third envelope the hart does the receiver and the next transmit bit, about 60 instructions;
  the shortest half cycle leaves 1,670 ticks for them at 1/25 scale.
- The time-out of the wait is one step for the host every 10 us: a byte in or a byte out, never blocking.

## Not done

- Not asked by the test and not built: waiting for a free line, random delays and priorities, the bytes
  after Extended Code and Extended Data, mains other than 60 Hz.
- A request of 0 blocks is taken and sends nothing; one of 1 block sends a single block. Neither is
  tested. House and key are not checked: the upper bits of the bytes are not sent.
- A fourth report while the host has read nothing is lost: three are kept, two in the output FIFO and one in
  the firmware (the preregistration said the third; that was a miscount). Not tested.
- A request that arrives shortly before a zero crossing starts at the next one: less than about 40 us before
  it at the true times [calculated: three bytes and the start, one step per 10 us]. In the scaled test 80 us
  before was enough and 76 us was not [measured], the instructions weighing 25 times more there.
- The boundary tests ran at 1/25 only; the true times are covered by the two frozen tests.
- Gate level and hardware: not run.
