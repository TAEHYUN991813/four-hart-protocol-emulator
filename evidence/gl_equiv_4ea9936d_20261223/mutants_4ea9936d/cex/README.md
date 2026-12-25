# Counterexamples from reset for three v4 netlist mutants (replay)

The equivalence script left `swap_shmaddr0`, `and_or_shm1we` and `swap_shmwe` undecided (KILLED-UNDECIDED). Replaying
the inputs of an RTL simulation on the same miters gives, from reset, an output `bad` of 1 while the
constraint output `cons` stays 0. The unmodified netlist's miter (`identity`) gives 0 for both on the same inputs.

| Mutant | Netlist md5 (as in the first run) | miter.aig md5 | Input lines | First step with bad = 1 | cons |
|---|---|---|---|---|---|
| swap_shmaddr0 | 67b37b70 | 8dfd2082 | 124,872 | 124,871 | 0 at every step |
| and_or_shm1we | ef3ed318 | 01fb326e | 268 | 267 | 0 at every step |
| swap_shmwe | d4c7dab6 | 699baec4 | 268 | 267 | 0 at every step |
| identity (control) | 4ea9936d | b7f7435d | 124,872 | none | 0 at every step |

- Miters: written by `formal/run_equiv_gl.sh` (c2a3755a) up to its `write_aiger -zinit`, with `-map` added and
  no proof after it, called through `formal/run_equiv_gl_mutants_4ea9936d.sh` (086ff5d4). One step is one clock
  edge (MODEL=clk2ff). Outputs: 0 = bad, 1 = cons (a constraint, failing when 1).
- Inputs: `test/test_shm.py::test_shm_dummy_read_no_steal` on the v4 RTL (commit 1eecfff2, src 8c316b21), Icarus
  Verilog and cocotb 2.0.1, with the testbench dump narrowed to the miter's inputs (clk, rst_n, ena, ui_in,
  uio_in and the five SRAM outputs A_DOUT; dump md5 72336e66). `vcd2stim.py` writes, for each clock phase, the
  values just before it ends, at the input numbers of the miter's map; inputs not in the map, and x or z, are 0.
  Each file stops at the first step where bad is 1 (sha256 in `stim.sha256`).
- Check: `xz -dk *.xz`, then
  - `aigsim swap_shmaddr0_miter.aig swap_shmaddr0_to_bad.stim` (the third field of each line holds the two
    outputs; the last line is the first with bad 1), or
  - `gcc -O2 -o aigrun2 aigrun2.c && ./aigrun2 swap_shmaddr0_miter.aig swap_shmaddr0_to_bad.stim`, which prints
    `steps 124872  out0 first_1 124871 ones 1  out1 first_1 -1 ones 0`.
  The same for `and_or_shm1we` and `swap_shmwe` (`first_1 267`) and `identity` with `identity_124872.stim` (`first_1 -1` for both).
- Checked with two simulators (aigrun2 and aigsim from the OSS CAD Suite); the director reproduced the values
  separately (swap_shmaddr0 and and_or_shm1we from the same dump, and_or_shm1we and swap_shmwe from these files).
- The decision of 2026-12-23 23:28:32 counts swap_shmwe apart: it is shown here, and it is not one of the 14 the
  G5 check counts.
