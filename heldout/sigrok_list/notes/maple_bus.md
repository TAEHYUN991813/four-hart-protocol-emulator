<!-- sigrok row maple_bus: source, judgement and limits of the row where the chip is a SEGA Dreamcast Maple bus host (command frame transmission) -->
# maple_bus (batch D, number 50)

- Role of the chip: the transmitter of a Maple bus host (the Dreamcast console side). Hart 0 sends two command frames with a sync pattern, phase 1/2 bits (the two wires take turns as clock and data), XOR checksum and end pattern: get condition (command 9, function code 1) to the controller (address 0x20), and device info request (command 1) to the same device. P0 SDCKA (pin 1), P1 SDCKB (pin 5).
- Firmware: `fw/maple_bus.pe`, 64 words. Planted bug: `fw/maple_bus_bug.pe` (does not put the first byte (size) into the checksum, 67 words).
- Test: `heldout/sigrok_list/test/test_maple_bus.py`. The response (device → host) and turning the bus direction were not done (transmission only).

## Source
- The official specification (SEGA) is not public. Two pages of Dreamcast documentation were read on the web: "Maple bus wire protocol" (mc.pp.se/dc/maplewire.html: rest = both wires high; sync = pin 1 low, pin 5 low/high four times, pin 1 high, pin 5 low; in phase 1 pin 1 is the clock and pin 5 the data (at the start pin 1 high, pin 5 low; after the data is stable pin 1 low; then pin 5 high), phase 2 swaps the wires; MSB first; a group of 4 bytes is sent with the byte order reversed; checksum = XOR of the bytes; end = phase 2, 1, 1 (bits 1 0 0); phase 0.5 µs, 2 Mbit/s) and "Maple bus" (mc.pp.se/dc/maplebus.html: frame header word = command (31-24), receiver address (23-16), sender address (15-8), number of additional words (7-0), big endian; console port A = 0x00, main device of port A = 0x20; command 1 device info, command 9 get condition with function code 1 (controller)).
- The test model was written from these two pages. The number in the original for how long the data line must stay still before and after the clock fall is broken text ("at least ��s") and cannot be read, so the test set 200 ns itself.

## Judgement
| Check | Result |
|---|---|
| `run_row.sh maple_bus` | PASS (44 s) |
| `judge_row.py maple_bus` | AGREES (decoded 18 of 18: Start pattern, Size, SrcAP, DstAP, Cmd, Data x4, Cksum, End pattern; the second frame too; the flipped record differs) |
| `FW=maple_bus_bug.pe run_row.sh maple_bus` | FAIL (checksum of the first frame read by the model differs from the XOR) |
| late flag | 0 |

- The test looks at the 4 SDCKB falls of the sync, whether phase 1/2 strictly alternate, the levels of both wires at the start of each phase, the data line held for 200 ns, the end pattern (1 in phase 2, 0 in the two phase 1, both wires high), number of bytes = 4 x (size + 1) + 1, the checksum.
- expect: decoder annotations start, end, size, source, dest, command, data, checksum. Flip: the data line 100 ns before and after the clock fall that samples the LSB of the receiver address byte (0x20) of the first frame.
- Speed: slower (specification 2 Mbit/s). One phase is three steps (data, clock fall, return of the other wire) x 7 ticks = 840 ns, 1.19 Mbit/s. The step is 7 ticks because the 6 instructions that read the next byte at the end of a byte must fit in one step. Reading the next byte ahead in an earlier step looks as if it would allow a step of 4 ticks (480 ns/phase, 2.08 Mbit/s), but this was not tried.

## What the decoder does not look at
- All timing (phase length, data hold time), the start levels of phase 1/2, the meaning of the byte order (the decoder only names the first four bytes in turn Size, SrcAP, DstAP, Cmd: it does not look at the rule that the bytes inside a word are sent reversed), the meaning of commands and response time, taking the bus (turning the host/device direction). A wrong checksum is reported by an annotation, but it was not put into the judged text (the test looks at it directly).

## First failures and why
- In the first version the chip and the decoder both passed, but after reading maplebus.html it turned out that the data word (function code 0x00000001) had been sent big endian as 00 00 00 01. The original says that a group of 4 bytes is sent reversed (the same rule by which the header word goes out starting with size), so it was fixed to 01 00 00 00 and the three checks were run again (the table above is after the fix). The decoder does not look at the byte order, so both versions were AGREES.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
