# Review of the tests and models of `x10_tw523` (fourth blind round)

Reviewer: a session other than the one that wrote the tests (sub3), 2026-12-23. Files read: `test/x10_tw523_model.py`, `test/test_x10_tw523.py`, against `GATE/blind4_20261222/sources/x10_tw523/technicalnote.pdf` (a scan with no text layer; every page was read as an image, Figures 5, 6 and 8 and page 9 at 300 to 400 dpi). Page numbers are the printed ones.

## 1. Values against the source

| Item | Source | Source value | Tests | Verdict |
|---|---|---|---|---|
| Half cycle | p.4 Figures 1, 2 | 8.333 ms | `HALF_US = 1e6 / 120` | same |
| Binary 1 / 0 | p.4 | 1 ms burst of 120 kHz at the zero crossing / no burst | three envelopes / none per half cycle | same |
| Three bursts | p.4 Figure 1 | 0, 2.778 ms, 5.556 ms | `BURST_US = (0, 2778, 5556)` | same |
| Envelope input level | p.6 "Opto-Coupled Signal Input" | high = 1 (carrier on), low = 0 (off) | P1 high = carrier; fault `invert` | same |
| Envelope width | p.5, p.6 Figure 6, p.9 | 1 ms -50 us +100 us | 950 to 1100 us | same |
| Envelope start | p.4 "within 50 us of this 60 Hz zero crossing reference"; p.5 "within 50 us of this zero crossing detect"; p.6 Figure 6 "Max. allowable delay from zero xing detect = 50 us"; p.9 "Max. allowable delay between transitions on zero crossing detect output and serial data input '0' - '1' transition 50 usec" | within 50 us; called a delay in Figure 6 and on p.9 | `_judge`: 50 us on both sides of the detect transition | looser on the early side, see 2 |
| Zero crossing detect delay | p.4, p.5, Figure 6, p.9 ("either transition") | at most 100 us after the zero crossing | `zc_delay` 0 to 100 us; `test_x10_tx_zc_limits` 0 / 100 us | same |
| Block | p.4 Figure 3, Figure 4 | 11 cycles: start 2, house 4, key 5 | `BLOCK_HC = 22` | same |
| Start code | p.4 Figure 4, p.5 | 1110, the only code without complement | `START = (1, 1, 1, 0)` | same |
| Bit order and complement | p.4 Figure 4 | start, H1 /H1 H2 /H2 H4 /H4 H8 /H8 D1 /D1 ... D16 /D16 | `block_bits` | same; Figure 4 (A, key 2) bit by bit: `FIG4` matches the printed row 1110 0110 1001 1010 1001 01 |
| House codes A to P | p.5 Figure 5 | H1 H2 H4 H8 | `HOUSE` | all 16 rows read from the figure and compared: same |
| Key codes 1 to 16 and 16 functions | p.5 Figure 5 | D1 D2 D4 D8 D16 | `KEY` (Pre-Set Dim "X" as two entries, D8 = 0 and 1) | all 32 rows read and compared: same |
| Pairs | p.4 | groups of 2, 3 cycles between groups | `follow`, `GAP_HC = 6`; faults `gap`, `pair_gap`, `extra` | same |
| Dim, bright | p.4; p.5 NOTE 1 | continuously, at least twice, no gaps; 3 cycles before a different code | `pair_dim` (A/Dim x 3); host asks 2 or more | same |
| Receive output level and time | p.3 | a "1" is a negative going pulse 1.1 ms long, from about 100 us after the zero crossing; sample 500 to 700 us | `RX_FALL_US 100`, `RX_WIDTH_US 1100`; model samples at 600, also 500 and 700 in `model_talk` | same |
| Receive pulse limits | p.7 Figure 9 | low at most 200 us, high again no earlier than 1 ms after the zero crossing point | `RX_FALL_MAX_US 200`, `RX_RISE_MIN_US 1000`; `rx_earliest`, `rx_latest` with the detect 0 and 100 us late | same |
| Receive output timing | p.3, p.6, p.7 Figure 8 | coincident with the second transmission; only the first burst of three | `Tw523._receive`, `_give` | same |
| Figure 8 | p.7 | A 1; 12 pulses on the receive output under the second transmission | `FIG8 = [0, 1, 2, 5, 6, 8, 11, 13, 14, 16, 19, 21]`: the 1s of A/1, and the 12 ticks of the figure line up with the bursts of the second transmission | same |
| Own codes received | p.3 | "The TW523 will also receive the codes it transmits"; collision when they differ | `echo_differs` | same |
| Dim/bright output | p.5 NOTE 3 | "the first dim or bright code received, followed by every third code received" | READING: blocks 1, 4, 7, ...; five blocks of dim give two outputs | reading stated |
| Output pins | p.9 | zero crossing detect and receive outputs are open collector, pull-up needed | the bench has the pull-ups; the chip must not drive P0, P2 | same, see 2 for how it is checked |
| Host numbers | (chosen) | weights 1, 2, 4, 8, 16 of the column names | A = 6, key 2 = 7, Dim = 18; the eight host byte pairs in the docstring table recomputed from Figure 5: all same | consistent |
| `BLOCKS` | p.5 Figure 5 | A/2, A/Dim, F/All Lights On, B/3 | recomputed by hand: all four strings same | same |

