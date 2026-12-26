# The search for the read moment, beside three other protocols (simulation)

**One hart found the host's read moment while the other three harts ran UART, I2C and DShot600, and neither side moved the other by a single clock: in all 137 settings the search gave the same answer and the same reply edges as when it ran alone, and every UART, I2C and DShot edge came at the same clock as in the run without the search.**

| Rule (fixed in [PLAN.md](PLAN.md) before the runs) | Settings that passed |
|---|---|
| 1. Search result (48-round bitmap, lower end, upper end) is the same as with hart 0 alone | 137 of 137 |
| 2. Every edge of P1 (the chip's reply) is at the same time and level as with hart 0 alone | 137 of 137 |
| 3. Every edge of P4, P5, P6, P7 is at the same time and level as in the run without the search | 137 of 137 |
| 4. The UART receiver, the I2C target and the DShot receiver got all their data | 137 of 137 |
| 5. Late flags as `test/test_four_protocols.py` requires (none on core 0; core 1 only the I2C controller's wait for host bytes) | 137 of 137 |
| 6. Controls: the comparison must fail when something is changed on purpose | 24 of 24 failed, as they must |

![One hart searches, three harts keep working](fig/search_beside_three_en.png)

The figure shows the real pin record of one reply of the search (setting T 192, S 96, round 40), taken from the simulation.

## Why this matters

The search firmware itself does not need the edge launcher ([earlier simulation](../sim_without_launcher_20261225/README.md)). What this test shows is different: the search uses one hart, and its reply edges do not move by a clock while three other harts run three other protocols on the other pins of the same chip. And those three protocols do not move by a clock while the search runs.

## What was run

- Circuit: `src/` of commit de2a623b (tree 8c316b21), compiled with Verilator.
- Hart 0: `fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe` on P0 to P3, the firmware of the board tests (274 words, unchanged).
- Hart 1: the UART transmitter of `test/test_four_protocols.py` on P4. Hart 2: its I2C controller on P5 (clock) and P6 (data). Hart 3: its DShot600 transmitter on P7. The program images are made by the functions of that test file, unchanged.
- The SPI host on P0 to P3 is the host of the earlier simulation (`nl_main.cpp`): bit length T and read moment S in ticks of 1/144 MHz, 0 to 40 ns added at random to each gap.
- A second host on the chip's host port follows a fixed time table, the same in every run: every 100 us one I2C write (address 0x50, two data bytes), one burst of four UART bytes, and one read of the I2C reply byte. In each run of 13 ms this is 127 I2C writes and 508 UART bytes. DShot sends 101 frames.
- Three runs: **alone** (hart 0 only), **others** (harts 1 to 3 only, no search; the same for all settings, so it ran once) and **together** (all four harts). Every run is a new simulation from reset, with the same load commands; pin times are counted from the end of the run command.
- Settings: the 37 settings of the earlier simulation, and 100 new random settings in the range of the board tests (seed 20261226). Bit lengths from 44 to 89 clocks.
- Each together run records about 1,100 to 1,300 edges on P1 and 15,690 edges on P4 to P7. The comparison is exact (time in ps and level of every edge), not a checksum.

## Controls

| Control | What was changed | Expected | Result |
|---|---|---|---|
| C1 | one `nop` in the search firmware before it drives the first reply bit | rule 2 fails | failed in 8 of 8; reply edges 2 clocks later (search ends unchanged) |
| C2 | one `nop` in front of the DShot program, as in `test_four_protocols.py` | rule 3 fails | failed in 8 of 8; DShot edges 2 clocks later, P4 to P6 unchanged |
| C3 | the host reads 2 clocks later | rule 1 fails | failed in 8 of 8; the ends moved by 2 or 3 clocks |

So the comparison does see a change of one instruction or two clocks.

## Extra record, not part of the plan: no I2C target

On the board bit c16c4d8b, P4 to P7 do not leave the FPGA; there is no I2C target, so the I2C controller gets no acknowledge from the address (reply 0xEE). For comparison with the board, the same runs were made without the I2C target (`raw/nack.txt`): the others run and 4 together runs (S8 settings 0 to 3). All 127 replies were 0xEE, the late flags were core 0 0x00 and core 1 0x08, UART and DShot were right, the P4 to P7 edges of each together run equal those of the others run, and the search result and P1 edges equal those of hart 0 alone. The no-target P4 to P7 edges are in `raw/edges.tar.xz` (`nack_*`). This record was not judged by the plan's rules.

## Changes made before the judged runs

The plan says two UART bursts every 100 us. While the bench was being made to work, before any judged run, this was found to be more than the UART can send: one bit is 100 clocks (50 timer ticks of 2 clocks), so four bytes take 80 us. The bench sends one burst every 100 us, and the decoder uses 100 clocks per bit as `test_four_protocols.py` does. The rules were not changed. A fault of the bench itself (the time table also ran during loading) was fixed at the same time.

## What this does not show

- It is a simulation with the functional RTL, not gate level and not the board.
- The record starts at the end of the run command. The harts start a few clocks earlier, so the very first pin setting of a program can fall before the record (seen in C2: the DShot line's first low).
- The chip's host port carried only the time table, not the commands of a real host program.
- The 37 alone results equal those of the earlier simulation in 27 settings and differ by one clock at one or both ends in 10 ([table](tables/alone_vs_earlier_sim.txt)); the earlier one ran all settings in one simulation, so the random gaps differ.

## Files

- [PLAN.md](PLAN.md), its time and sha256 in [PLAN_frozen.txt](PLAN_frozen.txt); settings in `sets/`.
- Tables: [tables/summary.txt](tables/summary.txt), [tables/per_setting.tsv](tables/per_setting.tsv) (one row per setting: both ends, bitmaps, edge counts, each rule, first difference).
- Raw: `raw/*.txt` (one line per run), `raw/edges.tar.xz` (every pin edge of every run: pin, ps after the run command, level; `raw/unpack_edges.sh` unpacks it for `bench/judge.py`), `raw/run_start.txt` (sha256 of the bench, the simulator and the program words, and one later edit of `judge.py`), `raw/images/` (the program words of the three images).
- Bench: `bench/sb_main.cpp`, `bench/nl_top.v`, `bench/make_images.py`, `bench/build.sh`, `bench/run.py`, `bench/judge.py`. Figure: `fig/gen_fig.py`, `fig/search_beside_three_en.*`, `fig/search_beside_three_ko.*`. The Korean PNG was exported from a byte-identical `.drawio` file in a trial run, because the second export of the final run did not finish; the English PNG of the final run is byte-identical to its trial export.

## Run again

```
bench/run_again.sh <this repository> <empty work folder> [core] [commit]
```

It takes any commit whose `src/` is tree 8c316b21, builds the simulator with the Verilator of the PATH, runs everything and compares the table: about 40 minutes on one core. This script was rewritten after the runs, because the recorded commit de2a623b belongs to the development repository; `bench/build.sh` and the other files of the bench are as they ran. Tried with it: the run without the search and the eight settings of the controls, and all nine edge records came out the same.

It builds the simulator from the repository (`src`, `test`, `firmware`, `tools` are only read), makes the program words, runs all 312 simulations one after another on one core, judges them and draws the figure. On one core this takes about 40 minutes.
