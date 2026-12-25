# K3c: what the launcher gives over a reactive reply (prepared 2026-11-23)

## Question

A reviewer proposed a control experiment: find an SCK rate at which a reactive SPI device fails and the launcher passes. A reactive device watches the SCK edge and only then changes MISO.

## Answer from the simulation, before any board run

On this chip no such rate was found. The launcher's advantage is not speed. The launcher can place the MISO change **before** the host's SCK fall; a reply that reacts to that fall cannot. A program that counts clocks from an earlier edge can (corrections of 2026-11-25 and 2026-12-25, below).

- **Speed.** A firmware that launches every bit needs about six instructions per bit, two clocks each. In the simulation it passed with a half period of 12 clocks and failed at 11.11 clocks and below.
- **The fair reactive firmware.** `k3c_react.pe` waits at the fall from the same point of the command byte and changes MISO right after the fall. It passed down to a half period of 10 clocks and failed at 8 and below.
- **So the reactive reply is faster.** At G474 rates, BR 5 (2.25 MHz, half period 11.11 clocks) is passed by the reactive reply and failed by `k3c_pel8.pe`.
- **A first reactive firmware was unfair.** Its first attempt kept the G6 entry. It reached the 8th fall of the command byte too late and read one bit late at every half period of 16 clocks and below. That was the firmware's overhead at the byte boundary, not the reaction itself, so that comparison would have been unfair to the reactive reply. The firmware kept here does not have that overhead.
- **Placement.** At SCK 1.125 MHz (BR 6), the times are in the table below.

  | Firmware | Offsets that pass at 1.125 MHz | How the MISO change is placed |
  |---|---|---|
  | `k3c_pel8.pe` | -22 to +20 clocks | MISO changes from 22 clocks before the predicted fall to 20 clocks after it |
  | `k3c_react.pe` | +4.1 to +6.0 clocks (one setting) | the MISO change comes 4.1 to 6.0 clocks after the fall. This is the reactive reply's latency: synchronizer, `waitp`, `shout`, pad register |
  | `k3c_reactd.pe` | +10 to +20 clocks (delays 0 to 4) | each delay pass adds 2 clocks |

  - Every offset the reactive firmware of this run (it reacts to the fall) can take is +4 clocks or later.
  - At 562.5 kHz the window is -44 to +40 clocks (G6 board), and the same firmware reaches +4 to +44 clocks.
  - Correction (2026-11-25, after a review): this README said that the part from -22 to +3 clocks (26 of the 43 clocks) is out of a reactive reply's reach. That holds only for a reply that reacts to the fall; an estimate, not run: a reply that reacts to the SCK rise before the fall (half a period earlier) with the same 4.1-clock latency would change MISO about 18 clocks before the fall at 1.125 MHz (half period 22.2 clocks) and about 40 before it at 562.5 kHz (44.4 clocks); the host has sampled at that rise already, but the G474's hold time there was not checked. So out of reach for reactive replies are only about -22 to -19 clocks at 1.125 MHz and about -44 to -41 at 562.5 kHz, the window's early end, which the chip's own search still finds with the launcher. No reactive firmware that reacts to the rise was run.
  - Correction (2026-12-25): no part of the window is left to the launcher alone. A program without launcher instructions, which counts clocks from the fall one period earlier, was run in simulation and on the board. At 0.56 to 1.1 MHz it found both ends of the window as the launcher does, on two harts instead of one ([overview.md](../../../docs/overview.md#with-and-without-the-launcher), [evidence](../../../evidence/board_launcher_compare_c16c4d8b_20261225)).
- **The board results this compares with.**
  - The chip's own search found the window ends at -22 and +20 clocks (1.125 MHz) and at -44 and +43 clocks (562.5 kHz), and it chose an offset of -1 at both rates (K3b, `evidence/board_k3b_pel_auto2_0eeefc8d_20261123`).
  - The low ends and the chosen offset all lie before the reactive reply's earliest time, +4.1 clocks.
  - A device that only reacts could therefore not find the early end of the host's window, and could not place its reply where the chip chose to.

## Files

| File | What |
|---|---|
| `make_k3c_fw.py` | writes the chip firmwares from `../pel_sweep/spi_device_pel_g474.pe` (the G6 firmware), by text replacement of the send routine and the read entry only |
| `k3c_pel7.pe` | the G6 firmware as it is: bit 7 by `shout`, bits 6..0 by the launcher |
| `k3c_pel8.pe` | every bit by the launcher, the first armed after the 7th fall of the command byte |
| `k3c_react.pe` | every bit by `shout` right after the fall, waiting there from the 7th fall of the command byte |
| `k3c_reactd.pe` | `k3c_react.pe` with a delay before each `shout`, in loop passes from data memory `0x00` |
| `test_k3c.py`, `run_k3c.sh` | the simulation: the chip bench of `test/` and the G474 master model of G6 (`../pel_sweep/test_pel_sweep_g474.py`), any half period, any image and value. It also measures the time from each SCK fall to the next MISO change in the judged read |
| `prediction_sim_k3c_20261123.txt`, `prediction_k3c_20261123.json` | the simulation lines and the prediction of the board run, with the judge's tolerances |
| `asm_k3c.py`, `images_k3c.json` | the board images (react 75 words, reactd 79, pel8 79) |
| `k3c_board.py`, `drive_k3c.py` | the G6 board script and PC driver with the image name as an argument (nothing else changed) |
| `judge_k3c.py` | the judgement |

`judge_k3c.py` reports AGREES only when all four checks hold:

- react passes at BR 6 and BR 7;
- the last passing reactd delay is within 1 (BR 6) and 2 (BR 7) of the prediction, and there is no gap;
- the pel8 window at BR 6 has its ends within 2 clocks of -22 and +20, and reaches -10 or below;
- the contrast: the low end of the pel8 window lies more than 20 clocks below the reactive reply's earliest MISO change in the simulation.

Controls on records made from the prediction (3 repeats):

| Record | Judgement |
|---|---|
| the unchanged copy | AGREES |
| react failing at BR 6 | DIFFERS |
| reactd's last pass moved by 3 | DIFFERS |
| pel8 starting at -10 | DIFFERS |
| pel8 with a gap at 0 | DIFFERS |
| a wrong number of arguments | exits with 2 |

## Board run (the director)

No rewiring: this is the G6 setup.

1. Use bit `0eeefc8d` with PADS bit 18.
2. Flash the G474 with `../g474_spi_master/g474_spi_sweep.bin` (G6) after a read-back of its flash.
3. On the ZCU104, put `k3c_board.py` and `images_k3c.json` in `~/pe_spis`, beside `pe_demo.py`.
4. On the PC, with nothing else reading the VCP, run:
   - `python3 drive_k3c.py react <out>/react 6 10 0`, then the same with BR 7
   - `python3 drive_k3c.py reactd <out>/reactd 6 10 0:8:1` and `python3 drive_k3c.py reactd <out>/reactd 7 10 0:20:2`
   - `python3 drive_k3c.py pel8 <out>/pel8 6 10 -26:24:2`
5. Run `python3 judge_k3c.py <out>`.

## Not done here

- A host whose driver we did not write. The same chip images run against Xilinx AXI Quad SPI under Linux (`spi-xilinx`, the host of the 2026-11-05 run) with the board's own SPI pins. That needs the KD240 wiring of that run and a driver that issues the same lock read and judged read; it is not prepared.
- A rate between BR 4 and BR 5 (needs another G474 PLL setting). The simulation already gives the answer to the reviewer's question: the reactive reply is the faster one.
