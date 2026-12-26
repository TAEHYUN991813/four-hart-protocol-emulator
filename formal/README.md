# Formal proofs

## Power-on and stopped-hart safety (`run_formal_por.sh`, `pe_por_props.sv`)

**Claim.** A hart that is not executing has no effect outside the core. After a chip
reset, until the host sends START (a CTRL byte with a run bit set), nothing a hart could
do reaches a pin, a memory, a FIFO or another block, whatever the program memory holds.
At any later time, a hart whose run bit is 0 (or that is halted) changes neither its own
state nor anything shared.

The proof runs on the whole chip, `tt_um_taehyun9999_protocol_emulator`, read exactly as
synthesis reads it (no `FORMAL` define). Every chip input (`ui_in`, `uio_in`, `ena`, and
`rst_n` after the first clock) is free, and the read data of the program memory is free in
every clock (see [Model](#model)). The only assumption is that the first clock is in reset.

Result: **PROVED without a depth bound**, by k-induction and independently by PDR, in
seconds. Eleven planted bugs all fail with a trace from reset (nine in the first run below,
two added with the per-hart pin registers and the transmitter's soft reset).

Branch `int4` adds the RMII and SpaceWire line units ([docs/rmii.md](../docs/rmii.md),
[docs/spacewire.md](../docs/spacewire.md)): the RMII arm and start and the SpaceWire register
writes are sinks; before START `uo_out[4:1]` = 0, `uo_out[7:5]` = 0 and the RMII transmitter
idle until the host sends `FRAME_TX`, the SpaceWire transmitter off with D = S = 0; after a
soft reset TD+ = TD- is not claimed while SpaceWire drives those pins (its S-then-D reset
takes five clocks). Two planted bugs were added (RMII started by itself, SpaceWire
registers written without a hart): 15 in all.

Step 4 of branch `int9_line` removes the RMII line unit: the frame start and the receive arm
that the Protocol Block takes (`line_go`, `rx_arm` in `project.v`) are the sinks in its place,
before START `uo_out[7:1]` = 0, and the planted bug that started RMII by itself is replaced by
one that starts a frame without a request (`line_go`); the count stays 35.

Step 4a removes the SpaceWire line unit, and with it the planted bug that wrote its registers
without a hart (34). Step 4a2 adds the second Protocol Block, `u_pblock1` in core 1 (ADV 0): its
pins are in the wired AND of PAD like those of `u_pblock`; with no CTRL write by its owner since
reset or the last soft reset its CTRL is 0 and it drives no pin; its access strobes are 0
before START and in a clock in which harts 2 and 3 do not act; its half-clock units are off
as for `u_pblock`. One planted bug ties the reset of `u_pblock1` to 1 (`.rst_n`): 35 in all.

Branch `int5` adds the second core (its harts, strobes and peer FIFOs are claimed like core
0's; three more planted bugs, [evidence/docs_record_20261211/int5.md](../evidence/docs_record_20261211/int5.md)) and, in part D1, the delay
lines of P0 to P3 ([docs/dly.md](../docs/dly.md)). The claims named DLY in
`pe_por_props.sv`: before START the eight delay line registers are 0 and no line delays, so
reset leaves every line bypassed; `dlyw` is a strobe of a hart that acts, like the others;
after a clock in which no hart acted the registers keep their values, 0 after a soft reset;
a line delays only if its register had the enable bit one clock before, and none does in
the clock after a soft reset. The proof reads a tap as a wire (as every synthesis but the
hardening flow does), so `uio_out` and `uio_oe` are the pad registers whatever the lines
select, and the calibration value never comes in range: the claims about the line select
are about the registers and the soft reset, not about delays. Five planted bugs were added
(a `dlyw` without `exec`, an enable bit that resets to 1, a line select that resets to all
ones, a soft reset that leaves the registers, a line select that ignores the registers): 23
in all.

Branch `int6` adds a fractional tick generator per hart ([docs/tickgen.md](../docs/tickgen.md),
`u_tg0`, `u_tg1` in each core). The claims named TICK: before START all four generators hold
their reset values (stopped, N = k = M = 0, no pending tick, late flag clear); a generator
whose hart could not run in a clock (run bit 0 or halted) keeps its state across that clock;
after a soft reset all four hold their reset values. A generator counts in every clock while
its hart may run, not only in the hart's slot, so the claim is about the run bit and the halt,
not about `exec`; its writes and takes are gated by `exec` like the other channels, and its
only effect outside the hart is the late flag in STATUS. Four planted bugs were added (a
generator that counts while its hart is halted, a write without `exec`, a soft reset that
does not clear the generators, a pending tick after reset): 27 in all.

### What counts as a side effect

A hart acts in a clock only if it owns that clock (`slot`), its run bit is set, it is not
halted and the clock is not a soft reset: `exec` in `src/pe_core.v:136`. Every channel
through which a hart changes something is gated by `exec`:

| Channel | Where it lands | Gate |
|---|---|---|
| Register file write (its own 8 bytes, `{slot, rd}`) | core | `pe_core.v:146` |
| Hart registers pc, lr, tmr, per, frozen, z, c, halted, late, crc, poly | core | `pe_core.v:467`, `:497`; `pe_hart_regs.v:61` |
| `pin_out`, `pin_oe` | chip pins `uio_out`, `uio_oe` (`project.v:143-144`) | `pe_core.v:550-552` |
| `gpo` | chip pins `uo_out[5:2]`, and `uo_out[7:6]` while Ethernet is off (`project.v:365`) | `pe_core.v:553` |
| `pel_ref_pin`, `pel_ref_pol` (launcher reference edge) | `pe_pel` | `pe_core.v:554-557` |
| `in_pop` (byte from the host FIFO) | `u_in_fifo` (`project.v:228`) | `pe_core.v:566` |
| `out_push` (byte to the host FIFO) | `u_out_fifo` (`project.v:239`); "not empty" is `uo_out[1]` | `pe_core.v:567` |
| `dm_we` (`st`) | data memory (`project.v:190`) or a frame-buffer byte (`fb_we`, `project.v:111`, `:257`) | `pe_core.v:568` |
| `rx_arm` (`rxarm`) | Ethernet receiver, which then writes the frame buffer (`project.v:98`) | `pe_core.v:570` |
| `tx_start` (`txframe`) | Ethernet transmitter, `TD+`/`TD-` on `uo_out[7:6]` (`project.v:334`) | `pe_core.v:571` |
| `cap_arm`, `cap_stop` (`capon`, `capoff`) | capture, which then writes the capture memory (`project.v:255-256`) | `pe_core.v:574-575` |
| `pel_arm` (`plaunch`) | launcher reservation, which later fires (`project.v:209`) | `pe_core.v:576` |

Not side effects, and why:

- **Reads.** A stopped hart keeps presenting addresses: `fetch_addr` (`pe_core.v:527`) to
  the program memory, which is read every clock (`pe_progmem.v:17-19`), and `dm_addr`
  (`pe_core.v:569`), which follows whatever word is in `ins` and moves the read ports of
  the data memory and the frame buffer. These change no state. The program memory is
  written only by the host (`project.v:126`, `pe_hostif.v:135`). `ins` takes the memory
  output every clock (`pe_core.v:531`); it is internal and left free.
- **Host commands.** CTRL sets the run bits and soft reset (`pe_hostif.v:282-285`).
  Soft reset clears the pins, `gpo` and `pel_ref` (`pe_core.v:541-547`), the hart
  registers with hart 1 starting at START1 (`pe_core.v:496`, `pe_hart_regs.v:49-50`), the
  FIFOs, the capture, the launcher and the receiver (`project.v:225`, `:238`, `:251`,
  `:349`, `pe_pel.v:115`). LINE_CFG, FRAME_TX, CAP_ARM, DATA_W and the other commands are host
  actions. The claims allow them and keep them apart from hart effects.
- **Autonomous blocks.** The launcher measures the period of its reference pin from reset
  on, with or without a hart. This is visible only through PEL_R and STATUS.
- **Deferred effects of an earlier `exec`.** A job that a hart started while it ran keeps
  going after the host clears its run bit: a pending launch fires (`pe_core.v:561`, the
  only pin write not gated by `exec`), a frame keeps going out, a capture keeps recording,
  an armed receiver keeps listening. Clearing the run bits cancels none of them. Soft reset
  cancels the launch, the capture, the receiver and a frame in transmission: `pe_eth_tx`
  (up to step 4 of branch `int9_line`) takes the soft reset as `clear` and is idle, with TD+ and TD- low, from the next clock
  (before branch `adv`, [revisions](../docs/verification.md#revisions), it had no soft reset input and the rest of the frame still went out).
  The proof allows exactly the launch fire on `uio_out`; it checks `uo_out[7:6]` while
  Ethernet is enabled only in the clock after a soft reset (not busy, TD+ = TD-). Before
  START no deferred job exists (POR 2, 3, 8).

### Properties

`pe_por_props.sv` instantiates the chip as `dut` and reads internal nets through probe
wires: one `// probe` line each, connected by Yosys `connect -nomap -set` after `flatten`
and before any optimization (Yosys reads no hierarchical references). The properties track
the slot owner themselves and derive "hart h may act" as
`slot == h && run[h] && !halted[h] && !soft_rst` from the host's run bits, not from `exec`.
START is the host decoder accepting a CTRL byte with a run bit set
(`u_host.state == S_CTRL && byte_valid && selected && rx_byte[1:0] != 0`). 33 asserts
(27 before branch `adv` added the per-hart pin registers and the transmitter's soft reset;
the header of `pe_por_props.sv` states the claims as they are now, and the line numbers
below are of the 27-assert version):

**POR**, in every clock from a chip reset until START (`pe_por_props.sv:214-227`):

1. `run == 0`: only a CTRL byte sets a run bit.
2. All eight core strobes are 0.
3. No request reaches a block unless the host made it ("sinks"): the data memory write
   port only with DATA_W, no frame-buffer store, capture arm and stop only from CAP_ARM and
   CAP_STOP, receiver arm only from RX_ARM, transmitter start only from FRAME_TX. These are
   checked at the block inputs in `project.v`, so a wiring path around the core strobes is
   caught too.
4. Hart 0 registers are all 0. Hart 1 registers are 0 except `pc1`, which equals the
   START1 value the host gave at the last soft reset (0 if none).
5. The register file is all 0.
6. `uio_out == 0` and `uio_oe == 0`: all eight protocol pins are inputs.
7. `uo_out[5:1] == 0` (`gpo` is 0, the core-to-host FIFO is empty), `uo_out[7:6] == 0`
   unless the host enabled Ethernet, and `gpo == 0`.
8. `pel_ref == 0`, the launcher holds no reservation and does not fire.

**STOP**, in every clock at any time, before or after START (`pe_por_props.sv:210`,
`:233-234`, `:240-254`):

1. The DUT's slot equals the slot tracked by the properties.
2. The run bits change only when the host's CTRL byte is accepted, and to its value.
3. If hart h may not act in a clock, its registers and its register-file bytes are the same
   in the next clock, or take the clear values on a soft reset (0, `pc1` = START1).
4. In a clock where neither hart may act (both run bits 0, or the owner is halted): no
   strobe fires and no request reaches a block unless the host made it; in the next clock
   `uio_oe`, `gpo` and `pel_ref` keep their values, `uio_out` keeps its value except the
   one bit a pending launch fires, all of them 0 after a soft reset, and `uo_out[1]` does
   not rise. Since v2 a launch armed with `pelsel.oe` changes one bit of
   `uio_oe` instead, and the property allows it there; since branch `int6` a `.h` pin write
   lands one clock after its instruction, and the claims about the pins leave that clock out. Since branch `int3` a pad in the staged state of the pad timing rule
   (released with output 1, `docs/dual_role.md`) completes its move in that clock, and
   after a soft reset `uio_out` is 1 for one clock at the pins that were driven high.

**PAD**, added in branch `int3` (`docs/dual_role.md`, Pad timing), at every pad (up to step 4 of
branch `int9_line`: outside the pins the USB line unit owned):

1. A pad changes its output and its enable bit at the same edge only from (enable 0,
   output 1) to (enable 1, output 0).
2. A driven pad shows exactly the wired AND of the two harts' pin registers: enabled only
   where a hart enables the pin, and its output is high only where one hart drives high and
   none low.
3. The staged state (enable 0, output 1) lasts one clock, and the next clock shows the
   wired AND.

Planted bugs 12 and 13 remove one half of the rule each (release -> high, high ->
release with both bits at once) and are caught by PAD 1.

`uo_out[0]` (MISO) is not asserted: it is the host's own protocol. What it can report about
the core (STATUS, FIFO_R, DATA_R, CAP_R) is state that the claims pin to its reset value or
to host writes.

### Choices where the claim was open

- **"Before START"** is defined by the host command, not by the run register, so a design
  whose run bits come up set (planted bug 2) fails instead of passing vacuously.
- **Halted harts** count as not acting, so STOP covers more clocks than "run bit 0".
- **Shared outputs** are checked only in clocks where neither hart acts. While the other
  hart runs, the pins are its to change; the hart's own state is still checked (STOP 3).
- **Deferred jobs** are named exceptions, not hidden: only the launch fire is allowed on
  `uio_out`, and only `uo_out[7:6]` with Ethernet enabled is left unchecked.
- **Chip reset** (`rst_n`) is free after the first clock. Every reset restarts the POR
  window. The blocks are reset by `rst_s`, which the reset synchronizer of `src/project.v`
  (branch `int5b`) releases two clocks after `rst_n`; the claims hold in every clock in
  which `rst_s` is high, and the registers of the property file are reset by it too
  (probe `rst_i`). With `async2sync` the first such clock is step 3, so the default BMC
  depth went from 12 to 14 and the reachability trace from 36 to 38 clocks.

### Model

- **Program memory.** The SRAM macro is a black box in `src/`. The proof replaces it with
  a module whose read data is `$anyseq`, a fresh free word in every clock. This covers any
  content, the undefined words after power-on, and even a memory that returns garbage.
- **Clock.** One step is one rising edge (`async2sync`, as in the other proofs). The two
  falling-edge flip-flop groups of that RTL (`project.v:46-54`, the Ethernet receive synchronizer, and
  `pe_eth_tx.v:136-139`; branch `mem512`) are stepped with the rising edge. They feed only the receiver
  input and `TD+`/`TD-`, outside every asserted net.
- **Gate level.** The proof is on the RTL. `run_equiv_gl.sh` proves the hardened netlist
  sequentially equivalent on `uo_out`, `uio_out` and `uio_oe`, with the SRAM macros cut
  out of both sides ([Gate-level equivalence](#gate-level-equivalence-run_equiv_glsh)).

### Running

```
formal/run_formal_por.sh [bmc_depth=14] [timeout_s=3600] [bmc3_frames=48]
```

Tools: `YOSYS`, `SMTBMC`, `ABC`, z3 and `python3` (see [Tools](#tools)). Logs go to
`formal/logs/por_<timestamp>/`.

1. k-induction (smtbmc, z3, depth 2): unbounded proof, with step 3 as its base case.
2. PDR (ABC `pdr` on the AIG of the same design): an independent unbounded proof.
3. BMC from reset (smtbmc, 12 clocks).
4. Reachability control (`-D REACH`): one extra assert, `uio_oe == 0`, must fail, that is,
   the host can send START over SPI and a running hart then drives a pin. This shows the
   claims are about a design that can act. The trace needs 36 clocks; smtbmc took 5 minutes
   for the first 27, each clock slower than the last, so this step uses ABC `bmc3`. The
   failing output is mapped back to its assert through the Yosys witness map, and the step
   passes only if it is the REACH assert.
5. Planted bugs: each one is applied to a copy of `src/` and must break the proof, by a
   trace from reset (smtbmc to 8 clocks, else ABC `bmc3` to 48), else by failing the
   k-induction step.

### Results

Run `formal/logs/por_20261111_104534`, RTL of mem512 `a7ad57f`, 2026-11-11: 179 s for the
whole script, one process, on a shared machine at load average 37 (32 cores). An identical
run at lower load took 76 s. Times are wall clock and include the Yosys front end.

| Step | Engine | Result | Time |
|---|---|---|---|
| k-induction, depth 2 | smtbmc + z3 | PROVED (inductive at step 1) | 3 s |
| PDR, 27 properties, 3271 latches | ABC `pdr` | PROVED | 33 s (4.6 s in `pdr`) |
| BMC from reset | smtbmc + z3 | PASS, 12 clocks | 17 s |
| Reachability control | ABC `bmc3` | fails as intended: START, then `uio_oe` set at clock 36 | 35 s (12 s in `bmc3`) |

Planted bugs (all caught; the failing asserts are lines of `pe_por_props.sv` as reported):

| # | Change | What it breaks | Caught by | Failing asserts |
|---|---|---|---|---|
| 1 | `pe_core.v:550` `if (exec)` to `if (1'b1)` around the pin, gpo and pel_ref update | a stopped hart writes the shared outputs | BMC, 3 clocks | 225, 252 |
| 2 | `pe_hostif.v:213` run reset value 0 to 1 | hart 0 runs from power-on without START | BMC, 1 clock | 214 |
| 3 | `pe_core.v:146` register file `we` without `exec` | a stopped hart writes its registers | BMC, 3 clocks | 219, 247 |
| 4 | `pe_core.v:497` hart 1 register `we` = `slot` | hart 1 state changes while stopped | BMC, 3 clocks | 218, 246 |
| 5 | `pe_core.v:568` `dm_we` without `exec` | a stopped hart stores to the data memory | BMC, 2 clocks | 215, 216, 233, 234 |
| 6 | `pe_core.v:576` `pel_arm` without `exec` | a stopped hart arms a launch | BMC, 2 clocks | 215, 233 |
| 7 | `pe_core.v:136` hart 0 `exec` uses `run[1]` | hart 0 runs when only hart 1 is started | `bmc3`, 35 clocks | 233 |
| 8 | `project.v:111` `fb_we = dm_fb`, without `dm_we` | the frame buffer is written wherever a stopped hart's stale word points | BMC, 2 clocks | 216, 234 |
| 9 | `pe_hostif.v:269` CAP_ARM (0x31) sets `run` | a host command other than CTRL starts a hart | `bmc3`, 19 clocks | 214 |

Bugs 7 and 9 need a host command over SPI first, beyond the 8-clock BMC, so `bmc3` finds
them. No bug needed the k-induction fallback.

### Not covered

- The content of MISO, and `uo_out[7:6]` while Ethernet is enabled (see above).
- Up to step 4 of branch `int9_line`: `uio_out[1:0]` and `uio_oe[1:0]` while the host had
  selected the USB line unit (`LINE_CFG` bit 4): that setting handed D+ and D- to the unit.
  Since step 4 there is no such unit and every pad is checked.
- Real SRAM timing. (The gate-level equivalence proof covers any SRAM content: it cuts the
  macros out and leaves their read data free.)
- The exact timing of the falling-edge flip-flops (stepped with the rising edge).

## Other proofs in this folder

| Script | What it proves |
|---|---|
| `run_formal.sh` | `pe_fifo` properties, 24-clock BMC, a reachability control and 4 planted bugs; on the area-reduced RTL the induction step holds at step 7, an unbounded proof (`logs/fifo_20261119_005637`) |
| `run_formal_capture.sh` | `pe_capture` (default and deep mode, trigger, pre-trigger) against a reference model, unbounded (ABC `dprove`), three reachability traces and 15 planted bugs (`docs/capture.md`) |
| `run_formal_pel.sh` | five launch rules of `pe_pel`, the hart a fire goes to, and the estimator update without a wrap (property 6: per never moves away from the measured interval; a consistent interval gives the update of the RTL header computed on wide integers), k-induction and BMC, 8 planted bugs |
| `run_formal_pelper.sh` | `pelper` (v4): integer, fraction, integer read two clocks apart with equal integers are the period estimate of one clock (and hi, integer, fraction, integer, hi all 23 bits), for reference edges at least 8 clocks apart; and `pe_core` executes three such words two clocks apart without a stall, each byte into its register; k-induction and BMC, 4 controls, 3 planted bugs. On the RTL in `src/` it ended in PELPER_ALL PASS on 2026-12-24 (06:18, the run described below; its records are not in this repository yet) |
| `run_formal_eth_rx.sh` (the submitted chip, branch `int8_su_tests`; removed with `pe_eth_rx` in step 4 of branch `int9_line`) | `pe_eth_rx` buffer-write safety, k-induction, 6 planted bugs |
| `run_formal_rmii.sh` (removed with `pe_rmii` in step 4 of branch `int9_line`) | `pe_rmii`: TX_EN high exactly while a frame is sent and only after a start, TXD 00 while TX_EN is low, the receiver only while the transmitter is idle, buffer writes, soft reset; k-induction, BMC and ABC `bmc3`; 5 planted bugs ([docs/rmii.md](../docs/rmii.md)) |
| `run_formal_usb_fs.sh` (the submitted chip, branch `int8_su_tests`; removed with `pe_usb_fs` in step 4 of branch `int9_line`) | `pe_usb_fs` line rules (stuffing on the line, bit lengths, three bits = 250 ns, SE0 170 ns, buffer writes, one direction at a time), k-induction and BMC; loopback of any 2-byte packet, any handshake and a DATA packet with its CRC16 through a second copy (`pe_usb_fs_loop.sv`), ABC `bmc3`; 10 planted bugs ([docs/usb_fs.md](../docs/usb_fs.md)) |
| `run_formal_iso.sh` | hart 1 cannot change hart 0, including hart 0's own pin registers (two-copy miter, k-induction and PDR), 4 planted bugs; since branch `int5` also the late register write of a load (it never writes the bank of the hart that owns the clock; the load byte, the SRAM grant and skip are channels like the FIFOs), 5 planted bugs; since part D1 the byte `dlyr` returns is a channel too, and hart 0's `dlyw` strobe, register number and byte are claimed equal; since branch `int6` the state of hart 0's tick generator (N, the counter, k, M, the accumulator, the carry, the pending tick, the late flag) is claimed equal, 9 planted bugs (4 on the generator: a write or a take in hart 1's clock, hart 0 reading hart 1's `ready`, hart 0's generator stopped by hart 1's halt) |
| `run_formal_pad_pb.sh` | the whole chip (`src/` as it is, SRAM macros as blackboxes) with cut points at `u_pblock`, `u_pblock1` (the second Protocol Block, core 1), `u_core1` and the own pin drives of `pe_core`: P1, while the Protocol Block enables P4 and P5 and nobody else touches them (the harts and `u_pblock1` included), `uio_out[5:4]` follows the Protocol Block one clock later whatever core 1 does on P0 to P3; P2, a low from core 1 on P4 makes it 0, a high from core 1 alone (with `u_pblock1` not enabling P4) leaves the Protocol Block's value (wired AND; two Protocol Blocks on one pin are `run_formal_pb_merge.sh` M2); BMC 24 half-clock steps (k-induction did not close on the whole chip), 3 planted bugs in `src/` (`pe_pad.v` flip without `others_low`, `project.v` core 1's low[3] wired to P4, `pe_pad.v` P4 taking P3's value), all caught ([spacewire.md](../docs/spacewire.md)) |
| `run_formal_pad_pb_model.sh` | the same P1 and P2 on `pe_pad.v` with a copied model of its inputs (`pe_core.v` and `project.v` lines, both Protocol Blocks; MODEL_STALE when a copied line changes): k-induction depth 8 half-clock steps and BMC 24 half-clock steps, 3 planted bugs (two in `pe_pad.v`, one in the model wiring), all caught |
| `run_formal_tickgen.sh` | `pe_tickgen` alone (branch `int6`, [docs/tickgen.md](../docs/tickgen.md)): every period N or N + 1 counted clocks, no tick while stopped or frozen, the ready, pending and late rules, the accumulator below M, and (BMC) M ticks in exactly M N + k clocks; k-induction and BMC, 11 planted bugs |
| `run_formal_shm.sh` | `pe_shm` (branch `int5`, the shared SRAM of a core) against a model that keeps one word chosen by the solver (`sram_track_stub.v` in place of the macro): READ a granted load, a host read and the line-unit cache return the last write accepted for the word (hart store, host write, receiver word entering the queue) or 0 after the zero fill; GRANT a hart is refused only at an edge with a host request, a queued receiver word or a running transmitter; QUEUE a pushed word reaches the SRAM within NQ = 40 clocks; CACHE the words the transmitter lacks are read within 10 clocks; FILL the fill is over at 128 clocks. Environment as the top level guarantees it (host at most one request in 8 clocks, no transmitter during the zero fill, transmitter at most one word per 8 clocks, soft reset stops the transmitter); data bytes abstracted to 00/FF (`pe_shm` only moves them). BMC 134 clocks from reset with the real fill, BMC 12 and a deeper BMC (as far as half an hour goes) with the fill shortened to 4 clocks, the claims with strengthening invariants (BMC 16, ABC `pdr` and `ind`: unbounded attempts), a reachability trace (a load served from the queue), 10 planted bugs; results in `evidence/docs_record_20261211/int5.md` |
| `run_formal_coreiso.sh` | branch `int5` part A, core isolation: two copies of the whole chip with the same pins, host link and reset, the same read data from core 0's program SRAM, core 0's shared SRAM and the capture SRAM (`sram_free_stub.v`), and free, independent read data from core 1's two SRAMs; with the channels assumed equal (the peer FIFO byte and flags core 0 sees, the launcher's busy and fire), core 0's slot, instruction, both harts' registers and pin registers, register file, late load write, SRAM requests, FIFO counts, capture and line units are equal in both copies, and a `gpo`/`pelsel` write or launcher arm of core 0 always lands. Bounded, not unbounded: ABC `bmc3` from reset (42 clocks in an hour; a hart can start at clock 36), a reachability control (core 1 differs at clock 36) and 4 planted bugs caught by traces of 36 to 38 clocks (core 1 winning `gpo` or `pelsel`, a capture arm of core 1 reaching the capture, core 1's `txb` pushing into core 0's input FIFO). k-induction (depth 4) fails and `pdr` gave no answer in an hour (no counterexample up to frame 58); results in `evidence/docs_record_20261211/int5.md`. A proof without a bound, for this direction and the three others, is in `evidence/noninterference_8c316b21_20261225`; it also found that this check's list of shared signals lacks `pel_fire_oe`, and that its claim that every launcher arm of core 0 lands does not hold when core 1 chooses another reference. Neither is a fault of the chip, and neither shows within this check's bound. Since part D1 the delay line registers are one more channel (the byte core 0's `dlyr` port shows is assumed equal), a `dlyw` of core 0 is claimed to land, and a fifth planted bug lets core 1 win such a write |
| `run_equiv_fsm.sh` | yosys FSM re-encoding leaves the outputs of `pe_hostif` and `pe_spw` unchanged (and of `pe_eth_tx` and `pe_usb_fs` until step 4 of branch `int9_line`) |
| `run_equiv_gl.sh` | the hardened netlist is sequentially equivalent to the RTL after reset, at the chip pins and at the pins of every SRAM macro (with `CUT_DLY=1` also of every delay cell of the delay lines) ([below](#gate-level-equivalence-run_equiv_glsh)) |
| `run_equiv_gl_mutants.sh` | control for `run_equiv_gl.sh`: the same proof, unchanged, on copies of the netlist with one standard cell changed (type, input pins swapped, input tied to a constant); every copy must fail, the unmodified copy must pass (`docs/verification.md`, section 5). One table of changes per netlist, chosen by its md5: `7c40aac` and `int3` |
| `replay_mutants.sh` | for a copy that `run_equiv_gl_mutants.sh` leaves undecided: builds the same miter (`run_equiv_gl.sh` with `AIG_BUILD_ONLY=1`, which also writes `miter.map`), turns the dump of one RTL test (default `test_shm_dummy_read_no_steal`) into input vectors with `vcd2stim.py`, and simulates the miter with `aigsim` (oss-cad-suite); a step where the miter's bad output is 1 and its constraint has not been 1 is a trace from reset, and the vector file is the witness. The unmodified copy is always replayed as the control and must show no such step |

<a id="the-fifteen-scripts-on-the-src-of-this-tree"></a>
### The fifteen scripts on `333edc3a` (int8_su)

These are not runs on the RTL in `src/` (v4, `8c316b21`). Of these scripts, only those of the evidence folders [formal_src_8c316b21_20261223](../evidence/formal_src_8c316b21_20261223) and [formal_iso_pel_v4_20261224](../evidence/formal_iso_pel_v4_20261224) have run on it; for the other 20, the Protocol Block (shift unit) scripts among them, a registered run on the RTL in `src/` on 2026-12-24 with its additions is in [formal_rest_8c316b21_20261224](../evidence/formal_rest_8c316b21_20261224): 17 pass as whole scripts. First results that were not PASS are kept beside their reruns: capture FAIL (planted bug 14 not caught within the script's limit; 19 of 19 on its rerun); su_pins and su_fast stopped at the 3600 s limit (PASS when run with bitwuzla); su_line and su_rbp stopped at a tool crash (bus error) before any check (PASS when run again), su_hm likewise (PASS with bitwuzla); su_ctlrej and su_adv0 stopped by hand with no verdict (su_ctlrej PASS with bitwuzla). su, su_rxn and su_adv0 never passed as one run: their BMC, cover and planted-bug steps pass with bitwuzla, and the k-induction step (depth 4) was solved one property at a time with bitwuzla 0.9.1, the properties that did not finish split into cases that cover every state (each split checked by a cover query that is unsat): su_rxn 25 of 26 properties unsat at once and property 18 unsat in all 1,248 of its cases; su 50 of 52 unsat at once, property 23 unsat in all 768 of its cases, and property 25 unsat in all 768 of its cases (702 directly, 66 after a further split); su_adv0 50 of 52 unsat at once and properties 23 and 25 unsat in all 768 cases each. No case was sat and no property has a counterexample; by `judge.py` these three scripts count as FAIL. A rerun of all three splits from the start on one machine is registered and running. \
All fifteen ran on `src/` `cd2dce25` (int8_su: the shift unit; worktree at `ed0081d`), that is `333edc3a` without the two `PL_TIMING_DRIVEN` lines of `src/config.json`, so the same Verilog, one after another, 2026-11-20 01:17 to 11:33, each log with its src stamp. \
Each folder's `summary.txt` is what the script printed (`run_formal.sh` and `run_formal_capture.sh` keep theirs as `run_formal.log` and `run_formal_capture.log`). \
Every script ended in PASS:

| Script | Log | Verdicts | Planted bugs caught |
|---|---|---|---|
| `run_formal_su.sh` | `logs/su_20261120_011713` | k-induction (step 2), BMC 20 with and without the stuffing property | 9 of 9 |
| `run_formal_iso.sh 12 7200` | `logs/iso_20261120_044547` | k-induction (step 3), PDR 38 s, BMC 12, reachability control | 13 of 13 |
| `run_formal_por.sh` | `logs/por_20261120_051925` | k-induction (depth 2), PDR 100 s, BMC 14, reachability control (a started hart drives `uio_oe` at clock 38) | 36 of 36 |
| `run_formal_coreiso.sh` (`MTMO=7200`) | `logs/coreiso_20261120_082354` | BMC 43 clocks from reset (bounded, no unbounded proof), reachability control 38 clocks | 6 of 6, each by a trace of 38 or 40 clocks |
| `run_formal_shm.sh` | `logs/shm_20261120_021055` | BMC 17 clocks with the short fill and 134 with the full fill, claims and invariants 16 clocks, reachability control; PDR undecided, as before | 9 of 10 (number 4, the queue's age limit, undecided as before) |
| `run_formal_mbist.sh` | `logs/mbist_20261120_015350` | k-induction (step 3), BMC 20 | 18 of 18 |
| `run_formal_mbist_col2.sh` | `logs/mbist_col2_20261120_015515` | k-induction (step 7) and BMC 40 for `BIG` 1 and 0 | 8 of 8 |
| `run_formal_usb_fs.sh` | `logs/usb_fs_20261120_015658` | k-induction (step 9), BMC 24, `bmc3` 100, loopback 135 and 220 clocks | 13 of 13 |
| `run_formal_tickgen.sh` | `logs/tickgen_20261120_014638` | k-induction (step 3), BMC 24 and 30 | 11 of 11 |
| `run_formal.sh` | `logs/fifo_20261120_013149` | induction step proven at step 7 (unbounded), reachability control | 4 of 4 |
| `run_formal_capture.sh` | `logs/capture_20261120_020336` | unbounded proof 38 s, reachability trace of 34 clocks | 19 of 19 |
| `run_formal_pel.sh` | `logs/pel_20261120_013225` | k-induction (step 2), BMC 24 | 8 of 8 |
| `run_formal_eth_rx.sh` | `logs/eth_rx_20261120_013156` | k-induction | 6 of 6 |
| `run_formal_rmii.sh` | `logs/rmii_20261120_013159` | k-induction (step 22), BMC 24, `bmc3` 100 | 5 of 5 |
| `run_formal_spw.sh` | `logs/spw_20261120_013216` | k-induction (step 22), BMC 24, `bmc3` 100 | 4 of 4 |

Deeper core isolation BMC, 2026-11-23 (`run_coreiso_bmc_deep.sh 48 32400`, the miter of `run_formal_coreiso.sh` with only its main `bmc3`, Yosys 0.55, on `src/` `333edc3a`): no counterexample in 46 clocks from reset (frames 0 to 45); it asked for 48 and stopped at the 9-hour limit (32,400 s, frame 44 alone took 22,176 s), max RSS 0.7 GB, `logs/coreiso_bmc48_20261123_003831`. A hart can start at clock 38, so the bounded check now covers 8 clocks of running harts (5 at 43 clocks). Still bounded: no reachability control and no planted bugs in this run (those are the ones of the table row above). \

"Caught" is the script's own verdict: a planted bug counts as caught when the k-induction, PDR or BMC run of the script fails on it. \
A failure of the induction step alone does not show that the bug can be reached from reset; which of the caught bugs also have a trace from reset is counted [below](#planted-bugs-with-a-trace-from-reset).

### Planted bugs with a trace from reset

Of the 169 planted bugs the fifteen scripts catch, 113 fail with a trace from reset in the script itself (BMC, ABC `bmc3`, a base case or `dprove`), and 56 fail in the induction step only. \
Each of these 56 was searched again from reset with the same properties and the same changed file: smtbmc BMC from reset, or ABC `bmc3` on the script's own AIG, with a limit of 7,200 s per search. \
A trace from reset shows that the bug can be reached from reset; "none" means no trace up to the depth given, not that none exists. \
Each search path has a control at least as deep as its traces: a no-op change (one trailing space added to a line of the same file, the circuit unchanged) gives no trace on it. \
For the Ethernet receiver the no-op change gives a `bmc3` trace at frame 0, so that path is void there and only its BMC from reset counts, as in the earlier search on `c74b3267`. \
The hart isolation, shift unit and power-on searches ran on `src/` `333edc3a`, the `src/` of this tree, on 2026-11-20; the other four reuse the searches on `c74b3267` of 2026-11-19 and 20, because their scripts and every file the scripts read are the same in both trees.

| Script | Caught by the induction step only | Trace from reset | None up to the depth reached | Search | No-op control |
|---|---|---|---|---|---|
| `run_formal_iso.sh` | 13 | all 13, BMC steps 2 to 9 | | smtbmc BMC from reset, 12 steps | number 14: BMC 12, no trace |
| `run_formal_su.sh` | 8 | all 8, BMC steps 2 to 9 | | smtbmc BMC from reset, 40 steps | number 10: BMC 40 and `bmc3` 200, no trace |
| `run_formal_por.sh` | 9 | 11, 22, 26 and 36 at 54 clocks, 32 at 69 clocks | 16 (96 clocks), 23 (110), 31 (109), 33 (109) | ABC `bmc3` from reset on the power-on AIG | number 37: `bmc3` 100 clocks, no trace |
| `run_formal_pel.sh` | 8 | all 8, BMC steps 2 to 38 and number 7 by `bmc3` at 45 clocks | | smtbmc BMC 40, then `bmc3` | number 9: BMC 40 and `bmc3` 60, no trace |
| `run_formal_eth_rx.sh` | 6 | 3 and 5, BMC step 3 | 1, 2, 4, 6 (BMC 40 steps) | smtbmc BMC from reset, 40 steps (`bmc3` void) | number 7: BMC 40, no trace; `bmc3` trace at frame 0 |
| `run_formal_mbist.sh` | 10 | 6, 7, 15 and 17 at 517 to 519 clocks | 8, 9, 10, 14, 16, 18 (650 to 781 clocks) | smtbmc BMC 40, then `bmc3` | number 19: BMC 40 and `bmc3` 540, no trace |
| `run_formal_mbist_col2.sh` | 2 | | 4 (965 clocks), 5 (948) | smtbmc BMC 40, then `bmc3` | none run (no trace to check) |

In all, 153 of the 169 caught planted bugs have a trace from reset; for the other 16 no trace was found up to the depth in the table. \
One row per bug, with its search, depth, time and log, is `reset_traces.tsv` of [`evidence/reset_traces_int8_20261120`](../evidence/reset_traces_int8_20261120), and the controls are its `controls.tsv`.

### The fourteen scripts on `c74b3267`

All fourteen ran again on the `src/` of the tree before the shift unit (`c74b3267`, the declaration fix of `a3aed55`; one worktree of `3c7a8cf`), 2026-11-19 06:47 to 09:48, each log with its src stamp. Every script ended in PASS:

| Script | Log | Verdicts | Planted bugs caught |
|---|---|---|---|
| `run_formal_iso.sh 12 7200` | `logs/iso_20261119_064751` | k-induction (step 3), PDR 28 s, BMC 12, reachability control | 10 of 10 |
| `run_formal_por.sh 14 7200` | `logs/por_20261119_071626` | k-induction, PDR 102 s, BMC 14, two reachability controls | 33 of 33 |
| `run_formal_coreiso.sh` (`MTMO=7200`) | `logs/coreiso_20261119_064751` | BMC 43 clocks from reset (bounded, no unbounded proof), reachability control 38 clocks | 5 of 5 |
| `run_formal_shm.sh` | `logs/shm_20261119_064751` | BMC 17 clocks with the short fill, claims and invariants 16 clocks, reachability control; induction and PDR undecided, as before | 9 of 10 (number 4, the queue's age limit, undecided as before) |
| `run_formal_mbist.sh` | `logs/mbist_20261119_092005` | k-induction (step 3), BMC 20 | 18 of 18 |
| `run_formal_mbist_col2.sh` | `logs/mbist_col2_20261119_092101` | k-induction (step 7) and BMC 40 for `BIG` 1 and 0 | 8 of 8 |
| `run_formal_usb_fs.sh` | `logs/usb_fs_20261119_092209` | k-induction (step 9), BMC 24, `bmc3` 100, loopback 135 and 220 clocks | 13 of 13 |
| `run_formal_tickgen.sh` | `logs/tickgen_20261119_092601` | k-induction (step 3), BMC 24 and 30 | 11 of 11 |
| `run_formal.sh` | `logs/fifo_20261119_093015` | induction step proven at step 7 (unbounded), reachability control | 4 of 4 |
| `run_formal_capture.sh` | `logs/capture_20261119_093021` | unbounded proof 20 s, traces of 34, 70 and 514 clocks | 19 of 19 |
| `run_formal_pel.sh` | `logs/pel_20261119_091344` | k-induction (step 2), BMC 24 | 8 of 8 |
| `run_formal_eth_rx.sh` | `logs/eth_rx_20261119_092355` | k-induction | 6 of 6 |
| `run_formal_rmii.sh` | `logs/rmii_20261119_092357` | k-induction (step 22), BMC 24, `bmc3` 100 | 5 of 5 |
| `run_formal_spw.sh` | `logs/spw_20261119_092411` | k-induction (step 22), BMC 24, `bmc3` 100 | 4 of 4 |

`run_formal.sh` and `run_formal_capture.sh` print to the terminal only; their folders hold that output (`run_formal.log`, `run_formal_capture.log`) and its first 33 lines, the src stamp the script printed, as `src_stamp.txt`, the same layout as `logs/fifo_20261119_005637` and `logs/capture_20261119_010048`.

## Gate-level equivalence (`run_equiv_gl.sh`)

```
PDK_ROOT=<IHP PDK> [REPO=<tree whose src/ is the RTL>] [CUT_DLY=1] formal/run_equiv_gl.sh <netlist> [out_dir]
```

One miter of the RTL (`src/`, after yosys' `fsm` pass) and the hardened netlist (standard
cells from the liberty file). Reset is held for steps 0 to 2, one step is one clock edge
(`clk2fflogic`), all inputs are free afterwards, and `uo_out`, `uio_out` and `uio_oe` are
compared on every step from step 4 on. The header of the script has the full method.

**SRAM macros are cut out.** Every instance of a `(* blackbox *)` module of `src/` (the
port-only SRAM macros) is removed from both sides by
instance name with `expose -evert`; the two sides must have the same instances with the same
types, or the script stops. The 16 input pins of an instance (clock, enables, address, write
data, bit mask and the BIST pins: 92 bits for a 512x16 macro) become outputs, compared on
every step from step 0 on. Its read data `A_DOUT` becomes one free input that the RTL and the
netlist instance of the same name share.

The proof then says: whatever the macros return, the two designs drive the same chip pins
and the same macro pins. That loses nothing against the earlier version, which had the PDK
functional model on both sides: an instance of the same type is the same PDK cell on both
sides, a deterministic machine whose read data depends only on its content at power-on and
on what its pins were driven with. With the same content at power-on in both chips and the
same pin values on every step, it returns the same read data, so a real run of the two chips
is one of the runs the proof covers. No property of the macro is assumed. In particular the
synchronous read is not: the free read data may change on any step, while a real macro
changes it only after a rising `A_CLK`, so the real behaviour is a subset of what is
covered. The proof covers any memory content, where the earlier version started every word
at zero. The macro pins are compared from step 0, not step 4, so that a write while reset
is held would also have to be the same. Whether the macro does what its model says (its
timing, the silicon) is outside this proof, as before.

**Why.** The functional model put each macro's 8,192 memory bits and 16-bit read register
into both sides as flip-flops, and `clk2fflogic` gives each flip-flop bit two latches. On the
`int3` netlist (two macros) that was 16,416 flip-flop bits of memory per side next to about
3,200 of the design, and a miter of 78,357 latches, 84 % of them memory. Signal correspondence
took 4,854 s for a 21 % reduction and `dprove` did not end in the 4-hour limit
([`logs/equiv_gl_20261112/cause.txt`](logs/equiv_gl_20261112/cause.txt)). With the macros cut
the miter has 12,709 latches.

**Lemmas on the state machines.** The macros were not the only obstacle on `int3`. The USB
line unit (since `int2`) has a state machine that yosys' `fsm` pass recodes one-hot, on both
sides. Two one-hot implementations may differ on the unreachable states that are not one-hot,
so induction cannot start from the state bits; with the lemma on the host state machine only,
signal correspondence removed 5.5 % of the latches and `dprove` had not ended 25 minutes
later (`logs/equiv_gl_20261112/int3_hostlemma_only/`). The lemma now covers `LEMMA_FSMS`
(default `u_host u_eth u_usb`, the machines that `run_equiv_fsm.sh` covers): the binary host
state equals the netlist's bit by bit, as before; for a one-hot machine the lemma is only that
the RTL state is one-hot, and signal correspondence matches the bits. A lemma that also
equated the one-hot bits of both sides let the main proof pass, but PDR left that lemma
undecided after 1,800 s (`logs/equiv_gl_20261112/int3_eq_lemma/`).

**Results** (2026-11-12, script of this branch, tools as in [Tools](#tools); one proof at a
time on a shared machine at load average 22 to 24 at the start and end of each run, 32 cores; times wall clock including the
Yosys front end; logs in [`logs/equiv_gl_20261112/`](logs/equiv_gl_20261112/)):

| Netlist | RTL | Macros cut | Miter latches / AND nodes | Lemma (PDR) | Main | Time | Before (functional model) |
|---|---|---|---|---|---|---|---|
| `7c40aac`, md5 `06966f3f` | `mem` `src/` | 1 | 11,763 / 83,055 | PROVED, 1.1 s | PROVED | 219 s | PROVED, 1,070 s; miter 44,579 / 231,727 |
| `int3` `422ec10`, md5 `0a081fd1` | `int3` `src/` | 2 | 12,709 / 92,219 | PROVED, 1.7 s | PROVED | 289 s | not finished in 4 h; miter 78,357 / 390,056 |
| `int5b` hardening H1 (`617cb98`), md5 `e620f13b` | `int5b` `src/` (`7db2927`) | 5 | 10,239 / 88,047 | PROVED, 2.25 s | PROVED | 246 s | not run |
| `int5d` hardening H4d (`2401643`), md5 `d5b3ea52` | `src/` of `bea5db6` (Verilog as `dbf86bc`) | 5 | 10,819 / 91,580 | PROVED, 1.55 s | PROVED | 315 s | not run |
| the same, `CUT_DLY=1` | the same, with `PE_DLY_CELLS` | 5 and 1,144 delay cells | 10,819 / 94,483 | PROVED, 1.60 s | PROVED | 335 s | not run |
| `int5f` hardening H5 (`14cdf53`, NT 46 and part D2), md5 `f8da4a45` | `src/` of `a242528` (Verilog as `f5f5660`) | 5 | 10,875 / 91,584 | PROVED, 1.62 s | PROVED | 320 s | not run |
| the same, `CUT_DLY=1` | the same, with `PE_DLY_CELLS` | 5 and 1,196 delay cells | 10,875 / 95,061 | PROVED, 1.95 s | PROVED | 332 s | not run |
| v1: final netlist of `src/` (`a5e5cff8`, measured at `02469ed2`), md5 `d5e01a4c` | `src/` | 5 | 20,282 / 165,870 | PROVED, 1.89 s | PROVED | 1,316 s | not run |
| the same, `CUT_DLY=1` | the same, with `PE_DLY_CELLS` | 5 and 1,196 delay cells | 20,287 / 170,971 | PROVED, 1.51 s | PROVED | 865 s | not run |

The H1 row (2026-11-13, logs in [`logs/equiv_gl_20261113/h1_e620f13b/`](logs/equiv_gl_20261113/h1_e620f13b/))
ran with the script unchanged: the two cores, the reset synchronizer and the five macros
(two 1024x16 program memories, 94 input bits each; the two shared SRAMs and the capture
memory, 512x16, 92 bits each) needed no edit. The same three lemmas (`u_host` binary 5
bits, `u_eth` one-hot 4 bits, `u_usb` one-hot 5 bits); signal correspondence reduced the
miter to 3,633 latches and 27,004 AND nodes, and `dprove` closed it. It ran next to four
SDF simulations and other jobs on the same machine.

The H4d rows (2026-11-14, logs in [`logs/equiv_gl_20261114/`](logs/equiv_gl_20261114/)) are of
the netlist with the delay lines of P0 to P3 (`src/pe_dly.v`; the hardening defines
`PE_DLY_CELLS`). Its `u_dly` holds the 1,144 delay cells (`sg13cmos5l_dlygate4sd3_1`, 572
`dlyc0` and 572 `dlyc1`; the two cells of each tap and every two neighbouring taps are joined
without a buffer), 192 `mux4_1` tap multiplexers and 12 bypass multiplexers (two of them
resized to `mux2_2`); the flow also used the delay cell type for 3,816 hold buffers. By
default the delay cells are buffers from the liberty and the RTL's taps are wires (the
script's header says why the two sides then agree): the calibration value is 44 on both
sides, out of range, every line stays bypassed, and the tap multiplexers and the wiring from
the tap registers to them never reach a pin, so this proof says nothing about them; it
covers the rest, the line registers included (`dlyr` reads them back). `CUT_DLY=1` reads the
RTL with `PE_DLY_CELLS` and cuts the 1,144 delay cells out like the macros (1,144 input pins
compared, 1,144 shared free outputs; the hold buffers stay buffers), so the calibration value
and every tap can take any value and the lines switch on: the proof then holds for any delay
of the chains. Signal correspondence reduced the miters to 3,759 latches and 27,947 AND nodes
(default) and to 3,911 and 29,267 (`CUT_DLY=1`), and `dprove` closed both. The comparison in
the miter is a reduction OR over a concatenation since this run, not a chain of `|`: with the
delay cells cut it has over 1,200 terms, and the chain made the WebAssembly Yosys run out of
call stack while reading the miter. Both ran next to four SDF simulations.

**Control on H4d** ([`logs/equiv_gl_20261114/control_swap_tap12/`](logs/equiv_gl_20261114/control_swap_tap12/)):
a copy of the netlist with taps 1 and 2 swapped at the first tap multiplexer of P0's output
line (`u_dly.g_pin[0].u_out.g_m1[0].u_m.dlyx`, inputs `A1` and `A2`; md5 `e06020b2`). The
default proof PROVED it (295 s), as it must, since the change cannot reach a pin there. With
`CUT_DLY=1` signal correspondence reduced it to 4,129 latches (3,911 for the unmodified
netlist) and `dprove` found the difference: NOT EQUIVALENT, the miter output asserted in frame
83 of the reduced miter (interpolation; 615 s in all).

The H5 rows (2026-11-14, logs in [`logs/equiv_gl_20261114/h5_f8da4a45/`](logs/equiv_gl_20261114/h5_f8da4a45/)
and `h5_f8da4a45_cutdly/`) are of the hardening of `int5f` with 46 taps per chain and the fine
USB edges of part D2 (`src/pe_dly.v` with `usb_fine`/`fine_tsel`). The script only changed its
count of delay cells to 1,196 (13 chains of 46 taps, two cells each); the calibration value of
the default proof is then 46, again out of range (`CAL_MAX` 45). `CUT_DLY=1` cut 1,196 delay
cells on each side. Signal correspondence reduced the miters to 3,761 latches and 27,887 AND
nodes (default) and to 3,919 and 29,276 (`CUT_DLY=1`), and `dprove` closed both. Both ran
next to four SDF simulations.

**Control on H5** ([`logs/equiv_gl_20261114/h5_control_swap_tap12/`](logs/equiv_gl_20261114/h5_control_swap_tap12/)):
the same edit as the H4d control (taps 1 and 2 swapped at `u_dly.g_pin[0].u_out.g_m1[0].u_m.dlyx`,
`netlist.diff` there; md5 `4ad6b4ff`) with `CUT_DLY=1`: signal correspondence reduced the
miter to 4,157 latches (3,919 for the unmodified netlist) and `dprove` found the difference,
NOT EQUIVALENT, the miter output asserted in frame 83 (interpolation; 665 s in all).

The final rows of v1 (2026-12-09, logs in [`../evidence/gl_equiv_d5e01a4c_20261209/`](../evidence/gl_equiv_d5e01a4c_20261209/)
and its `cutdly/`) are of the final netlist of the RTL in `src/` (46 taps per chain, part D2,
1,196 delay cells). Signal correspondence reduced both miters to 77 latches, and `dprove`
closed both.

**Control on the final netlist of v1** ([`../evidence/gl_equiv_d5e01a4c_20261209/control_swap_tap12/`](../evidence/gl_equiv_d5e01a4c_20261209/control_swap_tap12/)):
the same edit as the H5 control (`netlist.diff` there; md5 `3ed9cb27`) with `CUT_DLY=1`: the
lemma PROVED, signal correspondence left 8,830 latches, and `dprove` had not ended when ABC
`bmc3` on the reduced miter (`reduced.aig`, as the extra BMC of `run_equiv_gl_mutants.sh`)
asserted the miter output in frame 83 (95 s), NOT EQUIVALENT; `dprove` was then stopped.
A second control (`control_swap_chaincells/`, md5 `56cf71c1`) exchanges the connections of
two delay cells in the middle of P0's output chain (`g_t[10].dlyc1` and `g_t[11].dlyc0`): with
`CUT_DLY=1` the lemma PROVED, the proof did not end in 1,800 s, and `bmc3` on the unreduced
miter asserted its output in frame 0 (on the unmodified miter it finds nothing in 51 frames,
`bmc_miter_sanity_unmodified/`), NOT EQUIVALENT. Every delay cell is matched by instance name
and its input pin is compared from step 0, so with `CUT_DLY=1` the proof covers the tap
multiplexers and the order of the delay cells along each chain at the netlist level. That the
layout is connected as this netlist is the job of LVS; the delay of the cells is that of the SDF
simulation, where `test_dly` asserts that the delay grows with every tap of every line
(`test/test_dly.py`, smallest step 468 ps, fast corner;
[v1: `../evidence/sdf_tap_d5e01a4c_20261209/`](../evidence/sdf_tap_d5e01a4c_20261209/)).

The `int3` row is a run of the script one comment edit before the committed one (same
commands); the unmodified copy of the control below, run with the committed script, was
PROVED in 286 s. `MODEL=sync` was not run with the cut.

**Control.** `run_equiv_gl_mutants.sh` on the `int3` netlist (its own table of ten one-cell
changes; `logs/equiv_gl_20261112/mutants_int3/summary.txt`): the unmodified copy PROVED, all
ten changed copies fail with a trace, among them three on macro input pins (program memory
address bit 0, capture memory address bit 0, capture memory write enable). The capture
address change fails at step 0; with a copy of the script whose miter leaves out the macro
pin comparison the same copy is PROVED instead
(`logs/equiv_gl_20261112/control_no_macro_compare/`), so the macro pin comparison is what
catches a fault on a macro input path. The table is in `docs/verification.md`, section 5.

**Control on the final netlist.** A table of 15 one-cell changes for the final netlist (md5
`d5e01a4c`, v1), each at the nearest cell of its kind in the fan-in of the pin or flip-flop it
targets (the table is in the header of `run_equiv_gl_mutants.sh`): seven on the chip pin side
(host state machine, `uo_out[2]`, `uo_out[6]`, MISO, `gpo[0]`, the core's output enable
`u_core.oeA[0]`), seven on macro input paths with at least one on each of the five macros
(address bit 0 of both program memories, of the capture memory and of `u_shm`; the write
enables of the capture memory, `u_shm` and `u_shm1`), and the reset synchronizer flip-flop
`rst_s` with D tied to 1 (`IDENTITY=1 JOBS=4 MUT_TIMEOUT=3600 BMC_FRAMES=300 BMC_TIME=900`,
10,774 s on a second machine;
[v1: `logs/equiv_gl_20261209/mutants_d5e01a4c/summary.txt`](logs/equiv_gl_20261209/mutants_d5e01a4c/summary.txt)):
the unmodified copy PROVED (1,695 s), 14 changed copies fail with a trace (three of them
through the extra BMC), and one, the `u_shm` write enable (`nand2b` pins A_N and B swapped),
fails without one: the proof did not end in 3,600 s and the extra BMC found no trace in 73
frames (900 s). That copy is not proved equivalent, and the formal run found no trace that tells
it apart; it is counted as undecided. A simulation does: the same netlist copy fails all three
tests of `test/test_shm.py` at gate level without delays, the first host read after reset
returning X where the unmodified netlist returns the zero fill (the changed enable does not
write it, and the SRAM model starts every word as X), while the unmodified final netlist passes
3/3 in the same setup
([`logs/equiv_gl_20261209/shmwe_gl_sim/`](logs/equiv_gl_20261209/shmwe_gl_sim/)). That first
difference on the pins comes at 5,180 ns of simulated time, 259 clocks from the start, deeper
than the 36 clocks (73 steps) the BMC reached.

## Tools

The scripts take the tool binaries from environment variables and otherwise run the
default names from `PATH`. A script stops with `TOOL_MISSING <name>` before it starts when
one of its tools is not found. The scripts whose `YOSYS` default is `yowasp-yosys` (the table below, and
`run_formal_coreiso.sh`, `run_formal_shm.sh`, `run_formal_su.sh`, `run_formal_spw.sh`, `run_formal_mbist.sh`,
`run_formal_mbist_col2.sh`) also stop with `YOSYS_VERSION` and the install command when that
Yosys is not 0.55, the version of the logged runs (`formal/yosys_version.sh`): YoWASP Yosys
0.69 rejects the `abc -g AND -fast` of `run_formal_coreiso.sh` (2026-11-23).

| Variable | Default | Used by | Version in the logged runs |
|---|---|---|---|
| `YOSYS` | `yowasp-yosys` | `run_formal.sh` (or its argument), `run_formal_iso.sh`, `run_formal_pel.sh`, `run_formal_eth_rx.sh`, `run_formal_usb_fs.sh`, `run_formal_por.sh`, `run_formal_tickgen.sh`, `run_formal_frule.sh` | YoWASP Yosys 0.55 (`pip install yowasp-yosys==0.55.0.0.post944`) |
| `SMTBMC` | `yowasp-yosys-smtbmc` | `run_formal_iso.sh`, `run_formal_pel.sh`, `run_formal_eth_rx.sh`, `run_formal_usb_fs.sh`, `run_formal_por.sh`, `run_formal_tickgen.sh`, `run_formal_frule.sh` | the same YoWASP package |
| `ABC` | `yosys-abc` | `run_formal_iso.sh` (PDR), `run_formal_por.sh` (PDR, `bmc3`), `run_formal_usb_fs.sh` (`bmc3`), `run_formal_frule.sh` (PDR), `run_equiv_*.sh` | ABC 1.01 as built in Ubuntu's `yosys` 0.9-2 package (`/usr/bin/yosys-abc`) |
| none | `z3` on `PATH` | smtbmc (`-s z3`) | Z3 5.3.3 (`pip install z3-solver==5.3.3.0`) |
| none | `python3` on `PATH` | `run_formal_por.sh` (witness map) | any Python 3 |

`run_formal_capture.sh` reads `YOSYS` and `ABC` too, but its `YOSYS` default is `yosys`
(the logged runs of 2026-11 used the system Yosys 0.9; the script as it is now needs Yosys 0.55, since 0.9 has no `dffunmap` and the run ends in `CAPTURE yosys ERROR`: set `YOSYS` to Yosys 0.55 for it as for the other scripts). `run_equiv_gl.sh` and
`run_equiv_fsm.sh` read `YOSYS` (default `yosys`, 0.40 or later) and `ABC` as described at
their top.

On the development PC of this tree, `<z3venv>` is `06_SKEW_WORK/fvenv` beside the work trees
(Z3 5.3.3); a shell without it on `PATH` stops with `TOOL_MISSING z3` (2026-11-26). The OSS CAD
Suite's z3 (4.15.5) also works: the Protocol Block runs of 2026-11-26 (`run_formal_su.sh`,
`run_formal_su_pdbl.sh`, `run_formal_su_line.sh`) used it and gave the same verdicts.

The tools of the logged runs were set this way (a newer YoWASP Yosys was also on the
`PATH`, so the variables are set explicitly; `<venv>` is a Python virtual environment with
the YoWASP package and `<z3venv>` one with `z3-solver`, both of the versions in the table):

```sh
export YOSYS=<venv>/bin/yowasp-yosys
export SMTBMC=<venv>/bin/yowasp-yosys-smtbmc
export ABC=/usr/bin/yosys-abc
export PATH=<z3venv>/bin:$PATH    # z3
formal/run_formal_iso.sh 7    # BMC to 7 instead of 12: about 1 minute for that step instead of 15 to 25
formal/run_formal_pel.sh
formal/run_formal_eth_rx.sh
formal/run_formal_por.sh
```

The k-induction step of `run_formal_iso.sh` takes about 15 minutes on the 512-word RTL,
more than the 600 s timeout the script had before, so the default timeout is now 3600 s.
`run_formal_eth_rx.sh` was not executable in the repository before; it is now.

Runs with the tool variables above, RTL of mem512 `54522b2` (Verilog unchanged since `f08b33c`),
2026-11-11, on a shared machine at load average 40 to 48 (32 cores). Every step gives the
same result as before (the earlier logs in `logs/`, and `docs/verification.md` section 3 for
the hart isolation proof on the 512-word RTL).

| Script | Log | Result | Time |
|---|---|---|---|
| `run_formal_iso.sh 7 3600` | `logs/iso_20261111_120152` | ISO_ALL PASS: k-induction PROVED (induction in step 3, 881 s), PDR PROVED (8.5 s), BMC to 7, reachability control diverges, 2 of 2 planted bugs caught | 979 s |
| `run_formal_pel.sh` | `logs/pel_20261111_114708` | PEL_ALL PASS: k-induction PROVED (step 2), BMC 24, 4 of 4 planted bugs caught | 29 s |
| `run_formal_eth_rx.sh` | `logs/eth_rx_20261111_114750` | ERX_ALL PASS: k-induction PROVED (step 2), 6 of 6 planted bugs caught | 4 s |
| `run_formal_por.sh` | `logs/por_20261111_120036` | POR_ALL PASS, every step and planted bug as in [Results](#results) | 262 s |
| `run_formal.sh` (`YOSYS` set, no argument) | none (the script only prints) | FIFO_BMC PASS (24 clocks), reachability trace found, 4 of 4 planted bugs caught | 226 s |

The BMC of `run_formal_iso.sh` to the full depth 12 was not repeated here. It passed on the
512-word RTL in 25 minutes (`docs/verification.md`, section 3; log outside the repository),
and on the RTL before the 512-word memory in 15 minutes (`logs/iso_20261110_113448`).

Runs on branch `pelfix` (the launcher of `a40404a` with its error term widened to 13 bits and `dph` to 6.8,
commits `103392d` and `9bb3717`; property 6 and planted bugs 6 to 8 are new), 2026-11-12, the tool
variables above, beside up to three simulations. The second row is property 6 on the launcher before the fix,
with only the two observation ports added (`logs/pel_orig_20261112/summary.txt` describes the trace).

| Script | Log | Result | Time |
|---|---|---|---|
| `run_formal_pel.sh` | `logs/pel_20261112_145305` | PEL_ALL PASS: k-induction PROVED (step 2), BMC 24, 8 of 8 planted bugs caught (the 12-bit error term breaks the direction and the update assertions, the 14-bit `dph - err` and the window cut to +3 the update assertion) | 352 s |
| property 6 on the RTL of `a40404a` | `logs/pel_orig_20261112` | k-induction FAILED (0 s); BMC from reset FAILED at step 17 (326 s): edges 11, 3 and 1 clocks apart, the third 8 clocks short of `per` = 9 + 2/256, where the 12-bit `err_per` is +2046 instead of -2050 | 326 s |

Runs on the integrated RTL of branch `int2` (`src/` of commit `08ed440`: the `int1` RTL
with the USB full-speed line unit of branch `usbfs`; the firmware merged from `mem512` changed
no RTL), 2026-11-11 19:27 to 20:44, one script at a time beside a four-job simulation
regression, load average 17 to 22 (32 cores). The tool variables above; `run_formal_capture.sh`
with `YOSYS=/usr/bin/yosys`. Every script passes. All logs, the printed output of the scripts
that write no log folder, and a summary are in `logs/int2_20261111/`.

| Script | Log | Result | Time |
|---|---|---|---|
| `run_formal_iso.sh 12 7200` | `logs/int2_20261111/iso_20261111_194615` | ISO_ALL PASS: k-induction PROVED (induction in step 3, 141 s), PDR PROVED (31.9 s), BMC to 12 (23 min), reachability control diverges, 4 of 4 planted bugs caught | 1,613 s |
| `run_formal_por.sh 12 7200` | `logs/int2_20261111/por_20261111_193145` | POR_ALL PASS with the USB unit: k-induction 6 s, PDR 25 s, BMC 12 (6 s), reachability trace to a driven pin at clock 36, 11 of 11 planted bugs caught (10 by a trace from reset, the transmitter's soft reset by the induction step) | 309 s |
| `run_formal_usb_fs.sh 3600 24` | `logs/int2_20261111/usb_fs_20261111_192837` | USB_ALL PASS: k-induction (step 9 of 24), BMC 24 (41 s), `bmc3` 100, loopback 135 clocks (29 s), loopback with CRC16 220 clocks (78 s), 10 of 10 planted bugs caught by traces from reset (frames 3 to 112) | 188 s |
| `run_formal_pel.sh` | `logs/int2_20261111/pel_20261111_192826` | PEL_ALL PASS: k-induction PROVED (step 2), BMC 24, 5 of 5 planted bugs caught | 9 s |
| `run_formal_eth_rx.sh` | `logs/int2_20261111/eth_rx_20261111_192835` | ERX_ALL PASS: k-induction PROVED, 6 of 6 planted bugs caught | 2 s |
| `run_formal.sh` | `logs/int2_20261111/fifo.log` | FIFO_BMC PASS (24 clocks), reachability trace found, 4 of 4 planted bugs caught | 80 s |
| `run_formal_capture.sh` | `logs/int2_20261111/capture.log` | CAPTURE_PROOF PASS (unbounded, 240 s), reachability traces of 34, 69 and 514 clocks, 15 of 15 planted bugs caught | 561 s |
| `run_equiv_fsm.sh` | `logs/int2_20261111/equiv_fsm.log` | PASS for `pe_hostif` (37 outputs, 199 bits), `pe_eth_tx` (4 outputs, 9 bits) and `pe_usb_fs` (12 outputs, 47 bits) | 9 s |
| `GATE_SRC=<copy> run_equiv_fsm.sh` (control) | `logs/int2_20261111/equiv_fsm_ctl.log` | the re-encoded side read from a `pe_usb_fs.v` whose CRC16 check always passes: FAIL for `pe_usb_fs` as intended (`dprove`: miter output asserted in frame 199, 41 s; the script's `pdr` then ran to its 1,800 s limit), PASS for the other two | 1,849 s |

`run_equiv_fsm.sh` reads `src/` by absolute path, which the WebAssembly Yosys cannot open
under `/tmp`; it and its control ran on the repository tree (same `src/`) after the chain.
`run_equiv_gl.sh` was not run on this RTL: its hardening started during these runs, and the
hardened `int2` netlist (md5 `7a2a5ce1`, [verification.md](../docs/verification.md) section 6)
has had no gate-level equivalence proof since. The netlists that were proved are those of
[Gate-level equivalence](#gate-level-equivalence-run_equiv_glsh).

Earlier runs:

Runs on the integrated RTL (branch `int1`: `src/` of commit `6df5330`, unchanged in
`9ff59e6`; the 512-word design with the per-hart pin registers, the extended instructions,
the transmitter's soft reset and the deep capture), 2026-11-11, one script at a time beside
other jobs, load average 35 to 45 (32 cores). The tool variables above; `run_formal_capture.sh`
with `YOSYS=/usr/bin/yosys`, `run_equiv_fsm.sh` with the YoWASP Yosys. Every script passes.
The printed output of the scripts that write no log folder, and a summary, are in
`logs/int1_20261111/`.

| Script | Log | Result | Time |
|---|---|---|---|
| `run_formal_iso.sh 12 7200` | `logs/iso_20261111_135736` | ISO_ALL PASS: k-induction PROVED (induction in step 3, 193 s), PDR PROVED (35.9 s), BMC to 12 (53 min), reachability control diverges, 4 of 4 planted bugs caught | 3,449 s |
| `run_formal_por.sh 12 7200` | `logs/por_20261111_135042` | POR_ALL PASS: k-induction 13 s, PDR 40 s (33 properties, 3,414 latches; the read data of both SRAM macros free), BMC 12, reachability trace to a driven pin at clock 36, 11 of 11 planted bugs caught (10 by a trace from reset, the transmitter's soft reset by the induction step) | 414 s |
| `run_formal_pel.sh` | `logs/pel_20261111_135026` | PEL_ALL PASS: k-induction PROVED (step 2), BMC 24, 5 of 5 planted bugs caught | 11 s |
| `run_formal_eth_rx.sh` | `logs/eth_rx_20261111_135037` | ERX_ALL PASS: k-induction PROVED, 6 of 6 planted bugs caught | 5 s |
| `run_formal.sh` | `logs/int1_20261111/fifo.log` | FIFO_BMC PASS (24 clocks), reachability trace found, 4 of 4 planted bugs caught | 146 s |
| `run_formal_capture.sh` | `logs/int1_20261111/capture.log` | CAPTURE_PROOF PASS (unbounded, 495 s), reachability traces of 34, 69 and 514 clocks, 15 of 15 planted bugs caught | 914 s |
| `run_equiv_fsm.sh` | `logs/int1_20261111/equiv_fsm.log` | PASS for `pe_hostif` (36 outputs, 198 bits; 32 states, binary) and `pe_eth_tx` (4 outputs, 9 bits; one-hot) | 6 s |

Runs on branch `usbfs` (the USB full-speed line unit added to `project.v` and `pe_hostif.v`; `pe_core.v` and the other blocks unchanged), RTL of commit `f591b5b`, 2026-11-11, same tool variables, shared machine at load average 40 to 51 (32 cores, a 29-module simulation regression running at the same time):

| Script | Log | Result | Time |
|---|---|---|---|
| `run_formal_usb_fs.sh` | `logs/usb_fs_20261111_163629` | USB_ALL PASS: k-induction (step 9 of 24), BMC 24, `bmc3` 100, loopback 135 clocks, loopback with CRC16 220 clocks, 10 of 10 planted bugs caught by traces from reset | 680 s |
| `run_formal_por.sh` | `logs/por_20261111_163643` | POR_ALL PASS with the USB unit: k-induction, PDR, BMC 12, reachability control at clock 36, 11 of 11 planted bugs caught | 798 s |
| `run_formal_iso.sh 7 3600` | `logs/iso_20261111_163216` | ISO_ALL PASS: induction in step 3, PDR 40 s, BMC 7, control diverges, 4 of 4 planted bugs caught | 759 s |
| `run_formal_pel.sh` | `logs/pel_20261111_163705` | PEL_ALL PASS | 28 s |
| `run_formal_eth_rx.sh` | `logs/eth_rx_20261111_163733` | ERX_ALL PASS | 6 s |
| `run_equiv_fsm.sh` | `logs/equiv_fsm_20261111_usbfs.log` | PASS for `pe_hostif` (37 outputs, 199 bits), `pe_eth_tx`, and `pe_usb_fs` (12 outputs, 47 bits) | 22 s |
| `run_formal_capture.sh` (system Yosys 0.9) | `logs/capture_20261111_usbfs` | CAPTURE_PROOF PASS (unbounded, 912 s), three reachability traces (34, 69, 514 clocks), 15 of 15 planted bugs caught | 1,433 s |
| `run_formal.sh` (`YOSYS` set) | `logs/fifo_20261111_usbfs` | FIFO_BMC PASS (24 clocks), reachability trace found, 4 of 4 planted bugs caught | 190 s |

`run_equiv_gl.sh` was not run (no physical flow on this branch). The Verilog of `src/` here is
that of branch `int2` (`08ed440` differs from `f591b5b` only in `src/config.json` and
`src/pdn_cfg.tcl`), whose hardened netlist (md5 `7a2a5ce1`) has had no gate-level
equivalence proof either.

Runs on branch `int6_tick` (the fractional tick generators of [docs/tickgen.md](../docs/tickgen.md) added to `pe_core.v` on int5f `f5f5660`), 2026-11-14, the tool variables above (YoWASP Yosys 0.55, Z3 from the `z3-solver` package, ABC of Ubuntu's Yosys 0.9), shared machine at load average about 20 (32 cores), the three scripts and up to three simulations at the same time:

| Script | Log | Result | Time |
|---|---|---|---|
| `run_formal_iso.sh` | `logs/iso_20261114_143641` | ISO_ALL PASS: k-induction inductive at step 3, PDR 26 s, BMC 12, the control diverges, 9 of 9 planted bugs caught by the induction step (4 new ones on the generator) | 34 min |
| `run_formal_por.sh 12 7200` | `logs/por_20261114_143729` | POR_ALL PASS: k-induction (depth 2) 25 s, PDR 46 s, BMC 12, reachability trace to a driven pin at clock 38, 27 of 27 planted bugs caught; the four new ones: a generator that counts while its hart is halted and a write without `exec` by `bmc3` traces of 43 clocks from reset (the TICK claims of a stopped hart), a soft reset that does not clear the generators by the induction step, a pending tick after reset by BMC at clock 3 (the TICK claim before START) | 61 min |
| `run_formal_tickgen.sh` | `logs/tickgen_20261114_144659` | TG_ALL PASS: k-induction inductive at step 3, BMC 24 (claims 1 to 4) and 30 (claim 5), 11 of 11 planted bugs caught | |

Runs on branch `int6_rtl2` (the branch int6 RTL with the fixes of the panel review of
2026-11-14, RTL revision 0x05: `src/` of commit `87f8937`), 2026-11-14 from 23:03, the tool
variables above, shared machine at load average 16 to 18 (32 cores), the four scripts and up
to three simulations at the same time. The logs these replace are listed in
[logs/README.md](logs/README.md).

| Script | Log | Result | Time |
|---|---|---|---|
| `run_formal_por.sh` (default arguments: BMC 14, 3,600 s, `bmc3` 48) | `logs/por_20261114_230257` | POR_ALL PASS: k-induction (depth 2) 27 s, PDR 54 s, BMC 14 (15 s), reachability traces to a driven pin and to A_BIST_EN at clock 38, 32 of 32 planted bugs caught (13 by BMC from reset, 12 by `bmc3`, 7 by the induction step), none left unapplied | 77 min |
| `run_formal_iso.sh` (12, 3,600 s) | `logs/iso_20261114_230257` | ISO_ALL PASS: k-induction inductive at step 3, PDR 36.8 s, BMC 12, the control diverges, 10 of 10 planted bugs caught by the induction step; the compared state now has the masks of hart 0's waiting `.h` write (`dbg_h0_hp`, 33 bits), and the tenth bug mixes hart 1's outputs into that mask | 35 min |
| `run_formal_usb_fs.sh` | `logs/usb_fs_20261114_230257` | USB_ALL PASS: k-induction (step 9 of 24) with the D2 rules on `tsel` ([usb_fs.md](../docs/usb_fs.md) section 8), BMC 24, `bmc3` 100, loopback 135 and 220 clocks, 13 of 13 planted bugs caught | 2 min 17 s |
| `run_equiv_fsm.sh` (`YOSYS=yowasp-yosys`) | `logs/equiv_fsm_20261114_int6_rtl2.log` | PASS for `pe_hostif` (56 outputs, 298 bits), `pe_eth_tx` (4, 9), `pe_usb_fs` (13, 49) and `pe_spw` (3, 10); the script now copies the gold source into its work folder too, so the WebAssembly Yosys runs it | 8 s |

The POR TICK claim counts the second clock of a debug step (`dbg_step2`) as a clock in which
the generator may move (commit `0bdcb63`), and planted bug 17 points at the core 1 run input
as it is since the SRAM self test (`go[3:2] & ~{2{mb_busy}}`). `tools/ctl_apply.sh` checks
that every planted bug of every script still changes its file.

