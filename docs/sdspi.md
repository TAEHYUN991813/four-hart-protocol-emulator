# SD memory card, SPI mode

| File | Role | Words |
|---|---|---|
| `firmware/sdspi.pe` | An SD memory card seen from an SPI host: SPI mode entry with CMD0, CMD8 (R7), CMD55 + ACMD41 initialisation, CMD58 (R3, OCR with CCS), CMD59 CRC checking, CMD17 block read and CMD24 block write with CRC7, CRC16, data token, data response and busy. Hart 0 runs the bus, hart 1 times the programming busy period. | 335 of 512 (hart 1 starts at word 325) |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`shout`/`shin`, `waitp.to`, `tset`/`twait`, the CRC unit for both CRC7 and CRC16, `ld`/`st` on the data memory and the frame buffer); the RTL is unchanged. Checked in simulation, and on a board as said under Limits.

Section numbers are those of the SD Specifications Part 1 Physical Layer Simplified Specification, Version 9.10 (December 2023), downloaded from sdcard.org.

| Spec item | Section | Firmware |
|---|---|---|
| SPI mode entered by CMD0 with CS low; only a right CRC (95h for CMD0) is answered before that | 7.2.1, 7.2.2 | `SPIM`; commands before it are not answered |
| Command: 0, 1, index, 32-bit argument, CRC7, 1 | 7.3.1.1 Table 7-1 | `hunt`: a byte 01xxxxxx starts a command |
| CRC7, G(x) = x^7 + x^3 + 1; CRC16, G(x) = x^16 + x^12 + x^5 + 1 | 4.5 | the CRC unit, `0x1200` (left aligned) and `0x1021`, start 0 |
| CRC checking off after CMD0, on by CMD59; CMD8's CRC always checked; a CRC error sets R1 bit 3 | 7.2.2, Table 7-5 | `insp`, `crcb` |
| R1 bits: idle 0, illegal command 2, com crc error 3 | 7.3.2.1 Figure 7-9 | `ill`, `crcb` |
| CMD8 R7: R1, version 0, VCA echoed when VHS is supported (0001b), check pattern echoed | 7.3.1.4, 7.3.2.6 | `c8` |
| CMD8 before ACMD41; ACMD41 repeated until idle is 0; a high capacity card stays busy without CMD8 or with HCS = 0 | 7.2.1, Figure 7-1 note 1 | `c41`; `INIT` busy answers before ready |
| CMD58 R3: R1 and OCR; bit 31 power up done, bit 30 CCS, bits 23..15 2.7 to 3.6 V | 7.3.2.4, 5.1 Table 5-1 | `c58`: C0FF8000h ready, 00FF8000h idle |
| Read: R1, then start block FEh, the block, CRC16 | 7.2.3, 7.3.3.2 | `rd`, one FFh byte before FEh |
| Write: R1, the host's FEh and block and CRC16, data response xxx0sss1 (010 accepted, 101 CRC error), busy (DO low) while programming | 7.2.4, 7.3.3.1 | `wr`, `wok`, `bz`; 05h or 0Bh |
| CS high during busy releases DO; reselected while busy, DO is low again and commands are rejected | 7.2.4 | `hunt` sends 00h and ignores commands while `BUSY` |
| Block addressing with 512-byte blocks (SDHC) | 7.2.3 | block 0 holds the window; see below |

The card answers one byte after the command: one FFh byte (NCR = 1), then R1. The SPI timing section 7.5 is removed from the simplified edition; NCR of 0 to 8 bytes is taken from a secondary source (ChaN, "How to Use MMC/SDC").

Block contents: block 0 holds a 64-byte window in its first bytes; the rest of every block reads 00h and is not stored. The window is double buffered in the frame buffer (`0x20` and `0x60`; `ACT` at `0x09` says which one is current), so a block rejected for its CRC changes nothing. Ethernet and the capture cannot run with this firmware.

Not implemented: SDSC byte addressing and CMD16, multiple block commands (CMD18, CMD25, CMD12), CMD9/CMD10 (CSD, CID), CMD13 and ACMD13 (status), erase, write protection, lock/unlock, data error tokens, the SD bus mode.

## Pins

| Constant | Default | Use |
|---|---|---|
| `SCK` | P2 | from the host |
| `DI` | P3 | host to card, taken at each SCK rise |
| `DO` | P4 | card to host, changed after each SCK fall, push-pull while CS is low, released while CS is high |
| `CS` | P5 | active low |

The pins are those of `spi_device.pe` and `w25q.pe`. SPI mode 0, MSB first.

## Timing

Every SCK wait times out after `TMO` = 32 ticks and then looks at CS once, so CS high ends a transfer at any point. The decode of a command (CRC, index, R1) runs between the eighth rise of the CRC byte and the first rise of the next byte, one SCK period: 125 ticks at 400 kHz. The longest decode, ACMD41, takes about 52 ticks, so the limit is near 480 kHz: a run of the same initialisation at 500 kHz (50 ticks per period) lost the ACMD41 answer. The host must keep CS high for more than `TMO` ticks to end a transfer.

