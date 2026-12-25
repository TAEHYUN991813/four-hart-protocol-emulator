# Formal logs of other source trees

These runs were made on the collar trees before the submitted RTL existed and came into this
branch with the commits that added the scripts. Their `src_stamp.txt` names the source tree
they read, which is not the `src/` of the commit that carries them here, so they are kept
apart from `formal/logs/`, whose runs `tools/evidence_check.py` matches against `src/`.

| Folder | Source tree read | RTL | Result |
|---|---|---|---|
| `mbist_20261118_041108` | `f19d6731` | collar v1 (`267cfb4`, `531cc01`) | MBIST_ALL PASS, 18 planted bugs caught |
| `mbist_20261118_070853` | `be44f662` | collar v2 (`5131bf5`) | MBIST_ALL PASS |
| `mbist_col2_20261118_070752` | `be44f662` | collar v2 (`5131bf5`) | COL2_ALL PASS |

The same two scripts on the submitted RTL (`src/` `3bd13cb7`): `formal/logs/mbist_20261118_183826`
(MBIST_ALL PASS, 18 planted bugs caught) and `formal/logs/mbist_col2_20261118_183954`
(COL2_ALL PASS, 8 planted bugs caught).
