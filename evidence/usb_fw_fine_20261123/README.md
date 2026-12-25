# usb_fs.pe with the fine edges on, post-route SDF of the submitted netlist (2026-11-23)

Test `test_usb_fs_fw_fine_sdf` (test/test_usb_fs.py): the device firmware as it is (`firmware/usb_fs.pe`, 446 words, the fine-edge lines first), two calibration rounds, a bus reset and GET_DESCRIPTOR(device, 64) from the host model. The chip's three packets (94 transitions) are measured at the pins.

- Netlist and SDF: the int8_su hardening run (`07_WT/int8_su_tdr`, src `333edc3a`), `test/run_sdf_gl.sh` with `VERIFY_SRC PASS` in each corner.
- Prediction: `prediction.json`, stamped with OpenTimestamps before the run (`99_KEPT_20261122/ots_usb_fw_fine_pred_20261123.sha256`, 11:43:51Z).

| Corner | Test | next (ns) | paired (ns) | SE0 (ns) | last transition to SE0 (ns) |
|---|---|---|---|---|---|
| fast | PASS | 0.345 | 0.344 | 169.823..169.972 | -0.080..0.072 |
| typ | PASS | 0.462 | 0.439 | 169.680..169.991 | 0.074..0.751 |
| slow | PASS | 0.387 | 0.354 | 169.533..169.953 | 0.090..0.658 |

Against the prediction:
- PASS in all three corners: agrees;
- paired and next at most 0.5 ns: agrees;
- SE0 within 169.5..170.1 ns: agrees;
- last transition to SE0 within -0.3..0.6 ns: **differs**. typ reaches 0.751 ns and slow 0.658 ns. It is inside TFDEOP (-2..5 ns, USB 2.0 Table 7-9) and inside the test's own limit.
- The prediction range came from the FINE_PRE-only run, whose packets are not the firmware's.

**Judgement under the prediction's own rule: DIFFERS** (one quantity out of its predicted range; every specification limit holds).

`sdf_<corner>.txt` holds the measurement lines, and `summary.txt` the run lines.
