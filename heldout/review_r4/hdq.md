## From the review

Rests on GATE/blind4_20261222/review/hdq_sub2.md (result review by sub2). GATE/ is kept outside the repository.

Findings of the review:
- The result table says "the same" for some rows. The review found slightly different values (host_read_corners t(CYCH) max 200.44 us, no_response 200.48 us, device_host_corners t(RSPS) 220.34 to 220.36 us). All are inside Table 1, so the outcome is not affected. Suggested wording: "within the same ranges" (minor). No coordinator action is recorded.
- failures_r4_hdq.md explains why the frozen test missed planted bug D3. Steps 1 and 2 differ from the real ctl_D3.pe: `shin.lsb` has already shifted the low at 75 us into r1, so each break adds one uncounted 0. The first false command is a read of 0x30, not 0x31. "D3 keeps the 3 bits" and "1 0 0 0 1 1 0 0, a read of 0x31" leave out this 0. The coordinator (2026-12-23 11:54 KST) left the session's document unchanged and listed this as a correction to be written in the review section of heldout/result_r4_hdq.md.
- The bit steps in the document come from the hand-written model out/trace_d3.py, not from a simulation. The sentence "(run of 02:13 to 02:21 UTC; the bits followed with a small script)" mixes the two sources. The coordinator recorded this with the correction above (11:54 KST).
- The general statement "only for a device that lets a host low end its response and answers later than 191 us" misses a condition: D3 also hides because both false commands are reads. A false write would be stored, and finish_device would catch it unless the stored value equalled the original.
- Planted bug D3 is a slightly different mutation from its registered name: besides not clearing the bits, it shifts in one uncounted 0 per break. The conclusion does not change (frozen test misses it; test_hdq_ext_device_break_bits fails on it, log 1223T022742Z).
- "Result: pass" has no qualifier on the first line. The review suggests adding "in RTL simulation" there.
- Times were measured by the testbench at the core pin. Pull-up rise time, the Tiny Tapeout multiplexer and the pad are not included. The "late rise" boundary test covers one 4 us late rise, but the document does not say so (suggested: one line).
- The evidence logs are not in commit 89a3f4f9, and the logs carry no firmware hash, only word counts. The firmware commit f89b637f (01:19 UTC) is 19 minutes after the first simulation (01:00:33 UTC). "The first version that was simulated" rests only on equal word counts and the session's statement. The coordinator (11:54 KST) decided that only the official judgement of commit 89a3f4f9 is used as the result; it gave 9 of 9 PASS (12:12 KST).
- Path notation: the result writes `extra/test_hdq_ext.py` and `extra/hdq_controls.py`, and failures writes `notes/prereg_r4_hdq.md`; in the commit they are under test/ and heldout/ (minor).
- The D3 copy is 47 words, 3 more than 44. "One changed place each" is one branch plus a three-line block (minor).
- Frozen test vs source, noted only: host_read_corners asks the host to wait for a 260 us device bit (bq2650x, note 4), wider than the 250 us of the main table, with a basis in note 4.
- Frozen test vs source, noted only: the host t(HW1) minimum of 32 us is the bq2019/bq262x0 value; strict for the host and consistent with the source.
- Frozen test vs source, noted only: the device test gives the host 0 only as 100 to 145 us; the 86 us of note 3 is not tested.
- Frozen test vs source, noted only: the TIMEOUT report value (0x01) on no response is an interface promise, not in the source.
- Frozen test vs source, noted only: the device break requirement "stops its own response with the line released by the end of the break" is derived from the Break section (p. 2), not written there. No requirement contrary to the source was found.

Coordinator mistakes (from ASSIGN_notes.md):
- 2026-12-23 09:18 KST, concerns all six picks: the six test-writing sessions were set up to share one scratch folder because the coordinator did not give each session its own folder. The ds1302 session deleted scratchpad/extra/*.py at 09:17:08, which may have held files of the hdq session; sim.sh may also have been overwritten. The hdq test files in 07_WT/blind4_t_hdq were intact. Each session was then given its own folder.
- 2026-12-23 09:30 KST, concerns all six picks: kit/PROMPT_test.md did not tell the test-writing sessions not to open the assignment documents. For hdq, the check of tool inputs and outputs found that the session did not see the ASSIGN_r4_ADD1.md sentence.
- Coordinator's mistake (all picks; stated by the coordinator, not in ASSIGN_notes.md): the board replay of rule 5 was left out of the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST (GATE/blind4_20261222/board/PREREG_board_blind4.md, kept outside the repository).
- Board: not run at the time of writing; the board replay of rule 5 is recorded separately.
