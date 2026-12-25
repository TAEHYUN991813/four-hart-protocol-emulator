<!-- Summary of the row results of batch D (tdm_audio, aud, maple_bus, flexray, lpc, ac97) and the problems found in the shared tools and decoders -->
# Batch D: results and problems found

## Results by row (checked by the subagent itself; the final judgement is sub3's judge_all.py)
| Row | Role of the chip | Words | Speed | run_row | judge_row | Planted bug | late | Source |
|---|---|---|---|---|---|---|---|---|
| tdm_audio | TDM transmitter (codec DIN side) | 41 | slower (BCK 1.5625 MHz, specification 12.288 MHz) | PASS | AGREES | FAIL (caught) | 0 | TI PCM3168A SBAS452A Fig. 52, 8.10 |
| aud | AUD branch trace output | 90 | slower (AUDCK 893 kHz, specification φ/2) | PASS | AGREES | FAIL (caught) | 0 | Renesas SH7055S hardware manual 19.3, table 26.17 |
| maple_bus | Maple host transmitter | 64 | slower (1.19 Mbit/s, specification 2 Mbit/s) | PASS | AGREES | FAIL (caught) | 0 | the maplewire.html, maplebus.html pages (no official specification) |
| flexray | node transmitter (TxD) | 79 | slower (2.5 Mbit/s, specification 10 Mbit/s) | PASS | AGREES | FAIL (caught) | 0 | FlexRay Protocol Spec 2.1 Rev A 3.2.1.1, 4.2.8, 4.5 |
| lpc | host (the peripheral is the test) | 113 | slower (LCLK 781 kHz, specification 33 MHz) | PASS | **DIFFERS (decoder defect)** | FAIL (caught) | 0 | Intel LPC 1.1 (251289-001) 4.2.1 |
| ac97 | controller SDATA_OUT (the test gives BIT_CLK as a codec would) | 60 | slower (BIT_CLK 1 MHz, specification 12.288 MHz) | PASS | AGREES | FAIL (caught) | 0 | National LM4550 data sheet (AC'97 2.1 codec) |

- Compared with the predictions (plan section 5): lpc was predicted as "works", but the decoder reads a specification waveform wrongly and the judgement differs. ac97 was predicted as "will not work", but it works with a slow BIT_CLK (not at the specified speed). maple_bus and flexray were "maybe", and both work slower.

## Problems found in the decoders
1. **lpc (0.5.3) reads the START of the specification one clock late.** It uses the clock with LFRAME# low only for IDLE → GET START, and reads the first clock with LFRAME# raised (CYCTYPE+DIR in the specification) as START. Specification 4.2.1.1 says "The START field is valid on the last clock that LFRAME# is asserted". As a result CYCTYPE is read as START ('Reserved'), the first address nibble as CYCTYPE, and it stops in `handle_get_addr` with `ValueError: negative shift count`. A hand-made waveform in the form of the specification does the same. Also, it does not update `oldlclk` at a rising LCLK, so it treats pin changes while LCLK is high as one more rising, and it has only the field order of a read cycle. Details in notes/lpc.md.
2. **The `channels` option of tdm_audio is not read** (`start()` reads only `bps` and `edge`). It always counts 8 channels, and the 8th slot is placed on annotation row 0. The text is right, so the judgement is not affected.
3. maple_bus does not look at the byte order inside a word and only puts names on the first four bytes. It gave AGREES even when the data word was sent in the wrong byte order (first version), and the test was fixed to catch it by the rule of the original text.

## Shared tools
- Nothing blocked in `run_row.sh` or `judge_row.py`. After the version fixed at 01:25 (integer timescale), flexray (a decoder that cuts bits by the sample rate) also matched at once.
- Note: the data memory of load/store is only 0x00..0x1F and 0xA0..0xFF (docs/architecture.md), so bytes that the host writes to 0x20..0x9F with `load(..., data=)` are dropped. The first version of tdm_audio ran into this (a trap common to the batch).
- The ac97 test has an environment variable `AC97_HALF_NS` for checking the speed (default 500 ns). judge_all runs with the default, so the result does not change.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
