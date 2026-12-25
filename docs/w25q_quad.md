# W25Q128JV with Quad SPI reads (`firmware/w25q_quad.pe`)

| File | Role | Words |
|---|---|---|
| `firmware/w25q_quad.pe` | `w25q.pe` (the W25Q128JV flash emulation: JEDEC ID, status, write enable, read, fast read, page program, sector and chip erase, BUSY times on hart 1) with Quad SPI added: Fast Read Quad Output (6Bh), Fast Read Quad I/O (EBh) and Read Status Register-2 (35h). IO0-IO3 are P4-P7, so a data nibble is one `wrp`. | 481 of 512 (hart 1 from word 443) |

`w25q.pe` itself is unchanged (it keeps the board pin map of `spi_device.pe`); the quad version is a separate file with its own pin map. No RTL change. Checked in simulation only.

## Source

Winbond W25Q128JV data sheet, Revision F (March 27, 2018), the same document as `docs/w25q.md`:

| Section | Used for |
|---|---|
| 7.1.4 | QE is S9 (status register 2 bit 1); fixed to 1 on the IQ/JQ parts, which this device answers as (9Fh: EFh 40h 18h). With QE = 1, /WP and /HOLD are IO2 and IO3 |
| 8.2.4 | 35h reads status register 2, repeated until /CS rises, also while BUSY |
| 8.2.9, Figure 20 | 6Bh: instruction and 24-bit address on IO0, 8 dummy clocks, then data on IO0-IO3; the IO pins must be high impedance before the falling edge of the first data clock |
| 8.2.11, Figure 24a | EBh: instruction on IO0, A23-A0 and M7-M0 on IO0-IO3 (6 + 2 clocks), 4 dummy clocks, then data |
| 8.1.2 notes 8, 9, 11 | address nibbles IO3..IO0 = A23..A20 first; data IO3..IO0 = D7..D4, then D3..D0; M7-M0 should be Fxh (this part has no continuous read mode) |
| 7.1.1 | while BUSY only the status reads are taken |

## Pins

| Pin | Use |
|---|---|
| P2 | CLK |
| P3 | /CS |
| P4 | IO0 (DI) |
| P5 | IO1 (DO) |
| P6 | IO2 |
| P7 | IO3 |

## Behaviour

| Instruction | Firmware |
|---|---|
| 35h | 02h on DO for every byte until /CS rises, accepted while BUSY (checked before the BUSY test) |
| 6Bh | address on DI as for 0Bh, the same 8 dummy clocks, then at each falling edge one nibble on P7-P4 (`woe` F0h, `wrp`): D7..D4 then D3..D0; the next byte is fetched in the low half of its second clock |
| EBh | decoded right after the instruction byte (its address comes on four lines at once): A23-A16, A15-A8, A7-A0 and M7-M0 read with `rdp` at the rising edges (two per byte), 4 dummy clocks during which the window address is worked out, then data as for 6Bh |
| any quad read while BUSY | ignored: the IO lines stay released |

The window is that of `w25q.pe`: flash bytes 000000h-00007Fh are the frame buffer, every other address reads FFh, and a quad read runs on past 00007Fh with FFh. At /CS high the firmware releases all four IO lines (`woe` 0). Every wait for a CLK level times out and looks at /CS (`w25q.pe`'s scheme), so a quad read cut short by /CS ends the instruction.

## Tests

`test/test_w25q_quad.py` (quad reads), and `test/test_w25q.py` run on the quad file (single SPI), both from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_w25q_quad
    W25Q_FW=<repo>/firmware/w25q_quad.pe W25Q_PINS=2,4,5,3 PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_w25q

`QuadHost` is written from the sections above: it drives CLK, /CS and IO0-IO3, changes its outputs at the falling edges, lets go of the IO lines from the first dummy clock and samples at the rising edges; it checks that the chip drives no IO line before the data clocks and that no IO line changes while CLK is high. The data and the BUSY state come from `FlashModel` of `test_w25q.py`. `W25Q_PINS` (new, default 2,3,4,5) lets `test_w25q.py` run on the quad pin map.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `78a6277`):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_w25q_quad_reads` | mode 0, 1 MHz: 35h = 02h 02h 02h; 6Bh from 000000h (16 bytes), from 000078h (FFh after 00007Fh), from 010000h; EBh from 000010h and 00007Ch; a page program, then 6Bh and EBh while BUSY (not answered, IO released), EBh across the programmed bytes after BUSY; a 6Bh cut by /CS inside the data; then 9Fh, 03h and the window in single SPI | PASS | IO change at most 200 ns (10 clocks) after the CLK fall, at least 300 ns before the rise | 16 s |
| `test_w25q_quad_mode3_speed` | 6Bh and EBh in mode 3 at 1 MHz; both in mode 0 at rising rates | PASS | right up to 1.25 MHz (margin 140 ns), wrong at 1.39 MHz | 11 s |
| `test_w25q.py` (all 6 tests) on `w25q_quad.pe` | the single-SPI suite of `docs/w25q.md` on the quad pin map | PASS | every instruction right up to 1.56 MHz (`w25q.pe`: 1.79 MHz; the 35h, EBh and 6Bh checks lengthen the decode); 9Fh to 2.27 MHz | 471 s |

## Controls

Each control is a copy of `w25q_quad.pe` with one planted bug, run with `W25Q_FW=<path>`. Both fail.

| Planted bug | Test | First failure |
|---|---|---|
| D3..D0 sent first | `test_w25q_quad_reads` | 6Bh from 000000h: chip `ee d9 f7 ...`, model `8b d8 0e ...` |
| EBh decoded before the BUSY check | `test_w25q_quad_reads` | "EBh while BUSY: answered while BUSY" |

## Limits

- No Quad Input Page Program (32h), Fast Read Dual (3Bh, BBh), Set Burst with Wrap (77h) or the QE write path (31h): QE is fixed to 1 as on the IQ/JQ parts.
- CLK up to 1.25 MHz for the quad reads (the part: 133 MHz).
- 481 of 512 words are used.
