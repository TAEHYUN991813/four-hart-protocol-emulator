<!-- English summary of the two registrations in this folder, written after the five runs; the stamped Korean originals are the record -->
# Summary: PREREG_k3b_v4_rep.md and PREREG_k3b_v4_rep_ADD1.md

**What was registered** (2026-12-24 21:04:56, time stamp 21:04:58): the search of `../../board_k3b_v4_c16c4d8b_20261224` repeated for 28,800 s. The first test had made five searches; five cannot show a rare error. Bit, wiring, chip firmware, host firmware, prediction file and the rule for one search are those of the first test, byte for byte.

**How it repeats:** the host asks for 1.125 MHz and 562.5 kHz in turn. After each search it reads the chip's result 1,000 more times. One search in a hundred is a control: the host changes one bit of what it returns in round 37, and the chip has to mark that round as wrong. The chip firmware is loaded anew every 1,500 s.

**The prediction:** ends of -24 and +15 clocks at 1.125 MHz, -46 and +37 at 562.5 kHz, each within one clock of 20 ns, stamped in the first test. No search in which the chip's marks differ from what the host read, and no repeated read that differs.

**How it is judged** (`REP_JUDGE`), from the raw serial text only:

| Verdict | Meaning |
|---|---|
| `AGREES` | at least 1,000 searches at each speed, none wrong, no repeated read that differs, every control caught, at most 0.1 % unreadable |
| `DIFFERS` | one of the last four does not hold |
| `TOO_FEW` | fewer than 1,000 searches at one speed |

A search is right when all 48 marks of the chip equal what the host read, when the two ends and the offset follow from those marks by the rule in the firmware, and when they lie within one clock of the prediction.

**Stopping early** is allowed for one reason, to lend the board to another test. The searches up to then are judged by the same rule.

**Addition 1** (2026-12-24 23:25:07, time stamp 23:25:09, after the first run and before the second): the rest of the 28,800 s follows in further runs with nothing changed. Each run is judged alone. Totals are the sums of all runs, and one `DIFFERS` would make the total `DIFFERS`.

**What it cannot say:** anything about a made chip (it is an FPGA emulation), another board, host, wiring or temperature. The offset scale is the launcher's own, so an error of that scale would not show. No error in N reads is not an error rate of zero; the 95 % bound is about 3 / N.
