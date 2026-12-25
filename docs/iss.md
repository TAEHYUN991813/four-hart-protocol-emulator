# Reference model and differential test

`tools/peiss/` is an instruction set simulator (ISS) of the core, written from
`docs/architecture.md` and the encodings of `tools/peasm.py`. `test/test_iss_diff.py` runs
random programs on the RTL and on the model at the same time and compares the whole
architectural state at every clock edge (lockstep). Functional coverage decides when the
random testing is done, and deliberately broken copies of the RTL (and one broken model)
show that the comparison catches errors.

| File | Role |
|---|---|
| `tools/peiss/isa.py` | Decode table and the meaning of every instruction |
| `tools/peiss/machine.py` | Clock-level machine: two harts, synchronizers, FIFOs, memories, pins |
| `tools/peiss/gen.py` | Random programs that always halt; `python3 -m peiss.gen --check N` |
| `tools/peiss/env.py` | Stimulus for runs of the model alone |
| `tools/peiss/cov.py` | Coverage bins and goals |
| `test/test_iss_diff.py` | cocotb: random lockstep test, `uart.pe` and `crc.pe` in lockstep |
| `test/iss_mutants.py` | Control runs: mutated RTL copies in a temporary folder, one wrong model |

## Model

### Time

The model steps once per rising clock edge, as the RTL does. Hart 0 owns the first edge
after a soft reset and the harts then alternate, so each hart gets one tick (two clocks)
per instruction. Everything an instruction reads is the state before the edge; its
results are visible from the next edge on, so a store by one hart is seen by a load of the
other hart one clock later ("visible to a load of either hart in the next tick"). Protocol
pins and `ui[7:3]` pass two synchronizer flip-flops, so an instruction at edge k sees the
level the pin had between edges k - 3 and k - 2.

The program memory has 1024 words in two segments of 512: the model's
PC and return address have 10 bits, the next word and the near branches, `djnz` and
`jtab` stay in the segment of the PC (`isa._seg`), and the rows `ljmp`, `lcall`, `ldx` and
`stx` (opcode 0xF) are in the decode table. The model holds the whole 1 KB of the core's
shared SRAM (`Machine.shm`; `dmem` and `fb` are its two zero-filled windows), and a `stx`
into pages 2 and 3 follows the frame buffer rule. The generator (`gen.py`) puts hart 1 at
`.org 512` in one seed of three, places some subroutines and `ljmp` blocks in the other
segment and uses `ldx`/`stx` on random bytes; the test bench fills the rest of the SRAM
first, as it has no reset.

The chip has two cores. `peiss.Chip` steps two `Machine`s (one per
core, each with its program, shared SRAM and host FIFOs) on the same edges and adds what
they share: the pads (the wired AND of four harts, one set of pad registers), the general
outputs and the launcher reference (a write of core 0 wins in the same clock), the
synchronizers, and two peer FIFOs for `rxp`/`txp` (the rows of the host FIFO instructions with
bit 2 set): each core sees the counts from before the edge and the other core's push of
the same edge lands after both executed, as in `pe_fifo`. `test/test_iss_chip.py` runs it in
lockstep with the RTL: two random programs per seed (`gen.generate(..., peer=True)` adds
`rxp.nb`/`txp.nb` and short loops of `gpo` and `pelsel` writes, so that both cores write
them in one clock; both programs share the pin roles), the host feeding and reading both
cores' FIFOs over SPI, and every edge compares all four harts, both register files, the
pads, the shared registers, the six FIFO counts, the synchronizers and the bus.

The model has the eight delay line registers of [dly.md](dly.md)
(`Machine.dly`, one set for both cores in `Chip`) and the rows `dlyw`, `dlyr` and
`dlyr.cal`: a write lands at the end of its edge, a read of the same edge sees the old
byte, core 0's write of a register wins over core 1's in the same clock, a soft reset
clears them, and `dlyr.cal` reads the constant `Machine.dly_cal` (`0x99`: in range, 25 taps
per clock, the value of the RTL simulation at 770 ps per tap). The model has no delay: it
keeps the registers only, so the programs of the lockstep write them with the enable bit 0
(`gen.py` `b_dly`, in two-core programs only; the programs for one core are the same text
as before, and the three rows stay unreached in `test_iss_diff`, like `rxp` and `txp`).
`test_iss_chip` compares the registers in every clock and fails unless both cores write
one register in the same clock with the default seeds. The row `pelper` (v4) reads a byte of
`Machine.pel_per`: the model has no launcher, so `test_iss_chip` sets it from the RTL's
estimate before every edge, and compares the read and its timing, not the estimate.

The data memory and the frame buffer are one SRAM per core
(`src/pe_shm.v`): a load reads it at the edge that ends its cycle and its byte reaches the
register at the next edge, in the other hart's cycle. The model keeps that byte in
`Machine.late` for one edge and writes it after the other hart's instruction, so the
register file matches the RTL at every edge; the loading hart cannot see the difference
(its next instruction is two clocks away). The model has no host or line-unit access to
the SRAM, so it has no steals: the differential test checks that the RTL's sticky steal
flag stayed 0 in every seed.

