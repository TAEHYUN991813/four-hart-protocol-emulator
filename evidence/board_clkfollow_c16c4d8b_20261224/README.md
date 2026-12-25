# board_clkfollow_c16c4d8b_20261224

The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, not a chip) running `firmware/clkfollow_tx.pe` (only `REF` = P2 and `OUT` = P1 changed) reads the period of a reference pulse train with `pelper`, loads it into its tick generator and answers at that period after the reference stops. The host is an STM32G474 running our own firmware: TIM2 sends 65 rising edges, TIM3 captures the 64 answer edges; it prints raw counts and judges nothing. Every step below was registered and stamped before it ran (`registration/`).

## At a glance

- **After the firmware fix (ADD3): `CF_ADD3 AGREES sweep AGREES; near bursts inside 1140 of 1140; first firmware outside after a step of (9, 13, 17) ticks 360 of 360`** (`fix_add3/`). After the run, the pin check reported `2026-12-24 23:29:01 PIN_CHANGED J87-5(pd) J87-4(pd)`; this was the next runner starting before this one's last check ended, not a wiring change; the following check, `2026-12-24 23:29:39 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before k3b_v4_rep c16c4d8b` (its pull-down read ended 23:30:34), gave the same pins as before the run; see `fix_add3/NOTE_pin_gate_after.txt` and `fix_add3/pin_gate/`.
- **Reached through a DIFFERS:** the sweep of every period (ADD2) gave `CF_SWEEP DIFFERS periods 9973 of 9973, bursts inside 29798, outside_or_wrong 121, strict_only_outside 0, unreadable 0; ctl judged 649 exceeded 649 unreadable 0` (`sweep_add2/`). The estimator model accounts for the outside bursts: `bursts 29919, outside the bound 121, explained by the kept estimate 121` (`sweep_add2/diag/`).
- The registered run (ADD1): `CF_JUDGE AGREES` (main ok 144 outside_or_wrong 0 unreadable 0; ctl judged 34 exceeded 34); stricter check `CF_STRICT PASS main ok 144 outside_or_wrong 0; ctl judged 34 exceeded 34 (last rising and last falling edge)` (`run/`).
- The first attempt (22:11) stopped at the wiring gate; the cause was the G474 program, not the chip (`run_first_2211/`, `diag_*/`).

The sections follow the order of the work: first attempt, diagnostics, registered run, sweep, cause, fix.

## 1. First attempt (22:11): stopped at the wiring gate

The first run (`run_first_2211/`) stopped at the wiring gate, before any measurement, as the registration requires. The gate, made again by this tool from its VCP text (`echo_gate_rerun.txt`):

    ECHO p 300: FAIL 64 edges, X 68 (want 64 and 66)
    ECHO p 1000: FAIL 64 edges, X 68 (want 64 and 66)
    ECHO p 2881: FAIL 64 edges, X 68 (want 64 and 66)
    GATE echo FAIL

The chip echoed one pulse more than the 65 the host meant to send. The cause was in the G474 program, not in the chip: the TIM2 counter value written right after the update-generation bit (UG) was cleared to 0 by UG's later re-initialization, so the first pulse went out early and 66 pulses were sent.

## 2. Diagnostics

Hypothesis written before the second diagnostic: `diag_2219/HYPOTHESIS.md`. Raw text and the sources of the diagnostic programs are beside each table.

`diag_2216/` (22:16), table made again by this tool from its VCP text (`read_diag.txt`):

    CF RUN P 300 H 150 UPD 66 W 30 L 0 CAP 132 OVF 0 X 0
      edges 132 pulses 66; width min 138 max 155 last 139 (h 150); latency rise 20..36 last 34, fall 20..26 last 23
      last four pulses (rise, fall, width): [(18637, 18776, 139), (18936, 19076, 140), (19236, 19375, 139), (19536, 19675, 139)]
    CF RUN P 1000 H 500 UPD 66 W 20 L 0 CAP 132 OVF 0 X 0
      edges 132 pulses 66; width min 484 max 502 last 484 (h 500); latency rise 19..37 last 36, fall 20..26 last 20
      last four pulses (rise, fall, width): [(62037, 62527, 490), (63033, 63524, 491), (64036, 64526, 490), (65038, 65522, 484)]
    CF RUN P 2881 H 1440 UPD 66 W 30 L 0 CAP 132 OVF 0 X 0
      edges 132 pulses 66; width min 1429 max 1446 last 1429 (h 1440); latency rise 19..36 last 34, fall 20..26 last 23
      last four pulses (rise, fall, width): [(178655, 180085, 1430), (181541, 182971, 1430), (184421, 185850, 1429), (187301, 188730, 1429)]

