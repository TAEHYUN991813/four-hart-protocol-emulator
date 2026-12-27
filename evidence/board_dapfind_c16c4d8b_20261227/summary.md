# board_dapfind_c16c4d8b_20261227

**The chip found out by itself when a debug probe reads its reply, in 300 of 300 searches. No result was more than 59 ns away from the moments that the probe measured on its own side.** The probe runs ARM's code and the PC runs OpenOCD, both unchanged. The chip was the submitted design in an FPGA, not silicon.

## What this is about

A debugger on a PC reaches a microcontroller through a probe, over two wires (SWD). The probe drives the clock, SWCLK. The other wire, SWDIO, carries the data both ways. When the microcontroller replies, the probe looks at SWDIO once in every clock cycle. A reply that changes too close to that moment is read wrong, and the side that replies cannot see the moment on the wires.

Here the chip plays the microcontroller. It finds the moment by trying:

![The chip's data wire over two clock cycles, for seven replies. The probe must read 1 at the first red line and 0 at the second. In the first tries the wire falls before the first reading, and OpenOCD asks again. When it falls just behind that reading, OpenOCD goes on: this is the early end. Then the wire falls after the second reading and moves earlier, until OpenOCD goes on again: the late end. From then on the chip changes its data in the middle.](swd_search.png)

*The reply begins with 1, 0. The chip moves the fall between the two bits until OpenOCD goes on. The picture shows fewer tries than a search needs, and it is not to scale.*

**The chip's only evidence is what OpenOCD does next.** Its first question is a read of the identification number, DPIDR. After a wrong reply it resets the line and asks again. After a right one it goes on with a write to the register ABORT. OpenOCD does this with every microcontroller; nothing was added for this test.

**Nobody tells the chip the clock.** A hash chose one of three clocks for every search, and the chip got the same eight bytes from us before each one. It sees SWCLK on its wire, and it takes the length of a low phase to know where to begin. Its first try fell 128 to 219 ns before the probe's first reading. From there it needed 7 to 11 refused replies to the early end.

**The probe measured the true moments by itself.** ARM's source shows only the order of the steps for a bit: clock low, wait, read, clock high (`SW_READ_BIT` in `tools/g474/arm/SW_DP.c`). In the rows `moment1` and `moment2` the chip was silent. A timer of the probe's microcontroller pulled SWDIO low, 6.94 ns later each time, while ARM's code read. What that code returned told whether a bit was read before or after the fall. A second timer noted the time from the fall of SWCLK to the fall of SWDIO, there and in every try of the searches.

**What counts.** The rows, their amounts and the rules were [registered](registration/PREREG_dap_find.md) before the run. The judge says `FIND_JUDGE PASS`; the verdict of the run is **PASS**.

## What was counted

| Clock asked for, kHz | Real clock, kHz | Searches right | The probe reads the first bit, ns after SWCLK falls | The chip's early end against it, ns | The probe reads the second bit, ns after SWCLK falls | The chip's late end against it, ns | Replies refused on the way |
|---|---|---|---|---|---|---|---|
| 300 | 282 | 113 of 113 | 1,649 | -11 to +29 | 1,649 | -31 to +9 | 2,003 |
| 600 | 532 | 93 of 93 | 816 | -18 to +22 | 816 | -18 to +2 | 1,674 |
| 1000 | 825 | 94 of 94 | 483 | -5 to +35 | 483 | -25 to +15 | 1,733 |

- A search was right only if both ends were at most 60 ns (three steps of the chip) from the readings by the chip's own numbers, and at most 66 ns by the notes of the probe's timer, which counts whole clocks of 7 ns. The second limit was 60 ns too until the development run showed 59; we then calculated it from the steps of the chip and of the timer and wrote the change into the [registration](registration/PREREG_dap_find.md) before the run. The run did not need it: 59 ns was the largest. Plus means later than the reading, minus means earlier.
- The chip counts its places from the moment at which it sees SWCLK fall. The way through the chip and the wires takes 218 ns: the mean of 6,010 falls that the timer noted. This number was added to the chip's places. The readings of the probe were not used for it.
- Without that number, from the timer's notes of the two replies that OpenOCD took, the ends lie this far from the readings: at 300 kHz -3 to +52 ns and -52 to +3 ns; at 600 kHz -3 to +45 ns and -38 to +3 ns; at 1000 kHz +3 to +59 ns and -45 to -3 ns.
- At the end of a search the chip computed its reply time from the two ends. With it OpenOCD had to write 64 bytes into the chip and read them back right.
- Every try of every search is in [tries.csv](tries.csv).

## The controls

| Row | What was wrong on purpose | Searches | Had to be judged wrong | Were judged wrong | Result |
|---|---|---|---|---|---|
| `ctl_no_search` | The chip takes every reply for a good one, so it does not search. | 20 | 20 | 20 | noticed |
| `ctl_polarity` | The chip takes a refused reply for a good one, and a good one for a refused one. | 20 | 20 | 20 | noticed |
| `ctl_frozen` | The PC leaves the clock at 300 kHz, whatever the list says. Where the list has another clock, the chip's result must not fit it. | 20 | 13 | 13 | noticed |

## What ran on the board before

These runs came before the registration. No number of theirs is used for a claim.

| Folder in `development/` | Began | Rows as they must be | Searches right | Largest distance, ns |
|---|---|---|---|---|
| `dapfind_dev_c16c4d8b_20261227_1614` | 16:14 | 4 of 4 | 12 of 12 | 59 |

## What this run does not show

- One probe firmware and one PC program were used. The search needs a host that asks again after a wrong reply and does something else after a right one.
- Only the change from 1 to 0 was moved. On this bench a change from 0 to 1 takes about 120 ns longer.
- The first try fell at most 219 ns before the reading. A probe that reads still earlier in the low phase would need another place to begin.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/PREREG_dap_find.md). Its time stamp was made at 16:21:48 on 2026-12-27; the bit was loaded at 16:54 and the judge spoke at 17:00 (KST). Run once.
- The files of ARM (`tools/g474/arm/`) are the ones of the release 2.1.2 of CMSIS-DAP, under the Apache License 2.0 (text beside them). Our program around them (`tools/search/g474/find_main.c`) passes the commands of the PC on and sets the two timers.
- OpenOCD is `xPack Open On-Chip Debugger 0.12.0+dev-02228-ge5888bda3-dirty (2025-10-04-22:42)`, SHA-256 `d2ca5d0f95dc37e138a39ce0606f0983b19d86efa0bfc67a920f3c8b102ccd8f`, from the [xPack release 0.12.0-7](https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v0.12.0-7). It is under the GPL and not copied here.
- The chip's program is [`swd_target_gen.pe`](../../docs/swd.md) with the search added (`tools/search/swd_target_find.pe`).
- The registered plan ran in the simulation before: 300 searches, the largest distance 52 ns, verdict PASS. Everything that failed on the way is in the [notes](simulation/notes.txt).
- The judge was tested with copies of simulated raw data in which one value was wrong: 12 of 12 such mistakes gave FAIL ([list](simulation/bench/search/sim/judge_controls.txt)).
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)).

## Files

| File | What |
|---|---|
| `tries.csv` | every try of the searches: place of the fall, time noted by the probe's timer, what ARM's code answered |
| `registration/` | the registration and its proof; `check.txt`: 39 of 39 files of its table are the ones that ran |
| `run/` | the run: for each row every command to ARM's code with its answer (`dap.log`), the sweeps (`moment.txt`), what the PC noted (`found.txt`), what OpenOCD printed (`openocd.txt`), what the FPGA board saw (`board.log`) |
| `development/` | what ran on the board before the registration: results and logs, and the SHA-256 of the files used |
| `simulation/` | the verdict of the same plan in the simulation, the simulator and the notes |
| `tools/` | the programs of the probe, the chip and the PC, the plan, the runner and the judge |
| `facts.json` | the numbers of the table |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/search/judge_find.py tools/search/plan_find.tsv run`. The bit is not copied (`bitstream.sha256`).
