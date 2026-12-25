<!-- Source, judgement, speed and failure record of sigrok row dcf77 (time code transmitter, chip = transmitter) -->
# dcf77 (plan section 5, row 47)

- Role of the chip: DCF77 time code transmitter (in the form of the output of a receiver module: high = while the carrier is reduced). Hart 0 sends and hart 1 makes the 59-bit frame each minute. Firmware `fw/dcf77.pe`, test `heldout/sigrok_list/test/test_dcf77.py`, planted bug `fw/dcf77_bug.pe`.
- Source: PTB's description of the DCF77 time code (bit layout of seconds 0 ~ 58, no pulse in second 59, 0.1 s = 0, 0.2 s = 1, bit 0 = 0, bit 20 = 1, minute, hour, day, weekday, month, year in BCD LSB first, even parity P1 21 ~ 28, P2 29 ~ 35, P3 36 ~ 58). The original document was not available in this session, and it was written with the layout as remembered. The decoder source was looked at only to match the form of the expected text.
- **Speed: time base shortened (×25000).** A real 1 minute is 60 s, which makes the simulation too long. The time unit of the firmware was set 25000 times faster (1 second = 40 us = 2000 clocks, 0.1 s = 4 us). expect.json holds `"samplerate_scale": 25000`, so judge_row.py stretches the time unit of the VCD 25000 times (so that the sample rate looks like 4 kHz) and passes it to sigrok. That is, the decoder is told a false time. To run in real time, assemble with `U = 31250, TPRE = 4` (20 ms unit, not simulated).
- What the test model looks at: with the lengths turned back into real time, second spacing 1000 ms ± 1 ms (2000 ms at the minute mark), pulses 100 / 200 ms ± 1 ms, bits 0·20, the three parities, the values of two frames (2026-12-26 Saturday 13:59 CET, next frame 14:00: minute 59 → 0 and hour 13 → 14 carry).
- What the decoder does not look at: second spacing (the decoder takes only 1600 ~ 2400 ms between rising edges as the minute mark, and accepts any value otherwise), pulse lengths are accepted widely as 40 ~ 160 / 161 ~ 260 ms, and with a wrong parity it only prints `INVALID!` and goes on. The starting pulse (second 58 of the previous minute) is not in the expected values, because the decoder does not yet know the bit number. That the date is not advanced at midnight (a limit of the firmware) was not tested.
- Words (peasm): 117 (planted bug 118).
- Planted bug: sends the hour parity P2 inverted. The test catches it at the parity check of the first frame.
- First failure and why: first run PASS (5.49 ms of simulation, wall clock 844 s). The first judgement was decoded 0 of 34 because of the timescale problem of the shared judge_row.py (form `2500000.0 ns`), and it is AGREES with the wrapper that only writes the timescale as an integer (notes/batch_C.md).

## Check results

| Check | Result |
|---|---|
| `run_row.sh dcf77` | PASS (TESTS=1 PASS=1, late flag 0) |
| `judge_row.py dcf77` (shared judge with the timescale fixed at 01:23, run again before 01:35, date 01:35) | AGREES (34 of 34, the flipped record differs) |
| Same judgement, shared judge before the fix | DIFFERS, decoded 0 of 34 (timescale problem) |
| Same judgement, wrapper that only writes the timescale as an integer | AGREES (34 of 34, both frames complete, the flipped record differs) |
| `FW=dcf77_bug.pe run_row.sh dcf77` | FAIL (rc 2, parity check of the first frame `AssertionError: parity`) |

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
