<!-- Problems found in the shared tools while working on batch C (am230x, sda2506, avr_pdi, swim, dcf77), and how they were worked around -->
# Batch C: problems found in the shared tools

## VCD timescale of judge_row.py (the same problem that batch A wrote down first)

- At 01:23 the shared judge_row.py was fixed (integer timescale). With the fixed judge, am230x, sda2506, avr_pdi and dcf77 are AGREES without a wrapper. Below is the record from before the fix.

- Symptom: the first judgement of am230x was `ROW_JUDGE am230x DIFFERS (decoded 0 of 22 expected)`. Giving the same VCD directly to sigrok-cli ends with `sr: input/vcd: Parsing timescale failed.` followed by `SamplerateError: Cannot decode without samplerate.`
- Cause: `vcd()` of `judge_row.py` multiplies by `float(e.get("samplerate_scale", 1))` and writes `$timescale 10.0 ns $end`. The VCD input of sigrok-cli 0.7.2 cannot read a timescale with a decimal point.
- Effect on batch C: without a sample rate, am230x and dcf77 give `SamplerateError` at the start and output nothing (decoded 0), and sda2506 stops at `1e6 / samplerate` in data mode and loses the bytes read (21 of 29). avr_pdi does not use the sample rate and is not affected (AGREES with the shared judge). swim has a second problem of its own, below. It cannot be avoided from the expect.json side (whatever is put in `samplerate_scale` becomes a float).
- Workaround: the shared file was not changed. For checking, `/dev/shm/sigrok_C/judge_fixed.py` (temporary, outside the repository) was made, which calls `judge_row.main` as it is but changes only the unit passed to `write_vcd` to `int` when it is an integer. The judging logic, expect and flip are those of judge_row.py. The "judgement" line of each row note gives both the result of the shared judge and that of the fixed wrapper.
- How to fix (proposal): write `f"{unit_ns:g}"` in `write_vcd`, or pass an `int` in `vcd()` when it is an integer. The `samplerate_scale` 25000 of dcf77 gives `10 * 25000 = 250000 ns`, so with `:g` it is written as `250000` and read as it is.

## The swim decoder cannot start on VCD input (sigrok-cli 0.7.2)

- Symptom: `sigrok-cli -i x.vcd -I vcd -P swim:swim=p0` ends with `AttributeError: 'Decoder' object has no attribute 'samplerate'` (pd.py line 116, `start()`) even on a VCD with the timescale fixed to an integer, and prints `Failed to start decode session.`
- Cause: `start()` of swim reads the sample rate, and sigrok-cli 0.7.2 passes the sample rate of a VCD input as metadata only after the decoder session has started. If the same record is turned into a session file with `sigrok-cli -i x.vcd -I vcd -o x.sr -O srzip`, the sample rate is known before the start and it decodes (checked in /dev/shm: `synchronization frame` appears on a record holding part of the entry sequence). The VCD input module has no sample rate option (`numchannels, skip, downsample, compress`), and `--config samplerate=` has no effect either.
- Effect: with judge_row.py (which uses only VCD) the swim row cannot be judged on any record (it ends with an exception). This is a problem between the versions of the decoder and the judge, not a problem of the chip record.
- Workaround: a path was added to `/dev/shm/sigrok_C/judge_fixed.py` which, with `VIA_SR=1`, turns the VCD made by judge_row.py into srzip and decodes it with the same `-P`, `-A` (expect, flip and comparison are those of judge_row.py). The swim note gives both results. If the judge is fixed, adding a step that converts to `.sr` looks like the smallest change.

## Full text of the checking wrapper (/dev/shm/sigrok_C/judge_fixed.py, outside the repository)

```python
# temporary judging wrapper that calls judge_row.py as it is, fixed to write the VCD timescale in integer form (for the batch C checks)
import sys
WT = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/sigrok_list_sub3_20261226"
sys.path.insert(0, WT + "/heldout/sigrok_list")
import judge_row as j
orig = j.sj.write_vcd
def wv(path, names, samples, unit_ns=10, t_end=0):
    u = unit_ns
    if float(u).is_integer():
        u = int(u)
    return orig(path, names, samples, unit_ns=u, t_end=t_end)
j.sj.write_vcd = wv
import os, subprocess
if os.environ.get("VIA_SR"):
    # swim: its start() needs the samplerate, which sigrok-cli 0.7.2 gives a VCD input only
    # after start; a srzip session file carries it before. Same stack, same annotations.
    odec = j.sj.decode
    def dec(vcd, pd, ann, extra_in=""):
        sr = vcd[:-4] + ".sr"
        subprocess.run([j.sj.SIGROK, "-i", vcd, "-I", "vcd", "-o", sr, "-O", "srzip"], check=True, capture_output=True)
        cmd = [j.sj.SIGROK, "-i", sr, "-P", pd, "-A", ann, "--protocol-decoder-samplenum"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr)
        import re
        out = []
        for line in r.stdout.splitlines():
            m = re.match(r"(\d+)-(\d+) (\S+): (.*)", line)
            if m:
                out.append((int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)))
        os.remove(sr)
        return out
    j.sj.decode = dec
sys.exit(j.main(sys.argv[1:]))
```

*Translated from Korean on 2026-12-26; the first version is in the history of this file.*
