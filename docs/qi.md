# Qi communication (receiver to transmitter)

| File | Role | Words |
|---|---|---|
| `firmware/qi.pe` | Hart 0: the Power Receiver's sender (2 kHz differential bi-phase, 11-bit bytes with odd parity, preamble, header, message, checksum). Hart 1: the Power Transmitter's decoder (start bit after at least 4 preamble ONEs, re-timing on every bit boundary, parity, stop bits, the message size from the header, the checksum). | 268 of 512 (hart 1 starts at word 69) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`shout`, `shin` as a pin test, `waitp`, `waitp.to`, `tsetr`/`twait`, the CRC unit as a parity counter, the host FIFO, the data memory); the RTL is unchanged. The pin carries the modulation state at logic level (after the Power Transmitter's demodulator, or before the Power Receiver's modulator); the power transfer and the analog demodulation are outside the chip. Both harts can use the one pin, so the sender talks to the decoder on one chip. Checked in simulation only, not on a board.

Section and table numbers are those of the Qi Wireless Power Transfer System Power Class 0 Specification, Parts 1 and 2: Interface Definitions, Version 1.2.3 (Wireless Power Consortium, February 2017).

| Spec item | Section | Firmware |
|---|---|---|
| Differential bi-phase: each bit aligned to a period tCLK of fCLK = 2 kHz +-4 %; a ONE has transitions at the rising and the falling clock edge (start and middle of the bit), a ZERO one at the rising edge | 5.2.2.2, Figure 36 | `sbit` (half-bit grid, 250 us); decoder `pre`, `rbit` |
| 11-bit bytes: start bit ZERO, 8 data bits LSB first, odd parity (ONE when the byte has an even number of ONEs), stop bit ONE | 5.2.2.3, Figure 37 | `tb0`..`tb2`; decoder `rby` |
| Packet: preamble of 11 to 25 ONEs, header, message, checksum | 5.2.2.4, Figure 38 | `PRE` (default 11) |
| The Power Transmitter takes a Packet only after at least 4 preamble bits followed by a start bit, with no parity error, with the stop bit of the checksum and a consistent checksum; otherwise it discards it | 5.2.2.4 | decoder status 0 to 4 |
| Message size from the header | 5.2.2.4.1, Table 25 | `msize` |
| Checksum: the header XOR all message bytes | 5.2.2.4.3 | `tc1`, `rend` |
| Packet types used in the tests: Control Error (03h), 8-bit and 24-bit Received Power (04h, 31h), Configuration (51h), Identification (71h) | Table 26 | (the host gives the bytes) |

Not implemented: the power transfer phases and their timing (ping, identification and configuration, power transfer, end power transfer), the PTx-to-PRx FSK channel of later versions, the analog modulation (amplitude of the Power Signal) and its demodulation.

## Pins

| Constant | Default | Use |
|---|---|---|
| `PIN` | P0 | the modulation state at logic level (the sender drives it; the decoder reads it) |

## Timing

The sender changes the pin on a half-bit grid of the timer (6250 ticks, 250 us at 2 kHz); both levels of a bit are worked out before its first wait, so every change comes one instruction after a `twait`. The decoder counts transitions less than 3/4 bit apart in the preamble (a bit start and a bit middle look the same there); the first gap of more than 3/4 bit after at least 8 such intervals is the start bit, and the transition that ends it is the first bit boundary. From there it samples each bit at 3/4 of the bit time after its boundary (a level different from just after the boundary is a ONE) and waits up to half a bit for the next boundary, so every bit re-times it.

## Host interface

Sender (hart 0): FIFO [header, message bytes] (the size from Table 25); the checksum and the preamble are added. Decoder (hart 1): [status, header, message bytes] for each Packet; status 0 ok (bytes follow), 1 parity error, 2 a stop bit missing, 3 checksum, 4 a transition missing (no bytes follow these).

| Address | Use |
|---|---|
| `0x00`, `0x01` | half bit time in ticks (0: 6250, 2 kHz) |
| `0x02` | preamble ONEs sent (0: 11) |
| `0x03`, `0x04`, `0x05` | counts: Packets sent, Packets received correctly, Packets dropped |

## Words

| Part | Words |
|---|---|
| Sender: set-up | 6 |
| host packet, checksum, preamble, bytes, parity | 51 |
| one bit on the half-bit grid | 12 |
| Decoder: set-up | 4 |
| preamble and start bit | 37 |
| bytes, parity, stop bits, message size | 43 |
| checksum, report, errors | 28 |
| one bit after a boundary | 29 |
| Shared: bit times, preamble length | 31 |
| message size (Table 25) | 27 |
| Total | 268 |

## Tests

`test/test_qi.py` (cocotb). The Power Transmitter decoder model and the Power Receiver encoder model are written from the specification sections above. Only the pin, the host bytes, the status codes and the data memory addresses are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_qi

| Test | What | Result (2026-11-12) |
|---|---|---|
| `test_qi_sender` | 2 kHz: Control Error and 24-bit Received Power with 11 preamble bits, Control Error with 25; the model decodes the transitions | PASS: headers 03h, 31h, 03h with preambles 11, 11, 25; odd parity and the XOR checksum right; every transition on the 12500-clock (250 us) grid from the first, so bits of 25000 clocks (500 us, fCLK 2.000 kHz) |
| `test_qi_decoder` | The decoder against the PRx model: Control Error at fCLK 2.00, 1.92 and 2.08 kHz (+-4 %); Configuration after 4 preamble bits; 8-bit Received Power after 25; a parity error; a bad checksum; a checksum byte without its stop bit; a Packet that breaks off inside a byte; 3 preamble bits | PASS: all three rates decoded; 4 and 25 preamble bits taken; parity error status 1, checksum status 3, missing stop bit status 2, broken-off Packet status 4; nothing reported and no counter moved after 3 preamble bits; counters 5 received, 4 dropped |
| `test_qi_loopback` | Both harts at 20 kHz (half bit 625 ticks): Identification and Configuration packets | PASS: `0, 71h 12h 00h 45h 67h 89h ABh 00h` and `0, 51h 05h 00h 00h 14h 00h` |

## Controls

Each change was made in a copy of `qi.pe` and run with `QI_FW` pointing at it. All fail:

| Change | Test | Caught by |
|---|---|---|
| Sender with even parity | `test_qi_sender` | the model finds parity errors in the first packet |
| Sender at 2.2 kHz (half bit 5682 ticks, outside 2 kHz +-4 %) | `test_qi_sender` | transitions off the 250 us half-bit grid |
| Decoder takes a start bit after 2 preamble ONEs instead of 4 | `test_qi_decoder` | in the checksum byte of the packet with a parity error, two ONEs and a ZERO are taken as a preamble and a start bit: a stray status 4 is reported where the next packet's status 3 was due |

## Limits

- Logic level only: no power signal, no amplitude modulation, no demodulator.
- The protocol phases and their timeouts are left to the host.
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| Qi Wireless Power Transfer System Power Class 0 Specification, Parts 1 and 2: Interface Definitions | Version 1.2.3, February 2017 (Wireless Power Consortium) | everything above (original text) |