## 2. Looser or stricter than the source; gaps

- Looser (to fix, item 1 below): the envelope start. The model accepts an envelope that begins up to 50 us **before** the zero crossing detect transition (`_judge`: `abs(rise - z - burst) <= 50 us`). p.4 and p.5 say "within 50 us", but Figure 6 and the AC characteristics on p.9 both call the 50 us a "delay" from the detect transition to the envelope's 0-1 transition. The READING in `_judge` cites neither. No planted fault starts early (`delay` 60 is late only), so a product that starts 40 us before the transition passes every test.
- Looser (to fix, item 2): "The chip never drives P0 or P2" (header) is checked only once per half cycle, 4 ms after the zero crossing (`Chip._poll`), so a drive of P0 or P2 that ends within a half cycle is not seen.
- Stated readings, acceptable: a code may start at either transition of the detect output (Figure 4 draws a positive one, p.4 gives the reason for three phases); the 50 us also around bursts 2 and 3; NOTE 3 as blocks 1, 4, 7.
- Chosen host interface (header "Host interface"): the pins, the 3-byte request, the 2-byte report and its time window (`last - 1 <= k <= last + 2`, which matches "no earlier than the half cycle of D16 and no later than two half cycles after"), the 10 us after start for P1 low, the 12 half cycles allowed before a request starts, `TICKS_10US` and the 1/25 scale: all consistent with the source and with each other; the scaled tests scale the model's times by the same factor.
- No gap against the task row: transmit (envelopes, order, complement, pairs, gaps, dim), receive (sampling window at both Figure 9 limits, start at either transition, own codes, collision) are tested; what is left out (line monitor, random delay, Extended Code and Extended Data bytes, 50 Hz) is listed with its reason.

## 3. "Passes when the chip ..." against the code

All docstrings match what the scenarios check, with the two looser points above.

## 4. Runs

The three tests without the chip were run on a copy of the tree (Icarus Verilog 11.0, cocotb 2.0.1): `test_x10_model_references` PASS (Figures 4, 5 and 8), `test_x10_model_talk` PASS (five settings incl. envelopes at 45 us late / 955 us and 0 us / 1095 us, samples at 500 and 700 us), `test_x10_model_faults` PASS (19 planted faults, each fails its exchange with the named message).

## To fix

1. Envelope start window: follow Figure 6 and p.9 ("delay" from the detect transition, at most 50 us) and judge 0 to +50 us after the transition (bursts 2 and 3 likewise around 2.778 and 5.556 ms), with a planted fault that starts early (for example 10 us before the transition); or keep both sides and write in the READING of `_judge` why "within" (p.4, p.5) is taken over "delay" (Figure 6, p.9). The header ("each envelope within 50 us of the zero crossing detect") should say which.
2. Check "the chip never drives P0 or P2" at every change of `uio_oe` (as the pins of the other side are followed), not once per half cycle.

## Second look (2026-12-23, after the two fixes)

Compared with the files before the review (the test session's copy); only these parts changed:
1. Envelope start: `_judge` now takes the first envelope 0 to +50 us after the detect transition, and its READING cites p.5 ("within 50 us ... See Figure 6"), p.4, Figure 6 and p.9 ("Max. allowable delay"), so an envelope before the transition fails. Bursts 2 and 3 keep 50 us to either side of 2.778 and 5.556 ms after the transition. That reading is acceptable: they follow no transition of their own, the source gives them no tolerance, and the same 50 us is used. The header and the docstring of `test_x10_tx_zc_limits` say the same. A planted fault `early` (40 us before the transition, delay 0) was added and fails `pair_dim` with "envelope starts -40.0 us ... not 0 to 50 us"; it passes `rx_code`.
2. P0 and P2: `Chip._drives()` judges `uio_oe` at every change, from before the firmware is loaded to the end; the once-per-half-cycle check in `_poll` was removed. The header says so.

Runs on a copy of the fixed tree: `test_x10_model_references`, `test_x10_model_talk` (incl. bursts 2 and 3 45 us early at 0 / 1095 us) and `test_x10_model_faults` (20 planted faults) PASS.

SHA-256 (first 16 hex digits) of the files reviewed: `test/x10_tw523_model.py` c6e7b8785c4c9419, `test/test_x10_tw523.py` 867a8be415d1a18f.

REVIEW PASS
