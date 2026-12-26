# SMBus

| File | Role | Words |
|---|---|---|
| `firmware/smbus_host.pe` | SMBus controller: `firmware/i2c_master_gen.pe` with the Packet Error Code added (sent after a write, read and checked after a read), Block Read with the count from the target, and its clock stretching timeout counted up to the SMBus tTIMEOUT of 25 to 35 ms | 367 of 512 (the I2C master is 254) |
| `firmware/smbus_target.pe` | SMBus target: the receive structure of `firmware/i2c_target_gen.pe` (START, repeated START and STOP inside a byte) with 16 word registers (Write/Read Word) and 16 byte registers (Write/Read Byte) chosen by command code, PEC checked and sent, and the tTIMEOUT release | 177 of 512 |

Both run on hart 0 alone. A setting written by the host (`T_TO` in particular) does not skip the CRC polynomial and the `T_REP` default (`test_smbus_host_settings`). The protocols were not part of the design when the RTL was written; they use only existing instructions and the CRC unit as a CRC-8 (polynomial `0x0700` left aligned, MSB first, start 0). The RTL is unchanged. Checked in simulation only, not on a board.

Section numbers are those of the System Management Bus (SMBus) Specification Version 3.2 (SMI Forum, 2022).

| Spec item | Section | Firmware |
|---|---|---|
| PEC: CRC-8, x^8 + x^2 + x + 1, over every byte of the message from the first START, both address bytes included, in the order sent | 6.4, 6.4.1.3 | controller: the byte on the bus is fed after each byte clock (`xbyte`), the register is cleared at START, not at a repeated START; target: each byte received or sent |
| The device that sends the last data byte appends the PEC | 6.4 | controller after a write; target after the read data |
| A target checks the PEC when there is one, processes the message only when it is right, and may NACK a wrong one | 6.4.1, 6.4.1.3 | target: the PEC byte is NACKed and the word not written |
| Quick Command has no PEC | 6.4 | controller: no PEC when nothing is written or read |
| Write Word, Read Word (low byte first) with and without PEC | 6.5.4, 6.5.5, Figures 28, 32 | target word registers by command code |
| Write Byte, Read Byte with and without PEC | 6.5.4, 6.5.5, Figures 25, 27, 29, 30 | target byte registers by command code |
| Block Write: S Addr Wr Cmd Count=N Data1..DataN [PEC] P; the count does not include the PEC, may be 0, at most 255 data bytes | 6.5.7, Figures 35, 36 | controller: an ordinary write of WL = N + 2 bytes (command, count, data) |
| Block Read: S Addr Wr Cmd Sr Addr Rd Count=N Data1..DataN [PEC] P; the count and the data are ACKed and the last byte NACKed (DataN, the PEC, or the count itself when N = 0 without PEC) | 6.5.7, Figures 37, 38 | controller: command bit 6; the count decides the ACK of each later byte |
| Block Write-Block Read Process Call: the read part is a Block Read | 6.5.8, Figures 39, 40 | controller: command bit 6 with the write part as WL bytes |
| tTIMEOUT 25 to 35 ms: a device that sees one SCL low interval longer than tTIMEOUT,MIN releases the bus and is ready for a START by tTIMEOUT,MAX | 4.2.2, Table 2 note 3 | both: 10 x 65535 ticks = 26.2 ms |
| 100 kHz class: tLOW at least 4.7 us, tHIGH 4.0 to 50 us | Table 2 | the controller's default timing (I2C Standard-mode) |

## Controller (`smbus_host.pe`)

Everything of `docs/i2c.md` (master) holds: pins P0 = SCL, P1 = SDA, settings `T_LOW`, `T_HIGH`, `T_TO` at `0x00` to `0x05`, commands `0x01` to `0x04`, statuses `0xA0` to `0xA5`. Added:

