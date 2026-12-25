# VGA 640x480 at 60 Hz

| File | Role | Words |
|---|---|---|
| `firmware/vga.pe` | VGA output with the VESA DMT 640x480 at 60 Hz timing: HSYNC and VSYNC on hart 0, the picture on hart 1 through the general outputs: 8 colour bars, or 16 rows of 8 cells from the 128-byte frame buffer, 2 bits per colour. | 114 of 512 (hart 1 starts at word 26) |

Word counts are from `tools/peasm.py`. This protocol was not part of the design when the RTL was written. It uses only existing instructions (`twait` grid, `wrp`/`woe` for both sync pins at once, `waitp` on the chip's own sync pins, `gpo`, `ld [r]` from the data memory and the frame buffer); the RTL is unchanged. Checked in simulation only, not on a board.

## Source

VESA, "VESA and Industry Standards and Guidelines for Computer Display Monitor Timing (DMT)", Version 1.0, Rev. 13, February 8, 2013 (105 pages; public PDF, read from the copy at `glenwing.github.io/docs/VESA-DMT-1.13.pdf`). The 640x480 at 60 Hz entry is on page 21 (section 4, DMT ID 04h); Table 1-1 (page 7) lists it as an industry standard, and the entry says "For Reference Only - Not a VESA Standard". The entry splits the blanking into borders and porches: the usual "front porch 16, back porch 48" are its right border 8 + front porch 8 and back porch 40 + left border 8, and vertically "front porch 10, back porch 33" are bottom border 8 + front porch 2 and back porch 25 + top border 8.

| Spec item | Section | Firmware |
|---|---|---|
| Pixel clock 25.175 MHz +-0.5 % | 4, p. 21 | no pixel clock (one 40 ns tick is 1.007 px); a monitor locked to the 794-tick line makes 25.1889 MHz (+553 ppm) |
| Horizontal total 800 px, 31.778 us (31.469 kHz) | 4, p. 21 | 794 ticks, 31.760 us |
| Addressable 640 px, 25.422 us | 4, p. 21 | 8 cells of 79 or 80 ticks, 636 ticks in all |
| Right border 8, front porch 8, back porch 40, left border 8 px | 4, p. 21 | borders drawn black like the porches |
| Hor Sync Time 96 px (3.813 us), Hor Sync Polarity NEGATIVE | 4, p. 21; 3.3, p. 14 | HSYNC low for 95 ticks |
| Vertical total 525 lines: addressable 480, bottom border 8, front porch 2, sync 2, back porch 25, top border 8 | 4, p. 21 | 2 + 33 + 480 + 10 lines |
| Ver Sync Polarity NEGATIVE | 4, p. 21; 3.3, p. 14 | VSYNC low for 2 lines |
| Order: sync, back porch, top/left border, addressable, bottom/right border, front porch | 3.3, p. 14 | the same, horizontally and vertically |
| VSYNC edges coincide with HSYNC leading edges ("Vertical Retrace Interval") | 3.5, p. 16 | `wrp` changes both pins in the same clock |

Lines are counted from their HSYNC leading edge, so the line that holds addressable line n starts 144 px (sync 96 + back porch 40 + left border 8) before that line's picture. VSYNC starts with the HSYNC leading edge of the line that holds line 490 (Ver Sync Start = 490 lines), 144 px before that line's addressable start: of the HSYNC leading edges (section 3.5 asks for coinciding edges) it is the one nearest to 490 lines after the start of addressable line 0. Measured: 777,835 clocks = 15.557 ms after the start of addressable line 0 (Ver Sync Start 15.571 ms; at exactly 25.175 MHz this edge would be at 15.565 ms).

## Pins

| Pin | Use |
|---|---|
| `uio[0]` (P0) | HSYNC, push-pull, negative (low during the sync) |
| `uio[1]` (P1) | VSYNC, push-pull, negative |
| `uio[2]` to `uio[7]` | not used, left as inputs |
| `uo[7]`, `uo[6]` | red, bits 1 and 0 (`gpo` bits 5, 4) |
| `uo[5]`, `uo[4]` | green, bits 1 and 0 (`gpo` bits 3, 2) |
| `uo[3]`, `uo[2]` | blue, bits 1 and 0 (`gpo` bits 1, 0) |

Each colour takes a 2-bit resistor DAC into the monitor's 75 ohm input (outside the chip, not checked here). Before hart 0 runs, P0 and P1 are inputs and the colour outputs are 0.

Why the colour is on the general outputs: `gpo` writes all six colour bits in one instruction and touches no protocol pin. Colour on P2 to P7 would need `wrp`, which writes P0 and P1 too, so the picture hart would overwrite the sync levels of the other hart, or six `high`/`low` instructions per colour change (six ticks, about 6 px).

## Timing (measured)

Measured by the test's monitor model from the pin edges, in clocks of 20 ns (one tick = 2 clocks = 40 ns), over every line of every judged frame, 2026-11-11. Every value was the same in every line and frame (no jitter). Positions are from the HSYNC leading edge. The DMT value is the page 21 entry at 25.175 MHz; "locked px" is the width on the pixel grid of a monitor locked to the 794-tick line (1588/800 clocks per pixel).

| Item | DMT (page 21) | Ticks | Clocks | us | Deviation from DMT | Locked px |
|---|---|---|---|---|---|---|
| Line (H total) | 800 px, 31.778 us | 794 | 1588 | 31.760 | -0.055 % (31,486.1 Hz vs 31,468.75 Hz: +553 ppm) | 800 |
| HSYNC low | 96 px, 3.813 us | 95 | 190 | 3.800 | -0.35 % | 95.72 |
| HSYNC trailing edge to picture (back porch 40 + left border 8) | 48 px, 1.907 us | 47.5 | 95 | 1.900 | -0.35 % | 47.86 |
| Picture start (HSYNC leading edge to addressable) | 144 px, 5.720 us | 142.5 | 285 | 5.700 | -0.35 % | 143.58 (-0.42 px) |
| Addressable | 640 px, 25.422 us | 636 | 1272 | 25.440 | +0.07 % | 640.81 |
| Picture end to next line (right border 8 + front porch 8) | 16 px, 0.636 us | 15.5 | 31 | 0.620 | -2.4 % | 15.62 |
| Cell (bar) | 80 px, 3.178 us | 80 or 79 | 160 or 158 | 3.200 or 3.160 | +0.70 % or -0.56 % | 80.60 or 79.60 |
| Frame (V total) | 525 lines, 16.683 ms | 416,850 | 833,700 | 16,674.0 | -0.055 % | |
| VSYNC low | 2 lines, 63.555 us | 1588 | 3176 | 63.520 | -0.055 % | |
| VSYNC leading edge to HSYNC leading edge | coincide (3.5) | 0 | 0 | 0 | | |
| Lines: VSYNC, back porch + top border, addressable, bottom border + front porch | 2, 25 + 8, 480, 8 + 2 | | | | exact (525 per frame) | |

Frame rate: 1 / 16.674 ms = 59.9736 Hz (DMT 59.9405 Hz, +553 ppm); the monitor's pixel clock is 800 / 31.760 us = 25.1889 MHz, inside the DMT +-0.5 %. The vertical durations are whole lines and deviate like the line (-0.055 %); the horizontal ones are rounded to the 20 ns grid of the two harts.

Cell edges, measured from the HSYNC leading edge, against the DMT position on the locked grid (144 + 80k px x 1588/800 clocks):

| Edge k | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 (end) |
|---|---|---|---|---|---|---|---|---|---|
| Measured (clocks) | 285 | 445 | 603 | 763 | 921 | 1079 | 1239 | 1397 | 1557 |
| DMT on the locked grid | 285.84 | 444.64 | 603.44 | 762.24 | 921.04 | 1079.84 | 1238.64 | 1397.44 | 1556.24 |
| Error (px) | -0.42 | +0.18 | -0.22 | +0.38 | -0.02 | -0.42 | +0.18 | -0.22 | +0.38 |

The bar pattern has no edge 8 (the last bar is black); edge 8 was measured with the frame buffer. The late flags of both harts were clear after every run.

## Host interface and settings

Data memory, written by the host with `DATA_W` before the run (both harts stopped) and read with `DATA_R` at any time. Hart 1 reads MODE once at start.

| Address | Name | Use |
|---|---|---|
| `0x00` | MODE | 0: colour bars; any other value: the frame buffer |
| `0x01` | FRAMES | hart 1 counts the frames it drew (mod 256) |
| `0x08` to `0x0F` | | bar colours, left to right; hart 1 writes them at start in mode 0 |
| `0x20` to `0x9F` | | frame buffer: row r (addressable lines 30r to 30r + 29, r = 0 to 15), cell c (pixels 80c to 80c + 79, c = 0 to 7) at `0x20 + 8r + c` |

A colour byte is `00RRGGBB` (bits 7 and 6 are ignored). The bars are, left to right, white `0x3F`, yellow `0x3C`, cyan `0x0F`, green `0x0C`, magenta `0x33`, red `0x30`, blue `0x03`, black `0x00`, each channel at full level.

The host writes the frame buffer with `FRAME_W` (frame byte 2k is the high byte of word k, so cell `0x20 + i` is frame byte i), before the run or while the picture runs: hart 1 reads every cell again in every line, so a change shows from the next line drawn. There is no double buffer: a frame drawn while the host writes shows the old cells above and the new ones below. The host FIFO is not used.

Run with CTRL 3 (both harts). CTRL 1 gives the sync with a black picture; hart 1 can be started later (CTRL 3 without a soft reset) and draws from the next frame on.

## How it works

Hart 0 runs a `twait` grid of 794 ticks, one line per `twait`. Each line writes both sync pins with `wrp` at its leading edge (HSYNC low, VSYNC as the line type wants), counts 93 ticks with `djnz`, and writes HSYNC high again: 95 ticks low. A subroutine draws a given number of lines with given levels; the frame is five calls (2 VSYNC lines, 33, 240, 240, 10). Because each line starts at a `twait`, the line period is exact no matter how long the call and the loop counters take, as long as that stays below 794 ticks; the late flag of hart 0 would show any line that did not.

Hart 1 never writes a protocol pin. It reads HSYNC and VSYNC back through the input synchronizer (`waitp` on P0 and P1), which delays them by a fixed three clocks, so its picture stays locked to the sync without any drift. It waits for the end of VSYNC, skips 32 more HSYNC leading edges (33 back porch lines in all), then for each of 480 lines waits for the HSYNC leading edge, loads the first cell of the row, and starts a chain of `tset`/`twait` that puts each `gpo` exactly where its cell begins: 136 + 5 ticks after the `waitp`, then cells of 80, 79, 80, 79, 79, 80, 79 and 80 ticks, and black after the last one. The next cell is loaded during the current one. After 30 lines the row address moves on by 8 (by 0 in the bar mode, where every row is the same 8 bytes). After 480 lines it counts the frame and waits for the next VSYNC.

Hart 0 changes its pins on even clocks and hart 1 on odd clocks (the clocks after the HSYNC leading edge), so the two together place edges on a 20 ns grid. The widths 80/79 were picked to put each cell edge on the odd clock nearest to its DMT position on the grid of a monitor locked to the 794-tick line (pixel = 1588/800 clocks): 0.84 clocks (0.42 px) at most.

## Words

| Part | Words |
|---|---|
| Hart 0: pins and timer setup | 4 |
| Hart 0: frame (five calls) | 15 |
| Hart 0: line subroutine | 7 |
| Hart 1: mode, bar table | 24 |
| Hart 1: VSYNC and back porch | 9 |
| Hart 1: rows, lines and the 8 cells | 51 |
| Hart 1: frame counter | 4 |
| Total | 114 |

## Tests

`test/test_vga.py` (cocotb). The monitor model is written from the DMT entry and sections 3.3 and 3.5 (module docstring), not from the firmware. It records every change of P0, P1 and `uo[7:2]` with its clock number (changes inside one clock are merged: the simulator can show `uo_out` changing in several delta steps) and judges whole frames, VSYNC leading edge to VSYNC leading edge:

- HSYNC: leading edges are the falling ones (negative polarity); every line period within the DMT pixel clock tolerance (+-0.5 % of 800 px at 25.175 MHz); the low time within 1 px of 96 px on the pixel grid of that line (period / 800). One pixel because the chip's tick is 1.007 px: a width can only be a whole number of ticks.
- VSYNC: low for 2.00 line periods, both edges within 1 px of an HSYNC leading edge (section 3.5); 525 HSYNC periods from one VSYNC leading edge to the next.
- Picture: line 35 after the VSYNC leading edge (2 + 25 + 8) holds addressable line 0, and pixel x starts 144 + x px after the HSYNC leading edge. The model samples the colour in the middle of all 640 pixels of all 480 lines, and checks every colour edge: one per change of colour between cells, each less than 0.5 px from its cell boundary, with the new cell's colour. Half a pixel is the tolerance because a monitor sampling in the pixel middles then shows every pixel right, and the 40 ns tick (1.007 px) cannot do much better: an edge on the tick grid can be up to 0.5 tick from where it should be. The blanking (all other lines, and outside the 640 px) must be colour 0.
- After the frames: both late flags clear (STATUS byte 3), FRAMES, and in mode 0 the bar table read back with `DATA_R`.

Only the firmware's host interface (pins, MODE, FRAMES, bar order, frame buffer layout) is taken from this document. Run from a private directory (`FST=-none`: no waveform dump):

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build FST=-none COCOTB_TEST_MODULES=test_vga

One run of the whole module on 2026-11-11 (RTL): **TESTS=3 PASS=3 FAIL=0**, 136.0 ms of simulated time, 572 s of simulation (574 s of wall time with the wait for a simulation slot) on the loaded server. `COCOTB_TEST_FILTER` runs one test.

| Test | What | Result (2026-11-11) | Simulated / wall |
|---|---|---|---|
| `test_vga_bars` | MODE 0, both harts; the monitor over two whole frames, each judged as it ends | PASS: 1050 of 1050 lines 1588 clocks, HSYNC low 190 clocks in every line, VSYNC low 3176 clocks and in the clock of an HSYNC leading edge (0 clocks apart), 525 lines per frame, 833,700 clocks per frame; 960 picture lines, 614,400 pixel middles right, every edge at 285, 445, 603, 763, 921, 1079, 1239, 1397 clocks, largest edge error 0.423 px; late flags clear; FRAMES 2; bar table `63 60 15 12 51 48 3 0` | 34.0 ms / 120 s |
| `test_vga_framebuffer` | MODE 1, 128 random bytes (bits 7..6 random too) written with `FRAME_W` before the run; frame 0 judged; a second random buffer written with `FRAME_W` from addressable line 200 of frame 1 (live); frame 1 judged line by line (old rows before the write, new after it); frame 2 judged against the new buffer | PASS: frames 0 and 2 right (all 480 lines, edge 8 at 1557 clocks seen where the last cell is not black); frame 1: lines 0 to 199 the old buffer, 211 to 479 the new one, the 11 lines drawn during the 15,609-clock write not judged; sync as above; late flags clear; FRAMES 3 | 51.0 ms / 195 s |
| `test_vga_hart1_joins_late` | CTRL 1 (hart 0 alone) for a frame, then CTRL 3 at line 300 of frame 1 with MODE `0xA5` (any value but 0: the frame buffer) | PASS: frame 0 valid sync and colour 0 everywhere; frame 1 (hart 1 started 300.7 lines into it) stays black; frame 2 the frame buffer, all 480 lines right; late flags clear | 51.0 ms / 257 s |

`test/test.py` (RTL regression) on the same tree, 2026-11-11: TESTS=19 PASS=19 FAIL=0, 11.5 ms simulated, 63 s.

## Controls

Each control is a text change of the firmware made by the test when `VGA_MUTANT` names it (the `MUTANTS` table in `test/test_vga.py`; `firmware/` is not touched), run on the RTL with the test that should catch it, 2026-11-11. All seven fail:

| Control | Change | Test | Caught by |
|---|---|---|---|
| `v1_hsync_one_tick_short` | HSYNC 94 ticks instead of 95 | `test_vga_bars` | HSYNC low 188 clocks = 94.71 px, more than 1 px from 96 px, in every line |
| `v2_vsync_positive` | VSYNC polarity inverted (high for 2 lines) | `test_vga_bars` | VSYNC low for 523 lines instead of 2; the picture lands on the wrong lines |
| `v3_one_line_missing` | 9 instead of 10 lines after the picture | `test_vga_bars` | 524 lines per frame, DMT 525 |
| `v4_cyan_bar_wrong` | the cyan bar `0x0F` drawn as `0x0E` | `test_vga_bars` | 80 wrong pixels per line, edge 2 with colour `0x0E` |
| `v5_bar2_one_tick_wide` | bar 2 one tick wider | `test_vga_bars` | edge 3 at 765 clocks, +1.39 px from 384 px (and the later edges +0.99, +0.58 px) |
| `v6_row_step_7` | frame buffer rows 7 bytes apart instead of 8 | `test_vga_framebuffer` | row 1 (addressable line 30) on: 640 of 640 pixels wrong in its first line |
| `v7_picture_one_line_early` | hart 1 skips 31 back porch lines instead of 32 | `test_vga_bars` | colour in line 34 (blanking), and addressable line 479 black |

Each failed in the first frame (17.3 to 17.6 ms simulated, 61 to 68 s of simulation each, not counting the wait for a simulation slot). `v4` cannot fail in the frame buffer mode and `v6` not in the bar mode (each changes only the other mode's data); `test_vga_hart1_joins_late` has no control of its own.

## Limits

- One timing only, DMT 640x480 at 60 Hz. The line is 794 ticks because the chip's 40 ns tick cannot make the 31.778 us line; 31.760 us (+553 ppm in frequency) is the nearest. The deviation is far inside the DMT pixel clock tolerance of +-0.5 %, but it is a monitor that must lock to it; the test's monitor model is not a real monitor.
- Picture: 6-bit colour (64 colours) and at most 8 x 16 cells of 80 px x 30 lines. A hart changes the colour at most once per 40 ns tick (about one pixel), and the data memory and frame buffer hold 128 + 128 bytes, so pixel-level pictures are out of reach. `ldx`/`stx` reach the whole 1 KB shared SRAM (docs/architecture.md; used by `nrf24.pe` and `spw_pb.pe`), so a longer buffer is allowed by the RTL but not used or tested by this firmware; the host has no command to fill SRAM pages 1 and 3 beforehand.
- No double buffer: a frame drawn while the host writes the frame buffer mixes old and new cells.
- The frame buffer is the capture memory and the Ethernet buffer: an armed capture, a received or a sent frame change or hide the picture's cells.
- Stopping hart 0 (CTRL) leaves the sync pins where they are. Hart 1 without hart 0 waits for VSYNC and draws nothing.
- Not implemented: other DMT modes, DDC/EDID (the monitor's I2C bus), power management by sync blanking (DPMS).
- Not tested: a real monitor, the resistor DACs, gate-level simulation, and the board.
