# Source files, in English

The first line of a source file in this repository is a Korean sentence that says what the file is for. This page gives the same for `src` and `tools` in English. The comments inside the files are in English.

The other folders have pages of their own: [firmware by protocol](protocols.md), [an example with three devices](../examples/three_devices/README.md), [tests](../test/README.md), [proofs](../formal/README.md), [how the blocks work together](architecture.md).

## The chip: `src`

### The top and the cores

| File | What it is for |
|---|---|
| [project.v](../src/project.v) | Top of the chip. Connects the two cores, the memories, the host SPI, the capture, the launcher, the delay lines and the Protocol Block to the Tiny Tapeout pins |
| [pe_core.v](../src/pe_core.v) | One core: runs two hardware threads (harts) in turn, one instruction of each every 40 ns |
| [pe_hart_regs.v](../src/pe_hart_regs.v) | What one hart keeps: program counter, timer and flags |
| [pe_rf.v](../src/pe_rf.v) | Register file of the two harts of a core: two read ports, and two write ports (the result, and a `ld` result one cycle later) |
| [pe_tickgen.v](../src/pe_tickgen.v) | Fractional tick generator of one hart, one tick every N + k/M clocks: gives any baud rate without an average error |
| [pe_pad.v](../src/pe_pad.v) | The registers behind the pins, and the part on the falling clock edge that lets the Protocol Block change a pin on a half clock |

### Memories

| File | What it is for |
|---|---|
| [pe_progmem1k.v](../src/pe_progmem1k.v) | Program memory of one core: wraps one SRAM macro of 1,024 words of 16 bits |
| [pe_progmem.v](../src/pe_progmem.v) | Wraps one SRAM macro of 512 words of 16 bits. The chip uses it as the capture memory |
| [pe_shm.v](../src/pe_shm.v) | Shared SRAM of one core, 1 KB, and the arbiter of its port between the harts, the host and the line units |
| [RM_IHPSG13_1P_1024x16_c2_bm_bist.v](../src/RM_IHPSG13_1P_1024x16_c2_bm_bist.v) | The IHP macro of 1,024 words, ports only, for synthesis and lint. The model that simulates it is in [macro](../macro) |
| [RM_IHPSG13_1P_512x16_c2_bm_bist.v](../src/RM_IHPSG13_1P_512x16_c2_bm_bist.v) | The same for the macro of 512 words |
| [pe_ffmem.v](../src/pe_ffmem.v) | A memory of flip-flops from an earlier version. No block uses it now |

### The host side

| File | What it is for |
|---|---|
| [pe_hostif.v](../src/pe_hostif.v) | SPI device through which the host loads programs, starts and stops harts and exchanges data |
| [pe_fifo.v](../src/pe_fifo.v) | FIFO of four bytes, between the host and a core or between the two cores |
| [pe_dbg.v](../src/pe_dbg.v) | Debug unit: breakpoints for the four harts, single steps, and instructions injected by the host |

### Timing helpers and the Protocol Block

| File | What it is for |
|---|---|
| [pe_pel.v](../src/pe_pel.v) | The launcher: learns the edges of a clock on a pin and changes a pin at a set time from the next, predicted edge |
| [pe_dly.v](../src/pe_dly.v) | Delay lines on the output, the output enable and the input of P0 to P3, and the circuit that counts how many of their steps make one clock |
| [pe_pblock.v](../src/pe_pblock.v) | The Protocol Block: a shift unit that sends and receives bits clock by clock, by rules that firmware sets |
| [pe_sym.v](../src/pe_sym.v) | Part of the Protocol Block: parity, symbols whose length depends on a marker bit, dropping at a boundary, repeated fill, a queue of symbols to send |
| [pe_frule.v](../src/pe_frule.v) | Part of the Protocol Block: compares the received bytes with rules set by firmware, and drops, re-arms or reports the frame |
| [pe_pulse.v](../src/pe_pulse.v) | Part of the Protocol Block: periodic pulses between frames, and the shortest idle time after a frame |

### Looking inside, and self test

| File | What it is for |
|---|---|
| [pe_capture.v](../src/pe_capture.v) | Logic analyzer: stores only the changes of the pins with their times, so that a long time fits in a small memory |
| [pe_mbist.v](../src/pe_mbist.v) | Self test of the SRAM macros: runs a March C- or March SS test on one macro and reports the first failure to the host |
| [pe_mbist_col.v](../src/pe_mbist_col.v) | The part of the self test that sits beside each macro: drives its test pins, compares the words read and passes the result on |

### For the layout flow

| File | What it is for |
|---|---|
| [config.json](../src/config.json) | Settings of the LibreLane flow |
| [pdn_cfg.tcl](../src/pdn_cfg.tcl) | Draws the power grid: Metal4 stripes through the power pillars of the SRAM macros, with checks |
| [pe_dly.sdc](../src/pe_dly.sdc) | Timing constraints for a layout run with the delay lines active. The present `config.json` does not use it |
| [pe_dly_pnr.sdc](../src/pe_dly_pnr.sdc) | The same for place and route. Not used either |

