# Failure table: tcp_echo (blind round 3, task 2)

Written by the firmware session. The test model is not changed here (task rule); each row names the
clause of the original specification and what the session observed.

| # | Where | What the test does | Original clause | Observed | Proposed correction (not applied) |
|---|---|---|---|---|---|
| 1 | test/test_tcp_echo.py lines 307 and 319, `test_tcp_echo_retransmit` | The frame times `p` are in picoseconds (`Link._new_frames` keeps `segs[i][0]`, the recorder time used with `get_sim_time("ps")` in lines 100, 109 and 137); `t = [p / 1e6 ...]` turns them into microseconds, and the gaps are then compared with `rto = 2`, which is milliseconds (bytes 12 and 13, module text "the retransmission time-out in milliseconds"). The test thus asks for a retransmission 2 to 4 microseconds after the first frame. | RFC 6298 (5.5) and (5.6): the timer is restarted with RTO, doubled per repeat; the settings give RTO in milliseconds (module text of test_tcp_echo.py, RFC 6298 2.1/2.4 default 1 s). A retransmission 2 us after a 60-byte frame (about 67 us on the line at 10 Mbit/s) cannot be sent and is not what RFC 6298 asks. | First full run (2026-12-13, firmware at the commit of this file): `AssertionError: (2884.48, 4999.96)`, that is gaps of 2.884 ms and 5.000 ms (RTO 2 ms, then 4 ms: inside [2, 4] and [4, 8] ms). | `p / 1e9` in both lines (picoseconds to milliseconds). A private copy with only this change (scratch folder, not committed) is run for evidence; its result: pass (gaps 2.885 and 5.000 ms for the SYN,ACK, 2.090 and 5.000 ms for the data), and the planted-bug firmware without the doubling fails it (2.884 and 3.000 ms); see result_tcp_echo.md. |

Row 1, outcome (2026-12-14, cross-review session sub2): the model owner (sub3) accepted the row and committed only the proposed
change, `p / 1e9` in lines 307 and 319 (blind3/models-sub3 c49385a4, reason in GATE/drawday_v4_real_20261214/model_review_tcp_echo.md);
it is on this branch as its own commit f56e48be (cherry-pick, firmware/ unchanged). Rerun with the firmware of f54c28fc: `test_tcp_echo_retransmit`
passes (SYN,ACK again after 2.885 and 5.000 ms, data after 2.090 and 5.000 ms), and the planted-bug `tcp_echo_nodouble.pe` fails it
(`AssertionError: (2.88448, 2.99988)`: the second gap is 3 ms, not 4 to 8 ms). See result_tcp_echo.md.
