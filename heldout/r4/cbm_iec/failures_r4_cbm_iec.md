# Failures: round 4, cbm_iec

## F1. A byte sent twice after a listener that accepts at once (my error, fixed)

- Seen: first run of `test_cbm_iec_talk_range`, 2026-12-23T01:3xZ, firmware of commit `06cebafe`:
  `AssertionError: ('slow', [(60, True)], [])`. The second message began with the last byte of the first one, $3C.
- Trace (`test_cbm_iec_edge_debug`, us): last fall of CLK 5234.24, the controller pulls DATA low 5235.25 (TF = 1),
  ATN low 5235.31, the chip releases DATA 5235.64.
- Cause: the firmware held the last data bit for 1.3 us after the last fall of CLK. The listener may accept
  after 0 us (p. 365, TF min. 0). Its low then began while the chip still held DATA low for the last bit, a 0, so
  data accepted made no edge on the line. The model counts TFR from the last fall of the line DATA
  (`Controller.get`, `t_acc = DATA.log[-1][0]`), which was that of the bit, so ATN fell 0.06 us after the accept.
  The chip had not looked at DATA yet, took the byte as cut by ATN and kept it for the next TALK.
- What the sources say: Figure 6-4 draws DATA high after the last fall of CLK until data accepted, and the KERNAL
  writes "DATA HIGH" and "CLOCK LOW" with one STA (serial4.0, ISRCLK). The test is right.
- Fix: `woe` with the enable bit of CLK alone ends every bit: CLK falls and DATA is released in the same clock.
  `test_cbm_iec_edge_talk_limits` runs the same with TF = 0 and a last bit 0.

## F2. An edge test that did not test what it was made for (my error, fixed)

- The control `cbm_iec_bug_gap.pe` (no wait for a stable CLK after ATN) passed the first version of
  `test_cbm_iec_edge_talker_cut_by_atn` (run 2026-12-23T03:20:56Z), although it was named to fail there.
- Cause: the case needs a talker that lets go of CLK some time after ATN. The model device lets go of CLK in the
  moment ATN falls (`Device._run`), so CLK was already high when the chip looked and there was no early rise.
- Fix: the case holds CLK low for the cut talker and releases it 5 or 50 us after ATN, while the controller takes
  CLK 20 or 200 us after ATN. The firmware did not change. With it the control fails as named (`the listener does
  not hold DATA low before the talker is ready`) and the firmware passes.

## F3. A control that failed for another reason than the planted one (my error, fixed)

- The first `cbm_iec_bug_hold.pe` failed `test_cbm_iec_listen_holdoff` at byte $32 (`the listener does not hold DATA low
  before the talker is ready`), not at the time of data accepted: the moved report also overwrote r4, the EOI mark, so
  the copy left the bus after every byte. The copy now saves r4 and fails as planned: `byte $33: no data accepted
  within 1000 us`.

## Not failures of the firmware

- A run of ten frozen tests in one command did not start at 02:15Z: `./run` puts the test names into the log's file name,
  which became longer than 255 characters. The tests ran in two groups instead.
- The reference device of the frozen model cannot pass `host_asleep` (extra): it waits for its host inside
  `_commands()` and misses the ready to send that comes meanwhile, then both sides wait. No frozen case does
  this and the frozen tests are not affected; the case is left out of `test_cbm_iec_edge_model`.
- `Controller.get` counts TFR and TBB from the last fall of the line DATA, not from its own pull. With a talker that
  still holds DATA low when the listener accepts, the two differ (F1). The sources ask the talker to release DATA with
  the fall of CLK, so I do not call this an error of the test.
