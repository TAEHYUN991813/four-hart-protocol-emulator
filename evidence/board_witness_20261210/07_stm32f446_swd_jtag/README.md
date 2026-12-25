# 07_stm32f446_swd_jtag

SWD and JTAG reads of an STM32F446 by the chip, with ILA captures of both buses, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-10, the procedure registered on 2026-12-08 run again on the same bit (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`); compared with `evidence/board_witness/07_stm32f446_swd_jtag` in `../README.md`.

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | an STM32F446 (NUCLEO-F446RE); the expected values are from its reference manual (run1/05_scripts/f446_expect.json) |
| Judge | run1/05_scripts/judge_f446_v2.py over the chip's record; its verdict is DIFFERS (3 lines classified DOC_MISMATCH), the same as on the previous bit |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `regress_45bdd3f5_f446_jtag_swd_v2_20261210_1911` as the bench wrote it
- `first_run/`: the run folder `regress_45bdd3f5_f446_jtag_swd_v2_20261210_1905`, the first F446 run of the day. Its `f446.jsonl` differs from the 2026-12-08 record in two fields of the SWD line (half 10, nTRST 1): `ap_idr_posted` 0x24770011 -> 0 and `ctrlstat` 0xF0000040 -> 0xF0000000 (bit 6, READOK). Both are left over in the STM32's debug port by the session before (an SWD AP read returns the previous AP result; READOK tells whether the last AP read succeeded). Before the second run the expectation was written down (`PRED_F446_V2_second_20261210.md` in this folder, sha256 in `PRED_F446_V2_second_20261210.sha256`): the second run's `f446.jsonl` is byte-identical to 2026-12-08. It was. `run1/` is that second run.

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the judge, run again on the captured data, gives what the bench recorded.
