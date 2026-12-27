# Registration: what a host that pauses between bytes gets from the searching card, before and after the correction

Written on 2026-12-27 at 02:39 (KST), before any row of the plan had run on a board. Registered at 2026-12-27 09:52:57 (KST), after the development run below and before the run that counts. After the stamp neither this text nor a file of the table at its end is changed.

- Plan that is registered: `plan_compare.tsv`.
- Development run before it (`plan_compare_dev.tsv`, 6 rows), what was seen, all of it: three attempts, all kept. The first (folder sdcard_dev_c16c4d8b_20261227_0922) stopped in its second row: the debug probe read the same word, 80004d7a, from every register of the host without DMA, whose bus sleeps while its core waits. The second (sdcard_dev_c16c4d8b_20261227_0934) ran all six rows, but its captures looked at two other wires, so no pause was measured. The third (sdcard_dev_c16c4d8b_20261227_0945) is complete, and the rules above call it a PASS. The timer feeds the SPI unit: every mount worked, the clock of timer 6 is on (0x1000c410 at 0x40021058), two readings of the timer differ (0x5cb, 0xda0), and the request number is 8. The pause was 99.9 ns in `paced_2656_t529_reg_1` (set 100.0), 141.1 ns in `paced_2656_t536_reg_1` (set 141.2), 100.3 ns in `paced_2656_t529_reg_fast` (set 100.0), and none in `paced_2656_t512_reg_1`; it stood at 66 or 67 places of a capture, and all of them but the first came 8 bits behind the one before. So the SPI unit starts again soon enough with its bus at 85 MHz, and by the table above the plan is `plan_compare.tsv`. The host without DMA paused for 1,004 to 1,384 ns, 1,020 in the mean; the search then ended with "no window", as predicted. First and last right offset in the two complete runs: -11 and 2 without a pause, -6 or -5 and -2 with 100 ns, -4 and -3 with 141 ns (the truth row: -11 and 3). In the six rows with a pause, three in each complete run, the registered program passed no wrong block on; every wrong block was refused by the host. For 141 ns the simulation had expected at least one passed on in every run and a search that ends with "host does not repeat"; on the board the search ended with a window.
- What was changed because of it, in the predictions as well as in the files: No rule, no limit and no row. In the files: `run_sdcard.sh` halts the core while it reads the registers of a host without DMA, and lets it run on; `ila_series.tcl`, `judge_sdcard.py` and `recount_sdcard.pl` now look at the right wires of the board (in the captured word SCK is bit 7 and CS is bit 4; the kit had looked at bits 2 and 3, the chip's own pin numbers), and the captures of the rehearsal in `test/good_logs.tar.xz` were converted in the same way. In the predictions: the table above stays as the simulation gave it, but for the rows `paced_*_reg` it is no longer what I expect. After six rows without a wrong block that was passed on, I expect few or none, so the line `SDCARD_FAULT` may well say "NOT REPRODUCED on the board".

## The question

The card program of the first registration (`fw/sd_card0.pe`, a76af977, called `reg` here) passed its board run. The simulation then showed a limit of it: if the host stops its clock for about 0.1 us between the bytes of a block at 2.656 MHz, some blocks reach the host with wrong bits, the driver asks for them again, and because of the way in which it asks, a wrong block can get to its user without an error. Does a real host show this on the board, and does the corrected program (`fw/sd_card0.pe` of this folder, 2cd61cbf, called `new` here) remove it?

## What runs

The submitted circuit (`src/` 8c316b21, bit c16c4d8b) in the FPGA at 50 MHz plays an SD card in SPI mode with a FAT16 volume of 4 MB. The host is an STM32G474 with Zephyr v4.5.1: its SD driver, its FAT file system, its shell. Three kinds of host images:

| Rows | Host | What was changed to make it |
|---|---|---|
| `dma_*` | the images of the first registration | no driver source; a configuration file and an overlay choose pins and clock |
| `nodma_*` | the same with the DMA of the SPI driver off | one more line of configuration, `CONFIG_SPI_STM32_DMA=n`. No driver source |
| `paced_*` | the image of the row `dma_2656_*` with another DMA request number | in the devicetree the transmit channel is asked by timer 6 instead of by SPI1 (request 8 instead of 11; the two images differ in this one byte), and four commands `devmem` of the shell set timer 6 before the mount. No driver source. The timer sends one byte every 529, 532 or 536 cycles of 170 MHz; eight bits take 512, so the clock stops for 100, 118 or 141 ns after every byte. 512 cycles is the control without a pause |

The host of the rows `paced_*` is not called "an unchanged Zephyr" anywhere: its driver source is unchanged, its DMA request number and the timer are ours.

## Predictions

First and last right offset in chip clocks of 20 ns from the falling clock edge; "asked again": blocks that the host refused; "wrong, no error": blocks of `DATA.BIN` that reached the user of the driver with a wrong byte and without an error.

| Rows | Search ends with | First offset | Last offset | Asked again in the search | Wrong, no error: `reg` | Wrong, no error: `new` |
|---|---|---|---|---|---|---|
| `dma_664_*` | window | -39 | 30 | 6 | 0 | 0 |
| `dma_1328_*` | window | -21 | 11 or 12 | 6 to 9 | 0 | 0 |
| `dma_2656_*` | window | -11 | 2 or 3 | 6 (once in a while up to 11) | 0 | 0 |
| `nodma_664_new` (pause 0.29 to 0.80 us) | window that begins too late, or none | -20 to 6 | 30 | 2 to 12 | not run | 0 |
| `nodma_1328_new` (0.71 to 1.18 us), `nodma_2656_new` (0.86 to 1.37 us) | no window | - | - | 2 | not run | 0 |
| `paced_2656_t512_reg_1` (no pause) | window | -11 | 2 or 3 | 6 to 8 | 0 | not run |
| `paced_2656_t529_*` (100 ns) | window, too narrow; in 1 of 10 runs still searching after the 40 sectors | -7 or -6 | -2 | 6 to 26 | 0 to 10 of 40 blocks, in 8 of 10 runs at least one | 0 |
| `paced_2656_t532_*` (118 ns) | `reg`: "host does not repeat"; `new`: window, too narrow | -6 or -5 | -2 | 6 to 25 | 1 to 16, in 10 of 10 runs | 0 |
| `paced_2656_t536_*` (141 ns) | `reg`: "host does not repeat"; `new`: window, too narrow | -4 | -2 | 4 to 18 | 1 or 2, in 10 of 10 runs | 0 |
| a setting that is shorter than the restart of the SPI unit | no window | - | - | 2 | 0 | 0 |

These numbers come from the simulation of the submitted Verilog with a model of this host and of the wires. They do not decide, except where the next section says so.

### What the development run has to answer

Two things about the host with the timer are assumed in the simulation and can only be seen on the board. Both are looked at before the registration, and the predictions are corrected if they are wrong.

1. Does the timer feed the SPI unit at all? If the first mount of a row `paced_*` fails, the four registers that `paced_2656_t512_reg_1` reads back in the development plan say why: the word at 0x40021058 needs bit 4 (clock of timer 6), the two words from 0x40001024 have to differ (the timer counts), the last byte at 0x40020800 has to be 08 (request of timer 6).
2. How soon does the SPI unit start again after a pause? The pause cannot be shorter than this time. I have no number for it from the manufacturer; the lengths of the single transfers in the rows `truth` of the first board run only say that it is less than about 0.2 us [calculated, rough]. If it is longer than a setting, the capture shows longer and irregular pauses, and the judge says "NOT MEASURED" for that setting. In the simulation all three settings still show the fault with a restart of 80 ns (7 of 9 runs), only the setting of 141 ns with 120 ns (3 of 3 runs), and none with 150 ns: both programs then end with "no window" and pass nothing on.

The development plan therefore has the shortest pause twice: `paced_2656_t529_reg_1` with the bus of the SPI unit at 85 MHz, as in the images, and `paced_2656_t529_reg_fast` with two more commands `devmem` behind the mount, which run this bus at 170 MHz (as Zephyr's own board file does) and set the divider to 64 instead of 32. SCK stays at 2.656 MHz, and the part of the restart that is counted in bus clocks takes half the time [calculated].

| Pause measured in the development run | Plan that is registered |
|---|---|
| in `paced_2656_t529_reg_1` | `plan_compare.tsv` |
| only in `paced_2656_t529_reg_fast` | `plan_compare_fast.tsv`: the same 31 rows with the two commands (otherwise the sentence about them in the table of the hosts is taken out) |
| in neither, but in `paced_2656_t536_reg_1` | `plan_compare_fast.tsv`; the predictions for 100 and 118 ns become "no window, 0, 0" where the pause is not measured |
| in none | the rows `paced_*` are taken out, and the text says that this microcontroller cannot make such short pauses |

## The run

`SDCARD_GO=1 PLAN=$PWD/board_next/plan_compare.tsv bash board_next/run_sdcard.sh`, once: the 31 rows in their order, about 17.5 minutes [calculated from the times of the first board run; the development run takes about 7.3]. For each row of a card: load the chip, reset the microcontroller, (rows `paced_*`: set the timer), `fs mount fat /SD:`, `fs ls /SD:`, `fs cat /SD:/HELLO.TXT`, `fs read /SD:/DATA.BIN 20480`, which prints 40 sectors as bytes; the rows `dma_*`, `nodma_*` and the control `t512` then read the whole file with `fs read_test`. The search launches its blocks in `DATA.BIN` only, so it runs inside the 40 sectors that are printed.

In the rows `nodma_*`, `paced_*` and `dma_2656_*` the pins of the chip are captured once during `fs read` (`ila_series.tcl`, 16384 samples of 20 ns; they end when the host raises CS behind a block). The pause is counted in the capture and not taken from the setting.

## What decides

The number that counts is the number of wrong blocks that were passed on without an error: sectors of the printed 20,480 bytes that are not as the rule of the file says, in a command that ended without an error.

1. `paced_*_new`, nine rows: no wrong block passed on, `HELLO.TXT`, the listing and the size right, no error of a command, no line of the level "error" in the host's log except "Bad data CRC", and as many of these as the card counted wrong blocks. One row that misses is a FAIL of the whole run.
2. `nodma_*_new`, three rows: the same, and the whole file read by `fs read_test` without an error.
3. `dma_*`, six rows, and the control `paced_2656_t512_reg_1`: as `find` in the first registration: everything right, a first and a last right offset within 2 clocks of the `truth` row of the same clock, the last block in the middle of the range, and no block asked for again in `fs read_test`.
4. The second count (`recount_sdcard.pl`) has no trouble and gives the same numbers as the judge, for the bytes, the record of the card and the captures.

## Said in one line, not part of PASS or FAIL

- `paced_*_reg`, nine rows: the registered program is expected to pass at least one wrong block on in the nine rows together. The line `SDCARD_FAULT` says "SEEN on the board, as expected", or "NOT REPRODUCED on the board". In the second case the text says that the fault was found in simulation and could not be reproduced on the board, and that the rows of the corrected program show no difference between the two programs. These rows fail only if a log or the record of the card is not complete.
- `SDCARD_CURE`: the same number for the corrected program.
- `SDCARD_PAUSE`: the measured pause for each setting. It counts as measured if at least 30 pauses are in the capture and their mean is within 10 ns of the setting. For a row whose pause was not measured the result is told without a value of the pause.

## How the result is told

If the run passes and the fault was seen: a host whose bytes come at the beat of a timer, with a pause of (measured) ns, got N wrong blocks without an error in M of 9 rows from the first program and none in 9 rows from the corrected one; with the hosts of the first registration both programs work as before. The driver of this host is not changed; the DMA request number in the devicetree and a timer are. The way in which a wrong block gets to the user is part of the driver as well: if the first CMD12 behind a refused block is not answered and a repeated one is, the driver returns no error (`sdhc_spi.c`, lines 676 to 685).

## Stop rules

Those of the first registration: the runner stops before it reaches any device if the board has an owner, a file differs from this registration, or the bit is not c16c4d8b; before it writes anything if the flash of the G474 is not the original; and if the pins are not as expected after an image is written. However it ends, it stops the chip and Vivado, gives the board back and writes the original flash back. If a tool fails (cable, debugger, network), the whole run is started again once, and both attempts are kept and told. If only captures are missing, the run is not repeated; the pauses are then not claimed.

## What this run does not show

Three lengths of the pause at one clock, on one host, at room temperature. Pauses that come irregularly, for example from interrupts, were only simulated. Between bytes of a command or a register nothing is searched. A host that never repeats a block or does not check the CRC16 gives the card no answer.

## Files

SHA-256 of every file of the run:

```
e72d521508d4f56cbcdef5bd5ead1ebeec692f3d60193bc6af4044c601ce0f6a  board_next/plan_compare.tsv
cb22b821d5add6a0802c1b41e91307d03a45f0a5fe7432d2f1bfb3b5a9e48a6b  board_next/run_sdcard.sh
726c59526da5c9ca3f76ad04181668962179a94836ba969a5e27c8fa5466008e  board_next/ila_series.tcl
f528dd3f055e1d16ad0cb6b165965e058289dca87df9d30c253326b9f1cf25f5  board_next/sdcard_board.py
3aaa792914a800038ce2008692cf72d30f74e411f5e10eed440504a7d34e4002  board_next/sdcard_pc.py
351cc9cc2dc49c95c7a2d7bbd560db742618a84796133bb49d665ca208c63c1f  board_next/truth_pc.py
71bdb44929a8d9a76ad4e132bbd91f2de553a4e32ddfef08ada6f2134657f3fc  board_next/judge_sdcard.py
5ca6dea251c72aa42a6326fd6faca4d796f22bb2cdd01cd5aa02d92821e9af15  board_next/recount_sdcard.pl
90fd03916154449b0de1aa58f46cf62465eea13da20f6be584ed8e06bcfb14c1  board_next/card_layout.tsv
509837353a2a55c54f652433179d3c3a4d64c8ece6f6ae23bc604a16553b5a88  board_next/images_sdcard.json
4f632f93ecea1f21c84d40adee390ca9043afedb4847c4575d1eecaa135f5f75  board_next/make_images_sdcard.py
3cc4f63e7e2fe954e2c8cbd175953d7a37ebd3002d247eeb4c1d0c2126938dab  board_next/make_plan_sdcard.py
980d8aa54b8a9c666dccb77ec79f4d4cbd43813cf99bc54b7187ecf136191a17  board_next/check_pins.py
97196ac175b0c274bb348002c89a6a67f730d46e77e87dbcad354f12f27ad42b  board_next/expected_pins.json
48e5916f798f063126cff2d1b13c1854758e21eeffa354beaa4c109c5f233477  board_next/g474/main_truth.c
351da7bb1eaaefa71548e391d5605609f17d991d6ba9f56c510baacc0df82391  board_next/g474/startup.c
f397fd179a9a52ff81e7069ae5f2e30ca6a5db6917e343091fc2fd470a75b797  board_next/g474/g474.ld
d128b6f01253aeda5823ab750092d96fceaeedbd8e86eac62060a488c0dcf053  board_next/g474/build_truth.sh
2cd61cbf4a981e958159612dab50be83a288da317309891a44264546b168bd26  board_next/fw/sd_card0.pe
a76af97764cf083d627b950609eec55003c5ea62a4f1a1238c3d27cc0551ce89  board_next/fw/sd_card0_reg.pe
7fdb7352c7d47eb351dd586485d6528f86dc3f20f7e7cf6ea41844a8a2dbc605  board_next/fw/sd_card1.pe
c72cd3f86d85d79b95b1c98c1c0c73e318f1479469b1856bc6339f29888d5fad  board_next/fw/spi_device_selftune.pe
33844fe853e334523ac75f9eca84649ada79ade4bb3f24532b8d9efd7253a699  board_next/g474/build/g474_truth.bin
24a011ed32045d6d13fef1cef679c21322e652343a8634a5180b8cc90a16feab  host/images/max_700000/zephyr.bin
6a0b2eed2a61527e9d05a6ffa5aedb6d817b10f51589172f127eca0777ecf4cd  host/images/max_1400000/zephyr.bin
50abbd57606a7d6422eb1ebcfa6c6fcc6e4d2ebb0b74a6889fa5c2b11647f329  host/images/max_2700000/zephyr.bin
ccc7140c199494275e51c21c3c7f00a6e227cc4c0ce0818cd1160ed32d9286c0  board_next/host_nodma/images/nodma_700000/zephyr.bin
23a0c6a3d9ffe04274abc1798197d914e3ee33e078eee17cddfb0772c4976f18  board_next/host_nodma/images/nodma_1400000/zephyr.bin
effa10710cc7d340f75f00dfe161cc8626d112d12eeea4402ee20fa1ba21c7cb  board_next/host_nodma/images/nodma_2700000/zephyr.bin
ad47c0b0249372a31c69b31c90db15661534373a1f65c313d6434e3887ecb3fc  board_next/host_nodma/images/paced_2700000/zephyr.bin
5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9  zcu104_demo_e3_strip.bit
a236c345aa4648915a3b5d43e4a87e2032b2b0f67421310d0ffdaddb801e1a81  board_next/host_nodma/nodma.conf
54623e330872e2c8a3eadfb1aac14d9fa910f7fa4c84f26acef269f9540328df  board_next/host_nodma/paced.overlay
03ff88c0ffdba1c3170eedca3ddadcd4604a8150aa281e802b7379d30c30ef7f  board_next/host_nodma/build.sh
```
