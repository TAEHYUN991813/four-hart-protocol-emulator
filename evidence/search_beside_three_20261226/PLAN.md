# Plan: the search for the read moment beside three other protocols

Written before any run of this test. The rules below are not changed after results are seen.
A result that breaks a rule is recorded as it is.

## Question

Hart 0 runs the search for the host's read moment (`spi_device_pel_auto2.pe`, pins P0 to P3).
At the same time harts 1, 2 and 3 run a UART transmitter (P4), an I2C controller (P5 SCL,
P6 SDA) and a DShot600 transmitter (P7), the programs of `test/test_four_protocols.py`.
Does either side change the other?

## What is simulated

- Circuit: `src/` of commit de2a623b (tree 8c316b21, the same tree as the earlier
  simulation in `evidence/sim_without_launcher_20261225`), compiled with Verilator.
- Bench: a copy of `evidence/sim_without_launcher_20261225/bench/nl_main.cpp` and `nl_top.v`
  (the SPI host of the earlier simulation: bit length T and read moment S in ticks of
  1/144 MHz, 48 rounds, the same transfers, gaps and random 0 to 40 ns added to each gap),
  extended with:
  - core 1 loaded and started, as in `test_four_protocols.py`;
  - a second host on the host port (ui pins) that follows a fixed time table from the run
    command: every 100 us one I2C write to core 1 (address 0x50, two data bytes that change
    with each write), two UART bursts of four bytes to core 0 (bytes that change with each
    burst), and one read of the I2C controller's reply byte. The table is the same in every
    run and does not depend on the chip;
  - an I2C target on P5/P6 (a C++ copy of `I2cTarget` of `test_four_protocols.py`);
  - a record of every change of the eight pins, with its time in ps after the run command.
- Each run is a new simulation: reset, load core 0 and core 1 (always both, the same
  commands), data memory, soft reset, run bits, then a window of 13 ms, then the STATUS and
  STATUS2 reads.
- Programs:
  - core 0: hart 0 = `fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe`; hart 1 = the UART
    transmitter of `test_four_protocols.py` (hart 0 of `firmware/uart.pe`, TX = 4), names
    prefixed as that test does.
  - core 1: the image of `test_four_protocols.py` `images()`: I2C controller (SCL 5, SDA 6)
    and DShot600 (DP 7, value from data memory 0x10/0x11).
  - `src`, `test`, `firmware`, `tools` are not changed. The bench is new and lives in this
    folder.

## Runs

| Name | Run bits core 0 / core 1 | SPI host on P0 to P3 | Host port time table |
|---|---|---|---|
| alone | 1 / 0 (hart 0 only) | yes | no |
| others | 2 / 3 (harts 1, 2, 3) | no (lines held idle) | yes |
| together | 3 / 3 (all four harts) | yes | yes |

`others` does not depend on the setting, so it runs once. `alone` and `together` run for
every setting.

## Settings (T, S in ticks of 1/144 MHz)

1. The 37 settings of the earlier simulation (`run_all_fast.sh` S37), random gap seed 1:
   `sets/s37.txt`.
2. 100 new random settings in the range of the board tests, made by
   `evidence/sim_without_launcher_20261225/bench/make_sets.py 100 20261226` (seed 20261226;
   the earlier simulation used 20261225): `sets/rand100.txt`. Random gap seed 1000 + index
   (index 0 to 99).
3. Controls use the 8 settings of `run_all_fast.sh` S8: `sets/s8.txt`, seed 1.

137 settings in all.

## Rules (each counted over the 137 settings)

1. The search result in `together` equals that in `alone`: the 48-round bitmap the chip
   reports and the two ends (lo, hi). (Also reported, not judged: the offset, and whether
   the chip's bitmap equals the host's record.)
2. Every edge of P1 (the reply) in `together` is at the same time (ps after the run command)
   and has the same level as in `alone`, and there are as many.
3. Every edge of P4, P5, P6, P7 in `together` is at the same time and level as in `others`,
   over the whole window.
4. The other sides receive the data in `together`: the UART bytes decoded on P4 at the bit
   centres equal all bytes sent; the I2C target records address byte 0xA0 and the two data
   bytes of every write, and every reply byte the host reads is 0xA0; every DShot frame on
   P7 has the expected value and checksum, high times of 32 or 62 clocks and bit starts 84
   clocks apart, and at least 2 frames.
5. The late flags in `together` follow `test_four_protocols.py`: with late = STATUS byte 3
   AND 0x88 for each core, core 0 late = 0, core 1 late AND 0x80 = 0 and core 1 late is 0 or
   0x08.
6. Controls (8 settings of S8 each). Each must make the comparison fail, otherwise the
   comparison is broken:
   - C1: one `nop` added to `spi_device_pel_auto2.pe` right after `fell:` (before
     `low MISO`), run `together`; rule 2 against the unchanged `alone` must fail.
   - C2: one `nop` in front of the DShot hart's program (as the control of
     `test_four_protocols.py`), run `together`; rule 3 against the unchanged `others` must
     fail.
   - C3: the host's read moment moved 2 clocks later (S + 5.76 ticks), run `together`;
     rule 1 against the unchanged `alone` must fail.
7. The search must end inside the window (13 ms) in every run, and the time table must be
   fully sent; otherwise the run is reported as not valid.

## Resources

One core (`taskset -c 4`, `nice -n 19`), memory under 1 GiB (`ulimit -v`), runs one after
another.