| Item | Meaning |
|---|---|
| Command `0x81` (`0x82` for 10-bit) | as `0x01` (`0x02`) with the PEC. WL > 0 and RL = 0: the PEC goes out after the WL bytes. RL > 0: the RL data bytes are all ACKed, one more byte (the target's PEC) is read with NACK and checked; it is not given to the host. WL = RL = 0 (quick command): no PEC |
| Command `0x41` (`0xC1` with PEC; `0x42`, `0xC2` for 10-bit) | Block Read: the WL bytes (command code, or for the process call also M and the data) are written, then Sr, address R, and the first byte read is the count N. RL is the most data bytes the host takes. N <= RL: N bytes follow, the last NACKed (without PEC), or all ACKed and the PEC read with NACK and checked (with PEC); N = 0 without PEC: the count itself is NACKed. N > RL: the count is NACKed, STOP, status `0xA8`. Reply: K, K bytes, STATUS, with K = N (0 when the count was not read, or was refused); bytes not read because of an error are sent as 0xFF |
| Status `0xA8` | the block count was larger than RL |
| Setting `0x06` `T_REP` | the stretching timeout `T_TO` is waited `T_REP` times (default 10: 26.2 ms with `T_TO` = 65535) |
| Status `0xA6` | the target NACKed the PEC the controller sent |
| Status `0xA7` | the PEC read from the target is wrong (the data bytes were given to the host) |

On a timeout (status `0xA4`) the controller lets go of both lines, as the I2C master does: the target is holding SCL low, so a STOP cannot be made until it lets go.

## Target (`smbus_target.pe`)

Pins P6 = SCL, P7 = SDA, open drain.

| Address | Use |
|---|---|
| `0x00` ADDR | own 7-bit address (0: `0x42`, written back) |
| `0x01` REP | timeout in units of 65535 ticks (0: 10, 26.2 ms) |
| `0x02` to `0x05` | work bytes (own address byte, command, low and high byte received) |
| `0x08` | words written |
| `0x09` | writes refused for a wrong PEC |
| `0x0A` | timeouts |
| `0xA0` + 2c, `0xA1` + 2c | word register c (command code 0 to 15), low byte, high byte |
| `0xB0` + c | byte register c (command code 16 to 31: `0xC0` to `0xCF`) |

| Bus | Target |
|---|---|
| S A+W cmd lo hi P (cmd 0 to 15) | Write Word without PEC: the word is written at the STOP |
| S A+W cmd lo hi PEC P (cmd 0 to 15) | Write Word with PEC: the PEC byte is ACKed and the word written when the CRC over the message and the PEC is 0; otherwise the PEC byte is NACKed and nothing is written |
| S A+W cmd data [PEC] P (cmd 16 to 31) | Write Byte, the same with one data byte. A Write Word sent to a byte command has its high byte taken as the PEC: NACKed unless it happens to be right, counted as a wrong PEC |
| S A+W cmd Sr A+R lo hi [PEC] P | Read Word: low byte, high byte; the PEC follows when the controller ACKs the high byte, then 0xFF |
| S A+W cmd Sr A+R data [PEC] P | Read Byte: the byte, then the PEC when the controller ACKs it, then 0xFF |
| S A+R ... | reads the register of the last command |
| cmd 32 or more | NACKed |
| S A+W cmd data P to a word command (one byte), S A+W cmd P | ACKed, nothing written |

Any SCL low interval during a transfer longer than `REP` x 65535 ticks makes the target let go of SDA and wait for the next START.

## Words

| Part | Words |
|---|---|
| Controller: the I2C master | 254 |
| Controller: PEC bit of the command, no PEC for a quick command | 7 |
| Controller: `T_REP` default, CRC-8 polynomial | 8 |
| Controller: PEC after the last byte written | 7 |
| Controller: last data byte ACKed, PEC read and checked | 11 |
| Controller: statuses `0xA6`, `0xA7` | 4 |
| Controller: CRC cleared at START, each bus byte into it | 3 |
| Controller: `T_REP` repeats at the four waits for SCL to rise | 16 |
| Controller: Block Read (command bit 6, the count's ACK decided after its eighth bit, K = 0 on early errors, status `0xA8`) | 57 |
| Controller: total | 367 |
| Target: setup | 19 |
| Target: START, address, write bytes (word or byte by command), PEC check | 56 |
| Target: Read Word and Read Byte with PEC | 34 |
| Target: STOP commit, `commit` (word or byte register) | 21 |
| Target: wait for SCL with timeout, timeout | 15 |
| Target: byte receiver with START and STOP detection | 23 |
| Target: total | 168 |

## Tests

`test/test_smbus.py` (cocotb). The target model and the controller model are written from SMBus 3.2 (PEC by its polynomial, Write/Read Word, Byte and Block layouts with their ACK and NACK rules, the Block Write-Block Read Process Call, tTIMEOUT, Table 2), on the I2C bit rules SMBus builds on; the timing monitor measures SCL low and high between START and STOP, and every interval must fall on the 20 ns clock grid. The target model records every byte it drives and whether the chip ACKed it. Only the firmware's command bytes, statuses, settings and data memory addresses come from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_smbus

| Test | What | Result (2026-11-11) |
|---|---|---|
| `test_smbus_model` | The PEC model gives the CRC-8/SMBUS check value 0xF4; a message with its PEC gives 0 | PASS |
| `test_smbus_host_block` (2026-11-11) | Block Read of 10 bytes with and without PEC, count 0 with and without PEC, 40 bytes with RL = 16, a wrong PEC, Block Write with PEC, the Block Write-Block Read Process Call (the model answers the written block reversed), 255 bytes with PEC, another address | PASS: the data as the model sent it; ACKs as Figures 37 and 38 (without PEC the last data byte NACKed; with PEC every data byte ACKed and the PEC NACKed; count 0 without PEC: the count NACKed; with PEC: count ACKed, PEC NACKed); RL = 16 for 40: the count NACKed, K = 0, status `0xA8`; wrong PEC `0xA7` with the data; 255 bytes: 256 ACKs and a NACKed PEC; address NACK: K = 0, `0xA1`; tLOW at least 244 clocks, tHIGH 252 to 260 clocks; late flag 0 |
| `test_smbus_host_settings` (2026-11-11) | Every setting written by the host, `T_TO` = 65535 and `T_REP` = 10 included: Write Word and Read Word with PEC | PASS: PEC right both ways |
| `test_smbus_target_bytes` (2026-11-11) | `smbus_target.pe` byte registers: Write Byte with and without PEC, Read Byte with and without PEC, a Read Word sent to a byte command, a Write Word sent to a byte command, the controller ACKing the PEC, a word register next to them, command 0x20 | PASS: byte registers as written, the word registers untouched; Read Word on a byte command gives the byte and its PEC; the Write Word's high byte NACKed as a wrong PEC; 0xFF after the ACKed PEC; 0x20 NACKed; counters (3, 1, 0); the chip pulls SDA 7 to 63 clocks after the SCL fall (bound: tLOW minus tSU;DAT = 222 clocks); late flag 0 |
| `test_smbus_host_pec` | `smbus_host.pe` against the target model at 0x42: Write Word with and without PEC, Read Word with and without PEC, Read Byte and Write Byte with PEC, a wrong PEC from the target, a target that NACKs the PEC, the quick command with the PEC bit, another address | PASS: each write seen by the model with the PEC right (or without one), the reads with the PEC checked: status `0xA0`; a PEC off by one bit from the model: status `0xA7` with the two data bytes given; the model NACKing the PEC: `0xA6` and nothing written; the quick command sent without a PEC; `0xA1` for 0x43; tLOW at least 4.88 us, tHIGH 5.04 to 5.20 us (Table 2, 100 kHz class); late flag 0 |
| `test_smbus_host_timeout` | The target model holds SCL low in the ACK clock of the command byte: 20 ms, then 40 ms; then a transfer | PASS: 20 ms waited out and the word written; at 40 ms status `0xA4` 26.239 ms after SCL fell (25 to 35 ms), both lines let go; the next transfer status `0xA0` |
| `test_smbus_target_pec` | `smbus_target.pe` with the controller model: Write Word with a right PEC, a wrong PEC, without PEC; Read Word with and without PEC (command 3, 5, 15); command 32 (16 before the byte registers); a Write Byte to a word command; another address | PASS: the word with the right PEC written and every byte ACKed; the wrong PEC NACKed and the word not written; the word without PEC written at the STOP; Read Word PEC from the target right for commands 3 and 15; command 32 NACKed; the Write Byte ACKed and nothing written; 0x43 not ACKed; counters (written, wrong PEC, timeouts) (2, 1, 0); late flag 0 |
| `test_smbus_target_timeout` | The controller model holds SCL low while the target ACKs the command byte: 20 ms, then 40 ms | PASS: at 20 ms the target still holds SDA and the write completes; at 40 ms it lets go of SDA 26.216 ms after SCL fell; a Write Word with PEC started 35 ms after that SCL fall is taken; timeout counter 1 |

## Controls

Each change was made in a copy of the firmware and run with `SMBUS_HOST_FW` or `SMBUS_TARGET_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| Controller: no PEC after a write (the `crcgh`, `call wbyte`, `jnz e_pn` of `t_rd` removed) | `test_smbus_host_pec` | the model sees the first Write Word without its PEC |
| Controller: the CRC cleared at the repeated START too (`crcset` in `st_s`) | `test_smbus_host_pec` | the first Read Word with PEC: status `0xA7` with the right data, as the PEC no longer covers the write part |
| Controller: `T_REP` default 1 (2.6 ms) | `test_smbus_host_timeout` | the 20 ms stretch ends the transfer with `0xA4`, the word is not written |
| Target: the PEC not checked (`jnz wbad` removed) | `test_smbus_target_pec` | the wrong PEC is ACKed: acks `[True, True, True, True, True]` |
| Target: no timeout (the wait for SCL loops for ever) | `test_smbus_target_timeout` | SDA still held low when the controller model ends its 40 ms hold |
| Controller: the block count ignored, RL taken as the count (2026-11-11) | `test_smbus_host_block` | the first Block Read: 255 bytes and status `0xB5` instead of the 10 bytes |
| Controller: a zero count without PEC ACKed (2026-11-11) | `test_smbus_host_block` | count 0: the model sees the count ACKed, `[(0, True)]` |
| Controller: the old start-up (`T_TO` set skips the polynomial) (2026-11-11) | `test_smbus_host_settings` | the first Write Word with PEC: status `0xA6`, the model logs a wrong PEC |
| Target: byte commands taken as words (2026-11-11) | `test_smbus_target_bytes` | the Write Byte with PEC: the PEC taken as the high byte, the ACK list differs |

## Limits

- Protocols: the controller does any write, read, or write then read with PEC, which covers Send/Receive Byte, Write/Read Byte and Word, Process Call and Block Write, and Block Read and the Block Write-Block Read Process Call (command bit 6), up to 255 data bytes. The host gives the write part of a block as raw bytes (it writes the count itself). The target serves 16 word and 16 byte registers chosen by command code; it has no Block Write or Block Read registers, and a protocol that does not match the command (a word written to a byte command) is handled by the byte rules.
- No SMBALERT#, Host Notify, ARP or the 32/64-bit protocols of 6.5.10 onward.
- tLOW:SEXT and tLOW:MEXT (cumulative clock extension, Table 2) are not counted. The controller holds SCL low while the host is late with write bytes; a host that is slower than 10 ms per byte breaks tLOW:MEXT.
- The target does no clock stretching, so it needs the controller's SCL low phase to be at least about 1 us (its decision on the PEC byte comes within that); the 100 kHz class gives 4.7 us.
- 16 word and 16 byte registers; the target ignores the general call, has no skew knob and no 10-bit address (`i2c_target_gen.pe` keeps those).
- On the FPGA board, on 2026-12-26, against the I2C unit of an STM32G474 with its hardware packet error code, as host and as device: 11,000 messages, none wrong ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)). No gate-level run.
