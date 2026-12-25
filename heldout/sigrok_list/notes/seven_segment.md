<!-- sigrok row seven_segment: source, judgement and limits of the row where the chip drives one common-cathode 7-segment display directly -->
# seven_segment (batch A, number 34)

- Role of the chip: display driver. Hart 0 turns a host byte (hexadecimal digit, bit 4 blank, bit 7 decimal point) into the values of segments a~g and dp with a font table and puts them on P0~P7 with one `wrp` (the eight pins change in the same clock). Each character is held for at least HOLD (test 1000 ticks = 40 us).
- Firmware: `fw/seven_segment.pe`, 77 words (peasm). Planted bug: `fw/seven_segment_bug.pe` (segment f is also on in the font of 7, 0x27).
- Test: `heldout/sigrok_list/test/test_seven_segment.py`.

## Source
- Segment names and layout (a top, b upper right, c lower right, d bottom, e lower left, f upper left, g middle) and common cathode (anode high = on): the usual layout of 7-segment LED data sheets.
- Font: 0-9 and E are the Code B font of Table 5 of the Maxim MAX7219 data sheet (19-4452 Rev 6), A b C d F are the commonly used hexadecimal font (b, d in lower case). The shapes of the hexadecimal characters could not be compared with a standard document here. They are the same shapes as the decoder table.
- The original PDF was not opened again this time, and the MAX7219 Code B table is the same edition that the repository's `docs/display.md` already cites.

## Judgement
| Check | Result |
|---|---|
| `run_row.sh seven_segment` | PASS (70 s) |
| `judge_row.py seven_segment` | AGREES (decoded 21 of 21, the flipped record differs) |
| `FW=seven_segment_bug.pe run_row.sh seven_segment` | FAIL (`pattern 27 is not a character of the font`) |
| late flag | 0 (`@no_late_at_end` and `late()` inside the test) |

- What the test model looks at: whether every change of the eight pins gathers in one clock (neighbouring changes are more than 2 clocks apart), whether each character lasts at least HOLD, whether the string of characters read from the pin patterns with the font is the same as the string of host bytes (a repeated character is one stretch).
- expect: 21 items from the blank ' ' after the start up to just before the last character (the decoder does not output the last stretch, which has no end). `t_from_ns` removes the pull-up stretch before loading (all pins 1 = '8.').
- Flip: segment b (p1) flipped for 1 us in the middle of the '3.' stretch (a pattern not in the font comes in, and '3.' splits into two).
- Speed: spec (a static display has no speed specification).

## What the decoder does not look at
- Whether the segments change at the same moment (if they change separately, intermediate patterns are printed as characters or disappear) and how long each character is shown. It passes over a pattern that is not in the font without any output (no error mark). There is no digit select line, so a multiplexed display of several digits cannot be judged.

## First failures and why
- None (all three checks came out as expected on the first run).

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
