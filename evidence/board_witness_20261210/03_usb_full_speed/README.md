# 03_usb_full_speed

USB full speed on the Protocol Block, enumerated by a PC's USB host, 3 runs, with the ILA capture of the first answer, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-10, the procedure registered on 2026-12-08 run again on the same bit (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`); compared with `evidence/board_witness/03_usb_full_speed` in `../README.md`.

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | a PC's xHCI host (Linux): kernel log, sysfs and lsusb in run1/03_logs |
| Judge | run1/05_scripts/judge_b4e.py over the three runs, then ila_usbfs.py over the ILA CSV; the original run1/03_logs/judge.txt is the two outputs together |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `b4e_pb_45bdd3f5_20261210_1927` as the bench wrote it

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the judge, run again on the captured data, gives what the bench recorded.
