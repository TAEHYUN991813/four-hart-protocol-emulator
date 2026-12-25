# board_k3b_v4_c16c4d8b_20261224

The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, not a chip) in the place of an SPI device finds by itself the two ends of the range of offsets at which an STM32G474 host reads its reply right. The host is the SPI1 peripheral of the STM32G474 running our own firmware, which only reads and writes back what it read. Registered in `registration/PREREG_k3b_v4.md` (stamped 2026-12-24 11:05:16) before the board run, in two stages: the host first sweeps the offsets (stage 1), the prediction is made from that sweep by `make_prediction.py` and stamped (`registration/prediction_k3b_v4_stage1.json`, 11:19:31; byte for byte the same as the prediction made from the host sweep of 2026-12-23), then the chip searches (stage 2). **The registered verdict is `AUTO2_JUDGE AGREES`.** The same run judged against the prediction of the 2026-11-23 wiring: `WITH_1123_PREDICTION DIFFERS` (that wiring had MISO on another pin).

## Result

1 clock = 20 ns. An offset is the launch of MISO relative to the SCK fall; a range is the offsets where all 48 reads are right. Wiring: MISO on J87-8, as on 2026-12-23 (not J55-7 of 2026-11-23).

| SCK | Host sweep, stage 1 (11:05 to 11:17) | Prediction (from stage 1, stamped) | Found by the chip, stage 2 (11:19:46 to 11:23:32) | 2026-12-23, v2 bit 504654b1 |
|---|---|---|---|---|
| 1.125 MHz (BR 6) | -24 to +15 (40 offsets) | -24 to +15 within ±1 | -24 to +15, offset -5; the same in both runs of the command | host -24 to +15, chip -24 to +15 |
| 562.5 kHz (BR 7) | -46 to +37 (84 offsets) | -46 to +37 within ±1 | -46 to +37 (offset -5) in the first run, -46 to +38 (offset -4) in the second: the late end one clock apart, inside the registered ±1 | host -46 to +37, chip -46 to +38 |

- The SCK period is 44.4 clocks at BR 6 and 88.9 at BR 7. In this wiring 40 of the 44.4 offsets of a period pass at BR 6, so the host reads the bit in the remaining 4.4 clocks, between +15 and -24 + 44.4 = +20.4 (in the wiring of 2026-11-23: 43 offsets and 1.4 clocks).
- Stage 1: wiring check 48 of 48; `SWEEP_K3B BR6 MATCHES_R4 BR7 MATCHES_R4`; `RTL_REV 0x10`; the G474 flash restored and verified.
- Stage 2: wiring check 48 of 48; 1000 more reads of the result at each rate, 0 different; the control (one write-back bit changed in round 37) marked failed by the chip, lo -24 becoming -22; `RTL_REV 0x10` read after the run; the G474 flash restored and verified. MISO output check `LIVE` before the run (`selftest/selftest.out`).
- Pin gate of the runner (all pins read with pull-up and pull-down, before and after each stage; `stage1/runner_stdout.txt`, `stage2/runner_stdout.txt`):
  - `2026-12-24 11:05:36 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before` (stage 1)
  - `2026-12-24 11:17:42 GATE_OK ... action: after` (stage 1)
  - `2026-12-24 11:19:46 GATE_OK ... action: before` (stage 2)
  - `2026-12-24 11:22:40 GATE_OK ... action: after` (stage 2)
  - Beside each, `GATE_RECORD_ONLY` and `GATE_MASKED_CHANGE` lines record J87-1 (pull-up and pull-down) as different from the reference map; J87-1 is one of the pins left out of the judgement by the gate's mask, so it is recorded, not judged.
- Figure: `fig_k3b_v4.png`, made by `tools/make_k3b_fig.py` from `stage1/run_sweep_judge.txt`, `stage2/run_main_judge.txt` and the prediction (each bar shows the first run; a second run with other ends is written below the bar: BR 7, -46 to +38).

## Attempts

| Attempt | Stopped at | Chip measured |
|---|---|---|
| stage 1, 11:05 | complete | host sweep, 28 offsets at BR 6 and 25 at BR 7 |
| stage 2, 11:19 | complete | yes, `AUTO2_JUDGE AGREES` |

No addendum was written and no criterion was changed.

## What it shows and what it does not

- The chip's own search on the submitted RTL gives the same two ends as the host's sweep in the same wiring, within the registered tolerance of one clock (BR 6 exactly; BR 7's late end one clock off in one of two runs).
- The prediction comes from the host's sweep of the same wiring on the same day, not from a model: this checks that the chip finds what the host measures, not that the range can be predicted from the board; against the prediction of the old wiring the verdict is DIFFERS.
- One host (an STM32G474 running our own firmware) and one wiring; no unmodified vendor host on v4.
- The bit is a K3b bit (the MISO pin driven, md5 `c16c4d8b…`), not the replayer bit `8ead8296`; its source is the submitted `src/` (`built_from.txt`).

## Files

- `registration/`: the registration, `prediction_k3b_v4_stage1.json` and their OpenTimestamps proofs, byte for byte (until 2026-12-25 one path in the registration was shortened, so that its proof did not fit the copy).
- `stage1/`, `stage2/`: the runner's standard output (`runner_stdout.txt`, from `log_sweep.txt` and `log_main.txt`; their original hashes in `original_files_runner_logs.sha256`), result lines, the judges' output (`run_sweep_judge.txt`, `run_main_judge.txt`, `run_main_judge_1123.txt`), what the G474 printed, the board logs. Paths of the work machine are shortened to `<work>`, the board's home to `<board home>`, the ST-LINK serial and the JTAG cable serials to `<ST-LINK serial>` and `<cable serial>`; `original_files.sha256` has the hash of every original.
- `tools/`: the judges, the board script, `make_prediction.py` and `make_k3b_fig.py`; the runners are not copied (they hold addresses of the work machines), their hashes are in the registration.
- `bitstream.sha256`, `built_from.txt`, `selftest/`: the bit and its checks.