`diag_2219/` (22:19), table made again by this tool from its VCP text (`read_diag2.txt`):

    order    p     C0    U1  pulses  first rise lat  other rise lat   fall lat   first width / others
      P     300      0   341    66         16           32.. 39        22.. 28    156 / 138..145
      Q     300    298    45    65         36           33.. 38        22.. 28    139 / 138..145
      P    1000      0  1035    66         17           33.. 38        22.. 28    507 / 484..491
      Q    1000    998    45    65         34           33.. 38        22.. 28    490 / 484..491
      P    2881      0  2907    66         17           33.. 38        22.. 28    1446 / 1428..1435
      Q    2881   2879    45    65         37           32.. 38        22.. 28    1429 / 1429..1436
      P     300      0   333    66         14           33.. 39        22.. 28    162 / 138..145
      Q     300    298    45    65         34           32.. 38        22.. 28    140 / 138..145
      P    1000      0  1035    66         13           33.. 39        22.. 28    514 / 484..491
      Q    1000    998    45    65         33           33.. 39        22.. 28    490 / 484..491
      P    2881      0  2907    66         17           33.. 39        22.. 28    1447 / 1428..1435
      Q    2881   2879    45    65         33           32.. 38        22.. 28    1429 / 1429..1436
      P     300      0   333    66         14           33.. 39        22.. 28    162 / 138..145
      Q     300    298    45    65         36           32.. 38        22.. 28    139 / 138..146
      P    1000      0  1035    66         16           33.. 38        22.. 28    508 / 484..491
      Q    1000    998    45    65         38           33.. 39        22.. 28    490 / 484..491
      P    2881      0  2907    66         15           32.. 38        22.. 28    1452 / 1428..1436
      Q    2881   2879    45    65         33           32.. 39        22.. 28    1435 / 1428..1436