## The tools: `tools`

### Writing firmware

| File | What it is for |
|---|---|
| [peasm.py](../tools/peasm.py) | The assembler: turns a `.pe` file into 16-bit instructions |
| [pegen.py](../tools/pegen.py) | Makes firmware for a one-wire transmitter from a table of levels per time slot |
| [petime.py](../tools/petime.py) | Checks before loading that every `twait` of a firmware is reached in time |
| [check_suffixes.py](../tools/check_suffixes.py) | Finds endings of instructions that do not exist, such as `shout.lbs`; the assembler drops them without a message |
| [tmo_lint.py](../tools/tmo_lint.py) | Finds paths where a wait with a time limit runs out and the next one starts without a restart of the timer |

### Specification tables: one table makes the firmware and its judges

| File | What it is for |
|---|---|
| [specgen.py](../tools/specgen.py) | Makes the witness firmware, the cocotb judge and the sigrok judge from one timing table (`spec/*.json`) |
| [specgen_fw.py](../tools/specgen_fw.py) | The part of it that makes the witness firmware and counts its time |
| [specwave.py](../tools/specwave.py) | Makes random I2C, UART and SPI waveforms, good and bad, that a seed repeats exactly |
| [speccheck.py](../tools/speccheck.py) | Compares the verdicts of the three judges, event by event |

### Judges and models

| File | What it is for |
|---|---|
| [sigrok_judge.py](../tools/sigrok_judge.py) | Lets sigrok decode the recorded pins and compares the result byte by byte with our own test model |
| [su_model.py](../tools/su_model.py) | Clock-by-clock model of the Protocol Block (`pe_pblock`) |
| [tickgen_model.py](../tools/tickgen_model.py) | Clock-by-clock model of the fractional tick generator, and the coding of its instructions |
| [march_model.py](../tools/march_model.py) | Runs March tests on a model of SRAM faults and predicts what the self test must report |
| [eth_frame.py](../tools/eth_frame.py) | Makes Ethernet frames and the SPI bytes that load them into the chip |
| [line_presets.py](../tools/line_presets.py) | Settings of the Protocol Block for line protocols, shared by the tests and the board scripts |

### Demonstrations and figures

| File | What it is for |
|---|---|
| [build_demo.py](../tools/build_demo.py) | Builds the five pages of the browser demo, each one HTML file with the model of the chip inside |
| [rtl2js.py](../tools/rtl2js.py) | Translates the Verilog of the chip into JavaScript that computes one clock at a time |
| [gl2js.py](../tools/gl2js.py) | Turns the netlist of the final layout into tables, so that a browser can compute it gate by gate |
| [sealed_demo.py](../tools/sealed_demo.py) | Hides the length of the host's bit and the moment of its read, lets the chip find both in simulation, then opens the seal |
| [known_answer_fig.py](../tools/known_answer_fig.py) | Draws the two figures of the board tests with hidden numbers again from their raw records |
| [make_site.sh](../tools/make_site.sh) | Builds the project page, with the browser demo and the 3D view of the layout |
| [docfigs.py](../tools/docfigs.py) | Makes two older figures, a block diagram and the timetable of the harts |

### Checks of the RTL

| File | What it is for |
|---|---|
| [rtl_compile_check.sh](../tools/rtl_compile_check.sh) | Elaborates the RTL with a strict Icarus version, to find errors such as a use before the declaration |
| [struct_check.py](../tools/struct_check.py) | Flattens the chip with Yosys and fails on unresolved cells, latches, loops, and nets with two drivers or none |
| [struct_stubs.v](../tools/struct_stubs.v) | Ports of the Xilinx blocks, for `struct_check.py` on the board wrappers |
| [loop_check.py](../tools/loop_check.py) | A faster check for combinational loops only |
| [cdc_check.py](../tools/cdc_check.py) | Checks the synchronizers of the input pins and the reset in the netlist |
| [ctl_apply.sh](../tools/ctl_apply.sh) | Checks that every planted bug of the control scripts still changes the present source |
| [fw_controls.py](../tools/fw_controls.py) | Plants bugs in copies of a firmware one at a time and counts the tests that fail, as they must |
| [su_sel_scan.py](../tools/su_sel_scan.py) | Lists the registers of the Protocol Block that each firmware uses |
| [spare_scan.py](../tools/spare_scan.py) | Finds writes to two registers whose spare bits were given a meaning |

### Checks of the layout

