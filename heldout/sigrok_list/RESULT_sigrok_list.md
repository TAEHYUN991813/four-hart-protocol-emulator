# sigrok list: results against the plan

The plan, the decoder list and a prediction for every row were time-stamped at 2026-12-26 00:16:34 KST
([SHA256SUMS_plan.txt](SHA256SUMS_plan.txt), OpenTimestamps). This file says what came out, where it differs from the
prediction, and what the judge (sigrok) does not check. The table per row is in [README.md](README.md).

## How a new row was judged

`judge_all.py` unpacks commit 27e9ec60 (`git archive` of src, test, firmware, tools, spec, macro, info.yaml) into a fresh
folder, adds only `fw/`, `test/`, `judge_row.py` and `rows.tsv` from this folder, and for every row runs:

1. the row's cocotb test on `fw/<row>.pe` (must pass, late flag 0);
2. `judge_row.py`: the pins the test recorded go to sigrok-cli 0.7.2 (libsigrokdecode4 0.5.3) as a VCD; the decoded texts must
   equal the test's `expect.json`, and the same record with one bit flipped at the row's flip spot must decode differently;
3. the same test on every `fw/<row>_bug*.pe` (a planted firmware bug): each must fail.

The run folders and result files are in `evidence/sigrok_list_27e9ec60_20261226/`.

The 22 rows were judged in four runs, one result file each: A (5 rows), D (6), B and C (10), iec (1). 21 PASS, 1 FAIL (lpc).
Runs A and D used the version of `judge_all.py` before the clean-copy fix below; A ran alone, and D made its own copy at its
start and nothing removed it before D ended, so their copies were intact. The B and C rows were judged again after the fix.

## Predictions that came out differently

| Row | Predicted | Outcome |
|---|---|---|
| ac97 | not possible (12.288 MHz bit clock) | works when slower (BIT_CLK 1 MHz; up to about 2 MHz passed); not at 12.288 MHz with `waitp` |
| em4305 | maybe | works |
| lpc | works (slow LCLK) | **fails**: sigrok's lpc decoder takes the clock after LFRAME# rises as START, LPC 1.1 section 4.2.1 puts START on the last clock with LFRAME# low; a hand-made waveform shaped by the spec fails the same way. The firmware was not changed to suit the decoder. |
| swim, maple_bus, flexray | maybe | work (flexray at 2.5 Mbit/s, maple_bus at 1.19 Mbit/s) |

## Problems found in the judge on the way (fixed before the final runs)

- `judge_row.py` wrote `$timescale 10.0 ns`; sigrok-cli 0.7.2 cannot parse it, so decoders that need the samplerate decoded
  nothing. Now an integer. Found by batch A; every final run is after the fix.
- sigrok-cli 0.7.2 passes a VCD's samplerate to the decoder only after the session has started; the swim decoder reads it in
  `start()` and the session fails. `judge_row.py` then converts the same VCD to srzip and decodes that; `judge.json` records
  `decoded_via`. Only swim takes this way.
- `judge_all.py`: two runs at once shared one clean copy and the first to finish deleted it; each run now has its own copy.
  The rows of the broken runs were judged again.

## What the judge does not check

sigrok checks the order and values of what is on the wires. Timing the decoder does not measure (setup and hold times, minimum
pulse widths, the iec TV time) is checked only by each row's own test, written from the source named in the row's notes.
Several rows were written without the original document; their notes say so:

- written from the decoder source only: sda2506 (datasheet download refused), dsi;
- written from memory of the document or from a secondary description: am230x, avr_pdi, swim, dcf77, miller, em4100,
  seven_segment (letters), signature;
- ac97 from the LM4550 codec datasheet instead of the AC'97 2.3 specification.

## Existing rows

[EXISTING_rows.md](EXISTING_rows.md) checks the 29 rows that rest on earlier records, condition by condition. Two are not
counted: ook (the chip only receives) and pwm (sigrok decoded nothing from the simulation record). Of the other 27, 9 have
every condition on record; the rest lack a flipped-record control or a planted-bug control, and 12 have no sigrok verdict on a
board capture (simulation decode only).
