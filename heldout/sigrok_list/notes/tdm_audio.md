<!-- sigrok row tdm_audio: source, judgement and limits of the row where the chip is a TDM audio transmitter (the TDM format of the 24-bit I2S mode of PCM3168A) -->
# tdm_audio (batch D, number 48)

- Role of the chip: TDM serial audio transmitter (a controller that sends data to the codec DAC input side). Hart 0 drives BCK, the frame sync (LRCK) and DIN. P0 BCK (rest low), P1 LRCK, P2 DIN.
- Firmware: `fw/tdm_audio.pe`, 41 words (peasm). Planted bug: `fw/tdm_audio_bug.pe` (data bytes LSB first, 41 words).
- Test: `heldout/sigrok_list/test/test_tdm_audio.py`. 2 frames x 8 slots x 32 BCK, a 24-bit word per slot (a mix of 0x000000, 0xFFFFFF, 0x800001 and so on). The host writes the data into data memory 0xA0..0xCF before the start.

## Source
- TI PCM3168A data sheet SBAS452A (the web document on ti.com was read). Figure 52 "24-Bit TDM Format": frame 1/fS = 256 BCK (single rate), 8 slots x 32 BCK, MSB first in the first 24 bits of a slot, in I2S mode the MSB of Ch 1 is one BCK after the LRCK rise. Table 8.10 (slave mode): BCKDA period 40 ns or more, high/low 15 ns or more, LRCK high width in TDM tBCY or more and 1/fS - tBCY or less, set-up/hold of LRCK·DIN to the rising BCK 10 ns each.
- The test model was written from this figure and table (sample on the rising BCK, the BCK after the BCK where LRCK is first seen high is the MSB of Ch 1, the upper 24 bits of a 32 BCK slot). The codec does not look at the last 8 bits of a slot, but this transmitter sends 0 and the test requires it. Whether the BCK period is constant is a check that the test added itself.

## Judgement
| Check | Result |
|---|---|
| `run_row.sh tdm_audio` | PASS (46 s, 1.0 ms simulated) |
| `judge_row.py tdm_audio` | AGREES (decoded 16 of 16, the flipped record differs) |
| `FW=tdm_audio_bug.pe run_row.sh tdm_audio` | FAIL (first word read by the model 0x482c6a, expected 0x123456) |
| late flag | 0 |

- expect: decoder options `bps=32`, `edge=rising`. In the decoder's text form `Channel n: %08x`, word << 8 (all 32 bits of the slot). The decoder's `channels` option is not read in `start()`, so it is always 8, and the 8th slot is placed on annotation row 0 but its text is "Channel 8" (the judgement looks only at the text).
- Flip: DIN 100 ns before and after the rising BCK that samples the MSB of frame 1 slot 1.
- Speed: slower. BCK 1.5625 MHz (half period 8 ticks = 320 ns), frame 6.1 kHz. The specification example is 48 kHz x 256 = 12.288 MHz. From the number of instructions inside one bit (5 at the end of a slot), it could be reduced to a half period of 6 ticks (about 2.1 MHz), but 12.288 MHz is not possible because one bit of a hart is at least 2 ticks (80 ns) (it may be faster if done like the I2S firmware of the Protocol Block, but this was not tried).

## What the decoder does not look at
- All timing conditions (set-up/hold, BCK width, LRCK width), the number of slots (always counted as 8), the values of the padding bits at the end of a slot. It looks at the LRCK rise only on the sampling edge, so it does not notice an LRCK width shorter than one BCK. The test checks that LRCK high is 640 ns (one BCK) or more.

## First failures and why
1. The first version (4 slots x 16 bits, made in the decoder's form without a data sheet) failed with late flag 1: two more `ldi` went in before the first slot, making 8 instructions between twait (`tools/petime.py` pointed at line 29 as LATE). Fixed by moving the `ldi` before `tset`.
2. After reading the data sheet (PCM3168A), it was changed to that TDM format (8 x 32 BCK, 24 bits). At that time LRCK was kept high for only 15 ticks between frames, which broke tLRW >= tBCY, so the LRCK rise was aligned to the third instruction after twait and fixed to 640 ns (after a check was put into the test to catch it).
3. The 48 bytes were put in data memory 0x00..0x2F and the later part of the second frame came out as 0: the data memory of load/store is only 0x00..0x1F and 0xA0..0xFF (docs/architecture.md, Load/store address space), and DATA_W to 0x20..0x9F is dropped. Moved to start at 0xA0.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
