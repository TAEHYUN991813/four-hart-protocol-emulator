# board_dapjfind_c16c4d8b_20261227

**At a JTAG clock of 1.70 MHz OpenOCD could not work with the chip's ordinary program: 0 of 100 connections were right. With a program that first searches for the moment at which the debug probe reads, 100 of 100 were right. Nothing was changed on the PC or in the probe.** The probe runs ARM's code and the PC runs OpenOCD, both unchanged. The chip was the submitted design in an FPGA, not silicon.

## What this is about

A debugger on a PC reaches a chip through a probe, here over JTAG. The probe drives the clock, TCK, and reads the chip's data from the wire TDO, one bit in every clock cycle. The ordinary program puts each bit out after the falling edge of TCK, as IEEE 1149.1 says. On this bench a 1 from the chip arrives about 120 ns later than a 0. At 1.14 MHz that does not matter. At 1.70 MHz the probe reads before the 1 is there, and OpenOCD believes in a second device that does not exist.

The usual remedy is a slower clock. The other one is to put the bits out earlier. But too early is wrong as well: then the probe misses the bit before. The chip cannot see when the probe reads, so it finds out by trying:

![The chip's data wire over two clock cycles, for six cases. The probe must read 1 at the first red line and 0 at the second. At first the wire falls after the second reading, and OpenOCD sends one more reset. At each new start the wire falls 40 ns earlier. As soon as it falls before the second reading, OpenOCD goes on: this is the late end. It goes on until the wire falls before the first reading and the extra reset comes again: the early end was the case before. From then on the chip changes its data in the middle.](jtag_search.png)

*The chip moves the change of TDO until it has seen both ends. The picture shows fewer tries than a search needs, and it is not to scale.*

**The chip's only evidence is one reset.** At each start OpenOCD checks the chain with a short scan that must begin with 1, 0, 0, 0. After a right one it goes on. After a wrong one it reports an error and sends one more reset. OpenOCD does this with every chip; nothing was added for this test. During a search nobody writes to the chip, and nobody tells it the clock.

**The probe said by itself where the ends are.** In the rows `map1` and `map2` no search ran. We set the moment by hand, 40 ns further each time, and ARM's code sent the same commands. What it read, 40 times at each place, is the truth for the searches.

**What counts.** The rows, their order, their amounts and the rules were [registered](registration/PREREG_dap_jfind.md) before the run. The judge says `JFIND_JUDGE PASS`; the verdict of the run is **PASS**.

## What was counted

| The chip's program | Real clock, MHz | Blocks | Connections of OpenOCD right | Commands to ARM's code answered right |
|---|---|---|---|---|
| the ordinary program, no search | 1.70 | 10 | 0 of 100 | 3 of 106 |
| the ordinary program, no search | 1.14 | 10 | 100 of 100 | 101 of 101 |
| the program with the search, after its search | 1.70 | 10 | 100 of 100 | 87 of 87 |
| the program with the search, after its search | 1.14 | 10 | 100 of 100 | 111 of 111 |
| the same program, search switched off, TDO as early as it can be | 1.70 | 5 | 50 of 50 | 53 of 53 |
| the same program, search switched off, TDO as early as it can be | 1.14 | 5 | 50 of 50 | 49 of 49 |

- A connection was right only if OpenOCD had no complaint, read the right identification number and the right bits through the chip, and exchanged two values with it.
- Each block began with the program loaded afresh, and the blocks ran in an order that a hash gave.
- After one more search ARM's code made 100,015 scans of a random list at 1.70 MHz: 8,897 of 8,897 answers were right.
- The third program shows that the search is not the only way: with TDO as early as this program can put it, and no search, 50 of 50 connections were right at 1.70 MHz. Somebody who knows how the probe reads can choose that by hand. The search does without this knowledge.

What OpenOCD printed about the chain at 1.70 MHz, in the first connection of `plain9`, with the ordinary program:

```
Info : JTAG tap: chip.tap tap/device found: 0x03000067 (mfg: 0x033 (IDT), part: 0x3000, ver: 0x0)
Error: JTAG tap: chip.tap  expected 1 of 1: 0x4ba00477 (mfg: 0x23b (ARM Ltd), part: 0xba00, ver: 0x4)
Error: Trying to use configured scan chain anyway...
Error: auto0.tap: IR capture error; saw 0x0002 not 0x0001
```

and in the first connection of `find1`, after the search:

```
Info : JTAG tap: chip.tap tap/device found: 0x4ba00477 (mfg: 0x23b (ARM Ltd), part: 0xba00, ver: 0x4)
```

## The searches

Places are counted in ticks of the chip, 40 ns, from the falling edge of TCK to the change of TDO.

| Clock asked for, kHz | Real clock, MHz | Searches right | Starts of OpenOCD | ARM's code reads right at the places | The chip's late end | The chip's early end | Place that it chose |
|---|---|---|---|---|---|---|---|
| 2600 | 1.70 | 11 of 11 | 15 to 17 | 2 to 15 | 14 to 15 | 2 to 3 | 8 to 9 |
| 1500 | 1.14 | 10 of 10 | 22 to 23 | 6 to 26 | 25 to 26 | 6 to 7 | 15 to 16 |

- A search was right only if OpenOCD refused its last place and both ends lay at most 2 places from the ends that ARM's code saw. The largest distance was 1.
- The chip sees TCK once in 40 ns, so near an end some tries are taken and some are not.
- At 1.70 MHz the chosen place is a little earlier than the program can be in its ordinary scans. There it is as early as it can.
- Every start of every search is in [starts.csv](starts.csv), the readings of ARM's code at every place in [map.csv](map.csv).

## The controls

| Row | What was wrong on purpose | Blocks | Connections right after the search | Result |
|---|---|---|---|---|
| `ctl_ignore` | The chip takes every start for a refused one, whatever OpenOCD does. | 2 | 0 of 20 | noticed |
| `ctl_swap` | The chip takes the extra reset for a good sign and its absence for a bad one. | 2 | 0 of 20 | noticed |

## What ran on the board before

These runs came before the registration. No number of theirs is used for a claim.

| Folder in `development/` | Began | Verdict of the judge | Right at 2600 kHz without a search | Right at 2600 kHz after a search |
|---|---|---|---|---|
| `dapjfind_dev_c16c4d8b_20261227_1619` | 16:19 | FAIL | 0 of 10 | 10 of 10 |
| `dapjfind_dev_c16c4d8b_20261227_1719` | 17:19 | PASS | 0 of 10 | 10 of 10 |

## What this run does not show

- It does not show that a search is needed. A fixed early setting is enough here, if somebody knows that it is right.
- The setting leaves the rule of IEEE 1149.1 for TDO on purpose. In a chain with other devices, or with a host that reads after the rising edge of TCK, the ordinary program may be the right one.
- One probe firmware and one PC program were used. The search needs a host that behaves differently after a right and a wrong check of the chain.
- The slow rise belongs to this bench. With another wire the ordinary program may work at 1.70 MHz.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.

## How it was done

- The time stamp of the [registration](registration/PREREG_dap_jfind.md) was made at 17:24:45 on 2026-12-27; the bit was loaded at 17:30 and the judge spoke at 17:41 (KST). Run once.
- The files of ARM (`tools/g474/arm/`) are the ones of the release 2.1.2 of CMSIS-DAP, under the Apache License 2.0 (text beside them). Our program around them (`tools/g474/dap_main.c`) passes the commands of the PC on.
- OpenOCD is `xPack Open On-Chip Debugger 0.12.0+dev-02228-ge5888bda3-dirty (2025-10-04-22:42)`, SHA-256 `d2ca5d0f95dc37e138a39ce0606f0983b19d86efa0bfc67a920f3c8b102ccd8f`, from the [xPack release 0.12.0-7](https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v0.12.0-7). It is under the GPL and not copied here.
- The chip's program is [`jtag_tap.pe`](../../docs/jtag_tap.md) with the search and with loops that can change TDO earlier (`tools/jtag_search/jtag_tap_find.pe`). The ordinary program has the pins of TMS and TDO exchanged and is unchanged otherwise.
- The registered plan ran in the simulation before, all 57 rows, verdict PASS. Everything that failed on the way is in the [notes](simulation/notes.txt).
- The judge was tested with copies of simulated raw data in which one thing was wrong: 18 of 18 such mistakes gave FAIL ([list](simulation/bench/jtag_search/sim/judge_controls.txt)).
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)).

## Files

| File | What |
|---|---|
| `starts.csv`, `map.csv` | every start of OpenOCD in the searches with its place and answer; what ARM's code read at each place |
| `registration/` | the registration and its proof; `check.txt`: 39 of 39 files of its table are the ones that ran |
| `run/` | the run: for each row every command to ARM's code with its answer (`dap.log`, in a search `find.log`), what the PC noted (`found.txt`, `map.txt`) and what OpenOCD printed (`openocd.txt`, `find_openocd.txt`); `board.log` is what the FPGA board saw |
| `development/` | what ran on the board before the registration: results and logs, and the SHA-256 of the files used |
| `simulation/` | the verdict of the same plan in the simulation, the simulator and the notes |
| `tools/` | the programs of the probe, the chip and the PC, the plan, the runner and the judge |
| `facts.json` | the numbers of the tables |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/jtag_search/judge_jfind.py tools/jtag_search/plan_jfind.tsv run`. The bit is not copied (`bitstream.sha256`).
