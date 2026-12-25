# Review of the cbm_iec model and tests (blind round 4, pick 2)

Reviewer: a session other than the one that wrote the tests (sub2), 2026-12-23.
Files: `test/cbm_iec_model.py` (sha256 2ea4162e2ca594d6...), `test/test_cbm_iec.py` (eb6b31be64f3e976...), uncommitted.
Sources: Commodore 64 Programmer's Reference Guide, 1982 (G; printed pp. 362 to 366 = PDF pp. 381 to 385; the table of p. 365 was read from the rendered page, not only from the text layer), KERNAL_C64_03 serial4.0, open, save (K).
Task row: Commodore serial IEC bus (ATN, CLK, DATA, with EOI), talker and listener.

Model-only runs on a copy of the tree (linux-mini, Icarus Verilog 13.0, cocotb 2.0.1, one at a time): `test_cbm_iec_model` PASS (11 s), `test_cbm_iec_model_controls` PASS (8 s). All 27 planted errors fail the case named for them. `msb_first` and `late_sample` fail through the command byte under attention, which the faulty device then misreads, so they are not addressed. That is a fair catch of the same fault.

## 1. Values against the source

Table SERIAL BUS TIMING, G p. 365 (min / typ / max, us):

| Symbol | Source | Model TABLE | Verdict |
|---|---|---|---|
| TAT ATN response, note 1 | - / - / 1000 | (None, None, 1000) | match |
| TH listener hold-off | 0 / - / inf | (0, None, inf) | match |
| TNE non-EOI response to RFD, note 2 | - / 40 / 200 | (None, 40, 200) | match |
| TS bit set-up talker (marker 4) | 20 / 70 / - | (20, 70, None) | match, see 2 |
| TV data valid | 20 / 20 / - | (20, 20, None), external 60 | match with note 4 text |
| TF frame handshake, note 3 | 0 / 20 / 1000 | (0, 20, 1000) | match |
| TR frame to release of ATN | 20 / - / - | (20, None, None) | match |
| TBB between bytes | 100 / - / - | (100, None, None) | match |
| TYE EOI response time | 200 / 250 / - | (200, 250, None) | match |
| TEI EOI response hold, note 5 | 60 / - / -, external 80 | (60, None, None), external 80 | match |
| TRY talker response limit | 0 / 30 / 60 | (0, 30, 60) | match |
| TPR byte-acknowledge (marker 4) | 20 / 30 / - | (20, 30, None), not measured | match, see 2 |
| TTK talk-attention release | 20 / 30 / 100 | (20, 30, 100) | match |
| TDC talk-attention acknowledge | 0 / - / - | (0, None, None) | match |
| TDA talk-attention ack. hold | 80 / - / - | (80, None, None) | match |
| TFR EOI acknowledge | 60 / - / - | (60, None, None) | match |

Other values:

| Item | Source | Test / model | Verdict |
|---|---|---|---|
| Pins | G p. 363: ATN 3, CLK 4, DATA 5 | P0 ATN, P1 CLK, P2 DATA, chip never drives ATN | match (pin mapping is the interface) |
| Line type | G schematic: open collector, pull-up | wired AND, chip may only pull low (`high` list must stay empty) | match |
| Addresses | G p. 362: 4 to 31 | 4 to 30; 31 left out because LISTEN 31 = $3F = UNLISTEN | match, reasoned |
| Controller | G p. 362: only the C64 | always the model | match |
| Talkers | G p. 362: only one at a time | a TALK to another device ends the talker (`talking = mine is not None`) | match |
| Listeners | G p. 362: any number | two_listeners, listen_to_device | match |
| Bit order | K serial4.0 ISOUR (ROR BSOUR) | LSB first | match |
| 1 bit | K ISR01/ISRHI: DATAHI | a 1 is DATA released (high) | match |
| Bit valid | G Figure 6-4: data valid while CLK is high | sampled on the rise; change while CLK high or at the rise is an error | match |
| LISTEN, TALK | K LISTN, TALK: ORA #$20, ORA #$40 | $20 + device, $40 + device | match |
| UNLISTEN, UNTALK | K UNLSN, UNTLK: #$3F, #$5F | $3F, $5F | match |
| Secondary address | G p. 296 (text): "ORed with $60" | $60 + channel | match |
| Open, close | K open OPENI ORA #$F0; K save CLSEI ORA #$E0 | $F0, $E0 + channel | match |
| Attention | G p. 365 text: all devices start listening; the addressed one must answer in a preset time | every device pulls DATA low within TAT; reports only for its own LISTEN/TALK | match |
| EOI | G Figure 6-4 middle | talker leaves CLK high, listener DATA low for TEI after TYE, talker starts within TRY | match |
| Frame error | G note 3 | no data accepted within 1000 us, reported, talker stops | match |
| Turnaround | G Figure 6-4 bottom | C64 holds DATA low, releases ATN, TTK later CLK; device pulls CLK low TDC later, holds TDA | match |
| UNLISTEN, UNTALK | G p. 303: "get off the serial bus" | the device lets go of CLK and DATA within 1000 us (OFF_BUS) and stays off | match, limit is the test's |

## 2. Looser, stricter, missing; the readings the writer asked about

**To fix (documentation only):**

