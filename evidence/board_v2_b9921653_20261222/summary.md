# The v2 design on the ZCU104 (bits b9921653, 278a2d1c, 80935b99), 2026-12-22

This is an FPGA emulation of the RTL in `src/` (`RTL_REV` `0x0E`, tree `a3aca5e2`), not a measurement of a chip. The ZCU104 of this project has damaged programmable logic in clock regions Y4 and Y5, so every bit here was rebuilt to place and route only in Y0 to Y3 and was checked before loading. The three bits are listed in `bitstream.sha256`: the demo bit `b9921653`, the replayer bit `278a2d1c`, and the replayer bit `80935b99`, which also has an ILA probe on `uio_out`.

Only the verdict lines, the registrations and the hashes are kept here. The captures, the per-row files and the logs stay on the work machine; every file of each original run is listed with its SHA-256 in `runs/<run>/original_files.sha256`, hashed before any change. `README.md` says which strings were replaced in the copied files.

| Item | Result | Run |
|---|---|---|
| Bit acceptance (AXI ID, `RTL_REV` 0x0E, register read-back, ILA probes) and the pin-contention check | `ACCEPT_PROBE PASS`, `CONTENTION_CHECK PASS` (0 violations) | `accept_b9921653_20261222_1547` |
| C2: the pin flag of a pin driven against its pull | `C2_PADS PASS` | `c2pads_b9921653_20261222_1550` |
| C1 (`pelsel.oe`), registered before the run | `C1_BOARD PASS 3/3` (oe, mode0, and the control without arming) | `c1oe_b9921653_20261222_1902` |
| An I2C application of C1 with C2, registered before the run | `I2C_BOARD PASS 3/3` (fall, c2, and the control rise with 96 illegal changes) | `i2cpel_b9921653_20261222_1906` |
| Replay of the 134 rows that passed on v1 | first judgement: 130 PASS and 4 SHORT; 2 of the 130 (`089_rc5_s1`, `025_eeprom256`) were run twice, because the ILA was not armed the first time | `replay_278a2d1c_20261222_1610`, `_1822`, `_1910`; `_1600` is the two-row check before the full run |
| The 4 SHORT rows (`093_rffe_s1`, `093_rffe_s2`, `095_sbw`, `086_psi5_s1`) run again with the `uio_out` replayer bit | SHORT again for all four at the first judgement | `replay_80935b99_20261222_2105` |
| Offline rejudgement of that capture | the judge script of that run did not have the line-level step (`line_level.py`, registered on 2026-12-17) that the v1 PASS of these rows went through; with that step added after the first result and its rule unchanged, all four PASS, and the registered controls behave as registered (a cut capture and an inverted chip output stay SHORT, another row's expectation fails). This is a rejudgement of one capture, not a new board run | `uio_rejudge9l/` |
| Negative control of the replay judges, registered before the run | board and simulation detection agree in 193 of 205 pairs (0.941); the registered bar was 0.95 | `negctl/` |

The probes are inside the FPGA: pin voltages and external I2C parts are not seen.
