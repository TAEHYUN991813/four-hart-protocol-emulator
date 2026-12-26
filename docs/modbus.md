# Modbus RTU

| File | Role | Words |
|---|---|---|
| `firmware/modbus.pe` | Modbus RTU slave on hart 0: 8E1 characters, the t1.5 and t3.5 rules, CRC-16, functions 03 (read holding registers), 06 (write single register) and 16 (write multiple registers) on 48 registers in the data memory, exception responses 01, 02 and 03, broadcast writes, an RS-485 driver enable pin, diagnostic counters. | 240 of 512 |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`low`/`high`, `shout.lsb`, `shin.lsb`, `tset`/`tsetr`/`twait`, `waitp.to`, the CRC unit, `ld`/`st` on the data memory and the frame buffer); the RTL is unchanged. Checked in simulation only, not on a board.

## Sources

| Document | Sections used |
|---|---|
| MODBUS over Serial Line, Specification and Implementation Guide V1.02 (Modbus.org, 20 December 2006) | 2.1 and 2.2 (addresses 1 to 247, 0 broadcast, no response to a broadcast), 2.5.1 (RTU character: start, 8 data bits LSB first, parity, stop; even parity is the default), 2.5.1.1 (t3.5 between frames, a gap over t1.5 makes the frame incomplete, 750 us and 1.750 ms above 19200 bit/s, Figure 14), 2.5.1.2 and 6.2.2 (CRC: preset 0xFFFF, polynomial 0xA001, low byte first) |
| MODBUS Application Protocol Specification V1.1b3 (Modbus.org, 26 April 2012) | 6.3 Read Holding Registers (quantity 1 to 125, Figure 13), 6.6 Write Single Register (the response echoes the request, Figure 16), 6.12 Write Multiple Registers (quantity 1 to 123, byte count 2 x N, Figure 22), 7 Exception Responses (function + 0x80, codes 01 to 04; no response to a frame with a communication error) |

| Spec item | Section | Firmware |
|---|---|---|
| Even parity, one stop bit | 2.5.1 | `txchar`, `rxchar`; a parity or framing error drops the frame |
| Initial state: t3.5 of silence before the first frame, and after each response | 2.5.1.1, Figure 14 | `init` |
| A character later than t1.5 after the previous one: the frame is incomplete | 2.5.1.1 | `rcw`: a character in "control and waiting" marks the frame NOK, and t3.5 is counted again from it |
| End of frame after t3.5 of silence | 2.5.1.1 | `rcw` |
| CRC over the frame and its CRC is 0 when right | 2.5.1.2, 6.2.2 | CRC unit, `crc.lsb`, polynomial 0xA001, start 0xFFFF |
| Address own or 0 (broadcast); no response to a broadcast | 2.1, 2.2 | `rad`, `exc`, `echo` |
| Function checks in the order of the state diagrams: function (01), quantity and byte count (03), address range (02) | Figures 13, 16, 22; 7 | `chk` |
| A frame of the wrong length for its function | 7 (code 03: "the implied length is incorrect") | code 03 |

## Pins

| Constant | Default | Use |
|---|---|---|
| `TX` | P0 | transmit data, push-pull, high when idle |
| `RX` | P1 | receive data |
| `DE` | P2 | RS-485 driver enable: high from one bit before the first start bit until the end of the last stop bit |

The receiver ignores RX while the slave sends, so a 2-wire RS-485 transceiver with its receiver always enabled (which echoes the response) is fine.

## Timing

`BIT` is the bit time in ticks, `HBIT` half of it. The two silences are 16-bit `tsetr` periods given as byte pairs, counted from the middle of the stop bit of the last character received (half a bit before the character ends):

| Constant | Default (19200 bit/s) | Meaning |
|---|---|---|
| `BIT`, `HBIT` | 1302, 651 | 19201.2 bit/s |
| `T15H`, `T15L` | 0x5676 = 22134 | t1.5 + half a bit: 16.5 + 0.5 bits |
| `TCWH`, `TCWL` | 0x6FE4 = 28644 | t3.5 - t1.5: 22 bits |
| `T35H`, `T35L` | 0xC65A = 50778 | t3.5 + half a bit: 38.5 + 0.5 bits |

For 115200 bit/s with the fixed 750 us and 1.750 ms of 2.5.1.1: `BIT` 217, `HBIT` 108, t1.5 + half 18858, t3.5 - t1.5 25000, t3.5 + half 43858 (`fw_constants()` in the test computes these). The silences fit the 16-bit timer from 14,878 bit/s up (t3.5 + half a bit, 39 bit times, at most 65535 ticks); 9600 bit/s would need a counted wait and is not supported.

Every edge of a response is a whole number of bits after its first start edge, and the characters follow each other without a gap: `txchar` is called inside the period before its start bit and returns inside its stop bit (measured, `test_modbus_slave`).

## Data memory

| Address | Use |
|---|---|
| `0x00` MADDR | slave address 1 to 247, written by the host; 0 uses the assembler constant `ADDR` (1) |
| `0x01` MBUS | frames with a right CRC seen on the bus |
| `0x02` MCRC | frames with a wrong CRC, or shorter than 4 bytes |
| `0x03` MEXC | exception responses sent |
| `0x04` MSLV | frames for this slave, broadcasts included |
| `0x05` MCHR | frames dropped for a parity or framing error, a gap over t1.5, or more than 128 bytes |
| `0x20` to `0x9F` | the frame buffer: request, then response (frames of up to 128 bytes) |
| `0xA0` + 2k, `0xA1` + 2k | holding register k (0 to 47), high byte first |

