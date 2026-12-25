# Amendment 2 to PLAN_controls18.md (written after the dali flip run gave NO_RECORD, before its record is decoded again)

dali: the row's test, test_dali_loopback_pegen, runs every DALI time divided by SCALE = 20 (test/test_dali.py line 48 and the
docstring at line 416). At the real samplerate the decoder finds no frame, so step 2 of section 2 gave NO_RECORD (decoded 0).
The same record (runs_ctl18/dali/rec, not run again) is decoded once more with the VCD timescale multiplied by 20
(scale18.tsv, ctl18.py mode `redecode`), the way dcf77's time base was given to sigrok. The first verdict NO_RECORD stays
in ctl.json beside the new one. The flip rule is unchanged. No other row is affected (scale 1).
