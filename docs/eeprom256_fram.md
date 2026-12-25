# 24LC256 I2C EEPROM and MB85RS64V SPI FRAM (device side)

| File | Role | Words |
|---|---|---|
| `firmware/eeprom256.pe` | The chip answers on I2C as a Microchip 24LC256 (256 Kbit): two address bytes, chip select bits compared with three pins, a 64-byte page buffer written at the STOP with the page roll-over, WP sampled at the STOP, a 2.5 ms write cycle with ACK polling, sequential reads rolling over from 7FFFh to 0000h. | 163 of 512 (one hart) |
| `firmware/fram.pe` | The chip answers on SPI (mode 0 and 3) as a Fujitsu MB85RS64V FRAM (64 Kbit): WREN, WRDI, RDSR, WRSR, READ, WRITE, RDID; data written as each byte arrives (no write cycle), the write enable latch rules, block protect, WPEN with the /WP pin, address roll-over from 1FFFh. | 145 of 512 (one hart) |

No RTL change. Checked in simulation; the FRAM also on a board, against an STM32G474 SPI master ([evidence](../evidence/board_spidev_g474_0eeefc8d_20261123)). The arrays are windows on the chip's memory (below); the address space of each part is decoded in full.

## Sources

| Document | Original or secondary | Used for |
|---|---|---|
| Microchip DS20001203W, "24AA256/24LC256/24FC256 256K I2C Serial EEPROM" (1998-2019) | original | 2.1 chip address inputs; 2.4 / 6.3 WP: high at the STOP inhibits the write, the command is acknowledged, no write cycle, a new command is taken at once; 5.0 control byte 1010 A2 A1 A0 R/W and the address bytes (A15 don't care); 6.1 byte write; 6.2 page write: up to 64 bytes in the page buffer, the six low address bits roll over, written after the STOP; 7.0 ACK polling; table 1-2 TWC 5 ms, TAA 3.5 us (Sm), TBUF 4.7 us; 8.1 to 8.3 current, random, sequential reads, the counter rolls over from 7FFFh to 0000h |
| Fujitsu DS501-00015-4v0-E, "MB85RS64V Memory FRAM 64 K (8 K x 8) Bit SPI" (2013) | original | status register (WPEN, bits 6-4 unused but writable, BP1 BP0, WEL, bit 0 = 0); WEL reset after WRDI and at the CS rise after WRSR or WRITE; op-code table; "If CS is risen while inputting op-code, the command are not performed"; RDSR repeats; WRSR ignores bits 1 and 0; READ and WRITE: 16-bit address, upper 3 bits invalid, roll-over at the top; WRITE writes each 8 bits as they arrive; RDID 04h 7Fh 03h 02h, SO holds the last bit until CS rises; BLOCK PROTECT and WRITING PROTECT tables; AC characteristics (fCK 20 MHz, tODV 20 ns) |
| Linux `drivers/misc/eeprom/at24.c` (as in `docs/eeprom24.md`) | original source (read, not copied) | the order of a 24c256 driver: 16-bit addresses, writes cut at page boundaries, retry every 1 to 1.5 ms up to 25 ms |

## 24LC256 (`eeprom256.pe`)

| Pin | Use |
|---|---|
| P6, P7 | SCL (input), SDA (open drain); SCL must be P6 and SDA P7 (read together with `rdp`) |
| ui[3], ui[4], ui[5] | A0, A1, A2 chip select inputs |
| ui[6] | WP (high: write protected) |

Array window: EEPROM address a is `ld`/`st` address 0x20 + (a & 0x7F), the 128-byte frame buffer: it repeats every 128 addresses (two pages) over the 32 KB. The host fills it with `FRAME_W` before the run and reads it with `CAP_R`; Ethernet and the capture cannot be used at the same time. Data memory 0xA0-0xDF is the page buffer; 0x00 holds the start position of the write, 0x01 counts the write cycles started and 0x02 the writes dropped by WP (mod 256).

| Data sheet | Firmware |
|---|---|
| 5.0 control byte 1010 A2 A1 A0 must match the pins | the expected control byte is built from ui[3..5] at each START, before the first bit |
| 5.0 A15 don't care | ignored |
| 6.2 page buffer, six low bits roll over, more than 64 bytes overwrite | each byte goes to the buffer at its page position; at the STOP min(n, 64) positions from the start are written to the window |
| 6.3 WP sampled at the STOP | read at the STOP; high: nothing written, no write cycle, counted |
| 7.0 no ACK during the write cycle, TWC 5 ms max | 2.5 ms (62,500 ticks, the hart's timer) |
| 8.3 roll-over from 7FFFh to 0000h | A14..A0 increment, A15 dropped |

Assumption (the data sheet is silent): a write ended by a repeated START is dropped (the page buffer is written only at a STOP); the address counter has moved on by the bytes received.

## MB85RS64V (`fram.pe`)

| Pin | Use |
|---|---|
| P2 | SCK |
| P3 | SI |
| P4 | SO (driven only while data goes out; released while /CS is high and while data comes in) |
| P5 | /CS |
| P6 | /WP |

Array window: FRAM address a is `ld`/`st` address a & 0xFF, the whole 256-byte load/store space (data memory and frame buffer), repeating 32 times over the 8 KB. The host fills it before the run and reads it with `DATA_R` and `CAP_R`. The status register is kept in a register (power-up 00h).

| Data sheet | Firmware |
|---|---|
| op-codes 06h, 04h, 05h, 01h, 03h, 02h, 9Fh; others are not to be sent | the seven; any other byte is ignored until /CS rises |
| CS rising inside the op-code: not performed | nothing happens |
| WEL set by WREN, reset by WRDI and at the CS rise after a WRSR or WRITE was recognized | as stated, also when the WRITE or WRSR was cut short |
| WRITE: written when 8 bits have come in, address increments and rolls over | stored at the 8th rising edge; a byte cut by /CS is not written |
| BLOCK PROTECT 01: 1800h-1FFFh, 10: 1000h-1FFFh, 11: all | a threshold on A12..A8, set at each WRSR |
| WRITING PROTECT: WEL 0 protects all; WPEN 1 and WP low protect the status register | as stated |
| RDID: 04h 7Fh 03h 02h, then SO holds the last bit | as stated |
| tODV 20 ns at up to 20 MHz | SO changes 1 to 3 ticks after the SCK fall the chip sees (at most 280 ns measured); the master samples at the rise, half a period later |

Every wait for an SCK level times out after 32 ticks and then looks at /CS once (as in `w25q.pe`), so /CS must stay high at least 36 ticks (1.44 us); the data sheet's tD is 60 ns.

## Tests

`test/test_eeprom256_fram.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_eeprom256_fram

`Eeprom256` and `Fram` are written from the data sheets; the windows are the firmware's documented host interface. The I2C controller and monitor are those of `test_i2c.py`; the SPI host is `FlashHost` of `test_w25q.py` (DI at the falling edge, DO read at the rising edge, any DO change while SCK is high fails).

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `78a6277`):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_24c256_datasheet` | 400 kHz, A2 A1 A0 = 101: 55h answers, 50h and 54h do not; byte write and ACK polling; a 64-byte page; 70 bytes from 3F0h wrapping in their page; a write ended by a repeated START; WP high at the STOP (acknowledged, nothing written, the next control byte acknowledged at once); WP high only during the data (written); A15 don't care; random, current and sequential reads across 7FFFh; the window and the counters | PASS | first ACK 2502.5 to 2557.5 us after the write STOP (TWC 5 ms), 460 NACKed polls; tVD;DAT at most 800 ns (40 clocks; Fm limit 900 ns) | 83 s |
| `test_24c256_linux_at24` | 100 kHz, at24 for a 24c256 with pagesize 64: probe read; 100 bytes at 1FD0h as 48 + 52 bytes; the read-back | PASS | 1, 1, 3 and 3 tries; NACKs 0 and 1357 us after each write STOP | 108 s |
| `test_fram_ops` | mode 0, 1 MHz: RDID with the last bit held; RDSR; WRITE without WREN; WREN, WRITE, WEL cleared; upper address bits ignored; roll-over 1FFEh -> 0001h; a data byte and an op-code cut by /CS; WRSR BP 01 (17FEh, 17FFh written, 1800h, 1801h not), WPEN with BP 11, /WP low (WRSR refused) and high; WRDI; SO released while data comes in; the 256-byte array | PASS | SO change at most 280 ns (14 clocks) after the SCK fall, at least 220 ns before the sampling rise | 14 s |
| `test_fram_mode3_speed` | the same sequence in mode 3 at 1 MHz; then RDID, WREN, WRITE and READ at rising rates | PASS | mode 3 like mode 0; correct up to 1.25 MHz, wrong at 1.39 MHz | 31 s |

## Controls

Each control is a copy of one firmware with one planted bug, run with `EE256_FW` or `FRAM_FW`. All four fail.

| Planted bug | Test | First failure |
|---|---|---|
| No page roll-over (the address counter runs on) | `test_24c256_datasheet` | the full-page write lands in the other half of the window: the read at 0012h returns E2h |
| WP not looked at | `test_24c256_datasheet` | "busy after a write with WP high": a write cycle started |
| FRAM WEL kept after WRITE | `test_fram_ops` | RDSR after the WRITE: 02h, model 00h |
| FRAM block protect not applied | `test_fram_ops` | READ from 17FEh: byte at 1800h is 03h, model A3h (the protected address was written) |

## Limits

- Windows of 128 (EEPROM) and 256 (FRAM) bytes, repeated over the address space.
- 24LC256: 400 kHz is the documented speed (the 24FC256's 1 MHz is not), fixed 2.5 ms write cycle.
- MB85RS64V: no /HOLD, SCK up to 1.25 MHz (data sheet 20 MHz), /CS high at least 1.44 us; the status register is volatile here (non-volatile on the part).
