<!-- Problems found in the shared tools while working on batch A (stepper_motor, seven_segment, tlc5620, signature, st7735), and how they were worked around -->
# Batch A: problems found in the shared tools

## sigrok-cli cannot read the timescale of the VCD that judge_row.py writes

- Symptom: the stepper_motor decoder gave no speed annotation (`... steps/s`) at all (first judgement DIFFERS, 23 of 46).
- Cause: `vcd()` of `judge_row.py` makes a float with `scale = float(e.get("samplerate_scale", 1))` and passes it as `unit_ns=unit * scale`, so the VCD header becomes `$timescale 10.0 ns $end`. sigrok-cli 0.7.2 prints `sr: input/vcd: Parsing timescale failed.` and decodes without knowing the sample rate (with a VCD of the same record written with `$timescale 10 ns` the speed annotations appear, checked directly in /dev/shm).
- Effect: decoders that use the sample rate (the speed of stepper_motor, and all decoders that separate bits by time) behave differently with this judge. Rows that shorten the time base (`samplerate_scale`) go the same way, so they need checking.
- How to fix (proposal, not fixed): if `scale` is an integer, pass it as `int`, or write `f"{unit_ns:g}"` in `write_vcd`.
- Workaround of batch A: for stepper_motor, `ann` in expect.json was narrowed to `stepper_motor=position`, so that the result is the same whether the judge is fixed or not. The speed is judged by the cocotb test from the period (exactly P ticks), and the speed text in the decoder's form is only left in sim.log. The decoders of the other four rows do not use the sample rate.

## The st7735 decoder stops at a command that is not in its table

- `put_desc` reads `META[cmd]` directly, so a command byte that is not in the table (for example 0x2D) gives a KeyError. So the flip control does not flip a command byte but one bit of the first pixel byte of RAMWR (flipping a command byte could make the judge end with an exception instead of "differs").

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
