# HDLC

| File | Role | Words |
|---|---|---|
| `firmware/hdlc.pe` | Bit-synchronous HDLC-like framing (RFC 1662 chapter 5). Hart 0 sends frames from the host with its own clock: flags as time fill, zero insertion, the 16-bit or 32-bit FCS, NRZ or NRZI, and an abort on request. Hart 1 receives on a clock from outside: flag hunt, zero deletion, FCS check, abort, short and misaligned frames; good frames go to two buffers in the data memory, or to the frame buffer (up to 128 octets), and are reported to the host. | 506 of 512 (hart 1 starts at word 311) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`low`/`high`, `shout.lsb`, `shin`, `waitp`, `tset`/`twait`, the CRC unit, `ld`/`st` on the data memory and the frame buffer, host FIFO); the RTL is unchanged. Checked in simulation only, not on a board.

The host chooses the line coding, the FCS and the receive buffer with `MODE` (data memory `0x0C`, written with `DATA_W` before the run; both harts read it at their start):

| `MODE` bit | Meaning |
|---|---|
| 0 | NRZI on TXD and RXD (a 0 bit changes the line level, a 1 keeps it), else NRZ |
| 1 | the 32-bit FCS (RFC 1662 C.3), else the 16-bit FCS (C.2) |
| 2 | long receive: one receive buffer, the frame buffer (128 octets with the FCS); the transmit buffer then moves to the data memory (95 octets) |

Section numbers below are those of RFC 1662, PPP in HDLC-like Framing (W. Simpson, July 1994).

| Spec item | Section | Firmware |
|---|---|---|
| Flag 0x7e at the start and end of every frame; one flag between two frames is enough | 3.1, 5.1 | transmitter: the last time fill flag opens a frame, the first one after it closes it; receiver: a closing flag also opens the next frame |
| Two flags in a row: an empty frame, silently discarded, not an FCS error | 3.1 | `rsix`: nothing counted |
| FCS-16 over every octet between the flags, complemented, least significant octet first | 3.1, Appendix C | CRC unit, reflected polynomial 0x8408, start 0xFFFF; the receiver compares the register with PPPGOODFCS16 0xF0B8 |
| FCS-32: PPPINITFCS32 0xFFFFFFFF, the complement sent least significant octet first, PPPGOODFCS32 0xDEBB20E3 | Appendix C.3 | `MODE` bit 1. The 16-bit CRC unit runs twice per octet (section "32-bit FCS with a 16-bit CRC unit"); the four octets of the register sit in the data memory |
| NRZI is the recommended alternative to NRZ (with the 32-bit FCS); the encoding itself is left to the DTE/DCE | 5.5 | `MODE` bit 0, with the convention of the Zilog SCC/ESCC user manual (NRZI: a 0 is a change of level, a 1 none) |
| A 0 after every five contiguous 1 bits, the last five bits of the FCS included; the receiver deletes it | 5.2 | `tbit`/`tstuf`, `tend`; `rb0` |
| Fewer than 4 octets, or more than six 1 bits at the end (abort): silently discarded, not an FCS error | 5.3 | counted apart (`RINV`, `RABT`), never reported as a frame. 5.3 gives the 4 octets for the 16-bit FCS only; with the 32-bit FCS the firmware asks for the same two data octets (6 octets in all) |
| Flags as inter-frame time fill; mark idle (15 or more ones) between flags accepted | 5.4 | the transmitter sends flags whenever it has no frame; the receiver hunts through ones |
| Octets least significant bit first | 5.5 | `shout.lsb`, `shr` + `or` 0x80 |

The physical layer is left to the DTE/DCE (5.5): the firmware uses the usual synchronous serial convention, data changed after the falling clock edge and sampled at the rising edge, NRZ or NRZI. Not implemented: address and control field checks (3.1 says frames with other values SHOULD be discarded; that is left to the host, which gets every frame with a good FCS), octet-stuffed framing (chapter 4).

## 32-bit FCS with a 16-bit CRC unit

The CRC unit holds 16 bits, so the 32-bit register R = H:L (C.3, reflected polynomial 0xEDB88320) is updated per octet d in two passes. With idx = L[7:0] ^ d and x = idx & 15 (the shifts kept to 8 bits):