The fixed G474 program (`tools/g474_add1/main_clkfollow.c`: wait for UG's update, then write and read back the counter), its runner and a stricter check were registered in `registration/PREREG_board_clkfollow_ADD1.md` and the run was repeated; the registered judge, the bound and the images did not change. `tools/g474/main_clkfollow.c` is the program of the first attempt.

## 3. Registered run (ADD1): `CF_JUDGE AGREES`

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

## 4. Every period (ADD2): `DIFFERS`

Registered in `registration/PREREG_board_clkfollow_ADD2.md` before the run: every whole number of G474 ticks from 107 to 10,079 (37 to 3500 clocks), three passes in shuffled order, the k = 0 control at 1,000 periods; the same images and bit, the ADD1 G474 program. Judged by `tools/judge_sweep.py` (the registered rule of `judge_board_clkfollow.py` and the ADD1 strict rule per burst); this tool ran it again on the original VCP text and got `sweep_add2/judge_sweep.txt` byte for byte (`judge_sweep_rerun.txt`).

**`CF_SWEEP DIFFERS periods 9973 of 9973, bursts inside 29798, outside_or_wrong 121, strict_only_outside 0, unreadable 0; ctl judged 649 exceeded 649 unreadable 0`**

- Run: 2026-12-24 22:32:26 to 2026-12-24 22:57:14 (first and last command in the VCP text).
- RHO 0.347232703 clocks per tick from 68 CAL sets, spread 0.45 ppm; A_RF 3.7 clocks (registered rule, falling edges only)
- SWEEP bursts 29919, edges judged 1914816, whole-number periods (wider EPS) 2385; error of the mean period (rising edges 0 and 62): largest 0.7113 clock, mean 0.0221 clock
- SWEEP worst |d|/bound: registered 7.087 (p 1167, tick 64, +44.10 clocks), strict 7.087 (p 1167, edge 63, +44.10 clocks)
- Listed bursts: SWEEP_WRONG 0, SWEEP_OUT 121, SWEEP_STRICT_OUT 0, SWEEP_CTL_INSIDE 0 (the judge lists at most the first of each kind it meets; counts are in the verdict line).

First 20 listed bursts (from the judge):

- `SWEEP_OUT t 1798119181.286 p 1167: [(6, 3.13, 2.6), (8, 4.51, 2.72), (10, 6.25, 2.85), (12, 7.64, 2.97)]`
- `SWEEP_OUT t 1798119182.030 p 2565: [(20, -3.47, 3.47), (24, -4.17, 3.72), (27, -7.64, 7.61), (28, -4.86, 3.97)]`
- `SWEEP_OUT t 1798119188.383 p 7558: [(18, 4.17, 3.35), (22, 4.51, 3.6), (24, 3.82, 3.72), (26, 4.86, 3.85)]`
- `SWEEP_OUT t 1798119219.912 p 5366: [(21, -7.29, 7.23), (28, -4.51, 3.97), (33, -8.33, 7.98), (35, -8.68, 8.11)]`
- `SWEEP_OUT t 1798119234.364 p 7785: [(22, 3.82, 3.6), (26, 4.86, 3.85), (28, 4.51, 3.97), (30, 4.17, 4.1)]`
- `SWEEP_OUT t 1798119235.255 p 1805: [(6, 3.13, 2.6), (8, 3.47, 2.72), (10, 6.25, 2.85), (12, 6.6, 2.97)]`
- `SWEEP_OUT t 1798119262.456 p 6552: [(8, 3.82, 2.72), (10, 3.47, 2.85), (12, 5.21, 2.97), (14, 5.56, 3.1)]`
- `SWEEP_OUT t 1798119270.882 p 7526: [(12, 3.13, 2.97), (16, 4.17, 3.22), (18, 3.47, 3.35), (20, 4.86, 3.47)]`
- `SWEEP_OUT t 1798119272.648 p 6137: [(22, 4.86, 4.22), (24, 4.86, 4.41), (26, 4.86, 4.6), (28, 4.86, 4.78)]`
- `SWEEP_OUT t 1798119276.089 p 3015: [(20, 3.82, 3.47), (22, 3.82, 3.6), (24, 4.17, 3.72), (26, 4.17, 3.85)]`
- `SWEEP_OUT t 1798119283.097 p 5799: [(18, -3.47, 3.35), (22, -3.82, 3.6), (25, -8.33, 7.48), (26, -4.51, 3.85)]`
- `SWEEP_OUT t 1798119289.825 p 6945: [(18, 3.47, 3.35), (20, 4.51, 3.47), (24, 4.17, 3.72), (26, 5.21, 3.85)]`
- `SWEEP_OUT t 1798119294.708 p 6205: [(14, 3.13, 3.1), (20, 3.82, 3.47), (28, 4.86, 3.97), (32, 4.51, 4.22)]`
- `SWEEP_OUT t 1798119320.928 p 2910: [(20, 4.17, 3.47), (24, 4.17, 3.72), (26, 5.21, 3.85), (28, 4.51, 3.97)]`
- `SWEEP_OUT t 1798119328.434 p 7989: [(6, 4.17, 2.6), (8, 3.82, 2.72), (10, 5.9, 2.85), (12, 7.99, 2.97)]`
- `SWEEP_OUT t 1798119361.519 p 7685: [(65, -10.07, 9.98)]`
- `SWEEP_OUT t 1798119376.679 p 9866: [(18, 3.47, 3.35), (20, 3.82, 3.47), (22, 4.17, 3.6), (24, 4.51, 3.72)]`
- `SWEEP_OUT t 1798119379.140 p 7313: [(32, 4.51, 4.22), (36, 5.21, 4.47), (38, 4.86, 4.6), (40, 5.9, 4.72)]`
- `SWEEP_OUT t 1798119400.192 p 2559: [(8, 2.78, 2.72), (10, 3.47, 2.85), (12, 4.51, 2.97), (14, 5.21, 3.1)]`
- `SWEEP_OUT t 1798119403.764 p 3346: [(35, -8.33, 8.11), (42, -5.56, 4.85), (43, -9.03, 8.61), (44, -5.21, 4.97)]`

- `CF_BOARD_DONE <work>/40_BOARD_EVIDENCE_20261119/clkfollow_sweep_c16c4d8b_20261224_2230 CF_SWEEP DIFFERS`
- The VCP text is `sweep_add2/04_capture_data/vcp.txt.xz`; `vcp.txt.sha256` is the hash of the decompressed original.

## 5. Cause of the ADD2 outside bursts

`pelsel` does not clear the period estimate; only a soft reset does (`src/pe_pel.v`). The firmware answers, goes back to its start and waits for the next burst: the first edge of the next burst is a long interval (the estimate is kept), and the second edge starts a new estimate only when the new period is outside -8 to +7 clocks of the old one. A new period close to the previous one is followed with the gain of 1/16 from the old estimate, which can stay more than 1/16 clock off after 38 updates. The registered run had been ordered so that neighbouring bursts differ by 352 clocks or more for this reason (PREREG 2.4); the sweep's shuffled order put close periods next to each other.

`sweep_add2/diag/model_check.py` runs the RTL's integer update over the intervals of each burst, starting from the previous burst's estimate, and compares the period error it predicts with the measured one. Its output (made again by this tool from the sweep's VCP text, `model_check_rerun.txt`, the same as `model_check_final.txt`), last lines:

    far: largest |d|/bound registered 0.928 (p 8453), strict 0.954 (p 7693)
    close: largest |d|/bound registered 7.087 (p 1167), strict 7.087 (p 1167)
    bursts 29919, outside the bound 121, explained by the kept estimate 121

## 6. After the fix (ADD3): `AGREES`

Registered in `registration/PREREG_board_clkfollow_ADD3.md` before the run: the corrected firmware (images in `fix_add3/chip_add3/`, simulation in `fix_add3/sim_add3/`), the same sweep, the close-period pairs of `tools/near_lists.py`, and the first firmware as the control on the same pairs. Judged by `tools/judge_add3.py`; this tool ran it again on the original VCP text and got `fix_add3/judge_add3.txt` byte for byte (`judge_add3_rerun.txt`).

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
- Periods: the 24 of the registered run, and every whole number of G474 ticks from 107 to 10079 (37 to 3500 clocks): with the first firmware `DIFFERS` (ADD2), after the fix `AGREES` (ADD3). Not measured: periods that are not a whole number of ticks, duty cycles other than 50 %, a reference whose period changes.
- The firmware reads the period once per burst: the result says the read is within 1/16 clock per period, nothing about following a moving reference.
- The G474 is our own firmware; no unmodified vendor host.

## Files

- `registration/`: the registration, its addenda (ADD1, ADD2, ADD3 as present), the hash list and their OpenTimestamps proofs, byte for byte.
- `run/`: the registered run (ADD1): result lines, the judges' outputs and their re-runs, the VCP text, the board and G474 logs; the G474 flash backup is not copied. `original_files.sha256` has the hash of every original.
- `run_first_*/`, `diag_*/`: the first attempt and the diagnostics (result lines, VCP text, G474 and board logs, diagnostic sources).
- `sweep_add2/`: the sweep (ADD2): result lines, the sweep judge's output and its re-run, logs, the VCP text (xz); `diag/`: the estimator model and its output.
- `fix_add3/`: the re-test after the fix (ADD3): the same kinds of files, the corrected images (`chip_add3/`) and their simulation (`sim_add3/`).
- `prediction/`, `selftest/`: the simulation's text and table of the registered run, the self tests (`selftest/judge_selftest.txt` made again by this tool).
- `tools/`: the judges, the host loop, the chip images and their builder, the G474 programs (`g474/` first attempt, `g474_add1/` after the G474 fix), the runners of ADD1, ADD2, ADD3 (addresses filtered), the simulation, the fake G474 and this tool.
- `bitstream.sha256`, `built_from.txt`: the bit (md5 `c16c4d8b…`) and its source.
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'` (LC_ALL=C: other locales print another word for OK).
- Paths of the work machine are written as `<work>` and `<home>`, the board's home as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the ST-LINK serial as `<ST-LINK serial>`, one account name as `linux-mini`, except in `registration/`, which is kept byte for byte so that its time stamps verify; `redactions.tsv` gives the hash of each file before the change.
