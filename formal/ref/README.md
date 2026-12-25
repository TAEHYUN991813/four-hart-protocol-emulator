# Reference copies of two earlier RTL files

Two scripts prove or simulate the RTL in `src/` against an earlier form of one of its files. These are those files, copied unchanged from the commits of the private development repository that the scripts named before this folder existed (`docs/private_history_map.tsv` maps those commits to their trees).

| File | Copy of | MD5 | Read by |
|---|---|---|---|
| `pe_mbist_col_2a8ba839.v` | `src/pe_mbist_col.v` of commit `2a8ba839` (the collar with pins from the rising-edge state) | `b9f87349f3479b231788e7cdfa49fc07` | `formal/run_formal_mbist.sh`, `formal/run_formal_mbist_col2.sh`, `tools/ctl_apply.sh` |
| `pe_mbist_605dee8.v` | `src/pe_mbist.v` of commit `605dee8` (the shared-bus SRAM self-test controller) | `0d6a224db1b4d91cf35cff9794f5b565` | `test/run_mbloc_equiv.sh` |

They are not part of the design: `info.yaml` does not list them and the flow does not read this folder.
