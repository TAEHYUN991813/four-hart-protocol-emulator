# board_k3b_v2_504654b1_20261223

The v2 RTL (an FPGA emulation on the ZCU104, not a chip) in the place of an SPI device finds both ends of the sampling window of an STM32G474 host itself. Registered in `registration/PREREG_k3b_v2_sub2.md` before the first run, with a prediction taken from the wiring of 2026-11-23. The ends that the chip found are not the predicted ones; the judge's output is `attempt5_1222/run_main_judge.txt`. A second test, registered after that result had been seen (ADD5), had the host measure the same window with fixed offsets: three of its four ends are the ones the chip had found, the fourth is one clock away.

## Result

1 clock = 20 ns. An offset is the launch of MISO relative to the SCK fall; a range is the offsets where all 48 reads are right.

| SCK | Predicted (2026-11-23 wiring) | Found by the chip | Measured by the host, ADD5 | 
|---|---|---|---|
| 1.125 MHz (BR 6) | -22 to +21, offset -1 | -24 to +15, offset -5 | -24 to +15 |
| 562.5 kHz (BR 7) | -44 to +43, offset -1 | -46 to +38, offset -4 | -46 to +37 |

- Wiring check 48 of 48; 1000 more reads at the chosen offset at each rate, 0 different; the control (one write-back bit changed) marked failed by the chip.
- ADD5 verdict: `SWEEP_K3B BR6 MATCHES_R4 BR7 MATCHES_R4`. The two registered outcomes were MATCHES_R4 (each end within 1 clock of the chip's) and MATCHES_G6 (the window of 2026-11-23).

The run is the fifth start (12:22). The four before it (07:03, 07:39, 08:51 and 12:13) ended before the chip measured anything; their records are in `attempt1_0703` to `attempt4_1213`. Each addendum (ADD1 to ADD4) was stamped before the next start, and no criterion of the verdict was changed.

## What it shows and what it does not

- The chip's own search gives the window of the wiring it is in, within one clock of the host's own measurement, without a prediction of that wiring.
- Between the two dates MISO moved from J55-7 to J87-8, a line that also carries the 10BASE-T transmit parts (R2, C4, C5). Which bits go wrong next to the ends (`edge_kind.txt`, from the first round of each offset; read after the verdict, not registered) says what changed:

| | Rises read right | Falls read right |
|---|---|---|
| 2026-11-23, 1.125 MHz | -22 to +20 | -22 to +20 |
| this run, 1.125 MHz | -27 to +15 | -24 to +19 |
| this run, 562.5 kHz | -49 to +37 | -46 to +41 |

  In the old wiring rises and falls fail together, within one clock. Here a rise reaches the host 3 to 4 clocks (60 to 80 ns) after a fall, so the window is cut at the early end by the falls and at the late end by the rises. The rise time itself was not measured, no part was taken off, and the old wiring was not put back.
- The 2026-11-23 run ([board_k3b_pel_auto2_0eeefc8d_20261123](../board_k3b_pel_auto2_0eeefc8d_20261123)) agreed with its prediction; it is the v1 RTL in the other wiring.
- The same search with the v4 RTL: [board_k3b_v4_c16c4d8b_20261224](../board_k3b_v4_c16c4d8b_20261224).

## Files

- `registration/`: the registration, ADD1 to ADD5 and their OpenTimestamps proofs. The ST-LINK serial is removed from the first file, so its proof fits only the original (hash in `original_files.sha256`).
- `attempt1_0703/` to `attempt5_1222/`, `sweep_*/`: result lines, what the G474 printed, the board log. Paths of the work machine are shortened; `original_files.sha256` has the hash of every original.
- `edge_kind.txt`: the wrong bits next to the ends (`edge_kind.py` in `tools/`).
- `tools/`: the judges and the board script. The runners are not copied (they hold addresses of the work machines); their hashes are in the registration.
- `bitstream.sha256`, `built_from.txt`: bit `504654b1`.
