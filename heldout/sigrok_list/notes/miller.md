<!-- sigrok list row 41 miller: notes on the source of the ISO/IEC 14443 A reader modified Miller transmit firmware, what the decoder does not look at, and the result (batch B, 2026-12-26) -->
# miller (ISO/IEC 14443 A reader, modified Miller 106 kbit/s)

## Role of the chip and source
- The chip is the **reader (PCD)**. P0 is the envelope of the 13.56 MHz field (high = field on, low = 100 % ASK pause).
- Source: ISO/IEC 14443-2 (Type A, PCD→PICC 106 kbit/s: bit 128/fc, X = pause in the middle of the bit, Y = no pause, Z = pause at the start of the bit; 1 = X, 0 = Y except that it is Z after a 0 and for the first bit; start of communication = Z, end = logic 0 + Y; pause t1 28/fc~40.5/fc) and ISO/IEC 14443-3 (short frame of 7 bits LSB first without parity, standard frame bytes LSB first + odd parity, CRC_A). **The standard documents were not opened this time, and it was written with remembered values** (no public PDF was found). REQA = 0x26, ANTICOLLISION = 93 20, SELECT = 93 70 + UID + BCC + CRC_A are also remembered values.
- The test model (`heldout/sigrok_list/test/test_miller.py`) was written from the rules above: whether the pause length is inside the t1 range, whether every pause is on the half-bit (64/fc) grid counted from the start-of-communication Z (within 2 clocks), whether the order of X·Y·Z follows the rules (it fails if Z comes after a 1), whether the end is logic 0 + Y, and whether the bits and odd parity are the same as the frame sent.

## What the decoder does not look at
- The decoder (sigrok miller, default baudrate 106000, falling edge) only rounds the spacing between falling edges to half units, so it does not look at the pause length, the grid accuracy (accepts up to ±25 %), parity or CRC. Taking the Y after a 0 as the end is the same as the standard. Error handling: with a spacing that does not fit it outputs ERROR and drops that frame.
- expect is the decoder's `bitstring` annotation (start-of-communication 0 + frame bits + final 0, a space every four bits). The form of the text (place of the spaces) follows the format in the decoder source.

## Timing
- With the fractional tick generator, half bit = 235 + 335/339 clocks (64/fc, average error 0). The decoder default 106000 bit/s (9.434 us) and the standard 128/fc (9.4395 us) differ by 0.06 %, which is inside the decoder's rounding. A pause is 59 ticks = 118 clocks = 2.36 us = 32/fc.

## Planted bug
- `fw/miller_bug.pe`: makes the parity of the standard frame even. It is caught by the bit comparison of the test (the model's odd parity).

## Size and speed
- Words (peasm): 78 words.
- Speed: spec (128/fc exactly with the fractional tick).

## Result (2026-12-26 01:15)
- `run_row.sh miller`: PASS (`TESTS=1 PASS=1 FAIL=0`, chip time 2.29 ms, wall clock 1027 s). Frames of 7·18·81 bits.
- Judgement: `ROW_JUDGE miller AGREES (decoded 3 of 3 expected, match True, flipped record differs True)`. But **with judge_row.py as it is it was DIFFERS (decoded 0)**, because of the VCD timescale bug of the judge (`10.0 ns`, notes/batch_B.md). AGREES was obtained with a judgement swapped in place to write the timescale as `10 ns` (judging logic and expected values unchanged).
- `FW=miller_bug.pe run_row.sh miller`: FAIL (`TESTS=1 PASS=0 FAIL=1`, the bit comparison catches the even parity).
- Result of running again with the judge_row.py fixed at 01:36: `ROW_JUDGE miller AGREES (decoded 3 of 3 expected, match True, flipped record differs True, via vcd)`.
- First failure and why: there was no failure on the firmware or test side. Only the one judge bug above.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
