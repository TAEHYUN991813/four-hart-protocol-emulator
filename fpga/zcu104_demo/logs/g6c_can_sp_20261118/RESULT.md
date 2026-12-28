# G6(c): the chip finding the KD240 CAN sample point (2026-11-18)

**Board run on branch int7 bitstream (f6358b91, chip src cd1f117: F5t-d66 + int7, RTL_REV 0x06), not on the bitstream of the submitted chip F5t-d66 (RTL_REV 0x05); kept as a record of the branch.**

The prediction committed before the run (`fpga/zcu104_demo/predictions/g6c_can_sample_point_20261118.md`, 84ae349) gave 127 to 139 clocks at 250 kbit/s and 255 to 275 at 125 kbit/s.
Bit f6358b91 (int7_f5t cd1f117). KD240 timing as read back: `kd_iplink_125.txt` and the prediction's settings (tq 160 / 320 ns, prop 8, phase1 8, phase2 8, sjw 4, sample point 0.680).

| Run | Bit rate | Chip threshold (first flagged length, clocks) | Flagged lengths | Lengths tried |
|---|---|---|---|---|
| r1 | 250 kbit/s | 133 | [133, 134, 135, 136] | 17 |
| r2 | 250 kbit/s | 129 | [129, 130, 131, 132] | 13 |
| r3 | 250 kbit/s | 126 | [126, 127, 128, 129] | 10 |
| r1 | 125 kbit/s | 257 | [257, 265, 266, 267, 268] | 24 |
| r2 | 125 kbit/s | 260 | [260, 261, 268, 269, 270, 271] | 27 |
| r3 | 125 kbit/s | 253 | [253, 254, 255, 256] | 12 |

Shift between the bit rates (medians): 257 - 129 = 128 clocks.

The chip chose every pulse length and judged every frame (the KD240 script only repeated one frame), and the threshold moves with the KD240's sample point. The KD240 sees the pulse edge on its 160 / 320 ns quantum, so near the sample point the verdict depends on where the edge falls in the quantum, a band of 8 / 16 clocks; at 125 kbit/s it shows as isolated flags before the steady ones.
