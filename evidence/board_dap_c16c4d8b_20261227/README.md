# board_dap_c16c4d8b_20261227

**A debugger that we did not write accepts the chip as its target, over SWD and over JTAG. OpenOCD connected 160 times, and every connection was right. ARM's probe code made 100,005 SWD transfers and 60,056 JTAG scans, and every answer was the expected one.** The chip was the submitted design in an FPGA, not silicon.

**The question.** Two programs of the repository let the chip play the part of a microcontroller that is being debugged: [`swd_target_gen.pe`](../../docs/swd.md) and [`jtag_tap.pe`](../../docs/jtag_tap.md). Does a debugger that we did not write accept the chip as a target, find what is there, and read and write it without a single mistake?

**The partner.** ARM's CMSIS-DAP firmware 2.1.2 made every edge on the wires. It ran unchanged on an STM32G474 microcontroller. OpenOCD on the PC spoke to it, also unchanged. Ours are only the pin file that ARM leaves to the maker of a probe, and the code that carries packets between the two.

**What it shows.** Until now the SWD target had met one outside probe, which read its ID, and the JTAG port had run only in simulation. Now both have been read and written over wires by code of others.

**What counts.** The rows, their amounts and the rules were [registered](registration/PREREG_dap.md) before the run. The judge says `DAP_JUDGE PASS`; the verdict of the run is **PASS**.

## What was counted

| Port and program of the chip | Clock asked for, kHz | Real clock in a run of bits, kHz | Average with the pauses, kHz | OpenOCD: connections right | ARM's code alone | Commands answered right | USER exchanges right | Memory or pins at the end | The same list in the simulation |
|---|---|---|---|---|---|---|---|---|---|
| SWD, `swd_target_gen.pe` unchanged | 200 | 192 | 153 | 20 of 20 | 20,002 transfers | 1,188 of 1,188 | - | right | the same |
| SWD, `swd_target_gen.pe` unchanged | 400 | 369 | 297 | 20 of 20 | 20,000 transfers | 1,263 of 1,263 | - | right | the same |
| SWD, `swd_target_gen.pe` unchanged | 600 | 532 | 428 | 20 of 20 | 20,003 transfers | 1,245 of 1,245 | - | right | the same |
| SWD, the copy with SWCLK on the third wire | 1,000 | 825 | 676 | 20 of 20 | 20,000 transfers | 1,204 of 1,204 | - | right | the same |
| SWD, the copy with SWCLK on the third wire | 1,200 | 956 | 788 | 20 of 20 | 20,000 transfers | 1,217 of 1,217 | - | right | the same |
| JTAG, `jtag_tap.pe` with TMS and TDO exchanged | 500 | 452 | 418 | 20 of 20 | 20,017 scans | 1,808 of 1,808 | 100 of 100 | right | the same |
| JTAG, `jtag_tap.pe` with TMS and TDO exchanged | 1,000 | 825 | 718 | 20 of 20 | 20,019 scans | 1,800 of 1,800 | 100 of 100 | right | the same |
| JTAG, `jtag_tap.pe` with TMS and TDO exchanged | 1,500 | 1,137 | 944 | 20 of 20 | 20,020 scans | 1,747 of 1,747 | 100 of 100 | right | the same |

- **A connection of OpenOCD** is a new start of the program. Over SWD it identifies the port and the memory behind it, writes 64 random bytes and reads them back; the FPGA board reads the same memory from the inside. Over JTAG it checks the chain, reads the IDCODE, sends 60 random bits through BYPASS and exchanges two values with the register USER.
- **ARM's code alone** gets long lists of random transfers, made from seeds that come from a hash. A command holds several transfers or scans.
- **A USER exchange** is one value from the scan to the chip's pins and one value from its pins back to the scan.

## The controls

In a control the chip runs a copy of its program with one planted mistake.

| Row | The mistake | What OpenOCD said first | What ARM's code said | Result |
|---|---|---|---|---|
| `ctl_swd_ack` | reads of DPIDR and CTRL/STAT are answered with the acknowledge 011, which does not exist | `Error: Error connecting DP: cannot read IDR` | acknowledge 011 (1), no acknowledge (18) | noticed |
| `ctl_swd_par` | the parity bit of read data is always 0 | `Error: Error connecting DP: cannot read IDR` | parity error (10), mismatch (3) | noticed |
| `ctl_swd_late` | read data come one SWCLK late (their parity bit falls away, so SWDIO is let go in time) | `Error: Error connecting DP: cannot read IDR` | parity error (17), mismatch (4), parity error/mismatch (1) | noticed |
| `ctl_swd_lost` | writes to DRW are acknowledged but do not reach the memory | nothing | mismatch (9) | noticed |
| `ctl_tap_id` | one wrong bit in the IDCODE (bit 12) | `Warn : JTAG tap: chip.tap       UNEXPECTED: 0x4ba01477 (mfg: 0x23b (ARM Ltd), part: 0xba01, ver: 0x4)` | nothing | noticed |
| `ctl_tap_ir` | Capture-IR loads 0011 instead of 0001 | `Error: chip.tap: IR capture error; saw 0x03 not 0x01` | nothing | noticed |

