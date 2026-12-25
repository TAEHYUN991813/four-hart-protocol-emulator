# CAN FD data phase and a bit engine (A6, A9): design and tick budget

**Status: design only.** This page is the design and the tick calculation for a hardware bit engine that would carry the CAN FD data phase. No RTL, firmware or test for it exists on branch `int4`; the RMII (A10) and SpaceWire (A11) line units were done first and took the time. `firmware/can.pe`, `firmware/can_gen.pe`, `test/test_can.py` and `test/test_can_gen.py` are unchanged. Nothing on this page is measured unless it quotes `docs/can.md`; the area figure is an estimate.

Sources:

- Bosch, "CAN with Flexible Data-Rate", Specification Version 1.0, 17 April 2012 (the copy Bosch published at `bosch-semiconductors.de/media/pdf_1/canliteratur/can_fd_spec.pdf`, retrieved from the Internet Archive; MD5 `5f7e2c96b66b1941021d34a8fa1eb917`). Frame format (3), CRC (3.2.x, CRC_RG pseudocode), fixed stuff bits (5), bit timing and the switch at the BRS and CRC delimiter sample points (8), transceiver delay compensation (8.1).
- ISO 11898-1:2015 is sold only and was not obtained. Its differences from Bosch 1.0 are taken from two secondary sources read for this page: P.-S. Murvay, "Lecture 05 CAN-FD", Politehnica University of Timisoara (`aut.upt.ro`; copy in the scratch `int4/specs/canfd2/`, MD5 `5b9d1479666b40335ad762be601bb507`), and the Linux kernel patch "can: length: fix bitstuffing count" (V. Mailhol, June 2023, which quotes ISO 11898-1:2015 <private address> and 10.5). Both give the stuff bit count field (the count of dynamic stuff bits modulo 8 in a 3-bit Gray code, then a parity bit) and fixed stuff bits in the CRC field (the patch: one before the stuff count, then one after every four bits, 6 with CRC-17 and 7 with CRC-21). The lecture and Bosch 1.0 (3.2) both say dynamic stuff bits are part of the CRC in FD frames; the lecture and Wikipedia "CAN FD" both give CRC-17 up to 16 data bytes and CRC-21 above, and DLC 9 to 15 as 12, 16, 20, 24, 32, 48, 64 bytes.
- Not confirmed: the CRC initial value of ISO CAN FD. Bosch 1.0 sets CRC_RG to 0 (3.2). Whether ISO 11898-1:2015 kept it was not found in two secondary sources (a search found patent filings that propose a non-zero start, which were not read). This must be settled, for example from a CAN FD controller manual that documents its ISO and non-ISO modes, before the CRC is built.

## Why the data phase needs hardware

The firmware CAN node (`can_gen.pe`, `docs/can.md`, Measured rates) needs at least 46 ticks per bit to send: 36 from the bit start to the readback at the sample point (the bookkeeping of the bit and the choice of the next one) and 10 after it; receiving needs SP - SJW >= 31 ticks. It reaches 500 kbit/s both ways (50 ticks, since 2026-11-18; before that the transmit budget was 71 ticks and sending stopped at 333.3 kbit/s).

| Data bit rate | Bit time | Clocks per bit | Ticks per bit | Against the 46-tick firmware budget for sending |
|---|---|---|---|---|
| 1 Mbit/s | 1,000 ns | 50 | 25 | 1.8 times too short |
| 2 Mbit/s | 500 ns | 25 | 12.5 | 3.7 times too short |
| 4 Mbit/s | 250 ns | 12.5 (not whole) | 6.25 | |
| 5 Mbit/s | 200 ns | 10 | 5 | 9.2 times too short |
| 8 Mbit/s | 125 ns | 6.25 (not whole) | 3.1 | |

At 2 Mbit/s a hart has 12.5 instructions per bit for sampling, destuffing, CRC and field tracking; `can_gen.pe` uses about 60. So the bit-level work of the data phase must be hardware. Rates whose bit is not a whole number of clocks (4 and 8 Mbit/s at 50 MHz) need a fractional bit counter like the Protocol Block's or are not offered; 2 and 5 Mbit/s are whole (25 and 10 clocks).

The switch itself is also below a tick: the bit rate changes "immediately after the SAMPLE POINT" of BRS and of the CRC delimiter, and the two bits around each switch together last one nominal plus one data bit (Bosch 1.0, 8). A firmware handing the line to hardware at the BRS sample point would move the switch by up to two clocks (one tick) plus its own latency, so the arbitration phase cannot stay in firmware while the data phase is hardware: one bit timer must run the whole frame. That makes the engine a frame engine, with the firmware above it.

## Proposed engine (A6) and its use for CAN FD (A9)

A6, a bit engine on two protocol pins, as the USB unit of `333edc3a` was, selected by `LINE_CFG[7:5]` = 4 (a field value that selects none, [architecture.md](architecture.md); 0 keeps every existing firmware on the same pins):

