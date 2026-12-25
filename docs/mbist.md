# SRAM self test (MBIST)

`src/pe_mbist.v` lets the chip test its own SRAM macros: it runs March C- or March SS on one
macro through the macro's BIST port and keeps the first failing address, the failing bits,
the March element and operation, the failure count and the number of clocks the run took,
for the host to read. A host runs it to learn whether a macro works in silicon, macro by macro. It reaches the five macros of `project.v` through the host SPI link ([In the chip](#in-the-chip)).

Numbers below are labelled **[measured]** (a run of the tests or tools named next to them),
**[calculated]** (arithmetic on measured or specified values) or **[estimate]**.

## BIST port or functional port

The decision was made after reading the three PDK views of the macros
(`macro/RM_IHPSG13_1P_512x16_c2_bm_bist/`, `macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/`):

| View | What it says |
|---|---|
| Functional model (`RM_IHPSG13_1P_core_behavioral_bm_bist.v`, the same file for both sizes) | The BIST port is modelled: with `A_BIST_EN` = 1 the address, data, mask, `MEN`, `WEN`, `REN` **and the clock** come from the `A_BIST_*` pins (`ADDR_MUX`, ..., `CLK_MUX`) |
| Datasheet (`*.txt`) | "All timings are identical for BIST mode." "One cycle before and after A_BIST_EN changes no read, write, or write-through operation is allowed. Set A_MEN and A_BIST_MEN to 0." |
| Liberty (slow corner) | The `A_BIST_*` inputs have setup and hold against `A_BIST_CLK`; `A_BIST_EN` has no timing arc (a static select); `A_DOUT` has arcs from `A_CLK` only |

Decision: **the BIST port**. The multiplexer that a functional-port design would put in front
of every macro already sits inside the macro, so nothing is added to the functional paths
(the program SRAM address arrives at 9.79 ns in the slow corner, its output reaches `ins`
at 7.99 ns [measured without the self test, evidence/docs_record_20261211/int5.md]); the cost is one AND gate on each macro's
functional `A_MEN` (`func_hold`, for the datasheet rule) and wiring. Consequences:

- `A_BIST_CLK` must be the same clock net as `A_CLK`, so that the liberty's `A_DOUT` arcs (from
  `A_CLK`) also time the BIST reads. `A_BIST_BM` is tied high.
- `A_BIST_EN` changes only in clocks without any operation on either port: the controller
  holds `func_hold[i]` from one clock before `bist_en[i]` rises to one clock after it falls and
  keeps `bist_men` low in those clocks (checked in simulation by `tb_mbist.v` with the
  functional port reading in every clock, and proved, see [Formal](#formal)).
- Coverage gap: the macro's functional-side input buffers and its internal multiplexer leg for
  the functional pins are not exercised by MBIST, nor is the chip logic before them. The host
  covers that leg with the existing commands: `PROG_W`/`PROG_R`, `DATA_W`/`DATA_R` and
  `FRAME_W`/`CAP_R` patterns (walking ones and zeros, address-in-data) go through the functional
  ports. MBIST then tells the two cases apart: a macro that passes MBIST but fails the host
  pattern test points at the functional input leg or the chip logic.

## Interface

| Port | Width | Meaning |
|---|---|---|
| `start` | 1 | one clock: start the run described by `cfg`; ignored while busy and for a macro number of 5 to 7 |
| `cfg` | 8 | `{0, 0, 0, alg, allbg, mac[2:0]}`: `alg` 0 March C-, 1 March SS; `allbg` 1 five data backgrounds, 0 the solid background; `mac` the macro |
| `rd_idx`, `rd_byte` | 4, 8 | result byte `rd_idx` (table below), combinational |
| `busy`, `done` | 1, 1 | `done` stays set after a run until the next start |
| `bist_en`, `func_hold` | 5, 5 | to `A_BIST_EN` of each macro; hold the functional `A_MEN` of each macro low |
| `bist_men`, `bist_wen`, `bist_ren`, `bist_addr`, `bist_din` | 1, 1, 1, 10, 16 | the BIST pins, shared by all macros (a macro without `A_BIST_EN` ignores them); a 512-word macro takes `bist_addr[8:0]` |
| `dout` | 80 | `A_DOUT` of macro i at `[16 i +: 16]` |

Parameters `NMAC` (5) and `BIG` (which macros have 1024 words, `5'b01001`). Macro numbers,
in the order of their placement:

| `mac` | Macro (instance in `src/project.v`) | Words |
|---|---|---|
| 0 | core 0 program (`u_prog.u_sram`) | 1024 |
| 1 | core 0 shared SRAM (`u_shm.u_sram.u_sram`) | 512 |
| 2 | capture SRAM (`u_capmem`) | 512 |
| 3 | core 1 program (`u_prog1.u_sram`) | 1024 |
| 4 | core 1 shared SRAM (`u_shm1.u_sram.u_sram`) | 512 |

### Result bytes

| Byte | Contents |
|---|---|
| 0 | `{busy, done, fail, alg, allbg, mac[2:0]}` |
| 1, 2 | failing reads, saturating at 0xFFFF (high byte first) |
| 3 | `{element[2:0], op[2:0], address[9:8]}` of the first failing read |
| 4 | `address[7:0]` |
| 5, 6 | syndrome (read XOR expected) of the first failing read, high byte first |
| 7 | `{background[2:0], 0, lowest failing bit[3:0]}` |
| 8, 9, 10 | clocks of the run, from the start to `done` (18 bits) |
| 11 | `0x4D` |

## Operation

### Algorithms

| | Elements | Operations per word |
|---|---|---|
| March C- | up(w0) up(r0,w1) up(r1,w0) down(r0,w1) down(r1,w0) up(r0) | 10 |
| March SS | up(w0) up(r0,r0,w0,r0,w1) up(r1,r1,w1,r1,w0) down(r0,r0,w0,r0,w1) down(r1,r1,w1,r1,w0) up(r0) | 22 |

"0" is the data background and "1" its complement. With `allbg` the run repeats for the five
backgrounds 0x0000, 0x5555, 0x3333, 0x0F0F, 0x00FF: every pair of bits of a 16-bit word
holds different values in at least one of them, which is what coupling faults between bits
of one word need (with the solid background the two bits are always written together).

March SS (Hamdioui, van de Goor, Rodgers, 2002) adds the double read and the non-transition
write: it finds deceptive read-destructive faults (the read returns the right value but flips
the cell) and write-disturb faults, which March C- cannot see ([Faults](#fault-injection)).
The two algorithms share the hardware: element 0 is w0, element 5 r0, elements 1 to 4 read
y first (y = 0 for 1 and 3, 1 for 2 and 4) and end with w ~y; the decode is a few gates.

### Sequence and time

One operation per clock. Per run: `hold` (functional port held, no operation), `enter`
(`A_BIST_EN` set, no operation), the operations, `leave` (no operation; the last read is
compared here), `exit` (`A_BIST_EN` cleared, functional port still held), then `done`. A run
takes 4 + operations clocks [measured, `test_pdk_pass_all`, equal to the formula in every run]:

| Macro | March C-, 1 background | March C-, 5 | March SS, 1 | March SS, 5 |
|---|---|---|---|---|
| 512 words | 5,124 clocks (102 us) | 25,604 (512 us) | 11,268 (225 us) | 56,324 (1.13 ms) |
| 1024 words | 10,244 (205 us) | 51,204 (1.02 ms) | 22,532 (451 us) | 112,644 (2.25 ms) |

All five macros with March SS and five backgrounds: 394,260 clocks, 7.9 ms [calculated from the
measured runs]. A read issued in clock c is compared in clock c + 1 against the expected word
(from the background and the complement bit kept with it); the selected macro's `A_DOUT` goes
through one 5:1 multiplexer and an XOR.

The test destroys the contents of the macro. A run must start with every hart stopped, and the
host loads the programs and data again afterwards ([In the chip](#in-the-chip)).

## Verification

### Tests (`test/test_mbist.py`, wrapper `test/tb_mbist.v`, `make -f Makefile.mbist`)

The wrapper holds `pe_mbist` and five macros in the chip's order. With `MODEL=pdk` they are the
PDK models (`-DFUNCTIONAL`); with `MODEL=fault` they are `test/sram_fault_bm_bist.v`, a copy
of the PDK behavioural core (same BIST multiplexer and timing) whose accesses go through a
fault chosen at run time. The functional port of every macro is driven by the test, gated by
`func_hold` as the chip would. The wrapper counts, at every clock edge, violations of the
datasheet rule (an operation on either port at the edge before or after an `A_BIST_EN` change,
two `A_BIST_EN` at once, a BIST address above 511 on a 512-word macro) and BIST reads that
return X.

`tools/march_model.py` implements the same fault semantics and the same algorithms in Python.
For every fault the test requires the RTL's result bytes to equal the model's prediction:
pass or fail, failing read count, and for the first failure the element, operation, address,
syndrome, lowest bit, background, and the clock count.

| Test | Model | What | Result [measured] |
|---|---|---|---|
| `test_pdk_pass_all` | pdk | both algorithms, five backgrounds, every macro, with all five functional ports reading in every clock; then functional write/read of three words of the tested macro | PASS, 10 runs, 0 rule violations, 0 X reads, clocks as in the table above |
| `test_pdk_single_background` | pdk | March C-, solid background, macro 2 | PASS, 5,124 clocks |
| `test_start_rules` | pdk | start with macro 5 to 7 ignored, start while busy ignored, `done` cleared by a start, byte 11 | PASS |
| `test_fault_table` | fault | 25 rows below | PASS: all 25 equal the model |
| `test_step_down_order`, `_final_read`, `_double_read`, `_backgrounds`, `_upper_half` | fault | one fault per algorithm step (the controls below) | PASS |
| `test_fault_free_all` | fault | the fault model without a fault, every macro | PASS |

`MODEL=pdk` 3 of 3 (20 s), `MODEL=fault` 7 of 7 (18 s).

### Fault injection

Fault kinds of `test/sram_fault_bm_bist.v` (and `march_model.Fault`): SAF (cell stuck at v),
TF (a cell that cannot rise or cannot fall), AF_NA (an address with no cell: writes lost,
reads 0), AF_MAP (address a reaches the cell of address b), AF_MULTI (address a reaches its
own cell and b's: writes both, reads the AND), AF_BIT (an address line stuck), CFin (an
aggressor transition inverts the victim), CFid (an aggressor transition forces the victim),
CFst (an aggressor state forces the victim), each coupling between two words or two bits of
one word, DRDF (a read returns the right value and flips the cell), RDF (a read flips the cell
and returns the flipped value), WDF (a write of the value already held flips the cell), IRF
(a read returns the wrong value, the cell keeps it), IO (an output bit stuck for every
address). Power-up contents are a fixed pattern ((a x 40503) XOR 0x5A5A) in both models.

`test_fault_table` [measured; every row equals the model]:

| Fault | Macro | Run | Result | First failure: element, op, background, address, syndrome, bit; failing reads |
|---|---|---|---|---|
| none | 0 (1024) | SS, 5 bg | pass | 112,644 clocks |
| SAF0, word 1023 bit 15 | 0 (1024) | C-, 1 bg | FAIL | 2, 0, 0, 1023, 0x8000, 15; 2 |
| SAF1, word 0 bit 0 | 2 (512) | C-, 1 bg | FAIL | 1, 0, 0, 0, 0x0001, 0; 3 |
| TF cannot rise, 200.7 | 1 (512) | C-, 1 bg | FAIL | 2, 0, 0, 200, 0x0080, 7; 2 |
| TF cannot fall, 777.3 | 3 (1024) | C-, 1 bg | FAIL | 3, 0, 0, 777, 0x0008, 3; 2 |
| AF no cell at 300 | 4 (512) | C-, 1 bg | FAIL | 2, 0, 0, 300, 0xFFFF, 0; 2 |
| AF word 5 reaches cell 1000 | 0 (1024) | C-, 1 bg | FAIL | 1, 0, 0, 1000, 0xFFFF, 0; 4 |
| AF word 100 also reaches 101 | 1 (512) | C-, 1 bg | FAIL | 1, 0, 0, 101, 0xFFFF, 0; 3 |
| AF address bit 9 stuck 0 | 3 (1024) | C-, 1 bg | FAIL | 1, 0, 0, 512, 0xFFFF, 0; 2,048 |
| AF address bit 0 stuck 1 | 2 (512) | C-, 1 bg | FAIL | 1, 0, 0, 1, 0xFFFF, 0; 1,024 |
| CFin 10.3 rising -> 500.3 | 0 (1024) | C-, 1 bg | FAIL | 1, 0, 0, 500, 0x0008, 3; 2 |
| CFid 10.10 falling -> 5.1 = 0 (aggressor above) | 1 (512) | C-, 1 bg | FAIL | 4, 0, 0, 5, 0x0002, 1; 1 |
| CFid 0.9 falling -> 10.11 = 1 (aggressor below) | 2 (512) | C-, 1 bg | FAIL | 5, 0, 0, 10, 0x0800, 11; 1 |
| CFst 50.2 = 1 -> 60.9 = 0 | 4 (512) | C-, 1 bg | FAIL | 2, 0, 0, 60, 0x0200, 9; 2 |
| CFid 261.11 falling -> 261.13 = 0 (one word) | 4 (512) | C-, 1 bg | **pass** | |
| the same | 4 (512) | C-, 5 bg | FAIL | 3, 0, **2**, 261, 0x2000, 13; 4 |
| CFst 476.7 = 0 -> 476.11 = 0 (one word) | 1 (512) | C-, 1 bg | **pass** | |
| the same | 1 (512) | C-, 5 bg | FAIL | 1, 0, **3**, 476, 0x0800, 11; 5 |
| DRDF 512.8 | 0 (1024) | C-, 5 bg | **pass** | 51,204 clocks |
| the same | 0 (1024) | SS, 1 bg | FAIL | 1, **1**, 0, 512, 0x0100, 8; 4 |
| RDF 3.12 | 3 (1024) | C-, 1 bg | FAIL | 1, 0, 0, 3, 0x1000, 12; 5 |
| WDF 41.0 | 2 (512) | C-, 1 bg | **pass** | |
| the same | 2 (512) | SS, 1 bg | FAIL | 1, **3**, 0, 41, 0x0001, 0; 6 |
| IRF 511.15 | 1 (512) | C-, 1 bg | FAIL | 1, 0, 0, 511, 0x8000, 15; 5 |
| IO bit 6 stuck 1 | 4 (512) | C-, 1 bg | FAIL | 1, 0, 0, 0, 0x0040, 6; 1,536 |

The "pass" rows are the faults the configuration cannot see, by the model as well; the next
row shows the configuration that finds them (the background or the second read in bold).

### Coverage of each algorithm (model)

`python3 tools/march_model.py coverage 16 300`: a 16-word, 16-bit memory, every SAF, TF, read
and write fault, every address fault, and 300 random coupling faults per class; percent of the
faults found [measured with the model, not the RTL]:

| Class | Faults | C- 1 bg | C- 5 bg | SS 5 bg | C- 5 bg no down order | C- 5 bg no final r0 | SS 5 bg single read | MATS+ 5 bg |
|---|---|---|---|---|---|---|---|---|
| SAF | 512 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| TF | 512 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| DRDF | 256 | 0 | 0 | 100 | 0 | 0 | 0 | 0 |
| RDF | 256 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| WDF | 256 | 50.4 | 96.5 | 100 | 96.5 | 96.5 | 100 | 96.5 |
| IRF | 256 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| IO | 32 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| AF_NA | 16 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| AF_MAP | 240 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| AF_MULTI | 240 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| AF_BIT | 8 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| CFin between words | 300 | 100 | 100 | 100 | 100 | 100 | 100 | 99.3 |
| CFin in a word | 300 | 100 | 100 | 100 | 100 | 100 | 100 | 98.0 |
| CFid between words | 300 | 100 | 100 | 100 | 98.0 | 100 | 100 | 90.0 |
| CFid in a word | 300 | 49.0 | 100 | 100 | 100 | 100 | 100 | 92.7 |
| CFst between words | 300 | 100 | 100 | 100 | 100 | 100 | 100 | 99.7 |
| CFst in a word | 300 | 44.3 | 100 | 100 | 100 | 100 | 100 | 100 |

With one background, leaving out the down order misses 499 of 1,000 CFid between words and
leaving out the final r0 misses 130 of them (the same script, seed 2, 1,000 samples); with five
backgrounds the repeated passes cover most of that, which is why the RTL controls below use
one background. Recommended bring-up order: March C- with five backgrounds on every macro
(3.6 ms in all), March SS with five backgrounds on a macro that fails or on all of them.

### Controls (`test/controls_mbist.sh`)

Each control is a copy of the controller `src/pe_mbist.v` (m), the collar `src/pe_mbist_col.v`
(c) or both (b, for a step of the sequencer that both step) with one step or rule taken out;
the named test must fail. 9 of 9 caught on the RTL of `src/` (src tree `333edc3a`, three at a
time) [measured, 2026-11-24]; the first measurement, also 9 of 9, was on the RTL of `267cfb4`
(2026-11-18), before the area reduction of `53e8a78` changed `src/pe_mbist.v`, with the same
reasons and counts as on the controller with the shared bus.

(The list is applied with `tools/ctl_apply.sh`; see [How it got here](#how-it-got-here).)

| Control | In | Change | Test | Why it fails |
|---|---|---|---|---|
| `no_down` | b | elements 3 and 4 run up | `test_step_down_order` | the copy reports pass for CFid 10.10 -> 5.1 (model: element 4 finds it) |
| `no_final_read` | b | the run ends after element 4 | `test_step_final_read` | pass for CFid 0.9 -> 10.11 (model: element 5) |
| `ss_single_read` | b | March SS reads once before the write | `test_step_double_read` | pass for DRDF 512.8 (model: element 1, op 1) |
| `one_background` | c | five runs of the solid background | `test_step_backgrounds` | pass for CFid 261.11 -> 261.13 (model: background 2) |
| `big_ignored` | b | every macro tested as 512 words | `test_step_upper_half` | pass for SAF at word 900 of macro 3 |
| `no_compare` | m | no comparison | `test_fault_table` | pass for SAF0 1023.15 |
| `no_func_hold` | m | functional port not held | `test_pdk_pass_all` | 2 datasheet rule violations |
| `no_enter_clock` | m | the first BIST access in the clock after `A_BIST_EN` rises | `test_pdk_pass_all` | 1 datasheet rule violation |
| `compare_stage` | c | the read compared with the operation of the current clock | `test_pdk_pass_all` | 20,480 failing reads on the PDK model |

### Formal

`formal/run_formal_mbist.sh` with `formal/pe_mbist_props.sv` (tools as in `formal/README.md`):
the controller and the five collars, chained as in `src/project.v`. Every input is free:
`start`, `cfg`, `rd_idx` and the read data of all five macros in every clock; the only
assumption is reset in the first clock. Claims 2 to 5 are on each macro's own BIST pins, as
its collar drives them:

1. **A run always ends with `done`.** While busy, a rank built from the state (hold, enter,
   then the sequencer position {background, element, address progress, operation} counted
   down, then leave, exit) falls in every clock, and in the run state the position grows in
   every clock; busy falls only with `done`. The rank is bounded, so every run ends within
   its starting rank (a bound; the exact count, 4 + operations, is measured in simulation).
2. Datasheet rule: when `A_BIST_EN` of a macro changes between two clocks, neither clock has a
   BIST access and the macro's functional port is held in both.
3. Idle: no `A_BIST_EN`, no hold, no access (the power-on claim on the chip); at most one
   `A_BIST_EN`; `A_BIST_EN` only where the functional port is held.
4. A BIST access only in the run state, with that macro's `A_BIST_EN`, a read or a write.
5. No address above 511 on a 512-word macro.
6. `fail` is set exactly when a failing read was counted; the first failure's address and
   syndrome stay until the next start.
7. In every clock of the run state the macro under test gets the operation of the
   controller's sequencer: an access, write or read, address and data as the shared bus of
   the controller before the collars gave (`605dee8`).
8. The syndrome the controller gets in a clock is the read data of the macro under test XOR
   the word expected for the read issued in the clock before, and 0 when there was no read.

Strengthening invariants (also asserted): the configuration matches `BIG`, element, operation,
background and address within their ranges, `func_hold` and `bist_en` as a function of the
state, and lockstep: the collar of the macro under test (and for one clock after its
`A_BIST_EN` falls) holds the controller's background, element, operation and address and the
compare stage of the read before, every other collar holds 0. The collars' internal state is
reached by `connect` after flatten (the `mprobe` lines of the property file); the RTL has no
port for it.

Results [measured, `formal/logs_other_trees/mbist_20261118_041108/`, RTL of `267cfb4`; again on `src/` `3bd13cb7` in `formal/logs/mbist_20261118_183826/` with the same verdicts; the whole script,
18 planted bugs included, took 1.5 minutes]:

| Check | Result |
|---|---|
| k-induction, depth 4 | PASS (inductive at step 3), unbounded |
| BMC from reset, 20 clocks | PASS |

Planted bugs, each must fail (`bmc`: a trace from reset within 20 clocks; `kind`: the
induction fails, for bugs that need a run of 512 clocks or more to show from reset), in the
controller (m), the collar (c) or the same line of both (b, a fault of the sequencer they
share):

| # | In | Bug | Mode | Fails at |
|---|---|---|---|---|
| 1 | m | functional port not held | bmc, step 2 | invariant `func_hold` = the selected macro |
| 2 | m | no idle clock after `A_BIST_EN` rises | bmc, step 3 | claim 2 (datasheet rule) |
| 3 | b | the address does not advance | bmc, step 5 | claim 1 (rank does not fall) |
| 4 | m | every macro taken as 1024 words | bmc, step 2 | invariant `big` = `BIG[mac]` |
| 5 | m | all five `A_BIST_EN` set | bmc, step 3 | claim 2 (`A_BIST_EN` of a macro not held) |
| 6 | m | `fail` never set | kind | claim 6 |
| 7 | m | the first failure overwritten | kind | claim 6 |
| 8 | b | a sixth background (bg = 5) | kind | invariant background range |
| 9 | b | the background never advances (endless run) | kind | claim 1 |
| 10 | m | the leave clock skipped | kind | invariant `bist_en` of the exit state |
| 11 | c | a collar accesses its macro without `A_BIST_EN` | bmc, step 4 | claim 4 |
| 12 | c | a collar not cleared while its `A_BIST_EN` is 0 (steps with every run) | bmc, step 5 | lockstep (other collars hold 0) |
| 13 | c | a collar compares after writes too | bmc, step 5 | claim 8 |
| 14 | c | the compare leaves out the inversion (y or ~y) | kind | claim 8 |
| 15 | c | a collar drops the syndrome of the collars before it in the chain | kind | claim 8 |
| 16 | c | the compare stage takes background 0 | kind | lockstep (compare stage) |
| 17 | c | written data without the inversion | kind | claim 7 |
| 18 | c | the collar's address always counts up | kind | claim 5 |

18 of 18 caught. Not covered by the proof: that the comparisons detect faults (simulation with
the fault model and its controls), the exact clock count, the bus timing, and the wiring of
the chain in `src/project.v` (the property file builds its own chain in the same order;
the chip tests run the real one).

## Area and timing

| | `pe_mbist` |
|---|---|
| Synthesis, Yosys 0.9, IHP typ (`area.sh` recipe, top `pe_mbist`) | **13,177 um^2, 130 flip-flops** [measured] |
| Flat synthesis in the LibreLane container | 13,279 um^2 [measured] |
| Slow corner 1.08 V 125 C, no wiring: register to register | 4.08 ns [measured] |
| `dout` (after a 4 ns input delay) to a flip-flop | 6.61 ns (2.61 ns of logic: 5:1 mux, XOR, OR tree, first-failure enables) [measured] |
| Flip-flop to the BIST pins | 2.30 ns [measured] |

Where the flip-flops go [calculated from the RTL, 130 in all]: state, configuration and `done`
10, sequencer 19, compare stage 21, first failure 35 (address 10, syndrome 16, element, op,
background) and `fail` 1, failure count 16, clocks 18, `bist_en` and `func_hold` 10. A smaller variant [estimate]: without the clock counter (it is
4 + operations, known in advance) and with an 8-bit failure count, about 26 flip-flops and
1,300 um^2 less.

The macros are spread along the die (`config.json` places them up to x = 1,361 um), so the BIST bus
and the five `A_DOUT` buses are long. At 20 ns there is room: 6.61 ns from `A_DOUT` with the
4 ns budget for the macro's clock-to-output and the wire. If routing shows otherwise, one
register stage on the `A_DOUT` side (16 flip-flops) moves the compare one clock later without
changing the result bytes.

## Emergency path when an SRAM fails

What still works when a macro fails [calculated from the chip's structure]:

| Failed macro | Effect | Fallback |
|---|---|---|
| core 0 program (0) | harts 0 and 1 cannot run | run the firmware on core 1 (harts 2, 3); 21 of 22 firmware modules ran on core 1 with `PE_CORE=1` (evidence/docs_record_20261211/int5.md); the pads of all four harts stay usable |
| core 0 shared SRAM (1) | `ld`/`st`, the frame buffer and line mode of core 0 fail | firmware without `ld`/`st` still runs on core 0 (16 of the 130 files in `firmware/` [measured, assembled]); the others move to core 1 |
| capture SRAM (2) | the capture fails | none needed: the harts and FIFOs do not use it |
| core 1 program or shared SRAM (3, 4) | core 1 as above | core 0 |
| both program macros | no hart runs | the ROM below |

Proposal for the last row, a boot ROM on core 0's fetch path: a ROM with a registered output,
addressed with the same next-PC as the program SRAM, and a 2:1 multiplexer on `ins` selected
by a host bit (for example CTRL bit 5, "fetch from ROM"). Contents: `firmware/uart.pe` (23
words, both harts: a UART bridge between the host FIFOs and P0/P1) and `firmware/spi_master.pe`
(20 words at word 32); neither uses `ld`/`st`, so a dead shared SRAM does not matter, and the
host FIFOs are flip-flops. Area [measured, Yosys 0.9 typ, contents assembled with
`tools/peasm.py`]:

| Option | Area |
|---|---|
| ROM, 32 words (uart.pe), registered output | 1,127 um^2 (12 flip-flops left after constant folding) |
| ROM, 64 words (uart.pe + spi_master.pe) | 1,745 um^2 |
| Writable 32 x 16 flip-flop program memory, for comparison | 42,156 um^2 (528 flip-flops) |
| The 2:1 multiplexer on `ins` and the select bit | about 200 um^2 [estimate] |

The ROM costs about 2,000 um^2 and adds one multiplexer to the `ins` path (7.99 ns slow corner,
without the self test); the writable alternative is 20 times larger. The UART bridge in ROM runs at its
assembled 500 kbaud.

<a id="in-the-chip-int6"></a>

## In the chip

One `pe_mbist` (`u_mbist`) is in `src/project.v`. Everything in this section is **[measured]**
on the RTL that first connected it (on commit `64af4d5`) unless marked.

### Wiring

| Item | As built |
|---|---|
| Instance | `u_mbist` in `project.v`, `NMAC` 5, `BIG` `5'b01001`, reset by the synchronized chip reset `rst_s` only (a soft reset does not touch it) |
| Macro 0 | `u_prog.u_sram` (core 0 program, 1024 words), wrapper `pe_progmem1k` |
| Macro 1 | `u_shm.u_sram.u_sram` (core 0 shared SRAM, 512), wrappers `pe_shm`, `pe_sram512bm` |
| Macro 2 | `u_capmem.u_sram` (capture SRAM, 512), wrapper `pe_progmem` |
| Macro 3 | `u_prog1.u_sram` (core 1 program, 1024), wrapper `pe_progmem1k` |
| Macro 4 | `u_shm1.u_sram.u_sram` (core 1 shared SRAM, 512), wrappers `pe_shm`, `pe_sram512bm` |
| BIST pins | each wrapper got the ports `bist_en`, `bist_hold`, `bist_men`, `bist_wen`, `bist_ren`, `bist_addr`, `bist_din`: `A_BIST_EN` = `mb_en[i]`, `A_BIST_MEN/WEN/REN/ADDR/DIN` = the shared bus (`mb_addr[8:0]` for 512 words), `A_BIST_BM` = 16'hFFFF, `A_BIST_CLK` = `clk` (the net of `A_CLK`) |
| Functional hold | `A_MEN` = `!bist_hold` on the program and capture macros, `s_men && !bist_hold` on the shared SRAMs |
| Read data | `dout` = `{u_shm1 A_DOUT, prog_rdata1, capmem_rdata, u_shm A_DOUT, prog_rdata}`; `pe_shm` has the new output `bist_dout` for its macro's `A_DOUT` |
| Shared SRAM | `pe_shm` drops its host read-ahead word while `bist_hold` is set, so a `DATA_R` after a test reads the macro and not a word from before the test |

With `mb_en` = `mb_hold` = 0 the macros see only their functional pins (`A_MEN` 1 or `s_men`,
`A_BIST_EN` 0), which is proved for every clock before the host's first MBIST command
([Formal on the chip](#formal-on-the-chip)).

### Host commands

| Code | Command |
|---|---|
| `0x48` MBIST | one byte `cfg` (as [Interface](#interface)); the bytes after it are the result bytes from byte 0, so the first one shows `busy` (`0x80 | cfg`) when the run started and the old byte 0 when it did not |
| `0x49` MBIST_R | result bytes 0 to 11 with auto increment; bytes 12 to 15 read 0, then byte 0 again (the index is the 4-bit STATUS index) |

Rules:

- MBIST starts nothing while any of the four run bits of CTRL is set, while a test runs, or
  for macro 5 to 7.
- While a test runs (`busy`), a CTRL byte leaves the run bits 0 (its soft reset bit works),
  and `PROG_W` and `DATA_W` of either core are dropped and set `wdrop`, as if a hart of
  that core ran. Other host traffic to the macro under test (`FRAME_W`, an armed capture, a
  line unit) is not refused; it is lost, and the host should wait for `done`.
- A soft reset neither stops a run nor clears the result bytes. The chip reset does both.
- The contents of the tested macro are gone. March with the solid background leaves 0x0000
  in every word (the state of the shared SRAM's power-up zero fill); with five backgrounds
  it leaves 0x00FF, so a run with the solid background last, or a chip reset, restores the
  zeros of the data memory and the frame buffer. The capture's record of which words hold
  entries is not changed by a test: arm the capture again before reading it.
- `pe_hostif` `state` is 6 bits (the unit's states are `S_MBIST` and `S_MBIST_R`).

### Chip tests (`test/test_mbist_chip.py`)

`make -B COCOTB_TEST_MODULES=test_mbist_chip`, PDK functional models, 7 of 7 pass (107 s):

| Test | What | Result |
|---|---|---|
| `test_all_macros_pass` | March C- and March SS, five backgrounds, each of the five macros, through `0x48`/`0x49`; result bytes, clock count, and the macro's contents read through the functional port afterwards (0x00FF) | 10 runs pass, 573,480 clocks in all, each run 4 + operations |
| `test_refused_while_a_hart_runs` | each of the four run bits alone: MBIST of every macro starts nothing, the hart keeps running, both program memories keep their words | pass |
| `test_run_blocks_start_and_writes` | during a run: CTRL with all run bits, `PROG_W`, `DATA_W`, a second MBIST | run bits stay 0, `wdrop` set, memories unchanged, the first run ends with pass |
| `test_soft_reset_during_run` | three soft resets in a run on macros 1, 0 and 2; soft reset after it; chip reset | the runs pass with the exact clock count, the result survives soft resets, the chip reset clears it |
| `test_firmware_after_mbist` | both algorithms on every macro, then the ALU and `ld`/`st` programs of `test.py` on core 0, a program with FIFOs and data memory on core 1, host `DATA_R`, a capture read from the capture SRAM | pass; a word the host had read ahead before the test reads 0 after it |
| `test_datasheet_rule_at_the_macros` (RTL) | the pins of the five macros at every clock edge of a March C- run on each: `A_BIST_EN` only at the selected macro, no operation on either port in the clock before and after it changes, `A_MEN` low during the test; for the shared SRAMs a host `DATA_R` stays open over the end of the run | 0 violations; `A_BIST_EN` for 10 x words + 2 clocks; 4,770 held functional requests on each shared SRAM |
| `test_fault_is_found` (RTL) | a cell stuck at 0 in the macro model, one macro at a time (words 1023, 300, 0, 900, 511) | FAIL with element 2, operation 0, the address, the bit and 2 failing reads; another macro passes meanwhile; the macro passes with the fault removed |

The two RTL-only tests read the hierarchy and are skipped at gate level.

Controls (`test/controls.sh`, names `mb_`): 20 of 20 caught (three at a time; the last run two at a time) on the RTL of 2026-11-14, before the collars. On the RTL with the collars (`834e279`) three of them no longer applied: the collars took the BIST clock (`sram_clk`) and each macro's read data (`.dout` of `u_mbc0` to `u_mbc4`), and the `pe_mbist` port list was realigned; `controls.sh` reports such a sed as NOT_APPLIED, never as caught. Rewritten for that RTL on 2026-11-18 and run again: 3 of 3 caught (`mb_dout_swapped`, `mb_bist_clk_off`, `mb_soft_reset_stops`). On the area-reduced RTL (`2ad37f2`, from `a4861cf` on) the wrappers drive `A_MEN` from a buffer of `men = !bist_hold`, so `mb_prog_not_held` and `mb_capmem_not_held` now set `men` to 1 (`1a8059d`); with the three above, 5 of 5 caught on that RTL (2026-11-18).

| Control | Change | Test that fails |
|---|---|---|
| `mb_prog_not_held`, `mb_capmem_not_held`, `mb_shm_not_held` | `A_MEN` without `bist_hold` in one wrapper | `test_datasheet_rule_at_the_macros` |
| `mb_hold_wrong_macro` | core 1 program held by `mb_hold[0]` | the same |
| `mb_en_swapped` | `A_BIST_EN` of macros 1 and 2 exchanged | the same |
| `mb_en_missing_prog1`, `mb_en_missing_shm1` | `A_BIST_EN` of one macro tied low | `test_all_macros_pass` (the contents after the run) |
| `mb_bist_clk_off` | `A_BIST_CLK` of the program macros tied low | `test_all_macros_pass` |
| `mb_dout_swapped` | `A_DOUT` of macros 1 and 2 exchanged (since the collars: at the `.dout` of `u_mbc1` and `u_mbc2`) | `test_fault_is_found` |
| `mb_big_wrong`, `mb_big_wrong_fault` | macro 3 taken as 512 words | `test_all_macros_pass` (clock count), `test_fault_is_found` (word 900) |
| `mb_no_run_refusal`, `mb_refusal_core0_only` | start without the run bit check, or with core 0's bits only | `test_refused_while_a_hart_runs` |
| `mb_index_off_by_one`, `mb_index_no_increment` | result byte index | `test_all_macros_pass` |
| `mb_cfg_alg_lost` | `cfg` bit 4 not passed on | `test_all_macros_pass` |
| `mb_ctrl_runs_in_test`, `mb_writes_in_test` | CTRL or the memory writes not blocked during a run | `test_run_blocks_start_and_writes` |
| `mb_read_ahead_kept` | the read-ahead word kept over a test | `test_firmware_after_mbist` |
| `mb_soft_reset_stops` | `u_mbist` reset by a soft reset | `test_soft_reset_during_run` |

In the first run three controls survived (`mb_en_missing_prog1`, `mb_en_missing_shm1`,
`mb_bist_clk_off`): the output of a macro that was never read is X in simulation, the
comparison is then X and no failing read is counted. The check of the contents after each
run was added for that and catches all three.

Modules that existed without the unit, run again with it (RTL, `NODUMP=1`), all pass: `test` 19,
`test_shm` 3, `test_capture_deep` 11, `test_core1` 5, `test_isa2` 12, `test_reset_state` 6,
`test_status_ext` 2, `test_reset_release` 4, `test_iss_chip` 1, `test_dly` 9, `test_usb_fs` 12
(84 tests). The standalone tests, controls and proof of the sections above were run again with the unit in the chip, with the same results (3 and 7 tests, 9 of 9 controls, 10 of 10 planted bugs).

### Formal on the chip

`formal/run_formal_por.sh` (`formal/pe_por_props.sv`, claim MBIST), log
`formal/logs/por_20261114_150601`:

- Claim: from the chip reset until the configuration byte of an MBIST command arrives
  (`byte_valid` in the MBIST host state), at the pins of all five macros `A_BIST_EN` = 0 and
  `A_BIST_MEN` = 0, `A_MEN` is 1 on the program and capture macros and equals the arbiter's
  request `s_men` on the shared SRAMs, and `mb_en` = `mb_hold` = 0 with the controller idle.
  Every chip input is free, as for the other claims of that script.
- The run-bit claim of that script now reads: a CTRL byte sets the run bits to its value,
  or to 0 while a test runs.
- Result: k-induction depth 2 PASS, PDR PASS, BMC 14 clocks PASS.
- Reachability (`REACH_MBIST`): the host's MBIST raises `A_BIST_EN` 38 clocks after reset,
  so the claim is about pins that can change.
- Planted bugs: 28 of 28 caught (the 23 without the unit and five new ones: `func_hold`
  reset to all ones, `A_BIST_EN` of the capture macro tied high, MBIST started by any host
  byte, `A_MEN` of a shared SRAM stuck at 1, CTRL starting harts during a test).

Other proofs touched by the new wrapper ports:

- `formal/run_formal_mbist.sh` with the unit in the chip: k-induction and BMC 20 PASS, 10 of 10 planted
  bugs (`formal/logs/mbist_20261114_140241`).
- `formal/run_formal_shm.sh` (the BIST ports of `pe_shm` tied off in `pe_shm_props.sv`):
  bounded, as without the unit. BMC
  134 clocks with the real zero fill, 12 and 17 clocks (half an hour) with the short fill,
  claims and invariants 16 clocks: PASS. The induction and PDR gave no answer in their
  time (UNDECIDED, as without the unit). Planted bugs: 9 of 10 caught; number 4 (the queue's age
  limit) gave no trace within the bounds and PDR no answer in 30 minutes
  (`formal/logs/shm_20261114_142758`).
- `formal/run_formal_coreiso.sh`: bounded, as without the unit. ABC `bmc3` passes 43
  clocks from reset in an hour, the reachability control finds core 1 differing between the
  copies at clock 38, 5 of 5 planted bugs caught with traces of 38 to 40 clocks
  (`formal/logs/coreiso_20261114_155446`). The script and its properties are unchanged.

### Area

Yosys 0.9, IHP typ liberty, hierarchy kept (`read_verilog`, `synth`, `dfflibmap`, `abc`,
`stat`; the macros are black boxes and not counted), commit 64af4d5 without and with the unit,
the same script:

| | Without, 64af4d5 | With `u_mbist` | Change |
|---|---|---|---|
| Cell area | 345,481 um^2 | 360,466 um^2 | +14,984 um^2 (+4.3 %) |
| Flip-flops | 2,893 | 3,024 | +131 (130 `u_mbist`, 1 host state bit) |
| `pe_mbist` | | 13,571 um^2 | |
| `pe_hostif` | 20,762 um^2 | 21,113 um^2 | +351 um^2 |
| Yosys warnings | 55 | 58 | three more of ABC's "The network is combinational" note (the three modules that were empty or new), no new kind |

`iverilog -Wall` gives one new line, "timescale for pe_mbist inherited from another file",
the note every other source file already has.

### Not covered by these measurements

The measurements of this section do not include hardening, the timing of the BIST bus and the `A_DOUT` buses after placement (the estimate of [Area and timing](#area-and-timing)), gate-level simulation, the host library (`host/pehost`) or an FPGA build. Later layouts and FPGA builds contain the self test ([revisions.md](revisions.md#hardening-runs)). `A_BIST_EN` has no timing arc, so STA does not check it: the rule is kept by the controller (one quiet clock on each side, proved) and checked at the macro pins in simulation.

## Limits

- The sections up to [Emergency path](#emergency-path-when-an-sram-fails) are from the
  standalone wrapper; the chip results are in [In the chip](#in-the-chip), with what they
  [do not cover](#not-covered-by-these-measurements). The ISS does not model host commands.
- In RTL simulation a read that returns X is not counted as a failing read (`bad` is X and
  the `if` does not take it). A macro whose output was never driven would so report "pass";
  silicon has no X. The chip test therefore also reads the macro's contents after a run.
- The fault models are behavioural; real defects (resistive opens, weak cells, timing-related
  faults at speed) are only covered as far as these models represent them. March SS is the
  strongest of the two for static faults; neither targets dynamic faults (two operations).
- The BIST write mask is always all ones: the bit-mask logic (`A_BM`) is not tested.
- The test runs at the core clock (50 MHz); it says nothing about margin at other speeds.

## How it got here

The steps are in [revisions.md](revisions.md).

- The unit was developed and verified on its own, then connected to the chip on `64af4d5`. The command codes `0x48` and `0x49` were free and `RTL_REV` stayed `0x03` at that step.
- When it was connected, the register bit count of `test_reset_release` went from 2,883 to 3,025 (11 bits of the fine USB edges that commit fd6911b had not entered, so the module failed on the commit before with 2,894; 130 of `u_mbist`; 1 of the host state).
- The first estimate, in `RTL_NEXT.md` (6,091 um^2, 65 flip-flops), had March C- only, one background and no clock count or failure syndrome.
- The control list was not re-run after that change until 2026-11-24, and the check meant to catch a stale list, `tools/ctl_apply.sh`, read this list with the wrong field order since `bef8af2` (2026-11-18) added the file column: it took the file letter for the sed script, so it reported four controls as not applied and passed the other five without applying them. The controls themselves applied to both files throughout; `tools/ctl_apply.sh` now reads the file column (and reports a sed that fails, `SED_ERROR`, instead of counting it as a change).
