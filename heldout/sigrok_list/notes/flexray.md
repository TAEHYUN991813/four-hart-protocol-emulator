<!-- sigrok row flexray: source, judgement and limits of the row where the chip is a FlexRay node transmitter (header CRC given by the host, frame CRC computed by the firmware) -->
# flexray (batch D, number 51)

- Role of the chip: the transmit side of a FlexRay node (the logic signal that the communication controller puts on TxD of the bus driver). Hart 0 packs 5 header bytes from the header fields and header CRC given by the host, computes the 24-bit frame CRC in software, and sends it with TSS (5 bits), FSS, BSS before each byte, and FES. P0 = TxD (rest HIGH).
- Firmware: `fw/flexray.pe`, 79 words. Planted bug: `fw/flexray_bug.pe` (frame CRC initial value 0xFEDCBB instead of 0xFEDCBA, 79 words).
- Test: `heldout/sigrok_list/test/test_flexray.py`. One static data frame (ID 348, sync·startup 1, payload 3 words = 6 bytes, cycle 37). Before the start the host (test) writes into data memory the indicator bits, ID, length, cycle, payload, and the header CRC computed in advance as the specification says.

## Source
- FlexRay Communications System Protocol Specification Version 2.1 Revision A (2005-12-15) was read on the web (a registered copy on a university web site; only read, not put in the repository). Places used: 3.2.1.1 Frame encoding (TSS is LOW for gdTSSTransmitter, FSS is one HIGH bit, BSS is HIGH then LOW, a byte is BSS + 8 bits, FES is LOW then HIGH), chapter 4 frame format (order of header fields, payload length is the number of 2-byte words), 4.2.8 (the header CRC is x^11+x^9+x^8+x^7+x^2+1 over sync, startup, frame ID and payload length, initial value 0x01A; "The CC shall not calculate the header CRC for a transmitted frame", it is computed offline and given as configuration), 4.5.1 CRC algorithm, 4.5.3 (frame CRC polynomial 0x5D6DCB, channel A initial value 0xFEDCBA, header and payload in bit order), appendix B (gdTSSTransmitter 3~5 bits at 2.5 Mbit/s).
- The test model was written from these sections. It computes the CRCs bit by bit from the list of exponents of the generator polynomial (no decoder code was copied).

## Judgement
| Check | Result |
|---|---|
| `run_row.sh flexray` | PASS |
| `judge_row.py flexray` | AGREES (decoded 11 of 11: Frame ID, Payload length, Header CRC 0x4F7 (OK), Cycle, data byte 6, Frame CRC 0x404E5E (OK); the flipped record differs) |
| `FW=flexray_bug.pe run_row.sh flexray` | FAIL (frame CRC differs from the specification value) |
| late flag | 0 |

- The test looks at: whether every edge is on a 400 ns grid from the TSS start (the transmitter runs on its clock, so tolerance 0), TSS of 3~5 bits, FSS, BSS (HIGH, LOW) 14 times, FES (LOW, HIGH), no edge after FES, the header fields, the header CRC (whether the value given by the host is on the wire as it is, and the specification value), the payload, the frame CRC.
- expect: `flexray:channel_type=A:bitrate=2500000`, annotations id, length, header-crc, cycle, data-byte, frame-crc. Flip: 200 ns in the middle of the MSB bit of the first payload byte (data and frame CRC change).
- Speed: slower (specification 10 Mbit/s). 2.5 Mbit/s is 10 ticks per bit. There are 5 instructions in the one bit time at the end of a byte, so 5 Mbit/s (5 ticks) is one tick short, and 10 Mbit/s (2.5 ticks) does not fit the tick unit of a hart and needs a Protocol Block (not tried).

## What the decoder does not look at
- Bit time (the decoder sets the bit width by an option and aligns only on falling edges), the range of the TSS length, the value of FES (it only looks at the place and annotates), the relation of payload preamble and null frame, who computed the header CRC, the dynamic segment, CAS and symbol window, channel B, the bus driver side (TxEN, differential signal), and all of receiving, startup and clock synchronisation. This row is only one transmitted frame.

## First failures and why
1. In the transmit loop the pin writes were spread over the 1st, 2nd and 4th instruction after twait, so edges left the grid (caught by the test's "edge off the bit grid"). All pin writes were moved right after twait, and the next byte is now prepared during the last bit of the previous byte.
2. The length field was shifted left once more than it should be and went out with length 6 (the test caught it as (348, 6, 37)). One `shl` was removed.
3. The first version used the direct address 0xA0 and peasm rejected it (`ld rd, addr` is 0..127). The frame was moved to data memory from number 8.
4. The first passing version computed the header CRC with the CRC unit of the chip (left-aligned as 0x385<<5, 0x01A<<5; the value 0x4F7 was the same as the specification model and the decoder). After reading specification 4.2.8, to follow the rule that a transmitting controller does not compute the header CRC, it was changed to use the value the host computes offline and gives (the planted bug was also moved from the header CRC initial value to the frame CRC initial value), the TSS range check was narrowed from 3~15 to the 3~5 of 2.5 Mbit/s, and it was run again.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
