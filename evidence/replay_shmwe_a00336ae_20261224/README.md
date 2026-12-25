# replay_shmwe_a00336ae_20261224

The equivalence check left the `swap_shmwe` copy of the v2 netlist (`a00336ae`, copy md5 `87db886e`) undecided
(KILLED-UNDECIDED at 3,600 s and at 14,400 s, `formal/logs/equiv_gl_20261222/mutants_a00336ae/`). That verdict
stays. Afterwards the inputs of a simulation were replayed on the same kind of miter, and they give a
counterexample from reset: the miter's output `bad` is 1 at step 733 while its constraint output `cons` is 0
at every step.

How: the miters were written by the run's own scripts (the clone of `fb0b0655`, src `a3aca5e2`,
`formal/run_equiv_gl_mutants.sh` sha256 `24e2de9a`) with a copy of `formal/run_equiv_gl.sh` that adds `-map` to
`write_aiger` and stops after it. One step is one clock edge. The inputs are `test/test_shm.py::test_shm_host_read_ahead`
on the v2 RTL (Icarus Verilog 11.0, cocotb 2.0.1, TESTS=1 PASS=1) with the testbench dump narrowed to the
miter's inputs (pins and the five SRAM outputs), 332,799 steps, written per miter by `cex/vcd2stim.py` and run
by `cex/aigrun2.c`.

| miter | netlist md5 (as in the v2 run) | first step with bad = 1 | steps with bad = 1 | cons |
|---|---|---|---|---|
| identity (unmodified) | a00336ae | none | 0 | 0 at every step |
| swap_txsr0 (registered control) | debb6e72 | none | 0 | 0 at every step |
| swap_paddr0 (control added after) | 9abb1954 | 735 | 166,416 | 0 at every step |
| swap_shmaddr0 (control added after) | 3c3a6a45 | 13 | 11,952 | 0 at every step |
| swap_shmwe | 87db886e | 733 | 5,826 | 0 at every step |

- Registration (`registration/`, Korean, stamped): the first (2026-12-24 00:37:49) named `swap_txsr0` as the
  control that must show 1; it showed 0, so that condition was not met. After the results of identity,
  `swap_txsr0` and `swap_shmwe` were seen, and before the two added controls had results, ADD1 (00:57:11)
  added `swap_paddr0` and `swap_shmaddr0`; both show 1 with `cons` 0, so this input tells copies apart.
  `registration/replay_results_at_ADD1.txt` is the result file as ADD1's stamp covered it.
- `cex/`: the 734 input lines up to the first bad step for `swap_shmwe` and for `identity`, and both miters
  (`xz -dk`; sha256 in `stim.sha256`). `aigsim swap_shmwe_miter.aig swap_shmwe_734.stim`: the third field of
  the last line is `10`; `aigrun2` prints `first_1 733` for output 0 and `-1` for output 1. identity gives -1
  for both. aigrun2 and aigsim give the same values.
- Supplement only: the count of the equivalence check stays 14 caught and 1 undecided.
