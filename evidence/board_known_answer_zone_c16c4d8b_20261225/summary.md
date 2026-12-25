# board_known_answer_zone_c16c4d8b_20261225

The second sealed test on the submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 `c16c4d8b`, not a chip). The first sealed test (`evidence/board_known_answer_c16c4d8b_20261225`) left out the read instants near the host's own SCK rising edge. This one hides settings only there: -8 ≤ 2S - T ≤ 20 ticks, that is the host reads from 28 ns before to 69 ns after its SCK rise (1,871 settings), where an ordinary SPI host reads. Host, wiring, bit, chip firmware and the way a trial runs are those of the first test: an STM32G474 running our own firmware draws T and S at random, seals them with SHA-256, the chip searches both ends of the window without being told, and only then is the seal opened; one seal in 16 holds a false setting. Registration `registration/PREREG_known_answer_zone.md` (written 2026-12-25 01:17:47, OpenTimestamps proof `.ots` of 2026-12-25 01:19:01).

## At a glance

- **`KA_JUDGE AGREES`** (true envelopes matched 4657 of 4657, false envelopes noticed 343 of 343).
- Sealed trials 5000, unreadable 0; 1731 different settings, T 128 to 256 ticks, S 60 to 138 ticks (1 tick = 6.944 ns).
- True seals: 4657 of 4657 matched (early end within 2.5 clocks of its line, late end within -2.5 to +4.5 clocks). False seals: 343 of 343 noticed.
- Early end: -1.52 to 0.95 clocks from its line; slope 1.00323 (judged; fitted over all trials against the settings actually used). Late end (true seals): -0.89 to 4.27 clocks, mean +1.25 (from the recount); slope 0.98746 (measured only).
- Read instant from the early end, bit length known (true seals): mean absolute difference 6.1 ns, largest 30.5 ns (signed mean -2.2 ns). The chip's ends are whole clocks (20 ns), so most of the mean comes from that rounding; this is not a claim of precision finer than one clock.
- Read instant from the late end: signed mean +25.0 ns late, largest 85.3 ns. Estimating the bit length from both ends as in the first test (reference only): read instant mean 25.7, largest 85.4 ns; bit length mean 28.1, largest 87.5 ns.
- Two constants, fixed from 64 open settings before the first sealed trial: c_lo -0.63, c_hi -5.89 clocks.
- Judge re-run by this tool on `run/run_main/vcp.txt.gz`: `run/run_main/judge.txt` byte for byte (`run/judge_rerun.txt`), and the same `trials.tsv`.
- The director's independent recount (`evidence/board_known_answer_zone_c16c4d8b_20261225/tools/recount_zone.py`, no judge, no common module), run again here: the same as its recorded output (`recount/runs_zone_recount.txt`, `recount/recount_zone_rerun.txt`): `in order 5000 seals that open 5000 maps equal 5000`; `true envelopes 4657 matched 4657 | false envelopes 343 rejected 343`.

## Predictions that missed, and the late-end limit

- Every prediction used by the judge held. Two predictions not used by the judge missed: the read instant from the late end, predicted signed mean +27 to +31 ns, measured +25.0 ns; predicted largest 70 to 75 ns, measured 85.3 ns. (Early end, predicted: signed mean about -3 ns, mean absolute 6 to 7 ns, largest 20 to 35 ns; measured -2.2, 6.1, 30.5 ns.)
- The late-end limit +4.5 clocks was set before the stamp from 260 development trials (largest +3.66); the limit first named was +4.0. In this run 2 true seals had the late end above +4.0 (largest 4.27), 28 above +3.5, 0 above +4.5. With the limit at +4.0 the verdict would have been DIFFERS.

## Run

- Run: 2026-12-25 01:23:20 to 2026-12-25 01:27:30 (first and last command in the raw text). `KA ID CLK HSE24 TIMHZ 144000000 SCKSPEED 3`.
- Lines in the raw text: 5000 SEAL, 5000 ENV. `KA_LOOP_END 2026-12-25 01:27:30 hidden trials 5000, unreadable 0 (all trials done)`.
- G474_PINS MODER abff49af (PA4 1 PA5 2 PA6 0 PA7 1) AFRL 0010cc00 (PA5 AF1) -> OK; RTL_REV 0x10; G474_RESTORE OK.
- Pin gate: `2026-12-25 01:21:35 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before known_answer_zone c16c4d8b`
- Pin gate: `2026-12-25 01:28:17 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after known_answer_zone c16c4d8b`

## The rule

RHO = 50/144 clock per tick (the ratio of two crystals, not fitted):

    lo = RHO * (S - T) + c_lo      judged: |distance| <= 2.5 clocks
    hi = RHO * S + c_hi            judged: -2.5 to +4.5 clocks (near the SCK rise the late end comes late)

c_lo and c_hi are the delays the wires, pins and the host's read path add. They were measured on open settings and fixed before the sealed trials; nothing else is fitted. So the test shows that the chip's early end follows the host's read instant one for one; it does not measure the absolute delay.

## Self test

- Fake host (`evidence/board_known_answer_zone_c16c4d8b_20261225/tools/selftest/fake_g474.py`): 18 of 18 cases as expected, `KA_SELFTEST PASS` (`selftest/result_20261225.txt`).
- Development checks of the zone before the stamp: `evidence/board_known_answer_zone_c16c4d8b_20261225/tools/devcheck/` (scripts and outputs, on the open trials of the first test's dev runs, which are in `evidence/board_known_answer_c16c4d8b_20261225/dev_runs/`).

## What it shows and what it does not

- Near the host's own SCK rise, the chip's early end still follows a host setting it is not told, one for one, with two constants fixed in advance. Not the absolute delay.
- The late end comes late there, up to 4.27 clocks; inside the registered limit, but the limit was chosen from development data, and a limit of +4.0 would have failed.
- The read instant can be told from the early end only when the bit length is known; from both ends the error is larger (see above).
- The FPGA emulation of the v4 RTL, not a made chip; one board, one host, one wiring, one room temperature. The host runs our own firmware.

## Files

- `registration/`: the registration and its OpenTimestamps proof, byte for byte. Its section 10 holds the sha256 of 30 files; `registration_check.txt` compares that table with the files at build time.
- `run/`: result lines, judge output and its re-run, trials table, raw text (`run_main/vcp.txt.gz`, as written by the runner), board and G474 logs, the runner's standard output. The G474 flash backup is not copied.
- `recount/`: the director's recount output and its re-run; the re-run of the registered `recount.py` of this test.
- `selftest/`: the fake-host self test. `tools/`: the registered files of this test (judge, common module, recount, host loop, runner, G474 firmware, fake host, development checks, the result sentences written before the run), the director's recount, the chip images, this tool.
- `bitstream.sha256`, `built_from.txt`: the bit and its source. `original_files.sha256`: the hash of every original copied.
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.
- Paths of the work machine are written as `<work>` and `<home>`, other folders of the work disk as `<other work>`, the board's home as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the ST-LINK serial as `<ST-LINK serial>`, the JTAG cable serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`, which is kept byte for byte so that its time stamp verifies; `redactions.tsv` gives the hash of each file before the change. A redacted registered file no longer has its registered sha256; `original_files.sha256` keeps the original's.
