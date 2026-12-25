# 07_stm32f446_swd_jtag

SWD and JTAG reads of an STM32F446 by the chip, with ILA captures of both buses, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-08, registered before the run (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`).

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | an STM32F446 (NUCLEO-F446RE); the expected values are from its reference manual (run1/05_scripts/f446_expect.json) |
| Judge | run1/05_scripts/judge_f446_v2.py over the chip's record; its verdict is DIFFERS (3 lines classified DOC_MISMATCH), the same as on the previous bit |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `regress_45bdd3f5_f446_jtag_swd_v2_20261208_1437` as the bench wrote it

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the judge, run again on the captured data, gives what the bench recorded.