The host presets the registers with `DATA_W` before the run and reads them with `DATA_R` at any time. The counters follow the diagnostic counters of the serial line guide in spirit (bus message, communication error, exception, slave message), but there is no function 08 to read them over the bus.

## Words

| Part | Words |
|---|---|
| Setup and the initial t3.5 | 13 |
| Frame reception with t1.5 and t3.5 | 37 |
| End of frame: CRC, counters, address | 23 |
| Function dispatch and exception response | 27 |
| Function 03 | 16 |
| Function 06 | 20 |
| Function 16 and the echo | 22 |
| Length, quantity and address checks `chk` | 26 |
| Response with CRC `send` | 18 |
| Character out `txchar` | 15 |
| Character in `rxchar` | 23 |
| Total | 240 |

## Tests

`test/test_modbus.py` (cocotb). The master model is written from the two specifications: characters with even parity, CRC by the steps of 6.2.2, the timer values of 2.5.1.1, the request and response layouts and exception rules of the application protocol. It also checks every response it receives: parity and stop bits, a right CRC, every edge on the bit grid, characters back to back, at least t3.5 after the request, DE high over the whole response. Only the slave's data memory addresses, pins and assembler constants are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_modbus

| Test | What | Result (2026-11-11) |
|---|---|---|
| `test_modbus_model` | The CRC model gives the CRC-16/MODBUS check value 0x4B37; the timers of 2.5.1.1; the firmware's 19200 bit/s constants equal the ones computed from the specification | PASS |
| `test_modbus_slave` | 115200 bit/s, slave 0x11, registers preset. Read 0..2, 45..47 and all 48; the write examples of 6.6 (register 1 = 0x0003) and 6.12 (registers 1 and 2 = 0x000A, 0x0102); write all 48 and read 10 back. Exceptions: functions 04 and 2B; read at 0x006B (the 6.3 example address), 46..48, 0x0100; quantity 0, 126, 126 at address 60 (quantity checked before address); a read one byte too long; write single at 48; byte count 3 for 2 registers; quantity 0; write 47..48. Broadcast 06, 16, 03 and 06 at 50. Slave 0x12, a CRC bit off, a parity error, a gap of 900 us, 3 bytes. A write with two gaps of 600 us | PASS: every response as the specifications give it (the 6.6 echo is `11 06 00 01 00 03 9A 9B`), 1761 to 1782 us after the request (t3.5 = 1750 us), every edge on the 217-tick grid, characters back to back, DE 219 ticks before the first start bit and falling at the end of the last stop bit; the 13 exception codes 01, 02, 03 as the state diagrams order them; registers unchanged by every refused request, written by the broadcasts without a response; no response to the five frames with errors; the 600 us gaps taken; counters (bus, CRC, exceptions, slave, dropped) (26, 2, 13, 25, 2); late flag 0 |
| `test_modbus_19200` | The default constants: read registers 4 and 5, a write with a gap of 1.3 characters, a write with a gap of 1.7 characters | PASS: the read and the first write answered (2061.5 and 2060.2 us after the request, every edge on the 1302-tick grid, DE 1304 ticks before the first start bit and 0 after the last stop bit); the 1.7-character gap: no response, the register unchanged; late flag 0 |

## Controls

Each change was made in a copy of `modbus.pe` and run with `MODBUS_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| Odd parity sent (`txchar` starts its count of ones at 1) | `test_modbus_slave` | the first response: the master model reports a parity error on its first character 0x11 |
| A character after t1.5 does not mark the frame incomplete (`ldi r3, 1` in `rcw` removed) | `test_modbus_slave` | the frame with a 900 us gap is counted as a CRC error instead of a dropped frame: counters (26, 3, 13, 25, 1) |

## Limits

- Slave only, RTU only (no ASCII mode), even parity only (no odd or no-parity with two stop bits, which 2.5.1 allows by configuration).
- Functions 03, 06 and 16 on 48 registers; other functions answer 01. No coils, input registers, or diagnostics (function 08).
- After its own response the slave counts t3.5 + half a bit (39 bit times, 3.545 characters, `init`) before it takes a frame, so a request that comes exactly t3.5 (3.5 characters, the minimum of 2.5.1.1) after the response is missed. `modbus256.pe` ([modbus256.md](modbus256.md)) is ready 38 bit times (3.454 characters) after its own response and takes it.
- Frames of at most 128 bytes (the frame buffer); a longer one is dropped and counted in `MCHR` (the specification allows 256). `ldx`/`stx` reach the whole 1 KB shared SRAM (docs/architecture.md; used by `nrf24.pe` and `spw_pb.pe`), so a longer buffer is allowed by the RTL but not used or tested by this firmware; the host has no command to fill SRAM pages 1 and 3 beforehand. A function 16 that long could not address the 48 registers anyway. `modbus256.pe` ([modbus256.md](modbus256.md)) takes 256 bytes and has 125 registers.
- Bit rates from 14,878 bit/s up: the longest timer, t3.5 + half a bit (39 bit times, `T35H`/`T35L`), must fit 65,535 ticks of 40 ns; the timers are assembler constants, not settings. `tpre` (docs/architecture.md, Timer) makes the timer unit 2^n ticks, up to 335.5 ms, and is tested on its own (`test_isa2.py`); this firmware does not use it, so a longer timeout is allowed by the RTL but not tested. `modbus256.pe` ([modbus256.md](modbus256.md)) uses it: tested from 115200 bit/s down to 117 bit/s.
- The frame buffer is shared with the Ethernet blocks and the capture, which must stay idle.
- On the FPGA board, on 2026-12-26, against the USART and CRC unit of an STM32G474 as master, at 19,200 and 115,200 bit/s: 910 requests, each answered or left as it should ([evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)). No RS-485 transceiver, no gate-level run.
