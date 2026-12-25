# UART formats against the STM32G474's USART1 (prepared 2026-11-23)

## Wiring A

The same wiring as `../g474_i2c` (wiring A of `WIRING_ORDER_20261124.md`):

- J55-5 (P0, chip TX) to D8 = PA9;
- J55-7 (P1, chip RX) to D2 = PA10;
- the PA8 jumper and the two 1.5 kΩ pull-ups may stay. PA8 is left analog, and the pull-ups keep both lines idle high.

`uart_gen.pe` runs unchanged, with TX = P0 and RX = P1 and both harts.

## What runs

The G474 runs `main_uart.c` (`g474_uart.bin`):

- USART1 with CR2.SWAP = 1, so PA9 receives and PA10 sends. Both pins are on AF7 (CubeMX DB); SWAP is in RM0440 40.8.2.
- PCLK2 is 144 MHz; FIFO mode is on.
- The formats come from `uart_fmt.h`, which `gen_fmt.py` writes from `uart_cases.json`. The word length M includes the parity bit.
- `F<k>` sets format k. The firmware prints the received characters with their PE, FE, NE and ORE flags 20 ms after the last one.
- `T` sends the G474's bytes.

| Format | Chip BIT (ticks) | Baud | G474 BRR | G474 rate error |
|---|---|---|---|---|
| 8N1 | 50 | 500 k | 288 | 0 |
| 8E1 | 20 | 1.25 M | 115 | +0.17 % |
| 8O2 | 37 | 676 k | 213 | +0.06 % |
| 7E1 | 20 | 1.25 M | 115 | +0.17 % |
| 7N2 | 29 | 862 k | 167 | +0.02 % |
| 6E1 | 45 | 556 k | 259 | +0.08 % |
| 8N1 | 8 | 3.125 M | 46 | +0.17 % |

- The chip sends 6 characters, (C3h + 29h i) masked to the data bits. The G474 sends 6, (35h + 4Bh i) masked.
- At 3.125 Mbaud the G474 sends 4: the chip's FIFO to the host holds 4 bytes, and the host cannot empty it in the 3.2 µs between characters. The simulation's first run with 6 lost 2, as `docs/uart.md` gives for the overrun.
- 5 data bits are not a USART word length, so 5-bit formats are not in this bundle.

## Prediction and judgement

`run_sim.sh` runs `test_uart_board.py`. The G474's place is taken by `test/test_uart.py`'s line model, written from the frame definition. It receives with middle sampling and sends at the G474's own bit time, 144 MHz / BRR. Simulation of 2026-11-23, PASS in 31 s:

- In every format the receiver took the chip's 6 characters with right parity and stop bits.
- The chip reported the G474's characters as sent, with no late flag.

`judge_uart.py <uart.jsonl>` agrees only when every format holds and the record starts with a drand round:

- the G474 received the predicted characters, each with no flag;
- it sent its bytes;
- the chip's report equals the prediction, with OVR 0 and no late flag.

Controls on records made from the prediction: the unchanged copy AGREES. These copies DIFFER:

- a PE flag;
- one received value changed;
- one report byte changed;
- OVR 2;
- no drand.

A wrong number of arguments exits with 2.

`../g474_fwcheck/check_fw.py uart` runs `g474_uart.bin` in the emulator. For every format it checks CR1, CR2 and BRR against `uart_cases.json`. It also plays the chip's characters into RDR as whole words, with the parity bit above the data, and checks the printed values and the TDR bytes. Result: PASS.

## Board run (the director)

1. Flash `g474_uart.bin` after the I2C run. Wiring A has no chip pin on the SWD lines.
2. Load bit `0eeefc8d`.
3. Copy `uart_board.py`, `images_uart.json` and `uart_cases.json` to `~/pe_spis`.
4. On the PC, with nothing else reading the VCP, run `python3 drive_uart.py <out>`.
5. Run `python3 judge_uart.py <out>/uart.jsonl`.
