<!-- 원인 시험(cause) 보드 실행 2026-12-26 20:50 의 결과: 기대(EXPECTED_cause.md)와 나온 값의 대조, 어긋난 것, 보인 것과 보이지 못한 것 -->
# Why does S0 fall now and then? The result

Run of 2026-12-26 20:50, folder `g474_cause_dev_c16c4d8b_20261226_2050`. The expectations were written before the run (EXPECTED_cause.md, unchanged). The lines are from `run_main/cause.txt`; "…" marks what is left out.

| Row | Expected | Line in the file | |
|---|---|---|---|
| FOUND | jtag | `FOUND mode=jtag … reads=10 ok=0` | right |
| T1 rnd | swd, 10 of 10 | `SUM T1 rnd streams=10 jtag_before=10 swd_after=10` | right |
| T1 avoid, T1 ones | jtag, 10 of 10 | `swd_after=0`, `swd_after=0` | right |
| VTH | two levels, between about 1 and 1.8 V | `hi_ok=0 hi_fail=2740 lo_ok=0 lo_fail=240 … end_ok=0` | no value (2) |
| NOISE, S3 free | few edges or none | `s1=quiet … zero=0 sum=198 max=15 sat=0`, `s1=busy … sat=20` | wrong (1) |
| NOISE, 7 levels | edges between the VTH levels, more with S1 busy | quiet: edges up to 1500 mV, `zero=99` of 100 at 1650; busy: `sat=100` at every level | partly |
| T2 swd, after a line reset | errors where NOISE (busy) has edges | `events=144` free, 56 at 900 mV, 121 at 1050, 8 at 1200, 0 at 1300 to 1650 | partly (5) |
| T2 jtag, after a line reset | no errors | `events=0` at every level, 55,898 bursts | right |
| T2 jtag, plain echo | ends in swd where edges are many | swd: free, 900, 1050, 1200 mV; jtag: 1300 to 1650 | partly |
| T2, S3 free | few errors or none | plain echo: `events=0`; after a line reset: `events=144` | partly |
| LOW, chip released, chip sends 1 | 450 to 520 mV, near 850 mV | `s0=460`, `s0=856` | right |
| T3 | long runs between 600 and 1000 mV | `longest run in 600 to 1000: 336 samples = 205.3 us` | right (4) |
| END_MODE | jtag | `END_MODE jtag` | right |

The rule written before the run is met: errors in T2 swd, none in T2 jtag after a line reset, and the level 0.85 V in LOW and T3.

**What was different, and what the numbers mean**

1. *S3 free, S1 busy.* In all 20 trials the F446 saw 33 edges or more, the most we can count. Most likely S1 couples into the free S3: in the six records S3 moved between 0.60 and 1.36 V while characters ran (two of 2,622 samples were higher, 1.52 and 1.60 V).
2. *VTH.* With a clock made by the DAC the F446 never answered, not even at the full swing (0.24 to 2.74 V). We do not know why. A guess: the DAC is slow, and a slow edge counts as several (point 3).
3. *What NOISE counts.* We stop a read at its first data bit, let S3 go for 5 ms (S3 free: 500 ms) and read the other 33 bits. Their shift is the number of edges in between. `zero`: trials without an edge. `sum`: all edges added. `sat`: trials with 33 or more, not in `sum`. The quiet count is not a rate: 8 edges a trial in 5 ms, 10 in 500 ms. So they come while S3 falls, right after we let it go.
4. *Why 200 us.* After the first wrong character our program stops sending, so S1 rests and the clock edges stop. The F446 holds its bit until the next edge, so a 0 stays on S0 until the record ends (all six: from about 1204 us to 1407 us, the end). While S1 was busy, the longest run was 6.1 us.
5. *T2 swd, 1300 to 1650 mV.* These zeros say nothing: the F446 had left SWD mode in the plain echo before, and our bursts did not switch it back. A fault of the kit.

**The missing byte in spic_m1_500 (16:16).** This cause does not explain it. There the chip drives the clock on S1 and the data on S0, and S3 is not used. The F446 could only change bits on S0, but one byte is missing and none is wrong (`xfers=1999 partial=1 rx_bytes=31999 rx_bad=0`). Most likely our receiver program dropped the last byte: it gives up after 3 ms without a byte once all answer bits are used (g474_spic_unit.c, lines 76 and 220), and Linux on the board sometimes pauses longer. On an emulator it loses exactly one byte when a pause of 4.5 ms comes right before the last byte. Where the pause was on the board was not recorded.

**In two sentences.** The test showed that the F446 can make such errors on these wires while nobody drives S3: it goes into SWD mode by itself, noise clocks it, and it can hold S0 at 0.86 V while the chip sends a 1. It did not show that this happened in the 8-hour run, because no voltage was recorded there.
