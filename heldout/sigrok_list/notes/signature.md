<!-- sigrok row signature: source, judgement and limits of the row that builds a signature analyser inside the chip (hart 0 stimulus, hart 1 analysis) -->
# signature (batch A, number 36)

- Role of the chip: measuring instrument. Hart 0 drives START (P0), STOP (P1), CLOCK (P2, sampled on the fall) and DATA (P3), and hart 1 reads the same pins with `rdp`, runs the gate and the 16-stage register, and when the gate closes sends the 16-bit signature (bit 15 = stage 1, bit 0 = stage 16) to the host. The chip drives the pins, so condition 1 (device or host role on the wire) is met.
- Firmware: `fw/signature.pe`, 76 words (peasm, hart 1 from word number 35). Planted bug: `fw/signature_bug.pe` (stage 12 is missing from the feedback of the analysing hart, 0x81). This bug does not change the pin waveforms, so sigrok cannot see it and only the test catches it.
- Test: `heldout/sigrok_list/test/test_signature.py`. 6 frames (0x00×3, 0xFF×2, 0x5A, "HP5004A", 20 random bytes, 0x80).

## Source
- Hewlett-Packard signature analysis: HP Journal 1977-05 "Signature Analysis: A New Digital Field Service Method" and the HP 5004A. 16-stage register, stage 1 = DATA xor stages 7, 9, 12, 16 (x^16 + x^12 + x^9 + x^7 + 1), START/STOP sampled on the chosen CLOCK edge to open/close the gate, characters 0123456789ACFHPU. The originals could not be opened this time, and this description relies on memory.
- How the 16 signature bits are grouped into four characters (which stage is the first character) could not be checked with a document at hand. The test set it as "stages 16..13 are the first character, stage 16 is the most significant", and this is the same as the decoder. What the chip outputs is not characters but 16 bits, and the main judgement of the test is the 16-bit comparison.

## Judgement
| Check | Result |
|---|---|
| `run_row.sh signature` | PASS (709 s; CPU shared with other subagents) |
| `judge_row.py signature` | AGREES (decoded 6 of 6, the flipped record differs) |
| `FW=signature_bug.pe run_row.sh signature` | FAIL (`chip 0000 3E7F 5A00 D4B2 086E 8100 model 0000 CE7F 5A00 CEFC 49F8 8100`: only the frames that the tap affects differ) |
| late flag | 0 (both harts) |

- Test model: it computes the signature twice. (1) From the bit string given by the host, (2) from the recorded pins, reading START/STOP/DATA at every CLOCK fall, with HP's gate rule. The two must be the same, and the 16 bits sent by the chip must be the same as them. It also looks that START/STOP/DATA do not change within 2 clocks before and after the CLOCK fall.
- Resulting signatures: 0000 UP73 005A 3U73 1U92 0081 (chip = model = sigrok).
- expect: 6 `signature=sig` annotations. Flip: DATA of the third bit of the first frame (all 0, signature 0000).
- Speed: spec (signature analysis does not set a clock speed). CLOCK period 40 ticks (1.6 us, 625 kHz); if the host byte is late only CLOCK low gets longer. The analysing hart needs about 26 ticks per bit, so it cannot go faster than this (much slower than the 10 MHz upper limit of the HP 5004A).

## What the decoder does not look at
- The timing of the signals (set-up/hold), an error mark for START rising again while the gate is open. The decoder only counts the sampled values. An error on the chip side (feedback tap) does not change the pins, so it has nothing to do with the sigrok judgement, and the test catches it by comparing the chip signature with the model.

## First failures and why
- First run FAIL: the test stopped with "STOP moves at the CLOCK edge 19014". `low STOP` and `low CLK` at the start of the firmware were 1 tick (2 clocks) apart, so the first CLOCK fall before the frames (driven down from the pull-up 1) was stuck to the STOP change. The start order was fixed to lower START, STOP, DATA, then two nop, then CLOCK (the same fix in the bug copy).

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
