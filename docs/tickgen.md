<a id="fractional-tick-generator-r7-and-twaitf"></a>

# Fractional tick generator and `twait.f`

Each hart has a generator of ticks at fclk / (N + k/M), `src/pe_tickgen.v`, and an instruction `twait.f` that waits for the next tick. A firmware uses it to send and sample at any baud or audio rate with a mean error of zero. The hart timer (`tset`/`twait`) can only use whole 40 ns ticks. The chip has one 50 MHz clock and no PLL, so the generator is a clock enable.

Numbers are labelled **[measured]** (a run of the tests or tools named next to them), **[calculated]**
(arithmetic on measured or specified values) or **[estimate]**.

## Definition

Period i (i = 1, 2, ... after a start) lasts

    N + floor(i k / M) - floor((i - 1) k / M) clocks,

so with the fraction on (0 < k < M):

- every period is N or N + 1 clocks;
- any w consecutive periods hold floor(w k / M) or one more long periods;
- any M consecutive periods take exactly M N + k clocks: the mean is N + k/M with no error;
- tick i ends at edge i N + floor(i k / M) after the start, between one clock before the ideal
  i (N + k/M) and the ideal itself. The error never accumulates.

With k = 0 or k >= M the fraction is off, every period is N clocks and the accumulator keeps its value. N is 16 bits (1 to
65,535 clocks, down to 763 Hz; N = 0 stops), k and M 12 bits: every rate fclk / f with f in
Hz whose reduced denominator is at most 4,095 is exact, which covers the standard serial and
audio rates (table below).

When the target is not a fraction with M up to 4,095, `tools/tickgen_model.best_nkm` picks the
closest one (continued fractions); the error is then a fixed ppm, still without jitter
growth: it accumulates only as that ppm times the elapsed time.

### Circuit

