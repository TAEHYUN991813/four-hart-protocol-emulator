# board_known_answer_c16c4d8b_20261225

The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 `c16c4d8b`, not a chip) runs the chip firmware of the K3b window search (`evidence/board_known_answer_c16c4d8b_20261225/tools/images_pel_auto2.json`, byte for byte). The host is an NUCLEO-G474RE running our own firmware (`evidence/board_known_answer_c16c4d8b_20261225/tools/g474_ka/`): an SPI master (mode 0) made from a timer and DMA. For each trial the host draws a random bit length T and read instant S, seals them with SHA-256 and prints the seal; the chip searches both ends of the host's sampling window without knowing T and S; the PC writes its estimate of T and S from the chip's two ends; only then is the seal opened. One seal in 16 (also random) holds a false setting, which must not fit. The registration (`registration/`, written 2026-12-25 00:25:15, OpenTimestamps proof beside it) fixed the rule, the limit and the files before the first sealed trial.

## At a glance

- **`KA_JUDGE AGREES`** (true envelopes matched 9388 of 9388, false envelopes noticed 612 of 612).
- Sealed trials 10000, unreadable 0; 6738 different settings, T 128 to 256 ticks, S 48 to 185 ticks (1 tick = 6.944 ns, 144 MHz timer on the Nucleo's 24 MHz crystal).
- True seals: 9388 of 9388 matched (both ends within 2.5 clocks of the line). False seals: 612 of 612 noticed.
- Error of the estimated read instant (true seals, absolute difference): mean 5.7 ns, largest 29.2 ns; of the estimated bit length: mean 7.6 ns, largest 33.3 ns. The chip's ends are whole clocks (20 ns), so most of the mean comes from that rounding; this is not a claim of precision finer than one clock.
- Slopes (1 means one for one; fitted over all trials against the settings actually used, USED): upper end 1.00032, lower end 0.99863.
- Two constants, fixed from 64 open settings before the first sealed trial: c_lo -0.62, c_hi -5.94 clocks (64 of the open settings within the limit).
- Judge re-run by this tool on `run/run_main/vcp.txt.gz`: `run/run_main/judge.txt` byte for byte (`run/judge_rerun.txt`), and the same `trials.tsv`.
- Recount without the judge or its module (`evidence/board_known_answer_c16c4d8b_20261225/tools/recount.py`, run again here, `recount/recount_out.txt`): `in order 10000 seals that open 10000 maps equal 10000`; `true seals 9388 matched 9388 | false seals 612 noticed 612 | settings 6738 | envelope bytes {16}`.
- Independent recount by another agent (`recount/sub2/`): run again here, rc 0; last line `SUMMARY recount_sub2 AGREES: true 9388/9388, fakes detected 612/612, complete 10000/10000, seal_bad 0, read-instant |err| mean 5.7 ns max 29.1 ns, slopes hi 1.00032 lo 0.99863, const -0.62 -5.94`.

## Run

- Run: 2026-12-25 00:27:24 to 2026-12-25 00:35:44 (first and last command in the raw text). `KA ID CLK HSE24 TIMHZ 144000000 SCKSPEED 3`.
- Lines in the raw text: 10000 SEAL, 10000 ENV. `KA_LOOP_END 2026-12-25 00:35:44 hidden trials 10000, unreadable 0 (all trials done)`.
- G474_PINS MODER abff49af (PA4 1 PA5 2 PA6 0 PA7 1) AFRL 0010cc00 (PA5 AF1) -> OK; RTL_REV 0x10; G474_RESTORE OK.
- Pin gate: `2026-12-25 00:25:28 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before known_answer c16c4d8b`
- Pin gate: `2026-12-25 00:36:35 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after known_answer c16c4d8b`
- Distance from the line of the used setting to the chip's answer (from the judge): lower end -1.74 to 1.04 clocks (mean of the absolute value 0.29), upper end -1.09 to 1.45 clocks (mean 0.29).
- Where the host really reads (from the judge, open settings at three periods):
  - T 128 ticks: SCK seen high from S = 62 (the rise is at 64), mixed span 0 ticks, ERR 0
  - T 192 ticks: SCK seen high from S = 94 (the rise is at 96), mixed span 0 ticks, ERR 0
  - T 256 ticks: SCK seen high from S = 126 (the rise is at 128), mixed span 0 ticks, ERR 0

## The rule

The two ends of the window found by the chip must follow two lines, RHO = 50/144 clock per tick (the ratio of two crystals, not fitted):

    lo = RHO * (S - T) + c_lo
    hi = RHO * S + c_hi

c_lo and c_hi are the delays the wires, pins and the host's read path add. They were measured on open settings and fixed before the sealed trials; nothing else is fitted. So the test shows that the chip's answer follows the host's read instant one for one; it does not measure the absolute delay.

Excluded from the experiment: read instants from 4 ticks before to 10 ticks after the host's own SCK rising edge (28 ns before to 69 ns after). In the dev runs, near that edge the upper end did not follow S (the host's SCK rise pushes the slow MISO rise of the wire beside it over the threshold); the host still read right there, but the right answer cannot be computed from S. Registration sections 2.1, 7 and 8.2.

