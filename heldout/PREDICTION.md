<!-- Prediction of the third blind round; written by the director, who implements no pick. Fixed before drand round 6723326. -->
# Prediction for the third blind draw (commitment v4, drand round 6723326 of the chain 8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce, 2026-12-13T03:00:00Z)

Written by the director, who does not implement any pick, on 2026-12-10, before the round's value exists.
It is based only on the candidate rows (`heldout/candidates.tsv`) and on the chip as frozen
(`src` tree `a5e5cff8`): 50 MHz single clock; per core 1024 x 16-bit program memory and 128 bytes of data memory;
core 0 also owns the 128-byte frame buffer, the capture memory and the 10BASE-T line units; the Protocol Block
(configurable NCO, half-clock edges, fine delay taps, CRC / stuffing / line code). A wrong prediction stays as written.

`shortest_unit_ticks` is read as 50 MHz clock periods per shortest bit or symbol.
"PB" means the pick is expected to need the Protocol Block rather than firmware edges alone.

## 1. Per candidate

| id | prediction | PB | reason |
|---|---|---|---|
| mbus | pass | no | UART-like 8E1 at 2604 ticks per bit; the slave's answers are short fixed frames with a checksum |
| psram_qpi | partial | yes | device role at 25 ticks per clock, following the host's clock on four data lines; the QPI enter and the read path are the risk, writes are easier |
| dht22 | pass | no | 650 ticks per unit, one line, both roles are pulse-width timing |
| hx711 | pass | no | host role: the chip drives the clock, so it can choose a slower one; the gain is the pulse count |
| psx_pad | partial | yes | pad role follows the console's clock at 50 ticks per bit and must place the acknowledge pulse in time; the console role is easier |
| cbm_iec | pass | no | 500 ticks per unit, handshake bus; EOI is a timeout rule |
| amiga_kbd | pass | no | 500 ticks, handshake and resynchronisation are slow |
| lanc | pass | no | 2604 ticks per bit, byte slots aligned to the frame start |
| seatalk1 | pass | no | 9-bit frames at 5208 ticks; collision detection reads back the line |
| mdb | pass | no | 9-bit mode bit at 2604 ticks; the response-time limit is long against the clock |
| cctalk | pass | no | one wire with echo at 2604 ticks; checksum is a byte sum |
| loconet | pass | no | 1500 ticks per bit; the CSMA/CD wait and backoff are timers in firmware |
| x10_tw523 | pass | no | 25000 ticks, envelopes against a zero-crossing input |
| rcmm | pass | no | 347 ticks per unit, pulse-distance symbols, logic level |
| tpi | pass | no | programmer role: the chip drives the clock (125 ticks) |
| sbw | pass | no | debug host: the chip drives SBWTCK at 62 ticks; the low-phase limit is long |
| c2 | pass | maybe | debug host at 25 ticks; strobes are host-driven, the read turnaround is the risk |
| ds1302 | partial | yes | device role follows the host's clock at 50 ticks with a bidirectional I/O and burst mode; the read turnaround is the risk |
| hdq | pass | no | 800 ticks per unit, one line, break and bit timing |
| em4100 | pass | no | Manchester at 6400 ticks, 64-bit frame with header and parity grid, both directions |
| kcs | pass | no | square waves at 1200 / 2400 Hz, bit framing in firmware |
| smpte_ltc | pass | maybe | biphase mark at 5208 ticks; the reader has to follow a varying rate, the edge-interval mode helps |
| pocsag | partial | no | encoder expected to pass; the BCH(31,21) decoder with correction may not fit the program memory and the time box |
| tm1638 | pass | no | host role at 50 ticks, the chip drives the clock; the DIO turnaround is slow |
| wol | pass | yes | line unit receive; the magic packet (102 bytes + header) fits the 128-byte frame buffer |
| lldp | pass | yes | line unit send; a minimal LLDPDU fits the frame buffer |
| sntp | partial | yes | UDP and IP checksums and an ARP answer are needed; a time source from the 50 MHz clock is coarse |
| tcp_echo | partial | yes | handshake, sequence numbers and checksum fit one connection; the close and retransmission may not fit the program memory and the time box |

Totals: 22 pass, 6 partial, 0 fail, 0 cannot tell.

## 2. Number of passes among 8

- Implied by section 1: 8 x 22 / 28 = 6.3 passes on average.
- Predicted range: **4 to 7 passes** of 8. The range is lower than the implied value because the 8-hour box,
  secondary sources (psx_pad, lanc, seatalk1, rcmm, smpte_ltc) and the absence of a second independent judge for
  some rows are not counted in section 1.

## 3. Expected failures and their causes

No candidate is predicted to fail outright. The six `partial` rows and their expected causes:
- psram_qpi, psx_pad, ds1302: speed in the device role (following an outside clock at 25 to 50 ticks per bit and turning a line around in time).
- pocsag, tcp_echo: program memory (1024 words) and the 8-hour box.
- sntp: a missing setting is not expected; the risk is the ARP and checksum work against the box.
The 128-byte buffer is not expected to limit any row.

## 4. Time per pick

- Slow single-line and handshake rows (mbus, dht22, cbm_iec, amiga_kbd, lanc, seatalk1, mdb, cctalk, loconet, x10_tw523, hdq, kcs, em4100): 2 to 4 hours.
- Host-clocked debug and device rows (hx711, tpi, sbw, c2, tm1638, rcmm, smpte_ltc): 3 to 5 hours.
- Device-role fast rows and line-unit rows (psram_qpi, psx_pad, ds1302, wol, lldp): 4 to 7 hours.
- pocsag, sntp, tcp_echo: 6 hours to the end of the box.