- Hinj = H[7:0] ^ x<<4 ^ x<<5 ^ x<<6, the bits of H that shift into L during the octet;
- u = idx ^ H[7:0] ^ x<<4 ^ x<<5, chosen so that the second pass sees the feedback of the 32-bit register;
- L' = pass(L, 0x8320, d) ^ (Hinj << 8), H' = pass(H, 0xEDB8, u), where pass is the unit's LSB-first CRC of 8 bits with that polynomial.

It follows from the low byte of the polynomial (0x20: the feedback of bit k is idx bit k ^ the feedback of bit k - 6) and from the bits 3 to 5 of 0xEDB8 that reach L within one octet. `test_hdlc_model32` checks it against the C.3 table method for 20,000 random steps (and an offline run checked 200,000). One octet takes about 45 ticks (`c32t`, `c32r`).

## Pins

| Constant | Default | Use |
|---|---|---|
| `TXC` | P0 | transmit clock, driven by hart 0 |
| `TXD` | P1 | transmit data, driven by hart 0 |
| `RXC` | P2 | receive clock, from the other end |
| `RXD` | P3 | receive data |

All are push-pull. Assembling with `RXC` = `TXC` and `RXD` = `TXD` (`assemble(text, {"RXC": 0, "RXD": 1})`) makes one chip receive its own frames; only hart 0 drives the pins and hart 1 leaves its own pin registers released, so the wired AND of the two harts' registers is hart 0's drive.

## Timing

`HALF` is half a bit in ticks: 25 by default, 2 us per bit, 500 kbit/s. Every half bit is one `twait` period: TXC changes one tick after each period boundary and TXD one tick after the falling edge of TXC, so the clock halves are exactly `HALF` ticks and the data is stable for `HALF` - 1 ticks before the rising edge and `HALF` + 1 after it. The FCS is computed while the octets come from the host, during the time fill, and stored with the frame's pointer and count in three low halves of the flags that follow; the frame then needs no CRC work at all. The longest paths between two boundaries: 22 ticks for NRZ (preparing the frame start), 23 for NRZI (the first data bit after the opening flag), so `HALF` must be at least 23 (543 kbit/s) for NRZ and 24 (521 kbit/s) for NRZI; it was 21 before the FCS moved to the time fill. With the 32-bit FCS the half periods in which an octet arrives (about 45 more ticks for the two CRC passes) and the one storing the FCS are longer; this happens only in the time fill, between frames; inside a frame every half is `HALF` ticks.

The receiver has no timer: it waits for the rising edge of RXC (`waitp RXC,0` then `waitp RXC,1`, in a subroutine `rdb` that also undoes NRZI), samples RXD in the next tick and does the bit's work before the next rising edge. The longest work is after the bit that ends a flag (counter, report, buffer switch, CRC reset) and, with the 32-bit FCS, after the last bit of an octet (the two CRC passes, about 50 ticks). Measured with back-to-back frames and one flag between them, 50 % duty cycle: every frame right up to 769 kbit/s with NRZ (wrong at 800), 625 kbit/s with NRZI (wrong at 714), 312 kbit/s with the 32-bit FCS (wrong at 357), 278 kbit/s with NRZI and the 32-bit FCS (wrong at 312). Before the modes the receiver took 909 kbit/s with NRZ; the bit read became a subroutine with the NRZ/NRZI choice, and the end of a frame handles the two FCS sizes and buffer kinds.

## Transmitter (hart 0)

Host to chip (FIFO): `n`, then `n & 0x7F` data octets.

| `n` | Meaning |
|---|---|
| 1 to 127 | send a frame of `n` octets with its FCS |
| 0x81 to 0xFF | send `n & 0x7F` octets, then an abort (eight 1 bits, not stuffed) instead of the FCS and closing flag |
| 0, 0x80 | ignored |

The octets are taken into the frame buffer (`0x21` to `0x9F`, `n` at `0x20`; in long receive mode the data memory, `0xA1` to `0xFF`, `n` at `0xA0`, so `n & 0x7F` is at most 95 there) while flags go out, one octet at most per bit, so the line timing never waits for the host and the clock never stops. Each octet goes into the FCS as it arrives. Once all are in, three low halves of the following flags store the FCS as it will be sent (`0x08` to `0x0B`), set up the pointer, the count and the abort, and give the CRC registers their start values for the next frame; the frame starts after the flag in which the third step was done. A longer `n` than the buffer takes: its octets are read and dropped, nothing is sent. The frame counter `TFRM` (`0x15`) and the abort counter `TABT` (`0x16`) count what was sent; the transmitter answers nothing on the FIFO, which belongs to the receiver. The frame buffer is shared with the Ethernet blocks and the capture, which must stay idle while the transmitter runs (a store is dropped while they own it).

