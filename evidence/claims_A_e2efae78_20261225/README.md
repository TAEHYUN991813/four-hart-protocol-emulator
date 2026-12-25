# claims A on e2efae78 (claims A ADD8, four lines)

Made 2026-12-25 15:50:02 KST. The eight claims A rows of docs/claims.md (equiv_gl, shard_su, test_py, fw_controls, shard_usb_fs, shard_dly, shard_mbist, shard_pel) run on a single-commit copy of e2efae78 on linux-mini, four lines (run_claims_A_v4_lm4_add8.sh), cores 8,9,10,11, nice 10, 08:44:44 to 09:54:27 KST.

- Result: CLAIMS_A PASS: 8 rows, 0 not as expected (judge.txt, judge_claims_A_ADD6.py against the table of registration/PREREG_claims_A_v4.md.txt: rc and expected last line of each row, and for equiv_gl the md5 of the netlist it read, 4ea9936d). equiv_gl PASS in 4,182.9 s.
- AIG of equiv_gl: miter.aig b7f7435d1fd186f2fe961ac1ccb95d21, lemma.aig 7556b3d7aedaa763e65ee29e35190c14: SAME as the registered earlier run (PREREG_claims_A_v4_ADD8.md: miter b7f7435d1fd186f2fe961ac1ccb95d21, lemma 7556b3d7aedaa763e65ee29e35190c14).
- Registration: registration/ (PREREG and ADD1-ADD8 with their SHA256SUMS and .ots; ADD8 stamped 08:43:28, before the start). Runners: qrun_v4_core.sh, run_claims_A_v4_lm4_add8.sh.
- Fingerprint: fp_A.txt (fp_A_ADD7_vs_ADD8.diff: the difference from the previous registration); fp_compare_be162494.txt compares it with be162494: CLAIMS_FP SAME (25 items, 0 differ).
- env_line1-4.txt: tool versions of each line; logs/: the eight row logs; runs.tsv: the header line is added here (the run wrote rows only).
- treehash.txt: the tree of the copy the rows ran in is the tree of e2efae78 (5033aaa2a609).
- claims_fp.py does not list tools/specgen_fw.py (tools/specgen.py imports it as `import specgen_fw as FW`, a form its import scan misses); that file is the same blob bff9543dc35d250f611d6e10cc729b6d915e25c9 from 93de874c to 83ee3fc4 (git rev-parse at 93de874c, e2efae78 and 83ee3fc4; git log 93de874c..83ee3fc4 -- tools/specgen_fw.py is empty).
