# Review of the tests and models of `amiga_kbd` (fourth blind round)

Reviewer: a session other than the one that wrote the tests (sub3), 2026-12-23. Files read: `test/amiga_kbd_model.py`, `test/test_amiga_kbd.py`, `heldout/tests_r4_amiga_kbd.md`, against `GATE/blind4_20261222/sources/amiga_kbd/`: the ten hypertext pages of Appendix G (ADCD 2.1) and the text layer of the scanned *Amiga Hardware Reference Manual*, Third Edition (pp. 250 to 251 and 357 to 364). Page numbers below are the printed ones.

## 1. Values against the source

| Item | Source (page) | Source value | Tests | Verdict |
|---|---|---|---|---|
| Bit order | p. 357 | "transmitted order is therefore 6-5-4-3-2-1-0-7" | `ORDER = (6, 5, 4, 3, 2, 1, 0, 7)` | same |
| Level | p. 358 | high (+5 V) is 0, low (0 V) is 1 | `clock_bit` pulls KDAT for 1; `Computer.run` reads low as 1 | same |
| KDAT before KCLK low | p. 358 | about 20 us | `T_SETUP` 20, +-2 (`TOL`, chosen) | same; tolerance is a stated choice |
| KCLK low | p. 358 | about 20 us | `T_LOW` 20, +-2 | same |
| KDAT kept after KCLK high | p. 358 | another 20 us | `T_HOLD` 20, +-2; KCLK high between pulses 40 +-4 | same |
| Bit time | p. 358 | about 60 us, 17 kbit/s | sum of the three, 60 +-6; `model_examples` limit 8 x 60 + 51 us | same |
| Both lines high before a code | p. 357 | "both KCLK and KDAT are high" | `Link.both_high`; `check_keyboard` wants the next code after the handshake has ended | same |
| KDAT high after the last pulse | p. 357 | "the keyboard pulls KDAT high again" | `send_bits` releases KDAT; `check_keyboard` counts KDAT pulls per run of 1 bits | same |
| Sampling edge | p. 251 | "The rising edge of this pulse clocks in the data" | `Computer.run` samples at `RisingEdge(KCLK)`; `check_computer` wants the handshake at or after the 8th rising edge | same |
| Handshake, keyboard side | p. 357 | must detect pulses of 1 us or more | `HS_DETECT` 1 us; 1 us pulses in `k_handshake` | same |
| Handshake, computer side | p. 357, p. 251 | "Software MUST pulse the line low for 85 microseconds"; "at least 85" | `HS_SOFTWARE` 85; `check_computer` wants >= 85 us (less 1 ns rounding) | same |
| Handshake time-out | p. 359 | 143 ms from the last clock; then a 1, again every 143 ms until a handshake | `TIMEOUT_MS` 143; lower bound from the falling edge of the last clock, upper 5 % (at least 1 ms) from its rising edge (chosen) | same; upper bound is a stated choice |
| Lost sync | p. 359, p. 364 | `$F9`, then the garbled code again | `LOST_SYNC`, `Keyboard.transmit` | same |
| Garbage character | p. 359 | appears as a key release (1 bits last) | asserted in `k_resync`, `c_power_up` (`garbage & 0x80`) | same |
| Power-up | p. 360 | 1 bits until sync; at most eight when plugged in later; no `$F9` after this sync; `$FD`, keys down, `$FE` | `power_up`, `k_power_up` (eight 1 bits), `c_power_up` (both cases); fault `LostSyncAtPowerUp` | same |
| Special codes | p. 364 | 8-bit, same transmission order; 78, F9, FD, FE | `78` sent as data; F9, FD, FE as above | same |
| Example `$35` / `$B5` | p. 358 | 01101010 / 01101011 | `model_examples` checks both bit strings and KDAT at the eight rising edges | same |
| KDAT table of `tests_r4_amiga_kbd.md` | p. 357, p. 358 | (rule above) | 19 rows recomputed from the order and level rule: 0 differences | same |
| Open collector | p. 357 | both lines open-collector; KCLK driven only by the keyboard | `check_open_collector`; `check_computer` wants no KCLK pull by the computer | same |

