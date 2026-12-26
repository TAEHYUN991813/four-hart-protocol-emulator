# Judged by the hardware units of an STM32G474

Sources of the runs in [`evidence/board_g474_units_c16c4d8b_20261226`](../../../evidence/board_g474_units_c16c4d8b_20261226/summary.md): programs of the chip talk over wires to the hardware units of an STM32G474 (NUCLEO-G474RE), which check parity, CRC, acknowledge and edges by themselves. [The board page](../../../docs/board/README.md#judged-by-hardware-that-is-not-ours) has the picture and the results.

| Folder | What |
|---|---|
| `g474/` | the programs of the microcontroller, one for each unit, without a vendor library. `build.sh` builds them; with GCC 12.2 of Vitis 2023.1 the images are the registered ones, byte for byte |
| `chip/` | the programs of the chip that are not in `firmware/`: `uart_echo.pe`, the copies with other pins or times, and the ones with a planted error (`_bug_`). The first lines of each say what differs |
| `board/` | the scripts on the FPGA board: they load a program into the chip and print its counters |
| `pc/` | the scripts on the PC: they send commands to the microcontroller and print its answers |
| `make_images_*.py` | assemble the programs of the chip into the `images_*.json` that the board scripts load |
| `make_plan_units.py` | makes the list of the runs; the seeds are SHA-256 hashes |
| `sim/` | the simulations of `can_gen_join.pe`: `bash sim/run_can_join.sh ../../.. test_can_join` |

The judge, the second count, the list and the runner of the registered run are in [`tools/`](../../../evidence/board_g474_units_c16c4d8b_20261226/tools) of the evidence, with every raw line of both sides.

## Wiring

| Line | FPGA pin | Chip | Microcontroller | Pull-up |
|---|---|---|---|---|
| S0 | J87-2 | P0 | PA7, PA9 | 1.5 kOhm |
| S1 | J87-8 | P1 | PA6, PA8, PA10 | 1.5 kOhm |
| S2 | J55-8 | P2, read only | PA5, PA15 | none |
| S3 | J87-4 | P3, read only | PA4, PB3 | none |

220 Ohm are in series with S0, S2 and S3. Pins of the microcontroller that a program does not use stay in analog mode, so that nothing else drives a line. The FPGA's own pins raise a line to about 1.4 V only ([measurement](../../../evidence/board_pin_drive_c16c4d8b_20261226/summary.md)), so the chip drives S0 and S1 and only reads S2 and S3.
