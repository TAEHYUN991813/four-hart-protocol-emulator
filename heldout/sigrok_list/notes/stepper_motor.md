<!-- sigrok row stepper_motor: source, judgement and limits of the row where the chip is the host that drives a STEP/DIR stepper motor driver (A4988 type) -->
# stepper_motor (batch A, number 33)

- Role of the chip: the host that drives the driver. For each movement of the host (direction, number of steps, period in ticks), hart 0 sets P1 DIR and sends P0 STEP pulses at exactly one period spacing on the `twait` grid. STEP high 32 ticks (1.28 us).
- Firmware: `fw/stepper_motor.pe`, 19 words (peasm). Planted bugs: `fw/stepper_motor_bug.pe` (DIR opposite to the host value), `fw/stepper_motor_bug2.pe` (STEP high 0.48 us, breaks the 1 us minimum of the A4988: the decoder cannot see it and only the test catches it).
- Test: `heldout/sigrok_list/test/test_stepper_motor.py`. 5 movements (6, 3, 9, 4, 2 steps; period 2500, 25000, 250, 100, 2500 ticks = 10 000, 1 000, 100 000, 250 000, 10 000 steps/s).

## Source
- Allegro A4988 data sheet A4988-DS Rev. 8 (2022-04-05). Downloaded this time from allegromicro.com and compared with pdftotext: STEP minimum HIGH pulse width tA 1 us, LOW tB 1 us, setup time input change to STEP tC 200 ns, hold tD 200 ns; a step is taken at the STEP rising edge.

## Judgement
| Check | Result |
|---|---|
| `run_row.sh stepper_motor` | PASS (631 s; CPU shared with other subagents. Simulation 8.15 ms) |
| `judge_row.py stepper_motor` | AGREES (decoded 23 of 23, the flipped record differs) |
| `FW=stepper_motor_bug.pe run_row.sh stepper_motor` | FAIL (`step 0: DIR 0, commanded 1`) |
| `FW=stepper_motor_bug2.pe run_row.sh stepper_motor` | FAIL (`step 0: STEP high 480 ns < 1 us`) |
| late flag | 0 |

- Test model: number of STEP rises = number of steps commanded, DIR level at each step = commanded direction, DIR does not change within 200 ns before and after the rise, STEP high/low each at least 1 us, rise spacing inside one movement = exactly 2P clocks. The position adds up ±1 per step (final position +6).
- expect: 23 `stepper_motor=position` (from the second step on, the position up to the previous step).
- Flip: DIR 100 ns before and after the rise of the second step.
- Speed: spec (the decoder does not judge the speed; the fastest movement, 250 000 steps/s, is also inside the 1 us + 1 us of the A4988).

## Judge problem and workaround (notes/batch_A.md)
- `judge_row.py` writes the VCD timescale as `10.0 ns`, so sigrok-cli does not know the sample rate and the decoder gives no speed annotations. The first judgement was DIFFERS (23 of 46) because of this. expect was narrowed to the position annotations so that the judgement is the same whether the judge is fixed or not. The speed is judged by the test from the period, and the speed text in the decoder's form is left in sim.log.

## What the decoder does not look at
- Pulse width, DIR set-up/hold (bug2 is an example), and whether the direction is the same as the real command (the decoder does not know the meaning of DIR: with bug, the sign of the position is reversed but the decoder reading itself is consistent). The position of the last step does not come out as an annotation.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
