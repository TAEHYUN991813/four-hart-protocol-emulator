# Flexibility: new protocols on a circuit that was already fixed

The brief asks for a chip that supports "new protocols after fabrication". \
We asked that question in a way a reader can check: freeze the circuit first, let a public lottery choose the protocols, write them in firmware only, and record the time taken.

| How the question was asked | Who chose the protocols | What came out |
|---|---|---|
| Programs added while the circuit stayed the same | the author | 110 programs in one span of the history, with no change to the circuit in that span ([history](#what-the-history-shows-so-far)) |
| Two draws by lot, each made after the circuit was fixed | a public random value, from the author's list of 28 | 14 drawn.<br>All 14 run with firmware alone ([first draw](#first-draw-round-3-in-the-records), [second draw](#second-draw-round-4-in-the-records)); five of them also ran over wires against a microcontroller ([how](#the-drawn-protocols-over-wires)) |
| A list that is not ours, taken whole | the authors of sigrok: its 60 decoders that read wires directly | 48 read what the chip sends ([all 60](../heldout/sigrok_list/README.md), [see the 48 in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html)) |
| Twelve protocols that did not exist when the circuit was frozen: the fifth round | a public random value puts their features together, and an author who has not seen the chip writes them down | all 12 pass every test that was fixed before the firmware was written ([all twelve](../heldout/invented/README.md)) |
| Five faster protocols that did not exist: the sixth round | the same, with bits or clocks of 120 to 340 ns | all five pass every test that was fixed before the firmware was written, in simulation ([all five](../heldout/invented_fast/README.md)) |

## The 14 protocols that a lottery chose

All 14 run with firmware alone, and their tests pass on the submitted RTL.

| Draw | Protocol | The chip is | Program, 16-bit words | Time taken |
|---|---|---|---:|---|
| first | POCSAG paging | encoder and decoder | 695 | 2 h 13 min |
| first | TCP echo over Ethernet | server | 507 | 1 h 14 min |
| first | SeaTalk 1, for boats | talker and listener | 137 | 2 h 31 min |
| first | PlayStation controller | controller and console | 198 | 18 min |
| first | Spy-Bi-Wire, to debug an MSP430 | debug host | 169 | 12 min |
| first | TM1638 LED and key driver | host | 122 | about 20 min |
| first | HX711 load-cell converter | host | 81 | 39 min |
| first | RC-MM infrared | sender and receiver | 172 | 1 h 23 min |
| second | HDQ battery gauge | host and device | 106 | 1 h 48 min |
| second | Commodore serial bus (IEC) | talker and listener | 205 | 3 h 22 min |
| second | X10 home control, through a TW523 | transmitter and receiver | 155 | 2 h 28 min |
| second | M-Bus, for meters | slave | 138 | 7 h 55 min |
| second | Amiga keyboard | keyboard and computer | 98 | 3 h 05 min |
| second | DS1302 clock chip | the device | 324 | 2 h 25 min |

The time is that of AI agent sessions, from the start of a protocol to its written result, not of a person. \
The records of the repository call the first draw round 3 and the second one round 4: two rounds with tasks that a person chose came before them and are not counted.

How a round goes:

1. The list of candidates, the number to draw and one future value of a public random source are fixed, and their hash gets a time stamp from an outside service.
2. The circuit is frozen, and its hash gets a time stamp too.
3. When the value appears, it picks the protocols. \
   Nobody could know it before.
4. One AI session writes the tests of a protocol from its public source, another one writes the firmware, a third one reviews. \
   In the second draw the tests were frozen before the firmware session started.
5. Every failure is written down. \
   The first count by those tests is the one that is reported first; a later correction stands next to it.

## A list that the author did not write

The draws used our own list. sigrok, an open program for logic analyzers, gives another one: it has 60 decoders that read wires directly. \
All 60 were taken, so nothing was chosen. \
With firmware alone the chip sends signals that 48 of them read as the test expects. \
For 20 of these the firmware was written for this check, after the circuit was frozen. \
For 45 of the 48 the check also saw the errors put into the firmware and into the recorded signal; for the other three (`ir_nec`, `ir_rc5`, `sdcard_sd`) the decoder does not notice one flipped bit ([controls](../heldout/sigrok_list/CONTROLS18_RESULT.md)). \
Six run slower than the protocol does and one with its time shortened; the table says which. \
The others need more than eight pins, are measuring tools, or did not work, each with its reason: [heldout/sigrok_list](../heldout/sigrok_list/README.md).

## A limit found on a real bus

When the CAN program met the CAN controller of an STM32G474 on a full bus, it always gave way: it never took part in an arbitration that the other side had started. \
In our simulations both sides had started together. \
The circuit was frozen by then. \
A changed copy, 32 words longer, takes part. \
On the same bus it lost 913, 2,410 and 1,062 arbitrations at 125, 250 and 500 kbit/s and won others, each time by the rule of the lower identifier ([how](can.md#a-node-that-starts-first-2026-12-26), [evidence](../evidence/board_g474_units_c16c4d8b_20261226/summary.md)).

## Two receivers against real hardware

SWO and I2S use only instructions that the circuit already had; neither needed a change to the RTL ([swo.md](swo.md), [i2s.md](i2s.md)). \
On 2026-12-26 their receivers ran on the FPGA board against two units of an STM32G474 that send by themselves: the trace unit put SWO on a pin, and the audio unit made the clocks and the data of I2S. \
Only the pin numbers of the programs were changed. \
In 14 settings nothing was wrong, and in 7 control runs the error showed each time ([evidence](../evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md)). \
The chip only received; its SWO and I2S transmitters were not tested.

## The drawn protocols over wires

On 2026-12-26 five of the 14 ran on the FPGA board against an STM32G474 microcontroller, over wires on a breadboard. \
On its side the protocol was checked by something that we did not write: one of its hardware units, or public code run unchanged. \
The chip ran the firmware of the draws, two programs with their pin numbers changed; the circuit is the submitted one.

| Protocol | The chip as | What checked it, not ours | Result |
|---|---|---|---|
| M-Bus | meter, `mbus.pe` | libmbus, public code, unchanged, makes every request and parses every answer; USART1 checks parity, framing and noise | 6 of 6 rows passed: 600 of 600 requests made by libmbus answered as the rules want, in 60 rounds; 240 answers with the meter's data, each parsed by libmbus |
| SeaTalk 1 | talker and listener, `seatalk1.pe` | USART1 in its single-wire mode with 9-bit characters | 6 of 6 rows passed: chip to G474: 400 of 400 datagrams right; G474 to chip: 200 of 200 reported right by the chip |
| DS1302 | the clock chip, `ds1302.pe`, other pins | arduino-ds1302, public code, unchanged, compiled for the microcontroller | 3 of 3 rows passed: 6,000 rounds of driver calls: the time right 6,000 times, the RAM right 6,000 times; the clock checked in 2 rows |
| HDQ | battery gauge, `hdq_device.pe` | hdq.py of hdq_python, public code, unchanged, on the PC; USART1 in single-wire mode is its serial port | 4 of 4 rows passed: 1,280 of 1,280 register pairs printed by hdq.py as the seed has them; 22 of 22 runs of hdq.py ended without an error |
| PlayStation pad | the pad, `psx_pad.pe`, other pins | SPI1 as the console; the acknowledge line is not connected | 3 of 3 rows passed: 36,000 of 36,000 pad accesses answered right, 0 wrong; 4,000 of 4,000 memory-card accesses left unanswered, as a pad must |

In 12 more runs something was wrong on purpose; it showed each time. \
No meter, boat instrument, clock chip, battery, console or keyboard of a maker took part: the other side was one microcontroller, at 3.3 V. \
The chip as PS/2 host did not run, the acknowledge line of the pad was not connected, and no SeaTalk collision was made on the wire. \
The chip is the submitted design in an FPGA, not silicon. \
PS/2, which was not drawn, ran in the same session: [board runs](board/README.md#protocols-from-the-lottery-and-ps2). \
Evidence: [`evidence/board_g474_lottery_c16c4d8b_20261226`](../evidence/board_g474_lottery_c16c4d8b_20261226/summary.md).

## Twelve protocols that did not exist

The rounds before it used protocols that exist: six tasks that a person chose, then two draws from a list that the author wrote. \
This one uses twelve that did not exist when the circuit was frozen. \
A public random value of 2026-12-25 22:00 UTC put their features together, an author who had not seen the chip wrote each of them down, and others wrote the tests and then the firmware. \
All of them are AI agents, each in a session of its own. \
The rules, the lottery and the instructions of each author were fixed before that value existed. \
All 12 pass every test that was fixed before the firmware was written. \
At the first run of all tests, eleven of the 12 passed them all. \
They go from a single open-drain wire to four data wires with a request and an acknowledge, and each has two special features, such as frames that are sent again when they are lost. \
Passing the tests is not the same as being right in every case: the authors found three rules that their programs break where no test looks. \
The table of all twelve, these three rules, and the specifications, tests, firmware and times are in [heldout/invented](../heldout/invented/README.md). \
On an FPGA copy of the circuit, with recorded inputs, 121 of the 130 tests gave the outputs of their simulation; 9 tests of `inv_cb`, `inv_dp`, `inv_w1` and `inv_w2` were not replayed, because their recordings are too long for the replayer ([board replay](../evidence/board_invented_8ead8296_20261227/README.md), [with `inv_w2`](../evidence/board_fast_second_8ead8296_20261227/README.md)).

**Your own protocol.** A short form of this path is open to everybody: [make up a protocol and see whether the chip runs it](your_protocol/README.md).

**On real wires.** Eight of the twelve also met a microcontroller, whose program another agent wrote without seeing the chip's: 4,000 of 4,000 exchanges were right ([board runs](board/README.md#protocols-that-did-not-exist-on-real-wires)).

**A faster round.** The bits of these twelve last 800 ns or longer, so pin instructions can make most of them. \
Five more protocols, with bits of 130 and 150 ns or a clock of 120 to 340 ns, need the [Protocol Block](pblock.md). \
Their table, the lottery, the limits and the rules carry a time stamp from before the draw, whose random value came out at 2026-12-26 20:00 UTC ([the round](../heldout/invented_fast/README.md)). \
Each of the five has one of the five kinds of wiring of the table; the random value chose its speed, the code of its bits, its check and two special features. \
All five pass every test that was fixed before the firmware was written. \
The firmware passed all tests after 10 to 46 minutes and has 149 to 376 words. \
They ran in simulation, on the circuit that was entered (`src` `8c316b21`), with new firmware only.

**Second tests.** The authors of these programs saw their tests, so a program could fit the tests and not the text. \
Nine of the 17 did not meet a second partner over wires: four of the twelve, whose wiring does not fit the bench, and the five fast ones. \
For them a new agent wrote second tests from the frozen text and the bench alone, without the first tests, the program or the circuit; they were frozen and time-stamped, then run once on each program as handed in: 8 of the nine programs pass all of their second tests, and 89 of 90 tests pass. \
They noticed 23 of the 27 planted mistakes of the first round; the corrected tests of `inv_q1` noticed 2 of 3. \
The one test that failed asks for something that the text does not say; a new agent decided this from the text, the bench and the record of the wires alone. \
The author of the tests of `inv_q1` then corrected them; frozen again, all 12 pass on the same program. \
The rules were stamped before the tests existed ([record](../evidence/second_tests_8c316b21_20261227/README.md)).

## First draw (round 3 in the records)

Drawn on 2026-12-13, 8 of 28 candidates, on the v1 RTL. \
By the tests as first committed, after the draw and before the firmware of each protocol was started, 5 of the 8 passed and 3 passed in part. \
All three had an error in the test model. \
This counts the final firmware against the tests as first committed. \
The table above also names two first failures in the firmware, pocsag and seatalk1; that column counts first runs, and their sessions corrected the firmware. \
After the corrections, each from the cited source and without a change of the firmware, all 8 pass.

<details>
<summary>How it was drawn, and on which RTL</summary>

**Status: the third and the fourth blind rounds are drawn and done** (the results of the fourth are in the next section). \
The first two, on 2026-11-30, tried the method on six tasks that a person had chosen; they are not counted, and their records are not in this repository. \
The RTL was frozen under the tag `rtl-freeze-v1` (`heldout/freeze_record_v1.json`; the tag was made on 2026-12-10). \
`heldout/commitment_v4.json` (SHA-256 `8141a502e53686317e45ffad90332f9012df31d077c86774bdd34e9584dc27ef`, with an OpenTimestamps proof in `heldout/commitment_v4.json.ots`, submitted to four calendars on 2026-12-10T04:22Z) fixes k = 8 of the 28 candidates of `heldout/candidates.tsv`, drawn from drand (default chain) round 6723326, published at 2026-12-13T03:00Z; it was made before any value of that round existed, so it let no one choose the outcome. \
The draw picked `pocsag tcp_echo seatalk1 psx_pad sbw tm1638 hx711 rcmm` (`heldout/record.json`). \
All eight were written in firmware only: from the tag to the last commit of the round (2026-12-14) `src/`, `macro/` and `info.yaml` did not change, and `tools/heldout.py verify heldout/record.json` passes (that file is the draw as it was stamped on its day, so its result entries say `not started`; the results are below). \
The round was made on that frozen RTL, v1. \
The RTL in `src/` is now v4: v2 (2026-12-20) added `pelsel.oe` and the pin contention flags, v3 and v4 host reads with a dummy byte and `pelper` ([revisions.md](revisions.md#the-steps)), so `tools/freeze_check.py check --tag rtl-freeze-v1` fails on this tree. \
The 15 test modules of the picks were run again on v2, with the same results as on v1 (logs outside the repository), and all 15 pass on v4 ([evidence](../evidence/regression_r3_8c316b21_20261224/summary.tsv)). \
By the tests as first committed (15:18 to 16:19 UTC of 2026-12-13, after the draw at 03:00 and each before its firmware was started), 5 of 8 were pass and 3 partial; after three test model corrections, each from the cited source or the test's own contract and each committed without firmware changes, 8 of 8 are pass ([results](#first-draw-round-3-in-the-records)). \
The commitments it replaced stay in the repository, unchanged, and are listed with their rounds and proofs in [heldout/README.md](../heldout/README.md#commitments).

</details>

<details>
<summary>The full table, the corrections, the predictions and the outside judges</summary>

Each pick had a test model written from its cited source by one session and its firmware written by another; a third session reran every pick (cross review). \
The records are in `heldout/`: `prereg_<id>.md` (committed before the first simulation), `result_<id>.md`, `failures_<id>.md`, and the cross reviews in `review_blind3/`. \
Times are UTC of 2026-12-13, all inside the 8-hour box; they are the times of AI agent sessions, not of a person.

| Pick | Started | First passing test | Time taken | Firmware words | Tests | Controls failing as named | External judge | Outcome by the tests of the round | Outcome |
|---|---|---|---|---|---|---|---|---|---|
| pocsag | 15:19 | 15:32 | 2 h 13 min | 695 | tx 5/5, rx 6/6, bound 3/3 | 3 of 3 | none (no decoder) | pass | pass |
| tcp_echo | 15:29 | 15:57 | 1 h 14 min | 507 | 6/6, bounds 3/3, judgecap 1/1 | 4 of 4 | tshark 3.6.2: agrees on 9 clean captures, fails a flipped byte and the `txsum` control | partial (5/6) | pass |
| seatalk1 | 15:23 | 15:32 | 2 h 31 min | 137 | tx 4/4, rx 3/3 | 5 of 5 | sigrok `uart`: MATCH; a flipped bit DIFFERS | pass | pass |
| psx_pad | 15:37 | about 15:42 | 18 min | 198 | 8/8 | 4 of 4 | sigrok `spi`: 16 of 16 accesses agree; flips DIFFER | pass | pass |
| sbw | 15:32 | 15:39 | 12 min | 169 | 5/5 | 3 of 3 | none (no decoder) | pass | pass |
| tm1638 | 15:54 | 15:59 | about 20 min | 122 | 6/6, bound 2/2 | 3 of 3 | sigrok `spi`: MATCH | pass | pass |
| hx711 | 15:50 | 15:53 | 39 min | 81 | 5/5, bound 4/4 | 3 of 3, one withdrawn | none (no decoder) | partial (4/5) | pass |
| rcmm | 16:20 | 17:02 | 1 h 23 min | 172 | 5/5 | 3 of 3 | none: the `ir_irmp` decoder implements another RC-MM timing | partial (2/5) | pass |

**Prediction.** `heldout/PREDICTION.md`, fixed before the round by the director, who wrote no pick, gave 4 to 7 passes of 8 and `partial` for pocsag, tcp_echo and psx_pad. \
By the tests of the round the result, 5, is inside that range; after the corrections, 8, is above it. \
Every pick took less than the lower end of its predicted time.

**The three test model corrections.** In each the firmware session wrote the failure into `failures_<id>.md` first, the session that wrote the test model, not the firmware session, decided it from the source, and the cross review, by a session that wrote neither, reran the pick; the results of before stay in `result_<id>.md` beside those of after.
- rcmm: the test's request and report helpers counted bytes as `nbits // 8` against the test's own contract of 12 bits in 2 bytes (an `OverflowError`); fixed to `(nbits + 7) // 8`.
- hx711: from the data sheet's Serial Interface section and Fig. 3, the model waits for the read record of `power_down` and gives no data after a reset at power-up until the first conversion. \
  One of the four planted-bug controls, `hx711_bug_no_phase_guard`, then passed its test: no committed test starts a read just before a conversion ends, and the control also changed the clock half period. \
  It is withdrawn, the three others fail as named, and the phase guard is listed as not judged by this pick's tests (`review_blind3/DECISION_hx711_control_20261214.md`).
- tcp_echo: the retransmission test converted simulation picoseconds to milliseconds with the wrong factor (now `p / 1e9`, `test/test_tcp_echo.py` lines 307 and 319); the RFC 6298 range it checks is unchanged.

**External judges.** `judge_rules_blind3.md` fixes the judges before the round (sigrok-cli 0.7.2 with libsigrokdecode `71f45144`, tshark). \
For rcmm, `ir_irmp` read the chip's carrier-free envelope as another protocol, and a positive control built from IRMP's own constants read correctly: this IRMP's RC-MM uses a 500 us header pulse, where the SB-Projects source of the pick gives 416.7 us. \
By the rules the judge is `none`. \
As a secondary check, not the registered judge, the Linux kernel's RC-MM decoder read the chip's three messages as the test expects, and the envelope's timing is within 0.5 us of the source (`review_blind3/kernel_rcmm_judge/`).

**After the round.**
- The cross review of seatalk1 found the test's idle wait one bit stricter than the source (the other device's 9.5-bit gap counted after its stop bit). \
  The test was corrected after the round in its own commit; with the same firmware the modules pass again (tx 4/4, rx 3/3). \
  The control `idle10`, which waits the 10 bits the source allows, no longer fails and is not a control any more; `idle9`, added after the round, fails. \
  The table keeps the round's tests (`result_seatalk1.md`).
- Two firmware sessions, pocsag and seatalk1, found without reading `src/` that a `waitp.to` that gives up does not reload the timer. \
  The `waitp` row of [docs/architecture.md](architecture.md) now says so; the RTL behind it is `src/pe_core.v` lines 406, 440, 443 and 608 to 610.

</details>

## Second draw (round 4 in the records)

Drawn on 2026-12-23, 6 of the 20 candidates that were left, on the v2 RTL. \
All 6 pass all 73 tests that were frozen before the firmware was written. \
Of 46 copies of the firmware with a planted error, the frozen test named for them caught 30; the other 16 were caught only by further tests that the sessions wrote themselves. \
On the FPGA 21 of the 73 tests were replayed, twice each, and no sample differed from the simulation.

<details>
<summary>The full table, what happened during the round, the predictions</summary>

**Status: all six picks pass by their final runs (73 of 73 frozen tests, run on the v2 RTL). Of the 46 planted-bug copies (44 different changes: two mbus copies are byte for byte the same as two others), 30 were caught by the frozen test named for them and 16 copies (14 different changes) only by the sessions' own boundary tests ([heldout/planted_bugs_r4.md](../heldout/planted_bugs_r4.md)); the external judges of ds1302 and cbm_iec are in [heldout/external_judges_r4.md](../heldout/external_judges_r4.md). The board replay of rule 5 ran on 2026-12-24 on the ZCU104 (FPGA emulation, not the chip): 21 of the 73 frozen tests, two runs each, no captured sample different from the RTL simulation; ds1302 and cbm_iec PASS by their decoders, the other four have no decoder in the registration and carry NOJUDGE, which is not a pass. The other 52 frozen tests were not run on the board.** The rules are `heldout/judge_rules_blind4.md` (the third round's rules with its changes) and `heldout/final_run_rule_r4.md`, both fixed before any firmware session reported. \
The chip is the v2 RTL (`src` tree `a3aca5e2`, `heldout/freeze_record_r4.json`). \
`heldout/commitment_r4.json` fixes k = 6 of the 20 candidates of `heldout/candidates_r4.tsv`; `heldout/record_r4.json` is the draw: drand round 6751766 at 2026-12-23T00:00:00Z, picks in order hdq, cbm_iec, x10_tw523, mbus, amiga_kbd, ds1302.

How a pick is recorded: the tests of each pick were written from its source by one session, reviewed by another and frozen by commit before the firmware session started. \
The outcome is taken from a final run of `final_judge.sh` on the firmware session's last commit, in a fresh export of the committed tree with no test variables set (`heldout/final_run_rule_r4.md`). \
Its addition `heldout/final_run_rule_r4_add1.md`, written while no final run existed, makes it stricter: the first complete final run counts and no later run replaces it; a run is repeated only if it gave no test result; single-test runs count only as the exact set of tests of the frozen test file, each once, of one firmware commit and one test commit; SKIP is not a pass; every run is listed, also those that did not count. \
The first count by the frozen tests is the headline; an outcome after a later test correction is given next to it, never in its place. \
Each pick has `heldout/result_r4_<id>.md` with the same rows whatever its outcome, and, if anything failed, `heldout/failures_r4_<id>.md`. \
`tools/heldout_r4_fill.py` writes the table below, the pages and the results of `record_r4.json` from the final runs and the coordinator's decisions; it refuses `pass` for a pick whose final run has a failing test.

<!-- R4_TABLE_BEGIN (tools/heldout_r4_fill.py) -->
| Pick | Started | First full pass | Time taken | Firmware words | Final run | Controls failing as named | External judge | Board | Outcome by the frozen tests | Outcome |
|---|---|---|---|---|---|---|---|---|---|---|
| hdq | 00:56 | 02:03 | 1 h 48 min | 106 (hdq_host.pe 62, hdq_device.pe 44), one hart, no Protocol Block (the preregistration expected under 150) | TESTS=9 PASS=9 FAIL=0 SKIP=0 of the 9 frozen tests, 9 single-test runs | 8 planted bugs named before the first simulation: 7 caught by the frozen test named for them, 1 missed (D3: a break does not clear the bits of the command; test_hdq_device_break passes on it).<br>The session's own test test_hdq_ext_device_break_bits, committed before the result of D3 was seen but not registered for it, fails on the same copy | none | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 4 of the 9 frozen tests (host_read_corners, host_write, device_host_corners, device_break), two runs: registered word NOJUDGE (the registration has no independent decoder for this task); no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 | pass | pass |
| cbm_iec | 00:58 | 03:07 | 3 h 22 min | 205, one hart, no Protocol Block (the preregistration expected 150 to 200) | TESTS=14 PASS=14 FAIL=0 SKIP=0 of the 14 frozen tests, 14 single-test runs | 6 planted bugs: 5 caught by the tests as they were registered, 1 (gap: no wait for a stable CLK after ATN) missed by the session's boundary test and caught only after that test was changed.<br>The first firmware failed the frozen test talk_range; it was corrected once | DSView iec decoder (3b027abe, run through a subclass that changes only the type of one field), run by the director on commit 50412aad: the 14 rows of the session test in order; a changed expected row differs, and 75 of 78 copies with one DATA low pulse removed read differently.<br>The other 3 are the data accepted pulse of the last byte before ATN is released, which the decoder does not look at | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 3 of the 14 frozen tests (session, talk_range, listen_range), two runs: the DSView iec decoder gives PASS on every row; no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 | pass | pass |
| x10_tw523 | 00:48 | 02:30 | 2 h 28 min | 155, one hart, no Protocol Block (the preregistration expected 90 to 130) | TESTS=12 PASS=12 FAIL=0 SKIP=0 of the 12 frozen tests, 12 single-test runs | 5 planted bugs: 4 caught by the frozen test named for them, 1 by the session's own boundary test, which the session had made stricter before that control had a result | none | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 3 of the 12 frozen tests (tx_pair_dim, realtime_tx, rx_latest), two runs: registered word NOJUDGE (the registration has no independent decoder for this task); no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 | pass | pass |
| mbus | 00:52 | 04:40 | 7 h 55 min | 138, one hart, no Protocol Block (the preregistration expected about 120) | TESTS=12 PASS=12 FAIL=0 SKIP=0 of the 12 frozen tests, 12 single-test runs | 7 planted bugs named in the preregistration: 5 caught by the frozen test named for them, 2 missed (stopbit: stop bit not checked; nofollow: a long frame not followed by its L field), because the firmware also watches the line before it answers and drops the answer.<br>Both are caught by the session's own boundary tests; those two controls, and a third bug (resync), were added after the preregistration, each with its test written down before its run | none: sigrok has no M-Bus decoder, only a UART decoder for the characters | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 3 of the 12 frozen tests (rsp_fixed, snd_nke, foreign_telegram), two runs: registered word NOJUDGE (the registration has no independent decoder for this task); no captured sample differs from the RTL simulation (edge times within 1 clock); a UART decoder, for reference only, reads the listed characters. evidence/board_blind4_278a2d1c_20261224 | pass | pass |
| amiga_kbd | 00:48 | 02:24 | 3 h 05 min | 98 (amiga_kbd_keyboard.pe 80, amiga_kbd_computer.pe 18), one hart each, no Protocol Block (the preregistration expected about 65 and about 20) | TESTS=14 PASS=14 FAIL=0 SKIP=0 of the 14 frozen tests, 14 single-test runs | 13 planted bugs, all caught: 7 named in the preregistration by the frozen tests, 6 written after the firmware by the session's own boundary tests.<br>The first firmware failed two frozen tests (late_handshake, resync) with one cause; it was corrected once | none | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 4 of the 14 frozen tests (keyboard_handshake, keyboard_resync, computer_timing, computer_resync), two runs: registered word NOJUDGE (the registration has no independent decoder for this task); no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 | pass | pass |
| ds1302 | 01:07 | 01:44 | 2 h 25 min | 324, two harts of core 0, no Protocol Block (the preregistration expected 250 to 330) | TESTS=12 PASS=12 FAIL=0 SKIP=0 of the 12 frozen tests, 12 single-test runs | 4 planted bugs: 3 caught by the frozen test named for them; the 4th (a time read while it changes) passes all 12 frozen tests, run by the director after the result, and is caught only by the session's own boundary test: a gap in the frozen tests | sigrok spi decoder with the command frozen in ds1302_model.py, run by the director on commit 0641ffca: the 48 expected bytes in order; a changed expected byte and cpha=1 both differ | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 4 of the 12 frozen tests (judge, ce, ram_burst, second), two runs: the sigrok spi decoder gives PASS on every row; no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 | pass | pass |
<!-- R4_TABLE_END -->

**First failures, over both draws: seven of the 14.** hx711, rcmm and tcp_echo failed at first by errors in our test models; pocsag, seatalk1, cbm_iec and amiga_kbd by errors in the first firmware, which its session then corrected. \
The records are the `result_*` and `failures_*` files of [heldout/](../heldout/README.md).

What happened during the round, published as it was recorded before any result (the coordinator's notes):
- **Assignment documents read by two test sessions.** The test sessions of amiga_kbd and ds1302 read the assignment addendum of the round, which named a gap in the documents (the timer state after a `.to` timeout). \
  The instructions for test sessions did not say not to open assignment documents. \
  A check of the tool inputs and outputs found that the test sessions of hdq, cbm_iec, x10_tw523 and mbus did not see that sentence. \
  The other sessions were told not to open assignment documents, and the ds1302 session not to put that content into its tests. \
  The mbus test session's file search listed the name of the prediction file but did not print its content, as it reported itself.
- **A shared scratch folder.** The six test sessions were given the same scratch folder. \
  The ds1302 session deleted files there that it took for its own, among which there may have been files of the hdq session. \
  The hdq test files in its work tree were not affected. \
  The firmware sessions were told to keep temporary files in their own work folder only.
- **x10_tw523's source is a third-party copy** (a 1997 scan of the manufacturer's document); it was not compared with a manufacturer original.
- **cbm_iec: the source contradicts itself on note 4 of its timing table.** The mark stands on the rows of TS and TPR, the text of the note names TV and TPR. \
  The tests follow the text (TV at least 60 us and TS at least 20 us for a device that talks). \
  By the mark a chip would need TS of at least 60 us, so a chip with TS between 20 and 60 us passes these tests although that reading forbids it.
- **ds1302: what was fixed before the firmware.** The outcome is judged at the 2.0 V column of the timing table (0.5 MHz SCLK), not at 5 V. \
  The length of the clock's second is shortened by the assembly constant `SECOND_MS` (2 and 3 ms) for the two tests of the running clock; a real second is not checked on the RTL. \
  The replaceable host module through which a firmware could have changed how the tests load it and read the late flag was removed before the tests were frozen.
- **How the outcome is measured.** The final run, not the firmware session's own run, counts. \
  Its tree contains only committed files, and it runs with an empty environment except HOME, LANG and PATH (`heldout/final_run_rule_r4.md`).
- **The board replay was left out of the plan** (the coordinator's mistake, stated by the coordinator): the board replay of rule 5 was missing from the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST and ran on 2026-12-24 ([evidence](../evidence/board_blind4_278a2d1c_20261224)). \
  The per-pick reviews and the coordinator's other mistakes are in the section "From the review" of each `heldout/result_r4_<id>.md`.

**The sessions' own boundary tests.** Beside the 73 frozen tests, the test sessions wrote 64 tests of their own in seven modules (`test_amiga_kbd_edge`, `test_cbm_iec_edge`, `test_ds1302_edge`, `test_hdq_ext`, `test_hdq_model`, `test_mbus_edge`, `test_x10_tw523_edge`); 62 of them run under the default conditions and 2 are skipped:
- `test_ds1302_edge_count_1000`, the count of the real one-second clock, is skipped unless `DS1302_SCALED` is set, so `make -B COCOTB_TEST_MODULES=test_ds1302_edge` in `test/` runs 7 of the module's 8 tests. \
  It needs the firmware with a 10 us grid instead of 1 ms (one second = 10 ms of simulation): `DS1302_SCALED=1 DS1302_FW=../firmware/ds1302_tick10us.pe make -B COCOTB_TEST_MODULES=test_ds1302_edge`, or the same with `COCOTB_TESTCASE=test_ds1302_edge_count_1000` for that test alone. \
  Picked by name without the two variables it runs on the original firmware (one second = 1,000 ms) and fails, because cocotb 2.0 does not apply the skip of a test picked by name.
- `test_cbm_iec_edge_debug` is skipped unless `CBM_IEC_CASE` is set; its docstring says it is not a test (it reruns one frozen case with a trace).

**Prediction and result.** The prediction is `heldout/PREDICTION_r4.md`, fixed in the seal commit before the draw; the firmware sizes were each session's own forecast in `heldout/r4/<id>/prereg_r4_<id>.md`. \
Hits and misses are listed alike.
- Outcome: predicted pass for each of the six picks, range 4 to 6 passes of 6. \
  Result: 6 of 6 pass. \
  Hit.
- Time to the first full pass: predicted 10 minutes to 2.5 hours per pick. \
  Result: ds1302 36 min, hdq 1 h 06 min, amiga_kbd 1 h 36 min, x10_tw523 1 h 42 min, cbm_iec 2 h 09 min, inside the range; mbus 3 h 48 min, outside it (most of it simulation of 1.2 s of chip time at 9600, 2400 and 300 Baud). \
  Five of six inside, one miss.
- Firmware size against the session's own forecast: hdq 106 words (forecast under 150), ds1302 324 (250 to 330) and the amiga_kbd computer 18 (about 20) inside; x10_tw523 155 (90 to 130), cbm_iec 205 (about 150 to 200), mbus 138 (about 120) and the amiga_kbd keyboard 80 (about 65) outside. \
  Four picks missed their forecast.
- Expected causes if a pick did not pass (an error left in a test model, program memory, speed in a device role): no pick failed, so none of them was tested by a failure.

</details>

## What the history shows so far

In one span of the history before the draws, from `f08b33c` to `f34eee1`, we added 110 programs and changed no Verilog file. \
The hash of the Verilog files is the same at both ends of that span, and anyone can check it. \
In the other spans the RTL changed (table below). \
We chose these protocols ourselves, so this shows less than the draws: a reader cannot see whether the circuit suited them already.

<details>
<summary>The four spans of the history, with their commits</summary>

| Span | Firmware files | `src/*.v` | Limit |
|---|---|---|---|
| `a2aad45` to `e9ca488` | 13 to 31 (WS2812B, 1-Wire, the I2C-to-UART bridge, the generated NEC and DALI transmitters among them) | the `src/*.v` diff of `a2aad45` and `e9ca488` is empty (`src_v_sha256` `6ccf886b` for both) | chosen by the author |
| `f08b33c` (the 512-word RTL, 2026-11-10) to `f34eee1` | 31 to 141: 110 added, 8 changed | the `src/*.v` diff of `f08b33c` and `f34eee1` is empty (`src_v_sha256` `9cff5bae` for both); only the flow setup (`src/config.json`, `src/pdn_cfg.tcl`) changed, in `ff5c909` and `7c40aac` | chosen by the author, after the RTL, with no seal |
| `f34eee1` to the one-core RTL (`422ec10`, merged in `0ba7952`) | 141 to 143: `usb_fs.pe` and `glitch.pe` added, `eeprom93.pe` changed to `waitp2` | the RTL changed (per-hart pin registers, extended instructions, deep capture, USB line unit, pad rule, `waitp2`); the 141 earlier files assemble to the same words with its assembler | not evidence of flexibility: the RTL was changed for these features |
| the one-core RTL to the RTL in `src/` | 143 to 145: `spw.pe` and `dly_train.pe` added | the RTL changed again (RMII and SpaceWire line units, SRAM data memory, 1024-word programs, the second core, reset synchronizer, delay lines); every earlier file still assembles to the same words (`test/check_asm_compat.py`) | not evidence of flexibility, for the same reason |

</details>

The procedure below removes that choice.

## 1. Freezing the RTL

Everything under `src/` and `macro/` is frozen, and so are the keys of `info.yaml` that choose what is built. \
Firmware, tests, tools and documents may change. \
The submitted RTL is v4, the `src/` tree `8c316b21`, unchanged since commit `9cae4381` of 2026-12-22. \
So it was not adapted to the second draw (2026-12-23) or to the twelve protocols of the fifth round and the five of the sixth. \
The first draw (2026-12-13) ran on v1; what v2 to v4 added is in [revisions.md](revisions.md#the-steps).

<details>
<summary>Which commit and why, how it is tagged, the check and its controls</summary>

**Which commit.** The submitted RTL after its full set of checks: GDS and precheck, gate-level tests and the gate-level equivalence proof, and the board self test once with the submitted bit (bring-up and the SRAM self test). \
The author dropped the 8-hour run from these conditions on 2026-11-23, after that run had failed once (below), and decided not to repeat it. \
The reasons, from the records: the failed round was bring-up, whose spi check reads 32 capture entries and missed the CS rise when the host was late; that check alone, run 50,000 times on the board, failed 4 times with the 32-entry capture and 0 times with the 512-entry deep capture (`cd0aef6`), so the fault is in the check, not shown to be the chip's ([evidence](../evidence/board_selftest_soak_0eeefc8d_20261123)); and the same day the bit `0eeefc8d` of `333edc3a` ran targeted board runs, each judged by a real device or by a prediction time-stamped before it (USB, CAN, SWD, 10BASE-T transmit; the launcher sweep G6; the chip's own offset search K3 and K3b; four harts at once K2). \
The submitted RTL is v4, the `src/` tree `8c316b21` (STATUS revision `0x10`), unchanged since commit `9cae4381` of 2026-12-22. \
It has all of them: the official flow passes on it with GDS, precheck and the gate-level test (run 51475500121, [evidence](../evidence/official_ci_v4_51475500121)); its final netlist is proved sequentially equivalent to it ([evidence](../evidence/gl_equiv_4ea9936d_20261223)); its FPGA emulation (bit `27f8cb46`) passed the bring-up and the SRAM self test, three rounds in one registered run on 2026-12-25 ([evidence](../evidence/board_selftest_v4_27f8cb46_20261225)). \
The FPGA emulation of the v1 RTL (bit `45bdd3f5`) passed the SRAM self test 3 of 3 as registered, and its registered 8-hour soak failed after 31 minutes on one SWD read of an STM32F446 ([evidence](../evidence/board_soak_45bdd3f5_20261208)). \
The step before it, `333edc3a` (STATUS revision `0x07`: the two-core RTL with its fixes, the area reduction and the first form of the Protocol Block, then called the shift unit), has of the checks above GDS and precheck (the official flow, run 44564070634), the gate-level test and the gate-level equivalence proof; its bit `0eeefc8d` passed the board self test once (bring-up 15 PASS, 0 FAIL, 1 SKIP; the SRAM self test 10 of 10), and its 8-hour run failed in one bring-up round of 10,240: the spi check's 32-entry capture missed the CS rise while the host was late, a fault of the check fixed in `cd0aef6`, so no passing 8-hour run exists for this RTL; it is no longer a condition ([evidence](../evidence/board_selftest_soak_0eeefc8d_20261123)); its bits also ran SPI (among them 24 hours as SPI master, with 12 of 1,589,702 MISO transfers wrong, each the G474's reply shifted by whole bits (1 to 8), as from a slave without NSS that counted extra SCK edges; in a 30-minute rerun an extra SCK edge between transfers, on the line the chip releases, shifted one transfer by one bit on a slave without NSS and was ignored by a slave with NSS ([analysis](../evidence/board_spi24h_analysis_0eeefc8d_20261123)); that this was the cause of the 24-hour errors is not confirmed), USB, CAN, SWD and 10BASE-T transmit against real devices. \
Earlier candidates, kept here for the record with their frozen-file digests (below): the `src/` tree of the one-core RTL `422ec10` (git tree `6613939b`, the third one-core integration, [revisions](verification.md#revisions)), digest `736d02cb73aed1f5466e885422f8013e9a57587cf4117916bab86a099f8aa5da`, and before it the tree of `7c40aac` (git tree `96deec95`, digest `b4867a88255cf488bfb1a3ba55befc4656bb55bd26c0320516412a275f6ccd5a`). \
Neither is a candidate now.

**What is frozen.** Every file under `src/` (RTL and flow setup) and `macro/`, and the keys of `info.yaml` that choose what is built: `tiles`, `top_module`, `clock_hz`, `source_files`. \
Firmware, tests, tools and documents may change after the freeze.

**How.**

```sh
python3 tools/freeze_check.py manifest --rev <commit>     # prints the digest and the src tree id; FAILs
                                                          # (exit 1) unless every planted bug still applies
git tag -a rtl-freeze-v1 <commit> -m "RTL freeze v1
frozen-digest: <digest>
heldout-commitment-sha256: 702b621b6c584f017cffdb13683cfd8e96d3bc53ebcfb0a074ad460add82d40b
gds: <md5>  netlist: <md5>  evidence: <folders>"
git push origin rtl-freeze-v1                             # to the public repository
```

The digest is the SHA-256 of a `sha256sum` listing, so it can be checked without the script:

```sh
D=$(mktemp -d); git archive rtl-freeze-v1 src macro | tar -x -C "$D"; cd "$D"
LC_ALL=C find src macro -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum
```

**After the freeze.** `tools/freeze_check.py check --tag rtl-freeze-v1` fails if any frozen file or build key differs from the tag, or if the digest differs from the `frozen-digest:` line of the tag message. \
A CI job like the one below would run it on every push:

```yaml
name: freeze
on: [push, pull_request]
jobs:
  freeze:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v6
        with:
          fetch-depth: 0
          fetch-tags: true
      - run: python3 tools/freeze_check.py check --tag rtl-freeze-v1
```

The job is not in `.github/workflows/`; on this tree it would fail, because the RTL in `src/` is v4 (above). \
If an RTL fix is needed after the freeze, it gets a new tag (after `rtl-freeze-v2`) and the record says which tag each result ran on; a held-out protocol that needed the fix counts as "needed an RTL change".

**Controls of the check** (2026-11-12, in a scratch clone with a test tag; on that day the real repository had no tag yet): the tagged commit and a commit that changes only `README.md` pass; a comment line added to `src/pe_fifo.v`, `clock_hz` changed and a file added to `source_files` each fail; a changed `description` in `info.yaml` passes. \
The script's digest at `7c40aac` equals the shell command's.

</details>

## 2. The candidate list and the commitment

[`heldout/candidates.tsv`](../heldout/candidates.tsv) lists 28 candidates: the two firmware candidates the author's protocol survey left open (M-Bus, SPI PSRAM in QPI mode) and 26 protocols outside that survey. \
At the commit that adds it, its SHA-256 is `2ea0b1de277a5dfd260176f18f5bea8b600fbd507a6c28051919b9cfa5e2d782`. \
None of the 28 had a firmware, a test or a protocol page here then (searched by name in `firmware/`, `docs/`, `test/` and `tools/` before the list was written).

<details>
<summary>What was let in, what was left out, and how the list was fixed</summary>

**Inclusion.** A candidate needs new behaviour at the pins: framing, line coding, a timing rule, arbitration or a turnaround that no firmware here has. \
It must have a public source (a data sheet, an application note, an RFC or a free specification) from which a test model can be written independently of the firmware; rows that rely on secondary descriptions say so.

**Exclusion, with examples.**

| Rule | Excluded, for example |
|---|---|
| E1 held: a firmware in `firmware/` does it | UART, SPI, I2C, CAN, LIN, the 89 protocol pages that `docs/` had when this table was written (2026-11-12) |
| E2 close variant: settings, a register map or messages on a held link, with no new pin behaviour | 1-Wire overdrive, MDIO Clause 45 frames, GameCube controllers (N64 joybus is held), SFP and sensor register maps on I2C, CANopen and J1939 on CAN |
| E3 too fast: the shortest unit is under 16 ticks (640 ns), the firmware threshold of the survey | USB full speed, FlexRay, RMII, SpaceWire, CAN FD data phase, STM8 SWIM, encoders at 2.5 Mbit/s |
| E4 pins: more than the 8 protocol pins | GPIB, a Centronics printer port, HUB75 LED panels, parallel NOR flash |
| E5 analog: needs voltage levels, currents or modulation the chip cannot make (the logic-level baseband of such a link is allowed) | HART FSK, AS-Interface, DSI3, an RFID front end |
| E6 frame size: needs an Ethernet frame over the 128-byte frame buffer | DHCP (the fixed part of its message alone is 236 bytes), TFTP with 512-byte blocks |
| E7 no public source to test against | debugWIRE, proprietary links without a published description |

The list deliberately keeps hard rows (a TCP echo, SPI PSRAM in QPI mode, the PlayStation pad's acknowledge line) and rows whose fit is not known; a drawn row that cannot be done on the frozen RTL is a result, recorded as a failure with its cause.

**The RTL changed after the list was written.** The list was committed in `8d84000` (2026-11-12 11:24). \
Between that commit and the freeze for the first draw, `rtl-freeze-v1` (2026-12-10), 176 commits touched `src/*.v` (165 without the merges), and `git diff --shortstat 8d84000 rtl-freeze-v1 -- 'src/*.v'` gives 25 files, 7,316 lines added and 1,187 removed: the second core, the delay lines, the fine USB edges, the debug unit, the instruction additions, the tick generators, the SRAM self test and the Protocol Block. \
The list was in the repository while that work was done, so whoever designed those changes could see it. \
None of the changes was made for a candidate of the list, but that cannot be shown from the history, and a draw from this list therefore tests less than a draw from a list the RTL never saw. \
A second list, sealed after the freeze and from a source the author does not choose, would answer this. \
The fourth round did not have one: it drew from the 20 rows of this list that the third had left. \
Two later steps answer a part of it: sigrok's decoders, taken whole, and the fifth round, whose protocols did not exist (both at the top of this page).

**The commitment, before the freeze.** It fixes the list's hash, the number of picks `k`, the draw rule (the hash of `tools/heldout.py`), the beacon and the draw time:

```sh
python3 tools/heldout.py commit heldout/candidates.tsv --k 8 \
    --draw-utc <freeze + at least 24 h, UTC> --chain-hash <H> --genesis <G> --period <P> \
    -o heldout/commitment_v4.json
git add heldout/commitment_v4.json && git commit && git push      # public, before the freeze tag
```

`k` = 8, set by the author. \
The commitment's SHA-256 goes into the freeze tag message. \
Git dates are set by whoever commits, so the time anchor is the push to the public repository (its time is visible on GitHub), and optionally a public timestamp of the hash (for example OpenTimestamps).

</details>

## 3. The draw

The random source is drand, a public network that publishes a new value every 30 seconds. \
`tools/heldout.py` turns the value into the picks, and anyone can check the draw again without a network: `python3 tools/heldout.py verify heldout/record.json`.

<details>
<summary>The rule, the commands, the check of the signature, the controls</summary>

**Beacon.** drand, the public randomness of the League of Entropy: a new value each round, unknown before its round is published. \
Round r is published at genesis + (r - 1) x period, so the commitment's draw time fixes the round (`tools/heldout.py round`). \
The chain hash, genesis time and period are copied from `https://api.drand.sh/<chain hash>/info` when the commitment is made. \
The commitment uses the 30-second default chain (`8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce`, genesis 1595431050, scheme pedersen-bls-chained), read from `https://api.drand.sh/info` on 2026-11-18; in v4 the draw is round 6723326 at 2026-12-13T03:00:00Z, at least 24 hours after the freeze tag, which must therefore be pushed by 2026-12-12T03:00Z (12:00 KST; `tools/heldout.py verify` checks only that the tag comes before the round, so the 24 hours are kept by hand). \
The SHA-256 of the commitment is timestamped with OpenTimestamps (`heldout/commitment_v4.json.ots`; `ots verify <file>.ots`), so its existence before the freeze can be checked without this repository's history. \
A round is read from

```
GET https://api.drand.sh/<chain hash>/public/<round>
{"round": <r>, "randomness": "<hex>", "signature": "<hex>", ...}
```

The rule takes any hex string, so another public beacon (for example the NIST Randomness Beacon) works the same way if the commitment names it.

**Rule heldout-v1** (`tools/heldout.py`, docstring): seed = SHA-256 of `heldout-v1|<list sha256>|<round>|<randomness>`; a stream of SHA-256(seed, counter) blocks read as 64-bit words; a partial Fisher-Yates shuffle of the ids in file order, each index drawn uniformly by rejection. \
Exactly, as the code does it: each block is SHA-256 of the 32 raw bytes of the seed (not its hex text) followed by an 8-byte big-endian counter, and place i takes an id from places i to n - 1; reading the seed as hex text gives a different draw (found by an independent re-implementation in a dry run on round 6662846, 2026-11-23; the tool is sealed, so this sentence, not the docstring, is the description to follow). \
`tools/heldout.py selftest` checks it on fixed inputs (a stored six-pick vector, determinism, round arithmetic, uniformity of the first pick over 7,000 seeds); the vector was also reproduced once by a separate implementation with `sha256sum` and `bc` (not kept in the repository).

**After the round:**

```sh
python3 tools/heldout.py draw heldout/commitment_v4.json --randomness <hex> --signature <hex> \
    -o heldout/record.json
```

prints the picks and writes a record with one result entry per pick, published at once.

**Offline verification.** `python3 tools/heldout.py verify heldout/record.json` and the same with `heldout/record_r4.json`, from the repository root, without network, check: the list and tool hashes against the commitment; the round against the draw time; that the randomness is SHA-256 of the signature (drand defines it so; checked on round 6662846 with the values of api.drand.sh, api2.drand.sh and drand.cloudflare.com, 2026-11-23; not yet against the drand documentation for the chosen chain); the picks; the freeze tag time before the round; a result entry per pick with an allowed outcome, commits for every pass, a failure entry for every fail; with `--git`, that no result commit changes `src/` or `macro/` against the freeze tag (the commits `record_r4.json` names are in the private development repository, so with `--git` that record passes only there). \
It does not check the BLS signature or the public timestamps and prints both as notes (the tool is sealed by its hash in the commitment, so it stays as it is). \
The signature is checked by a second tool, also offline:

```sh
python3 tools/beacon_verify.py heldout/record.json --info heldout/chain_info.json
```

It recomputes the chain hash from the chain `info` (period, genesis time, public key, group hash) and requires the commitment's `8990e7a9...` and the scheme pedersen-bls-chained; it verifies the BLS signature (signature in G2, public key in G1) on SHA-256 of `previous_signature` followed by the round as 8 bytes big-endian, with the DST `BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_NUL_`; and it checks that the randomness is SHA-256 of the signature. \
`heldout.py draw` writes no `previous_signature`, so it is copied from the relay's answer into `beacon_value` when the record is filled (`heldout.py verify` ignores the extra field), and the chain `info` is saved beside the record. \
The BLS arithmetic comes from py_ecc (pure Python, an optional dependency installed in a venv: `python3 -m venv .venv-bls && .venv-bls/bin/pip install py_ecc`); without it the tool prints how to install it and exits with status 3, never PASS. \
`--fetch` (the only network access) reads the info and the round from api.drand.sh and drand.cloudflare.com and requires both to agree. \
Checked on round 6662846 (2026-11-23, py_ecc 8.0.0): the values fetched again from both relays equal those kept in `evidence/heldout_rehearsal_20261123/drand/` and pass; `test/controls_beacon.sh` runs on those kept values without network: the three relays' values and a record carrying them pass, and a changed signature byte (randomness recomputed, so only the BLS check is left), a changed `previous_signature` byte, a changed round number (expected round changed with it), another chain hash, a changed public key byte in the info and a missing `previous_signature` each fail; without py_ecc the tool exits 3.

Controls of the verifier (2026-11-12, scratch clone, made-up chain values, not drand's): a good record passes; a byte changed in the list, a changed tool, changed picks, another round, a signature that does not hash to the randomness, a freeze after the round, a missing result, a pass without commits, and a result commit that changes `src/pe_fifo.v` each fail.

**Alternative: a person chooses.** The author, or better a person outside the team, picks `k` ids from the committed list after the freeze and publishes them at once (or publishes `tools/heldout.py seal --salt <s> <ids>` first and reveals the ids and salt later). \
The record then has `"method": "chosen"`, `"chooser"`, `"chosen_utc"` and, if sealed, `"salt"` and `"sealed_sha256"`; the verifier checks the picks against the list, `k`, the seal and the freeze time. \
This is weaker than the beacon: the chooser knows the design and can pick what suits it.

</details>

## 4. Implementing the picks with firmware only

Only firmware, tests, tools and documents change. \
A pick is never dropped or swapped: one that cannot be done is recorded as a failure with its cause. \
Each gets tests written from its source, and copies with planted errors that these tests must notice.

<details>
<summary>All the rules of a pick</summary>

- Only firmware, tests, tools and documents change; `tools/freeze_check.py check` still passes against the tag.
- Each pick gets a test model written from its cited source, at least two planted-bug controls that must fail, clock-exact checks of its timed outputs (`test/edge_log.v`), and a protocol page like the others.
- A pick is never dropped or swapped. \
  A pick that cannot be done on the frozen RTL is recorded as `fail` with the cause; that is a result about the chip's limits.
- Boundary tests: every timing rule of the source that the firmware relies on (a minimum or maximum time, a sample point, a time-out) gets a test that drives the device at that limit, on each side the source gives. \
  Every control names in its config the tests that must fail, and at least one control of a pick plants a timing error and names a boundary test. \
  In the rehearsal the ZACwire control that sampled at half of the measured strobe time passed the nominal read and failed only the boundary test.
- Changes of a test model: when a run fails and the cause is found in the test model or in a test's expectation rather than in the firmware, the change is written into the table of failed attempts, with the section, figure or table of the source the new model follows, before the run is repeated, and it is committed without firmware changes. \
  In the rehearsal the SHT1x status read was such a change (Figure 15 of the data sheet), and so was the ZACwire boundary expectation.
- Simulation time: a module of a pick runs in at most 2,400 s of wall time on one job, the shard budget of `tools/ci_shards.py`; the simulator runs about 0.1 ms of chip time per second, so about 240 ms of chip time in all. \
  A model may shorten a device time that the source states (a conversion, a measurement) when a separate test runs the firmware's own wait or time-out at the boundary, with a setting made small for it; the shortened value and the source's value stand side by side in the test file. \
  In the rehearsal the SHT1x model measured in 300 us instead of 11 to 320 ms and `test_sht1x_timeout_boundary` checked the time-out at 1 unit of 4 ms; the modules took 299 s and 727 s.
- A time box per pick is set before the draw: 8 working hours per pick, the author's decision of 2026-11-20; work past it is recorded but the outcome is fixed at the box.
- The tools of a pick, in order. \
  At the start of the box, before any code, every source file is recorded: `python3 tools/sources.py add <pick> <file> --url <url> --name <name> --version <rev>` appends its URL, version, time retrieved, size and SHA-256 to `docs/sources.tsv`; the file stays outside the repository unless its licence allows `--keep`. \
  When the page, firmware and test exist, `python3 tools/register_protocol.py <page> --family <row of the overview's family table> --label <text>` updates the shard plan (`.github/ci_shards.json`; `test/Makefile` has no list of modules), `docs/protocols.md`, the protocol lists, the counted values of the ledger and the documents, and runs the five checks; "registered" means that command passes. \
  The controls are a config `test/fw_controls/<page>.json` (file, text to replace, the tests that must fail) run by `python3 tools/fw_controls.py`, in private copies of the tree; a control counts only when a named test fails and a clean copy passes the same tests, and its `summary.txt` goes with the record.

The record, `heldout/record.json`, holds the draw and is kept byte for byte, because `record.json.ots` stamps it; its result entries stay as the draw wrote them. \
The results are in `heldout/result_<id>.md` and `failures_<id>.md` and in the [results table](#first-draw-round-3-in-the-records) above, in the columns of this template:

| Pick | Started (UTC) | First passing test (UTC) | Work hours | Firmware (words) | Tests | Controls | Board | Commits | Freeze check | Outcome |
|---|---|---|---|---|---|---|---|---|---|---|
| (one row per pick) | | | | | | | | | | pass, partial, fail or not started |

| Pick | When (UTC) | What failed | Cause | Fixed in firmware, or why it needs the RTL |
|---|---|---|---|---|
| (every failed attempt, not only the last) | | | | |

</details>

## 5. Order of events

<details>
<summary>The plan as it was written before the third round</summary>

1. Finish the RTL and its checks. \
   The decision is made: the submitted RTL is the last of the planned RTL steps (section 1).
2. Commit the commitment (`commitment_v4.json` in `heldout/`, written by `tools/heldout.py commit`; done 2026-12-10) and push it publicly.
3. Tag the freeze, with the commitment's hash in the message; push the tag; add the CI job.
4. Wait for the committed round, at least 24 hours after the tag.
5. Draw and publish the record with the picks.
6. Implement and fill the record; keep the freeze check green.
7. Run `tools/heldout.py verify --git` and publish the tables here.

The competition deadline is 2027-01-18; steps 4 to 7 need several days of work, so the freeze has to come well before it: the committed round is published 2026-12-13T03:00Z, so the freeze tag is pushed by 2026-12-12 12:00 KST.

</details>

## 6. What this does not show

- The list of the draws is the author's. \
  A draw from it is no harder than the list; the rules for what was let in and left out are written above, so a reader can judge it.
- The RTL changed after the list was written, and before it was frozen. \
  None of the changes was made for a protocol of the list, but the history cannot show that (section 2). \
  Two later steps answer a part of this: the sigrok list, taken whole, and the fifth round, whose protocols did not exist.
- Git times prove nothing alone; the public push and any public timestamp are the anchors.
- The firmware was written with AI assistance like the rest of the repository (`docs/ai-use.md`); the times are those of the AI sessions.
- Running the picks on the FPGA boards is optional and is reported per pick. \
  Five of the 14 were run against a microcontroller over wires: M-Bus, SeaTalk 1, DS1302, HDQ and the PlayStation pad passed; the other nine met no real device ([the drawn protocols over wires](#the-drawn-protocols-over-wires)).

## Rehearsal (2026-11-20)

Before the draw, the procedure was tried once on two protocols that are not in the list: the Sensirion SHT1x sensor and the ZACwire output of a temperature sensor. \
It took 35 and 39 minutes. \
It is a rehearsal and not evidence of flexibility: the protocols were chosen, not drawn.

<details>
<summary>The protocols, the time boxes, every failed attempt, and where it got stuck</summary>

Before the draw, the procedure of section 4 was run once on two protocols that are not in the candidate list, to see how long a pick takes, where it gets stuck and which tools are missing. \
It is a rehearsal and not evidence of flexibility: the protocols were chosen, not drawn, and there is no freeze tag. \
The RTL is the `src/` of `4d71a25` (git tree `cd2dce2`); its `src` tree stayed `cd2dce2` on every commit of the rehearsal (commits of the private development repository; the cited ones are in [`private_history_map.tsv`](private_history_map.tsv)). \
The work was done by an AI agent (Claude, [ai-use.md](ai-use.md)) in one session, so the times below are an agent's wall-clock times and say little about a person's work hours; after the real draw the picks are implemented the same way, by an agent, and the record says so.

### Protocols and why

Two protocols of different kinds: a clocked two-wire device driven by the chip, and a self-clocked single-wire code read by the chip. \
Neither name occurs in `heldout/candidates.tsv`, `firmware/`, `docs/`, `test/` or `tools/`, nor in the author's protocol survey (searched before the work: `sht1`, `sensirion`, `zacwire`, `tsic`).

| Protocol | Role of the chip | Source | Why | E1 to E7 |
|---|---|---|---|---|
| Sensirion SHT1x two-wire interface ([sht1x.md](sht1x.md)) | host of an SHT10, SHT11 or SHT15 | Sensirion data sheet V4.1 (2008) and CRC application note V2 (2011) | a clocked two-wire link that is not I2C: its own Transmission Start, a Data Ready signal on DATA after a measurement of milliseconds, a CRC-8 with a start value from the status register and a reversed result, an 11 ms rule after a soft reset | E1: no firmware or page.<br>E2: not a variant of I2C or of the TM1637 of `display.md`: the start, the Data Ready wait and the CRC rule are new pin behaviour.<br>E3: 0.1 MHz typical in Table 3 (125 ticks a half period); the firmware chooses 13 ticks; the sensor needs no minimum.<br>E4: 2 pins.<br>E5: logic levels with a pull-up.<br>E6: no frame buffer.<br>E7: public data sheet and note |
| ZACwire of the IST TSic 206, 306, 506 ([zacwire.md](zacwire.md)) | reader of the sensor's output | ZMD and IST technical note Rev.<br>2.3 (2006) | a single-wire, self-clocked duty-cycle code: the reader measures each packet's start bit and samples every later bit that long after its own falling edge, so the bit rate is not known in advance | E1: no firmware or page.<br>E2: not 1-Wire (the master makes the slots), WS2812 (sent, not read) or SENT (period lengths, not a strobe per bit).<br>E3: shortest low part 25 % of 125 us, 781 ticks.<br>E4: 1 pin.<br>E5: logic level, push-pull.<br>E6: none.<br>E7: public note |

### Time boxes and results

The time box was 6 working hours per protocol, set at 14:10 KST before any code. \
Both ended inside it. \
The boxes overlapped: ZACwire was written while the SHT1x simulations ran.

| Pick | Started (UTC) | First passing test (UTC) | Ended (UTC) | Inside the box | Firmware (words) | Tests | Controls | Board | Commits | Freeze check | Outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SHT1x host | 2026-11-20 05:10 | 05:23 (all six) | 05:45 (commit) | yes, 35 min | 184 | 6 of 6 PASS (299 s wall) | 3 of 3 fail as they must | not run | `848937a` | `src/` unchanged | pass |
| ZACwire reader | 2026-11-20 05:19 | 05:35 (all three) | 05:58 (commit) | yes, 39 min | 117 | 3 of 3 PASS (727 s wall) | 2 of 2 fail, one only in the boundary test | not run | `e205698` | `src/` unchanged | pass |

`tools/petime.py`: `sht1x.pe` PASS (18 `twait`s, least margin 1 tick); `zacwire.pe` UNDECIDED (`period-from-register` at its two `twait`s, which wait the measured start bit), `PASS` with margin 49 since the tool change of item 2 below.

### Every failed attempt

| Pick | When (UTC) | What failed | Cause | Fixed in firmware, or why it needs the RTL |
|---|---|---|---|---|
| SHT1x | 05:12 | `tools/petime.py`: VIOLATION, the first `twait` of the connection reset | the host command dispatch took 12 ticks, 14 with the two set-up instructions, against a period of 13 | firmware: a `tset` after the dispatch; found before any simulation |
| SHT1x | 05:18 | `test_sht1x_measure`, `test_sht1x_soft_reset`, `test_sht1x_errors`: every status read answered `0xE3` with the bits shifted by one | the test model, not the firmware: after the ACK of a status read it released DATA TV after the 9th falling edge and then waited TV again before the first status bit, 500 ns, past the firmware's 480 ns low phase | model fixed to put the first bit on DATA TV after the 9th falling edge (Figure 15 of the data sheet); the firmware did not change |
| ZACwire | 05:31 | `test_zacwire_timing_boundary`: the case of a 1 held low for 52 % answered `0xA0` with 0x000, not `0xE5` | the test's expectation: the parity bit of the first byte is a 1 and is misread with the data, so both parities stay even | expectation changed to the misread value; the page lists this as a limit of the parity check |
| ZACwire | 05:41 | the control "sample at half of Tstrobe" passed `test_zacwire_read` | the sample landed 2 ticks after the 25 % edge of a 1, so nominal bits still read right | none needed: the control fails `test_zacwire_timing_boundary`; recorded as a gap of nominal tests |

### Where it got stuck

- Sources: neither vendor serves these documents at a stable URL any more; the data sheet, the CRC note and the ZACwire note came from mirrors (a university course page, a forum attachment behind a bot check, a university archive), read and compared by version and date.
- `tools/petime.py` cannot decide a `twait` whose period is a measured value in a register pair, even when the firmware checks a lower bound just before; the late flag of the tests had to stand in.
- Registering one protocol touched seven files by hand: `.github/ci_shards.json`, `docs/protocols.md`, four values of `docs/ledger.yaml`, six numbers and a row of `docs/overview.md`, the list and count of `docs/README.md`, the count of `README.md`; `ledger_check.py` found each one, but only one at a time.
- `test/Makefile` has no list of modules (`COCOTB_TEST_MODULES` picks them), so "register in the Makefile" of the task meant the shard plan only.
- Simulation speed: about 0.1 ms of chip time per second, so a 4 ms time-out case or the 11 ms soft reset costs 100 s each and the ZACwire module about 10 minutes; protocols of the list with millisecond units (M-Bus, X10, POCSAG) will cost more.
- Two modules started from `test/` at once share `sim_build` and `results.xml`; the private run directory of the protocol pages avoids it.
- The controls had no shared runner: `test/controls_gaps.sh` is tied to `docs/test_gaps.md`, so a scratch script made the firmware copies, and its first count of failures was wrong (`grep -c ... || echo 0` printed two numbers).

</details>

### To fix before the draw

The rehearsal showed eight points to correct, and all were corrected before the first draw.

<details>
<summary>The eight points</summary>

1. A source step at the start of each box: download every source of the pick, record URL, version, date and SHA-256 in the record before any code. \
   Done (2026-11-20): `tools/sources.py add`, one line per file in `docs/sources.tsv`, hashes and metadata only (section 4).
2. `tools/petime.py`: carry the range of a register pair into `tsetr`, so that a measured period checked against a lower bound is decided. \
   Done (2026-11-21): the period of a `tsetr` is the range its two registers allow ([petime.md](petime.md#the-period-of-tsetr-as-a-range-2026-11-21)); `zacwire.pe` and `i2s.pe` go from `UNDECIDED` to `PASS`, no verdict goes the other way over the 152 firmware files, and `test_petime_edges` has a program for it that the old tool fails.
3. One command that registers a new protocol: writes the shard plan and `docs/protocols.md` and updates the counted values, or turn `fw_files`, `fw_assemble`, `fw_hand_written` and `docs_protocol_pages` into `value: live` entries. \
   Done (2026-11-20): `tools/register_protocol.py`, with the values kept pinned: `fw_assemble` has no mention, so as a live entry it would no longer check that every firmware assembles, and the documents' numbers need the edit either way. \
   Run on the tree before the SHT1x commit, it gives that commit's six files and the two numbers that commit missed. \
   `tools/doc_controls.py` counts the firmware files itself.
4. A controls runner in the repository for firmware copies with the module's environment variable (`<NAME>_FW`), with a correct count of failures, and its summary kept with the record. \
   Done (2026-11-20): `tools/fw_controls.py`; it changes the file in a copy of the tree, so no variable is needed. \
   The five controls of this rehearsal are `test/fw_controls/sht1x.json` and `test/fw_controls/zacwire.json`: rerun with it, 5 of 5 caught, each with the first failure of its page, and both clean copies pass; run again on 2026-11-21 for the record, the same 5 of 5 ([evidence](../evidence/fw_controls_rehearsal_20261121/log/summary.txt)).
5. Section 4: say that "registered" means the shard plan; ask for one boundary test per timing rule of the source and name the test each control must fail (a nominal test let a planted timing bug through here). \
   Done (2026-11-21): "registered" names the shard plan, and the bullet on boundary tests asks for one test at each limit and one timing control that names a boundary test.
6. Section 4: any change of a test model after a failing run is listed with the line of the source it follows, before the run is repeated. \
   Done (2026-11-21): the bullet on changes of a test model; the two such changes of the rehearsal are the rows of 05:18 and 05:31 above.
7. Done (2026-11-20): the author set the time box of section 4 to 8 working hours per pick; 6 hours was ample for these two small protocols, which says nothing about the hard rows of the list.
8. Plan the simulation time: allow a model to shorten long device times (as the SHT1x measurement here) if a separate test covers the firmware's real time-out. \
   Done (2026-11-21): the bullet on simulation time, 2,400 s of wall time per module, the shard budget; the two rehearsal modules took 299 s and 727 s.

</details>