The same as the unit timer of the Protocol Block (`src/pe_pblock.v`): a down counter with a
`last` flag, and the carry as a one-clock extension at the end of a period (`xc`), so no
adder follows the compare. At the end of a period the accumulator becomes acc + k or
acc + k - M (carry) and `xc` takes the carry for the next period. Unlike that timer the generator
keeps no M - k register (a version with one took 86 flip-flops and 9,053 um^2; this one 72 and
7,734 um^2, see [Area](#area-and-timing)).

## Interface

| Port | Width | Meaning |
|---|---|---|
| `clear` | 1 | soft reset: stopped (N = 0), k = M = 0, flags cleared |
| `run` | 1 | the hart runs; the generator counts only then, in every clock (the hart timer counts ticks) |
| `wr`, `wsel`, `wdata` | 1, 2, 16 | `wsel` 0: N = `wdata` and start; 1: k = `wdata[11:0]`; 2: M = `wdata[11:0]` |
| `take` | 1 | `twait.f` ends in this clock: one pending tick is used |
| `tick` | 1 | high in the last clock of each period |
| `ready` | 1 | a tick is pending or the generator is stopped |
| `late` | 1 | sticky: a tick came while one was still pending, so one was lost; the grid of ticks does not move |

## Instructions

| Instruction | Encoding | Operation | Flags | Ticks |
|---|---|---|---|---|
| `tfn ra,rb` | `1111 0aaa 0010 1bbb` | N = `{ra, rb}`, start: the first tick ends N clocks after this edge; N = 0 stops | kept | 1 |
| `tfk ra,rb` | `1111 0aaa 0110 1bbb` | k = `{ra[3:0], rb}` | kept | 1 |
| `tfm ra,rb` | `1111 0aaa 1010 1bbb` | M = `{ra[3:0], rb}` | kept | 1 |
| `twait.f` | `0xF0E8` | wait until a tick is pending, use it | kept (like `twait`) | 1, or until the tick |
| `twait.f.nb` | `0xF0E9` | use a pending tick if there is one, never wait | Z = 1: the generator runs and none was pending; else Z = 0, also with a stopped generator | 1 |

`ra` sits in bits 10:8 and `rb` in bits 2:0, where `ldx`/`stx` keep `rd` and `ra`, so
`pe_core` already forms `{r[ins[10:8]], r[ins[2:0]]}` for opcode 0xF. The other words of the
group (`1111 0xxx 1110 1xxx` but 0xF0E8 and 0xF0E9) are reserved and do nothing.

Rules:

- Write k and M before N: they take effect at the next period end (one that comes in the clock of the `tfk` or `tfm` itself still uses the old value). `tfn` starts the
  accumulator at k if the fraction is on at that moment (0 < k < M), else at 0. A change
  while running can leave acc >= M for a few periods (more carries) until it falls below M.
- `tfn` restarts the phase, so a receiver can align the grid to a start edge it saw, and a
  transmitter starts every frame on the grid.
- A stopped generator (N = 0) is always ready, so `twait.f` cannot hang on a generator that
  was never started.
- `late` belongs to the generator. In the chip it is ORed into the hart's existing late flag
  (STATUS byte 3, bit 3 or 7), which already means "the firmware did not keep up".
- Every `tfn` clears a pending tick. With N = 0 the generator stays ready, so nobody can see this until the next start, which clears it again. A tick that ends in its very clock is dropped too. It
  does not set `late`.

### Relation to `tset`, `twait`, `tpre`

The generator is separate from the hart timer. `twait` and `waitp.to` keep using the timer
(periods in units of 2^n ticks, timeouts, `tgeth`/`tgetl`), `twait.f` uses the generator, and
a firmware can use both at once, for example bits on the generator and a frame timeout on the
timer. Two differences in behaviour:

| | `tset P` / `twait` | `tfn` / `twait.f` |
|---|---|---|
| Unit | 2^n ticks of 40 ns | 1 clock of 20 ns, plus k/M |
| Mean period | P x 2^n x 40 ns exactly | (N + k/M) x 20 ns exactly |
| A late wait | ends at once and the next period starts there: the grid moves | ends at once on the pending tick: the grid stays (`test_late_keeps_grid`) |
| Counts while | the hart runs | the hart runs (`run`) |

### Precision seen by a hart

A hart acts only at its own clock edge, every second clock, and `ready` is a register, so
`twait.f` ends 1 or 2 clocks after the tick's edge. The pin edges a firmware makes after
`twait.f` therefore lie within 2 clocks peak to peak of the ideal line (+-1 clock around its
centre), and consecutive edges are N - 1 to N + 2 clocks apart, always even [measured,
`test_rates`]. The mean stays exact. The `.h` pin writes (one clock later, in
the other hart's slot, [isa3.md](isa3.md)) could take the remaining clock: with the tick's phase within the hart's
tick known, a firmware would choose the `.h` form to put each edge on the 20 ns grid
[not built].

### Choosing N, k, M (`python3 tools/tickgen_model.py rates`) [calculated]

| Target | Clocks per period | N + k/M | Error |
|---|---|---|---|
| UART 115,200 bit/s | 434.0278 | 434 + 1/36 | 0 |
| UART 921,600 bit/s | 54.2535 | 54 + 73/288 | 0 |
| UART 9,600 bit/s | 5,208.333 | 5208 + 1/3 | 0 |
| I2S 48 kHz frame | 1,041.667 | 1041 + 2/3 | 0 |
| I2S 44.1 kHz frame | 1,133.787 | 1133 + 347/441 | 0 |
| I2S 48 kHz x 64 BCLK half period | 8.1380 | 8 + 53/384 | 0 |
| I2S 44.1 kHz x 64 BCLK half period | 8.8577 | 8 + 1513/1764 | 0 |
| DMX512 250 kbit/s | 200 | 200 | 0 |
| MIDI 31,250 bit/s | 1,600 | 1600 | 0 |
| USB low speed 1.5 Mbit/s | 33.333 | 33 + 1/3 | 0 |
| E1 2.048 Mbit/s | 24.414 | 24 + 53/128 | 0 |

### Firmware sketch (UART transmitter at 921,600 bit/s on P0)

```
        ldi r2, 0
        ldi r3, 73
        tfk r2, r3          ; k = 73
        ldi r2, 0x01
        ldi r3, 0x20
        tfm r2, r3          ; M = 0x120 = 288
        ldi r2, 0
        ldi r3, 54          ; N = 54
        ldi r4, 0
        high 0
tx:     rxb r0
        tfn r2, r3          ; start the grid
        twait.f             ; the start bit begins on a tick
        low 0
        ldi r1, 8
bit:    twait.f
        shout.lsb r0, 0
        djnz r1, bit
        twait.f
        high 0              ; stop bit
        tfn r4, r4          ; stop the generator until the next byte
        jmp tx
```

Every edge comes one tick after the `twait.f` that precedes it, so all ten edges of a frame are
on the grid (+-1 clock); the bit loop has 54 clocks for three instructions (6 clocks). The stop
bit lasts until the next start edge, at least one period, because `tfn` restarts the grid and
the start bit waits for its first tick. `tfn r4, r4` (N = 0) stops the generator while the hart
waits in `rxb`; without it the ticks of that wait are not taken and set the hart's late flag
(the first chip run of this sketch did: STATUS byte 3 = 0x08). `test_tickgen_chip` runs this
sketch at 921,600 bit/s. The same loop with
`tset 27`/`twait` runs at 54 clocks per bit, -4,672 ppm [measured, control below].

## 0xF allocation

Opcode 0xF as built (`tools/tickgen_model.py`,
`ALLOC_0XF`; `python3 tools/tickgen_model.py alloc` checks all 4,096 words: **no word is
claimed twice** [measured]):

| Instruction | Bits 15..0 | Words | Source |
|---|---|---|---|
| `ljmp t` | `1111 10tt tttt tttt` | 1,024 | built |
| `lcall t` | `1111 11tt tttt tttt` | 1,024 | built |
| `ldx rd,p:[ra]` | `1111 0ddd 0pp0 0rrr` | 256 | built |
| `stx rs,p:[ra]` | `1111 0sss 1pp0 0rrr` | 256 | built |
| `dlyr rd,sel`, `dlyr.cal rd` | `1111 0ddd 0q00 1ccc` | 128 | built; q = 1 with ccc = 1 to 3 is `pelper` |
| `dlyw sel,rs` | `1111 0sss 1000 1ccc` | 64 | built |
| `pbread[.nb] rd,sel` | `1111 0ddd 0nS1 cccc` | 512 | Protocol Block, built ([pblock.md](pblock.md)) |
| `pbwrite[.nb] sel,rs` | `1111 0sss 1nS1 cccc` | 512 | Protocol Block, built |
| `tfn ra,rb` | `1111 0aaa 0010 1bbb` | 64 | tick generator, built |
| `tfk ra,rb` | `1111 0aaa 0110 1bbb` | 64 | tick generator, built |
| `tfm ra,rb` | `1111 0aaa 1010 1bbb` | 64 | tick generator, built |
| `twait.f`, `twait.f.nb` | `1111 0000 1110 100n` | 2 | tick generator, built |
| reserved (tick group) | `1111 0xxx 1110 1xxx`, other 62 | 62 | no-op |
| **free** | `1111 0xxx 1100 1xxx` | 64 | |

By field: `ins[11]` = 1 jumps; with `ins[11]` = 0, `ins[4:3]` = 00 is `ldx`/`stx`, `ins[4]` =
1 the Protocol Block, and `ins[4:3]` = 01 is shared by the delay line (`ins[5]` = 0, `dlyw` only with
`ins[7:5]` = 100) and the tick generator (`ins[5]` = 1). The free 64 words are `ins[7:5]` = 110
with `ins[4:3]` = 01.

The delay line decode covers only its own rows (`dlyw` only with `ins[7:5]` = 100, `dlyr` with `ins[7]` = 0 and `ins[5]` = 0), so the free words do nothing. `tools/tickgen_model.py` has the decoder before the tick generator and the one with it (`int5_decode`, `int6_expect`); `test_alloc_0xf` checks them against the table, and `test_tickgen_chip.test_tick_decode_all` runs all 2,048 words with `ins[11]` = 0 on the chip RTL, reads the operation from the decoder's control signals, and finds it equal to the table for every word [512 `pbread`, 512 `pbwrite`, 256 `ldx`, 256 `stx`, 128 `dlyr`, 64 `dlyw`, 64 each of `tfn`, `tfk`, `tfm`, one each of `twait.f`, `twait.f.nb`, and 126 that do nothing]. No firmware used the tick generator words before they were built (`test/check_asm_compat.py --rev f5f5660`, below).

## Verification

### Tests (`test/test_tickgen.py`, wrapper `test/tb_tickgen.v`, `make -f Makefile.tickgen`)

The wrapper logs the edge of every tick and of every `twait.f` end of a modelled hart (always
waiting, acting at every second edge, like a barrel slot). `tools/tickgen_model.py` holds the
clock-exact model (`TickGen`), the closed form of the tick edges, the hart's end edges, and
the encode/decode/execute functions of the instructions.

| Test | What | Result [measured] |
|---|---|---|
| `test_rates` | eight targets below: tick edges = closed form; periods N or N + 1; M periods = M N + k twice; tick deviation in (-1, 0]; hart ends = model, within 2 clocks peak to peak; `late` = 0 | PASS |
| `test_control_integer_divider` | the same RTL with the fraction off: N = round(P) and N = 2 round(P / 2) (whole 40 ns ticks) | PASS (the errors are the table below) |
| `test_exhaustive_small` | N = 1, 2, 3, 7, every M from 1 to 12, every k from 0 to M + 1: 408 configurations, 3 M + 3 periods each = closed form | PASS |
| `test_lockstep_model` | 30,000 clocks of random writes, takes, `run` and `clear`: `tick`, `ready`, `late` = `TickGen` in every clock | PASS |
| `test_run_restart_stop` | `run` = 0 for 37 clocks moves the later ticks by exactly 37; a new N restarts the phase; N = 0: no tick, ready | PASS |
| `test_late_keeps_grid` | a hart away for 23 clocks: `late` set, the ticks stay on the grid, the later ends are on the grid again; N = 1 with a hart: `late` | PASS |
| `test_alloc_0xf` | allocation check; the decoder without the generator took the tick and free words for `dlyr`/`dlyw`, this one leaves the free words alone; encode/decode/execute | PASS |

7 of 7, 78 s for the generator alone; 7 of 7, 83 s with it in the core [measured].

### Measured periods (`test_rates`)

| Target | N + k/M | Periods measured | Mean over whole M windows | Periods seen | Tick deviation | Hart end deviation (`twait.f`) | Periods between hart ends |
|---|---|---|---|---|---|---|---|
| UART 115,200 | 434 + 1/36 | 200 | 434.027778 (36 periods = 15,625 clocks) | 434, 435 | -0.972 .. 0 | +0.028 .. +2.000 | 434, 436 |
| UART 921,600 | 54 + 73/288 | 576 | 54.253472 (288 = 15,625) | 54, 55 | -0.997 .. 0 | +0.003 .. +2.000 | 54, 56 |
| I2S 48 kHz frame | 1041 + 2/3 | 200 | 1041.666667 (3 = 3,125) | 1041, 1042 | -0.667 .. 0 | +0.333 .. +2.000 | 1040, 1042 |
| I2S 44.1 kHz frame | 1133 + 347/441 | 882 | 1133.786848 (441 = 500,000) | 1133, 1134 | -0.998 .. 0 | +0.005 .. +2.000 | 1132, 1134 |
| DMX512 250 kbit/s | 200 | 200 | 200 | 200 | 0 .. 0 | +2 .. +2 | 200 |
| I2S 48 kHz BCLK half | 8 + 53/384 | 768 | 8.138021 (384 = 3,125) | 8, 9 | -0.997 .. 0 | +0.003 .. +2.000 | 8, 10 |
| I2S 44.1 kHz BCLK half | 8 + 1513/1764 | 3,528 | 8.857710 (1,764 = 15,625) | 8, 9 | -0.999 .. 0 | +0.001 .. +2.000 | 8, 10 |
| USB low speed | 33 + 1/3 | 200 | 33.333333 (3 = 100) | 33, 34 | -0.667 .. 0 | +0.667 .. +2.000 | 32, 34 |

Deviations are in clocks from the ideal line i (N + k/M) after the start edge. Every mean equals
fclk / f exactly (0 ppm).

### Controls

Measurement controls, the same RTL with the fraction off (`test_control_integer_divider`, 200
periods each) [measured]:

| Target | Integer N in clocks | Error | Drift after 200 periods | N in whole 40 ns ticks (what `tset` gives) | Error | Drift |
|---|---|---|---|---|---|---|
| UART 115,200 | 434 | -64.0 ppm | -5.56 clocks | 434 | -64.0 ppm | -5.56 |
| UART 921,600 | 54 | -4,672 ppm | -50.69 | 54 | -4,672 ppm | -50.69 |
| I2S 48 kHz frame | 1042 | +320 ppm | +66.67 | 1042 | +320 ppm | +66.67 |
| I2S 44.1 kHz frame | 1134 | +188 ppm | +42.63 | 1134 | +188 ppm | +42.63 |
| I2S 48 kHz BCLK half | 8 | -16,960 ppm | -27.60 | 8 | -16,960 ppm | -27.60 |
| I2S 44.1 kHz BCLK half | 9 | +16,064 ppm | +28.46 | 8 | -96,832 ppm | -171.54 |
| USB low speed | 33 | -10,000 ppm | -66.67 | 34 | +20,000 ppm | +133.33 |

With the fraction the error is 0 ppm and the deviation stays inside one clock (table above).

RTL controls (`test/controls_tickgen.sh`): copies of `src/pe_tickgen.v` with one rule broken;
the named test must fail. 9 of 9 caught [measured, 8 s with three at a time; again 9 of 9 with
the generator in the core]:

| Control | Change | Test |
|---|---|---|
| `no_carry` | the carry never extends a period | `test_rates` (tick 36 of 115,200 off the closed form) |
| `acc_start_zero` | the accumulator starts at 0 (every carry one period late) | `test_rates` |
| `reload_short` | a period reloads one clock short | `test_rates` |
| `k_equal_m` | k = M counted as a fraction | `test_exhaustive_small` (N = 1, k = M = 1) |
| `counts_stopped` | counts while the hart is stopped | `test_run_restart_stop` |
| `stop_not_ready` | a stopped generator is not ready (`twait.f` would hang) | `test_run_restart_stop` |
| `take_drops_tick` | a take in the clock of a new tick loses it | `test_lockstep_model` (clock 175) |
| `start_keeps_pend` | a start keeps a pending tick | `test_lockstep_model` (clock 1150) |
| `late_never` | `late` never set | `test_late_keeps_grid` |

### Formal

`formal/run_formal_tickgen.sh` with `formal/pe_tickgen_props.sv`. Every input is free (`clear`,
`run`, the writes and their data, `take`); the assumptions are reset in the first clock and
`take` only when `ready` (the core ends `twait.f` only then). Claims:

1. **Every period is N or N + 1 counted clocks**, and exactly N when the fraction was off at the
   start of the period.
2. No tick while stopped (N = 0) or frozen (`run` = 0), none after reset or `clear` until a
   start.
3. `ready` = pending or stopped; a start clears the pending tick; otherwise the pending flag
   is the tick of the clock before or the older pending tick not taken (a take in the clock
   of a new tick keeps the new one); `late` is set by a tick that meets a pending one
   without a take, but not in the clock of a start, and stays until `clear`; the pending
   flag never rises without a tick.
4. After a start with the fraction on and k, M not written, acc < M (every carry decision is
   the exact Bresenham one).
5. (BMC only, N up to 3, k and M up to 5, the hart running, no write after the start) the M-th
   tick after a start ends exactly M N + k counted clocks after it.

Results [measured, `formal/logs/tickgen_20261112_214635/`, 2 min 20 s in all]:

| Check | Result |
|---|---|
| k-induction, depth 4, claims 1 to 4 with the counter invariants | PASS (inductive at step 3), unbounded |
| BMC from reset, 24 clocks, claims 1 to 4 | PASS |
| BMC from reset, 30 clocks, claim 5 | PASS (2 min 10 s) |

Planted bugs, each a trace from reset:

| # | Bug | Step | Fails at |
|---|---|---|---|
| 1 | a period reloads one clock short | 3 | counter invariant |
| 2 | `last` one clock early | 3 | claim 1 (period N with the fraction off) |
| 3 | ticks while frozen | 2 | claim 2 |
| 4 | counts while the hart is stopped | 3 | counter invariant (counted clocks) |
| 5 | `late` never set | 4 | claim 3 |
| 6 | a start keeps a pending tick | 4 | claim 3 |
| 7 | a take in the clock of a tick loses it | 4 | claim 3 |
| 8 | a stopped generator is not ready | 1 | claim 3 |
| 9 | the accumulator never subtracts M | 5 | claim 4 |
| 10 | the carry never extends a period | 5 | claim 5 |
| 11 | the accumulator starts at 0 | 5 | claim 5 |

11 of 11 caught. With the generator in the core the same script passes again (`TG_ALL PASS`, k-induction
inductive at step 3, BMC 24 and 30, 11 of 11 caught; `formal/logs/tickgen_20261114_144659/`)
[measured]. The first run of the script showed two gaps that are fixed above: bug 7
survived the first form of claim 3 (it only covered a tick without a take), and two bugs whose
text contains `||` were split by the list's `|` separator (the list now uses `@`). Claim 5 was
first written with a multiplication, too slow for the solver (step 23 after 6 minutes); it
now sums N per tick. Not covered by the proof: the closed form for all N, k, M (simulation:
408 small configurations exhaustively and eight real rates).

## Area and timing

Methods: Yosys 0.9 with the `area.sh` recipe on the module alone; flat
synthesis and OpenSTA in the LibreLane container, slow corner 1.08 V 125 C, no wiring, 20 ns,
4 ns input and output delay:

| | `pe_tickgen` | Integer-only copy (fraction off) |
|---|---|---|
| Yosys 0.9, IHP typ | **7,734 um^2, 72 flip-flops** [measured] | 3,488 um^2, 36 [measured] |
| Flat, container | 7,942 um^2 [measured] | 3,499 um^2 [measured] |
| Slow, register to register | 4.12 ns [measured] | 1.82 ns |
| Input (`wr`) to a flip-flop, after 4 ns | 5.42 ns | |
| Flip-flop to `tick` | 1.40 ns | |

The fraction (k, M, the accumulator, its adder and subtractor, the carry clock) costs 4,246 um^2
per hart [calculated from the two measurements]. Four harts: 30,936 um^2 [calculated]. The first
version with an M - k register measured 9,053 um^2 and 86 flip-flops (3.57 ns).

<a id="in-the-chip-branch-int6_tick"></a>

### In the chip

The whole chip, Yosys 0.9 with the IHP typical library, hierarchy kept (`synth`, `dfflibmap`,
`abc -liberty`, `stat -liberty`; the SRAM macros are black boxes and not counted) [measured]:

| Design | Cell area | Difference to `f5f5660` |
|---|---|---|
| without generators, `f5f5660` | 346,174 um^2 | |
| one generator per hart (four) | **377,449 um^2** | **+31,276 um^2 (+9.0 %)** |
| the same with the generator of hart 1 of each core removed (two) | 361,558 um^2 | +15,384 um^2 (+4.4 %) |

Each `pe_tickgen` is 7,848 um^2 with 72 flip-flops in the chip; `pe_core`'s own logic is
29,682 um^2 against 29,843 um^2 in `f5f5660` (the narrower delay line decode and the new rows
together are 161 um^2 smaller). The four generators add 2.6 percentage points of the 8x4 core
area (1,208,173 um^2, `docs/capture.md`) before the buffers the flow adds [calculated]; the
final layout, with the generators and the Protocol Blocks, has an instance utilization of 80.6 %
([evidence](../evidence/physical_rc1_02469ed2_20261209)) [measured].

<a id="integration-int6"></a>

## In the core and the tools

| Item | Built |
|---|---|
| Core | `u_tg0`, `u_tg1` in `pe_core` (one per hart). Decode: opcode 0xF, `ins[11]` = 0, `ins[5:3]` = 101. `wr` = `exec` of the owning hart and `ins[7:6]` != 11, `wsel` = `ins[7:6]`, `wdata` = `{rd_val, rs_val}`; `twait.f` (`ins[7:6]` = 11, `ins[10:8]` = 0, `ins[2:1]` = 0, `ins[0]` = 0): `pc_d = pc_q` while not `ready`, `take` = `exec` and `ready`; `twait.f.nb` (`ins[0]` = 1): `take` = `exec` and `ready`, Z = not `ready`. `run` = the hart's run bit as the debug unit passes it (`go`: run and not at a breakpoint, or a debug step) and not halted; `clear` = soft reset. A debug step is a whole tick; a start or stop by CTRL and the clear of a breakpoint take effect in the clock they land in, so they can start or stop the count in the other hart's clock (0 or 1 clock of phase, [debug.md](debug.md)). The delay line decode is narrowed to its own rows ([0xF allocation](#0xf-allocation)) |
| Host | `late` ORed into the hart's late flag (STATUS byte 3 bits 3, 7; STATUS2 for harts 2, 3), also in `host/pehost/pins_mock.py`. No new command |
| Assembler | `tfn`, `tfk`, `tfm`, `twait.f`, `twait.f.nb` in `tools/peasm.py`. The assembler of `f5f5660` took `twait.f` for `twait` (it ignored the suffix). `test/check_asm_compat.py --rev f5f5660`: 145 files, 32,857 words, all the same [measured] |
| ISS (`tools/peiss`) | `Machine.tg`, one `TickGen` per hart, stepped every clock; rows `tfn`, `tfk`, `tfm`, `twait.f`, `twait.f.nb` (group `tick`); the random programs use them with `tick=True` |
| Tests | `test/test_tickgen_chip.py` and two lockstep tests, below |
| Formal | the generator's state is hart 0's state in the isolation proof and is claimed in the power-on proof, below |

### Results in the chip [measured, RTL, Icarus]

| Test | Result |
|---|---|
| `test_tick_square_waves` | hart 0 at 54 + 73/288 (921,600 bit/s) on P1, 320 edges: offsets from the closed form 2 neighbouring values, spans of 288 ticks 15,624 or 15,626 clocks (M N + k = 15,625), edge gaps 54 or 56. Hart 3 at 8 + 53/384 (I2S 48 kHz BCLK half) on P2 at the same time, 400 edges: 2 neighbouring offsets, spans of 384 ticks 3,124 or 3,126 (M N + k = 3,125), gaps 8 or 10 |
| `test_tick_uart_921600` | the sketch above, bytes 0x55, 0xA3, 0x0F: every edge of a frame at 2 neighbouring offsets from its grid, the bytes decode at the middle of the ideal bits |
| `test_tick_decode` | 32 `tfn`, 16 `tfk` and 16 `tfm` words on several register pairs, reserved words, the free words and `twait.f.nb`: r0 to r7 and the eight delay line registers unchanged; `dlyw`, `dlyr`, `dlyr.cal` still work |
| `test_tick_decode_all` | all 2,048 words with `ins[11]` = 0: the decoder's operation equals the table for every word |
| `test_tick_late_reset_stop` | untaken ticks set the late flag; soft reset clears it and stops the generator; a halted hart's generator and one whose run bit is clear keep their count |
| `test_iss_diff` `test_iss_random_tick` | 30 seeds, 42,206 clocks: RTL and model equal in every clock (both generators, nine registers each), every `tick` coverage goal hit (all five rows, the `twait.f` stall, both outcomes of `twait.f.nb`) |
| `test_iss_chip` `test_iss_chip_random_tick` | 15 seeds, 55,986 clocks, four harts and four generators |

The offsets are the hart's 1 or 2 clocks after the tick's edge ([Precision](#precision-seen-by-a-hart)); M ticks
span M N + k clocks to within one clock, so the mean rate is exact. Integration controls in
`test/controls.sh` (entries `r7_`), each caught [measured, 9 of 9]:

| Control | Change | Caught by |
|---|---|---|
| `r7_dly_decode_wide` | the delay line decode by `ins[7]` alone again (`f5f5660`) | `test_tick_decode` |
| `r7_no_stall` | `twait.f` never holds the PC | `test_tick_square_waves` |
| `r7_late_not_ored` | the generator's late flag not ORed into the hart's | `test_tick_late_reset_stop` |
| `r7_run_ignores_halt` | hart 0's generator counts while the hart is halted | `test_tick_late_reset_stop` |
| `r7_no_clear` | soft reset does not clear the generator | `test_tick_late_reset_stop` |
| `r7_wsel_swapped` | the two select bits reversed (`tfk` and `tfm` swapped) | `test_tick_square_waves` |
| `r7_wdata_swapped` | `{rs, rd}` instead of `{rd, rs}` | `test_tick_square_waves` |
| `r7_take_other_slot` | hart 1's generator takes in hart 0's clock | `test_tick_square_waves` |
| `r7_nb_z_inverted` | `twait.f.nb` sets Z the other way | `test_iss_random_tick` |

### Formal in the chip

- Hart isolation (`formal/run_formal_iso.sh`, two copies of `pe_core`): the nine registers of
  hart 0's generator (exposed under `FORMAL` as `dbg_h0_tg`) are claimed equal in both copies,
  next to the other hart-0 state. `ISO_ALL PASS` [measured, `formal/logs/iso_20261114_143641/`,
  34 min]: k-induction inductive at step 3, PDR 26 s, BMC 12, the reachability control
  diverges, 9 of 9 planted bugs caught by the induction step, four of them on the generator
  (`wr` and `take` of `u_tg0` without `!slot`, hart 0's `twait.f` reading hart 1's `ready`,
  `u_tg0` stopped by the halt of the hart that owns the clock).
- Power-on and stopped harts (`formal/run_formal_por.sh`, the whole chip): claims TICK. Before
  START all four generators hold their reset values; the generator of a hart that could not run
  in a clock (run bit 0 or halted) keeps its state across it; after a soft reset all four hold
  their reset values. `POR_ALL PASS` [measured, `formal/logs/por_20261114_143729/`, 61 min]:
  k-induction 25 s, PDR 46 s, BMC 12, the reachability control, 27 of 27 planted bugs caught,
  four of them new (a generator that counts while its hart is halted and a write without `exec`:
  traces of 43 clocks from reset; a soft reset that does not clear the generators: the induction
  step; a pending tick after reset: BMC at clock 3).
- The same two proofs on a later RTL (RTL revision 0x05, with the debug unit and the SRAM
  self test): `ISO_ALL PASS` [measured,
  `formal/logs/iso_20261114_230257/`] and `POR_ALL PASS` [measured,
  `formal/logs/por_20261114_230257/`]. The TICK claim now also lets a generator move in the
  second clock of a debug step (`step2` of `pe_dbg`), which the earlier claim did not know.
  The two runs above are of the RTL without them (`formal/logs/README.md`).

## Protocol firmware on the generator (2026-11-18) [measured, RTL, Icarus 11]

Besides the 921,600 bit/s UART sketch of `test_tick_uart_921600`, two protocol firmwares were
rewritten onto the generator; each is a copy of the whole-tick firmware with the timer setup
and the waits replaced, so the original and its evidence stay as they were:

| Firmware | What runs on the generator | Result | Before (whole ticks) |
|---|---|---|---|
| `firmware/spdif_frac.pe` ([spdif.md](spdif.md#exact-rates-with-the-tick-generator-firmwarespdif_fracpe)) | cell of hart 0 (N + k/M of 128 fs), byte of hart 1 (16 fs) | 32, 44.1 and 48 kHz decode (412, 260, 284 frames, block starts, parity, channel status at 32 kHz), fit of every edge 32,000.000 / 44,100.000 / 48,000.000 Hz (0.00, -0.01, -0.00 ppm), edges within 2 clocks peak to peak, late flags clear | 32,552.1 Hz (+1.73 %) at the default cell; 44.1 and 48 kHz not reachable (a 4-tick cell made hart 1 late) |
| `firmware/i2s_frac.pe` ([i2s.md](i2s.md#exact-rates-with-the-tick-generator-firmwarei2s_fracpe)) | SCK half period of the transmitter (4 SLOT fs) | 48, 44.1 and 32 kHz with 32 SCK per frame: 159 words right each, UM11732 Table 3 at every edge, fit of the WS falls -0.54, -0.37, -0.15 ppm over 80 frames, SCK edges within 2 clocks peak to peak | nearest HALF: 48,828.1 (+1.73 %), 43,402.8 (-1.58 %), 32,552.1 Hz (+1.73 %) |

The edges of both lie within 2 clocks peak to peak of the ideal line, the precision this page
gives for any pin write after `twait.f`. The `.h` writes of docs/isa3.md could take that to one
clock; neither firmware does it.

## Limits

- The chip test numbers are from RTL simulation and the formal proofs, not from a gate-level
  run. The final layout includes the generators ([In the chip](#in-the-chip)).
- The hart sees a tick 1 or 2 clocks late (the register and the barrel slot): edges are +-1 clock
  around the ideal line, not on it. The generator's own `tick` is on the 20 ns grid with
  deviation in (-1, 0].
- N is at most 65,535 clocks (763 Hz); slower rates count several ticks in a loop.
- `ready` is an input to the PC hold of `pe_core` (`twait.f`). The timing figures in
  [Area and timing](#area-and-timing) are for the generator alone.
- Rates whose fraction needs M > 4,095 get the best fraction below that, with a constant ppm error.

## How it got here

The steps are in [revisions.md](revisions.md).

- The generator and the instruction model were built and checked on their own, then connected to `pe_core.v` of `f5f5660`. That step left `src/project.v`, `src/pe_hostif.v` and `RTL_REV` unchanged.
- The decoder of `f5f5660` took the whole `ins[4:3]` = 01 group for the delay line and chose by `ins[7]` alone: there `tfn` and `tfk` were `dlyr` (into `ra`), and `tfm`, `twait.f`, `twait.f.nb`, the reserved and the free words were `dlyw`.
- An older proposal in `RTL_NEXT.md` 2.4 put the Protocol Block configuration at `1111 0sss 0001 cccc` / `1111 0ddd 1001 cccc`; the `pbread`/`pbwrite` rows above replaced it.

<a id="sharing-with-the-sus-fractional-divider"></a>

### Sharing a divider with the Protocol Block

This study was made before the Protocol Block (then called SU) was in the chip. The block has the same unit timer with its own k and M. Measured on `pe_pblock.v` of that time with the same methods: 44,450 um^2 flat; with its fraction tied off 40,764 um^2, so its
fraction datapath (accumulator, M - k, carry) is **3,686 um^2 and 27 flip-flops** [measured].
Options:

| Option | Saving [calculated / estimate] | Cost |
|---|---|---|
| The SU takes its unit tick from its owner hart's generator (a `restart` input to `pe_tickgen` from the SU's frame start, and the SU's `utick` = the generator's `tick`) | the SU's fraction 3,686 um^2 plus its `DIVK`/`DIVM`/`DIVH` registers (24 flip-flops, about 1,200 um^2) [estimate]: about 4,900 um^2 per SU, 9,800 with one SU per core | the owner hart cannot use `twait.f` for something else while the SU runs; SU register map changes (`DIVK`..`DIVH` move to `tfk`/`tfm`) |
| One generator per core instead of per hart, owned by one hart as the SU is | 15,892 um^2 (two of four) [measured, chip synthesis above] | only one hart per core has `twait.f` |
| The fraction off (integer N only) | 4,246 um^2 per generator [calculated] | loses the zero mean error, the point of R7: rejected |
| Keep both | 0 | |

Decision: one generator per hart, as built. The Protocol Block keeps its own divider. One generator per core would save 15,892 um^2
but take `twait.f` from harts 1 and 3, which the chip test uses (hart 3 makes the I2S BCLK while
hart 0 sends UART) and which a firmware needs when a transmitter and a receiver run on the two
harts of one core. Integer-only generators break the zero mean error. If the layout with the
generators does not close, the per-core variant is the measured fallback (synthesized above
with `u_tg1` replaced by a stub that is always ready). The definition and the circuit of the two are the same; the SU's
`test_fraction` checks that definition on the SU side.
