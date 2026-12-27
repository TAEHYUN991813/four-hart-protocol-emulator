# Registration: the chip finds by itself when a debug probe reads its reply (SWD)

Written 2026-12-27 16:21 (KST), before the run. A time stamp (`PREREG_dap_find.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A debugger reads each bit of a target's reply at one moment of its clock, and it does not say when. Can the chip, as the target, find this moment by itself, while a debugger that is not ours does nothing but connect? And is it the moment at which the debugger really reads?

## The only evidence that the chip has

The debugger's first question is a read of the register DPIDR. The reply begins with the three bits 1, 0, 0, so SWDIO falls once in them. The debugger takes the reply only if this fall lies between its reading of the first bit and its reading of the second.

The chip sees what the host does next. If OpenOCD did not get a right reply, it resets the line and asks for DPIDR again, for half a second, without an error. If the reply was right, its next request is a write to the register ABORT. The chip has no other evidence. It gets the same eight bytes from us before every search, and nobody tells it the clock.

## How the chip searches

- **The early end**: the fall comes too early at first, before the first bit is read. After each refused reply the chip makes it 20 ns later, until the host takes the reply.
- **The late end**: at the next start of OpenOCD the fall comes too late at first, after the second bit is read. After each refused reply the chip makes it 20 ns earlier, until the host takes the reply.

To know where to begin, the chip measures the low phase of SWCLK during the line reset, on the wire. The early search starts 20 steps before the end of the low phase as the chip counts it. In the simulation the first fall comes 200 to 280 ns before the reading on the wire, because a change of the chip needs about 180 ns to get there. The late search starts 8 steps behind the early end.

From then on the chip changes each bit of its replies half a period away from both ends. It counts places in steps of 20 ns from the moment at which it sees SWCLK fall. The program is `search/swd_target_find.pe` (337 words, one hart): `firmware/swd_target_gen.pe` of the repository with this search added.

## The truth, measured on the partner's side

ARM's source shows the order of the steps for one bit: clock low, wait, read, clock high (`SW_READ_BIT` in `g474/arm/SW_DP.c`). It does not show the time. So the microcontroller measures by itself when ARM's code reads. In these rows the chip runs a program that halts at once and drives no wire. A timer of the microcontroller pulls SWDIO low, one of its clocks (6.94 ns) later from one read of DPIDR to the next, and ARM's unchanged function `SWD_Transfer` reads the wire. What it returns says whether each of the two bits was read before or after the fall.

A second timer notes the time from the fall of SWCLK to the fall of SWDIO. Both edges are taken at pins on the same two wires. In the searches the same timer notes the same time for every reply of the chip. So both sides of the comparison are on one clock, and no number is fitted to the truth.

One constant turns the chip's places into times on the wire: the delay through the chip and the wires. It is the mean of (noted time - 20 ns x place) over all falls of the searches. The truth is not used for it.

## The setting that moves the moment

The moment depends on the clock that OpenOCD asks for: 300, 600 or 1000 kHz. For search number k of a row the clock is chosen by a hash, SHA-256 of "seed row k". The seeds are in `search/plan_find.tsv`.

## The two sides

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The partner is ARM's CMSIS-DAP firmware on an STM32G474 and OpenOCD in the release of the xPack project, as in `PREREG_dap.md`. No line of either is changed. Our program around ARM's files (`search/g474/find_main.c`) is the one of that registration with the two timers added. The wires are the same too. SWCLK is on the third wire.

## The run

`PLAN=search/plan_find.tsv DAP_GO=1 bash search/run_find.sh`, once.

| Row | What happens |
|---|---|
| moment1 | The microcontroller measures the two moments without the chip: 10 sweeps at each clock, 97 falls around each of the two readings, 1940 reads of DPIDR at each clock. |
| find1 to find3 | 100 searches each, 300 in all: 113 at 300 kHz, 93 at 600 kHz, 94 at 1000 kHz. In each one OpenOCD is started until the chip has both ends (12 times at most). At each start it connects, writes 64 bytes and reads them back. |
| ctl_no_search | A copy of the program with one planted mistake: every reply counts as taken. 20 searches. |
| ctl_polarity | A copy in which the two answers are exchanged: a taken reply counts as refused, a refused one as taken. 20 searches. |
| ctl_frozen | The right program, but the PC leaves the clock at 300 kHz, whatever the list says. 20 searches; the list has another clock in 13 of them. |
| moment2 | As moment1, after all searches. |

**Each row runs once and is judged once.** No row is run again because of its result, and one wrong search fails its row and the run. If a tool fails (a cable, the debugger of the microcontroller, the network of the board), the whole run is started again once, and both attempts are kept and told. A wrong search is not a tool failure: it stays a failure and is told as one.

## What counts as right

`search/judge_find.py` makes the verdict from the raw records alone.

- **moment1 and moment2**, all sweeps of both rows together: at each clock and for each of the two readings, the latest fall that ARM's code read as fallen and the earliest one that it did not lie at most 2 clocks (14 ns) apart.
- **find1 to find3**: every search ends. Both ends lie at most 3 steps (60 ns) from ARM's two readings at the clock of the list by the chip's own numbers, and at most 9.5 clocks (66 ns) by the timer's notes of the two replies that the host took. The chip counted as many refused replies as the raw record holds. The last start of OpenOCD connects and reads the 64 bytes back right, with the reply time that the chip computed from its two ends. OpenOCD asked for the clock of the list, and the chip got the same bytes before every search.
- **ctl_no_search and ctl_polarity**: every search is judged wrong.
- **ctl_frozen**: the 13 searches with another clock in the list are judged wrong, and the other 7 right.

A distance of a step or two is expected. The chip samples SWCLK every 20 ns, so the fall moves by about a step from one reply to the next. Near an end some replies are taken and some are not, and the chip stops at the first one that is taken.

## What was measured before

**The plan ran in co-simulation before.** The submitted RTL ran together with the machine code of the microcontroller's program, which holds ARM's files, and with the real OpenOCD. The registered plan gave 300 of 300 searches right, the largest distance 52 ns, and all three controls were noticed (`search/sim/main`). The simulation is about 400 times slower than the board. OpenOCD counts its half second in real time, so for this simulation its clock ran 12 times slower (`search/sim/slow_clock.c`). A first attempt without this was stopped after 14 minutes: at 300 kHz a start of OpenOCD held only two tries, and one search did not end.

**The limits.** The limit was 60 ns for everything before the development run, that run showed 59 ns, and this is the calculation behind the new one for the timer's notes. Take the early end. The refused reply before it fell in front of the reading. The next one is moved by one step, 20 ns, and the chip looks at SWCLK once in 40 ns, so it falls less than 60 ns behind the reading. The delay through the chip and the wires is in both replies and drops out. 60 ns are 8.64 clocks of the timer. The timer notes whole clocks, and its note and ARM's reading of the same fall can differ by one clock: in the development run one fall that was noted half a clock behind the reading was still read as fallen, and one that was noted half a clock in front of it was not. The reading lies half a clock from the nearest whole one. So the largest note of a right search is 9.5 clocks, 66 ns. For the late end the same holds the other way round. In the chip's own numbers one constant stands for the mean delay, the spread counts with its half, 20 ns, and the calculation stays below 60 ns. This limit of 3 steps is as it was before the simulations.

**A first version of this test was given up.** It took the two ends to compare with from the chip's own output, and its judge failed it in the simulation at 1000 kHz. Now the truth comes from the partner's side.

**The judge was tested too.** In copies of the simulated raw data we planted one mistake at a time, for example an end 4 steps away, another clock, other start bytes, or a missing search. 12 of 12 gave FAIL (`search/sim/judge_controls.txt`).

**The development run on the board** (2026-12-27, folder `dapfind_dev_c16c4d8b_20261227_1614`, 6 rows) passed with the old limit: 12 of 12 searches right, all three controls noticed. The largest distance was 59 ns, in a note of the timer for an early end at 1000 kHz. By the chip's own numbers the largest was 35 ns.

No number of the development run is used for a claim.

## What the run does not show

- One probe firmware and one PC program. The search needs a host that asks again after a wrong reply, without giving up, and goes on in another way after a right one.
- One edge: the change from 1 to 0. On this bench a change from 0 to 1 takes about 120 ns longer.
- The place where the search begins fits probes that read late in the low phase of SWCLK. A probe that reads more than about 200 ns earlier than this one would need another place.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.

## The files

| File | SHA-256 |
|---|---|
| search/plan_find.tsv | `83053ace4e092ed3390f419f5b714097bd2d6b04889e7a9651911a765e8d52ef` |
| search/run_find.sh | `5aeb281816e695523386c1a3b7bc40d12a0509b8834d96722843534e21f8e32c` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| openocd | `d2ca5d0f95dc37e138a39ce0606f0983b19d86efa0bfc67a920f3c8b102ccd8f` |
| judge_dap.py | `44cf9345e92c11dc62e98e3306012161ea13b50b6987d95cd69e896b27d7f92b` |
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
| g474/build/g474_uart_scope3_unit_flash.bin | `cfd1f8c298e74bcb6aee80288dd8299d247bf073d0f0306e59ee19bf0f32eb2c` |
| g474/g474_flash.ld | `24093e56a82ca679d9864f63005f5ebd30004e80b5e21bbe1ec845a838790dbe` |
| g474/startup.c | `ea0e16e2a5e2227377d7d5051780ac8064a04dc06b71138d36da0ad82957fbba` |
| pc/bench.py | `181f466fe77d18c14bc3c3fa818f5869b0e96b8c38fb5b8f278d787c6fd34d36` |
| pc/dap_bridge.py | `3ff9b7e042fe79d2847fb8fe5b2b6c1b0cd6f7cb99f0345ba17002d9dc45ca32` |
| pc/dap_lists.py | `c630813c6a5402c589d45bd54bb8f2e5e437c0116acb5d85b9dcd2f26b59c8d7` |
| pc/dap_run.py | `f3cf61e6be8d8f7aa7d56bdefb1c923dcdc1b5c9fa234f3ef0b0c38bbb6eead8` |
| pc/swd.cfg | `30da9d8c27158de84173cddaa39f096fedf7a36a598ec520d777b6b57aae5d7c` |
| pc/swd_row.tcl | `a72826ccfe02c2bf018baed563262663007d8f1a5c1688628b62773a9f311b1e` |
| search/bug_no_search.pe | `17c1de543760ffac65c84e959b0337db19a5f675a61d982d3329506dedc78f79` |
| search/bug_polarity.pe | `d7807bdf49fec8cdc6040a11d1a9c61ebf84e9d22302ac955d70fa0308e9559b` |
| search/find_bench.py | `33c37b2245d734d449417b957a50121fc9c1b366df217b7e68fa9af376aa94ac` |
| search/find_board.py | `c38bf3aa3854bf3de15d6b50e7f0c8c287a4d2affb481d30e495b850055dfe17` |
| search/find_run.py | `14025376ecd9b77811468204e2785bc5a458034e274b175e89d1cd351b48fa8a` |
| search/g474/build.sh | `edbef5e5dcd2d55be84bd1044407eed2d9f2a4518ac39893cbcf4f332fd69a89` |
| search/g474/build/dapfind_flash.bin | `deaac1cfe386accd14837ada7ceff0fed5b531a010512fe4232f86271635ce02` |
| search/g474/find_main.c | `2ff8bb5cecb51fb934e107080d52b04792b5dec997733a3340ff96034a7c760d` |
| search/images_find.json | `445996dd5910324133a8c8c847c519f8eb926f71e74a3568017b7ec5394edf93` |
| search/judge_find.py | `65c426e451b9d4bbe86aaac9bb263b644352b8b1a7790bba27917aea0da67876` |
| search/make_find.py | `2c4f46e953cddefa885643a5d7b1e73bc23aea6f44b87dc67639c7022d5ed02a` |
| search/make_plans_find.py | `0538d41f77782184f96e691d5610c0ed869e993c396cebd82886912c2715127b` |
| search/make_prereg_find.py | `fc76e165967aa86588745b23360dba24c0353840e8debe79928afbdf88207884` |
| search/silent.pe | `96c0fb688e154d4d44d5ed3a6938604778d14419dd5568550d04db45761e1ef0` |
| search/swd_target_find.pe | `18f51a12a129f6dee7751776e58c0a39fdc4cef95e8d097b1321c70aa722c651` |