1. **Note 4 refers to two rows that its own text does not name.** In the printed table (p. 365, rendered page), the superscript 4 is on "BIT SET-UP TALKER" (TS) and on "BYTE-ACKNOWLEDGE" (TPR). The text of note 4 says "TV and TPR minimum must be 60 us for external device to be a talker". The tests take the text: TV >= 60 for the chip as talker, TS >= 20. The source itself is inconsistent here, and neither file says so. The model's comment quotes note 4's text, and the test head says only "notes 4 and 5 for an external device". Please state in the head of test_cbm_iec.py (or next to EXTERNAL_MIN) that the marker is on TS while the text names TV, that the tests follow the text, and that TS stays at the table's 20 us. The reading itself is sound: the note's text is explicit and its second symbol, TPR, agrees with a marker. But a reader of the tests cannot see that a choice was made. A chip with TS between 20 and 60 us passes these tests and would fail under the marker reading.

**Acceptable as they are (the writer's questions):**

- TPR not measured: no diagram of Figure 6-4 shows where TPR starts and ends, so any measurement would be a guess. Accepted; the model says so.
- Note 4 as TV >= 60 and TS >= 20: see item 1. Accepted once documented.
- Limits where the table has no maximum: HANG 8 ms (TH, TBB, TDA, TYE and the other unbounded waits), OFF_BUS 1000 us (release after UNLISTEN/UNTALK, by analogy with TAT), ATN_HIGH 100 us and AFTER_ANSWER 50 us (controller timings, not judged on the chip). All are named as the tests' own. The host hold-off case keeps the host away for 6 ms, inside HANG. Accepted.
- TYE with two listeners: TYE is measured from the device's own release of DATA. A device that counts from the rise of the line (later, when the slower listener releases) has a longer own-release interval and passes too, so both readings pass. The second listener gives its EOI response together with the chip (`follow`). Accepted.
- Ignoring CLK edges while DATA is low during a turnaround (listen_to_device): Figure 6-4 does not state it as a rule. It follows from the figure, where the talker starts bits only after "listener ready-for-data", that is DATA high on the line. During the turnaround the C64 holds DATA low ("becomes listener, clock high, data low"), so no frame can be in progress. The derivation is sound, and the test's docstring states the requirement.

**Other notes (no change needed):**

- Stricter than the loosest reading: a DATA change at the same instant as the CLK rise is an error. Figure 6-4 draws data valid before the rise, so this is the figure's order.
- Not tested: SRQ and RESET (not used, stated), the device-not-present path of the controller (a property of the C64, not of the device), and more than two listeners.
- The secondary-address report covers any command byte outside $20 to $5F after the LISTEN or TALK. This is the interface, wider than the source's $60/$E0/$F0 forms, which are all covered.

## 3. "A correct chip ..." sentences against the code

Each docstring of test_cbm_iec_attention, listen, listen_range, listen_holdoff, talk, talk_range, frame_error, not_addressed, two_listeners, listen_to_device, atn_interrupts and session describes what its case function checks, with the right numbers: TAT 1000, TF 1000, TYE >= 200, TEI >= 80, TS >= 20, TV >= 60, TDA >= 80, TNE 195 still not EOI, 6 ms host pause, TH 1 ms / TF 990 us / TYE 600 us of the slow listener. No mismatch found.

## 4. External judge (GATE/blind4_20261222/judge_cbm_iec)

- `decw/iec/dsview_pd.py` is byte for byte `dec/iec/pd.py`, the DSView decoder kept as received (not checked here against commit 3b027abe upstream). `decw/iec/pd.py` subclasses it, and its only change is a `matched` property. It turns the tuple of booleans that libsigrokdecode 0.7.2 sets into `sum(1 << i for the i that matched)`, the bit mask that DSView's library gives. The decoder reads `matched` only as `self.matched & (1 << 0)` and `& (1 << 1)` (lines 130 and 159), so the meaning of each test is unchanged.
- Run here with sigrok-cli 0.7.2: the model's typical and slow session VCDs decode to exactly the 14 rows of SESSION (items, gpib, eoi). The fast one (model device at TH = 0) decodes 2 rows, as the test head says: the decoder needs time between the rise of CLK and that of DATA, which TH = 0 does not give and any chip does.

## 5. Second look (after the fix)

- `test/cbm_iec_model.py` is now sha256 19a193511e31ccb9...; `test/test_cbm_iec.py` is unchanged (eb6b31be64f3e976...).
- Lines 57, 58 and 65 mark TS and TPR as "marked 4" and TV as "not marked, but named in the text of note 4". Lines 73 to 76, above EXTERNAL_MIN, say that G contradicts itself, that the tests follow the text (TV >= 60, TS >= 20), and that a chip with TS between 20 and 60 us passes although the marker reading forbids it. Item 1 of section 2 is done.
- The syntax tree of the new model (docstrings included) is the same as that of the version reviewed above, so only comments changed and no check moved.
- The decoder kept in `judge_cbm_iec/dec/iec/pd.py` has git blob e87a59f5430e3dd22af43d9828fcbf1fe865014e, given as that of libsigrokdecode4DSL/decoders/iec/pd.py in DSView commit 3b027abe705de8048975b0024c1d299297229466. Checked here with `git hash-object`.

REVIEW PASS
