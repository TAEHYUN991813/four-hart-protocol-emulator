<!-- sigrok row lpc: the row where the chip is the LPC host. The chip and the specification model agree, but the sigrok lpc decoder (0.5.3) reads the START position of the specification one clock late, so the judgement differs -->
# lpc (batch D, number 52): judgement differs (DIFFERS) because of a decoder defect

- Role of the chip: LPC host. Hart 0 drives LCLK and does one memory write (address 0xFED40A3C, data 0xC5) and one I/O read (address 0x0F2E), and puts the byte read into data memory number 7. The test (cocotb) acts as the peripheral: it drives LAD (one short wait in the write, two long waits in the read, data 0x96) and interprets the host fields as the specification says. P0 LFRAME#, P1 LCLK, P2..P5 LAD[0]..LAD[3] (pulled up when nobody drives).
- Firmware: `fw/lpc.pe`, 113 words. Planted bug: `fw/lpc_bug.pe` (write data high nibble first, 113 words).

## Source
- Intel Low Pin Count Interface Specification Revision 1.1 (document 251289-001, 2002-08, the web document on intel.com was read): 4.2.1.1 START ("The START field is valid on the last clock that LFRAME# is asserted"), 4.2.1.2 CYCTYPE+DIR (00/0 I/O Read, 01/1 Memory Write, bit 0 is 0), 4.2.1.4 TAR (drive 1111 in the first clock and release in the second), 4.2.1.5 ADDR (I/O 4 clocks, memory 8 clocks, high nibble first), 4.2.1.7 DATA (low nibble first), 4.2.1.8 SYNC (0000 ready, 0101 short wait, 0110 long wait), 4.2.1.12 Start of Cycle (when LFRAME# lasts several clocks, the last START value).
- The peripheral model of the test was written from these sections.

## Judgement
| Check | Result |
|---|---|
| `run_row.sh lpc` | PASS (48 s; the specification model reads both cycles and responds, the host stores 0x96) |
| `judge_row.py lpc` | **DIFFERS** (decoded 2 of 8; the flipped record differs) |
| `FW=lpc_bug.pe run_row.sh lpc` | FAIL (write data read by the model 0x5c, expected 0xc5) |
| late flag | 0 |

## Why it differs (decoder defect, not the chip)
- The state machine of `/usr/share/libsigrokdecode/decoders/lpc/pd.py` (0.5.3) only moves IDLE → GET START at a rising LCLK with LFRAME# low and does not use the LAD of that clock. Then it reads the LAD of the first clock with LFRAME# high as START (`handle_get_start`), and reads the clock after that as CYCTYPE. In the specification START is the last clock with LFRAME# low, and the first clock with LFRAME# raised is CYCTYPE+DIR. So the decoder always reads one clock late.
- Decoder output on the record of this row: `Reserved` (CYCTYPE 0110 read as START), `Invalid cycle type (1111)` / `Cycle type: Reserved / unknown` (first address nibble F read as CYCTYPE), and then the decoder stops with `ValueError: negative shift count` (`handle_get_addr`, negative shift when the number of address nibbles is 0).
- A hand-made waveform in the form of the specification, without the chip record (START of one clock, memory read, outputs changing while LCLK is low), gives the same output and the same exception (checked in /dev/shm). With the real PCI timing form, where outputs change just after the rising edge (while LCLK is high), the decoder does not update `oldlclk` at the rising, treats every pin change during high as one more rising, reads each field twice and is wrong in another way.
- Besides, the decoder has only the field order of a read cycle (ADDR → TAR → SYNC → DATA), so it reads a write cycle (ADDR → DATA → TAR → SYNC) wrongly even when START is right (source comment "Only memory read/write is currently supported/tested").
- To match the decoder, the host would have to send one more clock of START before CYCTYPE after raising LFRAME#, which breaks the specification and is rejected by the test model. Following plan section 3, that rules are not changed after a judgement, this was not done.

## What the decoder does not look at (for reference)
- All timing conditions, the 1111 of TAR is only a warning, and if SYNC lasts several clocks it looks only at the first clock and goes straight to DATA (reads wait states as data).

## Speed
- Slower: LCLK 781 kHz (half period 16 ticks). The specification is the 33 MHz PCI clock. The host outputs change at the fall of LCLK, leaving large set-up/hold to the rising, but the Tval of PCI (within 11 ns after the rising) has no meaning with a slow clock and was not followed (the test only checks no change within 20 ns before and after the rising).

## First failures and why
- The chip and the test passed in the first version. The different judgement is due to the decoder defect above, a result that was predicted with a hand-made waveform in the form of the specification before the firmware was written.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
