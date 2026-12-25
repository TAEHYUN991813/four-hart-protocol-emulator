# 04_10base_t_transmit

10BASE-T transmit from the Protocol Block, three ILA captures: two 72-byte frames in each order and a link pulse, on the FPGA emulation of the submitted RTL (bit `45bdd3f5`, `evidence/board_submitted_45bdd3f5_20261208/bitstream.sha256`), 2026-12-10, the procedure registered on 2026-12-08 run again on the same bit (`evidence/board_submitted_45bdd3f5_20261208/run/PREREG_6_1_planA_45bdd3f5_20261208.md`); compared with `evidence/board_witness/04_10base_t_transmit` in `../README.md`.

| Part | Where |
|---|---|
| Input | `05_scripts/` of each run: the firmware images, the scripts that loaded and drove them |
| Capture | `03_logs/` and `04_capture_data/` of each run (ILA CSV where the run has one) |
| Other side | none on the wire (the ILA at the pads is the capture; ila_eth.py decodes Manchester and checks the CRC) |
| Judge | run1/05_scripts/ila_eth.py per capture (E1 frames arp, E2 frames_rev count, E3 pulses) |
| MD5 | `MD5SUMS` (`md5sum -c MD5SUMS`) |

- `run1/`: the run folder `ethtx_pb_45bdd3f5_20261210_1920` as the bench wrote it

Judge again, from this folder, without the board:

```sh
bash REJUDGE
```

It prints `REJUDGE AGREES` when the judge, run again on the captured data, gives what the bench recorded.
