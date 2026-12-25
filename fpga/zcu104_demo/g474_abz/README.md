# ABZ incremental encoder against the STM32G474's encoder hardware (prepared 2026-11-23)

## What runs

The chip runs `firmware/abz.pe` as it is, with no define changed. Its pins A = P0, B = P1 and Z = P2 are the defaults, and they meet the K3 wiring:

- A: J55-5 to PA7;
- B: J55-7 to PA6;
- Z: J55-8 to PA5, which the chip drives with PADS bit 17.

Both harts run. Hart 0 generates A, B and Z from the moves the host sends. Hart 1 is the chip's own 4x counter on the same pins.

The G474 (`main_abz.c`, `g474_abz.bin`) counts in hardware, and its firmware only sets the peripherals up and reads them:

- **TIM3, encoder mode x4.** It uses `SMS = 0011`, with TI1 = CH1 = PA6 (B) and TI2 = CH2 = PA7 (A) on AF2, from the data sheet's alternate function table. There is no filter and the polarity is not inverted. By RM0440 Table 296 a forward move (A leads B) counts down by one per state, and a reverse move counts up.
- **TIM2, external clock mode 2.** It counts the rising edges of Z on ETR = PA5 (AF2).

The moves are in `abz_moves.json`, with 400 states per revolution:

| Move | Direction | State period | States |
|---|---|---|---|
| 0 | forward | 200 ticks | 600 |
| 1 | reverse | 200 ticks | 600 |
| 2 | forward | 31 ticks (the firmware's minimum, 806 k states/s) | 2000 |
| 3 | reverse | 31 ticks | 1300 |
| 4 | forward | 3000 ticks | 20 |
| 5 | reverse | 500 ticks | 400 |

The host sends nothing to the chip while a move runs. `abz_seq.py` waits for the move's own time before it reads `GDONE`.

## Prediction and judgement

`run_sim.sh` runs `test_abz_board.py`. The chip RTL runs the same host sequence through pehost on host_cocotb. The G474 side is a model of Table 296 and of the TIM2 count. For each move, `abz_prediction_20261123.json` holds:

- the TIM3 count, 0 to 65535, counted from 0 after the start;
- the Z count;
- the chip's counter fields CNT, CERR and CIDX.

The simulation also checks the TIM3 model against plain arithmetic: forward n states give -n, reverse n states give +n.

`judge_abz.py <abz.jsonl>` agrees only when all of the following hold:

- the board's TIM3 and TIM2 counts after every move equal the prediction;
- the chip's CNT, CERR and CIDX equal the prediction;
- the record starts with a drand round.

Simulation of 2026-11-23: PASS in 699 s. After each move:

| Move | TIM3 (signed) | Arithmetic | Z count | Chip CNT, CIDX, CERR |
|---|---|---|---|---|
| 0 | -600 | -600 | 1 | 200, 1, 0 |
| 1 | 0 | 0 | 3 | 0, 3, 0 |
| 2 | -2000 | -2000 | 8 | 0, 8, 0 |
| 3 | -700 | -700 | 11 | -100, 11, 0 |
| 4 | -720 | -720 | 11 | -80, 11, 0 |
| 5 | -320 | -320 | 12 | -80, 12, 0 |

- The chip's counter counts forward as +1 and is set to 0 at every index, so its value differs from TIM3. Its index count equals the G474's Z count.
- Controls of the judge, on records made from the prediction: the unchanged copy AGREES. These copies DIFFER:
  - TIM3 with the sign turned at move 2;
  - one Z too many at move 3;
  - CERR 1 at move 5;
  - no drand round.
- A wrong number of arguments exits with 2.

## Board run (the director)

1. Flash the G474 with `g474_abz.bin` after a read-back of its flash.
2. Load bit `0eeefc8d`.
3. Copy `abz_board.py`, `abz_seq.py`, `abz_moves.json` and `images_abz.json` to `~/pe_spis` on the ZCU104.
4. On the PC, with nothing else reading the VCP, run `python3 drive_abz.py <out>`.
5. Run `python3 judge_abz.py <out>/abz.jsonl`.

## Notes

- P0 and P1 have no FPGA pull-up. While the chip is loaded they float, so the G474 counters are set to 0 only after the start, once the generator drives A = B = 0 and Z = 1. This is the `Z` command of the driver.
- The chip's counter (hart 1) reads the same pads as the G474. Both are judged.
