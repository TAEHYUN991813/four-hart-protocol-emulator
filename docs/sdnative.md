# SD card, SD bus 1-bit mode

| File | Role | Words |
|---|---|---|
| `firmware/sdnative.pe` | One hart: an SDHC memory card on the SD bus in 1-bit mode: 48-bit commands with CRC7, the responses R1, R2, R3, R6 and R7, identification (CMD0, CMD8, CMD55 + ACMD41, CMD2, CMD3), CMD7 select, CMD13 status, CMD17 one block on DAT0 with its CRC16. | 337 of 512 |

This protocol was not part of the design when the RTL was written. It uses only existing instructions (`shin` as a pin test, `shout`, `high`/`low`/`rel`, the CRC unit for CRC7 and CRC16, `ld`/`st` on the data memory and the frame buffer); the RTL is unchanged. Checked in simulation only, not on a board. The SPI mode of SD cards is a separate firmware (`docs/sdspi.md`).

Section and table numbers are those of the SD Specifications Part 1 Physical Layer Simplified Specification, Version 9.10 (December 2023). The bus timing tables (4.12) are removed from the simplified edition; the response delays come from secondary sources (see the table).

| Spec item | Section | Firmware |
|---|---|---|
| Commands: start bit 0, transmission bit 1, index (6), argument (32), CRC7, end bit 1, MSB first; taken at the CLK rise; responses and data change after the fall | 3.6, 4.7.2 | `cw`, `cb1`; `send` |
| CRC7 x^7 + x^3 + 1 over the first 40 bits; CRC16 x^16 + x^12 + x^5 + 1 over each data line | 4.5 | the CRC unit (polynomials 1200h, 1021h) |
| Identification: CMD0 to idle; CMD8 with VHS 0001b and the check pattern (R7, no response for other voltages); ACMD41 (R3) busy until ready, CCS 1 when HCS is 1 after CMD8; CMD2 (R2, CID) to ident; CMD3 (R6, RCA) to stby | 4.2.1 to 4.2.3, Figure 4-2 | `c8`, `a41`, `c2`, `c3` |
| CMD7 with the card's RCA selects it (stby to tran), another RCA deselects it; CMD13 sends the status; CMD17 in tran reads a block | 4.3, 4.7.4 | `c7`, `c13`, `c17` |
| R1 (index, 32-bit card status, CRC7), R2 (0 0 111111, CID bits 127..1 with the CID's own CRC7), R3 (0 0 111111, OCR, 1111111 1), R6 (RCA, status bits 23, 22, 19, 12..0), R7 (0 0 001000, VHS, check pattern) | 4.9 | `r1r`, `crc6`, R2 built at start-up, R3 at `R3B`, `c3`, `c8` |
| Card status: COM_CRC_ERROR (23) and ILLEGAL_COMMAND (22) for the previous command, CURRENT_STATE (12..9), READY_FOR_DATA (8), APP_CMD (5) | 4.10.1, Table 4-42 | `ERR`, `r1r` |
| A command with a CRC error or an illegal command gets no response; the error shows in the next response | 4.6.1, 4.10.1 | `cw` (CRC), `ill` |
| Single block read: start bit 0, 512 bytes MSB first, CRC16, end bit 1 on DAT0 | 4.3.3, 3.6.1 | after the R1 of CMD17 |
| CID: its own CRC7 in bits 7..1, bit 0 = 1 | 5.2 | start-up |
| Identification clock fOD at most 400 kHz | 6.6.6 | the tests run at 400 kHz |
| NCR at least 2 clock periods between a command's end bit and the response's start bit; NID = 5 for CMD2 and ACMD41 (two Z periods, then P bits) | removed from 9.10; SD Physical Layer 1.10, Figure 25 as quoted in comp.arch.embedded, "SD memory protocol timing issue" (2005); Microchip HSMCI documentation (NID cycles = 5) (secondary) | every response 5 clock periods after the end bit |

Not implemented: 4-bit mode, writes, multiple blocks, CMD9/CMD10 (CSD, CID in tran), CMD6 and speed modes, voltage switching, busy on DAT0 after CMD7 (R1b with no busy), the SD status (ACMD13), the SCR (ACMD51), the card's own block storage beyond the 64-byte window.

## Pins

| Constant | Default | Use |
|---|---|---|
| `CLK` | P2 | the SD clock from the host |
| `CMD` | P3 | commands from the host; the card drives it only for its responses |
| `DAT` | P4 | DAT0: the card drives it only for a block |

## Timing

The card polls CLK with `shin` (four ticks per poll) and takes CMD at each rise. After a command's end bit it checks the CRC7 and decodes the command; ACMD41 and CMD2 consume the first fall after the end bit within one clock period, so their responses start exactly 5 clock periods after the end bit (two periods with CMD released, three with CMD high as P bits). The other commands do the same when their decode fits in one period, otherwise their responses come one period later (NCR 5 or 6, within 2..64). At 400 kHz each period is 62 ticks. After the end bit of the R1 response to CMD17, DAT0 stays high for 8 clocks and the start bit of the block comes on the 9th (the test counts the clocks from the one after the end bit and reports 9).

## Host interface

There are no host commands; the host sets the data memory before the card starts.

| Address | Use |
|---|---|
| `0x00` | state: 0 idle, 1 ready, 2 ident, 3 stby, 4 tran |
| `0x05` | ACMD41 busy answers before ready (0: 2) |
| `0x06`, `0x07` | RCA (0: 1234h) |
| `0x08`, `0x09`, `0x0A` | counts: responses, commands with a bad CRC or end bit, blocks |
| `0xA1..0xAF` | the CID bytes 15 to 1 (byte 0, the CRC7, is computed at start-up) |
| frame buffer `0x20..0x5F` | the first 64 bytes of block 0 (the rest of every block reads 00h) |

## Words

| Part | Words |
|---|---|
| Start-up: defaults, the CID's CRC7, the R3 template | 45 |
| Command receive, CRC7 check | 38 |
| Decode, illegal commands | 34 |
| CMD55, CMD13, CMD17, CMD8, ACMD41, CMD2, CMD3, CMD7 | 100 |
| R1 and the CRC7 of a response | 30 |
| Response bits, block set-up | 35 |
| Block on DAT0 with its CRC16 | 37 |
| RCA match | 8 |
| Clock edge waits | 10 |
| Total | 337 |

## Tests

`test/test_sdnative.py` (cocotb). The host model is written from the specification sections above. Only the pins, the CID and window locations and the data memory addresses are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_sdnative

| Test | What | Result (2026-11-12) |
|---|---|---|
| `test_sdn_identify_read` | 400 kHz: 80 clocks, CMD0, CMD8, CMD55 + ACMD41 until ready, CMD2, CMD3, CMD7, CMD13, CMD17 of block 0 (the window) and of block 5; NCR and NID, the Z bits, CMD and DAT0 changes | PASS: R7 01AAh; 4 ACMD41 (3 busy), OCR C0FF8000h; CID with its CRC7 64h; RCA 1234h; CMD7 stby to tran, CMD13 tran; block 0 the window then zeros, block 5 zeros, CRC16 right, end bit 1; the data start bit 9 clocks after the R1; every response 5 clock periods after the command's end bit (NID 5 for ACMD41 and CMD2, NCR 5 for CMD8 and CMD3); CMD not driven in the two Z periods; CMD changed only while CLK was low; counters 15 responses, 0 bad, 2 blocks |
| `test_sdn_errors` | CMD8 with VHS 0010b; ACMD41 without CMD8 and with HCS 0; a bad CRC7; CMD17 in idle; CMD7 with another RCA; CMD0 back to idle | PASS: no response to VHS 0010b; ACMD41 stays busy without CMD8 and with HCS 0; no response to the bad CRC, then COM_CRC_ERROR in the next R1; no response to CMD17 in idle, then ILLEGAL_COMMAND; no response to CMD7 with another RCA, still stby; after CMD0 no response to CMD2 (idle) |

## Controls

Each change was made in a copy of `sdnative.pe` and run with `SDN_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| One more fall before the P bits (responses a clock later) | `test_sdn_identify_read` | NID 6 for every ACMD41 and CMD2 (5 required) |
| The block data not fed into the CRC16 | `test_sdn_identify_read` | block 0: the CRC16 does not match the data |
| No CRC7 check on commands | `test_sdn_errors` | the command with a bad CRC7 answered |

## Limits

- 1-bit mode, single block reads only; the 64-byte window is the only stored data.
- The response delays come from secondary sources (the timing tables are not in the simplified edition).
- Clock up to the 400 kHz identification rate checked; the card's polling decides how fast it can go.
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| SD Specifications Part 1 Physical Layer Simplified Specification | Version 9.10, December 2023 | everything except the response delays (original text) |
| SD Physical Layer Specification 1.10, Figure 25, as quoted in the comp.arch.embedded thread "SD memory protocol timing issue" | 2005 | Z bits, P bits, NID = 5 (secondary) |
| Microchip HSMCI (High Speed MultiMedia Card Interface) documentation, MAXLAT and NID | as read on 2026-11-12 | NID = 5 cycles (secondary) |
