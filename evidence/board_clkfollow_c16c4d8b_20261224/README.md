# board_clkfollow_c16c4d8b_20261224

The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, not a chip) running `firmware/clkfollow_tx.pe` (only `REF` = P2 and `OUT` = P1 changed) reads the period of a reference pulse train with `pelper`, loads it into its tick generator and answers at that period after the reference stops. The host is an STM32G474 running our own firmware: TIM2 sends 65 rising edges, TIM3 captures the 64 answer edges; it prints raw counts and judges nothing. Every step below was registered and stamped before it ran (`registration/`).

## At a glance

- **Every period from 37 to 3500 clocks, with the present firmware (ADD3): `CF_ADD3 AGREES sweep AGREES; near bursts inside 1140 of 1140; first firmware outside after a step of (9, 13, 17) ticks 360 of 360`** (`fix_add3/`). "First firmware" is the version of the registered run, used here as the control.
- The registered run (ADD1): `CF_JUDGE AGREES` (main ok 144 outside_or_wrong 0 unreadable 0; ctl judged 34 exceeded 34); stricter check `CF_STRICT PASS main ok 144 outside_or_wrong 0; ctl judged 34 exceeded 34 (last rising and last falling edge)` (`run/`).

The sections follow the order of the work: the registered run, then every period.

## 1. Registered run (ADD1): `CF_JUDGE AGREES`

Registered in `registration/PREREG_board_clkfollow.md` and its addendum `registration/PREREG_board_clkfollow_ADD1.md`. The addendum changed the G474 program (`tools/g474_add1/main_clkfollow.c`) and added a stricter check, before the measurement had begun; the registered judge, the bound and the images did not change.

In this run neighbouring bursts differ by 352 clocks or more, because this version of the chip's firmware does not start the period estimate anew before each burst (section 2).

**`CF_JUDGE AGREES`** (main ok 144 outside_or_wrong 0 unreadable 0; ctl judged 34 exceeded 34). Stricter check of ADD1 (each edge against the first edge of its own direction, no A_RF allowance): **`CF_STRICT PASS main ok 144 outside_or_wrong 0; ctl judged 34 exceeded 34 (last rising and last falling edge)`**; STRICT worst |d|/bound 0.802 at p 632, edge 5: -2.083 of 2.597 clocks.

