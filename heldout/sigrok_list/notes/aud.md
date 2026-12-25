<!-- sigrok row aud: source, judgement and limits of the row where the chip imitates the Renesas AUD branch trace output (SH7055S hardware manual 19.3) -->
# aud (batch D, number 49)

- Role of the chip: the side that drives the AUD branch trace output (it imitates the AUD of the target MCU that a debugger receives). Hart 0 compares each address in a list of branch target addresses with the previous address and sends only as many of 4/8/16/32 bits as needed. P0 AUDCK (runs without stopping), P1 nAUDSYNC, P2..P5 AUDATA0..AUDATA3.
- Firmware: `fw/aud.pe`, 90 words. Planted bug: `fw/aud_bug.pe` (nibble mask 0x1C, AUDATA3 always 0, 90 words).
- Test: `heldout/sigrok_list/test/test_aud.py`. 6 addresses 0x00401A2C (32 bits), 0x00401A3E (8 bits), 0x00401A37 (4 bits), 0x00405F00 (16 bits), 0xFFFF8010 (32 bits), 0x0040A5C3 (32 bits). The host writes them into data memory before the start (number 0 = count, from number 1 in groups of 4 bytes, 28..31 = previous address).

## Source
- Renesas SH7055S hardware manual (Rev.2.0, 07/03, the web document on renesas.com was read), chapter 19 AUD: table "Pin Functions in Branch Trace Mode" (AUDSYNC high = no valid data, low = address being output; AUDATA = 0011 while waiting; at a branch AUDATA3..2 = 10, AUDATA1..0 = 00/01/10/11 means 4/8/16/32 bits, compared with the previous address that was "output to the end"; the address goes in the order A3–A0, A7–A4, …), 19.3.2 (after one clock of 1000/1001/1010/1011, AUDSYNC goes low and the address follows; the initial value of the comparison address is H'00000000; when the address ends, AUDSYNC goes high and 0011 is driven), 26.3.12 table 26.17 (AUDCK = φ/2, duty 40~60 %, data and SYNC delay 40 ns or less, hold 0 ns or more).
- The test model was written from this table and these sections. The text of the manual does not make clear from which AUDCK edge figure 26.25 measures the delay, so this firmware changes data and SYNC in the same clock as the fall of AUDCK (delay 0), and the test only looks that there is no change within 20 ns before and after the rising AUDCK (this value was set by the test).

## Judgement
| Check | Result |
|---|---|
| `run_row.sh aud` | PASS (34 s) |
| `judge_row.py aud` | AGREES (decoded 6 of 6, the flipped record differs) |
| `FW=aud_bug.pe run_row.sh aud` | FAIL (addresses read by the model 0x401224, 0x401236, … AUDATA3 is missing) |
| late flag | 0 |

- The test looks at the address values and also whether the number of nibbles is "the minimum needed for the bits that changed" (the comparison rule of the manual). The number of clocks with AUDSYNC low after the command nibble must be exactly what the command says.
- expect: 6 texts `0x%08X`. Flip: AUDATA0 in the clock where the first nibble (C) of the first address appears.
- Speed: slower. AUDCK 893 kHz (half period 14 ticks). The AUDCK of the manual is φ/2 (for example 20 MHz for φ 40 MHz). A hart needs at least 4 ticks for one clock period, and because of the address comparison and taking out the nibbles the half period was set to 14 ticks.

## What the decoder does not look at
- Timing (delay, duty), too few or too many nibbles after the command (too few are dropped without a message, extra nibbles are ignored), the compression rule (it gives the same address even if more nibbles than needed are sent), and a branch that interrupts a branch (the 10xx re-output of the manual) was not made in this row either. RAM monitor mode was not done (the decoder also does only branch trace).

## First failures and why
- The first version put the previous address at load/store address 64..67. The test passed, but that address is not data memory (the host DATA_W to 0x20..0x9F is dropped) and so not the expected place. It was moved to 28..31, the addresses were reduced to 6, and it was run again (the table above is the result after the move).

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
