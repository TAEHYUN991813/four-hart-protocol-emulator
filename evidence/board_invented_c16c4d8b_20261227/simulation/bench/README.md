<!-- 상대 장치 저자를 위한 함께 시뮬레이션 사용법: 명령, 로그, 비용, 한계 -->
# Co-simulation: the chip and your program on the four wires

```
bash sim/run.sh <id> <kind> <seed> <n> [1|2|3]
```

for example `bash sim/run.sh w2 good 5e01 20`. Run it from the work folder IW. It sets the cores (`CORES`, or 4, 8 and 9) and the priority by itself.

What it does:

1. builds `g474/inv_<id>.c` for the microcontroller (`g474/build.sh`) and translates the machine code of that image, instruction by instruction, into C++ (`arm2cpp.py`, `arm.h`): what is simulated is the program that the board runs;
2. runs `lists/<id>.py <kind> <seed> <n> <folder>`;
3. simulates the chip's circuit with its real program, the four wires, your program and the computer's script on one time line;
4. runs `judge/<id>.py`;
5. prints the lines `CLASH`, `LATE`, `TIME`, the judge's lines and a last line `RUN_OK` or `RUN_NOT_OK`. The exit code is 0 only for `RUN_OK`.

With a number at the end the chip runs a version of its program with one planted mistake (there are three for each protocol; what they are is not told). `RUN_OK` then means that your judge said FAIL. Use the kind and the number of exchanges that you think shows it.

The same arguments give exactly the same run. Another seed gives other lists, other clock phases, another sign of the clock difference, and other pauses of the computer.

## Where things are

Every run gets its own folder `sim/runs/<id>_<kind>_<seed>_<n>[_<number>]_<MMDD_HHMMSS>/`:

| File | What |
|---|---|
| `partner.txt`, `computer.txt`, `truth.json` | your lists |
| `partner.log` | the lines of your program, as on the board: `P <id> ready`, `ok`, `ok <k>`, `r ...`, `end <n>` |
| `computer.log` | the lines `S`, `R`, `T`, `Z` of the computer (INTERFACE.md section 6) |
| `sim.log` | the messages of the simulation |
| `judge.txt` | all lines of your judge |
| `inv_<id>.c`, `lists_<id>.py`, `judge_<id>.py` | copies of what this run used |
| `wires.txt` | only with `WAVES=1`: every change of a wire, with the time since `go`, the value of `now()`, the levels, what your program drives and what the chip drives (`-` = let go) |

`sim/runs/RUNS.txt` has one line for each run, in order. Your first complete run is there too; keep it. `run_lm.sh` takes the same arguments as `run.sh` and does the same, but the simulation itself runs on a second PC, with a build of its own (`build_lm.sh`: `-march=x86-64-v3` instead of `native`); the lines of such runs end with `on=<name of the PC>`. A line with `late=?` belongs to a run that was stopped before its end: four were stopped by hand between 07:18 and 07:19 on 27 December, because their cores were needed or their answer was known, and the first try on the second PC (05:33) broke off. They say nothing about a protocol.

## How long it takes

The line `TIME` gives the simulated time and the wall time. Measured at 04:10: one simulated second took 70 to 125 s of wall time on free cores, but about 720 s on cores 4, 8 and 9 while other work ran there (20 exchanges in 0.05 s simulated: 35 s). So 300 exchanges of 20 ms (6 s simulated) take about 10 minutes on free cores and more than an hour on busy ones. Start with 20 and look at `TIME`. `CORES=<list>` before the command uses other cores; only with the director's word.

Since 07:18 on 27 December printing takes no time from 200 ms after the end of the computer's script on. Before, each character took 87 us until the end, and the chip was simulated all that time although it only waited. `cd good b2 300` gave the same `partner.log`, `computer.log` and `judge.txt`, byte for byte, with 1.03 instead of 6.30 simulated seconds. A program that prints between its exchanges can draw other random numbers than before.

## Time in the simulation

The clock of the microcontroller is the reference; the chip's clock differs by 40 ppm (the seed chooses the sign), and both start at a phase from the seed. `now()` starts at a value from the seed and may wrap during the run.

Since 09:28 on 27 December every instruction of your program costs what it costs on a Cortex-M4 at 144 MHz (144 ticks = 1 us) with its code in the CCM SRAM: `arm2cpp.py` has the table. The costs that no manual gives (a change between the memories, the ports and the cycle counter costs one tick more, a look at the counter waits 5 ticks behind a write to a port) were fitted to the lines `SPEED` of the board (`g474/rise.c`) and to one row of inv_fd. `bash sim/run_rise.sh 108,160` prints the same lines from the simulation:

