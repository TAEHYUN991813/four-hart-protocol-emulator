<!-- Source, judgement, speed and failure record of sigrok row iec (Commodore serial bus, chip = device) (batch E) -->
# iec (plan section 4, row 32, sigrok judgement added to existing firmware)

- Role of the chip: one device on the bus (address 8). As listener it receives (ready for data on DATA, EOI response, data accepted), and as talker it sends (bits on CLK and DATA). It does not drive ATN. The controller (Commodore 64) is the model of the repository test.
- Firmware: `fw/iec.pe` = `firmware/cbm_iec.pe` as it is (same by cmp), planted bug: `fw/iec_bug.pe` = `firmware/cbm_iec_bug_tv.pe` as it is (data valid TV changed from 65 us to 50 us; by the repository records a bug that `test_cbm_iec_talk` catches, `heldout/planted_bugs_r4.md:48`).
- Test: `heldout/sigrok_list/test/test_iec.py`. It calls `ChipRig`, `case_session` and `SESSION` of the repository's `test/test_cbm_iec.py` without changing them. The session opens channel 2 in KERNAL order, sends "HI", reads "OK\r" and closes, and the 14 bytes on the bus must equal the SESSION table. The model judges all times of the timing table and the reports, and sigrok is used only as an outside reader.
- Source: there is no repository documentation page for this firmware in `docs/` (no page with the name cbm_iec in `docs/`, checked with `find docs -iname '*iec*'`). The firmware is explained in the head comment of `firmware/cbm_iec.pe`, and the records are `heldout/r4/cbm_iec/` (preregistration, results, failures, model review), `heldout/result_r4_cbm_iec.md` and `docs/flexibility.md:45`, `:58`. Originals used to write the firmware and model: Commodore 64 Programmer's Reference Guide (1982), printed pages 362 ~ 366 (figure 6-4, SERIAL BUS TIMING table and notes 4·5), second original KERNAL_C64_03 `serial4.0`·`open`·`save` (`docs/sources.tsv:27-31`). The sigrok decoder source was looked at only to match the form of the expected text (item = two hexadecimal characters, GPIB name, EOI) and the sort order.
- Speed: spec (near the typ values of the timing table: firmware TS 70 us, TV 65 us and so on; model C64 with `c64(ATN_WAIT=1000)`).
- What the decoder does not look at: it measures no time at all (TS, TV, TNE, TYE, TF and so on are only checked as edge order). It does not look at the listener's data accepted (DATA low) after a byte, so it does not know a frame error. For EOI it only looks that "after ready for data, DATA goes low while CLK stays high", and does not count 200 us. It does not look whether the address is this device, or at the reports (host FIFO). SRQ was not used.
- Words (peasm): 205 (`FWLOAD ... words=205`, sim.log). The planted-bug copy is also 205.

## Check results

| Check | Result |
|---|---|
| `run_row.sh iec` (started 01:47) | PASS (rc 0, TESTS=1 PASS=1, simulation 23.36 ms, wall clock 839 s, `@no_late_at_end` passed = late flag 0 at the end) |
| `judge_row.py iec` | AGREES (decoded 42 of 42 expected, match True, flipped record differs True, via vcd) |
| Flipped record | DATA (p2), from t 11,550,160 ns for 136,640 ns = the one cell of bit 0 of $4F. In the decoding only texts 23 and 24 change to `4E`, `N` (the other 40 are the same) |
| `FW=iec_bug.pe run_row.sh iec` (started 02:03) | FAIL (rc 2, TESTS=1 PASS=0 FAIL=1, wall clock 627 s): `AssertionError: 24 errors: ['11671.64 us: TV = 50.04 us, G p. 365 allows 60 to inf us byte 7 on the bus, bit 0', ...]` |

- Times the model measured from the chip (sim.log line `IEC session: us`): TS 71.6 us, TV 65.4 us, TNE 40.2 us, TYE 251.0 us, TEI 100.2 us, TDA 101.5 us, TBB 111.7 us, TRY 30.3 us, TF 0.51 us.
- By condition: (1) present, the chip drove on CLK·DATA the bits of $4F $4B $0D (EOI) that it sent as talker, and the decoder read them as they are; the EOI response on the listener side (DATA low) was also driven by the chip. (2) present (42 of 42). (3) present (the flip above). (4) present (the copy with the TV bug FAILs in the model's time judgement). (5) present. Speed: spec.
- About the planted bug: this bug (TV 50 us) has only the time wrong and the bits right, so sigrok iec is expected not to catch it (the decoder does not measure time; this was not run). What caught it is the model of the test. In the bug run the test failed and did not write expect.json, so it was not read with judge_row.
- First failure and why: none. The first run was PASS and the first judgement AGREES. In the expected text, the eoi that the decoder outputs as an empty cell is `" "`, and judge_row.py sorts the three annotations of the same start sample in text order, so the three texts of each byte were written sorted (decided by looking at the judge_row.py source before the first run).
- Note: `FWLOAD name=firmware/cbm_iec.pe` in sim.log is peasm writing the name of the repository file with the same text (`tools/peasm.py:350-357`). What was actually loaded is `ROW_FW` = `fw/iec.pe`, and the bug run loaded a different text as `name=firmware/cbm_iec_bug_tv.pe sha256=7c73ca24095e100a`.
- Difference from the earlier outside judgement: the outside judge in the repository record (`heldout/result_r4_cbm_iec.md`) was the iec decoder of DSView (3b027abe, a subclass that turns matched into a bit mask). This judgement uses the stock iec decoder of libsigrokdecode 0.5.3 of plan section 2, and ran without a subclass.

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
