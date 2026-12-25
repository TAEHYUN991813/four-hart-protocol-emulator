# 05_can_500k

CAN 2.0 at 500 kbit/s between the chip and the KD240's CAN controller, both ways, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-10, the procedure registered on 2026-12-08 run again on the same bit (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`); compared with `evidence/board_witness/05_can_500k` in `../README.md`.

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | the KD240's SocketCAN controller (Linux): its candump log and error counters in run1/03_logs |
| Judge | run1/05_scripts/judge_can.py over the chip's record and the KD240's log |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `can_45bdd3f5_20261210_2023` as the bench wrote it. The KD240 was driven over its serial console (its Ethernet port is no longer on this bench), with the serial runner first run on 2026-12-08 (`can_45bdd3f5_20261208_1638`, `CAN_JUDGE AGREES`); the judge and its expected line are the same.

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the judge, run again on the captured data, gives what the bench recorded.
