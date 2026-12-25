# 01_acceptance

Acceptance: AXI ID, RTL_REV, register read-back of the data and program memories, ILA probes, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-10, the procedure registered on 2026-12-08 run again on the same bit (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`); compared with `evidence/board_witness/01_acceptance` in `../README.md`.

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | none (the ZCU104's own PS reads the chip's registers) |
| Judge | the probe line ACCEPT {...} in run1/03_logs/probe.txt is the read-back; PASS needs id_ok, rtl_rev 0xd, every *_bad 0 and no fails |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `accept_45bdd3f5_20261210_1855` as the bench wrote it

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the judge, run again on the captured data, gives what the bench recorded.
