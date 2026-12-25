# ARINC 429

| File | Role | Words |
|---|---|---|
| `firmware/arinc429.pe` | Hart 0 is an ARINC 429 transmitter: 32-bit words from the host, label most significant bit first, bits 9 to 32 least significant first, odd parity computed, bipolar return-to-zero on two logic lines, at least 4 bit times of NULL between words. Hart 1 is a receiver on two logic lines: bit by bit on each HI or LO pulse, word gap hunt, parity check, words reported to the host. High speed (100 kbit/s) or low speed (12.5 kbit/s), chosen per hart by a data memory byte. | 204 of 512 (hart 0 78, hart 1 126) |

No RTL change: the firmware uses existing instructions only (`twait` grid, `high`/`low`, `rdp` polling, `waitp.to`, `shin`/`shin.lsb`, the CRC unit as a 1-bit parity generator). Checked in simulation only, not on a board.

Sources. ARINC Specification 429 Part 1 is a paid document and was not read. The numbers come from these public documents that describe it:

| Source | Used for |
|---|---|
| Holt HI-3593 datasheet, DS3593 Rev. H (07/23), "ARINC 429 data format" and "Bit Timing" tables, pp. 8-10 | "ARINC 429 specifies the MSB of the label as ARINC bit 1", "the data field MSB is bit 31", "The last bit transmitted is an odd parity bit"; bit rate 100 kbit/s +-1 % and 12 to 14.5 kbit/s; pulse width 5 us +-5 % and 34.5 to 41.7 us; transmitter at 1 MHz: data bit 10 / 80 clocks, HI or LO 5 / 40, NULL 5 / 40, word gap 40 / 320 clocks; the HI-3593 receiver's own windows (bit spacing 83 to 125 kbit/s and 10.4 to 15.6 kbit/s, word gap of 3 bit times) |
| AIM "ARINC 429 Programmer's Guide" V9.8.0 (June 2022), chapter 1, sections 1.2 and 1.3 | "Labels are transmitted MSB first, followed by the rest of the ARINC word, transmitted LSB first"; "Sequential words are separated by at least 4 bit times of null"; odd parity with bit 32; bits 1-8 label, 9-10 SDI, 11-29 data, 30-31 SSM; HIGH is +10 V for the first half of the bit, then NULL |
| Holt HI-8585 line driver, DS8585 Rev. P (03/19), function table | the logic side of a driver: two inputs, TX1IN high = One (+10 V), TX0IN high = Zero (-10 V), both low = Null |
| Holt HI-8588 line receiver, DS8588 Rev. E (08/14), function table | the logic side of a receiver: ROUTA high = One, ROUTB high = Zero, both low = Null |

## Pins

