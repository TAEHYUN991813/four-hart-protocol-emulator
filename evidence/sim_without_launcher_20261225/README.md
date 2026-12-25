# Finding the window without the launcher (simulation)

The chip finds when its host reads by moving its own reply edge. The firmware that does this on the board, [`spi_device_pel_auto2.pe`](../../fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe), places that edge with the predictive edge launcher. Whether the launcher is needed for it had not been measured. This folder has the answer from simulation.

**The launcher is not needed for this search**, neither at the speeds of the board tests (one bit of 44 to 89 clocks of 20 ns, 0.56 to 1.1 MHz) nor at the shortest bit we reached (14.2 clocks, 3.5 MHz). At the speeds of the board tests a version of the same firmware without any launcher instruction found the same two ends with the same error. What the launcher saves is program: about two thirds of the words there, where the version without it also needs a second hart, and more than half in the fastest programs. An earlier version of this page said that the launcher does better at short bits; that was wrong ([correction](#correction-short-bits)).

## What was compared

| | With the launcher | Without it |
|---|---|---|
| Firmware | `spi_device_pel_auto2.pe`, the one of the board tests | [`fw/spi_device_edge_auto2.pe`](fw/spi_device_edge_auto2.pe) |
| How the reply edge is placed | the launcher predicts the next fall of the host's clock | the program measures how long a bit lasts, then counts clocks from the fall one bit earlier; for late replies, from the fall of the bit itself |
| Harts | 1 | 2. One hart acts every second clock, so two run the same program one clock apart |
| Program | 274 words | 751 words |
| Launcher instructions | 3 | 0 ([counted in the assembled words](tables/launcher_instructions.txt)) |

The pins, the commands, the 48 rounds of the search and the bytes of the result are the same, so the same host and the same judge read both. The circuit is the submitted one, `src/` tree `8c316b21`.

## Results at the speeds of the board tests

An error is the chip's answer minus the true end, in clocks of 20 ns. The answer is a whole number of clocks, so a perfect device would also be up to one clock off.

| | With the launcher | Without it, 2 harts | Without it, 1 hart |
|---|---|---|---|
| 37 settings: the chip's record of right and wrong reads equals the host's | 37 | 37 | 37 |
| Early end, mean error (range) in the 24 settings inside the board's range | +0.93 (+0.14 to +1.58) | +0.93 (+0.14 to +1.74) | +1.76 (+0.97 to +2.74) |
| Late end, the same | -0.85 (-1.39 to -0.11) | -0.43 (-0.89 to +0.17) | -0.35 (-0.89 to +0.22) |
| Random settings, judged as on the board: both ends within 2.5 clocks of the fitted line | 436 of 436 | 736 of 736 | 136 of 136 |
| Error of the host's read moment in those, mean and largest | 5.3 and 20.1 ns | 5.2 and 21.5 ns | 5.5 and 37.5 ns |
| 8 settings, 32 searches each: how far the answer moves | 1 clock | 1 clock | 2 clocks |
| Earliest reply at a bit of 66.7 clocks | 53 clocks before the fall | 59 | 58 |

In the rows of random settings the program measured the bit length itself. In the other rows the host told it; measuring it instead changes the means by 0.05 clock at most. Tables: [accuracy](tables/accuracy_37.txt), [random settings](tables/hidden_settings.txt), [repeats](tables/repeats.txt), [earliest reply](tables/early.txt).

Where an edge lands, minus where it was asked for, in clocks ([table](tables/placement.txt)):

| Place asked for | With the launcher | Without it, 2 harts | Without it, 1 hart |
|---|---|---|---|
| 3 or more clocks before the fall | -0.67 to +0.88 | -0.89 to +0.85 | -1.89 to +0.85 |
| from 2 before to 9 after | -0.66 to +0.78 | -3.32 to +1.81 | -3.32 to +1.81 |
| 10 or more after | -0.66 to +0.76 | -1.00 to 0.00 | -2.00 to 0.00 |

Near the fall the program is less exact, because it has to count all seven bits of a byte from one edge there. In the board's range no end of the window lies in that zone.

## Shorter bits

The shortest bit at which both ends were found within 3 clocks, with the read in the middle of the bit and three different phases between the host's clock and the chip's ([tables](tables/shortest_bit.txt), [unrolled](tables/shortest_bit_unrolled.txt)):

| Firmware | With the launcher | Without it |
|---|---|---|
| As for the board | 35.8 clocks (1.40 MHz) | 27.4 clocks (1.82 MHz) with 2 harts, 26.0 with one |
| Launcher version with its subroutine calls written out ([`fw/spi_device_pel_opt.pe`](fw/spi_device_pel_opt.pe)) | 22.9 clocks (2.18 MHz) | |
| All loops written out, one hart each ([`fw/spi_device_pel_fast.pe`](fw/spi_device_pel_fast.pe), [`fw/spi_device_edge_fast.pe`](fw/spi_device_edge_fast.pe)) | 14.2 clocks (3.51 MHz) | 25.0 clocks (2.00 MHz); 15.3 when 3.5 clocks are allowed |
| A better program without it, on one hart or on two ([`fw/spi_device_edge_fast6.pe`](fw/spi_device_edge_fast6.pe), [correction](#correction-short-bits)) | | 14.2 clocks (3.51 MHz) |

So the board firmware is slower than the program without the launcher. That limit comes from its subroutine calls, not from the launcher. With all loops written out and the read moved from 42 % to 80 % of the bit, 48 settings between 16 and 28 clocks per bit gave a largest error of 1.9 clocks with the launcher and 4.5 without it ([table](tables/read_moment_grid_unrolled.txt)). The better program has 2.2 on two harts and 2.3 on one ([table](tables/read_moment_grid_two_harts.txt)).

## Correction: short bits

An earlier version of this page said that the launcher does better when bits get short, because our best program without it stopped at 25.0 clocks per bit and the launcher version at 14.2. That was a limit of the program, not of working without the launcher.

- **What held the old program back.** [`spi_device_edge_fast.pe`](fw/spi_device_edge_fast.pe) measured the bit once, to a sixteenth of a clock, cut each place down to a whole clock and counted all seven bits of a byte from one edge. Its errors first passed the allowed 3 clocks at 24.7 clocks per bit.
- **What the new one does.** [`spi_device_edge_fast6.pe`](fw/spi_device_edge_fast6.pe) measures the bit in every write, rounds instead of cutting and, except near the fall at the shortest bits, counts each bit from an edge close to it. It finds both ends down to the same 14.2 clocks, on two harts and also on one; at 13.9 clocks all three fail ([table](tables/shortest_bit_two_harts.txt)).
- **What is left of the difference.** From 14.2 to 27.8 clocks per bit the largest error is 1.9 clocks with the launcher and 2.4 without it, on two harts or one. The launcher version has 409 words, the new program 964.
- **A host that changes its bit length** between two transfers: all eight reads after the change were right in 49 of 53 cases without the launcher and in 20 of 53 with it; in most of the others only the first read was wrong ([table](tables/clock_change.txt)).

The new program was improved three times after we had seen such results, the launcher version only once (again 20 of 53). So the last point and the last column of the next table compare our programs rather than the two ways of placing an edge. Phases and random numbers that were not used before gave the same picture: 14.2 clocks for all three, and 48 of 48 against 13 of 48 with four of the uneven clocks. None of this has run on the board.

## Hosts with an uneven clock

In the runs above the host's clock is even. Here its bits vary at random, and the host still reads a fixed time after its own clock edge ([table](tables/uneven_clock.txt), `bench/uneven_clock.patch`; one tick is 6.9 ns). The numbers count the searches with both ends within 2 clocks of the answer for an even clock.

| Host's clock | With the launcher | Without it | Without it, better program |
|---|---|---|---|
| every bit up to 2 ticks longer or shorter | 12 of 12 | 12 of 12 | 12 of 12 |
| up to 4 ticks | 6 of 12, an end up to 3.3 clocks too close | 12 of 12 | 12 of 12 |
| up to 8 ticks | 0 of 12, up to 7 clocks | 7 of 12 | 12 of 12 |
| every edge up to 8 ticks off an even grid | 1 of 12, up to 4 clocks | 12 of 12 | 12 of 12 |
| one bit in eight 10 ticks longer | 2 of 8 | 7 of 8 | 8 of 8 |
| one bit in forty 50, 200 or 1,000 ticks longer | 3 of 24 | 4 of 24 | 14 of 24 |
| one bit in eight 50 or 200 ticks longer | 0 of 16 | 0 of 16 | 5 of 16 |

The first two columns are the board firmwares, the third is `spi_device_edge_fast6.pe` with the same clocks and the same random numbers ([table](tables/uneven_clock_two_harts.txt)).

An uneven clock speaks for the program, not for the launcher: the program counts from the very edge that the host's read follows, the launcher aims at a predicted one. A clock that stops for long inside a transfer, 1,000 ticks in one bit of forty or 200 in one of eight, defeats all three. The record of the 48 rounds then often has gaps, but not always, so a wrong answer cannot be told from the record alone.

## Controls

- Telling the program a bit length that is 2 clocks too long moved the early end by 2 clocks in 7 of 8 settings and by 1 in the other. A length 2 clocks too short made the early end wrong by 21 to 44 clocks ([too long](tables/ctl_told_2.txt), [right](tables/ctl_told_0.txt), [too short](tables/ctl_told_-2.txt)). So the bench does notice an edge in the wrong place.
- The simulator is the submitted Verilog compiled with Verilator, driven by a C++ copy of the host in the cocotb bench of the [known-answer test](../board_known_answer_c16c4d8b_20261225). With the same phases, the launcher firmware gave the answer of the cocotb bench in all 37 settings. Of ten further cases with the other firmwares, run on both benches, nine agree; one, at a bit of exactly 25 clocks, differs by one clock at each end.
- The results above add 0 to 40 ns at random to every pause of the host, so that its edges meet the harts at every phase. That alone moves one or both ends of the launcher's answer by one clock in 11 of the 37 settings.
- With the pauses of the real host program (2 ms after the first read, which restarts the search) both firmwares gave the same answers in all 32 cases tried (`raw/board_pause.txt`).

## What this does not show

- It is a simulation. The same comparison on the board is a separate run.
- It is our program for our chip. No RP2040 was tried.
- The host's clock had equal high and low times.
- Near the fall, at bits of 24 clocks and more, the better program takes the high half of the host's clock for half a bit. A host whose clock is high for much more or much less than half of the time was not tried.
- 736 settings without a miss leave room for misses up to 0.4 % (95 % limit).

## Files

`fw/`: the firmwares, their generators, and the board image `images_edge_auto2.json`. `bench/`: the simulator, the scripts of every run and the tools that make the tables; their paths are those of the author's machine. `raw.tar.xz`: the output of every run. For the correction: `bench_short_bits/`, `raw_short_bits.tar.xz` (with the two versions that came before the last one), [`run_again_short_bits.txt`](run_again_short_bits.txt) and [`where_each_number_is.txt`](where_each_number_is.txt), the file and line behind every number.