- Bit timer: two configurations (nominal, data), each a prescaler and the segments of Bosch 1.0, 8 (SYNC_SEG 1 tq, PROP_SEG + PHASE_SEG1 up to 33 tq nominal and up to 16 data, PHASE_SEG2, SJW), hard sync at SOF, resynchronization on recessive-to-dominant edges in both phases, switch to the data configuration at the sample point of a recessive BRS and back at the sample point of the CRC delimiter or at an error.
- Bit coding: NRZ with CAN stuffing (a complement after five equal bits) or NRZI with USB stuffing (a 0 after six 1s), as a mode bit, so that the same serializer could later serve other stuffed lines; fixed stuff bits (after every fourth bit of the CRC field, the complement of the bit before) in CAN FD mode.
- CRC: one 21-bit register with the CRC-15, CRC-17 or CRC-21 polynomial (`0x4599`, `0x3685B`, `0x302899`, Bosch 1.0, 3.2), chosen by FDF and the DLC, fed with the stuff bits in FD frames and without them in classic frames; the stuff bit counter (mod 8, Gray-coded, parity) appended before the CRC.
- Transmitter delay compensation (Bosch 1.0, 8.1): the delay from TXD to RXD measured at the FDF-to-res edge, a secondary sample point at that delay plus half a data bit, a bit error checked there in the data phase.
- Frame buffer: the transmit frame (ID, control bits, DLC and up to 64 data bytes) and the received frame in the 128-byte frame buffer, as for Ethernet; the engine reads and writes it through the existing ports. ACK slot driven by the engine.
- Firmware (above the engine): what to send and when to repeat it, acceptance filtering, error counters (TEC, REC), error passive and bus-off, the host protocol. These run per frame, not per bit.

### Tick budget with the engine

| Work | Rate at 2 Mbit/s data, 500 kbit/s nominal | At 5 Mbit/s data | Done by |
|---|---|---|---|
| Sample, stuff, CRC, field position | one bit per 12.5 ticks (5 ticks at 5 Mbit/s) | | engine |
| Rate switch at the BRS and CRC delimiter sample points | within one clock | | engine |
| Error flag after a stuff or bit error | at the next bit | | engine |
| A data byte to or from the frame buffer | one per 8 bits plus stuff: at least 50 ticks (20 ticks at 5 Mbit/s) | | engine (the buffer port has one word per clock) |
| Filling a 64-byte frame before sending | 64 `st`: about 70 ticks | | firmware, before the start |
| Handling a received frame (filter, counters, host record) | one frame per at least 47 nominal plus 8 x 64 data bits | | firmware, after the end |
| Next request after an ACKed frame | the 3-bit intermission at 500 kbit/s: 150 ticks | | firmware |

With the engine, the firmware's work is per frame and has at least a hundred ticks per step, which a hart has.

## Pins and transceiver

The same as the CAN firmware: P0 = TXD, P1 = RXD of a CAN FD transceiver, dominant = 0, the engine owning P0 and P1 while selected (as the USB unit of `333edc3a` did, with the pad rule of [dual_role.md](dual_role.md#pad-timing) for the change of owner). The transceiver must be rated for the data rate; its loop delay from TXD to RXD is what transmitter delay compensation is for (at 5 Mbit/s the bit is 200 ns).

## Verification plan

- An independent CAN FD node model written from Bosch 1.0 and the ISO differences above: frame builder (classic and FD, base and extended IDs, DLC 0 to 15, BRS 0 and 1, ESI), stuffing with fixed stuff bits, CRC-17/21 with the stuff bits, the stuff count, bit timing with two rates and the switch at the sample point, a loop delay on RXD, ACK.
- Tests: the model's CRC and stuff count against published example frames (to be found; CiA or a vendor application note); TX at 500 kbit/s / 2 Mbit/s and 500 kbit/s / 5 Mbit/s with every DLC, each bit's length measured in clocks, the BRS and CRC delimiter bits of intermediate length (their sum one nominal plus one data bit, Bosch 1.0, 8); RX with +-0.5 % rate offset and a 150 ns loop delay; arbitration against classic frames; errors (stuff, fixed stuff, CRC, stuff count, bit error at the secondary sample point) giving an error flag at the next bit; `test_can` and `test_can_gen` unchanged with the field at 0.
- Planted bugs: stuff bits left out of the CRC; the switch one tq after the sample point; Gray coding left out of the stuff count; fixed stuff bit with the same value as the bit before; no secondary sample point.
- Formal: the stuffing rule on the line, bit lengths per phase, the two intermediate bits, TXD released after a reset until a start.

## Estimate

From the parts above (two bit timers about 30 flip-flops, serializer and stuffing about 20, CRC 21, field sequencer and buffer pointers about 40, delay compensation about 15) the engine would be about 130 flip-flops and, by comparison with `pe_rmii` (15,357 um^2, no longer in the RTL) and `pe_usb_fs` (13,110 um^2), roughly 15,000 to 20,000 um^2. Not synthesized.

## What remains

Everything but this page: the RTL, the `LINE_CFG` value 4 in `pe_hostif` and the top level, the CAN FD firmware, the model and tests, the controls, the formal properties, the area measurement, and the ISO CRC initial value.