| Constant | Default | Use |
|---|---|---|
| `TXA` | P0 | transmitter HI line (a driver's One input), push-pull, low when NULL |
| `TXB` | P1 | transmitter LO line (a driver's Zero input) |
| `RXA` | P2 | receiver HI line (a line receiver's One output) |
| `RXB` | P3 | receiver LO line |

`RXM` and `RXAM` are the masks of the receive pins and must be changed with them. Assembling with `{"RXA": 0, "RXB": 1, "RXM": 3, "RXAM": 1}` makes the receiver listen to the transmitter of the same chip.

## Timing

One period of the `twait` grid is half a bit: 125 ticks (5 us) at high speed, 1,000 ticks (40 us) at low speed. A bit is HI or LO for one period and NULL for the next; each line changes one tick after a period boundary, so every HI or LO pulse is exactly 250 or 2,000 clocks and every bit 500 or 4,000 clocks (100.000 and 12.500 kbit/s). Between two words the transmitter keeps the lines NULL for at least 8 periods after the end of bit 32, i.e. exactly 4 bit times when the next word is ready. The longest work between two boundaries is the parity and word set-up before bit 1 (about 35 ticks), far below a period.

The receiver polls both lines every 4 ticks. For each bit it checks that only one line is high, takes the bit from `RXA`, and waits for the end of the pulse with `waitp.to` (a pulse longer than 7.5 us or 60 us is an error). After each pulse the next bit must start within 63 polls (10 us) or 500 polls (80 us); otherwise the word stopped early. After bit 32 the lines must stay NULL for 125 polls (20 us) or 1,000 polls (160 us) before the word counts, and the same NULL is needed before the receiver takes a pulse as bit 1 after start-up or an error.

| Parameter | High speed | Low speed |
|---|---|---|
| Transmitter bit | 500 clocks = 10.00 us | 4,000 clocks = 80.00 us |
| Transmitter HI or LO | 250 clocks = 5.00 us (5 +-0.25 us) | 2,000 clocks = 40.00 us (34.5 to 41.7 us) |
| Transmitter NULL between words | at least 4 bit times, exactly 4 when back to back | same |
| Receiver: longest pulse | 187 ticks = 7.5 us | 1,500 ticks = 60 us |
| Receiver: longest NULL inside a word | 63 polls, about 10 us | 500 polls, about 80 us |
| Receiver: NULL after bit 32 | 125 polls, about 20 us | 1,000 polls, about 160 us |

## Host interface

Both directions use 4 bytes per word: the label as an octal number in a byte (label 310 is `0xC8`), bits 9-16, bits 17-24, bits 25-32 (bit 9, 17 and 25 in bit 0 of their byte). The transmitter replaces bit 32 by the odd parity bit; the receiver reports bit 32 as received (always the odd parity bit, because words with even parity are dropped).

| Data memory | Use |
|---|---|
| `0x00`-`0x03` | the word being sent |
| `0x04`-`0x07` | the word being received |
| `0x10` TCNT | words sent |
| `0x11` ROK | words reported |
| `0x12` RPAR | words with even parity, dropped |
| `0x13` RBIT | HI and LO at once, or a pulse that is too long |
| `0x14` RSHT | words that stopped before bit 32 |
| `0x15` RGAP | a pulse less than the NULL after bit 32: the word is dropped and the receiver hunts |
| `0x1E` TSPD, `0x1F` RSPD | 0 = high speed, 1 = low speed; read once at start, written by the host with `DATA_W` while the harts are stopped |

The transmitter takes host bytes one per half bit while the lines are NULL; the host FIFO holds the next word while one is sent, so words go out back to back. The receiver waits on a full FIFO (it pushes 4 bytes per word with `txb`), so the host must read each word before the next one ends.

## Words

| Part | Words |
|---|---|
| Hart 0: set-up, speed | 15 |
| Hart 0: NULL between words, host bytes | 14 |
| Hart 0: odd parity (CRC unit with polynomial `0x8000`), bit 32 | 20 |
| Hart 0: label loop (MSB first), data loop (LSB first), counter | 18 |
| Hart 0: one bit (HI or LO, then NULL) | 11 |
| Hart 1: set-up, speed parameters | 27 |
| Hart 1: hunt for a NULL | 12 |
| Hart 1: bit 1, next-bit wait with time-out | 17 |
| Hart 1: bit value, pulse end, bytes | 25 |
| Hart 1: parity | 16 |
| Hart 1: NULL after bit 32, report | 17 |
| Hart 1: error counters | 12 |
| Total (`tools/peasm.py`) | 204 |

## Tests

`test/test_arinc429.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_arinc429

The model is written from the sources above, not from the firmware: an encoder that numbers the bits 1 to 32, puts the label's most significant bit in bit 1 and bits 9 to 31 least significant first, sets bit 32 for odd parity, and a decoder of the recorded HI and LO lines that groups pulses into words, times every pulse and every bit to the clock and measures the NULL between words. The transmitter model on `RXA`/`RXB` sends words at any bit time, high time and jitter. Only the host byte layout and the data memory addresses come from the firmware header. `test/fw_host.py` holds the host helpers shared with the later protocol tests (load with data memory settings, a host coroutine that owns the SPI link, edge recorder).

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `1dad5df`, wall times with two simulations sharing a machine at load 33):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_arinc_model` | the model alone: label 310 goes out 1,1,0,0,1,0,0,0 and label 001 0,0,0,0,0,0,0,1; bit 9 is the first data bit; parity odd for 200 random words; host bytes round trip | PASS | | 1 s |
| `test_arinc_tx_hs` | hart 0, high speed: 10 words from the host (labels 310, 001, 377, 205, 000 with all-zero, all-one and mixed data, 5 random) | PASS | every word decoded as sent; every bit 500 clocks, every HI/LO 250 clocks (spec windows 495 to 505 and 237.5 to 262.5); NULL between words exactly 4.0 bit times; TCNT 10; late flags 0 | 41 s |
| `test_arinc_tx_ls` | hart 0, `TSPD` = 1: 3 words | PASS | every bit 4,000 clocks (12.5 kbit/s, window 12.0 to 14.5), every HI/LO 2,000 clocks; NULL 4.0 bit times | 77 s |
| `test_arinc_rx_hs` | hart 1, high speed, model transmitter: words at 100, 99 and 101 kbit/s with the high time at -5 % and +5 % and +-100 ns jitter; the minimum gap of 4 bit times; a word with even parity; HI and LO high together in bit 13; a 31-bit word; a 9 us pulse in bit 5; two words with a 1-bit gap; a good word after each error | PASS | good words reported as sent; each error moves only its own counter (RPAR, RBIT, RSHT, RBIT, RGAP) and the next good word is right; counters (0, 9, 1, 2, 1, 1); late flags 0 | 50 s |
| `test_arinc_rx_ls` | hart 1, `RSPD` = 1: words at 12.0, 12.5 and 14.5 kbit/s with the high time at -5 %, 0 and +5 %; a word with even parity | PASS | 5 words right, the even-parity word dropped; counters ROK 5, RPAR 1 | 91 s |
| `test_arinc_loopback` | both harts, receiver on the transmitter's lines: 8 high-speed words back to back | PASS | every word received as sent; counters (8, 8, 0, 0, 0, 0); late flags 0 | 28 s |

## Controls

Each control is a copy of `arinc429.pe` with one planted bug, run with `ARINC_FW=<path>`. All four fail at the check they aim at.

| Planted bug | Test | First failure |
|---|---|---|
| Label sent least significant bit first (`shl r1` -> `shr r1` in `tlab`) | `test_arinc_tx_hs` | word 0: the label 310 decodes as 0,0,0,1,0,0,1,1 instead of 1,1,0,0,1,0,0,0 |
| Even parity (the `xor` that complements the parity removed) | `test_arinc_tx_hs` | word 0: bit 32 is 1, the model wants 0 |
| NULL of 3 bit times between words (6 periods instead of 8) | `test_arinc_tx_hs` | gap 1,500 clocks < 4 bit times |
| Receiver keeps words with even parity (`jz rpar` removed) | `test_arinc_rx_hs` | the even-parity word moves ROK instead of RPAR |

## Limits

- The receiver does not check the bit rate as a window: it accepts pulses up to 7.5 us (60 us) and NULL inside a word up to about 10 us (80 us), so it also takes words somewhat slower than the 83 kbit/s (10.4 kbit/s) at which the HI-3593 stops. It checks that only one line is high, the pulse length upper limit, the word length, the parity and a NULL of 2 bit times after the word (the HI-3593 asks for 3).
- No label filter, no SDI or SSM handling: every word with odd parity goes to the host.
- The receiver pushes each word to the FIFO and waits while it is full; a host that does not read for a whole word time loses words.
- Edges change within one tick of 40 ns; the analog slope (1.5 us or 10 us rise time) is the line driver's job (the HI-8585 `SLP1.5` pin).
- Simulation only: no board, no gate-level run.
