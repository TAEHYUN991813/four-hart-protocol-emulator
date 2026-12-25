# mutants_a00336ae

The mutant controls of `formal/run_equiv_gl_mutants.sh` on the final netlist of v2 (MD5 `a00336ae`, LibreLane 3.1.0rc1 run of 6b7d6b93, src a3aca5e2): 15 copies with one cell changed, each run through the same sequential equivalence proof as the unmodified netlist, and the unmodified copy (identity). The same 15 changes as the v1 run (`formal/logs/equiv_gl_20261209/mutants_d5e01a4c`), mapped onto the cells of a00336ae (`*/mutation.txt`).

## Result

- identity: PROVED, 2,509 s (`identity/run.log`).
- 14 of 15 copies: KILLED-CEX, rejected with a trace (`summary.txt`).
- swap_shmwe (`_41233_` sg13cmos5l_nand2b_1, nets of A_N and B swapped, a write enable of `u_shm`): KILLED-UNDECIDED. The lemma is proved, the main proof is undecided at 3,600 s and the extra BMC finds no trace. Undecided is counted neither as caught nor as equivalent: the count is 14 caught, 1 undecided.
- `add1_14400s/`: swap_shmwe and identity again with the proof time raised to 14,400 s. identity PROVED in 2,882 s; swap_shmwe still undecided (lemma proved, main undecided, no trace, 14,822 s, rc 124 of the time limit). Both outcomes were registered as the expectation before the run (GATE/v2_20261220/gl_mutants_a00336ae, PREREG ADD1 and ADD2, OTS 2026-12-22 22:23): "all as expected" in `add1_14400s/summary.txt` and `summary.txt`.
- The v1 run had the same outcome for the same change (`formal/logs/equiv_gl_20261209/mutants_d5e01a4c`), and a gate-level simulation of `test/test_shm.py` told that copy apart (`formal/logs/equiv_gl_20261209/shmwe_gl_sim`).

## How it ran

- Second PC (taehyun), cores 8 to 10, three copies at a time, YoWASP Yosys 0.55 and berkeley-abc 48498af81 (`run_info.txt`); the clone the run read is at fb0b0655 with src a3aca5e2 (`../src_stamp.txt`, written after the run from that clone with `formal/src_stamp.py`; `src_tree.txt`).
- Order of ADD2: identity alone first, then the 15 copies. Five copies (nor_nand_uo6, swap_txsr0, swap_paddr0, swap_p1addr0, xor_xnor_capaddr0) ended with rc 135 (a SIGBUS in the YoWASP Python, 2026-12-22 23:57 to 00:03, no verdict); by the registered rule each was run once more, and all five were caught. The first runs are kept in `error_first_run/`.
- An earlier attempt on the first PC was stopped before any verdict (identity rc 124 under the load of that PC) and is not kept here.
- `judge_all.out`: the judge of the whole run against the registered expectation.
