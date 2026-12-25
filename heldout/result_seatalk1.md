# Result, blind round 3, pick 3: SeaTalk 1 (`firmware/seatalk1.pe`)

Pre-registration: `heldout/prereg_seatalk1.md` (commit 90618c21, before the first simulation).
Failure table: `heldout/failures_seatalk1.md`. Evidence: `evidence/blind3_seatalk1_judge_20261214/`.
Reading-list correction from the director (received during the work): `docs/su.md` was renamed
to `docs/pblock.md` (commit daf85266, before the freeze); `docs/pblock.md` was read in its place,
as the pre-registration already noted. Nothing in `src/` was read.

| Column | Value |
|---|---|
| Started (UTC) | 2026-12-13T15:23:57Z |
| First passing test (UTC) | 2026-12-13T15:32:19Z (`test_seatalk1_tx_errors`, which also sends the lamp datagram) |
| Ended (UTC) | 2026-12-13T17:55Z (this commit) |
| Time taken | 2 h 31 min of the 8-hour box |
| Firmware words | 137 (hart 0 only; `tools/peasm.py`; `tools/petime.py`: PASS, no `twait` can be late) |
| Setting bytes | 0 (no Protocol Block, no `pbwrite`, no `LINE_W`, no `DATA_W`) |
| External judge | sigrok-cli 0.7.2, libsigrokdecode decoders at commit 71f4514 (2024-10-01), `uart` with `rx=p0:baudrate=4800:data_bits=9:parity=none`, on P0 of the passing full `test_seatalk1_tx` run up to the end of `test_seatalk1_tx_datagrams` (57,532,980 ns): 20 nine-bit values `130 000 008 100 002 000 043 001 101 005 004 0BA 020 028 001 000 186 011 028 0D7` (bit 8 = command bit) equal the expected lamp, depth, equipment ID and keystroke datagrams, no warning annotation: MATCH. Runner `test/seatalk1_sigrok_judge.py` (P0 taken from `tb.fst` with `fst2vcd`, written as a one-signal VCD at 100 ns; command lines and outputs in `clean/sigrok.txt`). The receive direction has no chip output on the line; its bytes are judged by the tests. |
| Negative control of the judge | 1 clean: MATCH (above). 2 changed signal: data bit 0 of character 5 inverted in the same VCD: character 5 decodes `001` instead of `000`, DIFFER (`flip/`). 3 planted-bug firmware `seatalk1_cmdbit_all.pe` (its `test_seatalk1_tx_datagrams` dump): `130 100 108` against `130 000 008`, DIFFER (`bugfw_cmdbit_all/`). All three as required: judge accepted. |
| Tests / firmware controls | Firmware 802b7001 (unchanged to the end). `test_seatalk1_tx` 4/4 pass (datagrams; wait_idle: idle 11.01 and 16.02 bit times for W = 0 and 5; collision: A0 01, A0 01, A0 00; errors), `test_seatalk1_rx` 3/3 pass (datagrams incl. the 18-character one; cancel; rate 1.02 and 0.98). Planted-bug controls (`test/fw_controls/seatalk1_*.pe`, `seatalk1_make.sh`, `seatalk1_run.sh`), each failed its test: `no_readback` -> `tx_collision` (A0 00), `idle10` -> `tx_wait_idle` (A0 01), `cmdbit_all` -> `tx_datagrams`, `msb_first` -> `rx_datagrams`, `no_cancel` -> `rx_cancel` (reported the cut depth datagram). 5/5 caught. |
| What the chip could not do | Nothing found that the tests ask for. Noted: a `waitp.to` after a timeout needs a new `tset` (failure row 1, black-box). Boundaries not tested: W above 5 (the idle loop takes W = 0 to 255; tested at W = 0 and 5 only), receive with noise or glitches shorter than half a bit (a start bit not low at its middle is ignored, untested), and listen and send at once (one hart does one command at a time; the contract has no such case). |
| Outcome | pass |

## Notes

- Failure row 2: the test's "9.5-bit gap" follows a stop bit, so the line is at +12V for
  10.5 bit times, an idle bus by Part 1's level definition. The firmware waits 11 + W high bit
  times (10 after a stop bit), which the source allows (longer waits for low priority) and the
  contract allows ("at least 10 + W"). The model was not changed; recorded for the reviewer.
- Each full module ran once, in a private copy of `test/`, at most two simulations of this
  session at a time (director limit from 2026-12-13T15:3xZ).

## After the post-round model correction (13ea3a2e)

The cross-review found the wait_idle test one bit stricter than the source (failure row 2
above). Commit 13ea3a2e changes only `test/test_seatalk1_tx.py`: the other device's gap is
now 8.5 bit times after its stop bit, a line high for 9.5 bit times, just under the 10-bit
idle of Part 1. The table above keeps the round's test hashes (b79f0eba); these runs are
after the round, with the same firmware (`firmware/seatalk1.pe` of 802b7001), on the author's main PC,
Icarus 11, cocotb 2.0.1, one module per run.

| Run | Before (round) | After 13ea3a2e |
|---|---|---|
| `test_seatalk1_tx` | 4/4; wait_idle idle 11.01 (W = 0), 16.02 (W = 5) | 4/4; wait_idle idle 11.01 (W = 0), 16.02 (W = 5); 1853 s |
| `test_seatalk1_rx` | 3/3 | 3/3 (test file unchanged); 1653 s |
| control `seatalk1_idle10.pe` on `test_seatalk1_tx_wait_idle` | caught: `AssertionError: (0, [160, 1])` | **not caught**: pass, idle 10.01 (W = 0), 15.02 (W = 5); 404 s |
| control `seatalk1_idle9.pe` (added after the round) on `test_seatalk1_tx_wait_idle` | (did not exist) | caught: `AssertionError: (0, [160, 1])`; 202 s |

The round was judged with the tests of before this correction and the five controls above.
The idle10 control waits 10 bit times counted from the start of the stop bit, which Part 1
allows; it was a bug only for the stricter test, so after the correction it is no longer a
planted-bug control. The idle9 control was added after the round (`test/fw_controls/seatalk1_make.sh`,
`ldi r3, 11` to `9`, the only change from `firmware/seatalk1.pe`): it starts inside the
9.5-bit idle and the corrected wait_idle catches it, so the corrected boundary does reject a
firmware that starts too early. Controls after the correction: no_readback, idle9,
cmdbit_all, no_cancel, msb_first. Outcome unchanged: pass.
