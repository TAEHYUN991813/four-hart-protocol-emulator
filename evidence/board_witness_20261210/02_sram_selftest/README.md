# 02_sram_selftest

SRAM self test (MBIST, March C- and March SS on the five SRAMs) with the bring-up checks, 3 runs, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-10, the procedure registered on 2026-12-08 run again on the same bit (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`); compared with `evidence/board_witness/02_sram_selftest` in `../README.md`.

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | none (the chip tests its own SRAMs) |
| Judge | each MBIST line must show the clock count it wants and PASS, and each run must end RESULT mbist PASS and RESULT bring-up PASS |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `mbist_45bdd3f5_20261210_1858` as the bench wrote it
- `run2/`: the run folder `mbist_45bdd3f5_20261210_1901` as the bench wrote it
- `run3/`: the run folder `mbist_45bdd3f5_20261210_1903` as the bench wrote it

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the judge, run again on the captured data, gives what the bench recorded.