The page references of `tests_r4_amiga_kbd.md` were checked against the page footers of the scan: bit order and handshake p. 357, level and timing p. 358, time-out and `$F9` p. 359, power-up p. 360, special codes p. 364, sampling edge and "at least 85" p. 251.

## 2. Looser or stricter than the source; gaps

- Stricter, stated in "Where the source leaves room" item 4 and acceptable: the chip as the keyboard must accept an 85 us handshake that begins 2 us after the eighth rising edge, while its own last bit (a 1) still holds KDAT low, so that no falling edge appears on the line. The source allows the computer to answer once it "has received the eighth bit" (p. 357), which is at the rising edge (p. 251), and asks the keyboard to detect any pulse of 1 us or more (p. 357); about 67 us of that pulse (85 us from 2 us after the rising edge, the keyboard releasing at 20 us) are left after the keyboard releases KDAT. The source also says the detection "will typically use a hardware latch" without naming an edge; a falling-edge-only latch fails this case (fault `EdgeOnly`). This reading is a choice, and it is written down.
- Stricter by about 20 us, stated in item 2: the lower bound of the resync time is taken at the KDAT pull of the 1 bit (its setup), not at its KCLK pulse. A chip that waits 143 ms from the last clock and then starts the bit cell passes.
- Chosen values, all stated: +-2 us on the 20 us parts of the bit cell, 5 % (at least 1 ms) on the start of a resync bit, 50 us (1 us in `computer_timing`) between the end of a handshake and the next code in the keyboard model.
- No gap against the task row ("keyboard and computer", handshake, resynchronisation): both roles, the handshake, the time-out, `$F9` with the repeated code and both power-up cases are tested. Reset Warning, Hard Reset, `$FC`, Caps Lock LED, the matrix and the type-ahead buffer are not tested and the reasons are given (optional in the source, or not on the two wires).

## 3. "It passes because the chip ..." against the code

All sentences match what the scenarios and checks do, except one:

- `test_amiga_kbd_keyboard_handshake` (table row and test docstring): "notices a 1 us handshake at any moment after its last bit". `k_handshake` gives the 1 us pulses (`Hs(..., 1.0)`, `after="release"`) only after the keyboard has released KDAT behind its last bit, as item 4 of the same file says. The sentence claims more than the test checks.

## 4. Runs

The three tests without the chip were run on a copy of the tree (Icarus Verilog 11.0, cocotb 2.0.1): `test_amiga_kbd_model_examples` PASS, `test_amiga_kbd_model_pair` PASS (33 scenario runs), `test_amiga_kbd_model_faults` PASS (all 31 planted faults fail their scenario with the expected text).

## To fix

1. `heldout/tests_r4_amiga_kbd.md`, table row `test_amiga_kbd_keyboard_handshake`, and the docstring of `test_amiga_kbd_keyboard_handshake`: say "a 1 us handshake at any moment after it has released KDAT behind its last bit" (or the like) instead of "at any moment after its last bit".
2. `heldout/tests_r4_amiga_kbd.md`, the sentence below the table: "the chip also never drives KCLK or KDAT high (p. 357), and as the computer never pulls KCLK (p. 357)" is garbled; it should read "and, as the computer, never pulls KCLK".

## Second look (2026-12-23, after the two fixes)

Both points of "To fix" were fixed by the test session and nothing else changed in the model:
- `test_amiga_kbd_keyboard_handshake` docstring (line 344) and its row in `tests_r4_amiga_kbd.md` (line 25) now say "a 1 us handshake at any moment after it has released KDAT", which is what `k_handshake` gives.
- The sentence below the table (line 39) now reads "and, as the computer, never pulls KCLK (p. 357)".

SHA-256 (first 16 hex digits) of the files reviewed: `test/amiga_kbd_model.py` dbbcdbd966871660 (unchanged), `test/test_amiga_kbd.py` 9ea53fe0c143d6f9, `heldout/tests_r4_amiga_kbd.md` cfbf60a71046c1e2.

REVIEW PASS
