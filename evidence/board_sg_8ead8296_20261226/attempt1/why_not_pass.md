In run 2 the one window of `sg_dsi` was not judged; every other row of run 2, and every row of run 1, passed. The cause is in the runner, not in a mismatch:

1. The first start of Vivado for that window failed before arming: `connect_hw_server` gave `Error during cs_server initialization` (`runs/run2` log `sg_dsi_w0.ila.try1.log`), and the runner retried, as registered, at 05:46:36.
2. The runner then checks the window's log for `ARMED` or for a connect failure. The new Vivado writes that log through a redirect of a background subshell, and the check ran before the redirect had emptied it: it first saw the failure line of the first try, then, on the next read, the emptied log, and so left the retry loop with no `ARMED` line. It wrote `NOTRUN ... reason=ILA not armed window 0 ()` and stopped the window at 05:46:36 (the time of the window's go file).
3. The second Vivado went on by itself: it armed at 05:46:58 and triggered at 05:47:03 without the player being started, so its capture (`sg_dsi_w0.csv`) is not a replay and was not judged.

So run 2 is INCOMPLETE and the set is NOT_PASS by the registered rule. The input control of the same row (`sg_dsi__in`) ran later in run 2 and gave its prediction (first mismatch at clock 11090, as in run 1). A fix for later runs is to empty the window's log before each try; it is not applied to this run.