Each hart has the fractional tick generator of [tickgen.md](tickgen.md):
`Machine.tg` holds one `tickgen_model.TickGen` per hart (the clock-exact model the generator's own
tests compare with the RTL), stepped at every edge with `run` = the hart's run bit and not halted,
and with the write or take of the hart's instruction of that edge; the rows are `tfn`, `tfk`,
`tfm`, `twait.f` and `twait.f.nb` (group `tick`). `Machine.set_tg_state` and `tg_state` let the
differential tests inject the RTL's generator state at the start of a seed and compare all nine
registers of both generators (four in `test_iss_chip`) at every edge. The random programs use
the rows only when asked (`gen.generate(..., tick=True)`: `test_iss_random_tick`,
`test_iss_chip_random_tick`), so the programs of the other seeds are the same text as before.

A stalled instruction (`twait`, `twait.f`, `waitp`, `waitp2`, `rxb`, `txb`, `rxwait`) changes nothing except the
timer and the tick generator, which count in every tick the hart runs, stalled or not. The model is exact to the
clock: stalls, the timer, FIFO handshakes with the host and the pin bus all match the RTL
edge by edge, which is how they are compared.

### State

Per hart: r0 to r7, PC (9 bits), return address, Z, C, halted, late, timer, period, timer
frozen, CRC, polynomial, timer prescale and the tick count inside a timer unit, the hart's
own pin outputs and output enables. Shared: data memory (128 bytes) and frame buffer (128
bytes) as plain memory, input and output FIFO (4 bytes each), general outputs, the
launcher's reference pin and polarity, the two synchronizer stages of the protocol pins
and of `ui[7:3]`. The pads are the wired AND of the two harts' drives (`docs/dual_role.md`):
enabled when either hart enables a pin, low when either drives it low. The external bus is the one of `test/tb.v`: a pin the
chip drives shows the chip's level, else the level the test drives, else the pull-up (1).

### Instructions

Each row of the decode table holds the name, mask, match, operand fields, the semantic
function and the assembly format. Only words the assembler can emit decode; anything else
raises `IllegalInstruction`. A semantic function either completes the instruction or
returns a stall cause, and must not change state when it stalls.