## Host interface

| Address | Use |
|---|---|
| `0x04` INIT | ACMD41 answers with idle = 1 before the card is ready (0: 2) |
| `0x08` BT | programming time in units of 1000 ticks (40 us; 0: 25, 1 ms) |
| `0x10` | command CRC errors |
| `0x11` | blocks written |
| `0x12` | blocks rejected (CRC16 wrong while checking is on) |
| frame buffer `0x20..0x9F` | the window, two 64-byte halves (host access with `FRAME_W` and `CAP_R`) |

## Words

| Part | Words |
|---|---|
| Setup and defaults | 21 |
| Command start, argument, CRC7 check, SPI mode entry | 64 |
| Command decode: CMD0, 8, 55, ACMD41, 58, 59, 17, 24, illegal | 93 |
| Response (NCR byte, R1, R3, R7) | 13 |
| Block read, CRC16 | 38 |
| Block write, CRC16 check, data response, busy | 75 |
| Byte exchange with CS check | 21 |
| Hart 1: programming time | 10 |
| Total | 335 |

## Tests

`test/test_sdspi.py` (cocotb). The host model is written from the simplified specification (sections in the module docstring): CRC7 and CRC16 checked against the examples of 4.5, commands built from Table 7-1, the initialisation flow of Figure 7-2, R1/R3/R7 and the data tokens. It records every DO change and fails on any DO change while SCK is high. Only the host interface above is taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_sdspi

| Test | What | Result (2026-11-11) |
|---|---|---|
| `test_sd_model` | CRC7 of CMD0, CMD17 and the CMD17 response (4.5 examples), the CMD0 CRC byte 95h, CRC16 of 512 bytes of FFh (7FA1h) | PASS |
| `test_sd_init_rw` | 400 kHz: 80 clocks with CS high, CMD0, CMD8 (1AAh), CMD58, CMD59, ACMD41 until ready (INIT 3), CMD58; read block 0 (the window, preset by `FRAME_W`) and block 5; write block 0 (BT 2 ms) and read it back; write block 3 and read it back | PASS: R1 after one FFh byte; 4 ACMD41; FEh after one FFh byte; every CRC16 right; block 0 = the window then zeros, block 3 zeros after the write; busy 2040.0 us (101 bytes of 00h); no DO change while SCK high, DO set at least 1090 ns before each SCK rise; counters (0, 2, 0); late flags 0 |
| `test_sd_errors` | CMD8 before CMD0 and CMD0 with a bad CRC (not answered); CMD17 while idle; ACMD41 without CMD8 and with HCS = 0 (stays busy); CMD8 with a bad CRC while checking is off; CMD8 with VHS 0010b (VCA 0); CMD5; CMD41 without CMD55; a bad CRC with checking off (not checked) and on; a block with a bad CRC16 (rejected, not stored); CS high during busy and the card reselected while busy | PASS: not answered before SPI mode; CMD17 idle 05h; CMD8 bad CRC 09h; VCA 0; CMD5 05h; CMD41 05h; CMD58 bad CRC 09h; data response 0Bh and block 0 unchanged; DO released while CS high in busy, 00h after reselecting and no answer to CMD58; busy 4030.0 us for BT 4.0 ms; counters (2, 1, 1) |

## Controls

Each change was made in a copy of `sdspi.pe` and run with `SD_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| CMD8's CRC not checked while checking is off | `test_sd_errors` | CMD8 with a bad CRC answered 01h instead of 09h |
| ACMD41 ready without CMD8 | `test_sd_errors` | the card turns ready although CMD8 was never sent |
| The window bytes left out of the read CRC16 | `test_sd_init_rw` | the host model finds the CRC16 of block 0 wrong |
| No programming busy (`BUSY` never set) | `test_sd_init_rw` | busy 40.0 us instead of 2 ms |

## Limits

- One block size (512) and block addressing; only the first 64 bytes of block 0 are stored.
- SCK up to 400 kHz (checked); 500 kHz fails at ACMD41 because the command decode does not fit one SCK period. The identification clock fOD is at most 400 kHz anyway, but a host that speeds up after initialisation must stay at 400 kHz.
- NCR is always 1 byte, the read access time always one FFh byte.
- On the board (bit `0eeefc8d`, 2026-11-23) the emulated card answered an STM32G474 SPI master byte for byte as predicted, block CRC16 included, in the second run; the first run differed because our G474 firmware drove CS inverted ([evidence](../evidence/board_spidev_g474_0eeefc8d_20261123)). No real host's SD stack, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| SD Specifications Part 1 Physical Layer Simplified Specification | Version 9.10, December 2023 (sections 4.5, 5.1, 6.4.1, 7.2, 7.3) | everything above (original text) |
| ChaN, "How to Use MMC/SDC", elm-chan.org | as read on 2026-11-11 | NCR 0 to 8 bytes (secondary; section 7.5 of the simplified edition is removed) |
