# Error injector chosen by a table (UART, I2C, SPI)

The host writes a small table into the data memory: at which byte (and bit) of a transfer, which error, how many times. The firmware that plays the protocol puts exactly that error there, and the counterpart under test has to notice it at that place and react (a NAK and a retransmission, a NACK, an error status). Three firmwares, one hart each (board runs under Limits):

| Firmware | Role of the chip | Words of 512 | Errors it can put in |
|---|---|---|---|
| `firmware/inject_uart.pe` | UART transmitter of a packet (8E1, CRC-8 trailer), retransmits on NAK | 213 | data byte flip (also of the CRC byte), parity bit flip, low stop bit (framing), one bit longer or shorter, a glitch in a bit |
| `firmware/inject_i2c.pe` | I2C controller: write with SMBus PEC, then a read after a repeated START; repeats a failed attempt | 309 | byte flip (also of the PEC), early NACK of a read byte, STOP after a byte, repeated START before a byte, one SCL low phase longer or shorter, an SCL glitch |
| `firmware/inject_spi.pe` | SPI master (mode 0): data frame with CRC-8, then a status frame; repeats while the status is not 0 | 198 | byte flip (also of the CRC byte), CS raised early, one SCK low phase longer or shorter, one extra SCK pulse |

## Why the injector sits inside the emulating firmware

