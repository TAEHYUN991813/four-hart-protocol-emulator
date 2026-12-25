# Review of the mbus model and tests (blind round 4, pick 4)

Reviewer: a session other than the one that wrote the tests (sub2), 2026-12-23.
Files: `test/mbus_model.py`, `test/test_mbus.py` of 07_WT/blind4_t_mbus (uncommitted, as of 09:3x).
Source: "The M-Bus: A Documentation", Rev. 4.8 (sources/mbus/MBDOC48.PDF, 89 pages; the printed page number equals the PDF page). Text taken with `pdftotext -layout`.
Task row (heldout/candidates_r4.tsv): M-Bus (EN 13757-2) link layer, logic level after a level converter; slave answering SND_NKE and REQ_UD2 with RSP_UD.

Model-only runs on a copy of the tree (linux-mini, Icarus Verilog 13.0, cocotb 2.0.1, one at a time, `MBUS_SIDE=model`): `test_mbus_model` PASS (12 s), `test_mbus_model_bugs` PASS (14 s), all 21 planted errors caught by the case named for them.

## 1. Values against the source

| Item | Source (page, section) | Source value | Test / model | Verdict |
|---|---|---|---|---|
| Mark / space on the bus | p.14, 4.1 | "1" = Mark, "0" = Space | mark = 1, space = 0 | match |
| Quiescent state | p.15 | Mark | lines idle at 1; P0 must stay at 1 outside an answer (`_quiet`) | match |
| Direction | p.15 | half duplex | master and slave never send at once in the tests | match |
| Logic side of the TSS721, receive | p.19 | 7.9 V under Mark gives logical 0 on TX (TXI inverted) | P1 (TX pin) = 0 for a space | match |
| Logic side, transmit | p.19 | processor drives RX (RXI inverted); Mark = quiescent current | P0 (RX pin) = 0 for a space | match (RX is the non-inverted pin) |
| Echo | p.19 | "the signal on the RX(I) pins is echoed on the TX(I) pins" | Converter: P1 = master level AND P0 | match |
| Character | p.21, 5.1, Fig. 12 | start (space), 8 data, even parity, stop (mark): 11 bits | `levels()`, `receive()` samples 11 bits | match |
| Bit order | p.21, 5.1 | LSB first | LSB first (planted `msb_first` caught) | match |
| Parity | p.21, 5.1 | even, over the 8 data bits | even over data and parity bit (planted `odd_parity` caught) | match |
| Pauses | p.21, 5.1 | "no pauses within a telegram, not even after a stop bit" | start edges 11 bits +-1/16 apart (planted 0.5-bit pause caught) | match, with an own tolerance (see 2) |
| Bit rates | p.21 (300 to 9600), p.45, 6.4.1 (300 mandatory), Fig. 24 | 300, 2400, 9600 among the codes | 9600 (all cases), 2400 and 300 (one answer each) | match |
| Single character | p.22, Fig. 13 | E5h | E5h | match |
| Short frame | p.22, Fig. 13 | 10h C A CS 16h; CS over C and A | `short_frame` | match |
| Long frame | p.22 to 23 | 68h L L 68h C A CI data CS 16h; L = data + 3; CS over the L area | `long_frame`, `parse` | match |
| Control frame | p.23 | long frame without data, L = 3, CS over C A CI | `long_frame` without data | match |
| User data length | p.22, Fig. 13 | 0 to 252 bytes | assert len(C, A, CI, data) <= 255; tests use 0 to 28 | match |
| Check sum | p.25 | arithmetic sum without carry | `sum & 0xFF` | match |
| C field codes | p.24, Table 1 | SND_NKE 40h, REQ_UD2 5Bh/7Bh, SND_UD 53h/73h, RSP_UD 08h/18h/28h/38h | 40h, 5Bh/7Bh, 53h, RSP_UD expected 08h | match (08h is the interface choice, see 2) |
| A field 254 | p.24; p.30, 5.5 item 5 | all slaves answer, with their own address | answers expected to 254 with A = own address (planted `answers_with_address_254` caught) | match |
| A field 255 | p.24 | no slave answers | SND_NKE and REQ_UD2 to 255 ignored | match |
| A field 253 | p.24; p.63 | network layer, only after a selection | ignored (no selection is sent) | match |
| Address 0 | p.24 | unconfigured slaves | a slave at 250 must not answer 0 | match |
| SND_NKE answer | p.25, 5.4 | E5h | E5h | match |
| REQ_UD2 answer | p.26 | RSP_UD, or no answer if not received correctly or address mismatch | RSP_UD with the expected bytes | match |
| Answer time | p.25, 5.4 | 11 bit times to (330 bit times + 50 ms) after a valid telegram | from the end of the last stop bit: >= 11 x (bit - 40 ns), first edge before 330 bits + 50 ms | match, see 2 |
| Master repeat | p.26 | repeats after (330 bit periods + 50 ms) | `repeat_after_time_limit` waits that long, then repeats | match |
| Idle time | p.26 | at least 33 bit periods | 33 bits between exchanges | match (used more widely than the source, see 2) |
| Faults per character | p.26 | start, parity, stop bit | start bit (space for 1/8 only), parity (A field, stop character), stop bit (last character) | match |
| Faults per telegram | p.26 | start character, check sum, stop character | 12h, check sum with two bits inverted, 17h | match |
| Faults of long frames | p.26 | second start character, equal L fields, L + 6 characters | not tested as faults; the L count is used in `foreign_telegram` | gap, see 2 |
| FCB | p.23; p.25; p.27, 5.5.1 | first telegram with FCV = 1 after SND_NKE has FCB = 1; a slave with one RSP_UD "may simply ignore the FCB" | 7Bh after SND_NKE, 7Bh again, 5Bh, the same answer each time | match |
| RSP_UD fixed example | p.35, 6.2 | 68 13 13 68 08 05 73 78 56 34 12 0A 00 E9 7E 01 00 00 00 35 01 00 00 3C 16 | `FIXED` | byte for byte |
| RSP_UD variable example | p.43 to 44, 6.3.3 | 68 1F 1F 68 08 02 72 ... 8B 60 04 37 18 02 18 16 | `VARIABLE` | byte for byte |
| Other printed telegrams | p.33, 45, 47 (3), 50 (3), 57 | as printed | `PRINTED`, rebuilt by `long_frame` and parsed | byte for byte (p.57's header text says 1Fh, its bytes say 15h; the test uses the bytes) |

## 2. Looser, stricter, missing

The two choices the writer asked about first:

- **Edge tolerance of +-1/16 bit, and +-1/16 bit on the 11-bit start spacing.** The source gives no figure: p.21 points to WG4N86R2.DOC, which is not among the sources. So any figure is the test's own. 1/16 is much tighter than what a mid-bit sampling UART receiver needs: such a receiver tolerates a drift of about half a bit by the stop bit, which is a rate error of about 4.5 %. The test's figure allows about 0.6 % at the stop bit (planted 2 % long bits caught at the 4th edge). It is achievable at 40 ns timer resolution (1/16 bit is 6.5 us at 9600 Baud) and it is stated in the head of test_mbus.py. Acceptable as an own figure. It is stricter than the loosest reading, and the head says so.
- **11 bit times counted from the end of the last stop bit.** "After the reception of a valid telegram" (p.25) does not say whether reception ends at the middle or the end of the stop bit. Counting from the end is the stricter reading by half a bit, and the head of test_mbus.py marks it with *. Acceptable, since the telegram has not ended before its stop bit has. A slave that counts from the middle of the stop bit and answers at exactly 11 bits would fail. The head tells the reader this.

Other points (none needs a change):

- Looser by a tiny amount: the 11-bit minimum is reduced by 11 timer steps (0.44 us at 9600 Baud, 0.004 bit), for the 40 ns step. Stated in the code.
- Stricter than Table 1: RSP_UD must be 08h (ACD = DFC = 0), where Table 1 allows 08/18/28/38h. This is an interface rule of the head ("C = 08h"), not a source rule. Acceptable as stated.
- Wider than the source: the 33-bit idle time is used between every exchange, where p.26 names it only after failed attempts. The source gives no other minimum gap, so this is a free choice of the master, and it is stated.
- Gap: the long-frame faults of p.26 (second start character, unequal L fields, wrong count) are not sent. The task row asks only for SND_NKE and REQ_UD2, which are short frames. Long frames to the slave are optional (p.26: all but REQ_UD2 and SND_NKE), and the head lists SND_UD to the slave as not tested. So no answer of a correct slave depends on them in these tests. Noted only.
- Gap, stated in the head: REQ_UD2 with FCV = 0, REQ_UD1, more than one RSP_UD telegram, secondary addressing, baud switching, collisions.
- After a telegram that gets no answer, the master waits only 33 bits before the next one, while an answer may come up to 330 bits + 50 ms later. An unexpected late answer is still seen: every such telegram in the tests is followed by another step that checks P0. Planted errors that answer show this (`no_address_check`, `answers_0`, `answers_255` and the fault cases).

## 3. "Passes when" sentences against the code

- test_mbus_snd_nke, rsp_fixed, rsp_variable, fcb, addresses, foreign_telegram, repeat_after_time_limit, 2400, 300: each sentence describes what the case function checks. The counts (25, 37 and 9 characters) are right.
- test_mbus_faults: "still answers a good SND_NKE 33 bit times later" holds after three of the seven faults (stop bit, start character, start bit); the other four faults are followed by another faulty telegram. The sentence is not wrong for the case as a whole. A more exact wording would be "and answers a good SND_NKE after some of them".
- The decoder list in the head (E5 counts, 68 04 04 68 08 01 72 2F AA 16, 68 03 03 68 08 FA 72 74 16, 68 03 03 68 08 05 72 7F 16) agrees with the cases. The check sums are recomputed: AAh, 74h, 7Fh.

REVIEW PASS