The transmitter does not refuse frames of fewer than 2 octets: a 1-octet frame has 3 octets with its FCS, and any receiver discards it (5.3).

## Receiver (hart 1)

Each good frame (FCS right, at least 2 data octets, a whole number of octets, at most the buffer: 48 octets with the FCS, or 128 in long receive mode) is left in a buffer, and one byte is pushed to the host FIFO. Two buffers in the data memory (`MODE` bit 2 clear): bits 5..0 the number of data octets (2 to 46, or 44 with the 32-bit FCS), bit 6 the buffer (0: `0xA0`, 1: `0xD0`); the buffers alternate after each good frame, so the host has until the end of the next good frame to read one with `DATA_R`. Long receive: the report is the number of data octets (2 to 126, or 124 with the 32-bit FCS), the frame is in the frame buffer, read with `CAP_R` (frame byte 2k is the high byte of word k), and the next frame overwrites it, so the host must read it before the next frame starts. If the FIFO is full, the report is dropped and `ROVR` counts it.

| Address | Use |
|---|---|
| `0xA0` to `0xCF` | buffer A, 48 octets (the frame and its FCS) |
| `0xD0` to `0xFF` | buffer B |
| `0x10` RGOOD | good frames |
| `0x11` RFCS | frames with a wrong FCS |
| `0x12` RABT | aborts: seven 1 bits after at least one octet of a frame |
| `0x13` RINV | frames shorter than the FCS plus 2 octets, not a whole number of octets, or longer than the buffer |
| `0x14` ROVR | reports lost because the FIFO was full |
| `0x15`, `0x16` | TFRM, TABT of the transmitter |
| `0x00` to `0x0B` | 32-bit FCS registers of the receiver and the transmitter, the FCS octets to send |
| `0x0C` | `MODE` |
| `0x0D` to `0x0F`, `0x17` to `0x1F` | the firmware's own (buffer base, FCS length, frame start step, largest `n`, saved registers) |