## What ran on the board before

These runs came before the registration. No number of theirs is used for a claim.

| Folder in `development/` | Began | Rows as they must be | OpenOCD's connections right | Commands of the lists right |
|---|---|---|---|---|
| `dap_dev_c16c4d8b_20261227_1247` | 12:47 | 8 of 9 (not: jtag) | 21 of 24 | 757 of 850 |

**One clock failed there: JTAG asked for 2,600 kHz**, 1,701 kHz in a run of bits. 0 of 3 connections and 2 of 95 commands were right. Of the 4,523 bits that change from 0 to 1 the microcontroller read 4,428 wrong, and of the 16,737 others none ([counted bit by bit](development/dap_dev_c16c4d8b_20261227_1247/tdo_bits.txt)). So a 1 came too late. The pins of our FPGA lift a line to about 1.4 V only, and the resistor does the rest ([measured the day before](../board_pin_drive_c16c4d8b_20261226/summary.md)).

Our simulation had not shown this, because in it a 1 of the chip rose at once. We corrected it with one number, a rise of 120.5 ns, which fits this run: now it reads 107 of the 4,523 rising bits right, against 95 on the board, and none of the others wrong. The registered run asks JTAG for at most 1,500 kHz.

## What this run does not show

- One probe firmware and one PC program were used. Other probes sample SWDIO at another moment, and other programs may ask for something that the chip's programs do not do.
- There is a memory behind the access port and no processor: nothing was halted, stepped or flashed.
- The SWD program takes words only. It never answers WAIT, it does not decode the number of the access port, and it does not know the sequence that wakes a sleeping port.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.
- In this FPGA build one input of the chip is wired to the first wire. So the unchanged SWD program replied 16 steps later than it could, and bit 4 of USER, which reads TCK there, was not compared.

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/PREREG_dap.md). Its time stamp was made at 13:31:46 on 2026-12-27; the bit was loaded at 16:35 and the judge spoke at 16:40 (KST). Run once.
- The three files of ARM that make the edges (`tools/g474/arm/`: `DAP.c`, `SW_DP.c`, `JTAG_DP.c`) are the ones of the release 2.1.2 of CMSIS-DAP, under the Apache License 2.0 (text beside them). The build stops when one of them differs from its published hash.
- OpenOCD is `xPack Open On-Chip Debugger 0.12.0+dev-02228-ge5888bda3-dirty (2025-10-04-22:42)`, SHA-256 `d2ca5d0f95dc37e138a39ce0606f0983b19d86efa0bfc67a920f3c8b102ccd8f`, from the [xPack release 0.12.0-7](https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v0.12.0-7). It is under the GPL and not copied here.
- The programs of the chip are those of the repository. In the JTAG program the pin numbers of TMS and TDO changed places, because the chip can drive only two of the four wires; the second SWD program has one pin number changed ([every changed line and word](tools/chip/images_dap.txt)).
- The same lists ran in the simulation before: 11,472 of 11,472 commands right, 160 of 160 connections right, 6 of 6 controls noticed ([judge's lines](simulation/judge.txt)). How far the clocks can go was looked for in the same simulation ([limits](simulation/limits_sim.txt)).
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)).

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `check.txt`: 41 of 41 files of its table are the ones that ran |
| `run/` | the run: for each row every command to ARM's code with its answer (`dap.log`), what OpenOCD printed (`openocd.txt`), what the FPGA board saw (`board.log`); the board's logs (`03_logs/`); the judge's lines |
| `development/` | what ran on the board before the registration: results and logs, and the SHA-256 of the files used |
| `simulation/` | the same rows in the co-simulation, the search for the highest clock, the bench, and notes on what went wrong on the way |
| `tools/` | the partner's program (`g474/`), the bridge and the lists (`pc/`), the program beside the chip (`board/`), the chip's programs (`chip/`), the runner and the judge |
| `facts.json` | the numbers of the table |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_dap.py tools/plan_main.tsv run`. The bit is not copied (`bitstream.sha256`).
