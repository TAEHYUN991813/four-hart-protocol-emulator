# Registration: the host reads at the other clock edge, and nobody tells the chip

Written on 2026-12-27 (KST), before any of these programs had run on a board with clock phase 1; only the three lines below were filled in after the development run. After the stamp neither this text nor a file of the table at the end is changed.

Filled in by the director before the stamp:

- Time of the registration (from `date`): 2026-12-27 16:29:38 KST
- Development run before it: `spi_phase_dev_c16c4d8b_20261227_1625`, five rows. By the rules below it would have been a PASS. In phase 1 `tuned` found -1 to 37 at 1.125 MHz and -1 to 4 at 4.5 MHz, and none of its 2,000 reads was wrong at either clock; `fixed` had 2,000 of 2,000 wrong at both. In `hidden`, five rounds with four different settings, none of 1,000 reads was wrong. The ranges of all seven searches together have no offset in common; it misses by one clock.
- What was changed because of it: nothing.

## The question

An SPI host reads each bit at one edge of its clock: at the rising edge (clock phase 0) or at the falling edge, half a bit later (clock phase 1). A hash picks the phase and the speed, and nobody tells the chip. Is the program that searches for the moment of reading first right every time? And what does the fixed setting do that was right for the first host at every speed?

The fixed setting comes from the registered run of 2026-12-26 (`selftune`, phase 0). There the searching program was right at six clocks from 1.125 to 5.5 MHz, but its records show that a constant, "change the reply 4 clocks before the clock falls", lies inside every range that it found.

## What runs

The submitted circuit (`src/` 8c316b21, bit c16c4d8b) in the FPGA at 50 MHz is the SPI device. The SPI unit of an STM32G474 (SPI1, 8 bit, bytes from DMA) is the host, over the wires of the run of 2026-12-26. Its clock phase is the bit CPHA of its register SPI1_CR1. Nothing else in the host program was changed. The chip gets the same commands in both phases.

| Name | Program | What it does |
|---|---|---|
| `tuned` | `spi_device_selftune.pe`, unchanged | sends a known word at 48 moments, gets back what the host read, and sets its reply to the middle of the range that was right |
| `fixed` | `spi_device_fixed.pe`, one instruction differs | makes the same search, but always replies 4 clocks (80 ns) before the clock falls |
| `forced12` | `spi_device_selftune_ctl12.pe` | control: `tuned` with 12 clocks (240 ns) added to the offset that it chose |

## Predictions

From the simulation of the submitted Verilog, with this plan and its seeds (the long runs had 3,000 pairs there, all right). The delays are those fitted on 2026-12-26: a falling reply edge reaches the host 32 ns after the chip's pin, a rising one after 92 ns, and the host reads 12 ns before its own clock edge.

| SPI clock, MHz | Phase | Right offsets, first to last | `tuned` sets | `tuned`: wrong reads of 2,000 | `fixed`: wrong reads of 2,000 |
|---|---|---|---|---|---|
| 1.125 | 0 | -23 to 16 | -4 | 0 | 0 |
| 1.125 | 1 | -1 to 38 | 18 | 0 | 2,000 |
| 2.25 | 0 | -12 to 5 | -4 | 0 | 0 |
| 2.25 | 1 | -1 to 16 | 7 | 0 | 2,000 |
| 3.0 | 0 | -10 to 2 | -4 | 0 | 0 |
| 3.0 | 1 | -1 to 11 | 5 | 0 | 2,000 |
| 4.5 | 0 | -7 to -1 | -4 | 0 | 0 |
| 4.5 | 1 | -1 to 5 | 2 | 0 | 2,000 |
| 5.0 | 0 | -7 to -2 | -5 | 0 | 0 |
| 5.0 | 1 | -2 to 4 | 1 | 0 | 2,000 |
| 5.5 | 0 | -6 to -2 | -4 | 0 | 0 |
| 5.5 | 1 | -1 to 2 | 0 | 0 | 2,000 |

Unit of the offsets: chip clocks of 20 ns, counted from the falling clock edge; negative is before it. The search moves in steps of a clock, and on 2026-12-26 some ends on the board lay one or two clocks from the simulated ones.

- `hidden`: 0 of 12,000 reads wrong.
- `forced12_p1_2250`: 2,000 of 2,000 wrong. `flip21_p1_2250`: the turned bit shows in round 21.
- **One offset for all twelve ranges: none, but it misses by only one clock (20 ns).** The latest range begins at -1 and the earliest ends at -2. This depends on the wires: with two other sets of delays (rising edge 103 or 95 ns, read 24 ns before the edge) the simulation gives none, missing by one clock, and one (-2). The other predictions stay the same with these delays (runs of 200 pairs), except that ends and settings move by up to two clocks.
- In phase 1 the host changes MOSI at the rising edge, shortly before the chip reads it. In the simulation this works when MOSI changes up to 40 ns after the clock edge, and fails at 45 ns.

## The run

`PHASE_GO=1 bash run_phase.sh`, once: the 27 rows of `plan_phase.tsv` in their order, about 11 minutes.