On six 1 bits the receiver judges the frame at once (octet alignment, length, FCS) and the next bit decides: 0 completes a flag and the judgement counts, 1 makes seven ones, an abort. A frame ending on an octet boundary leaves two bits of the current octet to go when the sixth 1 arrives (the flag's 0 and its first five 1 bits went in as data); any other count is a misaligned frame. Ones with no octet received (mark idle, or the receiver hunting) are not counted as aborts. After an abort the receiver hunts for the next flag.

## Words

| Part | Words |
|---|---|
| Transmitter: setup from `MODE` | 31 |
| Transmitter: flags as time fill, octets from the host with their FCS, too long `n` | 48 |
| Transmitter: frame preparation in three steps, CRC start values | 64 |
| Transmitter: NRZ data bits with zero insertion, FCS octets, end of frame | 45 |
| Transmitter: NRZI data bits, inserted zeros, end of frame, the flag from the level | 54 |
| Transmitter: frame counter, back to the time fill | 7 |
| Transmitter: abort (NRZ and NRZI) | 19 |
| Transmitter: 32-bit FCS of an octet (`c32t`) | 43 |
| Receiver: setup from `MODE` | 20 |
| Receiver: flag hunt | 8 |
| Receiver: frame start, bits, zero deletion, octets, buffer limit | 36 |
| Receiver: judgement at six ones (16-bit and 32-bit FCS) | 36 |
| Receiver: closing flag, counters, report, buffer switch, abort | 31 |
| Receiver: abort | 6 |
| Receiver: one bit, NRZ or NRZI (`rdb`) | 14 |
| Receiver: 32-bit FCS of an octet (`c32r`) | 50 |
| Total | 506 |

## Tests

`test/test_hdlc.py` (cocotb). The model is written from RFC 1662: the FCS table generators and computations of Appendix C (16-bit C.2, 32-bit C.3), an encoder (LSB first, zero insertion, flags), NRZI as the Zilog SCC/ESCC manual defines it, and a decoder that hunts flags bit by bit, deletes inserted zeros, finds aborts, and discards short frames, misaligned frames and empty frames as 3.1 and 5.3 say. Only the host interface (command, report byte, data memory addresses, assembler constants) is taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_hdlc

| Test | What | Result (2026-11-11) |
|---|---|---|
| `test_hdlc_model` | The model alone: the first and last eight table entries printed in C.2, entry 0x80 = 0x8408, the CRC-16/X-25 check value 0x906E of "123456789", the good FCS 0xF0B8 over 38 random frames, encoder and decoder agree, no six ones inside a stuffed frame | PASS |
| `test_hdlc_tx` | Hart 0 alone. Frames from the host: a PPP LCP frame, 0x7E and 0x7D octets, nine 0xFF, two octets, mixed runs of ones; an abort after 3 octets; `n` = 0 and 0x80; 60 random octets; 127 octets of 0xFF. The line is sampled at every rising TXC edge and decoded by the model. | PASS: the decoded events are exactly the 7 frames and the abort, in order, with right FCS and nothing else between them (only flags); 10852 TXC half periods, all 50 clocks; 1638 TXD edges, each exactly 2 clocks after a TXC fall; counters (7, 1); late flags 0 |
| `test_hdlc_tx_fastest` | Hart 0 alone, NRZ and NRZI: a frame whose last FCS bits are five ones (so a 0 is inserted before the closing flag), two 0xFF octets, an abort after 0x7E 0xFF, a frame right after the abort; `HALF` lowered from 25 one tick at a time until hart 0's late flag is set | PASS: NRZ never late down to `HALF` 23 (543 kbit/s), late at 22; NRZI down to 24 (521 kbit/s), late at 23; at every `HALF` that passed the frames decode right and every half period is 2 x `HALF` clocks |
| `test_hdlc_rx` | Hart 1 alone, model sender at 500 kbit/s. Good frames: LCP, ten 0x7E, 46 octets of 0xFF, two octets; three frames with one shared flag between them; an FCS one bit off; aborts of 7 and 14 ones; 3 octets; a frame 3 bits off the octet grid; 49 octets; two flags (empty frame); 15 and 20 ones of mark idle between flags; a frame after mark idle; a frame whose clock pauses for 300 us in the middle | PASS: every good frame reported with the right length and buffer and the right data in the buffer; the back-to-back frames in alternating buffers; the bad frames not reported, each moving only its own counter; counters (9, 1, 2, 3, 0) |
| `test_hdlc_rx_rates` | Hart 1 alone: three back-to-back frames (one shared flag) at rising rates, NRZ and NRZI with the 16-bit FCS (500 to 1000 kbit/s), NRZ with the 32-bit FCS (250 to 500 kbit/s), NRZI with the 32-bit FCS (250 to 357 kbit/s) | PASS: NRZ right at 500 to 769 kbit/s (wrong from 800); NRZI 500 and 625 (wrong at 714); FCS-32 250 and 312 (wrong at 357); NRZI with FCS-32 250 and 278 (wrong at 312) |
| `test_hdlc_loopback` | Both harts, `RXC` = `TXC`, `RXD` = `TXD`: five frames (up to 46 octets, also 46 octets of 0x7E), an abort, one more frame | PASS: each reported frame equals the one sent, buffers alternate, counters (6, 0, 1, 0, 0, 6, 1), late flags 0 |
| `test_hdlc_model32` (2026-11-11) | The model alone: the first and last entries of the C.3 table, the CRC-32 check value 0xCBF43926 of "123456789", the good FCS 0xDEBB20E3 over 38 random frames, NRZI round trips, and the two-pass method of the firmware (written from its header) against the table for 20,000 random steps | PASS |
| `test_hdlc_tx_modes` (2026-11-11) | Hart 0 alone in `MODE` 1 (NRZI), 2 (FCS-32), 3 (both) and 4 (long receive: transmit buffer in the data memory): three frames of `TX_FRAMES`, 40 random octets, an abort after 3 octets, a frame after it; in mode 4 also `n` = 100 (too long: dropped with its octets) and 95 octets. The line is NRZI-decoded when needed and decoded by the model | PASS: every mode decodes to exactly the frames and the abort sent (the dropped one absent); modes 1 and 4: every TXC half period 50 clocks; modes 2 and 3: 78 half periods of 98 to 176 clocks, all outside the frames (the CRC-32 in the time fill), every other one 50 clocks; every TXD edge 2 clocks after a TXC fall; late flags 0 |
| `test_hdlc_rx_modes` (2026-11-11) | Hart 1 alone in `MODE` 1, 2, 3, 4 and 7, model sender at 500 kbit/s (250 kbit/s with the 32-bit FCS): good frames (LCP, ten 0x7E, twenty 0xFF, and the longest the buffer takes: 46, 44, 44, 126, 124 data octets), an FCS error, an abort of 7 ones, a frame too short (3 octets, or 5 with the 32-bit FCS) and one too long | PASS: reports and buffers right (the long buffer read with `CAP_R`); each bad frame moves only its own counter and is not reported |
| `test_hdlc_loopback_modes` (2026-11-11) | Both harts: NRZI at `HALF` 25 (8, 46, 3 octets); NRZI, FCS-32 and long receive at `HALF` 50 (8, 95, 60 octets; at `HALF` 40 the receiver misses the first frame, see the receive rates) | PASS: every frame received as sent; late flags 0 |

## Controls

Each change was made in a copy of `hdlc.pe` and run with `HDLC_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| No zero insertion (`jz tstuf` removed) | `test_hdlc_tx`, `test_hdlc_loopback` | the model decodes aborts and misaligned frames instead of the 7 frames; in the loopback the chip receiver reports nothing for the first frame |
| FCS sent as the register, not complemented (the two `xor` with 0xFF removed) | `test_hdlc_tx` | every frame decoded as an FCS error |
| The receiver keeps the 0 after five ones (`jz rb` in `rb0` removed) | `test_hdlc_rx` | the first frame (LCP, it has 0xFF octets) is not reported |
| Seven ones taken as a flag, not an abort (`jnz rabort` removed) | `test_hdlc_rx` | the 7-one abort moves the invalid-frame counter instead of the abort counter |
| NRZI transmit without the level change (`xor r7, r4` removed in the NRZI bit) (2026-11-11) | `test_hdlc_tx_modes` | mode 1: the line decodes as six aborts, no frame |
| FCS-32 without the injected high byte (`xor r1, r2` removed in the first CRC pass of `c32t`) (2026-11-11) | `test_hdlc_tx_modes` | mode 2: every frame decoded as an FCS error |
| NRZI receive with the bit inverted (`cmpi r4, 1` made `cmpi r4, 0` in `rdb`) (2026-11-11) | `test_hdlc_rx_modes` | mode 1: the first frame (LCP) is never reported |
| Long receive keeps the 48-octet size (`ldi r5, 128` removed) (2026-11-11) | `test_hdlc_rx_modes` | modes 1 to 3 pass; mode 4: the 126-octet frame is not reported (counted as too long) |

## Limits

- Frame sizes (`ldx`/`stx` reach the whole 1 KB shared SRAM (docs/architecture.md; used by `nrf24.pe` and `spw_pb.pe`), so a longer buffer is allowed by the RTL but not used or tested by this firmware; the host has no command to fill SRAM pages 1 and 3 beforehand): to send, 127 octets (95 in long receive mode); to receive, 46 data octets in each of two buffers (44 with the 32-bit FCS), or in long receive mode 126 (124) in the frame buffer; a longer received frame is counted in `RINV`. The buffers take the upper data memory and the frame buffer, so Ethernet and the capture cannot run with this firmware, and the program takes 506 of the 512 words.
- The receiver reports a frame by one FIFO byte; with two buffers the host must read one before the next good frame but one has ended, in long receive mode before the next frame starts.
- Speed: sending 500 kbit/s by default, at most 543 kbit/s (NRZ) or 521 kbit/s (NRZI), lower than the 595 kbit/s before the modes; receiving up to 769 kbit/s (NRZ), 625 kbit/s (NRZI), 312 kbit/s (32-bit FCS), 278 kbit/s (NRZI and 32-bit FCS), against 909 kbit/s before the modes. RFC 1662 recommends 56 kbit/s to 2 Mbit/s for NRZ (5.5); the upper part of that range is out of reach.
- With the 32-bit FCS the time fill is not regular (a longer half period for each octet taken from the host), and the receiver is slower (the CRC passes after each octet).
- No address or control field checks, no octet-stuffed (asynchronous) framing. NRZI follows the SCC convention; the other one (a 1 changes the level) is not offered.
- An abort with no octet received yet (fewer than 8 bits after the opening flag) is not counted, because it looks like mark idle.
- Simulation only: no board, no gate-level run.