Every number below is read by `tools/build_clkfollow_evidence.sh` from `run/judge.txt` (the judge's output, which the tool reproduced from `run/04_capture_data/vcp.txt`: `run/judge_rerun.txt`) and `run/RESULT_lines.txt`.

- Run: 2026-12-24 22:24:54 to 2026-12-24 22:25:46 (first and last command in the VCP text). G474 clock: [('HSE24', 144000000)]; CF ID CLK HSE24.
- Wiring gate (echo image): 3 of 3 bursts OK. ECHO latency mean 10.518 clocks (rise 12.323, fall 8.713); A_RF = 3.8 clocks on falling edges. LAT expected (not judged): 10 + (10.518 - 4.99) = 15.528 clocks, +-2 clocks of the chip and about 1 tick.
- Clock ratio (cal image): 12 of 12 sets OK. RHO 0.347232708 chip clocks per tick from 12 CAL sets, spread 0.35 ppm (nominal 0.347222222, +30.2 ppm).
- G474_PINS MODER abff28af (PA4 0 PA5 2 PA6 2 PA7 0) AFRL 0210cc00 (PA5 AF1 PA6 AF2) TIM3_CCMR1 00000001 (CC1S 1) PUPDR 6400a200 -> OK
- RTL_REV 0x10; G474_RESTORE OK clkfollow_c16c4d8b_20261224_2223/03_logs/g474_flash_before.bin verified, HOLD.
- Pin gate: `2026-12-24 22:23:16 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before clkfollow c16c4d8b`
- Pin gate: `2026-12-24 22:26:30 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after clkfollow c16c4d8b`

MAIN (d_i = (e_j - e_0) - (i - 2) p, bound (i - 2) eps + 2 + 1 tick + A_RF on falling edges; clocks):

| p (ticks) | P (clocks) | fraction | near an integer | ok / outside / wrong / unreadable | worst \|d\|/bound (i, d, bound) | ppm (bound) | latency (clocks, not judged) |
|---|---|---|---|---|---|---|---|
| 107 | 37.1539 | 0.154 | no | 6 / 0 / 0 / 0 | 0.822 (5, -5.208, 6.335) | -1706.0 (4308.4) | 17.882 |
| 130 | 45.1403 | 0.140 | no | 6 / 0 / 0 / 0 | 0.860 (7, -5.556, 6.460) | -1139.6 (3546.2) | 17.825 |
| 158 | 54.8628 | 0.863 | no | 6 / 0 / 0 / 0 | 0.726 (18, +2.431, 3.347) | -669.7 (2917.7) | 16.551 |
| 194 | 67.3631 | 0.363 | no | 6 / 0 / 0 / 0 | 0.711 (13, -4.861, 6.835) | -736.4 (2376.3) | 17.535 |
| 235 | 81.5997 | 0.600 | no | 6 / 0 / 0 / 0 | 0.713 (5, -4.514, 6.335) | -731.7 (1961.7) | 16.841 |
| 287 | 99.6558 | 0.656 | no | 6 / 0 / 0 / 0 | 0.645 (7, -4.167, 6.460) | -414.8 (1606.3) | 17.014 |
| 349 | 121.1842 | 0.184 | no | 6 / 0 / 0 / 0 | 0.877 (5, -5.556, 6.335) | -477.6 (1320.9) | 18.172 |
| 426 | 147.9211 | 0.921 | no | 6 / 0 / 0 / 0 | 0.680 (38, +3.125, 4.597) | -329.1 (1082.2) | 16.204 |
| 519 | 180.2138 | 0.214 | no | 6 / 0 / 0 / 0 | 0.791 (9, -5.208, 6.585) | -397.6 (888.3) | 18.230 |
| 632 | 219.4511 | 0.451 | no | 6 / 0 / 0 / 0 | 0.806 (7, -5.208, 6.460) | -276.3 (729.4) | 17.362 |
| 770 | 267.3692 | 0.369 | no | 6 / 0 / 0 / 0 | 0.753 (7, -4.861, 6.460) | -192.4 (598.7) | 17.535 |
| 940 | 326.3987 | 0.399 | no | 6 / 0 / 0 / 0 | 0.776 (11, -5.208, 6.710) | -216.7 (490.4) | 17.362 |
| 1144 | 397.2342 | 0.234 | no | 6 / 0 / 0 / 0 | 0.839 (3, -5.208, 6.210) | -166.5 (403.0) | 17.593 |
| 1395 | 484.3896 | 0.390 | no | 6 / 0 / 0 / 0 | 0.822 (5, -5.208, 6.335) | -127.1 (330.5) | 17.535 |
| 1700 | 590.2956 | 0.296 | no | 6 / 0 / 0 / 0 | 0.806 (7, -5.208, 6.460) | -116.7 (271.2) | 17.651 |
| 2071 | 719.1189 | 0.119 | no | 6 / 0 / 0 / 0 | 0.860 (7, -5.556, 6.460) | -85.6 (222.6) | 18.461 |
| 2524 | 876.4154 | 0.415 | no | 6 / 0 / 0 / 0 | 0.767 (5, -4.861, 6.335) | -80.7 (182.6) | 17.014 |
| 3077 | 1068.4350 | 0.435 | no | 6 / 0 / 0 / 0 | 0.738 (9, -4.861, 6.585) | -46.4 (149.8) | 17.477 |
| 3749 | 1301.7754 | 0.775 | no | 6 / 0 / 0 / 0 | 0.633 (9, -4.167, 6.585) | -22.6 (123.0) | 16.262 |
| 4569 | 1586.5062 | 0.506 | no | 6 / 0 / 0 / 0 | 0.710 (21, -5.208, 7.335) | -35.3 (100.9) | 17.130 |
| 5569 | 1933.7389 | 0.739 | no | 6 / 0 / 0 / 0 | 0.699 (7, -4.514, 6.460) | -24.2 (82.8) | 17.188 |
| 6787 | 2356.6684 | 0.668 | no | 6 / 0 / 0 / 0 | 0.727 (3, -4.514, 6.210) | -14.4 (67.9) | 17.072 |
| 8271 | 2871.9617 | 0.962 | yes | 6 / 0 / 0 / 0 | 0.612 (3, -3.820, 6.241) | -18.6 (66.6) | 16.725 |
| 10079 | 3499.7585 | 0.758 | no | 6 / 0 / 0 / 0 | 0.638 (8, +1.736, 2.722) | -15.5 (45.7) | 16.841 |

CTL (k = 0): 48 bursts, 34 judged (fraction 0.20 to 0.85), 34 of them outside the bound as required; per burst in `run/judge.txt`.

Prediction (simulation of the same images, `prediction/prediction_table.txt`): `CF_JUDGE AGREES main ok 6 outside_or_wrong 0 unreadable 0; ctl judged 3 exceeded 3`.

Commands answered:

- `CF_LOOP_END ID none round 0: 1 of 1 commands`
- `CF_LOOP_END ECHO cf_echo round 1: 3 of 3 commands`
- `CF_LOOP_END CAL cf_cal round 1: 4 of 4 commands`
- `CF_LOOP_END MAIN cf_main round 1: 24 of 24 commands`
- `CF_LOOP_END MAIN cf_main round 2: 24 of 24 commands`
- `CF_LOOP_END MAIN cf_main round 3: 24 of 24 commands`
- `CF_LOOP_END MAIN cf_main round 4: 24 of 24 commands`
- `CF_LOOP_END MAIN cf_main round 5: 24 of 24 commands`
- `CF_LOOP_END MAIN cf_main round 6: 24 of 24 commands`
- `CF_LOOP_END CAL cf_cal round 2: 4 of 4 commands`
- `CF_LOOP_END CTL cf_ctl round 1: 24 of 24 commands`
- `CF_LOOP_END CTL cf_ctl round 2: 24 of 24 commands`
- `CF_LOOP_END CAL cf_cal round 3: 4 of 4 commands`

## 2. Every period (ADD3): `CF_ADD3 AGREES`

`pelsel` does not clear the period estimate; only a soft reset does (`src/pe_pel.v`). A second edge starts a new estimate only when the new period is outside -8 to +7 clocks of the old one. A new period closer than that is followed with the gain of 1/16 from the old estimate, which can stay more than 1/16 clock off after 38 updates. The present firmware therefore looks away from the reference twice before it counts a burst, so that the estimate starts anew from any state.

Registered in `registration/PREREG_board_clkfollow_ADD3.md` before the run, after a sweep with the version of the registered run had been seen (ADD2, `sweep_add2/`: 121 of its 29,919 bursts were outside the bound, all of them after a burst with a period within 8 clocks): the present firmware (images in `fix_add3/chip_add3/`, simulation in `fix_add3/sim_add3/`) at every whole number of G474 ticks from 107 to 10,079 (37 to 3500 clocks), three passes in shuffled order, with the k = 0 control at 1,000 periods; the close-period pairs of `tools/near_lists.py`; and the version of the registered run ("first firmware" in the judge's lines) as the control on the same pairs. Judged by `tools/judge_add3.py`; this tool ran it again on the original VCP text and got `fix_add3/judge_add3.txt` byte for byte (`judge_add3_rerun.txt`).

**`CF_ADD3 AGREES sweep AGREES; near bursts inside 1140 of 1140; first firmware outside after a step of (9, 13, 17) ticks 360 of 360`**

- Run: 2026-12-24 23:01:26 to 2026-12-24 23:28:12 (first and last command in the VCP text).
- RHO 0.347232686 clocks per tick from 76 CAL sets, spread 0.52 ppm; A_RF 3.7 clocks (registered rule, falling edges only)
- SWEEP bursts 29919, edges judged 1914816, whole-number periods (wider EPS) 2385; error of the mean period (rising edges 0 and 62): largest 0.0784 clock, mean 0.0212 clock
- SWEEP worst |d|/bound: registered 0.928 (p 9893, tick 7, -5.90 clocks), strict 0.879 (p 5654, edge 33, +3.82 clocks)
- CF_SWEEP AGREES periods 9973 of 9973, bursts inside 29919, outside_or_wrong 0, strict_only_outside 0, unreadable 0; ctl judged 649 exceeded 649 unreadable 0
- NEAR bursts 1140 of 1140, inside both bounds 1140, outside_or_wrong 0, unreadable 0; worst registered 0.891, strict 0.862, largest period error 0.0728 clock

By step between the two periods of a pair (from the judge):

    STEP  2 ticks ( 0.7 clocks): first firmware outside 5 of 120, mean |period error| 0.053 clock; corrected outside 0 of 120, 0.021 clock
    STEP  5 ticks ( 1.7 clocks): first firmware outside 115 of 120, mean |period error| 0.138 clock; corrected outside 0 of 120, 0.020 clock
    STEP  9 ticks ( 3.1 clocks): first firmware outside 120 of 120, mean |period error| 0.250 clock; corrected outside 0 of 120, 0.021 clock
    STEP 13 ticks ( 4.5 clocks): first firmware outside 120 of 120, mean |period error| 0.361 clock; corrected outside 0 of 120, 0.020 clock
    STEP 17 ticks ( 5.9 clocks): first firmware outside 120 of 120, mean |period error| 0.467 clock; corrected outside 0 of 120, 0.020 clock
    STEP 20 ticks ( 6.9 clocks): first firmware outside 96 of 120, mean |period error| 0.455 clock; corrected outside 0 of 120, 0.020 clock
    STEP 22 ticks ( 7.6 clocks): first firmware outside 60 of 120, mean |period error| 0.321 clock; corrected outside 0 of 120, 0.023 clock
    STEP 24 ticks ( 8.3 clocks): first firmware outside 59 of 120, mean |period error| 0.343 clock; corrected outside 0 of 120, 0.021 clock
    STEP 26 ticks ( 9.0 clocks): first firmware outside 18 of 120, mean |period error| 0.127 clock; corrected outside 0 of 120, 0.020 clock

- Listed bursts: SWEEP_WRONG 0, SWEEP_OUT 0, SWEEP_STRICT_OUT 0, SWEEP_CTL_INSIDE 0, NEAR_OUT 0, OLD_INSIDE 0.

- `CF_BOARD_DONE <work>/40_BOARD_EVIDENCE_20261119/clkfollow_fix_c16c4d8b_20261224_2259 CF_ADD3 AGREES`
- The VCP text is `fix_add3/04_capture_data/vcp.txt.xz`; `vcp.txt.sha256` is the hash of the decompressed original.
- After the run, the pin check reported `2026-12-24 23:29:01 PIN_CHANGED J87-5(pd) J87-4(pd)`; this was the next runner starting before this one's last check ended, not a wiring change; the following check, `2026-12-24 23:29:39 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before k3b_v4_rep c16c4d8b` (its pull-down read ended 23:30:34), gave the same pins as before the run; see `fix_add3/NOTE_pin_gate_after.txt` and `fix_add3/pin_gate/`.

## What it shows and what it does not

- The FPGA emulation of the submitted RTL, not a chip; one board, one host, one wiring, one room temperature.
- Periods: the 24 of the registered run, and every whole number of G474 ticks from 107 to 10079 (37 to 3500 clocks) with the present firmware (ADD3). Not measured: periods that are not a whole number of ticks, duty cycles other than 50 %, a reference whose period changes.
- The firmware reads the period once per burst: the result says the read is within 1/16 clock per period, nothing about following a moving reference.
- The G474 is our own firmware; no unmodified vendor host.

## Files

- `registration/`: the registration, its addenda (ADD1, ADD2, ADD3 as present), the hash list and their OpenTimestamps proofs, byte for byte.
- `run/`: the registered run (ADD1): result lines, the judges' outputs and their re-runs, the VCP text, the board and G474 logs; the G474 flash backup is not copied. `original_files.sha256` has the hash of every original.
- `fix_add3/`: the run of ADD3: the same kinds of files, the images of the present firmware (`chip_add3/`) and their simulation (`sim_add3/`).
- `run_first_2211/`, `diag_2216/`, `diag_2219/`, `sweep_add2/`: earlier work, not used for a claim here.
- `prediction/`, `selftest/`: the simulation's text and table of the registered run, the self tests (`selftest/judge_selftest.txt` made again by this tool).
- `tools/`: the judges, the host loop, the chip images and their builder, the G474 programs (`g474_add1/` is the one of the runs shown here), the runners of ADD1, ADD2, ADD3 (addresses filtered), the simulation, the fake G474 and this tool.
- `bitstream.sha256`, `built_from.txt`: the bit (md5 `c16c4d8b…`) and its source.
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'` (LC_ALL=C: other locales print another word for OK).
- Paths of the work machine are written as `<work>` and `<home>`, the board's home as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the ST-LINK serial as `<ST-LINK serial>`, one account name as `linux-mini`, except in `registration/`, which is kept byte for byte so that its time stamps verify; `redactions.tsv` gives the hash of each file before the change.
