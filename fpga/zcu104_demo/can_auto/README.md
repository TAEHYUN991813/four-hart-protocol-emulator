# The chip as a CAN receiver finds the bit timing of the node that sends

`can_ack_auto.pe` (303 instruction words, one hart) takes the place of a receiving node on a CAN bus, TXD on P0 and RXD on P1. It moves the one bit that every CAN receiver has to send, the acknowledge, and learns from what the sending controller does next when that controller reads the bus. What came out on the board, with a figure: [docs/board/README.md](../../../docs/board/README.md#on-can-the-other-side-needs-no-program).

## What the other side has to do

Nothing but send frames. A controller that reads the acknowledge goes on with the next frame. One that does not read it sends an error flag and the same frame again, as CAN requires; no frame is lost. The chip has to be the only receiver on the bus, because another one would send the acknowledge in its place.

It provokes errors on purpose, so it does not belong on a bus that carries real traffic (a vehicle, a machine).

## What the chip is told

Ten bytes of the data memory, written before the start. All of them follow from the bit time; `chip_settings` in `can_sp_board.py` works them out.

| Address | Value |
|---|---|
| 0 to 5 | the bit time in clocks of 20 ns, N + K / M: N, K and M, two bytes each |
| 6 | T, the bit time in ticks of 40 ns, rounded |
| 7, 8, 9 | T - 3, T / 2 - 10, T - 5 |

Any byte written to the host FIFO starts a search. It takes about forty probes; on the board one search took 35 to 225 ms.

## What it answers

| Address | Name | Meaning, in ticks of 40 ns |
|---|---|---|
| 0x10 | DONE | searches that are over |
| 0x11 | LO | the earliest end of an acknowledge that is still read |
| 0x12 | HI | the latest end, less one bit: a longer one spoils the next bit |
| 0x13 | SL | the latest start that is still read |
| 0x14 | JW | how far the read point moves when the acknowledge starts late |
| 0x15 | TQ | the latest start that does not move the read point |
| 0x16 to 0x18 | NERR, UNX, BADF | error flags after probes, after ordinary acknowledges (expected: 0), frames received wrong (expected: 0) |
| 0x1E, 0x1F | FRL, FRH | frames whose acknowledge was read, 16 bits |

With R the time from the start of a bit to the point where the controller reads it, q its time quantum, and f the bit time less T: LO = R - 2 + f, HI = R - 3 + 2f, SL = R - 3 + f, JW = q times the jump width, TQ = q - 3 + f. The constants 2 and 3 are the delay of the controller's input and the late start of the chip's ordinary acknowledge together; they were measured at other settings before the registered run. From the five numbers and the bit time, `decode` in `judge_can_sp.py` works out the values of the controller's registers.

## Files

| File | What it is |
|---|---|
| `can_ack_auto.pe` | the firmware |
| `can_sp_board.py` | the program on the ZCU104 board: it sets the controller up, loads the chip and reads the answers |
| `make_images.py` | assembles the firmware for the board |
| `make_plan.py`, `plan.tsv` | the 72 settings of the registered run |
| `judge_can_sp.py` | the judge; `--selftest` shows that it can fail |
| `sim/` | simulation of the whole chip against a CAN controller written from the Bosch specification, as one C++ program with Verilator: `bash sim/build.sh <repository> <build folder>`, then `python3 sim/hexfw.py <repository> can_ack_auto.pe fw.hex` and `can_sim fw=fw.hex sets="15,6,3,2;25,7,8,4" n=2 ppm=500`. Two to six seconds a search |

The program that sends the frames (`ps_can_flood`, on the vendor's driver), the runner and the registration are in the evidence: [`evidence/board_can_sp_27f8cb46_20261225`](../../../evidence/board_can_sp_27f8cb46_20261225/summary.md).

## Limits

100 to 347 kbit/s; at 500 kbit/s one path of the receiver is too long. Classic CAN, not CAN FD. One sending node, no other receiver. No transceiver was in the bus: its delay adds to the constants above. When a bit is a whole number of ticks and both clocks come from one source, all searches give the same answer, and the mean of many is no better than one.