- `tuned` and `fixed`, both phases, at 1.125, 2.25, 3.0, 4.5, 5.0 and 5.5 MHz: a search, then 2,000 pairs of a random write and a read, printed one by one. `tuned` at 1.125, 3.0 and 4.5 MHz: 200,000 more, of which counts and check sums are printed.
- `hidden`: one load of the chip, 60 rounds. SHA-256 of "spi phase hidden <round>" picks one of the 12 settings; then a search and 200 printed pairs.
- Two controls in phase 1 at 2.25 MHz: `flip21` (the host sends one wrong bit back in round 21 of the search) and `forced12`.

The seeds come from hashes, too.

## What decides

The verdict is PASS only if all of this holds. One miss is a FAIL of the whole run and is told as one.

1. `tuned`: no wrong read in any row and in any round of `hidden`.
2. `fixed`: no wrong read in phase 0 at any clock, and at least 1,000 of 2,000 wrong in phase 1 at every clock.
3. Every search of `tuned`: the host sent back what it had read, the chip's record is what came back, the ends and the offset follow from the record, the bit length is right within 0.15 clocks, and in the single rows the record is the same after the pairs.
4. The host's clock and phase, read back from its registers, are those of the plan, and the settings and seeds of `hidden` are those of the hash.
5. Controls: `forced12` has at least 1,000 of 2,000 reads wrong. In `flip21` the chip's record differs from what the host read in exactly round 21.
6. The clock runs without a pause between the bytes of a transfer: five bytes take 32 bits longer than one byte, within a quarter of a bit or 16 clocks of the host, whichever is more.
7. The second count (`recount_phase.pl`, another language, no shared code) has no trouble and gives the same counts and ends as the judge (`judge_phase.py`), and the circuit reports `RTL_REV` 0x10.

## Only told

- For each clock the two ranges that the chip found, and how far they lie from the predicted ones.
- Whether one single offset lies inside all twelve ranges: how many do, or by how many clocks it misses.

## How the result is told

If the verdict is PASS: the setting that was right for the first host at every speed is wrong for the second, and the program that searches first is right for both, without being told which one it has. The count of offsets inside all twelve ranges is told beside it, with its size in clocks. We do not say that no constant would do.

## Stop rules

- The runner stops before it reaches any device if the board has an owner, a file differs from this registration, or the bit is not c16c4d8b; and before it writes anything if the flash of the G474 is not the original.
- It stops if the pins of the G474 are not all analog after its program is written, if J87-8 is driven while no program runs, or if the board is not ready twice.
- However it ends, it stops the chip, gives the board back, writes the original flash of the G474 back and checks it.
- If a tool fails (cable, debugger, network), the whole run is started again once, and both attempts are kept and told. A wrong count is not a tool failure.

## What this run does not show

- Both hosts are the same microcontroller with another setting, and its clock is low when idle: two of the four SPI modes. One set of wires, one room temperature, an even clock.
- A command of the host starts each search, and during the search the host has to send back what it read. The chip does not notice by itself that the host has changed.

## Files

`PRINT_HASHES=1 bash run_phase.sh` prints this table; the runner compares it.

```
e049ebdd8e752cf3cf6d9691e0e41327f2a92763fa1c83bcaa66888769609c06  plan_phase.tsv
a37290bc009d4380209358f0cc01aff0345286518586e03666c88f8a866987d9  run_phase.sh
31474c7ce45ff09cde88d780aa2d736a01828df6e904024b70bb2d047e31c089  tune_board.py
3fb842ae1ecebc8dad253b1cfaa33718911e1e34485ed283824e0253d91d88c9  tune_pc.py
e66c9d7171cbef757aa46d9fd50dc681ba825f7275f963d79b7b69adb726b782  judge_phase.py
d49f81c8a4f0566c79e3370076be63cacdbf5fd20b3c823ead888d03b4a68cb0  recount_phase.pl
7c2535c7a64e6050b77b9fc50faccac6aab2d3f7ca9d7b8ec51c828d85d5efb2  images_phase.json
90b5d852e674123a320f3b23b4a038a20a8db001ae6b6cf31c6072873cc060d0  make_images_phase.py
ecce63c48e5cfddb2d7d4452fbe20ceef232f61e4abd2b500a149d5c683e6ee4  make_plan_phase.py
d3459ac544b426d8b2047c28226286b1deb7dc17d5f8922989d33df4455bbdd6  g474_phase.bin
1a0def8f5e5b4dd16bc6bab4863e7cd796d592ffa68b0679211d04c3951acec3  main_phase.c
351da7bb1eaaefa71548e391d5605609f17d991d6ba9f56c510baacc0df82391  startup.c
f397fd179a9a52ff81e7069ae5f2e30ca6a5db6917e343091fc2fd470a75b797  g474.ld
1a57cff461b9cd6c690ca17104d2165bae836db269af4921b586d399b1d86045  build_phase.sh
7c059b90a1c7c28eb09305c2da0a6c6c47e1954cfbc0f26ab5ea545c7adbcb40  spi_device_fixed.pe
c72cd3f86d85d79b95b1c98c1c0c73e318f1479469b1856bc6339f29888d5fad  spi_device_selftune.pe
a5def53cce4aca6fa540b5bbbbc8519796f89b430dceb92b6d2dcef90729fab6  spi_device_selftune_ctl12.pe
ca414f103995e900de9ce7b3243ac2030bf55613b96a703fd64cefbb929ccee0  make_fixed.py
5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9  zcu104_demo_e3_strip.bit
```
