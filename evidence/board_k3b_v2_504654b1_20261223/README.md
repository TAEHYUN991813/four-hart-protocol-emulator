# board_k3b_v2_504654b1_20261223

The v2 RTL (an FPGA emulation on the ZCU104, not a chip) in the place of an SPI device finds both ends of the sampling window of an STM32G474 host itself. Registered in `registration/PREREG_k3b_v2_sub2.md` before the first run, with a prediction taken from the wiring of 2026-11-23. **The registered verdict is `AUTO2_JUDGE DIFFERS`**, and it stands: the ends the chip found are not the predicted ones. A second test, registered after that verdict (ADD5), had the host measure the same window with fixed offsets: three of its four ends are the ones the chip had found, the fourth is one clock away.

## Result

1 clock = 20 ns. An offset is the launch of MISO relative to the SCK fall; a range is the offsets where all 48 reads are right.

| SCK | Predicted (2026-11-23 wiring) | Found by the chip, attempt 5 | Measured by the host, ADD5 | 
|---|---|---|---|
| 1.125 MHz (BR 6) | -22 to +21, offset -1 | -24 to +15, offset -5 | -24 to +15 |
| 562.5 kHz (BR 7) | -44 to +43, offset -1 | -46 to +38, offset -4 | -46 to +37 |

- Attempt 5: wiring check 48 of 48; 1000 more reads at the chosen offset at each rate, 0 different; the control (one write-back bit changed) marked failed by the chip.
- ADD5 verdict: `SWEEP_K3B BR6 MATCHES_R4 BR7 MATCHES_R4`. The two registered outcomes were MATCHES_R4 (each end within 1 clock of attempt 5) and MATCHES_G6 (the window of 2026-11-23).

## Attempts

| Attempt | Stopped at | Chip measured |
|---|---|---|
| 1, 07:03 | backup of the G474 flash: `Error: Read 8-bit max size is 32Kbytes.` (the programmer's own limit) | no |
| 2, 07:39 | a register condition of the runner on the G474's PA6 that the firmware does not meet while idle | no |
| 3, 08:51 | wiring check: 48 rounds printed, the judge expected 32 (all 48 were right) | no |
| 4, 12:13 | wiring check 0 of 48: a ready flag left by attempt 3 let the host start before the chip was loaded | no |
| 5, 12:22 | complete | yes, `AUTO2_JUDGE DIFFERS` |
| ADD5, 12:32 | complete | host sweep, 28 offsets at BR 6 and 25 at BR 7 |

Each stop is described in the next addendum (ADD1 to ADD4), stamped before the next attempt. No criterion of the verdict was changed.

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

## Files

- `registration/`: the registration, ADD1 to ADD5 and their OpenTimestamps proofs. The ST-LINK serial is removed from the first file, so its proof fits only the original (hash in `original_files.sha256`).
- `attempt1_0703/` to `attempt5_1222/`, `sweep_*/`: result lines, what the G474 printed, the board log. Paths of the work machine are shortened; `original_files.sha256` has the hash of every original.
- `edge_kind.txt`: the wrong bits next to the ends (`edge_kind.py` in `tools/`).
- `tools/`: the judges and the board script. The runners are not copied (they hold addresses of the work machines); their hashes are in the registration.
- `bitstream.sha256`, `built_from.txt`: bit `504654b1`.
