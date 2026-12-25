# G6(c) result: the chip finding the KD240 CAN sample point (2026-11-18)

**Board run on branch int7 bitstream (f6358b91, chip src cd1f117: F5t-d66 + int7, RTL_REV 0x06), not on the bitstream of the submitted chip F5t-d66 (RTL_REV 0x05); kept as a record of the branch.**

Prediction committed before the run: fpga/zcu104_demo/predictions/g6c_can_sample_point_20261118.md (84ae349). Bit f6358b91 (int7_f5t cd1f117). KD240 timing as read back: `kd_iplink_125.txt` and the prediction's settings (tq 160 / 320 ns, prop 8, phase1 8, phase2 8, sjw 4, sample point 0.680).

| Run | Bit rate | Chip threshold (first flagged length, clocks) | Flagged lengths | Lengths tried | Predicted range | In range |
|---|---|---|---|---|---|---|
| r1 | 250 kbit/s | 133 | [133, 134, 135, 136] | 17 | 127 to 139 | yes |
| r2 | 250 kbit/s | 129 | [129, 130, 131, 132] | 13 | 127 to 139 | yes |
| r3 | 250 kbit/s | 126 | [126, 127, 128, 129] | 10 | 127 to 139 | no (-1) |
| r1 | 125 kbit/s | 257 | [257, 265, 266, 267, 268] | 24 | 255 to 275 | yes |
| r2 | 125 kbit/s | 260 | [260, 261, 268, 269, 270, 271] | 27 | 255 to 275 | yes |
| r3 | 125 kbit/s | 253 | [253, 254, 255, 256] | 12 | 255 to 275 | no (-2) |

Shift between the bit rates (medians): 257 - 129 = 128 clocks; predicted 136 +- 18: yes.

## Verdict against the criteria written before the run

- Thresholds: 4 of 6 runs inside the predicted ranges; one 250 kbit/s run 1 clock below, one 125 kbit/s run 2 clocks below.
- Shift between bit rates: inside the prediction.
- Map shape ("below the threshold 0, at and above 1 up to ESTOP"): holds at 250 kbit/s in all three runs; fails at 125 kbit/s in runs r1 and r2, where an isolated flag (or two) comes 6 to 8 clocks before a run of four.
- So the run is a partial pass. The chip chose every pulse length and judged every frame (the KD240 script only repeated one frame), and the threshold follows the KD240's sample point and moves with it as predicted.

## What the misses point to (not used to change the prediction)

1. The KD240 sees the pulse edge on its 160 / 320 ns quantum, so near the sample point the verdict depends on where the edge falls in the quantum: a probabilistic band of tq / 20 ns = 8 / 16 clocks. The prediction gave this band as a range for the threshold but kept a monotonic map as a criterion; at 125 kbit/s the band (16 clocks) shows up as isolated flags before the steady ones.
2. Two thresholds below the range by 1 and 2 clocks: the dominant pulse arrives at the KD240 longer than at the chip's TXD by more than the +-2 clocks (40 ns) assumed for the transceiver's rise/fall asymmetry. Next step: measure TXD against the bus (RXD) pulse width with the ZCU104 ILA at the same lengths, and write that into the next prediction before rerunning.

