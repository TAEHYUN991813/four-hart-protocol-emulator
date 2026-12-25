# RX FIFO depth x receive credit window, SpaceWire on the Protocol Block (simulation, 2026-11-30)

Measurements behind the depth 8 of the RX FIFO (B6) and the receive credit window 16 of `firmware/spw_pb.pe` (B7), decided by the user on 2026-11-30. Rules and predictions were written before each run, with the time, in `work_notes_20261130.md` (a copy of the work notes); the logs are in `logs.tar.xz`.

Build: a scratch copy of `src/` whose `pe_su.v` had the RX depth as a parameter (`mkp_depth_param.py` makes it from the `pe_su.v` of `10d3c3a9`; depth 2 gives the flip-flop count of the original), not committed. Firmware: `spw_pb.pe` of `10d3c3a9` (B5), the window W set by the FCT plan bound (`cmpi r0, 49` -> `W - 7`). Stimulus: a node that keeps the credit rules sends, at 10 Mbit/s, a one-byte packet ended by EOP and an empty packet ended by EEP again and again (D C C; `dbg_dcc_flow_test.py`, 30 rounds, 300 where noted); a shadow of the RX FIFO built from the RTL's own push, merge and pop events was compared every clock (no mismatch in any run). Echo time: 400 data characters (`dbg_data_rate_test.py`). Rule: a combination counts as lossless only with a margin (depth - largest occupancy) of 2 or more; the margins are those of this stimulus.

| Window | Depth | Overflow | Largest occupancy (margin) | Node waiting for credit | First 8 rounds | 400 data characters echoed |
|---|---|---|---|---|---|---|
| 56 | 2 | round 4 | 2 (0) | 0 | lost | 1505 us |
| 56 | 4 | round 7 | 4 (0) | 0 | lost | 1505 us |
| 56 | 8 | round 15 | 8 (0) | 0 | kept | |
| 56 | 12 | none (30 and 300 rounds) | 12 (0) | 140 / 2795 us | kept | 1505 us |
| 16 | 4 | none (30 and 300 rounds) | 4 (0) | 259 / 2840 us | kept | 1550 us |
| 16 | 6 | none | 4 (2) | 259 us | kept | 1550 us |
| 16 | 8 | none | 4 (4) | 259 us | kept | 1550 us |
| 8 | 2 | round 3 | 2 (0) | 5 us | lost | 1695 us |
| 8 | 4 | none | 3 (1) | 312 us | kept | 1695 us |

Flip-flops by synthesis (`yosys synth -flatten`, `pe_su` alone; not the area after placement): depth 2: 944 (the original: 944), 4: 975, 6: 1,005, 8: 1,034, 12: 1,092.

The window 12 runs in the logs (`dcc_d4_w12`, `rate_d4_w12`) were cancelled from the plan (a window is a multiple of 8 N-Chars, one FCT) and are kept as records only.
