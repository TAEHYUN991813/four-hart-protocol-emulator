# Host reads of the shared SRAM with a dummy byte: design and the v3 build

Status: the design below was written on branch `int5b` (2026-11-13). Its commands `0x18`, `0x1C` and `0x36` were added in v3 (branch `v3/dev-20261222`, `RTL_REV` `0x0F`) and are in the submitted RTL (v4, `0x10`); the RTL of v2 (`0x0E`) and before does not have them. A read with the dummy byte does not steal only under the condition given in [Draft build (v3)](#draft-build-v3); otherwise the `steal` flag still records it. [Draft build (v3)](#draft-build-v3) says what was built, where it differs from the design and the exact condition under which a read does not steal; the sections before it are the design as it was written, with its numbers. It answers item R-07 of the plan: can a host command that reads the shared SRAM be kept from taking a clock edge from a hart ("steal") by a dummy byte in the read command?

## What the RTL does now

Read from `src/pe_shm.v` and `src/pe_hostif.v` of this branch; the two statements marked "test" are checked by `test/test_shm.py` `test_shm_host_read_ahead`.

- Each core has one single-port SRAM (`pe_shm`). One access per clock edge. A hart's `ld`/`st` (`h_req`) is refused at its edge when the zero fill, a host access (`x_req`) or an urgent line-unit access has the port; the hart then waits one tick and the sticky `steal` flag is set (STATUS byte 6 bit 5).
- A host byte is answered one clock after `byte_valid`, so the host access is made at the `byte_valid` edge and cannot wait. That is the only reason a host read can steal.
- There is already a read-ahead: `p_req`/`p_word` name the word the host will read next, `pe_shm` reads it at an edge no hart, queue or urgent unit wants (`sel_p`), and a host read of a word held in that buffer (`p_hit`) needs no access. A store to the buffered word drops the buffer.
- When the read-ahead is asked for:

| Command | First byte or word | Following bytes or words |
|---|---|---|
| DATA_R (`0x13`, `0x17`) | from the 7th bit of the address byte to `byte_valid`: one SCK period, 8 clocks at the fastest SCK (clk/8), 10 in the tests | a whole SPI byte, 64 clocks or more |
| CAP_R of frame buffer words (`0x32`) | none: the access at the address byte's `byte_valid` always takes the port | from the first data byte on, one word ahead (two SPI bytes) |
| FRAME_W (`0x40`), DATA_W | a write: always takes the port at its edge | the same |

- So a DATA_R steals only if every edge of the window is taken: 8 clocks are four edges of each hart, and an edge is free whenever the hart that owns it does not run a `ld`/`st` in it. With one hart loading in every tick the other hart's edges are free and no steal happens (test). With both harts loading in every tick there is no free edge and the host takes one (test). The first word of a CAP_R of the frame buffer and every FRAME_W word take the port whether or not a hart wants it, and steal when one does.
- DATA_W cannot steal from its own core (it is written only while both harts of the core are stopped), and the two cores have separate SRAMs.

## What a dummy byte can and cannot do

A dummy byte between the address and the first data byte gives the first read the window the later bytes already have: 64 clocks or more (32 edges of each hart) in place of 8. It removes the unconditional access of CAP_R's first word in the same way.

It cannot give a guarantee. The read-ahead only uses edges nobody wants, and a firmware may run `ld`/`st` in every tick of both harts for longer than any window (the copy loops of the repository's firmware hold the port for at most 19 edges in a row, `pe_shm.v` header; 64 clocks cover that, 8 do not). A guarantee needs one of two rules at the `byte_valid` edge when the buffer is still empty:

1. **Steal as now** (dummy byte only). The contract stays "exact unless `steal` is set", and the flag stays the only evidence. Steals by host reads become rare, not impossible.
2. **Never steal for a read; say so on MISO.** The host access for a read is dropped when the buffer does not hold the word; the byte sent is then not valid and the host must know. The dummy byte becomes a ready byte: `0xA5` when the word is in the buffer, `0x00` when not, repeated every byte until it is (the host keeps clocking and takes the data after the first `0xA5`); later data bytes keep the same rule through a per-byte pattern, which is where this gets expensive: every data byte would need its own ready mark, or the read stops being a plain byte stream. With this rule a host read can never change a hart's timing, and the cost moves to the host: a read may take longer, or never complete while a firmware saturates the port.

Rule 2 for the first byte only, with rule 1 for the following bytes, is not a guarantee either. The clean form of rule 2 is word-at-a-time: one command reads one word (`0x18`: address byte, ready byte(s), hi, lo), and a block read is a loop on the host. A 128-byte frame buffer then costs 64 commands of 5 bytes in place of one of 130.

## Proposal

Keep the present commands and their timing (the host library `host/pehost`, 46 test modules through `test/fw_host.py`, the boards' scripts and the lockstep model all use them), and add the dummy byte as new command codes, so that nothing existing changes:

| Code | Command | Bytes |
|---|---|---|
| `0x18`, `0x1C` | DATA_RD of core 0, core 1 | address, one dummy byte (answer `0x00`), then data bytes as DATA_R |
| `0x36` | CAP_RD | as CAP_R with one dummy byte after the address byte(s); for the deep memory the dummy byte changes nothing (the capture SRAM is not shared with the harts) |

RTL, `src/pe_hostif.v`:

- A flag `rd_dummy` set by the new codes. The address byte stores the address and makes no access (`dr_go`, `cr_go` gated off while `rd_dummy` and the state is the address state); `p_req` is raised from that `byte_valid` on with `p_word` of the first byte; the dummy byte's `byte_valid` makes the access, which is a `p_hit` when any edge of the dummy byte was free.
- The host state machine has 41 states in 6 bits (`S_CMD` to `S_CONT`, src/pe_hostif.v). The dummy byte needs no new state if the address states are passed twice under the flag (first pass: latch the address; second pass: the access and the move to the data state), which keeps the state register at its width and the FSM proofs (`run_equiv_fsm.sh`, the `host_state` probe of `pe_por_props.sv`) as they are.
- `src/pe_shm.v` does not change: the buffer, `p_hit` and the arbitration are already there. The `st` that drops the buffer in the dummy window is covered by the existing rule (the buffer is refilled at the next free edge, or the access steals).

Checks:

- `formal/pe_shm_props.sv`: a new claim, "if `p_req` named word w for n clocks with at least one edge in which no hart, queue or urgent unit asked, and no write to w came after it, the host read of w is a `p_hit`" (no steal by that read). The environment already bounds `x_req` to one in 8 clocks; the claim is local to `pe_shm`. That is item (나) of the plan's T20, and it also covers the present DATA_R.
- cocotb, `test/test_shm.py`: the steal flag stays 0 through 1,000 DATA_RD and CAP_RD transfers while each hart runs the longest `ld`/`st` run of the repository's firmware; it is 1 with the present DATA_R under the same load (the control); both harts loading in every tick still steal with DATA_RD, and the test says so.
- A common check at the end of every cocotb test that does not use a line unit: `steal` is 0 (item (다) of T20). This needs no RTL change and can be done first; it would show how many of the present tests already see a steal from the host helper's DATA_R.
- Host side: `Chip.data_read()` and `fw_host.mem()` switch to the new code when STATUS byte 11 says the RTL has it (this is what the revision byte is for), and keep `0x13` otherwise. The revision that carries it is the one after the last built one: revision 2 was named here first, but it went to the delay lines of P0 to P3 ([dly.md](dly.md)), which were built first, so these commands would come with revision 3 or later.

What stays open after it, to be written into the contract sentence of the documents: host writes to the frame buffer while harts run (FRAME_W) and line units still steal; a firmware that never leaves a free edge in 64 clocks is still stolen from by a read, with the flag set. The sentence becomes: "a hart's timing is exact unless `steal` is set; host reads with the dummy byte set it only when both harts use the shared SRAM in every tick for 64 clocks or more".

## Size

About 25 lines in `pe_hostif.v`, none in `pe_shm.v`; one formal claim and its planted bugs (the read-ahead dropped, the dummy access made at the address byte); two cocotb cases and controls; `pehost`, `fw_host.py`, `pins_mock.py`, the command tables. The RTL and tests are within a day. It was not built on this branch because the command format is a decision for the host library and the held-out procedure (plan items D-01 and 4.7 depend on a fixed command list), and because the `pe_shm` proof it should come with takes hours per run on the shared machine (its unbounded step did not converge in the runs on `int5`).

Rule 2 (never steal, ready byte) is the stronger claim and is not proposed now: it changes what a read returns, needs the word-at-a-time form to be clean, and makes read time depend on the firmware.

## Draft build (v3)

Built on 2026-12-22 from the v2 RTL (`src/` tree `a3aca5e2`), `src/pe_hostif.v` only. The commands and bytes are those of the table in [Proposal](#proposal).

Different from the design:

- **States, no flag.** The state register has had 6 bits since branch `int6` (41 of 64 codes in use in v2), so the address and dummy bytes are four new states, `S_DRD_ADDR`, `S_DRD_DUMMY`, `S_CRD_ADDR`, `S_CRD_DUMMY` (41 to 44), and not a second pass through the address states under a flag. No flip-flop is added, and the states of the present commands are left as they were.
- **`cmdf`.** The command flag is set by bit 2 of the command byte, and CAP_R uses it for the deep memory. `0x36` has bit 2 set, so it is taken out of that term.
- **An older RTL is not safe to try.** v2 and before ignore the new codes but stay in the command state, so the address byte is then taken as a command (address `0x01` is CTRL). A host must read STATUS byte 11 before it uses them.
- **The window is 62 clocks, not 64.** Count the clocks from the `byte_valid` of the byte before (clock 0); at the fastest SCK (clk/8) the access is in clock 64. A word read ahead in clock k is in the buffer from clock k + 2, so the free edge must be in clocks 1 to 62.
- **A store to the word that is being read.** It drops the buffered word, so the free edge must come after it. A store in clock 62 or 63 always leaves the access to the port.

**When a host read does not steal.** While no line unit uses the frame buffer, a DATA_RD byte or a CAP_RD word never makes a hart wait if in the 62 clocks before its access (clocks 1 to 62 above; more at a slower SCK) there is an edge at which no hart of that core asks for the SRAM, and no hart writes that word from this edge up to the access. Otherwise the access can take its edge as before, and if a hart asks for the SRAM in that clock it waits one tick and `steal` is set. This replaces the last sentence of [Proposal](#proposal), which leaves out the store. A line unit is left out because a read-ahead goes before the cache fill of a line unit at a free edge, so it can make the unit's own access urgent.

Checks:

- `test/test_shm.py` `test_shm_dummy_read_same_data`: the new commands return what DATA_R and CAP_R return (both data memories, the frame buffer, the default capture entries, the deep memory), after a `0x00`.
- `test_shm_dummy_read_no_steal`: all four harts run 9 `ld`/`st` and a jump in a loop. 9 is the longest run of `ld`, `st`, `ldx` and `stx` in the assembled words of the 157 files of `firmware/` (`tmp102.pe`, `profibus.pe`). 1,000 reads at SCK = clk/8 (DATA_RD of both cores and CAP_RD in turn, 1 to 3 bytes) leave `steal` at 0 with every byte right. Controls: DATA_R of each core and CAP_R under the same load set it.
- `test_shm_dummy_read_limits`: `steal` is set, with the bytes right, when both harts load in every tick (loops of 100), and when the byte read is one that the 9-`ld`/`st` loops store to.
- Planted errors, on copies, each fails: no read-ahead during the dummy byte, the access made at the address byte, CAP_RD reading ahead the next word instead of the one asked for (`steal` set in the first 100 reads), and the access of `0x1C` going to core 0 (wrong bytes).
- As long as no host sends `0x18`, `0x1C` or `0x36`, every output and every next state of `pe_hostif` is that of v2: a one-step induction over all its registers in Yosys, `RTL_REV` pinned to one value; without the condition on the codes the same run finds a difference. It is a run on the module, not a script of `formal/`.
- Area of `pe_hostif` alone (the method of `tools/area/area1.sh`): 1,241 to 1,304 cells, 18,222 to 18,829 um^2 (+608), 162 flip-flops in both.

Not done in the draft: the formal claim on `pe_shm`, the equivalence run against v2 on the whole chip, the host library, `fw_host.py` and `pins_mock.py` (they still use `0x13` and `0x32`), hardening.