| Call, in ticks from its time to its return | Board, 09:01 and 09:52 | Simulation |
|---|---|---|
| `wait_to` | 8 to 13 | 8 to 13 |
| `wait_change` | 21 to 32 | 21 to 32 |
| `record` | 26 to 38 | 26 to 38 |
| `play` | 28 to 33 | 28 to 33 |
| `play`, one entry, too late | 85 | 84 |
| `play`, two entries, too late | 119 | 119 |

These are the calls as functions. In od, ds and fd they are inline (`-DWIRES_QUICK`), so the way in and out is shorter; one look is as long. Until 09:28 the simulation counted the calls from the assembly by hand and 10 ticks for every basic block of your own code. That was too low: the board needed 21 to 32 ticks where it said 9 to 19, and the programs of ds and fd, which were made with it, came too late on the board. The runs in `RUNS.txt` before 09:28 used that model.

Checked with programs and lists that had failed on the board (second development run, 09:01):

| | Board | Simulation |
|---|---|---|
| ds, list with faults 90ccaf29 | 19 of 20, `partner_lead_ticks` 38 | 19 of 20, 39 |
| fd, good list 9677b0cc | 0 of 20, `partner_ck_ticks` 116 to 137 | 0 of 20, 115 to 135 |
| fd, list with faults a318b3bf | 4 of 20 | 4 of 20 |

## The wires in the simulation

- A wire let go by both sides rises 100 ns later (`RISE=<ns>` changes it, `RISE=<ns of W0>,<ns of W1>` gives each its own); W0 and W1 have their resistor, W2 and W3 do not. With `RISE=108,160` the lines `RISE` are those of the board.
- `SEEN=<ns>` or `SEEN=<ns of W0>,<ns of W1>`: when the input of the FPGA sees the same rise. Its threshold is lower than that of the microcontroller, so it sees a slow rise earlier. Without `SEEN` both see it at the same time. The runs since 09:45 use `SEEN=50,75` or `SEEN=60,120`. It is not measured: the failures of inv_od in the second development run (13 of 20 right, high time after a hold 1.06 to 1.15 us) come out with 20 to 40 (14 and 19 of 20, 1.03 to 1.12 us) and not with 60 or more.
- On the board, a wire that the chip lets go rises about 65 ns earlier than here (inv_w1, `rise`: -0.035 to 0.132 us, here 0.035 to 0.194 us). The reason is not known.
- W1 reaches the chip 20 ns later than the others, as on the board.
- `CLASH <ns> W<k>`: your program and the chip drove different levels at the same time. On the board that is a short circuit; the run is not OK.
- `FLOAT W<k>`: W2 or W3 was let go when your program waited for its first command. The chip would see noise there: drive it from the start.
- An unused W2 or W3 is driven low by `wires_setup`.

## Start and end

Your program is started, sets its wires, and waits for its first command; then the chip gets its program. After `hello`, `new` and the `x` lines comes `go <seconds>`:

- w1, cd, ds: the computer's script starts 1 to 3 ms after `go` (on the board as soon as the PC has sent `go`);
- w2, od, fd, dp, cb: the computer's script starts 20 ms before your program returns from reading `go` (0.5 s on the board).

After your `end <n>` the computer works for some ms more and then writes what nobody asked for as a `Z` line. A program that does not print `end` within `go` seconds plus one second gives `SIM_TIMEOUT`.

## What the simulation cannot tell

The shape of the edges, noise, crosstalk between the wires, and the serial line: a character costs 87 us while the computer's script still runs and for 200 ms more, nothing afterwards.

## Other settings

Before the command: `WAVES=1`, `RISE=<ns>`, `SEEN=<ns>`, `PPM=<n>` (chip clock, for example `PPM=0`), `SECONDS_GO=<s>` (the number in `go`; default 0.06 s for each exchange plus 2 s).

## The tool itself was checked

`sim/selftest/` runs a small program in the chip against a small partner: `play`, `record`, `wait_change`, the rise time, the extra 20 ns of W1, the computer's bytes and a wanted clash. All 322 checks were inside their limits (seed 5eed, 27 December, with the machine code: a change is noted 6 to 17 ticks after it, `play` is 1 to 5 ticks late). It says nothing about the board.
