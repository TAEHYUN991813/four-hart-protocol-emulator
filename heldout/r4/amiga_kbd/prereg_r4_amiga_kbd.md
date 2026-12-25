# Blind round 4, amiga_kbd: preregistration

Written before the first simulation and before any firmware file existed.

- Start: 2026-12-23T00:48:26Z. Time limit: 8 hours, 08:48:26Z.
- Frozen tests: commit `8710c916a517a1ca12d3666c7fe7ef4f5a7b9f98` (TEST_COMMIT), `test/test_amiga_kbd.py` and `test/amiga_kbd_model.py`.

## Read before writing this

- `frozen/test_amiga_kbd.py`, `frozen/amiga_kbd_model.py`, whole.
- `read/isa3.md`, `read/peasm_header.txt`, `read/Bench_of_test.py`, `read/tb.v`, `read/Makefile`, `read/ws2812_uart_of_test_su_chip.py`, whole. `read/README.md`, whole, long lines cut at 600 characters. `read/architecture.md` lines 1 to 332 except the CRC, capture, launcher and contention sections (259 to 303). Of `read/tickgen.md` and `read/architecture.md` a grep for `waitp.to`. `read/pblock.md` not read: the Protocol Block is not needed for a 17 kbit/s link.
- `source/`: all ten HTML pages (Appendix G) and of the PDF the printed pages 251, 252, 357 to 360, and 339 to 346 in extracts (the 8520 serial port).
- `run`.

## Plan

Two files, one hart each, no Protocol Block.

1. `firmware/amiga_kbd_computer.pe`, about 20 words. Wait for KCLK low, KCLK high, shift KDAT in, eight times; invert, rotate right by one, give the byte to the host, wait 25 us, pull KDAT low for 90 us, start again.
   - The pulse starts 25 us after the eighth rising edge because the keyboard holds the last bit about 20 us (p. 358): the whole pulse is then visible. 90 us keep 85 us visible for a hold of up to 30 us.
   - The byte goes to the host before the handshake (p. 251: the handshake is issued by the processor), so a host that does not read holds the keyboard off.
   - Clocks during the handshake pulse are not counted. The 8520 shifts in only in input mode (p. 345) and pulls KDAT itself in output mode.
2. `firmware/amiga_kbd_keyboard.pe`, about 65 words. One subroutine sends a code and returns when its handshake has come. Inside: 20 us with both lines high, bit cells of 3 x 20 us from `twait`, a time-out counted in periods of 1 ms from the last rising edge of KCLK, the 1 bits, a counter of the $F9 codes that are still owed (a $F9 can lose its own handshake). Power-up enters the subroutine at the resync loop with $FD as the code and no $F9 owed.
   - Behind a last bit that is 1 the chip itself holds KDAT low. After the release it looks for up to about 0.9 us for KDAT high; if the line stays low, a handshake has begun already. Behind a last bit that is 0 it looks from the rising edge of KCLK on.
3. All tests of the frozen module, the two 143 ms tests in the background.
4. Boundary tests, `extra/test_amiga_kbd_edge.py`.
5. Controls, below.

## Boundary tests planned

- K1: handshake pulses of 1.0 us at many positions: from the instant KDAT is released on, and, behind a last bit that is 0, from the rising edge of the last clock on (p. 357).
- K2: a pulse of 1 us just before the end of the time-out (p. 359).
- K3: a computer that is deaf for more than eight 1 bits at power-up (p. 360: "for however long is necessary").
- K4: a computer that is 1 to 7 bits short, and a lost $F9 (p. 359).
- C1: bit cells far from 20 us (the computer follows KCLK, p. 251).
- C2: at least 85 us of every handshake are visible after the keyboard has released KDAT, with a hold of 22 us (p. 357, p. 358).
- C3: the computer already has 1 to 7 bits when the keyboard sends (p. 359, p. 360): in step again after one resync at most.
- C4: a host that does not read for longer than the time-out.
- P1: both firmware files on one chip, core 0 the keyboard and core 1 the computer.

## Controls (planted bugs), named before the firmware exists

Each is a copy of a firmware file with one place changed; the frozen test named here must fail.

| Control | Change | Test that must fail |
|---|---|---|
| ctl_k_order | the code is not rotated before it is sent (7-6-...-0) | `test_amiga_kbd_keyboard_codes` |
| ctl_k_nof9 | the time-out does not count a $F9 as owed | `test_amiga_kbd_keyboard_resync` |
| ctl_k_early | no look at KDAT behind the release of a last bit 1: goes on only after KDAT was high | `test_amiga_kbd_keyboard_handshake` |
| ctl_k_f9pwr | power-up starts with one $F9 owed | `test_amiga_kbd_keyboard_power_up` |
| ctl_c_short | handshake of 84 us | `test_amiga_kbd_computer_codes` |
| ctl_c_seven | handshake after seven bits | `test_amiga_kbd_computer_codes` |
| ctl_c_level | KDAT taken as active high (no inversion) | `test_amiga_kbd_computer_codes` |

## What I expect

- Will work: all 11 chip tests and the 3 model tests. Bit timing, handshake detection down to 1 us (25 instructions) and the 143 ms are far inside what one hart can do.
- Most likely first failures: the meaning of `waitp.to` after its period has ended (whether the next period starts by itself, which the time-out loop needs), the polarity of `shout.od`, and the instruction count of the 20 us hold behind the last bit.
- Cannot work, by the wires and not by the firmware: a 1 us handshake that lies wholly inside the hold of a last bit that is 1. The keyboard pulls the line itself then.
- Not done, as in the frozen test: Reset Warning, Hard Reset, self-test, Caps Lock LED, key matrix, type-ahead buffer.