## Before the registration: dev runs (open settings only, no seals)

Each dev run is judged by its own judge of that time (`dev_runs/dev_*/05_scripts/judge_ka.py`); this tool ran it again on the run's raw text. Their verdict is not `AGREES` because they hold no sealed trials, by design.

- `dev_runs/dev_0003/` (00:03): re-run byte for byte the same as its `run_main/judge.txt`; constants c_lo -0.62, c_hi -5.69 clocks from 464 open settings, 440 of them within 1.5 clocks of the line; `KA_JUDGE DIFFERS true envelopes matched 0 of 0, false envelopes noticed 0 of 0`.
- `dev_runs/dev_0009/` (00:09): re-run byte for byte the same as its `run_main/judge.txt`; constants c_lo -1.82, c_hi -7.16 clocks from 1564 open settings, 1158 of them within 1.5 clocks of the line; `KA_JUDGE DIFFERS true envelopes matched 0 of 0, false envelopes noticed 0 of 0`.
- `dev_runs/dev_0014/` (00:14): re-run byte for byte the same as its `run_main/judge.txt`; constants c_lo -0.56, c_hi -5.93 clocks from 4064 open settings, 4060 of them within 1.5 clocks of the line; `KA_JUDGE DIFFERS true envelopes matched 0 of 0, false envelopes noticed 0 of 0`.

## Self test and simulation

- Fake host (`evidence/board_known_answer_c16c4d8b_20261225/tools/selftest/fake_g474.py`): 12 of 12 cases as expected, `KA_SELFTEST PASS` (`selftest/result_20261225.txt`; one case without faults, eleven with a planted fault).
- Simulation of the chip RTL with 24 settings inside the range (`prediction/summary_37.txt`): largest distance: lower end 0.83, upper end 0.69 clocks (limit of the experiment 2.5); chip map equal to the host's map in 37 of 37 searches.

## What it shows and what it does not

- The chip's two window ends follow a host setting it is not told, one for one, with two constants fixed in advance. Not the absolute delay.
- No read instant near the host's own SCK rising edge (28 ns before to 69 ns after); a host that reads on its SCK rise was the earlier K3b run.
- The FPGA emulation of the v4 RTL, not a made chip; one board, one host, one wiring, one room temperature.
- The setting stays in the G474 and cannot change after the seal, but the record is written by our PC; others would have to run the published firmware and tools again.

## Files

- `registration/`: the registration and its OpenTimestamps proof, byte for byte. Its section 9 holds the sha256 of the registered files (there is no separate SHA256SUMS file); `registration_check.txt` compares that table with the files at build time.
- `run/`: result lines, judge output and its re-run, trials table, raw text (`run_main/vcp.txt.gz`, as written by the runner), board and G474 logs, the runner's standard output. The G474 flash backup is not copied.
- `recount/`: the director's recount output; `recount/sub2/`: the independent recount (or its slot).
- `dev_runs/`: the three dev runs before the registration, with the scripts of that time.
- `selftest/`, `prediction/`: the fake-host self test and the simulation.
- `fig/`: the two figures (English) and their draw.io sources; `evidence/board_known_answer_c16c4d8b_20261225/tools/fig/gen_fig.py` makes them.
- `tools/`: judge, common module, recount, host loop, runner, G474 firmware and its binary, fake host, simulation, chip images, this tool.
- `bitstream.sha256`, `built_from.txt`: the bit and its source. `original_files.sha256`: the hash of every original copied.
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.
- Paths of the work machine are written as `<work>` and `<home>`, the board's home as `<board home>`, account@address as `<account>@<address>`, other folders of the work disk as `<other work>`, private addresses as `<private address>`, the ST-LINK serial as `<ST-LINK serial>`, the JTAG cable serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`, which is kept byte for byte so that its time stamp verifies; `redactions.tsv` gives the hash of each file before the change. So `evidence/board_known_answer_c16c4d8b_20261225/tools/run_ka.sh` no longer has its registered sha256; `original_files.sha256` keeps the original's.