These firmwares were written on the 512-word RTL before the per-hart pin registers, where both harts wrote one shared pair of pin registers (`pin_out`, `pin_oe`) and the later write won. A second hart could therefore not add a fault to a line the first hart drives without taking the line over (its `rel` would also release the other hart's low). So the corruption is made by the same hart that runs the protocol: before each byte it looks up the table and changes that byte's bits, timing or framing itself. This covers the deliberately misbehaving device or controller of protocol exercisers (Prodigy, Corelis), but not "an independent second device that disturbs somebody else's traffic". The RTL now in `src/` (commit `422ec10`) has per-hart output registers combined as a wired AND ([dual_role.md](dual_role.md), `firmware/glitch.pe`), so a second hart could run this table against a foreign device's transfer; that is not done here, and the three injectors still corrupt their own traffic, unchanged.

## Table (data memory 0x10 to 0x1F, written with DATA_W before the run)

Four entries of four bytes:

| Byte | Name | Meaning |
|---|---|---|
| +0 | POS | wire byte index of the transfer, from 0 (see each protocol); 16 and above never match |
| +1 | TB | bits 3..0 the type, bits 7..4 the bit B the type acts on (only for the bit types) |
| +2 | VAL | value of the type (XOR mask, ticks) |
| +3 | CNT | how many more times; 0 = entry off. CNT drops by one each time an attempt reaches POS, so CNT = n corrupts n attempts that get that far. The host reads it back with DATA_R |

At the start of every attempt the firmware copies the entries with CNT > 0 into a per-byte plan (frame buffer bytes 0x40 to 0x7F), so the per-byte lookup costs three loads; two entries for one POS: the later one wins. Every type code means the same thing in all three firmwares:

| Type | Name | UART | I2C (controller) | SPI (master) |
|---|---|---|---|---|
| 1 | FLIP | wire byte XOR VAL; parity and CRC stay those of the true byte (a line error) | written byte, PEC or read address byte XOR VAL; the PEC stays that of the true bytes | byte XOR VAL; the CRC stays that of the true payload |
| 2 | PAR | parity bit inverted | - | - |
| 3 | NACK | - | a read byte that is not the last is NACKed (ACK to NACK), then STOP | - |
| 4 | STOP | stop bit sent low (framing error), then the line idles high | STOP right after this byte's ACK clock | CS raised after this byte (frame ends early) |
| 5 | RSTART | - | repeated START before this byte (written bytes 1 and up), then the byte unchanged | - |
| 6 | LONG | bit B lasts BIT + VAL ticks, all later edges move | SCL low phase of clock B lasts 2Q + VAL ticks (SDA change to SCL rise Q + VAL) | SCK low phase of bit B lasts H + VAL ticks |
| 7 | SHORT | bit B lasts BIT - VAL ticks | SCL low phase of clock B lasts 2Q - VAL ticks | SCK low phase of bit B lasts H - VAL ticks |
| 8 | GLITCH | the line inverted for VAL ticks from BIT/2 - VAL/2 ticks after the start of bit B | SCL pulled low for VAL ticks, Q + 9 ticks after the rise of clock B (in its high phase, after the sample point) | one extra SCK high pulse of VAL ticks, 10 ticks after the fall of bit B |

Bit numbering: UART B = 0 start, 1 to 8 data bits 0 to 7, 9 parity, 10 stop. I2C B = 0 to 7 the data clocks (0 = first, MSB), 8 the ACK clock; the glitch takes B = 0 to 7. SPI B = 0 to 7 (0 = first, MSB). A type that has no meaning for the protocol (a dash above) does nothing but still uses one count. One tick is 40 ns, so glitch widths and timing steps are multiples of 40 ns.

## UART (`inject_uart.pe`)

Pins: P0 = TX (to the receiver under test), P1 = RX (its one-byte answer, 8N1: 0x06 ACK, anything else NAK). One hart (CTRL = 1).

| Address | Name | |
|---|---|---|
| 0x00 | BIT | ticks per bit; 50 (500 kbit/s) in the tests. A GLITCH needs BIT/2 - VAL/2 >= 16 |
| 0x01 | LEN | payload bytes 1 to 8 (0x08 to 0x0F); wire byte LEN is the CRC-8 |
| 0x02 | MAX | attempts at most |
| 0x03 | TRY | firmware: attempts made |
| 0x04 | RES | firmware: the last answer (0x06, the NAK byte, 0 if none came within 4095 ticks) |

One attempt: LEN + 1 characters, each start, 8 data bits LSB first, even parity, one stop bit, 150 ticks of idle before each; the CRC-8 is x^8 + x^2 + x + 1, start 0, over the payload, computed with the `crc` instruction (polynomial `0x0700` left aligned). Then the firmware waits for the answer, and starts the next attempt after a NAK while TRY < MAX. Any byte from the host FIFO starts a packet; RES goes back to the host at the end. Every bit edge comes from a `twait` followed by a `tsetr` two ticks later, so each bit's length is set on its own: the long or short bit is exact and no other bit changes.

## I2C (`inject_i2c.pe`)

Pins: P0 = SCL, P1 = SDA, open drain (the firmware only pulls low or lets go; the test checks that it never drives high). No clock stretching is followed. One hart.

| Address | Name | |
|---|---|---|
| 0x00 | Q | quarter bit in ticks; 21 in the tests (tLOW = tHIGH = 2Q = 1680 ns, about 300 kHz). 14 or more, 18 + VAL or more for a GLITCH |
| 0x01 | WL | written bytes, the address byte (A6..A0, 0) first, 1 to 8 (0x08 to 0x0F) |
| 0x02 | RL | bytes read after the repeated START, 0 to 16, stored at 0xA0 |
| 0x03 | MAX | attempts at most |
| 0x04 | TRY | firmware: attempts made |
| 0x05 | RES | firmware, last attempt: bit 0 an ACK was due and SDA was high, bit 1 cut short by an injected STOP, Sr or NACK; 0 = clean |
| 0x06 | PEC | 1: the SMBus PEC (CRC-8 over the written bytes, address byte included) follows the written bytes |

Wire positions: 0 to WL - 1 the written bytes, WL the PEC (if PEC = 1), then the read address byte (address | 1, after a repeated START), then the bytes read (all ACKed but the last). Every clock is four events Q ticks apart: SCL falls, SDA changes, SCL rises, SDA is sampled (tHD;DAT = tSU;DAT = Q). Between bytes SCL stays high Q + 100 ticks (the ACK clock's high phase), the time the firmware needs for the next byte; START to the first fall and Sr to the next fall are 100 ticks too, and the bus is free 100 ticks after P. An attempt that got a NACK or was cut is repeated while TRY < MAX.

## SPI (`inject_spi.pe`)

Pins: P0 = SCK, P1 = MOSI, P2 = MISO, P3 = CS_N. Mode 0, MSB first. One hart.

| Address | Name | |
|---|---|---|
| 0x00 | H | SCK half period in ticks; 20 in the tests (625 kHz). 18 + VAL or more for a GLITCH |
| 0x01 | LEN | payload bytes 1 to 8 (0x08 to 0x0F); wire byte LEN is the CRC-8 |
| 0x02 | MAX | attempts at most |
| 0x03 | TRY | firmware: attempts made |
| 0x04 | RES | firmware: the device status read after the last data frame |

One attempt: the data frame (CS low, the LEN + 1 bytes, CS high), then a status frame (CS low, 0x05, 0x00, CS high) whose second MISO byte is the device status. Status not 0: the next attempt while TRY < MAX. SCK falls and MOSI changes one tick later; SCK rises and MISO is sampled. After the last rise of each byte SCK stays high 80 ticks (time for the next byte). CS falls 80 + H ticks before the first rise and rises H after the last fall.

## Counterpart models (in `test/test_inject.py`, from the protocol documents)

- UART receiver: a 16450/16550-class receiver as the Intersil 82C50A data sheet describes it: it finds the start bit on the falling edge, checks it in its middle and samples every bit once in its middle (the model samples 10 ns past the middle, so it never meets an edge the chip makes on the 20 ns grid); parity error when the even parity does not match, framing error when the stop bit is low. After a framing error this model waits for the line to go high before it looks for the next start bit (the PC16550D instead takes the low stop bit as the next start bit). Then the packet check (CRC-8 over the payload, check value 0xF4 of "123456789" asserted in the test), and the answer 0x15 (any error) or 0x06, sent 8N1 two bit times after the last stop bit.
- I2C target: NXP UM10204 Rev. 7.0: 3.1.3 (data stable while SCL is high), 3.1.4 (START, STOP), 3.1.5 (byte, ninth clock), 3.1.6 (ACK, NACK), 3.1.10 (address and R/W). Its SCL and SDA inputs pass a spike filter that suppresses pulses up to 50 ns (Table 10: tSP 0 to 50 ns in Fast-mode; note 8, "Input filters on the SDA and SCL inputs suppress noise spikes of less than 50 ns"); data valid 200 ns after a (filtered) SCL fall. It computes the SMBus PEC over every byte from the START and NACKs a wrong one (SMBus 3.2, 6.4 and 6.4.1: a target may NACK a wrong PEC, as `docs/smbus.md` cites). It records every byte with its position and ACK, every repeated START, the position of P, the controller's NACK of a read byte that was not the last, every SCL low phase and every suppressed spike. The test also measures every SCL low phase against Table 11 (Fast-mode tLOW 1.3 us).
- SPI device: mode 0 (MOSI taken at the SCK rise, MISO changed 50 ns after the fall, frame = CS low). At CS rise a data frame gets a status: bit 1 when the bit count is not a multiple of 8, else bit 2 when it is not LEN + 1 bytes, else bit 0 when the CRC-8 is wrong; 0 otherwise. A 16-bit frame starting with 0x05 is a status read: the status comes as its second byte. The model also records every SCK low and high phase. Its minimum SCK low time is set to 700 ns in the test (a device parameter of this model, not of a named part).

Only the data memory layout, the table format and the meaning of the types (this page) were taken from the firmware side; the expected edges, bytes, errors and statuses are worked out in the test from that meaning and from the documents above.

## Tests and measured values

`make -B COCOTB_TEST_MODULES=test_inject` (own build folder, `NODUMP=1`), the whole module in one run on commit `c586010` (2026-11-12): TESTS=11 PASS=11 FAIL=0, 20.75 ms simulated, 107 s wall (Icarus Verilog 11.0, cocotb 2.0.1, RTL, other simulations on the machine). Times are in clocks of 20 ns at the pins. Every test also checks the late flag (0: every `twait` met its period) and the CNT bytes read back.

| Test | Table | Result |
|---|---|---|
| `test_uart_clean` | empty | 1 attempt, ACK; every character exactly 8E1 with 100-clock bits |
| `test_uart_table` | parity flip at byte 0 (CNT 1), data flip 0x10 at byte 2 (CNT 2), CRC byte flip 0x03 (CNT 3), low stop bit at byte 3 (CNT 1) | receiver: attempt 1 parity at 0, parity at 2, framing at 3, CRC; attempt 2 parity at 2, CRC; attempt 3 CRC only (0x03 has even weight, so the parity stays right); attempt 4 clean, ACK. Bytes received `55aa1fc3fa`, `55aa1fc3fa`, `55aa0fc3fa`, `55aa0fc3f9` (CRC `f9`). TRY 4, all CNT 0. Every edge of every character at the clock the table predicts |
| `test_uart_timing` | bit 3 of byte 1 LONG 10, bit 5 of byte 2 SHORT 10, GLITCH 2 ticks in bit 4 of byte 3 | the long bit 120 clocks, the short one 80, every later edge moved by exactly 20 clocks; the receiver (middle sampling) takes both; the glitch is 4 clocks wide from clock 48 to 52 of the bit (middle at 50), so data bit 3 of 0xC3 is read as 1 (0xCB): parity error at byte 3 and CRC error, NAK; attempt 2 clean. TRY 2 |
| `test_uart_attempt_limit` | parity flip at byte 1, CNT 255, MAX 3 | three NAKed attempts, each with the parity error at byte 1 only; RES 0x15, CNT 252 left |
| `test_i2c_clean` | empty | `S A0 A 10 A 3C A C3 A 1F(PEC) A Sr A1 A 11 A 22 A 33 N P`, PEC good, data 11 22 33 stored, every SCL low phase 84 clocks (1680 ns), no spike, never driven high |
| `test_i2c_positions` | STOP after byte 2, Sr before byte 3, PEC XOR 0x01, NACK of wire byte 7 (each CNT 1) | attempt 1: P after 3 bytes (no PEC to check); 2: Sr at position 3, byte 3 (0xC3) taken as an address and NACKed; 3: PEC 0x1E NACKed (wrong PEC); 4: write good, read byte 1 (0x22, position 7) NACKed by the controller, then P; 5: clean. TRY 5, RES 0 |
| `test_i2c_clock` | clock 3 of byte 1 SHORT 10, clock 5 of byte 2 LONG 10, GLITCH 1 tick in clock 2 of byte 3 | one clean attempt; SCL low phases 84 clocks except (byte 1, clock 3) 64 clocks = 1280 ns, the only one below the Fast-mode 1300 ns, and (2, 5) 104 clocks = 2080 ns; the 40 ns low pulse (2 clocks, 60 clocks = Q + 9 ticks after the rise) is suppressed by the target's filter |
| `test_i2c_glitch_seen` | GLITCH 2 ticks in clock 2 of byte 1 | the 80 ns low pulse (4 clocks, 60 clocks after the rise) passes the filter: the target counts an extra clock, reads 0x08 for 0x10, ACKs one clock early and lets go before the controller's ACK clock, which reads NACK; P after 2 bytes; attempt 2 clean. TRY 2 |
| `test_spi_clean` | empty | one data frame `025aa53c62` (CRC 0x62), status 0; SCK low and high phases 40 clocks |
| `test_spi_table` | CS early after byte 2, CRC byte XOR 0x80, GLITCH 2 ticks in bit 3 of byte 1 (each CNT 1) | attempt 1: 25 bits (the extra SCK pulse, 4 clocks wide, 20 clocks after the fall of bit 3, counted as rise 11; then CS up after byte 2), status 0x02; attempt 2 (first to reach byte 4): CRC byte 0xE2, status 0x01; attempt 3 clean. TRY 3 |
| `test_spi_clock` | bit 2 of byte 1 SHORT 3, bit 6 of byte 3 LONG 7 | one attempt, status 0; SCK low 34 clocks (680 ns, below the model's 700 ns) and 54 clocks, all others 40 |

The empty-table cases are the no-injection control inside the module: with no entry nothing is reported and one attempt is made.

## Controls

`test/controls_inject.sh` makes each broken copy with `sed` in a temporary folder and runs `test_inject` with `INJ_UART_FW`, `INJ_I2C_FW` or `INJ_SPI_FW` pointing at it, filtered to the test it aims at. Run on the firmware of commit `c586010` (2026-11-12):

| Control | Change in the copy | Test | Result |
|---|---|---|---|
| `uart_table_ignored` | `plan` returns at once: no entry is ever copied into the per-byte plan | `test_uart_table` | caught: the receiver reports no error at all and ACKs the first attempt (`[[]]` instead of the four error lists) |
| `uart_flip_wrong_bit` | FLIP shifts VAL left once: 0x10 flips data bit 5 instead of 4 | `test_uart_table` | caught: the error lists are the same (one wrong bit gives a parity and a CRC error either way), but the edges of byte 2 in attempt 1 are at clocks 0, 100, 500, 600 instead of 0, 100, 600, 1000 |
| `i2c_count_kept` | `take` writes CNT - 0 back: an entry is never used up | `test_i2c_positions` | caught: 8 attempts (MAX) instead of 5 |
| `spi_byte_early` | `take` reads the plan of byte K + 1: every error one byte early | `test_spi_table` | caught: attempt 1 carries 17 bits instead of 25 (CS up after byte 1, the extra pulse in byte 0) |
| `i2c_glitch_wider` | one `nop` in the 1-tick glitch path: 40 ns becomes 80 ns | `test_i2c_clock` | caught: the target's filter lets the pulse through, the controller reads a NACK, 2 attempts instead of 1 |

`CONTROLS_ALL PASS (5 of 5 caught)`, run one at a time.

## Sources

| Document | Used for |
|---|---|
| NXP UM10204, I2C-bus specification and user manual, Rev. 7.0, 1 October 2021 (read for this work: 3.1.3, Table 10 tSP and note 8, Table 11 tLOW) | I2C target model, spike filter, tLOW check |
| SMBus Specification 3.2 (section 6.4, as cited in `docs/smbus.md`; not re-read for this work) | PEC over every byte from START, the target may NACK a wrong PEC |
| Intersil (Renesas) 82C50A CMOS Asynchronous Communications Element data sheet, "Receiver" (read for this work) | start bit found on the edge and checked at its centre, data at the bit centres, parity error, framing error on a low stop bit |
| National Semiconductor PC16550D data sheet (excerpt, Line Status Register bits 2 and 3, read for this work) | parity error and framing error definitions; its resynchronisation after a framing error, which this model does not copy |
| CRC-8/SMBUS: polynomial 0x07, start 0, check value 0xF4 | the CRC-8 of the UART and SPI packets and the PEC (asserted in the test) |

## Limits

- These firmwares corrupt only their own role: they do not disturb a transfer between two other devices. The RTL in `src/` could (per-hart pin registers, `firmware/glitch.pe`, see above); that is not done here.
- Glitch widths and timing steps are whole ticks (40 ns); one hart changes a pin only every other clock. A 1-tick (40 ns) SCL glitch is below the I2C Fast-mode tSP and a 2-tick one above, so the 50 ns filter boundary is checked at those two points only.
- The I2C controller does not follow clock stretching and drives the line only low. The SCL high phase of every ACK clock is Q + 100 ticks.
- Positions are whole bytes plus a bit (or clock) index; at most four entries, positions 0 to 15.
- A type acts on one position per attempt; an entry is used up as soon as an attempt reaches its byte, even if an earlier entry in the same attempt makes the counterpart reject the transfer.
- On the board (bit `0eeefc8d`, 2026-11-23) only `inject_spi.pe`: an STM32G474 SPI1 slave with hardware NSS, an edge counter and its CRC unit saw each chosen error where it was put, in four cases as predicted ([evidence](../evidence/board_inject_g474_0eeefc8d_20261123)); `inject_uart.pe` and `inject_i2c.pe` have met no other device.

## CAN (`firmware/inject_can.pe`)

On the FPGA board (v1 RTL) it ran against the KD240's CAN controller, 0 of 28 steps different from the expected error states ([evidence](../evidence/board_submitted_45bdd3f5_20261208)). One hart (CTRL = 1), P0 = TXD to the transceiver, P1 = RXD, dominant = 0 (the wiring of `can.pe` and `can_gen.pe`, [can.md](can.md)). The chip sends one standard frame of its own and breaks it where the table says; the receivers on the bus judge it. Test bench use only: never connect it to a bus that carries real traffic. `can_gen.pe` fills all 512 words, so the injector is a separate firmware (282 words).

Before every attempt the firmware builds the whole bus bit stream into the frame buffer (0x20 to 0x9F, one code byte per bus bit): CRC-15 over the true frame bits (the `crc` instruction), the faults of this attempt, stuffing over the bits actually sent, CRC delimiter, ACK slot, ACK delimiter and EOF. The send loop then only drives each bit at its start and reads it back TA + 1 ticks later, so it fits the 13 ticks after the readback at 500 kbit/s. A recessive bit it sent and read back dominant ends the attempt: the chip releases TXD at once (in the ACK slot a dominant readback is the ACK). Every attempt starts after 12 recessive bus bits.

| Address | Name | Value |
|---|---|---|
| 0x00 | TA | ticks from a bit start to the readback, minus 1 |
| 0x01 | TB | ticks from the readback to the next bit start, minus 1 (a bit lasts TA + TB + 2 ticks: each `tsetr` starts its period one tick after the `twait` before it) |
| 0x02 | NB | destuffed frame bits SOF to the last data bit, 1 to 80 |
| 0x03 | MAX | attempts at most, 1 to 32 |
| 0x04 | TRY | firmware: attempts made |
| 0x10 to 0x1F | table | POS, TB, VAL, CNT as above; every entry with CNT > 0 acts on the next attempt and CNT drops by one |
| 0xA0 to 0xA9 | frame | the frame bits SOF to data, destuffed, MSB first |
| 0xB0 + 2 (n - 1) | log | attempt n: result, bus bit index (SOF = 0) |

Results: 1 ACKed and sent to the end of EOF, 2 read dominant at a recessive bit it sent (the index is that bit), 3 no dominant level in the ACK slot, 4 stopped after STUFF or EFLAG (the index is the number of bits sent); bit 7 set when the bus was dominant after the attempt before 12 recessive bits in a row. Attempts follow until result 1 or MAX; then the last result byte goes to the host FIFO.

| Type | Code | Fault |
|---|---|---|
| FLIP | 1 | destuffed bit POS (0 = SOF; NB to NB + 14 = the CRC bits) goes out inverted |
| STUFF | 9 | the first stuff bit due at or after destuffed bit POS goes out with the level of the five before it (six equal bits); the chip stops sending |
| FORM | 10 | one fixed-form bit goes out dominant: VAL 0 CRC delimiter, 1 ACK delimiter, 2 to 8 EOF bit 1 to 7 |
| ACK | 11 | the chip drives its own ACK slot dominant |
| EFLAG | 12 | instead of destuffed bit POS the chip drives VAL dominant bits (6 = an active error flag); the chip stops sending |

The codes 9 to 12 do not reuse 2 to 8, so one table format means one thing for every injector.

### Receiver model and test (`test/test_inject_can.py`)

`make -B NODUMP=1 COCOTB_TEST_MODULES=test_inject_can` (`INJ_CAN_FW` selects another firmware file, `INJ_CAN_BIT` the bit time in ticks: 50 = 500 kbit/s, the default, 100 = 250 kbit/s). The receiver is written from Bosch CAN Specification 2.0 (1991), the text [can.md](can.md) also cites: fixed-form fields (Part A 3.1.1), error flags and delimiter (3.1.3), message validation for receivers (4), stuffing (5), error detection and the bit at which the flag starts (6.1, 6.2), and the receive error count through `test/can_rules.py` (7, rules 1, 2, 6, 8, 9, 11). It hard-syncs on SOF, samples at 75 % and acknowledges good frames. ISO 11898-1 was not read (paid). The test works out from the table meaning and the same text, independently of the model: the bus bits the chip must send (`crc15` and `stuff` of `test/test_can.py`), where the receiver must find the error, the chip's log, and the receiver's REC after every attempt. Every TXD edge must lie on the bit grid of the attempt's SOF. 500 kbit/s (BIT 50 ticks), chip readback at 72 %, frame ID 0x123, data F7 3C (62 bus bits).

| Test | Checks |
|---|---|
| `test_inject_can_clean` | empty table: one attempt, result 1, the 62 bits of the frame |
| `test_inject_can_matrix` | each case one faulty attempt then the clean retransmission: FLIP of an ID, a data and a CRC bit (CRC error, flag after the ACK delimiter, chip result 2 at EOF 1), STUFF (stuff error at the sixth equal bit, result 4), FORM at the CRC delimiter, the ACK delimiter and EOF 1 (form error, flag at the next bit), EFLAG 6 (stuff error at its sixth bit), FORM at EOF 7 (no error for a receiver, frame received) |
| `test_inject_can_ack` | no receiver ACKs: three attempts with result 3; with ACK the first attempt has result 1 |
| `test_inject_can_passive` | EFLAG 14 sixteen times: REC + 9 per attempt (rule 1 and rule 2), error passive at 135 after the 15th (that attempt's flag still active, rule 9), a passive flag in the 16th (144), the clean frame sets REC to 127 and the receiver is error active again |
| `test_inject_can_board_plan` | the step sequence planned for the KD240 board (MAX = the attempts of each step), REC and state after every step |

Run on 2026-12-04 (Icarus Verilog 11.0, cocotb 2.0.1): the first four tests TESTS=4 PASS=4 FAIL=0, 32.7 ms simulated, 277 s wall; `test_inject_can_board_plan` PASS, 32.8 ms, 295 s, and with `INJ_CAN_BIT=100` (250 kbit/s) PASS with the same REC steps. REC after the board steps: clean 0, FLIP ID 1, FLIP data 2, FLIP CRC 3, STUFF 4, FORM CRC delimiter 5, FORM ACK delimiter 5 (rule 8 -1 at the ACK, then +1), FORM EOF 1 5, FORM EOF 7 4, EFLAG 6 5, EFLAG 14 14, ACK 13, clean 12, EFLAG 14 x 14 138 (error passive from 129), clean 127 (error active).

### Controls

`test/controls_inject_can.sh`, each a `sed` on a copy selected with `INJ_CAN_FW`:

| Control | Change | Test | Result (2026-12-04) |
|---|---|---|---|
| `can_flip_ignored` | FLIP never inverts the bit | `test_inject_can_matrix` | caught: `flip_id` ACKed at the first attempt (1 attempt, 2 expected) |
| `can_stuff_right` | STUFF sends the right stuff bit | `test_inject_can_matrix` | caught: `stuff` TXD bits |
| `can_form_late` | FORM one tail bit late | `test_inject_can_matrix` | caught: `form_ackdel` TXD bits |
| `can_no_abort` | the readback is ignored: the chip sends on over the receiver's flag | `test_inject_can_matrix` | caught: `flip_id` chip log (3, 63), expected (2, 56) |
| `can_eflag_short` | EFLAG one dominant bit short | `test_inject_can_passive` | caught: `eflag14` TXD bits |

`CONTROLS_ALL PASS (5 of 5 caught)`.

### Limits

- Standard frames up to 80 destuffed bits (7 data bytes) and bit times up to 255 ticks (98 kbit/s); the chip does not resynchronize (it sends on its own grid), has no error counts and does not arbitrate (it is meant to be the only transmitter).
- After a fault the chip does not send its own error flag: it releases TXD when it reads the receiver's flag, as a passive transmitter would look on the bus.
