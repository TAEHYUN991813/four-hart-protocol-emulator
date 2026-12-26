# The simulation behind this run

Made before the board run. The bench (`bench/`) runs the submitted Verilog as the SPI device and adds the delays of the wires to each edge of the reply.

## Wrong reads of 2,000

The host writes four random bytes, then reads them back.

| SPI clock, MHz | waits for the fall | answers at the rise | shifter | measured first | range found | set to |
|---|---|---|---|---|---|---|
| 0.5625 | 0 | 0 | 0 | 0 | -46 to +37 | -5 |
| 1.125 | 0 | 0 | 0 | 0 | -24 to +15 | -5 |
| 2.25 | 2,000 | 0 | 0 | 0 | -13 to +4 | -5 |
| 3.0 | 2,000 | 0 | 0 | 0 | -11 to +2 | -5 |
| 3.125 | 2,000 | 0 | 0 | 0 | -10 to +1 | -5 |
| 3.5 | 2,000 | 0 | 0 | 0 | -9 to 0 | -5 |
| 4.5 | 2,000 | 1,999 | 1,862 | 0 | -8 to -2 | -5 |

Range and setting: chip clocks (20 ns) after the falling edge.

Highest clock without an error, MHz:

| delay of a rising / falling reply edge | fall | rise | shifter | measured first |
|---|---|---|---|---|
| 103 / 32 ns, model of our board | 2.02 | 4.04 | 4.40 | 5.99 |
| 95 / 32 ns, fits our board better | 2.09 | 4.18 | 4.56 | 5.99 |
| 50 / 32 ns | 2.57 | 5.15 | 5.74 | 6.25 |
| 160 / 32 ns | 1.64 | 3.28 | 3.52 | 5.54 |

## How it works

1. The chip measures the length of a bit from the host's clock.
2. On a command it starts a search. In each of 48 rounds it sends a known word at another moment, sometimes before the clock edge.
3. The host sends back what it read, so the chip knows which rounds were right.
4. 32 coarse rounds find the range, 16 fine ones its ends. The chip sets its reply to the middle.
5. From then on it stores what the host writes and returns it on a read, until a command starts a new search.

A program that waits is late by its reaction (5 to 6 clocks) and by the wires. The chip's edge launcher changes a pin at a predicted moment, even before that edge.

## How far the numbers can be trusted

- The bench runs the submitted Verilog with wire delays from our board runs. With 103 ns our older search finds the ends it found on the board (-24 and +15 at 1.125 MHz; -46 and +37, once +38, at 562.5 kHz).
- One board result contradicts 103 ns: on 2026-12-26 the shifter was right at 4.5 MHz (90 of 90 reads). 95 ns agrees with all of them, so programs that wait do slightly better than the first table.
- With the setting forced 12 clocks away, every read is wrong from 2.25 MHz on; below that the range is wider than the shift.
- One wrong bit sent back by the host shows in exactly that round of the chip's record.
- "Measured first" stops at the program's own limit (8.0 to 8.3 clocks per bit); only with 160 ns is the range too narrow.

## Files

`final_table.txt` has the seven clocks, `final_limits.txt` the highest clocks, `final_wires.txt` the sweep of the rising edge's delay, `final_margin.txt` runs with slightly other delays, `final_controls.txt` the controls, `final_ppm.txt` a chip clock that is 200 ppm fast or slow, `model_check.txt` the comparison with the two older board runs, `rehearsal_*_judged.txt` the plan of the board run with both delays, as the judge of the board run reads it.
