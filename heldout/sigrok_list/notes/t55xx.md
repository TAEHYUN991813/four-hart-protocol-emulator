<!-- sigrok list row 39 t55xx: notes on the source of the T5577 reader downlink firmware, what the decoder does not look at, and the result (batch B, 2026-12-26) -->
# t55xx (T5577 reader, fixed-bit-length downlink)

## Role of the chip and source
- The chip is the **reader**. P0 is the coil drive pin: while the field is on it gives a 125 kHz square wave (half period 100 ticks = 200 clocks, a period of exactly 8 us), and while the field is off (gap) it is held low.
- Source: Atmel ATA5577C data sheet 9187H-RFID-07/14 (the PDF downloaded from the Microchip site, read with pdftotext). Section 5.12, Table 5-9 (Sgap 8~50 Tc, Wgap 8~20 Tc), section 5.12.3 and Table 5-10 (field on between gaps d0 16~32 Tc typical 24, d1 48~64 Tc typical 56, more than 64 Tc without a gap ends the downlink), section 5.12.1 (the start gap is accepted only 3 ms or more after the field is turned on), Figure 5-10 (standard write = opcode 1p, lock bit, data 32, address 3; protected write and RESET).
- Values used by the firmware `fw/t55xx.pe`: power-on 3.2 ms (400 periods), start gap 30 Tc, write gap 20 Tc, d0 24 Tc, d1 56 Tc, one write gap after each bit, and the field stays on after the last gap.
- The model of the test `heldout/sigrok_list/test/test_t55xx.py` was written only from the data sheet tables above: it looks whether every edge is on the 200-clock grid, whether the gap lengths (number of missing carrier periods) and field-on lengths are inside the table ranges, takes out the bits and compares them with the command sent, the 3 ms power-on, and whether the field stays on for more than 64 Tc after the last gap.

## Where the decoder and the data sheet disagree (a point where a judge may ask)
- The defaults `w_gap = 20` and `start_gap = 20` of the sigrok t55xx decoder are the **minimum** of a gap (edge spacing > 20 Tc), but the write gap of the data sheet is **at most 20 Tc** (typical 10 Tc). The only write gap that satisfies both is the edge spacing of 20.5 Tc, "20 carrier periods removed plus the half period of low before them", so the firmware uses the data sheet maximum of 20 Tc. If it is sent with the data sheet typical value of 10 Tc, the decoder with default options does not see the gap.
- What the decoder does not look at: carrier frequency (it only looks at the time between edges), the 3 ms power-on, the upper limits of the gaps (data sheet maximum 20·50 Tc), the boundaries of the bit lengths (32 of d0 and 64 of d1 are exclusive 31·63 in the decoder). Error handling: a length outside the ranges passes without a bit, and if the number of bits is not 38·70·2 it outputs nothing.
- The decoder takes the carrier itself (coil signal) as input. A gap is a stretch without edges. So the flip control does not flip the field-on stretch of one bit cell (flipping the carrier changes only one half period of the edge spacing) but puts a 10 Tc long field **inside the write gap that ends that bit**. The gap splits into two, and that bit and the next bit merge.

## Planted bug
- `fw/t55xx_bug.pe`: lengthens the write gap to 22 Tc. This exceeds the data sheet maximum of 20 Tc, so the test catches it at the first write gap. The decoder reads this waveform as it is (a gap > 20 Tc is enough), so it is an example of the test being stricter than the decoder.

## Size and speed
- Words (peasm): 48 words (`fw/t55xx_bug.pe` also 48).
- Speed: spec (the 125 kHz carrier counted exactly in ticks, values of data sheet Table 5-10).
- The simulation is slow (about 10~25 us of chip time per second on this PC, 2 cores shared with other agents), so only one command, a standard write (page 0, block 1, data 0x0A0B0C0D), is sent. The test takes out and judges the edges so far every 500 us, so a planted bug stops early.

## Result (2026-12-26 01:38)
- `run_row.sh t55xx`: PASS (`TESTS=1 PASS=1 FAIL=0`, chip time 24.5 ms, wall clock 3211 s). Power-on taken out by the model 406 Tc (400 periods of the firmware + idle from after loading to the first instruction), 38 command bits.
- `judge_row.py t55xx`: `ROW_JUDGE t55xx AGREES (decoded 4 of 4 expected, match True, flipped record differs True, via vcd)`. expect = `Opcode: 10`, `Lock: 0`, `Data: A0B0C0D`, `Addr: 1`.
- `FW=t55xx_bug.pe run_row.sh t55xx`: FAIL (`write gap 22 Tc outside 8..20 (Table 5-10)`, stops at the first write gap).
- First failure and why: the first run (three commands) was too long at about 60 ms of chip time, was interrupted, and was changed to one command + judging during the run. The judgement would at first have run without a sample rate because of the timescale bug of judge_row.py, but after the fix at 01:36 it was AGREES at once.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
