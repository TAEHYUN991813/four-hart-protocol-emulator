# int9_line formal runs made before their commit (2026-11-24), kept for the record

These 19 folders were in `formal/logs/` of int9_line commits up to 1374127b. Each is a run
of `formal/run_formal_su.sh`, `run_formal_su_line.sh`, `run_formal_su_pins.sh` or
`run_formal_pad.sh` on a working tree **before** the commit that added it: the src the run
read had uncommitted changes (its `src_stamp.txt` says so), some read an src a later edit of
the same commit changed, and the su_pins and pad runs of that day wrote no stamp at all.
`tools/evidence_check.py formal` therefore failed on them at 1374127b (28 errors, the
reviewer's count). They are not evidence of the commits that carried them and no commit
body or document cites them; they were moved here unchanged (git mv) by the G4 follow-up,
which also changed the order: commit first, then run the formal suites on a clean copy of
that commit, then commit their logs (plan 22, 2026-11-25).
