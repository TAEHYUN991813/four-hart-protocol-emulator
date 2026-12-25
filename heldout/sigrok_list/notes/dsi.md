<!-- sigrok list row 42 dsi: notes on the source of the lighting DSI controller transmit firmware (decoder source only), what the decoder does not look at, and the result (batch B, 2026-12-26) -->
# dsi (lighting Digital Serial Interface controller)

## Role of the chip and source
- The chip is the **controller** (the side that sends the brightness value). P0 is the DSI wire.
- Source: **only the decoder source** was looked at. DSI is a specification of Tridonic, and no public document was found. The frame has the form that the sigrok dsi decoder (`decoders/dsi/pd.py`) reads: a bit of 1666.7 us (600 bit/s) in two halves, rest = low, start bit (low then high), 8 bits most significant first, 1 = high then low, 0 = low then high, low at the end (stop = low for one bit).
- That the rest is low with the default polarity of the decoder (active-high) was checked by following the source: if the rest is high, then when the wire returns to high after a frame the decoder takes it as a new start bit, piles up bits without end and drops the next frame. Whether this is the same as the voltage polarity of a real DSI wire could not be checked without the specification.
- The test model (`heldout/sigrok_list/test/test_dsi.py`) was written in the form above and judges the firmware on its own grid: every edge on the 1/1200 s half-bit grid (within 2 clocks), a transition in the middle of every bit, low for two bit times before and after, and the values match.

## What the decoder does not look at
- It hardly looks at the time between edges (if there is no edge, it counts 1.5 half bits later as the next half bit). If the number of bits is not 9, it outputs nothing and clears its state. At the start of the simulation, when the wire goes from the released high to low, the decoder sees a false start, so the firmware puts low for two bit times before each frame (the false start ends as 1 bit and is dropped).

## Timing
- With the fractional tick generator, half bit = 41666 + 2/3 clocks (1/1200 s, average error 0). The decoder uses 1666.7 us (0.002 % difference), which does not matter.

## Planted bug
- `fw/dsi_bug.pe`: sends the data LSB first. 0xA7 differs from the second bit on, so it is caught by the comparison the test makes every 2 ms.

## Size and speed
- Words (peasm): 41 words.
- Speed: the bit time written in the decoder (1666.7 us) as it is. It was not compared with the original DSI specification, so it is not written as "spec".
- The simulation is slow, so only one frame (0xA7, about 22 ms of chip time) is sent.

## Result (2026-12-26 01:38)
- `run_row.sh dsi`: PASS (`TESTS=1 PASS=1 FAIL=0`, chip time 24.3 ms, wall clock 2875 s). Bits [0, 1,0,1,0,0,1,1,1].
- `judge_row.py dsi`: `ROW_JUDGE dsi AGREES (decoded 3 of 3 expected, match True, flipped record differs True, via vcd)`. expect = `Startbit: 0`, `Data: A7`, `Level: 65%`.
- `FW=dsi_bug.pe run_row.sh dsi`: FAIL (at the second data bit, `([0, 1, 1], [0, 1, 0])`).
- First failure and why: in the VCD test before writing the firmware, if the end of the VCD after the last frame was short, the decoder did not see the stop condition (three half bits) and did not output the last frame. The test waits for low for two bit times after the frame and puts `pad_clocks` (8 half bits) in expect.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