| Instruction | Meaning in the model | Source |
|---|---|---|
| `ldi rd,imm` | rd = imm; flags kept | doc table; flags: choice 1 |
| `addi rd,imm` | rd = rd + imm; Z = result 0, C = carry out | `test.py` "addi r0, 100 ; 44 with carry" then `jnc` |
| `cmpi rd,imm` | flags of rd - imm; C = borrow (rd < imm) | `i2c_master_gen.pe` "cmpi r0, 3 / jnc other ; 3 and up" |
| `add`, `sub rd,rs` | rd = rd +/- rs; Z; C = carry / borrow | `autobaud.pe` add then `jnc`; borrow as `cmp` |
| `mov and or xor rd,rs` | result to rd; Z = result 0; C kept | choice 2 |
| `shl`, `shr rd` | shift by one; C = the bit shifted out; Z = result 0 | `spi_master_gen.pe` "shl r7 ; C = FILL", "shr r0 ; C = CPHA"; `i2c_target.pe` "shr r3 ; Z: address matches" |
| `cmp ra,rb` / `test ra,rb` | flags of ra - rb / of ra & rb, no write; `test` keeps C | doc "flags only"; C of test: choice 2 |
| `jmp jz jnz jc jnc addr` | branch (taken when the flag condition holds) to a 9-bit target | doc, "Memory choice" (9-bit PC) |
| `call addr` / `ret` | return address = next word, one level / PC = return address | doc "one level of call" |
| `djnz rd,addr` | rd = rd - 1; branch if the new rd is not 0; flags kept | doc; flags: choice 1 |
| `low high pin` | drive 0 / 1, output enable on | doc |
| `rel pin` | output enable off and the output bit cleared | choice 3 |
| `shout[.lsb][.od] rd,pin` | bit = rd[7] (or rd[0]); rd rotated left (right); push-pull: out = bit, enable on; `.od`: out = 0, enable = !bit | doc "rotating rd"; `.od` = open drain |
| `shin[.lsb] rd,pin` | rd = rd << 1 \| pin (or pin << 7 \| rd >> 1); Z = pin is low | doc |
| `rdp wrp woe gpo gpi r` | rd = pins / out = r / enables = r / gpo = r[5:0] / rd = ui[7:3] | doc "whole-port access" |
| `tset imm`, `tsetr ra,rb` | timer = period = imm (12 bits) or {ra, rb}; unfreeze | doc; unfreeze after `tsetr`: `autobaud.pe` |
| `twait` | wait until the timer is 1 or less, then reload the period; 0 means late (sticky flag) | doc "Timing", derived below |
| `tgeth`, `tgetl rd` | high / low byte of the count, before this tick's decrement | doc; `autobaud.pe` (0xFFFF - count = ticks) |
| `waitp[.to][.frz] pin,lvl` | stall until the pin is lvl; `.to`: give up with Z=1 when the timer is 1 or less, Z=0 on a match; `.frz`: freeze the timer on the match | doc; Z=0 on a match: `autobaud.pe` "waitp.to RX, 0 / jz idle2" |
| `waitp2[.to][.frz] pa,la,pb,lb` | stall until pin pa is la or pin pb is lb; C = 1 when pb is lb as it ends, C = 0 when only pa is, or on a timeout; `.to` and `.frz` as `waitp` ([revisions](verification.md#revisions)) | doc (`docs/architecture.md`) |
| `rxb[.nb] rd`, `txb[.nb] rs` | move a byte, Z=0; FIFO empty / full: stall, or with `.nb` Z=1 | doc; Z=0 for the blocking form: choice 4 |
| `ld`, `st` | the address map of the doc (data memory, frame buffer); a frame buffer store is dropped while the capture or the Ethernet blocks own it | doc "Load/store address space" |
| `crc[.lsb] rd,n`, `crcset`, `crcpoly`, `crcgh`, `crcgl` | n bits of rd MSB or LSB first through the 16-bit register | doc "CRC" |
| `halt` | the hart stops; its PC stays on the `halt` | `test.py` checks STATUS PC = the halt label |
| `nop`, `pelsel pin,pol`, `capoff`, `rxwait`, `rxbytes rd` | as the doc, with idle capture and Ethernet: `rxwait` Z=1 at once, `rxbytes` reads the length (0); `pelsel.oe` (v2, bit 4) decodes as `pelsel`, and with the launcher not modeled the mode bit changes nothing | doc |
| `capon`, `rxarm`, `txframe`, `plaunch`, `plaunchr` | not modeled: raise `NotModeled` | scope |

The timer rule comes from the doc sentence "each `twait` ends exactly P ticks after the
previous one": with the count read in each tick and then decremented, `tset P` in tick t
loads P, and the `twait` in tick t + P reads P - (P - 1) = 1. So a period has ended when
the count is 1 or less, and a count of 0 means it ended at least one tick earlier: the
`twait` is late, as the doc says, exactly when the code between two `twait`s takes P ticks
or more. `waitp.to` uses the same "timer has ended" test.

Choices where the documents say nothing (all agree with the RTL, which the lockstep test
checks):

1. `ldi`, `djnz`, `tget*`, `ld`, the pin instructions other than `shin`, and the CRC
   instructions keep Z and C.
2. Every ALU result sets Z (`mov` too); `and`, `or`, `xor`, `mov` and `test` keep C.
3. `rel` clears the output bit as well as the enable: the assembler encodes it as the
   open-drain form of `high`, and an open-drain write always leaves the output bit 0.
4. A blocking `rxb`/`txb` also sets Z=0 when it moves the byte.
5. The timer counts only in ticks the hart runs (run bit set, not halted), including the
   tick of a `halt` and the tick in which `waitp.frz` matches.
6. When the pin matches in the same tick the timer ends, `waitp.to` takes the match.
7. Soft reset clears PCs (hart 1 to START1), return addresses, flags, halted, late, timer,
   period, freeze, CRC, polynomial, pin outputs and enables, general outputs, the launcher
   reference and both FIFOs; r0 to r7, the data memory and the frame buffer keep their
   contents. No instruction runs in the soft reset cycle.
8. A host byte offered to a full input FIFO is dropped; a pop and a push in the same clock
   both see the FIFO as it was before the clock.

### Scope and limits

- Not modeled: the capture block, the Ethernet transmitter and receiver, and the
  predictive launcher. `capon`, `rxarm`, `txframe`, `plaunch` and `plaunchr` raise
  `NotModeled`; `capoff`, `rxwait`, `rxbytes` and `pelsel` are modeled with those blocks idle.
  The two firmware files that use them (`net.pe`, `spi_device_pel.pe`) cannot run in the
  model.
- The host SPI protocol is not modeled. The model takes host events where they meet the
  core: the run bits and soft reset of CTRL, a byte offered to the input FIFO, a pop of the
  output FIFO. In the lockstep test these come from the RTL's host block, so the model
  alone cannot predict when a host byte arrives; `env.py` replaces the host by fixed rates.
- Program memory is a plain array. The SRAM prefetch of the RTL is invisible by design
  (docs "Memory choice"), and the lockstep test shows it: every hart executes the word at
  its PC in the right clock, also after a pause of the run bits and after a soft reset.
- The test bench loads most programs straight into the SRAM model (backdoor) to save
  simulation time; the first seed and every 20th use PROG_W over SPI, and the firmware
  tests always do.

## Random programs

`gen.generate(seed)` builds assembly text for one or both harts (two thirds of the seeds
run both) from blocks: straight runs of random instructions, forward conditional skips,
`djnz` loops (some with 256 passes, some nested, some with a `twait` per pass), timer
blocks with one to three `twait`s, `waitp.to` and `waitp.frz` blocks, calls of
subroutines placed after the `halt`, operand pairs at the flag corners (equal, sum 256,
0x80, 0, 1) and polling loops of `rxb.nb`, `txb.nb` and the shared "hot" bytes. Values come
half from {0, 1, 2, 0x7F, 0x80, 0x81, 0xFE, 0xFF} and half at random. Addresses of
`ld`/`st` lean towards four hot bytes, so the two harts meet on them, and towards the
edges of the address map regions (15 % of absolute, 30 % of register addresses).

Every program ends:

- Control flow only goes forward, except a `djnz` back to its own label with a counter
  the loop body never writes. Subroutines hold no `call` and end in `ret`.
- Every `twait` and `waitp.to` follows a `tset` or `tsetr` of at most 40 ticks in the same
  block, with no `tset`, `tsetr` or `.frz` in between.
- The pins are split per seed into chip pins and test pins. `low`, `high`, `rel`, `shout`
  and `woe` only touch chip pins; `waitp` without `.to` only waits on test pins, which
  the test toggles all the time. `rxb` and `txb` end because the host keeps sending and
  reading.

`python3 -m peiss.gen --check 1000` (from `tools/`) runs 1000 seeds in the model alone:
all halt, 499 clocks on average and 6,532 at most, in 2.4 s.

## Differential test

At every rising clock edge the test reads the RTL after the edge and the model steps once
with the inputs the RTL saw before it. Compared at every edge:

- for both harts: PC, return address, Z, C, halted, late, timer, period, frozen, CRC,
  polynomial, timer prescale and unit count (`psc`, `pre`), r0 to r7 (`u_core.u_hart0/1`,
  `u_core.u_rf.flat`), and the hart's own pin outputs and enables (`u_core.out0_q`,
  `oe0_q`, `out1_q`, `oe1_q`)
- the slot (which hart owns the next edge), pin outputs and enables (`uio_out`, `uio_oe`),
  general outputs, the launcher reference, both FIFO counts, both synchronizer outputs and
  the pin bus of `tb.v`
- the data memory and the frame buffer, words 0 to 63 and 256 to 319 of the shared SRAM
  model (`u_shm.u_sram.u_sram.i_SRAM_1P_behavioral_bm_bist.memory`; in earlier revisions,
  `u_data.flat` and `u_capture.u_mem.flat`): the stored byte after every store of the
  model, all 256 bytes after a store only the RTL made, and all at the end of the seed,
  with the steal flag (`steal_s`) 0
- the byte at the head of the output FIFO at every host pop; at the end, the bytes the
  host received over MISO must be the bytes the model's FIFO gave, in order.

Inputs taken from the RTL at every edge: CTRL run bits and soft reset (`u_host.run`,
`u_host.soft_rst`), a byte the host SPI offers to the input FIFO (`u_host.byte_valid` in
the FIFO_W state with `u_host.rx_byte`), a host pop (`out_pop`), and the levels the test
drives (`ext_out`, `ext_oe`, `ui_in`). At the start of each seed the model takes the RTL
state as it stands with both harts stopped (memories, registers, synchronizers), so seeds
can follow each other without a hard reset.

**RTL only.** The test reads internal signals by name, as `test_spi.py` does for the slot,
so it is skipped with `GATES=yes`. The comparison of the core at gate level is the job of
the equivalence check in `formal/`.

Per seed the host task, over the real SPI link, offers bursts of one to four bytes (some
into a full FIFO), reads the output FIFO when `uo[1]` says it holds data (one byte, or the
STATUS count), stops the harts for up to 300 clocks and lets them run again (3 % of its
actions), and soft resets the running harts once (1.5 %). The test toggles each test pin
with a per-seed probability (1 to 20 % per clock) and `ui[7:3]` now and then.

Run (from `test/`, in a Python environment with `test/requirements.txt` installed):

```sh
make COCOTB_TEST_MODULES=test_iss_diff FST=-none ISS_SEEDS=0-199          # random seeds
make COCOTB_TEST_MODULES=test_iss_diff FST=-none ISS_SEEDS=0-0 ISS_COV_GOAL=1   # until covered
make COCOTB_TEST_MODULES=test_iss_diff FST=-none COCOTB_TESTCASE=test_iss_firmware_uart
python3 iss_mutants.py --seeds 0-79 --jobs 3                                # controls
```

`ISS_OUT` (default `sim_build/iss`) receives `summary_<first>_<last>.json` with the coverage
counts and, on a mismatch, `fail_seed<N>.txt` with the differing fields, the last 48
instructions of the model and the program. For parallel runs give each its own
`SIM_BUILD` and `COCOTB_RESULTS_FILE`.

## Coverage

`cov.py` counts, for every instruction the model runs in the lockstep test:

- every instruction of the decode table except the five not modeled (64 rows, with each
  suffix form such as `shout.lsb.od` or `waitp.to.frz` its own row)
- the flag results each flag-writing instruction can give: all four (Z, C) pairs for
  `add`, `addi`, `shl`, `shr`; three for `sub`, `cmp`, `cmpi` (equal operands never
  borrow, so Z=1 with C=1 cannot happen); Z = 0 and 1 for those that keep C (`mov`, `and`,
  `or`, `xor`, `test`, `shin`, `.nb` FIFO forms, `waitp.to`); Z = 0 for blocking `rxb` and
  `txb`, Z = 1 for `rxwait` (no frame without the receiver)
- taken and not taken for `jz`, `jnz`, `jc`, `jnc`, `djnz`
- each stall cause (`twait`, `waitp`, `rxb`, `txb`); `twait` late, on time at once, on time
  after a stall; `waitp.to` ending by a match and by the timer after stalling; `.frz`
  matches; `tset 0`, `tset 1`, `tsetr`; timer reads while counting and while frozen
- `crc` and `crc.lsb` with every bit count 1 to 8
- `ld` and `st`, absolute and register address, in each region they can reach, and each
  at the edges of the regions: 0x00, 0x1F, 0x20, 0x7F (last absolute address), 0x9F, 0xA0,
  0xFF
- push-pull, open-drain release and open-drain drive low
- host bytes taken and dropped at a full FIFO, a pause of the run bits, a soft reset while
  running (these two counted by the bench)
- two harts: a store by one and a load of the same byte by the other in the next clock
  (and load then store, store then store), `txb` by both in neighbouring clocks, the same
  for `rxb`, pin writes and CRC instructions, one hart stalled while the other completes,
  both stalled, a `call` while the other hart is inside a subroutine.

The goal is every bin: 196 bins. Three runs, each on its own simulator:

| Run | Seeds | Coverage | Program clocks compared | Time |
|---|---|---|---|---|
| from seed 0 with `ISS_COV_GOAL=1` | 0 to 1,323 | 196/196, reached at seed 1,323 | 1,924,819 | 19 min (with the firmware tests) |
| fixed range | 1,000 to 1,499 | 196/196, reached after 324 seeds | 762,722 | 7 min 48 s |
| fixed range | 2,000 to 2,499 | 195/196 (no `rxb_both_adjacent`) | 714,690 | 7 min 45 s |

That is 2,324 seed runs over 2,000 different seeds and 3.4 million clocks of the
programs (4.6 million edges in lockstep, counting the host traffic around each run), with
no mismatch, at about 0.85 s per seed. The last bin to fall is `rxb_both_adjacent`: two
bytes must wait in the input FIFO while both harts poll it, and the host link brings one
byte per 80 clocks at best, so it was hit once in the first run and twice in the second.
It is the weakest bin; `call_while_other_in_sub` (26 hits) is next. Earlier versions of
the generator ran 2,560 more seeds without a mismatch before the last changes to the
host actions and the address bias.

Hits in the first run (seeds 0 to 1,323); the instruction row lists the eight least hit:

| Group | Goal bins | Hit | Bins (hits) |
|---|---|---|---|
| Instructions | 64 | 64 | `rxwait` 619, `capoff` 892, `ret` 1048, `call` 1051, `shout.od` 1355, `pelsel` 1367, `shout` 1415, `jmp` 1431, ... (8 least hit) |
| Flag results (Z,C) or Z | 50 | 50 | `add` Z0C0 1930 Z0C1 982 Z1C0 511 Z1C1 59; `addi` Z0C0 2094 Z0C1 2142 Z1C0 76 Z1C1 103; `and` Z0 431 Z1 1948; `cmp` Z0C0 2187 Z0C1 2283 Z1C0 1078; `cmpi` Z0C0 4013 Z0C1 7682 Z1C0 449; `rxwait` Z1 619; `mov` Z0 1255 Z1 1482; `or` Z0 3678 Z1 205; `rxb` Z0 362; `rxb.nb` Z0 252 Z1 12824; `shin` Z0 1844 Z1 396; `shin.lsb` Z0 2114 Z1 1014; `shl` Z0C0 801 Z0C1 456 Z1C0 3693 Z1C1 92; `shr` Z0C0 656 Z0C1 440 Z1C0 4616 Z1C1 107; `sub` Z0C0 1249 Z0C1 844 Z1C0 321; `test` Z0 2850 Z1 3296; `txb` Z0 732; `txb.nb` Z0 2282 Z1 7271; `waitp.to` Z0 433 Z1 194; `waitp.to.frz` Z0 538 Z1 125; `xor` Z0 3048 Z1 761 |
| Branch taken / not | 10 | 10 | djnz not 5215, djnz taken 58977, jc not 1416, jc taken 2584, jnc not 1755, jnc taken 1921, jnz not 1218, jnz taken 2748, jz not 3508, jz taken 870 |
| Stall causes | 4 | 4 | rxb 95912, twait 48811, txb 73563, waitp 13011 |
| twait outcome | 3 | 3 | late 2526, ontime_after_stall 3670, ontime_at_once 420 |
| waitp.to after a stall | 2 | 2 | match_after_stall 351, timeout_after_stall 276 |
| waitp.frz | 1 | 1 | match 877 |
| Timer | 5 | 5 | read_counting 6860, read_frozen 1657, tset0 851, tset1 648, tsetr 3245 |
| crc bit counts | 16 | 16 | lsb 1:896 2:436 3:381 4:643 5:178 6:424 7:97 8:381; msb 1:624 2:184 3:188 4:421 5:127 6:407 7:132 8:456 |
| ld/st address regions | 10 | 10 | ld abs dm_lo 5612, ld abs fb 9805, ld ind dm_hi 698, ld ind dm_lo 3323, ld ind fb 2523, st abs dm_lo 6630, st abs fb 10405, st ind dm_hi 929, st ind dm_lo 2780, st ind fb 1605 |
| ld/st at region edges | 14 | 14 | ld 0x00:2110 0x7f:945 0x9f:571 0xa0:333 0xff:73 0x1f:348 0x20:509; st 0x00:1161 0x7f:1055 0x9f:55 0xa0:90 0xff:320 0x1f:2532 0x20:238 |
| Pin drive modes | 3 | 3 | od_drive_low 2569, od_release 2555, pushpull 7851 |
| Host FIFO and control | 4 | 4 | pause_resume 137, push_dropped_full 429, push_ok 2404, soft_reset_while_running 55 |
| Two harts | 10 | 10 | both_stalled_adjacent 39259, call_while_other_in_sub 26, crc_both_adjacent 126, ld_then_st_same_addr_next_clock 41, one_stalls_other_runs 36123, pins_both_adjacent 113, rxb_both_adjacent 1, st_both_same_addr_adjacent 102, st_then_ld_same_addr_next_clock 79, txb_both_adjacent 25 |

## Firmware in lockstep

`test_iss_firmware_uart` runs `firmware/uart.pe` on both harts: the host sends "Hi!", which
hart 0 sends on P0 at 100 clocks per bit, and the test sends "OK" on P1, which hart 1
passes to the host. RTL and model run in lockstep; the pin bus logs of both are equal
edge for edge, the host gets "OK" and the RTL's P0 decodes to "Hi!". Then the model runs
alone with its own host timing (a byte every 97 clocks while there is room): its P0 frames
carry the same bytes with the same transitions at the same offsets inside every frame
(6, 8 and 6 transitions for 0x48, 0x69, 0x21), and every transition lies a whole number of
bit times (100 clocks) after its start edge, so each bit is exactly 100 clocks. `test_iss_firmware_crc` runs
`firmware/crc.pe` in lockstep for CRC-16/CCITT-FALSE (register 0x29B1) and CRC-16/USB
(register 0x4B37, inverted 0xB4C8) of "123456789", the catalogue check values. Both tests
load the firmware with PROG_W over SPI. `test_iss_su_count_read` (B6b) runs a hart program that reads the shift unit's count
byte at RX counts 0, 1, 15, 16 and TX counts 0, 1, 2 in lockstep, the unit's flip-flops compared every clock (docs/pblock.md).

## Controls

`test/iss_mutants.py` copies `src/` into a temporary folder, changes one line, and runs the
random lockstep test (seeds 0 to 79, stop at the first mismatch) against the copy. The
last control keeps the real RTL and gives the model a wrong meaning. Every control must
FAIL; all do (`python3 iss_mutants.py --seeds 0-79 --jobs 1`, 1 min 42 s in all):

| Control | Change | Result | First mismatch |
|---|---|---|---|
| `shr_carry` | `shr` puts bit 1 instead of bit 0 into C | FAIL | seed 5, edge 775: hart 1 C |
| `djnz_predec` | `djnz` tests the count before the decrement (one pass more) | FAIL | seed 1, edge 661: hart 1 PC 23, model 27 |
| `twait_end` | a period ends one tick late (`twait`, `waitp.to`) | FAIL | seed 0, edge 567: hart 1 PC and timer |
| `fifo_depth3` | host FIFOs hold three bytes instead of four | FAIL | seed 2, edge 501: hart 1 Z after `txb.nb` with three bytes waiting |
| `shout_od` | `shout.od` drives low for a 1 and releases for a 0 | FAIL | seed 0, edge 761: pin enables and bus |
| `dm_map_a0` | byte 0xA0 goes to the frame buffer instead of data byte 32 | FAIL | seed 37, edge 581: hart 1 r0 after `ld r0,[r1]` |
| `model_sub_carry` | the model's `sub` sets C when a > b (RTL unchanged) | FAIL | seed 5, edge 509: hart 1 C |

With the extended instructions the list has six more controls for the new hardware (`pin_high_wins`, `pin_shared_oe`, `adc_no_cin`, `par_7bit`, `jtab_no_plus1`, `tpre_ignored`), and `shout_od` follows the per-hart register names; their results are in "The extended instructions in the model" below.

`dm_map_a0` first escaped: 80 seeds passed. Coverage then only had a bin per address
region, and no `ld`/`st` touched the edge byte 0xA0. The region edges became coverage
goals and the generator now picks them often (see Random programs); the same mutant then
failed at seed 37. In a first control run that included the firmware tests,
`djnz_predec` and `twait_end` also failed in `test_iss_firmware_uart` (hart 1, the receive
loop of `uart.pe`).

## Findings: documents against RTL

No difference in behaviour was found between the model, written from the documents, and
the RTL: every seed and both firmware runs agree at every clock. Where the documents are
silent the RTL does what the model's choices above say. Differences in the text:

| Where | Text | What is true | Judgement |
|---|---|---|---|
| `docs/architecture.md`, Instructions table | branches go "to word 0 to 255" | targets are 9 bits, 0 to 511 (`ins[8]`, the "Memory choice" section, `peasm` accepts 0 to 511, `test_mem512.py` branches above 255) | document error: the row was not updated with the 512-word memory |
| `docs/architecture.md`, Instructions table | `waitp.to` "gives up when the timer ends and sets Z" | a match with `.to` clears Z; `autobaud.pe` depends on it | document gap |
| `docs/architecture.md` | `tset imm` | the immediate is 12 bits (0 to 4095); larger periods need `tsetr` | document gap |
| `docs/architecture.md` | flags of `ldi`, `mov`, the logic instructions, `test`, `djnz`; `rel` and the output bit; registers and pins after soft reset; when the timer counts | the RTL behaves as choices 1 to 8 above | document gaps |
| `src/pe_hostif.v` comments, lines 144 and 152 | data memory "address in prog_addr[4:0]", frame write address "reuses prog_addr[4:0]" | `project.v` uses `prog_addr[6:0]` (128-byte data memory, decoded on `prog_addr[7:0]`) and `prog_addr[5:0]` (64 frame words) | stale comments from the 32-byte data memory and 64-byte frame buffer; behaviour right |

No RTL bug candidate came up, so there is no reproduction program to report. With the extended instructions the
document gaps are filled in `docs/architecture.md` ("Flags and state", and the `waitp.to` and
`tset` rows) and the two `pe_hostif.v` comments name `prog_addr[7:0]`/`[6:0]` and `[5:0]`.

<a id="the-adv-extensions-in-the-model"></a>

## The extended instructions in the model

The extended instruction set added per-hart pin registers (the pins are the wired AND of both harts),
a timer prescaler per hart (`tpre`), `adc`, `sbc`, `cpc`, `rlc`, `rrc`, `par` and the table
jump `jtab` (`docs/architecture.md`, Extended instructions). In the model:

| Change | Model |
|---|---|
| Pin registers per hart | `Hart.out`, `Hart.oe`; `low`, `high`, `rel`, `shout`, `wrp`, `woe` write the running hart's own pair; `Machine.pin_out` and `pin_oe` are pad registers that follow the wired AND of the two (high only when some hart drives high and none low), with the two staged moves of the pad timing rule (`docs/dual_role.md`): release -> high sets the output bit one clock before the enable, high -> release clears the enable one clock before the output bit |
| `tpre n` | `Hart.psc` = n, `Hart.pre` = 0. The count drops only when `pre` is at the last tick of the unit (`Hart.ptick`), and `twait`/`waitp.to` end only there; `pre` counts in every tick the hart runs and restarts at `tset`, `tsetr`, `tpre` |
| `adc`, `sbc`, `cpc` | C in; C out is the carry, or the borrow for `sbc`/`cpc`; Z from the 8-bit result; `cpc` writes nothing |
| `rlc`, `rrc` | rotate through C |
| `par ra,rb` | Z = (ra AND rb) is 0, C = its parity; nothing written |
| `jtab rs` | PC = PC + 1 + rs modulo 512 |

The generator emits the new instructions in its random runs and flag corners, a jump table
block (an index of 0 to N-1 into N `jmp` entries), a prescaled timer block (`tpre` 0 to 3
mostly, 4 to 7 now and then, so waits stay at most 128 times longer) and a block that drives
one chip pin for a while; both harts use the same chip pins, so their drives meet on one
pin. Coverage adds the flag results of the new instructions, C in 0 and 1 for each
instruction that reads it, the first and a later `jtab` entry, `tpre` with every n, a
`twait` on time and late and a `waitp.to` timeout while prescaled, a timer read while
prescaled, and the nine pairs (release, low, high) of the writing hart's drive of a pin
against the other hart's drive of the same pin: 260 goal bins in all.

Results on the RTL with these instructions, with the generator as committed (from `test/`, same commands as above):

| Run | Seeds | Coverage | Program clocks compared | Time |
|---|---|---|---|---|
| from seed 0 with `ISS_COV_GOAL=1` | 0 to 477 | 260/260, reached at seed 477 | 878,375 | 8 min 31 s |
| fixed range | 5,000 to 5,499 | 260/260, reached after 290 seeds | 848,036 | 8 min 37 s |

On the integrated RTL (that RTL with the deep capture; RTL, model and
generator of commit `6df5330`, unchanged in `9ff59e6`), the same commands, each on its own
simulator beside other jobs:

| Run | Seeds | Coverage | Program clocks compared | Time |
|---|---|---|---|---|
| from seed 0 with `ISS_COV_GOAL=1` | 0 to 477 | 260/260, reached at seed 477 | 878,375 | 8 min 31 s |
| fixed range | 1,000 to 1,499 | 259/260, all but `rxb_both_adjacent` | 794,055 | 8 min 8 s |
| fixed range | 1,500 to 1,999 | 259/260, all but `rxb_both_adjacent` | 744,431 | 8 min 3 s |

1,478 seeds and 2.4 million clocks without a mismatch; the three runs together hit all 260
bins, `rxb_both_adjacent` once. The first run equals the run above clock for clock. The
module's default run (seeds 0 to 49 and both firmware tests) passes, and the controls below
are detected again, each at the same seed and edge.

On the next RTL (the integrated one with the USB full-speed line unit, which no generated
program selects; RTL of commit `08ed440`, model and generator unchanged) the run from seed 0
with `ISS_COV_GOAL=1` again reaches 260/260 at seed 477 with the same 878,375 clocks and no
mismatch (4 min 53 s of simulation, 2026-11-11), the default run passes (50 seeds, 79,730
clocks, 247/260), and the 13 controls are detected at the same seeds and edges as on the integrated RTL.

The model then got two more changes, both in the RTL too:

| Change | Model |
|---|---|
| Pad timing (`docs/dual_role.md`) | `Machine.pin_out` and `pin_oe` are registers updated after every edge by `Machine._pads()` from the wired AND of the hart registers: release -> high sets the output bit and leaves the enable for the next edge, high -> release (also a soft reset) clears the enable and leaves the output bit for the next edge. The lockstep compares them with `uio_out` and `uio_oe` at every edge, as before |
| `waitp2[.to][.frz] pa,la,pb,lb` | ends when pin `pa` is at `la` or `pb` at `lb` (the synchronized pins, as `waitp`); C = 1 when `pb` is at `lb`, else 0 (also on a timeout); `.to` and `.frz` as `waitp`; stall cause `waitp2` |

The generator adds a `waitp2` block: without `.to` one of the two pins is a toggling test pin, so the wait always ends; with `.to` after a period of at most 40 ticks; `.frz` a quarter of the time with a timer read after it; a `jc` or `jnc` on the result. Coverage adds the four `waitp2` rows, its stall cause, its flag results with `.to` (Z0C0, Z0C1, Z1C0), a wake by the first pin, the second and both in one tick, by either pin after waiting, the timeout after waiting, and `.frz` on a match: 275 goal bins. `python3 -m peiss.gen --check 1000`: all programs halt, 746 clocks on average, 14,356 at most, 2.9 s; the model alone hits 273/275 (all but the two host bins the test bench makes).

Results with these two changes (2026-11-12): from seed 0 with `ISS_COV_GOAL=1`, 275/275 at seed 247, 358,172 clocks, no mismatch (2 min 12 s); fixed range seeds 1,000 to 1,499: 275/275, 817,014 clocks, no mismatch (4 min 56 s); the module's default run passes (3 tests). Two more controls, each detected: `pad_up_both` (release -> high changes both pad bits at one edge; seed 1, edge 623: `pin_oe` model 0x0, RTL 0x10) and `waitp2_c_first` (C names the first pin; seed 3, edge 728: hart 0 C model 0, RTL 1). On F5t-d66 (`834e279`) `waitp2_c_first` no longer applied (the instruction additions made the line `if (ins[5] && !ins[3])`; `iss_mutants.py` stops on a change that does not match once); rewritten on 2026-11-18 and detected again (seed 6, edge 494: hart 0 C model 1, RTL 0), and the same on the area-reduced RTL (`2ad37f2`). All 15 controls of `test/iss_mutants.py` (14 RTL changes and the wrong model) are detected with seeds 0 to 79 (124 s with one job); the seeds and edges of the first mismatch moved from the table below because the generator's random stream changed with the new block (for example `pin_high_wins` at seed 2, edge 568).

No mismatch, and `test_iss_firmware_uart` and `test_iss_firmware_crc` pass in lockstep. Earlier
versions of that generator ran 5,880 more seeds without a mismatch (seeds 0 to 3,999, 0 to
879, 1,000 to 1,499 and 2,000 to 2,499, 9.1 million clocks): they reached 259/260, all but
`rxb_both_adjacent`, the weak bin of the section above. Two changes closed it and a rare flag
corner: half of the polling loops now wait one timer period first and then only take bytes, so
host bytes pile up in the input FIFO while both harts poll; and the flag-corner block sets C
before `adc`, `sbc` and `cpc` and picks the pairs where the carry in decides a zero result
(`cpc` with Z=1 and C=1 needs 0 - 0xFF - 1). `python3 -m peiss.gen --check 1000` now gives 959
clocks on average and 49,605 at most (a prescaled pause before a polling loop), 4.8 s.

Controls on the RTL with the extended instructions (`python3 iss_mutants.py --seeds 0-79 --jobs 1`); the six for the extended
hardware are `pin_high_wins` to `tpre_ignored`:

| Control | Change | Result | First mismatch |
|---|---|---|---|
| shr_carry | flag: shr puts bit 1 instead of bit 0 into C | FAIL | seed 5, edge 917: hart 1 c: model 0 rtl 1 |
| djnz_predec | djnz boundary: tests the count before the decrement (one pass more) | FAIL | seed 0, edge 549: hart 1 pc: model 7 rtl 5 |
| twait_end | timer: a period ends one tick late (twait, waitp.to) | FAIL | seed 0, edge 1955: hart 1 pc: model 16 rtl 15; tmr: model 5 rtl 0 |
| fifo_depth3 | host FIFOs hold three bytes instead of four | FAIL | seed 0, edge 565: hart 1 z: model 0 rtl 1 |
| shout_od | pins: shout.od drives low for a 1 and releases for a 0 | FAIL | seed 4, edge 763: hart 1 oe: model 64 rtl 0 |
| pin_high_wins | pins: a high of one hart wins over a low of the other | FAIL | seed 4, edge 751: pin_out: model 0x0 rtl 0x40; bus: model 0x3b rtl 0x7b |
| pin_shared_oe | pins: hart 1 starts from hart 0's enables (one shared enable view) | FAIL | seed 0, edge 3241: hart 1 oe: model 32 rtl 0 |
| adc_no_cin | adc/sbc/cpc ignore the carry in | FAIL | seed 4, edge 765: hart 1 regs: model (115, 0, 33, 0, 130, 0, 131, 195) rtl (115, 0, 33, 0, 129, 0, 131, 195) |
| par_7bit | par leaves bit 7 out of the parity | FAIL | seed 12, edge 1187: hart 1 c: model 0 rtl 1 |
| jtab_no_plus1 | jtab lands one word early | FAIL | seed 2, edge 514: hart 0 pc: model 13 rtl 12 |
| tpre_ignored | timer: the count drops every tick whatever the prescale | FAIL | seed 0, edge 677: hart 1 tmr: model 5 rtl 4 |
| dm_map_a0 | address map: byte 0xA0 goes to the frame buffer instead of data byte 32 | FAIL | seed 5, edge 698: hart 0 regs: model (190, 128, 160, 127, 1, 254, 0, 176) rtl (190, 128, 160, 127, 1, 254, 0, 58) |
| model_sub_carry | model: sub sets C when a > b (no RTL change) | FAIL | seed 2, edge 1315: hart 1 c: model 1 rtl 0 |


## Adding an instruction

For each new instruction:

1. Add a row to `_rows()` in `tools/peiss/isa.py` with the mask and match of its
   encoding in `peasm.py`, the operand fields and a semantic function. New hart state
   goes into `Hart` (and `Hart.state()`, `STATE_FIELDS`), new shared state into `Machine`.
2. Let `gen.py` emit it (a filler entry, or a block if it needs set-up) and add its flag
   results to `FLAG_GOALS` in `cov.py` if it writes flags.
3. If it adds RTL state, add the signal to `Probe` in `test/test_iss_diff.py` so it is
   compared.
4. Run `python3 -m peiss.gen --check 1000`, then the lockstep test until the coverage
   goal is met, then `iss_mutants.py` with a mutant of the new instruction.