| File | What it is for |
|---|---|
| [hard_gate.py](../tools/hard_gate.py) | Judges a finished LibreLane run, item by item |
| [hardening_input_check.py](../tools/hardening_input_check.py) | Checks that the source is what the layout was made from, and that netlist, GDS and LEF are what it produced |
| [cmp_final.sh](../tools/cmp_final.sh) | Compares the netlists and delays of two layout runs, to see whether test results carry over |
| [dlytaps.py](../tools/dlytaps.py) | Reads the delay of the delay line cells from the IHP library in three corners |
| [dont_touch_check.py](../tools/dont_touch_check.py) | Checks that the buffers at the SRAM pins were kept |
| [half_cycle_paths.sh](../tools/half_cycle_paths.sh) | Counts the paths between a rising and a falling clock edge and their worst slack (with `half_cycle_paths.tcl`) |
| [half_cycle_paths.tcl](../tools/half_cycle_paths.tcl) | The OpenROAD part of it, one corner |
| [macro_clk_slew.sh](../tools/macro_clk_slew.sh) | Measures the clock slew at the SRAM macros in each corner (with `macro_clk_slew.tcl`) |
| [macro_clk_slew.tcl](../tools/macro_clk_slew.tcl) | The OpenROAD part of it, one corner |
| [pair_skew.sh](../tools/pair_skew.sh) | Measures when each output port changes, by the block that drives it (with `pair_skew.tcl`) |
| [pair_skew.tcl](../tools/pair_skew.tcl) | The OpenROAD part of it, one corner |
| [pair_skew_src.py](../tools/pair_skew_src.py) | Finds the registers of each of those blocks in the netlist |
| [rmii_io.sh](../tools/rmii_io.sh) | Measures setup and hold of the Ethernet (RMII) outputs in each corner (with `rmii_io.tcl`) |
| [rmii_io.tcl](../tools/rmii_io.tcl) | The OpenROAD part of it, one corner |
| [p0_accept.py](../tools/p0_accept.py) | Accepts or rejects a layout run of the second version, and measures how far the delay cells moved |
| [udly_v1_place.py](../tools/udly_v1_place.py) | Copies the places of the delay cells from the first layout into `config.json` |

### Draws, freezes and time stamps

| File | What it is for |
|---|---|
| [heldout.py](../tools/heldout.py) | Seals a list of protocols, draws from it with a public random value, and checks the record offline |
| [heldout_r4_fill.py](../tools/heldout_r4_fill.py) | Writes the results of the fourth draw into its record and tables |
| [beacon_verify.py](../tools/beacon_verify.py) | Checks a drand random value offline, signature included |
| [freeze_check.py](../tools/freeze_check.py) | Checks that the RTL did not change after the freeze |
| [freeze_anchor.py](../tools/freeze_anchor.py) | Shows from Bitcoin block times that a freeze came before its draw |
| [timebox.py](../tools/timebox.py) | Records the start and the end of a work period of eight hours in a chain of hashes |
| [timebox_controls.sh](../tools/timebox_controls.sh) | Tests of `timebox.py`, with cases that must fail |
| [sources.py](../tools/sources.py) | Records the documents that were read for a drawn protocol: address, version, time, SHA-256 |

### Regression and evidence

| File | What it is for |
|---|---|
| [ci_shards.py](../tools/ci_shards.py) | The list of all test runs and their commands, split into parts for GitHub Actions |
| [regress_summary.py](../tools/regress_summary.py) | Makes the summary table of a regression |
| [sim_gap_check.py](../tools/sim_gap_check.py) | Checks that the stored simulation evidence covers every test with the present files |
| [evidence_check.py](../tools/evidence_check.py) | Checks the hashes, receipts and tables in `evidence/` against the raw logs |
| [formal_batch.sh](../tools/formal_batch.sh) | Runs several proofs together and checks each of them |
| [git_record.py](../tools/git_record.py) | Lets checks that read old commits work in a repository without the history |
| [private_history_map.py](../tools/private_history_map.py) | Maps the commits of the private development repository, which the documents cite, to tree hashes |

### Documents

| File | What it is for |
|---|---|
| [doclinks.py](../tools/doclinks.py) | Checks every link and path in the documents |
| [ledger_check.py](../tools/ledger_check.py) | Checks the numbers in the documents against `docs/ledger.yaml` and the raw data |
| [readme_numbers.py](../tools/readme_numbers.py) | Computes the numbers of the README and two other pages from the raw data |
| [protocol_table.py](../tools/protocol_table.py) | Makes the table of [protocols](protocols.md) |
| [register_protocol.py](../tools/register_protocol.py) | Updates plan, tables and counts after a new protocol |
| [doc_controls.py](../tools/doc_controls.py) | Plants errors in copies of the documents and checks that the document checks fail |
| [precommit.sh](../tools/precommit.sh) | All fast checks before a commit |
| [merge_precheck.sh](../tools/merge_precheck.sh) | All checks on a copy of one commit before a merge |
| [merge_precheck_claims.py](../tools/merge_precheck_claims.py) | The part of it that runs the commands of [claims](claims.md) |

The `.txt` files beside them are lists of allowed exceptions, with a reason in each line. Folders: [mutation](../tools/mutation/README.md) plants bugs in the RTL, `peiss` is the reference model of the cores, `judges` holds the sigrok judges made by `specgen.py`, `area` holds experiments on the size of blocks, and `githooks` the hook that runs `precommit.sh`.
