# G6(c) prediction, written before the run: the chip finds the KD240 CAN controller's sample point

**Board run on branch int7 bitstream (f6358b91, chip src cd1f117: F5t-d66 + int7, RTL_REV 0x06), not on the bitstream of the submitted chip F5t-d66 (RTL_REV 0x05); kept as a record of the branch.**

Committed before any board run of this experiment (2026-11-18). The run uses the int7_f5t RTL (cd1f117) ZCU104 bit f6358b91.

## Set-up

- Node under test: the KD240 PS CAN (Xilinx CANPS hard block, Linux xilinx_can, clock 31.25 MHz), through the bench's 3.3 V transceiver on ZCU104 J55-2/J55-4, as in docs/can.md.
- Its bit timing is set explicitly to the finest quantum the block allows for 25 quanta per bit (tseg1 <= 16, tseg2 <= 8): `ip link set can0 type can tq 160 prop-seg 8 phase-seg1 8 phase-seg2 8 sjw 4` at 250 kbit/s (brp 5, 160 ns), and `tq 320` with the same segments at 125 kbit/s. Sample point (1 + 16) x tq: 2,720 ns at 250 kbit/s, 5,440 ns at 125 kbit/s (68 %). The values read back with `ip -details` go into the run record.
- Chip: core 0 runs firmware/can_dist.pe (harts 0 and 1), disturbing bus bit 21 of every frame (the second data bit of ID 0x123 with data F7 3C) with a dominant pulse one clock longer each frame; core 1 runs firmware/can_gen.pe at the same bit rate only to acknowledge the KD240's frames (the KD240 needs an ACK, and can_dist does not give one). Stop after 4 flags in a row (ESTOP 4) so the KD240 stays error active (its flags stay dominant).
- The KD240 script only sends the same frame (ID 0x123, F7 3C) every 30 ms; it does not know the pulse length. The chip chooses every length and judges every frame (error flag within 2 bits after the pulse, 5.5 bits long).

## Prediction

The node resynchronises on the pulse's falling edge and samples SP after it (docs/can_dist.md, "Why the first flagged length is the sample point"), so the first length with a flag is D* = floor(SP / 20 ns) + 1 when the node's edge detection is exact. The CANPS block works on a 160 ns (or 320 ns) quantum: it sees the edge at the quantum after the edge, so its sample point after the edge is between SP - tq and SP.

| Bit rate | SP | D* (exact edge) | Predicted range for the chip's threshold (tq quantisation, then +-2 clocks for the transceiver's rise/fall asymmetry) |
|---|---|---|---|
| 250 kbit/s | 2,720 ns | 137 | 127 to 139 |
| 125 kbit/s | 5,440 ns | 273 | 255 to 275 |

Pass: both thresholds inside their ranges, and the threshold moves by 136 +- 18 clocks between the two bit rates (the node's sample point moves; the chip's settings move with the bit rate only). Every map entry below the threshold 0, at and above it 1, up to ESTOP.

Sweeps: 250 kbit/s lengths 120 to 159 (D0 120, NPTS 40); 125 kbit/s lengths 245 to 284 (D0 245, NPTS 40).
