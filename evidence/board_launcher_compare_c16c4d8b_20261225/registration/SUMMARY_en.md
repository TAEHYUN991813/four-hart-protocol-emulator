<!-- English summary of the registration in this folder, written 2026-12-25 05:44 while the run was under way and its verdict not known; the stamped Korean original is the record -->
# Summary: PREREG_launcher_compare.md

**What was registered** (2026-12-25 05:28:25, time stamp 05:28:34, before the firmware without the launcher had run on a board): the known-answer test of `../../board_known_answer_c16c4d8b_20261225` with two chip firmwares in turn. L is the firmware of that test, byte for byte, which places the reply edge with the predictive launcher on one hart. E does the same search on two harts without any launcher instruction: it measures the bit length in the first read and counts clocks from the host's earlier clock edge. Host firmware, FPGA bit, wiring, range of hidden settings, envelopes and rules of a trial are unchanged.

**The question:** is the launcher needed to find both ends of the window?

**The prediction, from simulation: no.** The verdict was predicted to be `SAME`, with every true envelope inside the limits for both firmwares, a mean error of the read moment of 5.4 to 6.1 ns with the launcher and 5.2 to 6.3 ns without, and constants near -0.6 and -5.9 clocks with, -0.6 and -5.5 without. The document says that this result would speak against a claim that the launcher is needed, and that it will be reported either way.

**Order:** L E E L L E E L, 1,250 hidden trials each. Every block loads its firmware anew and fixes its two constants from 64 open settings before the first hidden trial.

**How it is judged:** a trial is wrong when a true envelope has an end more than 2.5 clocks (50 ns) from its line, when a false envelope fits, or when the chip's record of right and wrong reads is not the host's. A firmware finds the window when at most 0.1 % of its trials are wrong. Two firmwares are equally exact when their mean errors of the read moment differ by at most 1.0 ns.

| Verdict | Meaning |
|---|---|
| `SAME` | both find the window, equally exact |
| `LAUNCHER_BETTER`, `EDGE_BETTER` | only one finds it, or its mean error is more than 1.0 ns smaller |
| `NEITHER` | neither finds it |
| `TOO_FEW`, `INVALID` | not enough trials; the record breaks a rule (host clock, open settings, constants, hashes, order, range, more than 0.1 % unreadable) |

**What was seen before:** simulation of both firmwares on the submitted RTL; a rehearsal of the eight blocks with a made-up host; thirteen made-up records for the judge. In the first try three of twelve did not come out as expected (one wrong expectation, two faults of the made-up host that came too late in a short run). Then the judge was changed to count a chip's record that differs from the host's as a wrong trial of that firmware instead of an invalid run, and one case was added.

**What it cannot say:** anything about bits shorter than 44 or longer than 89 clocks, about a made chip (it is an FPGA emulation), another board, host, wiring or temperature, or about a PIO or another device.
