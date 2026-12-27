# Registration: the chip as the target of a debugger, over SWD and JTAG

Written 2026-12-27 13:30 (KST), before the run. A time stamp (`PREREG_dap.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

Two programs of the repository let the chip play the part of a microcontroller that is being debugged: `firmware/swd_target_gen.pe` (SWD) and `firmware/jtag_tap.pe` (JTAG). So far the generalized SWD target has met one outside probe, which read its ID, and the JTAG port has only been simulated. Does a debugger that we did not write accept the chip as a target, find what is there, and read and write it without a single mistake?

## The two sides

**The chip** is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. Behind its SWD port the program shows a memory access port with a memory of 64 bytes. Behind its JTAG port are an IDCODE, the bypass register and a register USER that reads and sets pins of the chip. There is no processor behind either of them.

**The partner** is code of others, unchanged:

- ARM's CMSIS-DAP firmware, version 2.1.2 (`DAP.c`, `SW_DP.c`, `JTAG_DP.c`), on an STM32G474 microcontroller. It makes every edge on the wires. Ours are only the file that ARM leaves to the maker of a probe, with the pins in it (`g474/DAP_config.h`), and the code that carries the commands over a serial line (`g474/dap_main.c`). The build stops when a file of ARM is not the published one (`g474/arm/SHA256SUMS`).
- OpenOCD on the PC, as the xPack project publishes it: release 0.12.0-7, `openocd` with SHA-256 `d2ca5d0f95dc37e138a39ce0606f0983b19d86efa0bfc67a920f3c8b102ccd8f`. It speaks to ARM's code through its own backend for probes on a network. Our bridge (`pc/dap_bridge.py`) moves each packet to the serial line and back, and writes it down.

**Wires**: four, on a breadboard, shared with the other tests of this bench. The first two have a resistor of 1.5 kohm to 3.3 V, and there are 220 ohm in the second. The chip can drive only these two. So TMS and TDO of the JTAG program change places (two `.equ` lines). `chip/images_dap.txt` lists every changed line and word.

**A property of this bench**: in this FPGA build the chip's input `ui[7]` is wired to the first wire. The SWD program reads its reply delay from `ui[7:3]` at each start bit, and a clock on the first wire is high at that moment. So the unchanged program always replies 16 steps later than it could, and SWD ends at a lower clock than the documents say. The second SWD row uses a copy whose clock is on the third wire. There the first wire is held low, and the delay is 0.

A second microcontroller board (an STM32F446) is still wired to the same four lines. In the SWD rows the partner holds the fourth line low, so that this board sees no clock. For the JTAG rows, which use that line, the runner puts its debug port to sleep before the first one and checks after each one that it still sleeps.

## The run

`PLAN=plan_main.tsv DAP_GO=1 bash run_dap.sh`, once: 9 rows.

| Row | The chip's program | Size | Clocks asked for, kHz | Connections of OpenOCD | The list for ARM's code | USER exchanges |
|---|---|---|---|---|---|---|
| swd | `swd_target_gen.pe` of the repository, unchanged | 255 words | 200, 400, 600 | 60 | 60005 transfers in 3696 commands | - |
| swd_s2 | a copy with one line changed: SWCLK on the third wire | 255 words | 1000, 1200 | 40 | 40000 transfers in 2421 commands | - |
| jtag | `jtag_tap.pe` with the pin numbers of TMS and TDO exchanged | 268 words | 500, 1000, 1500 | 60 | 60056 scans in 5355 commands | 300 |

- **A connection of OpenOCD** is a new start of the program: it resets the line, identifies the port and prints what it finds. Over SWD it then writes 64 random bytes and reads them back, and the FPGA board reads the same memory from the inside. Over JTAG it checks the chain, reads the IDCODE, sends 60 random bits through BYPASS, and exchanges two values with USER.
- **The list** goes to ARM's code without OpenOCD, 100005 SWD transfers and 60056 JTAG scans in all. SWD: single writes and reads, reads that ARM's code compares by itself, blocks, all registers of the two ports. JTAG: scans of all three registers with random lengths, pauses inside a scan, other instruction codes, resets. The seeds come from a hash, so nobody picks them.
- **An exchange over USER**: ARM's code scans a value in, the FPGA board sees it on the pins and answers with a value on other pins, and the next scan must bring that value.

**Controls**: the same steps against a chip with one planted mistake. The partner has to notice it.

| Row | Port | The mistake |
|---|---|---|
| ctl_swd_ack | SWD | reads of DPIDR and CTRL/STAT are answered with the acknowledge 011, which does not exist |
| ctl_swd_par | SWD | the parity bit of read data is always 0 |
| ctl_swd_late | SWD | read data come one SWCLK late (their parity bit falls away, so SWDIO is let go in time) |
| ctl_swd_lost | SWD | writes to DRW are acknowledged but do not reach the memory |
| ctl_tap_id | JTAG | one wrong bit in the IDCODE (bit 12) |
| ctl_tap_ir | JTAG | Capture-IR loads 0011 instead of 0001 |

**Each row runs once and is judged once.** No row is run again because of its result, no clock is taken out afterwards, and one wrong answer fails the row and the run. If a tool fails (a cable, the debugger of the microcontroller, the network of the board), the whole run is started again once, and both attempts are kept and told. A wrong answer is not a tool failure: it stays a failure and is told as one.

## What counts as right

`judge_dap.py` makes the verdict from the raw records alone:

```
Rules
1. A row leaves four raw records in run_main/<row>: dap.log (every command to ARM's code and its answer), openocd.txt (what OpenOCD printed, its
   exit code, the 64 bytes that it read back), board.log (what the FPGA board saw and did) and board_answers.txt. The judge reads the first three.
   What was asked and what must be answered is made again from the seed (pc/dap_lists.py), from the texts docs/swd.md and docs/jtag_tap.md.
2. A connection of OpenOCD over SWD is right when: the exit code is 0; no line has "Error", "Warn" or "error", except the known one that there is no
   processor to debug; it prints DPIDR 0x0bb11477, AP ID register 0x04770002, "MEM-AP APB2 or APB3", BASE 0x00000002 and "No ROM table present"; the
   64 random bytes that it wrote come back to it; the FPGA board finds the same 64 bytes in the memory of the chip; ARM's code got an OK for every
   transfer; and there were exactly 2 sequences on the wires that reset the line, those of a normal start.
3. A connection of OpenOCD over JTAG is right when: exit code and lines as in 2; it finds one device with IDCODE 0x4ba00477, IR length 4 and IR capture
   0x01; IDCODE, read once more by its number, is the same; a random pattern of 60 bits comes back through BYPASS one bit late; two values for USER
   arrive at the pins of the chip, and the values that the board then puts on the other pins are read; and exactly 2 resets.
4. The list of a clock is right when: the commands in the log are the ones of the list and nothing else (no reset and no repeat between them); every
   answer of ARM's code is the expected one, bit for bit; over SWD the memory of the chip, read by the FPGA board, is the expected one at the end,
   CTRL/STAT shows the power-up and no error, and the chip counted no protocol error during the list; over JTAG the pins show the last USER value.
5. The USER exchanges of a clock are right when both sides saw all values in the right order: the chip's pins the ones that were scanned in, the
   scans the ones that the board had put on the other pins.
6. A row (swd, swd_s2, jtag) passes when all its connections, lists and exchanges are right and no frame on the serial line was broken.
7. A control (ctl_*, one planted mistake in the chip) passes when OpenOCD or ARM's code reported it: OpenOCD with an exit code that is not 0 or with
   a line that rule 2 forbids, ARM's code with an answer that is not OK (WAIT, FAULT, no acknowledge, parity error, mismatch).
8. The run passes when every row passes. A row without its files fails.
```

## Where the clocks come from

ARM's code makes its clock with a loop, and the real clock is lower than the one asked for. The judge prints both the clock inside a run of bits and the average over all transfers with their pauses. The microcontroller measures them with its cycle counter. Before the run, a simulation of both sides together looked for the highest clock: the machine code of the microcontroller's image, the submitted RTL and a model of the wires. The development run on the bench corrected this model in one number (see below), and the table is from the corrected simulation.

```
Search for the highest clock in co-simulation (sim/limits.sh, sim/plan_limits.tsv, no OpenOCD, 200 transfers or scans for each clock).
Conditions: seed=1 ppm=100; seed=2 ppm=-100; seed=3 ppm=40 rise=60,90 push=60,60; seed=4 ppm=-40 rise=216,320 push=216,241.
ppm: the clock of the chip against the one of the microcontroller. rise: ns until a wire that is let go is high, for the first and the second wire; push: the same when the chip drives the 1.
Without rise and push the values of the bench stand: 108,160 and 108,120.5. The last column: right answers of all commands, one number for each condition.
row      asked, kHz  in a run of bits, kHz   average with pauses, kHz   right answers of commands
swd             600                    526                        445   6 6 6 6 of 6
swd             650                    563                        475   10 10 10 10 of 10
swd             700                    606                        509   11 11 11 11 of 11
swd             750                    638                        545   16 16 16 16 of 16
swd             800                    674                          -   0 1 0 0 of 8   <- fails
swd             850                    714                          -   0 0 0 0 of 11   <- fails
swd             900                    759                          -   0 0 0 0 of 4   <- fails
swd_s2         1000                    811                        688   11 11 11 11 of 11
swd_s2         1100                    869                        741   17 17 17 17 of 17
swd_s2         1200                    937                        799   11 11 11 11 of 11
swd_s2         1300                   1017                        872   4 4 4 4 of 4
swd_s2         1400                   1062                        919   11 11 11 11 of 11
swd_s2         1500                   1111                          -   0 0 0 0 of 10   <- fails
swd_s2         1600                   1165                          -   0 0 0 0 of 26   <- fails
jtag           1000                    811                        718   19 19 19 19 of 19
jtag           1500                   1111                        948   22 22 22 1 of 22   <- fails in 1 of 4 conditions
jtag           2000                   1363                       1124   20 20 20 0 of 20   <- fails in 1 of 4 conditions
jtag           2600                   1643                       1316   0 0 20 0 of 20   <- fails in 3 of 4 conditions
jtag           3000                   1764                       1368   0 0 17 0 of 17   <- fails in 3 of 4 conditions
jtag           3400                   1904                          -   0 0 0 0 of 21   <- fails
```

With the wires as they are on this bench (the first two conditions) the main plan stays below these limits, and below the clock at which the development run failed: swd at most 600 kHz asked for; swd_s2 at most 1200 kHz asked for; jtag at most 1500 kHz asked for. The margin of JTAG is the smallest: if the wires rose twice as slowly (the fourth condition), it would already fail when 1500 kHz are asked for.

## What was measured before

- **The development run on the bench failed in one row.** It ran on 27 December from 12:47 to 12:51 (KST; folder `dap_dev_c16c4d8b_20261227_1247`) with `plan_dev.tsv`: the same rows with 3 connections and 2,000 transfers or 1,000 scans for each clock. JTAG asked for 2600 kHz, really 1.70 MHz, was wrong: 0 of 3 connections of OpenOCD and 2 of 95 answers of ARM's code were right. Everything else was right: SWD asked for 200, 400 and 600 kHz and its copy for 1000 and 1200 kHz with 10,011 transfers, and JTAG asked for 500 and 1500 kHz with 2,053 scans. All six planted mistakes were noticed.
- **Why 2600 kHz failed: on this bench a 1 rises too slowly.** The microcontroller read 4,428 of the 4,523 bits wrong that change from 0 to 1, and none of the 16,737 others (`evidence/tdo_bits.py`). The pins of our FPGA lift a line to about 1.4 V only, and the resistor does the rest; we had measured that on 26 December (`evidence/board_pin_drive_c16c4d8b_20261226` in the repository). In numbers of the simulation: after a falling edge of TCK the chip needs 80 to 120 ns until it drives TDO, and a 1 needs 120 ns more to rise, 200 to 240 ns together. At that clock TCK is low for only 230 to 240 ns, and ARM's code reads TDO shortly before the end. When 1500 kHz are asked for, TCK is low for 380 ns, and the simulation stays right up to a rise of 200 ns.
- **So the main plan asks JTAG for 500, 1000 and 1500 kHz.** 2600 kHz is not a judged row any more. A right result of the main run says nothing about clocks above the ones in its plan.
- **The simulation had not shown this failure.** Its first version put the limit of JTAG at 3800 kHz asked for, because in it a pin of the chip raised a line at once. We corrected the model of the wires with one number, chosen so that it fits the development run: a 1 that the chip drives on the second wire needs 120.5 ns to rise. With it the simulation repeats the failure closely: OpenOCD reads the same wrong IDCODE (0x03000067 instead of 0x4ba00477), 91 to 95 of the 4,523 rising bits are right (95 on the bench), and no other bit is wrong.
- **Changed after the development run:** the clocks of JTAG and the amounts (`make_plans.py`); the lists now switch off the 64 repeats after a WAIT that ARM's code was allowed before (`pc/dap_lists.py`), so no repeat of any kind is left; the judge is stricter, it wants exactly the planned commands and exactly 2 resets in a connection, the number that every right connection of the development run had (`judge_dap.py`); the bridge can wait longer, which only the simulation uses (`pc/dap_run.py`). The programs of the chip, the image of the microcontroller, the program on the FPGA board and the runner are the ones that ran.
- **The whole main plan ran in the corrected simulation before this text was written**, with the same files and the same lists: 100,005 transfers, 60,056 scans, 160 connections and 300 exchanges, none wrong, and all six controls were noticed. The development plan ran there again too, and the simulation gave the verdict of the board in every one of its nine rows, the failed clock included.

No number of the development runs is used for a claim.

## What the run does not show

- One probe firmware and one PC program. Other probes sample SWDIO at another moment, and other programs may ask for something that the chip's programs do not do.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.
- There is a memory behind the access port and no processor: nothing is halted, stepped or flashed.
- The model takes words only. It never answers WAIT, it does not decode the number of the access port, and it does not know the sequence that wakes a sleeping port.
- The USER register reads the first wire in bit 4, and that wire is TCK here. So bit 4 is not compared.
- A mistake that gives right answers in all of these transfers is not found.

## The files

The plan: name, key, SWCLK, clocks (kHz, asked), OpenOCD connections, transfers or scans, USER exchanges, seed, limit s

| File | SHA-256 |
|---|---|
| plan_main.tsv | `bcfb5bc1dd45b6ef6d8e514055cb1895b4704774c8de67c8c3e24c9cb0ff14df` |
| run_dap.sh | `008e6a9d9232b87b44475575208d52d19b733774c4e7f8078fbee1f9ef2aea87` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| openocd | `d2ca5d0f95dc37e138a39ce0606f0983b19d86efa0bfc67a920f3c8b102ccd8f` |
| judge_dap.py | `44cf9345e92c11dc62e98e3306012161ea13b50b6987d95cd69e896b27d7f92b` |
| make_plans.py | `947c7a454bd37c3f40bb03fb1ead1cb4bc3750a770983eb84cd9a6a81917152c` |
| board/dap_board.py | `7e451d6ab26786c6cedce861fedeab8b0bbd6cf0a545a5f599d77ff8736c5b52` |
| chip/bug_swd_ack.pe | `3b11ed2f85fd37b0bd6840766f2d9b1262c19cb53bd421e7e3726ab97bc73c78` |
| chip/bug_swd_late.pe | `accf246d11295f2002818e6ba6af8c702e7ac45cbe2a7282202bea23cff99485` |
| chip/bug_swd_lost.pe | `1b9b5fb8490040ea8b0a7cc53b26fca44617dc04d1a0e1b5f204ca1e47a73174` |
| chip/bug_swd_par.pe | `a13d3e593ade2c472ebbef347afcd46ead0405f953ed4a7b624bd3c36ddff682` |
| chip/bug_tap_ir.pe | `108005d981afff04c54f600187a13c388b1142a6a12f76822b8c420d6217afec` |
| chip/images_dap.json | `8e769f64d138df5ced8152f5ea16bac54f510bb97ff6b8f1b3570a8442c2bc8a` |
| chip/images_dap.txt | `b37589baf9d92fe0411630a01757de3ed07aaebc572489b3c18b83bf923e7dee` |
| chip/jtag_tap_wires.pe | `68342190932b188a97da2e8a9c54020ae706413e59b5358af8576560d8c29252` |
| chip/make_images.py | `a043f32608a6f0aaa108b09b7f09bbab2137b20a46e9b096761d13ad6cecaf34` |
| chip/swd_target_gen_s2.pe | `5878c780c281df27264054c42ee2200db54869c1535f36277de8407f15b09426` |
| g474/DAP_config.h | `1d3384d3a6f8ac29bc8d50a5134162ce7fef6159c8741bf446b9d1a6a420d83f` |
| g474/arm/DAP.c | `87f72c3e84fec0a4a5cf6970a83cdfa08bd864a3127666e1e371fac3fecc0ad3` |
| g474/arm/DAP.h | `1fa6a1489d199de159a0bd1a814845ac8e1f6e0335d349b883f341f84c1b73c5` |
| g474/arm/JTAG_DP.c | `245efe319ea4acda024b14a386e7872746c2999c1f2d518364d4f7a5565669d1` |
| g474/arm/LICENSE_CMSIS-DAP.txt | `b40930bbcf80744c86c46a12bc9da056641d722716c378f5659b9e555ef833e1` |
| g474/arm/SHA256SUMS | `2124d8e7efe5b49c3a7987cbbeaa941ab8dfc8c1f80601f891da578d708c8e95` |
| g474/arm/SW_DP.c | `13f6a1deb70f042d5ea7e4a223f6e204db26b43f0cec5e1521149364695af480` |
| g474/arm/cmsis_compiler.h | `be85246cba0b7ebe038b1f0f502646b08c4fe8188addd8450f9b3478928052fe` |
| g474/arm/cmsis_gcc.h | `d8910101d0fe12d702bc88b9b9fd06ed0b969a0a52d8a7650cc8d36e628346aa` |
| g474/arm/m-profile/cmsis_gcc_m.h | `56241ce5b4798048f84429e28c1949d30bb907155f0b8351cb36aaaa9cbbeabb` |
| g474/build.sh | `fa4aad47d141ab616728f0815cec3ece78747543703a410040ebfe98bcb07c75` |
| g474/build/dap_flash.bin | `3d299c59e60eeca705d10ebf0ee41ddebdd22949efcf4597f91ca0e938b60972` |
| g474/build/g474_uart_scope3_unit_flash.bin | `cfd1f8c298e74bcb6aee80288dd8299d247bf073d0f0306e59ee19bf0f32eb2c` |
| g474/dap_main.c | `13db7a99413f639ae5fcbb48bbd3d5d7cc03d29de8f05863e288d1d075f997f5` |
| g474/g474_flash.ld | `24093e56a82ca679d9864f63005f5ebd30004e80b5e21bbe1ec845a838790dbe` |
| g474/startup.c | `ea0e16e2a5e2227377d7d5051780ac8064a04dc06b71138d36da0ad82957fbba` |
| pc/bench.py | `181f466fe77d18c14bc3c3fa818f5869b0e96b8c38fb5b8f278d787c6fd34d36` |
| pc/dap_bridge.py | `3ff9b7e042fe79d2847fb8fe5b2b6c1b0cd6f7cb99f0345ba17002d9dc45ca32` |
| pc/dap_lists.py | `c630813c6a5402c589d45bd54bb8f2e5e437c0116acb5d85b9dcd2f26b59c8d7` |
| pc/dap_run.py | `f3cf61e6be8d8f7aa7d56bdefb1c923dcdc1b5c9fa234f3ef0b0c38bbb6eead8` |
| pc/jtag.cfg | `e08638715a5c7c8df55f6a5deb023e52226afa0d20129b8606ecd31671a756f5` |
| pc/jtag_row.tcl | `4f29e8f805f3e4ad4b36495fef1714f9e4289e70262c84eb44e6e0baa4213951` |
| pc/swd.cfg | `30da9d8c27158de84173cddaa39f096fedf7a36a598ec520d777b6b57aae5d7c` |
| pc/swd_row.tcl | `a72826ccfe02c2bf018baed563262663007d8f1a5c1688628b62773a9f311b1e` |
