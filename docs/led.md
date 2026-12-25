# Addressable LEDs: APA102 and SK6812 RGBW

| File | Role | Words |
|---|---|---|
| `firmware/apa102.pe` | Drives a chain of APA102 LEDs on a clock and a data line: the host sends brightness, blue, green and red per LED; the chip sends the start frame (32 zero bits), one LED frame per LED (flag 111, 5-bit brightness, blue, green, red) and the end frame (32 one bits), MSB first, data set while the clock is low. | 94 of 512 (one hart) |
| `firmware/ws2812.pe` (unchanged) | Drives SK6812 RGBW LEDs as it is: the host sends 4 bytes per LED instead of 3. The default 320 ns slot meets every SK6812RGBW window. | 36 of 512 |

No RTL change. Checked in simulation only.

## Sources

| Document | Original or secondary | Used for |
|---|---|---|
| APA ELECTRONIC, APA102C data sheet (2018-10-11) | original (a copy hosted by LCD-module.de) | "Communication protocol and timing": start frame of 32 bits 0 entered at the rising edge of CIN, DIN set up before CIN; LED frame: flag 111, brightness D4..D0, then blue, green, red, high bit first; recommended working parameters: data clock 0 to 5 MHz, clock high and low width above 30 ns, data setup above 10 ns |
| APA102 end frame: 32 bits of 1 | secondary, two public descriptions that agree (the Bus Pirate APA102/SK9822 page; Tim's "Understanding the APA102 superled" analysis, which also shows that a chain needs n/2 more clock edges after the last LED frame) | the end frame; 32 ones cover the n/2 extra edges of up to 64 LEDs |
| OPSCO SK6812RGBW specification, Rev. 01 | original (Adafruit product file) | T0H 0.3 us, T1H 0.6 us, T0L 0.9 us, T1L 0.6 us, each +-0.15 us; Trst 80 us or more; section 13: 32 bits per LED sent R7 first, in the order R, G, B, W |

The SK6812RGBW specification lists the bytes as R, G, B, W; libraries for these parts commonly send G, R, B, W. `ws2812.pe` sends the bytes in the order the host gives them, so the host decides; the test follows the specification.

## APA102 (`apa102.pe`)

| Pin | Use |
|---|---|
| P0 | CKI, clock to the first LED (low between frames) |
| P1 | SDI, data (low between frames) |

Host to chip (FIFO): n (1 to 32; 0 and values above 32 are ignored), then 4 bytes per LED, first LED first: brightness (the low 5 bits are used), blue, green, red. The chip answers n when the frame has been sent. The bytes are stored first (start frame at data memory 0x1C-0x1F, LED frames from the frame buffer 0x20, end frame right after them, for n = 32 in data memory 0xA0-0xA3), so the clock does not depend on the host.

Data memory 0x00 HALF: ticks per clock half period (DATA_W before the run; 0 = 5 = 2.5 MHz). Each bit is a falling edge with the bit on SDI and a rising edge HALF ticks later; the 8 bits of a byte are written out, and the next byte is fetched in the low half of bit 0, so no half holds more than 4 instructions: HALF = 5 is the shortest that keeps the late flag 0.

| Data sheet | Firmware (HALF = 5) |
|---|---|
| clock 0 to 5 MHz (recommended) | 2.50 MHz, constant |
| clock high, low > 30 ns | 200 ns, 200 ns |
| data setup > 10 ns | 160 ns (SDI changes one tick after the falling edge) |
| start frame, LED frames (111, brightness, B, G, R), end frame | 32 + 32 n + 32 bits |

## SK6812 RGBW with `ws2812.pe`

| Data sheet (+-150 ns) | `ws2812.pe`, slot 8 ticks (default) |
|---|---|
| T0H 300 ns | 320 ns |
| T1H 600 ns | 640 ns |
| T0L 900 ns | 960 ns |
| T1L 600 ns | 640 ns |
| Trst >= 80 us | 287.7 us between frames (300 us latch, the host's next frame) |

## Tests

`test/test_led.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_led

The models are written from the data sheets: the APA102 chain takes the bits at the CKI rising edges, wants the 32-bit start frame and gives LED k the k-th LED frame; the SK6812 decoder classifies each high time with the T0H/T1H windows, checks every low against T0L/T1L, ends a frame at a low of 80 us or more, and gives LED k bits 32k to 32k+31 as R, G, B, W.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `78a6277`):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_apa102_frames` | 3 LEDs, then 32 (end frame in the data memory); every LED frame against the chain model (brightness E5h kept as 05h); the end frame and the bit count; clock widths, period, setup and hold; n = 0 and 33 ignored; late flag 0 | PASS | high 10, low 10 clocks (200 ns each), setup 8 clocks (160 ns), hold 12 clocks, period 20 clocks constant: 2.50 MHz | 19 s |
| `test_apa102_half_sweep` | HALF 12, 8, 6, 5, 4 | PASS | 1.04 to 2.5 MHz decoded right with a constant period and late 0; HALF 4 (3.12 MHz) still decodes but runs late (period 16 to 18 clocks), as expected | 19 s |
| `test_sk6812_rgbw` | ws2812.pe, three RGBW LEDs, two frames: every high and low inside the windows, 96 bits, each LED's R, G, B, W | PASS | highs 320 and 640 ns, lows 640 and 960 ns, reset low 287.7 us | 8 s |
| `test_sk6812_slot_sweep` | slot 6 to 10 ticks against the SK6812RGBW windows | PASS | 7 (280 ns) and 8 (320 ns) meet every window; 6, 9, 10 do not | 22 s |

## Controls

Each control is a copy of `apa102.pe` with one planted bug, run with `APA_FW=<path>`. Both fail.

| Planted bug | Test | First failure |
|---|---|---|
| LED frame flag 110 instead of 111 | `test_apa102_frames` | every LED decodes with flag 6, model 7 |
| End frame of zeros | `test_apa102_frames` | "end frame [0, 0, ...]" |

## Limits

- APA102: 32 LEDs per frame (the frame buffer; `ldx`/`stx` reach the whole 1 KB shared SRAM (docs/architecture.md; used by `nrf24.pe` and `spw_pb.pe`), so a longer buffer is allowed by the RTL but not used or tested by this firmware; the host has no command to fill SRAM pages 1 and 3 beforehand), one global clock rate per run, no LED-side (receiving) emulation.
- SK6812 RGBW: 32 LEDs (128 bytes) per frame, as `ws2812.pe`; no LED-side emulation.
