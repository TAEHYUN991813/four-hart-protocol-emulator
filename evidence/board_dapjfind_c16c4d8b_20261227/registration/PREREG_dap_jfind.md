# Registration: a debugger that fails, and works after the chip has searched (JTAG)

Written 2026-12-27 17:24 (KST), before the run. A time stamp (`PREREG_dap_jfind.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

With the program of the repository, `firmware/jtag_tap.pe`, OpenOCD works with the chip at a JTAG clock of 1500 kHz as asked for (really 1.14 MHz) and fails at 2600 kHz (really 1.70 MHz) on this bench: TDO comes too late for the debug probe. Can the chip find by itself when it must change TDO, while OpenOCD does nothing but start again and again? And does the same OpenOCD then work at 2600 kHz, with nothing changed on the PC and in the probe?

## The only evidence that the chip has

At each start OpenOCD sends a reset, a data scan, a reset and an instruction scan, the check scan. It must read 1, 0, 0, 0 in the check scan and then the ones that it sent itself. If it does, it goes on with an ordinary scan. If it does not, it reports an error and sends one more reset. The chip sees this reset, or does not see it. It has no other evidence. Nobody writes to the chip during a search, and nobody tells it the clock or the program that is on the other side.

## How the chip searches

IEEE 1149.1 lets TDO change after the falling edge of TCK. A host cannot see when TDO changes, as long as each bit is there when it reads it. The chip uses this freedom: it can put a bit out up to a whole high phase of TCK earlier than the standard has it. A place is the number of ticks (40 ns) from a falling edge of TCK to the change of TDO that belongs to the next one.

- The chip measures the low phase and the period of TCK during the first reset. It begins 160 ns before the rising edge of TCK at which the next bit is due. With the slow rise of this bench that is too late. On a faster wire OpenOCD could accept this first place, and then it would count as the late end.
- At each start of OpenOCD the check scan has one place. After each start the chip goes one place earlier. The first place that OpenOCD accepts is the **late end**. The chip goes on until OpenOCD refuses again. The last accepted place is the **early end**. There TDO loses a bit before the probe has read it.
- Then all scans get the middle of the two ends. If that is earlier than the program can be, it is as early as it can.
- During the search all other scans are as early as the program can be. Otherwise OpenOCD would already fail in the data scan, and the check scan could not say anything.

The program is `jtag_search/jtag_tap_find.pe` (511 words, one hart): `firmware/jtag_tap.pe` (268 words) with this search and with loops that can change TDO earlier.

## The truth, measured on the partner's side

In the rows map1 and map2 no search runs. We set the place by hand, one after the other, and ARM's code sends OpenOCD's own commands: reset, data scan, reset, check scan. What it reads is the truth: 20 tests at each place, clock and row. So the two ends are known from ARM's code, with places that the chip did not choose.

## The two sides

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The partner is ARM's CMSIS-DAP firmware on an STM32G474 and OpenOCD in the release of the xPack project, as in `PREREG_dap.md`, with the same program in the microcontroller. No line of either is changed.

## The run

`PLAN=jtag_search/plan_jfind.tsv DAP_GO=1 bash jtag_search/run_jfind.sh`, once. Each row begins with the program loaded and started afresh, so no row knows the result of another one. The 54 blocks between the maps and the long list run in an order that a hash gives (`jtag_search/make_jplans.py`). In each block OpenOCD connects 10 times and exchanges two values with the chip each time, and ARM's code makes 100 scans of a random list.

| Rows | Program | Blocks |
|---|---|---|
| map1, map2 | the truth, before and after everything else | - |
| plain | `jtag_tap.pe`, no search | 10 at 2600 kHz, 10 at 1500 kHz |
| find | the search, then the connections | 10 at 2600 kHz, 10 at 1500 kHz |
| fixed | the program of the search with the search switched off and TDO as early as it can be | 5 at 2600 kHz, 5 at 1500 kHz |
| ctl_swap | the search with one planted mistake: the two answers are exchanged | 2 at 2600 kHz |
| ctl_ignore | the search with one planted mistake: every answer counts as a refusal | 2 at 2600 kHz |
| long | the search, then a long random list | 100,000 at 2600 kHz |

**Each row runs once and is judged once.** No row is run again because of its result. If a tool fails (a cable, the debugger of the microcontroller, the network of the board), the whole run is started again once, and both attempts are kept and told. A search that ends wrong is not a tool that fails.

## What counts as right

`jtag_search/judge_jfind.py` makes the verdict from the raw records alone. A connection is right by the rules of `PREREG_dap.md`: no complaint of OpenOCD, the right IDCODE and register lengths, the right bits through BYPASS, and both values exchanged.

- **map1, map2**: at each clock the places that ARM's code reads right have no gap, both ends can be seen, and the two rows agree to one place.
- **find**: every search ends by itself within 70 starts of OpenOCD. The last place of a search is one that OpenOCD refused, so the early end is found and is not only the earliest place of the program. Both ends lie at most 2 places (80 ns) from the ends that ARM's code saw. In every start the chip's note, OpenOCD's own message and the raw record say the same. After the search every connection and every answer to ARM's code is right.
- **plain**: at 1500 kHz everything is right. At 2600 kHz at most 10 of 100 connections are right. If more are right, the statement "it fails" is wrong for this bench, and the run says so.
- **ctl_swap, ctl_ignore**: after the search no connection of OpenOCD is right, and fewer than half of the answers to ARM's code. A few can be right: a short command in which no bit changes from 0 to 1 is read right at any time.
- **long**: every answer is right.
- **fixed**: told, without a claim. We expect that it works too.

## What was measured before

**The plain program at 2600 kHz.** In the development run of the first test (2026-12-27 12:47, `PREREG_dap.md`) OpenOCD connected three times at this clock, and it was wrong each time: it took the first 1 behind the IDCODE for a second device. That is all that was known on the bench when this test was planned.

**The slow rise of TDO.** In the raw record of the same run ARM's code read 4,428 of the 4,523 bits wrong that change from 0 to 1, and none of the 16,737 others. We tried delays of 60 to 200 ns for a 1 that the chip drives, and with 120.5 ns the simulation reads about as many of these bits right (91 to 95) as the bench (95). The simulation of this test uses that number. It was fixed before this search was planned.

**A place that is too early** was tried in the simulation first, by hand, with the unchanged OpenOCD. It reports "IR capture error; saw 0x00 not 0x01" and sends the extra reset, as it does for a place that is too late. So the check scan has two ends, and one kind of answer for both.

**The registered plan ran in co-simulation before**, with the same programs, scripts and OpenOCD (2026-12-27 16:34 to 16:48, `jtag_search/sim/main`). At 2600 kHz the plain program had 0 of 100 connections right, and after a search 100 of 100 were right. At 1500 kHz all were right with both. ARM's code reads right at the places 4 to 14 at 2600 kHz and 8 to 25 at 1500 kHz. The 21 searches took 14 to 23 starts, ended at most one place away from that, and each one ended with a refusal. All scans of the long list were right. This is the second simulation, with the program as it is now; the first one, with the program before the change below, passed too.

**One rule was changed after the first simulation.** The judge wanted no right answer at all from ARM's code after a search with a planted mistake. In the simulation 3 of 32 were right. In these short commands no bit that we compare changes from 0 to 1, so the slow rise does not matter. The rule is now: fewer than half.

**Other wires.** In the simulation we also gave the 1 other delays. With 60 ns the plain program works at 2600 kHz, and with 0 ns it did so with the program before the change. With 90, 160, 200 and 250 ns it fails, and the search finds its two ends each time. The late end of the search moves from place 15 to place 10, and the early end stays at 4. So the slow rise makes the plain program fail there, and the search follows it.

**The limit of 2 places** was in the judge before the simulations of the two plans. The chip looks at TCK once in 40 ns, so by itself a search can miss the end by one place. One more place is left for the bench, where the wires and the moment of the reading are not quite constant.

**The judge was tested too.** In copies of the simulated raw data we planted one mistake at a time, for example an end 3 places away, another setting, one start of OpenOCD left out, a write to the chip during a search, or another program than the plan has. 18 of 18 gave FAIL (`jtag_search/sim/judge_controls.txt`).

**The first development run on the board failed** (2026-12-27 16:19, folder `dapjfind_dev_c16c4d8b_20261227_1619`). At 2600 kHz the plain program had 0 of 10 connections right and after a search 10 of 10 were right, but the early end could not be told. The search program could go to place 2 at the earliest. In the simulation this place was always read wrong; on the board ARM's code read it right in 7 of 20 tests. One of the three searches at 2600 kHz stopped there without a refusal. We changed the program so that it can go to place 1, and the maps begin there. The judge got one more rule: the last place of a search must be a refused one. No limit was changed. At 1500 kHz that run was right in every point.

**The second development run on the board passed** (2026-12-27 17:19, folder `dapjfind_dev_c16c4d8b_20261227_1719`, 18 rows, no rule changed after it). At 2600 kHz the plain program had 0 of 10 connections right, and after a search 10 of 10 were right. ARM's code read place 1 wrong in 20 of 20 tests, and place 2 right in 11 of 20, so the early end is on the map now. All six searches ended with a refusal and at the same places as ARM's ends: 2 and 15 at 2600 kHz, 6 and 26 at 1500 kHz. In the simulation the ends are 4 and 14, and 8 and 25. On the board the early ends lie two places earlier and the late ends one place later, and we have not measured why. The fixed program was right at both clocks too.

**Why 2 places are enough, by calculation.** With one setting the change is spread over 40 ns, one place, because the chip looks at TCK once in 40 ns. So one place at each end is read right only sometimes, and the search and the map can fall on different sides of it: one place. If the wires or the moment of the reading move a little, two neighbouring places can be of this kind: two places.

No number of the development run is used for a claim.

## What the run does not show

- That a search is needed. Somebody who knows how the probe reads can choose the place by hand; the fixed program is such a choice. The search does without this knowledge.
- That the standard is kept. The setting that the chip finds leaves the rule for TDO on purpose. A chain with other devices, or a host that reads after the rising edge of TCK, could need the ordinary program.
- One probe firmware and one PC program. The search needs a host that behaves differently after a right and a wrong check scan.
- The slow rise belongs to this bench: the line of TDO has a resistor of 220 ohm and three pins of the microcontroller on it, and a 1 arrives about 120 ns later than a 0. With another wire the plain program may work at 2600 kHz.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.

## The files

| File | SHA-256 |
|---|---|
| jtag_search/plan_jfind.tsv | `ef31526b5558c7d4dab24349473b9b424395b5637cc923a3c38802b37c3fc1b1` |
| jtag_search/run_jfind.sh | `b68552dff7f1799647c5a9db721788ef7a7da4c0e9232612b723d3b33c927ccb` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| openocd | `d2ca5d0f95dc37e138a39ce0606f0983b19d86efa0bfc67a920f3c8b102ccd8f` |
| judge_dap.py | `44cf9345e92c11dc62e98e3306012161ea13b50b6987d95cd69e896b27d7f92b` |
| chip/images_dap.json | `8e769f64d138df5ced8152f5ea16bac54f510bb97ff6b8f1b3570a8442c2bc8a` |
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
| jtag_search/bug_ignore.pe | `53f4d642b16f3771c912c76034e0e13cf7a442cc2df9cbda601837f89f524ce6` |
| jtag_search/bug_swap.pe | `3ad3892ed8cc193b740bd18e1aa7dd66dd2d8cc017380e1808e5db2ef3a13931` |
| jtag_search/images_jfind.json | `1d3fee9e030c2ab3743c2b2287d2583b7f3fa656e228ddd3e5c3bdea348b95aa` |
| jtag_search/jfind_board.py | `abd913c605396aef0ac19810dbdea43601785e9ed5678f117557558825bdce43` |
| jtag_search/jfind_run.py | `d9ce339117e5a8d1ae0c161092c880307f2e994794a01f90a22fccaad3a3dc4d` |
| jtag_search/jtag_tap_find.pe | `46953addbb34c521e2d48435f7baf2d33b7c84be0139fb6f4f2b1951bdb41e02` |
| jtag_search/judge_jfind.py | `e8ba97bfd4b20ea27aefff2f3f9c392252c8c6bc9f9589f9934ebd7e2ffd0398` |
| jtag_search/make_jfind.py | `03e14a672bd3581cf30b1b1744b74d4f1dc68fd4dabd5a5dda5950f928ec6922` |
| jtag_search/make_jplans.py | `4807603e371404406b52ab954cae7fae7d53b3a498df3573f03f5ad18afcdcdf` |
| jtag_search/make_prereg_jfind.py | `0e9ee45f99b42477d36b27c15b78252fc07d33c2c46257f3509827de6fa722eb` |
| pc/bench.py | `181f466fe77d18c14bc3c3fa818f5869b0e96b8c38fb5b8f278d787c6fd34d36` |
| pc/dap_bridge.py | `3ff9b7e042fe79d2847fb8fe5b2b6c1b0cd6f7cb99f0345ba17002d9dc45ca32` |
| pc/dap_lists.py | `c630813c6a5402c589d45bd54bb8f2e5e437c0116acb5d85b9dcd2f26b59c8d7` |
| pc/dap_run.py | `f3cf61e6be8d8f7aa7d56bdefb1c923dcdc1b5c9fa234f3ef0b0c38bbb6eead8` |
| pc/jtag.cfg | `e08638715a5c7c8df55f6a5deb023e52226afa0d20129b8606ecd31671a756f5` |
| pc/jtag_row.tcl | `4f29e8f805f3e4ad4b36495fef1714f9e4289e70262c84eb44e6e0baa4213951` |
| search/find_bench.py | `33c37b2245d734d449417b957a50121fc9c1b366df217b7e68fa9af376aa94ac` |
