# Result: blind round 3, task 2 `tcp_echo` (firmware session)

Pre-registration: heldout/prereg_tcp_echo.md (commit ad3220ba, before any simulation). Failure table:
heldout/failures_tcp_echo.md. Evidence: evidence/blind3_tcp_echo_20261214/ (pcap files, judge output,
test summaries).

| Column | Value |
|---|---|
| Started (UTC) | 2026-12-13T15:29:23Z |
| First passing test (UTC) | 2026-12-13T15:57Z (`test_tcp_echo_session`, second run; observed 15:57:31Z) |
| Ended (UTC) | 2026-12-13T16:43Z |
| Time taken | 1 h 14 min (time box 8 h) |
| Firmware words | 507 of 512 (`firmware/tcp_echo.pe`; eth_pb.pe sits at 512) |
| Setting bytes | 14 by `DATA_W` (0-5 MAC, 6-9 IP, 10-11 port, 12-13 RTO ms), as the test module gives them; the 10BASE-T line settings and eth_pb.pe are the harness's (test/eth_pb_mode.py) |
| External judge | tshark 3.6.2 via `heldout/judge_tcp_echo_tshark.py`: every frame of the chip has IP and TCP checksum status good, tshark's addresses, ports, raw seq/ack, flags, length and payload equal the bytes, and the chip's payload equals the client's acknowledged payload per connection. PASS on all 9 clean pcap files (session, window, resets, errors, three boundary tests, judge capture, retransmit from the unit-corrected copy); output in evidence/.../judge_output.txt |
| Negative control of the judge | (1) clean: PASS as above. (2) one byte changed after the checksum (`--flip`, byte 38 of the first chip frame of tcp_echo_session.pcap): tshark tcp.checksum.status 0, JUDGE FAIL. (3) planted-bug firmware `tcp_echo_txsum.pe` through `test_tcp_echo_judgecap`: chip frame 2 TCP checksum bad, JUDGE FAIL. All three as required. |
| Tests / firmware controls | `make -B ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo` (NODUMP=1), firmware of f54c28fc (unchanged since): **5 of 6 pass** (model, session, window, resets, errors); `test_tcp_echo_retransmit` fails only on the time unit of the test (failure table row 1: gaps 2884.56 and 5000.04 "us" are 2.885 and 5.000 ms). The same test in a private copy with only `p / 1e9` in lines 307 and 319 passes (SYN,ACK again after 2.885 and 5.000 ms, data after 2.090 and 5.000 ms, repeated segment answered by an ACK only). Boundary tests (new `test/test_tcp_echo_bounds.py`): 3 of 3 pass (port setting 9000 and RST from port 7, data with FIN in one segment, two 64-byte segments back to back). Planted-bug controls (`test/fw_controls/`, `TCP_ECHO_FW`): `nopseudo` fails `test_tcp_echo_session` (no SYN,ACK), `txsum` fails `test_tcp_echo_session` (RFC 9293 3.1 checksum), `nowindow` fails `test_tcp_echo_window` (3.8.6 window edge), `nodouble` fails `test_tcp_echo_retransmit` in the unit-corrected copy (gaps 2.884 and 3.000 ms); the clean firmware passes each of these tests (retransmit: in the corrected copy). |
| What the chip could not do | The 128-byte frame buffer bounds a segment to 64 data bytes: no MSS option is sent and the window is 64, so a client that ignores the window and sends 536 bytes (the default MSS of RFC 9293 3.7.1) is not served. Program memory (512 words beside eth_pb.pe) left out: RTT measurement (RTO stays the setting, doubled on each repeat, RFC 6298 2.2-2.3), giving up after repeated retransmissions (RFC 9293 R2), the persist timer for a zero window, IP options and fragments (dropped), the challenge ACK for an in-window RST that is not at RCV.NXT (dropped), zero padding (frames under 60 bytes carry old buffer bytes as padding; tshark notes non-zero padding, no error). One connection at a time. ARP is not in this pick. |
| Outcome | **partial** until failure-table row 1 is decided: every function works and the external judge agrees, but `test_tcp_echo_retransmit` as committed cannot pass (it asks for a retransmission 2 us after the first frame). If the model is corrected as proposed (committed on its own, judge_rules "Outcomes"), the result is pass by the evidence above. |

`git diff --shortstat rtl-freeze-v1..HEAD -- src macro info.yaml`: empty at every commit of this session.

How the firmware ends an armed receive to retransmit (black box, from docs/pblock.md only): page 3
`SPMH.qevt` is set once; on a time-out the firmware writes `QIET` = 100 clocks, the quiet event ends
the armed receive with length 0, `rxwait` returns, `QIET` is set back to 0, and `txframe` can send.
Measured working in `test_tcp_echo_retransmit` (both copies).

## After the model correction (2026-12-14, cross-review session sub2)

The rows above are the firmware session's record before the correction and are kept as written (partial, 5 of 6).
The model owner corrected failure-table row 1 on its own (blind3/models-sub3 c49385a4, on this branch as f56e48be: `p / 1e9` in
test/test_tcp_echo.py lines 307 and 319, nothing else). Rerun on a second PC with the firmware unchanged since f54c28fc
(`make -B NODUMP=1 ETH_PB=1 ...`, one build per run directory):

| Column | Before the correction (firmware session) | After the correction (this rerun) |
|---|---|---|
| test_tcp_echo (`eth_pb_mode,test_tcp_echo`) | 5 of 6 (`test_tcp_echo_retransmit` fails on the time unit of the test) | **6 of 6** (retransmit: SYN,ACK again after 2.885 and 5.000 ms, data after 2.090 and 5.000 ms, repeated segment answered by an ACK only) |
| test_tcp_echo_bounds | 3 of 3 | 3 of 3 |
| Control `nodouble` (`test_tcp_echo_retransmit`) | failed in the unit-corrected private copy (2.884, 3.000 ms) | fails (2.88448, 2.99988 ms) |
| Control `nopseudo` (`test_tcp_echo_session`) | fails (no SYN,ACK) | fails (no SYN,ACK) |
| Control `txsum` (`test_tcp_echo_session`) | fails (RFC 9293 3.1 checksum) | fails (RFC 9293 3.1 checksum) |
| Control `nowindow` (`test_tcp_echo_window`) | fails (3.8.6 window edge) | fails (3.8.6 window edge) |
| External judge (tshark) | PASS on 9 clean pcap files; flip and txsum FAIL | same: PASS on the 9 clean files of the rerun, the one-byte flip and `txsum` judge capture FAIL; the rerun pcap files equal the evidence frame for frame (three of them shifted in time only) |
| Outcome | partial (pending row 1) | **pass** |

Cross-review record: GATE/drawday_v4_real_20261214/xreview_tcp_echo.md.
