# 06_can_error_injection

CAN with errors put in on purpose: 28 steps, each compared with the controller's error state the CAN specification gives, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-08, registered before the run (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`).

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | the KD240's CAN controller: REC, TEC, state per step in run1/03_logs |
| Judge | run1/05_scripts/judge_can_inject.py with the plan (it writes 03_logs/judge.txt, so it runs on a copy) |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `caninj_45bdd3f5_20261208_1505` as the bench wrote it

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the judge, run again on the captured data, gives what the bench recorded.
