# Formal checks of the submitted RTL (src/ a5e5cff8), 2026-12-08

Eight `formal/run_formal_*.sh` scripts ran on a remote machine (yowasp-yosys 0.55, OSS CAD Suite 20261106) on a working copy whose `src/` Verilog and SDC files have the MD5 of those of commit `02469ed2` (each output lists them; `src/config.json` and `src/pdn_cfg.tcl` were the hardening settings of `c19a351a`, which the scripts do not read). Every script passed and caught every bug planted in it.

| Script | What it proves | Kind | Planted bugs caught |
|---|---|---|---|
| `formal_por.out` | power-on and halted-hart safety of the chip | k-induction (depth 2) and PDR, without a depth bound | 35 of 35 |
| `formal_mbist.out` | the SRAM self-test sequencer | k-induction (depth 4) | 18 of 18 |
| `formal_mbist_col2.out` | the SRAM collars against their model, both macro sizes | k-induction (8 steps) | 8 of 8 |
| `formal_pad_pb_model.out` | the pad register with the Protocol Blocks against its model | k-induction (8 steps) | 3 of 3 |
| `formal_pad_pb.out` | the same pad register, from reset | bounded, 24 steps | 3 of 3 |
| `formal_pb_merge.out` | the wired AND of the two Protocol Blocks' pins | combinational, both settings | 6 of 6 |
| `formal_pbiso.out` | each Protocol Block takes its hart-side inputs only from its own core | connection check | 4 of 4 |
| `formal_coreiso.out` | the two cores do not change each other's state | bounded, 45 clocks from reset (not a proof without a bound) | 6 of 6 |

The outputs were copied unchanged from the remote machine, where they stay; `remote.sha256` is the list made there before the copy, and every copied file has the same SHA-256.

`02469ed2` is a measurement commit with the same `src/` tree (`a5e5cff8`); it is not in the history of the submission repository, where that tree is commit `1b250683`.
