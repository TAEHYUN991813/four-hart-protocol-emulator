# Sequential equivalence of the v2 and v4 RTL, in two steps

The v4 RTL (`src/` `8c316b21`, commit `9cae4381`) against the v2 RTL (`src/` `a3aca5e2`, commit `6b7d6b93`), split at the v3 RTL (`src/` `71abd131`, commit `62208221`). Each step is a miter of the two RTLs with the SRAM macros and the 1,196 delay cells cut out on both sides, `RTL_REV` set to the same value on both sides, proved by `scorr`, `fold` and `dprove` (Yosys and ABC), on one core of a remote machine. The registration and its additions ADD1 to ADD3 are outside this repository (`GATE/v3v4_20261222/equiv_split_sub2/`, time-stamped).

The condition under which the two RTLs are equal: the host does not send the command bytes DATA_RD (0x18, 0x1C) and CAP_RD (0x36), and the firmware does not execute a `pelper` word (`1111 0ddd 0100 1sss`, sss = 1 to 3). The last line of each PASS says "no pelsel.oe executes and no CONT_R is sent"; that is a fixed string left from the script of an earlier pair, and the constraint is the one above.

| Run | Gold, gate | Constraint | Result | File |
|---|---|---|---|---|
| S34 | v3, v4 | no `pelper` word | PASS, 1,699 s | `run_S34.out`, `S34_dprove.log` |
| S23 | v2, v3 | no `pelper` word, and the dummy bytes of DATA_RD and CAP_RD not taken | time limit, 15,084 s, no result | `run_S23.out`, `S23_dprove.log` |
| S23b | v2, v3 | no `pelper` word, and the command bytes 0x18, 0x1C, 0x36 not taken (registered in ADD1 before S23 ended) | PASS, 1,563 s | `run_S23b.out`, `S23b_dprove.log` |
| C23_deep | v2, v3 with one STATUS byte changed (`deep_diff.txt`), S23b's constraint | the change can be reached under the constraint | NOT EQUIVALENT, frame 227, 4,173 s | `run_C23_deep.out`, `C23_deep_dprove.log` |
| C34_deep | v3, v4 with the same change, S34's constraint | as above | NOT EQUIVALENT, frame 229, 4,591 s | `run_C34_deep.out`, `C34_deep_dprove.log` |
| C23_ctl | v2, v3, no constraint | DATA_RD and CAP_RD differ in v3 | time limit, no result | `run_C23_ctl.out`, `C23_ctl_dprove.log` |
| C34_ctl | v3, v4, no constraint | `pelper` differs in v4 | time limit, 15,332 s, no result | `run_C34_ctl.out`, `C34_ctl_dprove.log` |

S23b and S34 together give the v2 to v4 result under the condition above. Both deep controls, a difference that the constraints do not hide, were found by the proof itself (NOT EQUIVALENT with a trace).

A second check, registered before it ran (ADD3): known inputs played on the same AIGs that the proofs used (same MD5). On S23b and S34 a STATUS read gives no difference in 2,340 steps; on the two deep controls the same read makes the miter output 1 first at step 1,705 while the constraint signal stays 0; on C23_ctl the commands 0x18, 0x36 and 0x1C each make it 1 at step 557 and the commands 0x13 and 0x03 never do; on S23b the command byte 0x18 sets the constraint signal at step 315, before any difference. The tables are outside this repository (`RESULT_ADD3_replay_sub2.md`, `RESULT_equiv_split_sub2.md`).

`remote.sha256` is the list made on the remote machine before the copy; the `dprove.log` files of the runs are saved here as `<run>_dprove.log`. Every copied file has its SHA-256.
