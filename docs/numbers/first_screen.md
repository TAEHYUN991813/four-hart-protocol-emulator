# Numbers of the first screen and how each is checked

Written by `python3 tools/readme_numbers.py inventory`; `check` fails when this page is not what the tool writes now. Do not edit by hand.

The swept regions: all of `README.md`, the first two tables of `docs/overview.md` (results and the chip at a glance), all of `docs/submission.md` and `docs/submission_details.md` from *Claims and evidence* to *How AI tools were used*. Left out: numbers in code and code blocks, link targets, dates, and section, claim, item and row numbers.

States:

- **marked**: in a `<!-- num:ID -->` marker; `tools/readme_numbers.py` computes it from the raw file of ledger entry ID and checks or rewrites it.
- **ledger mention (derived)**: not marked, but a mention of a ledger entry with a recipe on a raw file of the repository; `tools/ledger_check.py check` compares it.
- **not generated: ledger `outside`**: the raw log is not in the repository.
- **not generated: ledger `in_repo` / `document_only`**: a file of the repository states it, or only prose does; no recipe.
- **not generated: no ledger entry**: mostly design constants (clock, tiles, widths), counts read from the text of a claim (for example `4 of 4 frames`), versions and run numbers of older layouts; nothing checks these against a raw file.

| State | Numbers |
|---|---|
| ledger mention (derived) | 82 |
| marked | 98 |
| not generated: ledger `in_repo` | 2 |
| not generated: no ledger entry | 838 |

| Where | Number | State | Ledger entry | Context |
|---|---|---|---|---|
| `README.md:9` | 31 | not generated: no ledger entry |  | e protocols that the competition names, 31 others were drawn with a publ |
| `README.md:10` | 31 | not generated: no ledger entry |  | All 31 pass their tests in simulatio |
| `README.md:13` | 50 | not generated: no ledger entry |  | The circuit runs in an FPGA at 50 MHz. **[The whole story in t |
| `README.md:17` | 1 | not generated: no ledger entry |  | he host's clock, each changing from bit 1 to bit 2 at another moment. T |
| `README.md:17` | 2 | not generated: no ledger entry |  |  clock, each changing from bit 1 to bit 2 at another moment. The time f |
| `README.md:17` | 1 | not generated: no ledger entry |  | t. The time from the host's read of bit 1, the early end, to its read o |
| `README.md:17` | 2 | not generated: no ledger entry |  | it 1, the early end, to its read of bit 2, the late end, is shaded and  |
| `README.md:23` | 9,388 | not generated: no ledger entry |  | In 9,388 trials with a host that kept  |
| `README.md:23` | 6 | ledger mention (derived) | `ka_read_mean_ns` | ept its moment secret, the answers were 6 ns off on average; when the h |
| `README.md:23` | 26 | not generated: no ledger entry |  | ise of the clock, as most SPI hosts do, 26 ns. \ Two fixed delays, measu |
| `README.md:27` | 31 | not generated: no ledger entry |  | Of the 31 others, 17 had not existed be |
| `README.md:27` | 17 | not generated: no ledger entry |  | Of the 31 others, 17 had not existed before. \ 13  |
| `README.md:28` | 13 | not generated: no ledger entry |  | 13 of the 31 also ran over real  |
| `README.md:28` | 31 | not generated: no ledger entry |  | 13 of the 31 also ran over real wires. ## |
| `README.md:37` | 12,000 | not generated: no ledger entry |  | er clock edge, the same setting got all 12,000 reads wrong. \ The program th |
| `README.md:38` | 1,236,000 | not generated: no ledger entry |  | program that searches first got none of 1,236,000 wrong ([run] (evidence/board_s |
| `README.md:44` | 48 | not generated: no ledger entry |  | the line early enough?** The chip tries 48 moments: first in steps of 80 |
| `README.md:44` | 80 | not generated: no ledger entry |  | hip tries 48 moments: first in steps of 80 ns, then in steps of 20 ns ar |
| `README.md:44` | 20 | not generated: no ledger entry |  | rst in steps of 80 ns, then in steps of 20 ns around the two ends of the |
| `README.md:47` | 5.5 | not generated: no ledger entry |  | e chip was right as an SPI device up to 5.5 MHz, the fastest clock that w |
| `README.md:47` | 2.25 | not generated: no ledger entry |  | s without it made their first errors at 2.25, 4.5 and 5.0 MHz ([table] (doc |
| `README.md:47` | 4.5 | not generated: no ledger entry |  | out it made their first errors at 2.25, 4.5 and 5.0 MHz ([table] (docs/wri |
| `README.md:47` | 5.0 | not generated: no ledger entry |  | ade their first errors at 2.25, 4.5 and 5.0 MHz ([table] (docs/writeup.md# |
| `README.md:49` | 4.5 | not generated: no ledger entry |  |  recordings of the same SPI transfer at 4.5 MHz, a few clocks each. Left, |
| `README.md:49` | 120 | not generated: no ledger entry |  | e the search: the chip changes its data 120 ns after the clock falls, jus |
| `README.md:49` | 60 | not generated: no ledger entry |  | r the search: the chip changes its data 60 ns before the clock falls, lo |
| `README.md:51` | 4.5 | not generated: no ledger entry |  | ecorded in Vivado, with an SPI clock of 4.5 MHz (SCK). \ Before the searc |
| `README.md:53` | 60 | not generated: no ledger entry |  | After the search it changes the line 60 ns *before* the clock falls.  |
| `README.md:63` | 64 | not generated: no ledger entry |  | aken off; they were measured before, in 64 trials with known numbers: / |
| `README.md:65` | 10,000 | ledger mention (derived) | `ka_trials` | / 10,000 trials over real wires / 5,00 |
| `README.md:65` | 5,000 | ledger mention (derived) | `ka_zone_trials` | / 10,000 trials over real wires / 5,000 more, with the read close to  |
| `README.md:67` | 6 | not generated: no ledger entry |  | / 6 ns off on average, 29 ns at w |
| `README.md:67` | 29 | ledger mention (derived) | `ka_read_worst_ns` | / 6 ns off on average, 29 ns at worst / 26 ns off on av |
| `README.md:67` | 26 | not generated: no ledger entry |  | / 6 ns off on average, 29 ns at worst / 26 ns off on average, 85 ns at w |
| `README.md:67` | 85 | ledger mention (derived) | `ka_zone_late_worst_ns` |  29 ns at worst / 26 ns off on average, 85 ns at worst / In 612 of the  |
| `README.md:69` | 612 | not generated: no ledger entry |  | In 612 of the first the hash was fal |
| `README.md:69` | 612 | not generated: no ledger entry |  |  the hash was false on purpose, and all 612 were noticed. \ The clocks we |
| `README.md:70` | 0.6 | not generated: no ledger entry |  | The clocks were 0.6 to 1.1 MHz. It also works wi |
| `README.md:70` | 1.1 | not generated: no ledger entry |  | The clocks were 0.6 to 1.1 MHz. It also works with host |
| `README.md:73` | 1.70 | not generated: no ledger entry |  | Over JTAG at 1.70 MHz, our ordinary program got |
| `README.md:73` | 0 | ledger mention (derived) | `dap_jfind_before` | G at 1.70 MHz, our ordinary program got 0 of 100 starts of OpenOCD righ |
| `README.md:73` | 100 | not generated: no ledger entry |  | 1.70 MHz, our ordinary program got 0 of 100 starts of OpenOCD right on th |
| `README.md:73` | 100 | ledger mention (derived) | `dap_jfind_after` | rts of OpenOCD right on this board, and 100 of 100 after a search; a fixe |
| `README.md:73` | 100 | not generated: no ledger entry |  | OpenOCD right on this board, and 100 of 100 after a search; a fixed earli |
| `README.md:80` | 40 | not generated: no ledger entry |  | t pins, each hart one instruction every 40 ns, whatever the others do. \ |
| `README.md:98` | 0 | not generated: no ledger entry |  | it, shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX ma |
| `README.md:98` | 0 | not generated: no ledger entry |  | , shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX make |
| `README.md:98` | 0 | not generated: no ledger entry |  | shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes  |
| `README.md:98` | 1 | not generated: no ledger entry |  | out.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes th |
| `README.md:98` | 0 | not generated: no ledger entry |  | t.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the  |
| `README.md:98` | 0 | not generated: no ledger entry |  | lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the st |
| `README.md:98` | 1 | not generated: no ledger entry |  | b makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop |
| `README.md:98` | 0 | not generated: no ledger entry |  | makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop b |
| `README.md:98` | 2 | not generated: no ledger entry |  |  TX makes the stop bit. Every bit lasts 2 microseconds, the time that t |
| `README.md:106` | 46 | not generated: no ledger entry |  | They hold 46 % of the chip's flip-flops. \ |
| `README.md:107` | 1,024 | not generated: no ledger entry |  | Each of the two cores has room for 1,024 instructions: the UART takes  |
| `README.md:107` | 23 | not generated: no ledger entry |  |  for 1,024 instructions: the UART takes 23, a USB device 657, and our la |
| `README.md:107` | 657 | not generated: no ledger entry |  | ctions: the UART takes 23, a USB device 657, and our largest program 833. |
| `README.md:107` | 833 | not generated: no ledger entry |  | USB device 657, and our largest program 833. ## Can it run a protocol th |
| `README.md:116` | 14 | ledger mention (derived) | `heldout_drawn_r3_r4` | / **14 from our list of 28,** among  |
| `README.md:116` | 28 | marked | `heldout_candidates` | / **14 from our list of 28,** among them a pager code, t |
| `README.md:116` | 14 | not generated: no ledger entry |  | rnet ([all] (docs/flexibility.md)) / all 14 / [5] (evidence/board_g474_lot |
| `README.md:116` | 5 | not generated: no ledger entry |  | [all] (docs/flexibility.md)) / all 14 / [5] (evidence/board_g474_lottery_ |
| `README.md:117` | 12 | not generated: no ledger entry |  | / **12 that did not exist,** each wi |
| `README.md:117` | 12 | not generated: no ledger entry |  | dout/invented/example/README.md)) / all 12 / [8] (docs/board/README.md#pr |
| `README.md:117` | 8 | not generated: no ledger entry |  | nvented/example/README.md)) / all 12 / [8] (docs/board/README.md#protoco |
| `README.md:118` | 5 | not generated: no ledger entry |  | / **5 that did not exist and are fa |
| `README.md:118` | 120 | not generated: no ledger entry |  | nd are faster,** with bits or clocks of 120 to 340 ns ([all five] (heldout |
| `README.md:118` | 340 | not generated: no ledger entry |  | faster,** with bits or clocks of 120 to 340 ns ([all five] (heldout/invent |
| `README.md:118` | 5 | not generated: no ledger entry |  | heldout/invented_fast/README.md)) / all 5 / / The 17 did not exist: th |
| `README.md:120` | 17 | not generated: no ledger entry |  | The 17 did not exist: the number dre |
| `README.md:120` | 10 | not generated: no ledger entry |  | d AI agents made them in this way, with 10 to 94 minutes of programming  |
| `README.md:120` | 94 | not generated: no ledger entry |  | gents made them in this way, with 10 to 94 minutes of programming for ea |
| `README.md:122` | 1 | not generated: no ledger entry |  | ight. The circuit is frozen before step 1. 1: a public random number dr |
| `README.md:122` | 1 | not generated: no ledger entry |  | t. The circuit is frozen before step 1. 1: a public random number draws |
| `README.md:122` | 2 | not generated: no ledger entry |  | speed, codes, checks and special rules. 2: AI agent A writes the protoc |
| `README.md:122` | 3 | not generated: no ledger entry |  |  sees one page of limits, not the chip. 3: AI agent B writes the tests; |
| `README.md:122` | 4 | not generated: no ledger entry |  |  test bench. Then the tests are frozen. 4: AI agent C writes the progra |
| `README.md:122` | 5 | not generated: no ledger entry |  | tocol, the tests and the chip's manual. 5: all tests run again on the f |
| `README.md:124` | 17 | not generated: no ledger entry |  | **Eight of the 17 met a partner over wires.** O |
| `README.md:124` | 4,000 | ledger mention (derived) | `inv_wires_exchanges` | controller, from the text alone, and in 4,000 exchanges the chip always did |
| `README.md:126` | 3.0 | not generated: no ledger entry |  |  carries the time since the last reset, 3.0 seconds, and a check.] (docs/b |
| `README.md:132` | 30 | not generated: no ledger entry |  |  four wires each way and no clock, took 30 minutes and passes all ten te |
| `README.md:133` | 99 | marked | `docs_protocol_pages` | Or look at our [99 protocol pages] (docs/protocol |
| `README.md:142` | 3.125 | not generated: no ledger entry |  | ] (docs/uart.md) / sender and receiver / 3.125 Mbaud / 18,400,000 characters |
| `README.md:142` | 18,400,000 | not generated: no ledger entry |  | ) / sender and receiver / 3.125 Mbaud / 18,400,000 characters, up to 3.125 Mbaud |
| `README.md:142` | 3.125 | not generated: no ledger entry |  | 25 Mbaud / 18,400,000 characters, up to 3.125 Mbaud, none wrong / / [SPI] (d |
| `README.md:143` | 25 | not generated: no ledger entry |  | docs/spi.md) / host or device / as host 25 MHz, as device 5.9 MHz / as d |
| `README.md:143` | 5.9 | not generated: no ledger entry |  | t or device / as host 25 MHz, as device 5.9 MHz / as device: 40,000 trans |
| `README.md:143` | 40,000 | not generated: no ledger entry |  |  25 MHz, as device 5.9 MHz / as device: 40,000 transfers at 1.125 MHz, none  |
| `README.md:143` | 1.125 | not generated: no ledger entry |  | .9 MHz / as device: 40,000 transfers at 1.125 MHz, none wrong; up to 5.5 MH |
| `README.md:143` | 5.5 | not generated: no ledger entry |  | ansfers at 1.125 MHz, none wrong; up to 5.5 MHz with the edge launcher /  |
| `README.md:144` | 1 | not generated: no ledger entry |  | cs/i2c.md) / host, device or listener / 1 MHz, with clock stretching /  |
| `README.md:144` | 7,000 | not generated: no ledger entry |  | stener / 1 MHz, with clock stretching / 7,000 messages, up to 417 kHz, none |
| `README.md:144` | 417 | not generated: no ledger entry |  | lock stretching / 7,000 messages, up to 417 kHz, none wrong / / [CAN 2.0] |
| `README.md:145` | 2.0 | not generated: no ledger entry |  | / [CAN 2.0] (docs/can.md) / a full node / |
| `README.md:145` | 500 | not generated: no ledger entry |  |  [CAN 2.0] (docs/can.md) / a full node / 500 kbit/s / 35,100 frames, up to |
| `README.md:145` | 35,100 | not generated: no ledger entry |  | cs/can.md) / a full node / 500 kbit/s / 35,100 frames, up to 500 kbit/s, non |
| `README.md:145` | 500 | not generated: no ledger entry |  | ode / 500 kbit/s / 35,100 frames, up to 500 kbit/s, none wrong / / [PS/2] |
| `README.md:146` | 16.7 | not generated: no ledger entry |  |  [PS/2] (docs/ps2.md) / host or device / 16.7 kHz, the limit of the standar |
| `README.md:146` | 6,000 | not generated: no ledger entry |  | , the limit of the standard / keyboard: 6,000 key codes, none wrong / / [SW |
| `README.md:147` | 1.2 | not generated: no ledger entry |  | (docs/swd.md) / host or device / device 1.2 MHz / as device: 100,005 tran |
| `README.md:147` | 100,005 | ledger mention (derived) | `dap_swd_transfers` | or device / device 1.2 MHz / as device: 100,005 transfers, up to 0.96 MHz, no |
| `README.md:147` | 0.96 | ledger mention (derived) | `dap_swd_top_mhz` | z / as device: 100,005 transfers, up to 0.96 MHz, none wrong. / / [JTAG] (d |
| `README.md:148` | 3.125 | not generated: no ledger entry |  | ] (docs/jtag.md) / host or device / host 3.125 MHz / as device: 60,056 scans |
| `README.md:148` | 60,056 | ledger mention (derived) | `dap_jtag_scans` | or device / host 3.125 MHz / as device: 60,056 scans, up to 1.14 MHz, none w |
| `README.md:148` | 1.14 | ledger mention (derived) | `dap_jtag_top_mhz` | 25 MHz / as device: 60,056 scans, up to 1.14 MHz, none wrong. / / [USB] (do |
| `README.md:149` | 12 | not generated: no ledger entry |  | / [USB] (docs/usb_fs.md) / device / 12 Mbit/s / [a PC found it in 3  |
| `README.md:149` | 3 | not generated: no ledger entry |  |  device / 12 Mbit/s / [a PC found it in 3 of 3 runs] (evidence/board_usb |
| `README.md:149` | 3 | not generated: no ledger entry |  | ce / 12 Mbit/s / [a PC found it in 3 of 3 runs] (evidence/board_usb_kd24 |
| `README.md:149` | 12 | not generated: no ledger entry |  | _kd240_f5010159_20261228/summary.md) at 12 Mbit/s and read 6,003 reports |
| `README.md:149` | 6,003 | not generated: no ledger entry |  | 61228/summary.md) at 12 Mbit/s and read 6,003 reports, none lost / / [Ether |
| `README.md:150` | 10 | not generated: no ledger entry |  | ethernet_pb.md) / sender and receiver / 10 Mbit/s / version 1 of the chi |
| `README.md:150` | 1 | not generated: no ledger entry |  | nder and receiver / 10 Mbit/s / version 1 of the chip, with an Ethernet |
| `README.md:150` | 50 | not generated: no ledger entry |  |  of the chip, with an Ethernet circuit: 50 of 50 frames reached a PC /  |
| `README.md:150` | 50 | not generated: no ledger entry |  | e chip, with an Ethernet circuit: 50 of 50 frames reached a PC / The pa |
| `README.md:156` | 14 | not generated: no ledger entry |  | h the microcontroller the chip also ran 14 known protocols that are not  |
| `README.md:160` | 1 | not generated: no ledger entry |  | d two harts. Four helpers have numbers. 1: a Protocol Block in each cor |
| `README.md:160` | 1 | not generated: no ledger entry |  | col Block in each core, the one in core 1 a smaller copy. 2: the edge l |
| `README.md:160` | 2 | not generated: no ledger entry |  | core, the one in core 1 a smaller copy. 2: the edge launcher and 4: the |
| `README.md:160` | 4 | not generated: no ledger entry |  |  smaller copy. 2: the edge launcher and 4: the capture memory, both at  |
| `README.md:160` | 3 | not generated: no ledger entry |  |  capture memory, both at the pin logic. 3: the delay lines between the  |
| `README.md:163` | 1 | not generated: no ledger entry |  | , which move a change in steps of about 1 ns, and the capture memory, w |
| `README.md:163` | 512 | not generated: no ledger entry |  | , and the capture memory, which records 512 pin changes with their times. |
| `README.md:164` | 20 | not generated: no ledger entry |  |  device; its answer was the same within 20 ns ([record] (evidence/board_s |
| `README.md:169` | 1,024 | not generated: no ledger entry |  | nd each has a CRC unit; each core holds 1,024 instructions, where the four  |
| `README.md:169` | 32 | not generated: no ledger entry |  | our state machines of a PIO block share 32. \ And the launcher can chang |
| `README.md:174` | 50 | ledger mention (derived) | `clock_mhz` | inal layout: IHP sg13cmos5l, 8x4 tiles, 50 MHz ([full description] (docs/ |
| `README.md:180` | 65,536 | not generated: no ledger entry |  | / What is proved? / Each of the 65,536 instruction words does what t |
| `README.md:181` | 1,650 | marked | `mut5v4_valid` | ? / We changed the circuit at random in 1,650 ways, one at a time.<br>The t |
| `README.md:181` | 1,563 | not generated: no ledger entry |  | ays, one at a time.<br>The tests caught 1,563; 79 change nothing, and 8 are |
| `README.md:181` | 79 | not generated: no ledger entry |  | e at a time.<br>The tests caught 1,563; 79 change nothing, and 8 are ope |
| `README.md:181` | 8 | marked | `mut5v4_open` | ts caught 1,563; 79 change nothing, and 8 are open ([record] (docs/mutat |
| `README.md:181` | 477 | marked | `sub_controls_caught` | ifth-campaign-v4-src-8c316b21)).<br>All 477 mistakes that we planted ours |
| `README.md:182` | 1,473 | marked | `sub_reg_tests` | / Do the tests pass? / 1,473 tests in 239 simulation runs: |
| `README.md:182` | 239 | marked | `sub_reg_runs` | / Do the tests pass? / 1,473 tests in 239 simulation runs: none fails,  |
| `README.md:182` | 38 | marked | `sub_reg_skip` | sts in 239 simulation runs: none fails, 38 are skipped for stated reason |
| `README.md:182` | 238 | not generated: no ledger entry |  | ence/regression_r6_8c316b21_20261225), [238 of the runs again on GitHub] ( |
| `README.md:183` | 48 | not generated: no ledger entry |  | / Do others understand the chip? / 48 of the 60 wire decoders of [s |
| `README.md:183` | 60 | not generated: no ledger entry |  | others understand the chip? / 48 of the 60 wire decoders of [sigrok] (htt |
| `README.md:183` | 60 | not generated: no ledger entry |  | alyzers, read what the chip sends ([all 60] (heldout/sigrok_list/README.m |
| `README.md:184` | 340 | not generated: no ledger entry |  | e circuit work in hardware? / We played 340 simulated tests into an FPGA. |
| `README.md:184` | 335 | not generated: no ledger entry |  | ed 340 simulated tests into an FPGA.<br>335 gave the right outputs; in th |
| `README.md:185` | 81 | ledger mention (derived) | `fin_utilization_pct` | / Does it fit? / Yes: 81 % of the area is filled, and  |
| `README.md:185` | 50 | not generated: no ledger entry |  | area is filled, and the timing holds at 50 MHz ([layout] (docs/overview.m |
| `README.md:191` | 48 | ledger mention (derived) | `demo_protocols` | ol-emulator/demo/program.html), or [see 48 protocols] (https://taehyun991 |
| `README.md:213` | 10,000 | not generated: no ledger entry |  | (docs/claims.md); one of them opens the 10,000 secrets and counts the trials |
| `README.md:217` | 50 | not generated: no ledger entry |  | A, shows the submitted version here, at 50 MHz and in the colors of the  |
| `README.md:221` | 100 | not generated: no ledger entry |  | am waits for the clock edge and answers 100 ns after it. \ After 35 clock |
| `README.md:222` | 35 | not generated: no ledger entry |  | After 35 clocks the launcher has learn |
| `README.md:223` | 20 | not generated: no ledger entry |  | itself, and now the answer comes within 20 ns. ![The Vivado window with |
| `README.md:225` | 40 | not generated: no ledger entry |  | with a recording of one SPI transfer of 40 clocks: chip select, clock an |
| `README.md:225` | 100 | not generated: no ledger entry |  | the first, the data of the chip changes 100 ns after the falling clock ed |
| `README.md:225` | 20 | not generated: no ledger entry |  | In the second, near the end, it changes 20 ns after it.] (docs/board/viva |
| `README.md:231` | 1 | not generated: no ledger entry |  | d width="50%" valign="top"><b>UART</b>, 1 Mbaud: the chip sends each by |
| `README.md:231` | 417 | not generated: no ledger entry |  | td width="50%" valign="top"><b>I2C</b>, 417 kHz: the microcontroller read |
| `README.md:232` | 65 | not generated: no ledger entry |  | >SD card</b>: the driver asks for block 65, and the chip answers: <code> |
| `README.md:232` | 500 | not generated: no ledger entry |  | td width="50%" valign="top"><b>CAN</b>, 500 kbit/s: the chip acknowledges |
| `README.md:233` | 538 | not generated: no ledger entry |  | td width="50%" valign="top"><b>SWD</b>, 538 kHz: ARM's probe program asks |
| `README.md:233` | 1.1 | not generated: no ledger entry |  | d width="50%" valign="top"><b>JTAG</b>, 1.1 MHz: the same question over J |
| `README.md:241` | 220 | not generated: no ledger entry |  | 5-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, t |
| `README.md:241` | 220 | not generated: no ledger entry |  | 55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind  |
| `README.md:241` | 1.5 | not generated: no ledger entry |  | und, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up."> / <img src="d |
| `README.md:253` | 2.0 | not generated: no ledger entry |  | Apache License 2.0 ([`LICENSE`] (LICENSE)). \ [Th |
| `docs/overview.md:112` | 239 | not generated: no ledger entry |  | ` of v4) every run of this tree passes: 239 runs, 1,473 tests, 1,435 pass |
| `docs/overview.md:112` | 1,473 | not generated: no ledger entry |  | very run of this tree passes: 239 runs, 1,473 tests, 1,435 pass, none fail, |
| `docs/overview.md:112` | 1,435 | not generated: no ledger entry |  | his tree passes: 239 runs, 1,473 tests, 1,435 pass, none fail, 38 skipped,  |
| `docs/overview.md:112` | 38 | not generated: no ledger entry |  | ns, 1,473 tests, 1,435 pass, none fail, 38 skipped, on commit `e2efae78` |
| `docs/overview.md:112` | 73 | not generated: no ledger entry |  |  skipped, on commit `e2efae78`, and the 73 frozen tests of the fourth bl |
| `docs/overview.md:112` | 73 | not generated: no ledger entry |  | x modules, run again by the blind rule (73 pass) ([evidence] (../evidence |
| `docs/overview.md:112` | 238 | not generated: no ledger entry |  | _20261225/cut_off_first_attempts)); the 238 runs of the `test_all` plan a |
| `docs/overview.md:112` | 208 | not generated: no ledger entry |  | dence/ci_test_all_51777783606); earlier 208 runs on `1eecfff2`, [record] ( |
| `docs/overview.md:112` | 189 | not generated: no ledger entry |  | dence/regression_r3_8c316b21_20261224); 189 runs, [record] (../evidence/re |
| `docs/overview.md:112` | 1,182 | not generated: no ledger entry |  | /evidence/regression_src_8c316b21); v2: 1,182 tests, [record] (../evidence/r |
| `docs/overview.md:113` | 77 | marked | `sub_formal_mutants` |  / on the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in  |
| `docs/overview.md:113` | 77 | marked | `sub_formal_planted` | the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in the sc |
| `docs/overview.md:113` | 24 | not generated: no ledger entry |  | ts; on the whole chip it is checked for 24 half-clock steps from reset.< |
| `docs/overview.md:113` | 7 | marked | `sub_formal_scripts_pass` |  for 24 half-clock steps from reset.<br>7 of the eight end in PASS.<br> |
| `docs/overview.md:113` | 44 | marked | `sub_formal_coreiso_clocks` | ation, is bounded: no counterexample in 44 clocks and its reachability c |
| `docs/overview.md:113` | 38 | not generated: no ledger entry |  | s reachability control PASS (a trace of 38 clocks); its run stopped befo |
| `docs/overview.md:113` | 6 | marked | `sub_formal_coreiso_caught` | ted bugs were caught in a separate run, 6 of 6 ([evidence] (../evidence/ |
| `docs/overview.md:113` | 6 | not generated: no ledger entry |  | ugs were caught in a separate run, 6 of 6 ([evidence] (../evidence/forma |
| `docs/overview.md:113` | 13 | not generated: no ledger entry |  | 223)).<br>Hart isolation within a core (13 of 13 planted bugs) and the l |
| `docs/overview.md:113` | 13 | not generated: no ledger entry |  | <br>Hart isolation within a core (13 of 13 planted bugs) and the launche |
| `docs/overview.md:113` | 20 | not generated: no ledger entry |  | rence_8c316b21_20261225)).<br>The other 20 scripts of `formal/` were run |
| `docs/overview.md:113` | 17 | not generated: no ledger entry |  | der one registration and its additions: 17 pass as whole scripts; su, su |
| `docs/overview.md:114` | 51475500121 | not generated: no ledger entry |  | e precheck and the gate-level test (run 51475500121 with LibreLane 3.1.0; the sam |
| `docs/overview.md:114` | 3.1 | not generated: no ledger entry |  | el test (run 51475500121 with LibreLane 3.1.0; the same netlist routed di |
| `docs/overview.md:114` | 3.1 | not generated: no ledger entry |  | ssion_20261226)).<br>Locally (LibreLane 3.1.0rc1, the PDK of the official |
| `docs/overview.md:115` | 9,388 | not generated: no ledger entry |  | ost hiding its timing under a seal, all 9,388 true seals fit within 50 ns a |
| `docs/overview.md:115` | 50 | not generated: no ledger entry |  | a seal, all 9,388 true seals fit within 50 ns and all 612 false ones wer |
| `docs/overview.md:115` | 612 | not generated: no ledger entry |  | 388 true seals fit within 50 ns and all 612 false ones were noticed ([evi |
| `docs/overview.md:115` | 4,657 | not generated: no ledger entry |  | d run near the rise of the host's clock 4,657 of 4,657 and 343 of 343, with |
| `docs/overview.md:115` | 4,657 | not generated: no ledger entry |  | r the rise of the host's clock 4,657 of 4,657 and 343 of 343, with a wider  |
| `docs/overview.md:115` | 343 | not generated: no ledger entry |  |  of the host's clock 4,657 of 4,657 and 343 of 343, with a wider limit fo |
| `docs/overview.md:115` | 343 | not generated: no ledger entry |  |  host's clock 4,657 of 4,657 and 343 of 343, with a wider limit for the l |
| `docs/overview.md:115` | 47,522 | not generated: no ledger entry |  | _20261225/summary.md)).<br>Eight hours, 47,522 searches, none wrong ([eviden |
| `docs/overview.md:115` | 751 | not generated: no ledger entry |  | he launcher gave the same answers, with 751 words instead of 274 ([eviden |
| `docs/overview.md:115` | 274 | not generated: no ledger entry |  | same answers, with 751 words instead of 274 ([evidence] (../evidence/board |
| `docs/overview.md:115` | 72 | not generated: no ledger entry |  | d_ps_spi_v2_27f8cb46_20261225)), I2C at 72 SCL rates ([evidence] (../evid |
| `docs/overview.md:115` | 72 | not generated: no ledger entry |  | gainst an STM32G474's I2C controller at 72 settings, [evidence] (../evide |
| `docs/overview.md:115` | 72 | not generated: no ledger entry |  |  from the acknowledge bit alone, CAN at 72 settings: the read point, the |
| `docs/overview.md:116` | 55 | not generated: no ledger entry |  | C, acknowledge and edges by themselves: 55 settings, no error; 22 contro |
| `docs/overview.md:116` | 22 | not generated: no ledger entry |  | s by themselves: 55 settings, no error; 22 controls, each noticed ([evid |
| `docs/overview.md:116` | 14 | not generated: no ledger entry |  | audio unit of the same microcontroller: 14 settings, no error; 7 control |
| `docs/overview.md:116` | 7 | not generated: no ledger entry |  | microcontroller: 14 settings, no error; 7 controls, each noticed ([evid |
| `docs/overview.md:117` | 40 | not generated: no ledger entry |  |  same built-in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/ |
| `docs/overview.md:117` | 40 | not generated: no ledger entry |  | built-in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([ev |
| `docs/overview.md:117` | 125 | not generated: no ledger entry |  | in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([evidence] |
| `docs/overview.md:117` | 250 | not generated: no ledger entry |  | ers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([evidence] (../evidenc |
| `docs/overview.md:117` | 100 | not generated: no ledger entry |  | M firmware read and written over I2C at 100 and at 400 kHz, 256 of 256 by |
| `docs/overview.md:117` | 400 | not generated: no ledger entry |  | read and written over I2C at 100 and at 400 kHz, 256 of 256 bytes right e |
| `docs/overview.md:117` | 256 | not generated: no ledger entry |  | written over I2C at 100 and at 400 kHz, 256 of 256 bytes right each time  |
| `docs/overview.md:117` | 256 | not generated: no ledger entry |  |  over I2C at 100 and at 400 kHz, 256 of 256 bytes right each time ([evide |
| `docs/overview.md:117` | 132 | not generated: no ledger entry |  | the chip (a replay, bit `8ead8296`): of 132 rows (130 different ones) 131 |
| `docs/overview.md:117` | 130 | not generated: no ledger entry |  | a replay, bit `8ead8296`): of 132 rows (130 different ones) 131 PASS, and |
| `docs/overview.md:117` | 131 | not generated: no ledger entry |  | 296`): of 132 rows (130 different ones) 131 PASS, and the last passed whe |
| `docs/overview.md:117` | 2 | not generated: no ledger entry |  | rows for the functions new in v4 passed 2 of 2 runs after a first attem |
| `docs/overview.md:117` | 2 | not generated: no ledger entry |  | for the functions new in v4 passed 2 of 2 runs after a first attempt fa |
| `docs/overview.md:117` | 52 | not generated: no ledger entry |  | 296_20261223/summary.md)); eight hours, 52 cycles, `SOAK_END PASS`, two  |
| `docs/overview.md:117` | 3 | not generated: no ledger entry |  | test and the bring-up (bit `27f8cb46`): 3 of 3 rounds ([evidence] (../ev |
| `docs/overview.md:117` | 3 | not generated: no ledger entry |  | and the bring-up (bit `27f8cb46`): 3 of 3 rounds ([evidence] (../evidenc |
| `docs/overview.md:117` | 3 | not generated: no ledger entry |  | t `f5010159`): the PC found the chip in 3 of 3 runs and read 2,001 repo |
| `docs/overview.md:117` | 3 | not generated: no ledger entry |  | 010159`): the PC found the chip in 3 of 3 runs and read 2,001 reports i |
| `docs/overview.md:117` | 2,001 | not generated: no ledger entry |  |  found the chip in 3 of 3 runs and read 2,001 reports in each, none lost ([ |
| `docs/overview.md:118` | 134 | not generated: no ledger entry |  | 2 (bits `b9921653`, `278a2d1c`): of the 134 replay rows that passed on v1 |
| `docs/overview.md:118` | 130 | not generated: no ledger entry |  |  the 134 replay rows that passed on v1, 130 PASS at the first judgement;  |
| `docs/overview.md:118` | 55 | not generated: no ledger entry |  | SS at the first judgement; eight hours, 55 cycles; these runs against th |
| `docs/overview.md:118` | 0 | not generated: no ledger entry |  | AN controller, also with errors put in (0 of 28 steps differ), as regis |
| `docs/overview.md:118` | 28 | not generated: no ledger entry |  | ntroller, also with errors put in (0 of 28 steps differ), as registered, |
| `docs/overview.md:118` | 8 | not generated: no ledger entry |  | on the FPGA's own capture (ILA).<br>Its 8-hour run failed after 31 minu |
| `docs/overview.md:118` | 31 | not generated: no ledger entry |  | e (ILA).<br>Its 8-hour run failed after 31 minutes on one SWD read of an |
| `docs/overview.md:118` | 60 | not generated: no ledger entry |  | 32F446; repeated, those reads differ in 60 % of runs with the previous b |
| `docs/overview.md:125` | 50 | not generated: no ledger entry |  | IHP sg13cmos5l, Tiny Tapeout 8x4 tiles, 50 MHz / / Execution / 4 harts i |
| `docs/overview.md:126` | 4 | not generated: no ledger entry |  | / Execution / 4 harts in 2 cores, one instruc |
| `docs/overview.md:126` | 2 | not generated: no ledger entry |  | / Execution / 4 harts in 2 cores, one instruction per ha |
| `docs/overview.md:126` | 40 | not generated: no ledger entry |  | 2 cores, one instruction per hart every 40 ns (one *tick* = 2 clocks) /  |
| `docs/overview.md:126` | 2 | not generated: no ledger entry |  | tion per hart every 40 ns (one *tick* = 2 clocks) / / Memories (5 SRAM  |
| `docs/overview.md:127` | 5 | not generated: no ledger entry |  | / Memories (5 SRAM macros) / per core: prog |
| `docs/overview.md:127` | 1024 | ledger mention (derived) | `prog_words_i5b` | ies (5 SRAM macros) / per core: program 1024 x 16 bit and a shared SRAM of |
| `docs/overview.md:127` | 16 | not generated: no ledger entry |  | SRAM macros) / per core: program 1024 x 16 bit and a shared SRAM of 1 KB |
| `docs/overview.md:127` | 1 | not generated: no ledger entry |  | gram 1024 x 16 bit and a shared SRAM of 1 KB (128 bytes of it the data  |
| `docs/overview.md:127` | 128 | not generated: ledger `in_repo` | `data_memory_bytes` | 024 x 16 bit and a shared SRAM of 1 KB (128 bytes of it the data memory); |
| `docs/overview.md:127` | 512 | ledger mention (derived) | `capture_deep_entries` | the data memory); one capture memory of 512 entries; core 0's shared SRAM |
| `docs/overview.md:127` | 0 | not generated: no ledger entry |  | one capture memory of 512 entries; core 0's shared SRAM also holds the  |
| `docs/overview.md:127` | 128 | not generated: ledger `in_repo` | `frame_buffer_bytes` | es; core 0's shared SRAM also holds the 128-byte frame buffer / / Firmwar |
| `docs/overview.md:128` | 183 | marked | `fw_files` | / Firmware / 183 files: 169 hand-written, 14 g |
| `docs/overview.md:128` | 169 | marked | `fw_hand_written` | / Firmware / 183 files: 169 hand-written, 14 generated fr |
| `docs/overview.md:128` | 14 | marked | `fw_generated` | Firmware / 183 files: 169 hand-written, 14 generated from tables; the la |
| `docs/overview.md:128` | 833 | marked | `fw_largest_words` | generated from tables; the largest uses 833 words / / Fastest in firmware |
| `docs/overview.md:129` | 3.125 | not generated: no ledger entry |  | / Fastest in firmware / UART 3.125 Mbaud full duplex, SPI master |
| `docs/overview.md:129` | 3.125 | not generated: no ledger entry |  | ART 3.125 Mbaud full duplex, SPI master 3.125 MHz, I2C target 1 MHz (with c |
| `docs/overview.md:129` | 1 | not generated: no ledger entry |  | uplex, SPI master 3.125 MHz, I2C target 1 MHz (with clock stretching) / |
| `docs/submission.md:9` | 183 | marked | `fw_files` | , I2C, CAN, USB, SWD and many more from 183 firmware files. - **Four smal |
| `docs/submission.md:11` | 40 | not generated: no ledger entry |  |  Each runs one instruction every 40 ns; one instruction can drive |
| `docs/submission.md:15` | 20 | not generated: no ledger entry |  | re or after the clock edge, in steps of 20 ns. \ So it finds the earli |
| `docs/submission.md:24` | 1 | not generated: no ledger entry |  | ### 1. From a device's place the ch |
| `docs/submission.md:34` | 10,000 | not generated: no ledger entry |  | troller with our firmware, over wires / 10,000 trials with hidden timing / B |
| `docs/submission.md:34` | 9388 | marked | `ka_true_fit` | printed a SHA-256 hash of it.<br>In all 9388 trials with a true hash, both |
| `docs/submission.md:34` | 50 | not generated: no ledger entry |  | with a true hash, both ends were within 50 ns of the place that the hidd |
| `docs/submission.md:34` | 612 | marked | `ka_false_noticed` | ce that the hidden numbers give.<br>All 612 hashes of false numbers were  |
| `docs/submission.md:35` | 5,000 | not generated: no ledger entry |  | ame, reads near the rise of the clock / 5,000 trials with hidden timing / A |
| `docs/submission.md:35` | 4,657 | not generated: no ledger entry |  | / 5,000 trials with hidden timing / All 4,657 trials with true numbers fitt |
| `docs/submission.md:35` | 50 | not generated: no ledger entry |  | ue numbers fitted: the early end within 50 ns, the late end within 90 ns |
| `docs/submission.md:35` | 90 | not generated: no ledger entry |  | y end within 50 ns, the late end within 90 ns.<br>All 343 false ones wer |
| `docs/submission.md:35` | 343 | not generated: no ledger entry |  | 0 ns, the late end within 90 ns.<br>All 343 false ones were noticed ([evi |
| `docs/submission.md:36` | 2 | not generated: no ledger entry |  | / **SPI**, the Zynq's controller / 2 clock speeds / Both ends with |
| `docs/submission.md:36` | 20 | not generated: no ledger entry |  | ler / 2 clock speeds / Both ends within 20 ns of the host's own sweep ([ |
| `docs/submission.md:37` | 3 | not generated: no ledger entry |  | 474, its driver unchanged, over wires / 3 clock speeds: 0.664, 1.328 an |
| `docs/submission.md:37` | 0.664 | not generated: no ledger entry |  | unchanged, over wires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The dr |
| `docs/submission.md:37` | 1.328 | not generated: no ledger entry |  | ed, over wires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The driver re |
| `docs/submission.md:37` | 2.656 | not generated: no ledger entry |  | ires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The driver reads a bloc |
| `docs/submission.md:37` | 20 | not generated: no ledger entry |  | e the chip found both ends, each within 20 ns of the end that our own ho |
| `docs/submission.md:38` | 21 | not generated: no ledger entry |  | d OpenOCD, both unchanged, over wires / 21 of 21 searches at two clocks: |
| `docs/submission.md:38` | 21 | not generated: no ledger entry |  | OCD, both unchanged, over wires / 21 of 21 searches at two clocks: 1.14  |
| `docs/submission.md:38` | 1.14 | not generated: no ledger entry |  | ires / 21 of 21 searches at two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MH |
| `docs/submission.md:38` | 1.70 | not generated: no ledger entry |  | 21 searches at two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MHz our ordinar |
| `docs/submission.md:38` | 1.70 | not generated: no ledger entry |  |  two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MHz our ordinary program is t |
| `docs/submission.md:38` | 0 | ledger mention (derived) | `dap_jfind_before` | nary program is too late for the probe: 0 of 100 starts of OpenOCD were |
| `docs/submission.md:38` | 100 | not generated: no ledger entry |  | program is too late for the probe: 0 of 100 starts of OpenOCD were right. |
| `docs/submission.md:38` | 40 | not generated: no ledger entry |  |  right.<br>The chip then moved its data 40 ns earlier at each start.<br> |
| `docs/submission.md:38` | 100 | ledger mention (derived) | `dap_jfind_after` | his alone the chip found both ends, and 100 of 100 starts were right ([ev |
| `docs/submission.md:38` | 100 | not generated: no ledger entry |  | ne the chip found both ends, and 100 of 100 starts were right ([evidence] |
| `docs/submission.md:39` | 300 | ledger mention (derived) | `dap_find_searches` | d OpenOCD, both unchanged, over wires / 300 searches at 3 clock speeds: 0 |
| `docs/submission.md:39` | 3 | not generated: no ledger entry |  | unchanged, over wires / 300 searches at 3 clock speeds: 0.28, 0.53 and  |
| `docs/submission.md:39` | 0.28 | not generated: no ledger entry |  | wires / 300 searches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD  |
| `docs/submission.md:39` | 0.53 | not generated: no ledger entry |  | / 300 searches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD asks a |
| `docs/submission.md:39` | 0.82 | not generated: no ledger entry |  | rches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD asks again afte |
| `docs/submission.md:39` | 59 | ledger mention (derived) | `dap_find_worst_ns` |  alone the chip found both ends, within 59 ns of the two moments at whic |
| `docs/submission.md:40` | 7,200 | not generated: no ledger entry |  | / **I2C**, the Zynq's controller / 7,200 searches at 72 clock speeds,  |
| `docs/submission.md:40` | 72 | not generated: no ledger entry |  | e Zynq's controller / 7,200 searches at 72 clock speeds, 101 to 379 kHz  |
| `docs/submission.md:40` | 101 | not generated: no ledger entry |  | er / 7,200 searches at 72 clock speeds, 101 to 379 kHz / The early end, w |
| `docs/submission.md:40` | 379 | not generated: no ledger entry |  | 200 searches at 72 clock speeds, 101 to 379 kHz / The early end, which te |
| `docs/submission.md:40` | 20 | not generated: no ledger entry |  | ch tells the moment of the read, within 20 ns of the host's own sweep ea |
| `docs/submission.md:41` | 2,880 | not generated: no ledger entry |  | ontroller of an STM32G474, over wires / 2,880 searches at 72 settings, 115  |
| `docs/submission.md:41` | 72 | not generated: no ledger entry |  | M32G474, over wires / 2,880 searches at 72 settings, 115 to 355 kHz / Bo |
| `docs/submission.md:41` | 115 | not generated: no ledger entry |  |  wires / 2,880 searches at 72 settings, 115 to 355 kHz / Both ends within |
| `docs/submission.md:41` | 355 | not generated: no ledger entry |  | / 2,880 searches at 72 settings, 115 to 355 kHz / Both ends within 40 ns  |
| `docs/submission.md:41` | 40 | not generated: no ledger entry |  | ings, 115 to 355 kHz / Both ends within 40 ns of the host's own sweep, w |
| `docs/submission.md:42` | 7,200 | not generated: no ledger entry |  | troller, with no program on that side / 7,200 searches at 72 settings, 103  |
| `docs/submission.md:42` | 72 | not generated: no ledger entry |  | rogram on that side / 7,200 searches at 72 settings, 103 to 335 kbit/s / |
| `docs/submission.md:42` | 103 | not generated: no ledger entry |  | t side / 7,200 searches at 72 settings, 103 to 335 kbit/s / The same idea |
| `docs/submission.md:42` | 335 | not generated: no ledger entry |  | / 7,200 searches at 72 settings, 103 to 335 kbit/s / The same idea with a |
| `docs/submission.md:42` | 56 | not generated: no ledger entry |  |  it found the moment of the read within 56 ns of the one set in the cont |
| `docs/submission.md:43` | 320 | not generated: no ledger entry |  | H converter that is on the FPGA board / 320 reads at 8 settings; the conv |
| `docs/submission.md:43` | 8 | not generated: no ledger entry |  | hat is on the FPGA board / 320 reads at 8 settings; the converter in a  |
| `docs/submission.md:43` | 20 | not generated: no ledger entry |  |  One low pulse, made longer in steps of 20 ns, shows each read: the retu |
| `docs/submission.md:43` | 0 | not generated: no ledger entry |  | ws each read: the returned byte gains a 0 bit.<br>Both ends of all 320  |
| `docs/submission.md:43` | 320 | not generated: no ledger entry |  | byte gains a 0 bit.<br>Both ends of all 320 reads were within 40 ns of th |
| `docs/submission.md:43` | 40 | not generated: no ledger entry |  | >Both ends of all 320 reads were within 40 ns of the place that the manu |
| `docs/submission.md:43` | 40 | not generated: no ledger entry |  | he manual gives.<br>The converter reads 40 % into the bit; its data shee |
| `docs/submission.md:46` | 5.5 | not generated: no ledger entry |  | ver the same wires this was right up to 5.5 MHz. \ A program that waits |
| `docs/submission.md:47` | 1.125 | not generated: no ledger entry |  | aits for the clock edge was right up to 1.125 MHz, one that answers half a  |
| `docs/submission.md:47` | 3 | not generated: no ledger entry |  | one that answers half a bit early up to 3 MHz, and the chip's shifter,  |
| `docs/submission.md:47` | 4.5 | not generated: no ledger entry |  | hip's shifter, used the same way, up to 4.5 MHz ([evidence] (../evidence/b |
| `docs/submission.md:51` | 127 | not generated: no ledger entry |  |  the chip can move its reply by at most 127 steps (2.54 us). \ The late |
| `docs/submission.md:51` | 2.54 | not generated: no ledger entry |  | an move its reply by at most 127 steps (2.54 us). \ The late end lies be |
| `docs/submission.md:56` | 2 | not generated: no ledger entry |  | ### 2. A new protocol is a new prog |
| `docs/submission.md:58` | 14 | marked | `heldout_drawn_r3_r4` | nd then a draw by lot picked protocols, 14 in all. \ All were written  |
| `docs/submission.md:63` | 14 | not generated: no ledger entry |  | - Five of the 14 also ran over real wires, aga |
| `docs/submission.md:64` | 60 | not generated: no ledger entry |  | - From a list that is not ours, the 60 decoders of sigrok that read  |
| `docs/submission.md:64` | 48 | not generated: no ledger entry |  | ers of sigrok that read wires directly, 48 read what the chip sends ([th |
| `docs/submission.md:64` | 60 | not generated: no ledger entry |  | ctly, 48 read what the chip sends ([the 60 decoders] (../heldout/sigrok_l |
| `docs/submission.md:65` | 48 | not generated: no ledger entry |  | - Seven of these 48 do not run at the protocol's  |
| `docs/submission.md:66` | 12 | not generated: no ledger entry |  | ote them down: with firmware alone, all 12 pass all their tests, and eig |
| `docs/submission.md:67` | 120 | not generated: no ledger entry |  | ive faster ones, with bits or clocks of 120 to 340 ns, came from a later  |
| `docs/submission.md:67` | 340 | not generated: no ledger entry |  | ter ones, with bits or clocks of 120 to 340 ns, came from a later draw of |
| `docs/submission.md:69` | 14 | not generated: no ledger entry |  |  The tests noticed 14 of 15 mistakes planted in the |
| `docs/submission.md:69` | 15 | not generated: no ledger entry |  |  The tests noticed 14 of 15 mistakes planted in the progr |
| `docs/submission.md:76` | 3 | not generated: no ledger entry |  | ### 3. An edge lands where the firm |
| `docs/submission.md:83` | 4 | not generated: no ledger entry |  | ### 4. No hart can change another o |
| `docs/submission.md:87` | 137 | marked | `sb_settings` |  In 137 settings of the host no edge  |
| `docs/submission.md:89` | 63 | marked | `nonint_controls` | - To test the proof, 63 errors were planted, one at a |
| `docs/submission.md:90` | 44 | not generated: no ledger entry |  |  In 44 the circuit was changed. \  |
| `docs/submission.md:91` | 19 | not generated: no ledger entry |  |  In the other 19 the circuit stayed as it was, |
| `docs/submission.md:92` | 63 | not generated: no ledger entry |  |  It found all 63 ([record] (../evidence/noninte |
| `docs/submission.md:94` | 5 | not generated: no ledger entry |  | ### 5. Delay lines give steps of ab |
| `docs/submission.md:98` | 6 | not generated: no ledger entry |  | ### 6. The layout passes the Tiny T |
| `docs/submission.md:100` | 10 | not generated: no ledger entry |  |  is entered: every job passed, precheck 10 of 10, gate-level test 19 of  |
| `docs/submission.md:100` | 10 | not generated: no ledger entry |  | tered: every job passed, precheck 10 of 10, gate-level test 19 of 19 ([r |
| `docs/submission.md:100` | 19 | not generated: no ledger entry |  | sed, precheck 10 of 10, gate-level test 19 of 19 ([runs] (../evidence/off |
| `docs/submission.md:100` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19 ([runs] (../evidence/official_ |
| `docs/submission.md:103` | 7 | not generated: no ledger entry |  | ### 7. The hardened netlist behaves |
| `docs/submission.md:106` | 15 | not generated: no ledger entry |  | - To test it, 15 errors were planted. \ The  |
| `docs/submission.md:107` | 12 | not generated: no ledger entry |  |  The proof found 12 in its time limit, and a repl |
| `docs/submission.md:107` | 3 | not generated: no ledger entry |  | play of recorded inputs shows the other 3 ([record] (../evidence/gl_equi |
| `docs/submission.md:109` | 8 | not generated: no ledger entry |  | ### 8. The design runs on an FPGA a |
| `docs/submission.md:109` | 50 | not generated: no ledger entry |  | ### 8. The design runs on an FPGA at 50 MHz - The inputs of 130 simu |
| `docs/submission.md:111` | 130 | not generated: no ledger entry |  | - The inputs of 130 simulated tests were played i |
| `docs/submission.md:112` | 94 | not generated: no ledger entry |  |  For 94 of them an outside decoder re |
| `docs/submission.md:113` | 36 | not generated: no ledger entry |  |  For the other 36, no edge of the outputs was m |
| `docs/submission.md:114` | 50 | not generated: no ledger entry |  | - Of 50 more tests, 45 gave the simul |
| `docs/submission.md:114` | 45 | not generated: no ledger entry |  | - Of 50 more tests, 45 gave the simulated outputs in |
| `docs/submission.md:115` | 5 | not generated: no ledger entry |  |  In the other 5 both sides drive one pin at o |
| `docs/submission.md:116` | 130 | not generated: no ledger entry |  | - Of the 130 tests of the 12 protocols tha |
| `docs/submission.md:116` | 12 | not generated: no ledger entry |  | - Of the 130 tests of the 12 protocols that did not exist, |
| `docs/submission.md:116` | 121 | ledger mention (derived) | `invented_board_same` | of the 12 protocols that did not exist, 121 gave the simulated outputs in |
| `docs/submission.md:117` | 9 | not generated: no ledger entry |  |  The other 9, of `inv_cb`, `inv_dp`, `inv_ |
| `docs/submission.md:118` | 46 | not generated: no ledger entry |  | - Of the 46 tests of the five faster ones |
| `docs/submission.md:118` | 39 | ledger mention (derived) | `invented_fast_board_same` | f the 46 tests of the five faster ones, 39 gave the simulated outputs in |
| `docs/submission.md:121` | 55 | not generated: no ledger entry |  |  In 55 settings the units found no e |
| `docs/submission.md:122` | 22 | not generated: no ledger entry |  |  In 22 more runs something was wrong |
| `docs/submission.md:123` | 5,636,096 | not generated: no ledger entry |  | : a USB serial converter, through which 5,636,096 bytes went with none wrong, a |
| `docs/submission.md:124` | 8 | not generated: no ledger entry |  | - In an 8-hour run the FPGA passed 52 r |
| `docs/submission.md:124` | 52 | not generated: no ledger entry |  | - In an 8-hour run the FPGA passed 52 rounds of its board tests, wi |
| `docs/submission.md:127` | 14 | not generated: no ledger entry |  |  In 14 settings nothing was wrong: a |
| `docs/submission.md:127` | 20,000 | not generated: no ledger entry |  |  In 14 settings nothing was wrong: all 20,000 SWO packets arrived right, an |
| `docs/submission.md:127` | 694,690 | not generated: no ledger entry |  |  packets arrived right, and none of the 694,690 I2S frames checked was wrong. |
| `docs/submission.md:128` | 7 | not generated: no ledger entry |  |  In 7 more runs something was wrong |
| `docs/submission.md:130` | 9 | not generated: no ledger entry |  | ### 9. Each instruction does what t |
| `docs/submission.md:132` | 65,536 | not generated: no ledger entry |  | - Proved for each of the 65,536 instruction words, on both ha |
| `docs/submission.md:135` | 1 | not generated: no ledger entry |  | ese units then do is outside it; claims 1, 2, 3 and 8 test them. - To t |
| `docs/submission.md:135` | 2 | not generated: no ledger entry |  |  units then do is outside it; claims 1, 2, 3 and 8 test them. - To test |
| `docs/submission.md:135` | 3 | not generated: no ledger entry |  | its then do is outside it; claims 1, 2, 3 and 8 test them. - To test th |
| `docs/submission.md:136` | 195 | not generated: no ledger entry |  | - To test the proof, 195 circuits were changed, one ch |
| `docs/submission.md:136` | 190 | not generated: no ledger entry |  | one change at a time; the proof noticed 190; 5 change nothing that a prog |
| `docs/submission.md:136` | 5 | not generated: no ledger entry |  | hange at a time; the proof noticed 190; 5 change nothing that a program |
| `docs/submission.md:137` | 34 | not generated: no ledger entry |  | - The author had to choose in 34 places that the manual left o |
| `docs/submission.md:143` | 10,000 | not generated: no ledger entry |  |  and the first command below counts the 10,000 trials of claim 1 again. \ It |
| `docs/submission.md:156` | 477 | marked | `sub_controls_caught` | he tests notice a mistake?** We planted 477 errors, one at a time, in cop |
| `docs/submission.md:157` | 477 | not generated: no ledger entry |  | he test that has to find it, and in all 477 cases it did ([evidence] (../e |
| `docs/submission_details.md:17` | 50 | not generated: no ledger entry |  | ormal, every input), **board** (FPGA at 50 MHz), **gate level** (simulat |
| `docs/submission_details.md:21` | 14 | not generated: no ledger entry |  | col is a new program, not new hardware: 14 protocols, drawn by lot from  |
| `docs/submission_details.md:21` | 28 | not generated: no ledger entry |  | cols, drawn by lot from our own list of 28 candidates after the RTL was  |
| `docs/submission_details.md:21` | 8 | not generated: no ledger entry |  | 28 candidates after the RTL was frozen (8 at first, later 6 of the 20 t |
| `docs/submission_details.md:21` | 6 | not generated: no ledger entry |  | r the RTL was frozen (8 at first, later 6 of the 20 that were left), we |
| `docs/submission_details.md:21` | 20 | ledger mention (derived) | `heldout_candidates_r4` |  was frozen (8 at first, later 6 of the 20 that were left), were all wri |
| `docs/submission_details.md:21` | 60 | not generated: no ledger entry |  | through errors in the firmware). Of the 60 wire-level decoders of sigrok |
| `docs/submission_details.md:21` | 48 | not generated: no ledger entry |  | ers of sigrok, a list that is not ours, 48 read what the chip sends ([al |
| `docs/submission_details.md:21` | 60 | not generated: no ledger entry |  | ours, 48 read what the chip sends ([all 60] (../heldout/sigrok_list/READM |
| `docs/submission_details.md:21` | 12 | not generated: no ledger entry |  | ote them down: with firmware alone, all 12 pass all their tests ([all tw |
| `docs/submission_details.md:21` | 110 | not generated: no ledger entry |  | invented/README.md)). Before the draws, 110 firmware files were added wit |
| `docs/submission_details.md:21` | 110 | not generated: no ledger entry |  | .v` unchanged / RTL simulation; for the 110 files, history / the draws: v |
| `docs/submission_details.md:21` | 110 | not generated: no ledger entry |  | nd v2, and again the RTL in `src/`; the 110 files: the 512-word design /  |
| `docs/submission_details.md:21` | 512 | not generated: no ledger entry |  | n the RTL in `src/`; the 110 files: the 512-word design / [flexibility.md |
| `docs/submission_details.md:22` | 1,064 | not generated: no ledger entry |  |  check the edges against the clock, and 1,064 of the 1,364 test declaration |
| `docs/submission_details.md:22` | 1,364 | not generated: no ledger entry |  | ges against the clock, and 1,064 of the 1,364 test declarations (`@cocotb.t |
| `docs/submission_details.md:22` | 1,473 | not generated: no ledger entry |  | nd (a count of declarations, not of the 1,473 tests of the regression) ([th |
| `docs/submission_details.md:22` | 19 | not generated: no ledger entry |  | ines / `cd test && make -B` (`test.py`, 19 tests); [overview, why the ti |
| `docs/submission_details.md:23` | 63 | marked | `nonint_controls` | t a depth bound in all four directions, 63 of 63 controls caught ([evide |
| `docs/submission_details.md:23` | 63 | not generated: no ledger entry |  | pth bound in all four directions, 63 of 63 controls caught ([evidence] (. |
| `docs/submission_details.md:23` | 1 | not generated: no ledger entry |  | 6b21_20261225)); an older proof of hart 1 to hart 0, also without a dep |
| `docs/submission_details.md:23` | 0 | not generated: no ledger entry |  | 225)); an older proof of hart 1 to hart 0, also without a depth bound ( |
| `docs/submission_details.md:23` | 13 | marked | `int6_iso_caught` | ut a depth bound (k-induction and PDR), 13 of 13 planted bugs caught; th |
| `docs/submission_details.md:23` | 13 | not generated: no ledger entry |  | epth bound (k-induction and PDR), 13 of 13 planted bugs caught; the powe |
| `docs/submission_details.md:23` | 36 | marked | `int6_por_caught` | caught; the power-on proof of the chip (36 of 36 planted bugs) beside it |
| `docs/submission_details.md:23` | 36 | not generated: no ledger entry |  | ; the power-on proof of the chip (36 of 36 planted bugs) beside it / the |
| `docs/submission_details.md:23` | 13 | not generated: no ledger entry |  | t / the isolation on the RTL in `src/`, 13 of 13, between the two harts  |
| `docs/submission_details.md:23` | 13 | not generated: no ledger entry |  | e isolation on the RTL in `src/`, 13 of 13, between the two harts of one |
| `docs/submission_details.md:23` | 35 | not generated: no ledger entry |  | 51925`) and again on the RTL in `src/`, 35 of 35 planted bugs ([evidence |
| `docs/submission_details.md:23` | 35 | not generated: no ledger entry |  | ) and again on the RTL in `src/`, 35 of 35 planted bugs ([evidence] (../e |
| `docs/submission_details.md:23` | 35 | not generated: no ledger entry |  | evidence/formal_src_8c316b21_20261223); 35 of 35 on v2 too) / `formal/ru |
| `docs/submission_details.md:23` | 35 | not generated: no ledger entry |  | ce/formal_src_8c316b21_20261223); 35 of 35 on v2 too) / `formal/run_form |
| `docs/submission_details.md:24` | 4 | not generated: no ledger entry |  | linx AXI Quad SPI under Linux, steps of 4 clocks, pass range as predict |
| `docs/submission_details.md:24` | 1.125 | not generated: no ledger entry |  | he PC choosing the offset (one clock at 1.125 MHz, 4 at 562.5 kHz) and the  |
| `docs/submission_details.md:24` | 4 | not generated: no ledger entry |  | ing the offset (one clock at 1.125 MHz, 4 at 562.5 kHz) and the chip ch |
| `docs/submission_details.md:24` | 562.5 | not generated: no ledger entry |  | he offset (one clock at 1.125 MHz, 4 at 562.5 kHz) and the chip choosing it |
| `docs/submission_details.md:24` | 4 | not generated: no ledger entry |  | ost's plain write-back of what it read (4-clock steps, then one-clock s |
| `docs/submission_details.md:24` | 1.125 | not generated: no ledger entry |  | en one-clock steps across both ends: at 1.125 MHz the same ends as the PC's |
| `docs/submission_details.md:24` | 20 | marked | `k3b_br6_hi` | s as the PC's one-clock sweep, -22 and +20), each as predicted in files  |
| `docs/submission_details.md:24` | 44 | not generated: no ledger entry |  |  G6's second registration was committed 44 s after its run and rests on  |
| `docs/submission_details.md:24` | 256 | not generated: no ledger entry |  |  each evidence summary) / an older RTL (256-word program memory); `333edc |
| `docs/submission_details.md:24` | 5 | not generated: no ledger entry |  | n): `AUTO2_JUDGE DIFFERS`, the late end 5 to 6 clocks earlier than the  |
| `docs/submission_details.md:24` | 6 | not generated: no ledger entry |  | AUTO2_JUDGE DIFFERS`, the late end 5 to 6 clocks earlier than the predi |
| `docs/submission_details.md:24` | 100 | not generated: no ledger entry |  | 2C against its built-in I2C controller, 100 searches at each of 72 SCL ra |
| `docs/submission_details.md:24` | 72 | not generated: no ledger entry |  | I2C controller, 100 searches at each of 72 SCL rates from 101 to 379 kHz |
| `docs/submission_details.md:24` | 101 | not generated: no ledger entry |  | 0 searches at each of 72 SCL rates from 101 to 379 kHz, every end within  |
| `docs/submission_details.md:24` | 379 | not generated: no ledger entry |  | hes at each of 72 SCL rates from 101 to 379 kHz, every end within one clo |
| `docs/submission_details.md:24` | 72 | not generated: no ledger entry |  |  of an STM32G474 under our own program, 72 settings from 115 to 355 kHz: |
| `docs/submission_details.md:24` | 115 | not generated: no ledger entry |  | under our own program, 72 settings from 115 to 355 kHz: in 2,863 of 2,880 |
| `docs/submission_details.md:24` | 355 | not generated: no ledger entry |  | ur own program, 72 settings from 115 to 355 kHz: in 2,863 of 2,880 search |
| `docs/submission_details.md:24` | 2,863 | not generated: no ledger entry |  | am, 72 settings from 115 to 355 kHz: in 2,863 of 2,880 searches the ends we |
| `docs/submission_details.md:24` | 2,880 | not generated: no ledger entry |  | ttings from 115 to 355 kHz: in 2,863 of 2,880 searches the ends were within |
| `docs/submission_details.md:24` | 17 | not generated: no ledger entry |  |  the host's own sweep, and in the other 17 within two ([evidence] (../evi |
| `docs/submission_details.md:24` | 100 | not generated: no ledger entry |  | N controller reads the acknowledge bit, 100 searches at each of 72 settin |
| `docs/submission_details.md:24` | 72 | not generated: no ledger entry |  | cknowledge bit, 100 searches at each of 72 settings from 103 to 335 kbit |
| `docs/submission_details.md:24` | 103 | not generated: no ledger entry |  | 00 searches at each of 72 settings from 103 to 335 kbit/s, every answer w |
| `docs/submission_details.md:24` | 335 | not generated: no ledger entry |  | ches at each of 72 settings from 103 to 335 kbit/s, every answer within 5 |
| `docs/submission_details.md:24` | 56 | not generated: no ledger entry |  |  103 to 335 kbit/s, every answer within 56 ns of the value from the cont |
| `docs/submission_details.md:25` | 0.51 | ledger mention (derived) | `fin_sdf_tap_fast_min_ns` | test_dly` pass in each corner, a tap is 0.51 to 1.25 ns over three corners |
| `docs/submission_details.md:25` | 1.25 | ledger mention (derived) | `fin_sdf_tap_slow_max_ns` | ` pass in each corner, a tap is 0.51 to 1.25 ns over three corners (mean p |
| `docs/submission_details.md:26` | 0.400 | ledger mention (derived) | `fin_sdf_usbpb_fast_next_ns` | tighter bound**; fast PASS (consecutive 0.400 ns), typ PASS (0.584 ns), slo |
| `docs/submission_details.md:26` | 0.584 | ledger mention (derived) | `fin_sdf_usbpb_typ_next_ns` |  PASS (consecutive 0.400 ns), typ PASS (0.584 ns), slow **FAIL**: 1.220 ns  |
| `docs/submission_details.md:26` | 1.220 | ledger mention (derived) | `fin_sdf_usbpb_slow_next_ns` | s), typ PASS (0.584 ns), slow **FAIL**: 1.220 ns and 1.040 ns (consecutive, |
| `docs/submission_details.md:26` | 1.040 | ledger mention (derived) | `fin_sdf_usbpb_slow_paired_ns` | (0.584 ns), slow **FAIL**: 1.220 ns and 1.040 ns (consecutive, paired), abo |
| `docs/submission_details.md:26` | 1.0 | ledger mention (derived) | `fin_sdf_usbpb_bound_ns` |  paired), above the test's own bound of 1.0 ns, inside TDJ1 3.5 ns and TD |
| `docs/submission_details.md:26` | 3.5 | not generated: no ledger entry |  | test's own bound of 1.0 ns, inside TDJ1 3.5 ns and TDJ2 4 ns ([evidence] ( |
| `docs/submission_details.md:26` | 4 | not generated: no ledger entry |  |  of 1.0 ns, inside TDJ1 3.5 ns and TDJ2 4 ns ([evidence] (../evidence/sd |
| `docs/submission_details.md:26` | 1.288 | not generated: no ledger entry |  | vidence/sdf_tap_4ea9936d_20261224); v2: 1.288 and 1.138 ns); cause: a slow- |
| `docs/submission_details.md:26` | 1.138 | not generated: no ledger entry |  | f_tap_4ea9936d_20261224); v2: 1.288 and 1.138 ns); cause: a slow-corner tap |
| `docs/submission_details.md:26` | 1.17 | not generated: no ledger entry |  |  a slow-corner tap of the output lines (1.17 to 1.29 ns) is longer than th |
| `docs/submission_details.md:26` | 1.29 | not generated: no ledger entry |  | corner tap of the output lines (1.17 to 1.29 ns) is longer than the bound, |
| `docs/submission_details.md:26` | 3 | not generated: no ledger entry |  | 9 ns) is longer than the bound, and the 3 and 5 taps the firmware picks |
| `docs/submission_details.md:26` | 5 | not generated: no ledger entry |  | is longer than the bound, and the 3 and 5 taps the firmware picks with  |
| `docs/submission_details.md:26` | 15 | not generated: no ledger entry |  | nd 5 taps the firmware picks with `cal` 15 err in opposite directions; n |
| `docs/submission_details.md:26` | 13 | marked | `int6_usb_caught` | delay select `tsel` of the fine edges), 13 of 13 planted bugs caught; it |
| `docs/submission_details.md:26` | 13 | not generated: no ledger entry |  | select `tsel` of the fine edges), 13 of 13 planted bugs caught; it says  |
| `docs/submission_details.md:27` | 51475500121 | not generated: no ledger entry |  | e RTL in `src/`: the official flow (run 51475500121: precheck 10 of 10, gate-leve |
| `docs/submission_details.md:27` | 10 | not generated: no ledger entry |  | fficial flow (run 51475500121: precheck 10 of 10, gate-level test 19 of  |
| `docs/submission_details.md:27` | 10 | not generated: no ledger entry |  | l flow (run 51475500121: precheck 10 of 10, gate-level test 19 of 19, se |
| `docs/submission_details.md:27` | 19 | not generated: no ledger entry |  | 121: precheck 10 of 10, gate-level test 19 of 19, setup 1.634 ns slow, h |
| `docs/submission_details.md:27` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19, setup 1.634 ns slow, hold 0. |
| `docs/submission_details.md:27` | 1.634 | not generated: no ledger entry |  |  of 10, gate-level test 19 of 19, setup 1.634 ns slow, hold 0.078 ns fast,  |
| `docs/submission_details.md:27` | 0.078 | not generated: no ledger entry |  | est 19 of 19, setup 1.634 ns slow, hold 0.078 ns fast, [evidence] (../eviden |
| `docs/submission_details.md:27` | 1.674 | ledger mention (derived) | `fin_setup_ws_ns` | )), and locally its final layout (setup 1.674 ns slow, hold 0.079 ns fast,  |
| `docs/submission_details.md:27` | 0.079 | ledger mention (derived) | `fin_hold_ws_ns` | final layout (setup 1.674 ns slow, hold 0.079 ns fast, no timing violation, |
| `docs/submission_details.md:27` | 44564070634 | marked | `int8_off_run_id` |  for `333edc3a`, the official flow (run 44564070634: precheck 10 of 10, gate-leve |
| `docs/submission_details.md:27` | 10 | marked | `int8_off_precheck` | fficial flow (run 44564070634: precheck 10 of 10, gate-level test 19 of  |
| `docs/submission_details.md:27` | 10 | not generated: no ledger entry |  | l flow (run 44564070634: precheck 10 of 10, gate-level test 19 of 19) an |
| `docs/submission_details.md:27` | 19 | marked | `int8_off_gl_pass` | 634: precheck 10 of 10, gate-level test 19 of 19) and a local run (setup |
| `docs/submission_details.md:27` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19) and a local run (setup 2.020 |
| `docs/submission_details.md:27` | 2.020 | marked | `int8_tdr_setup_ns` | l test 19 of 19) and a local run (setup 2.020 ns slow, hold 0.037 ns fast,  |
| `docs/submission_details.md:27` | 0.037 | marked | `int8_tdr_hold_ns` |  a local run (setup 2.020 ns slow, hold 0.037 ns fast, no violation; `tools |
| `docs/submission_details.md:27` | 6 | marked | `int8_hard_gate_pass` | ast, no violation; `tools/hard_gate.py` 6 of 9, see What is not shown)  |
| `docs/submission_details.md:27` | 9 | marked | `int8_hard_gate_items` | no violation; `tools/hard_gate.py` 6 of 9, see What is not shown) / [`e |
| `docs/submission_details.md:29` | 50 | not generated: no ledger entry |  | / 9 / The design runs on an FPGA at 50 MHz / board: self test 279 pa |
| `docs/submission_details.md:29` | 279 | marked | `board_int3_pass` | on an FPGA at 50 MHz / board: self test 279 passes, 0 fails (one-core RTL |
| `docs/submission_details.md:29` | 0 | not generated: no ledger entry |  | t 50 MHz / board: self test 279 passes, 0 fails (one-core RTL); 8 hours |
| `docs/submission_details.md:29` | 8 | not generated: no ledger entry |  | est 279 passes, 0 fails (one-core RTL); 8 hours, 1,252,406 passes, 0 fa |
| `docs/submission_details.md:29` | 1,252,406 | marked | `soak_1110e_pass_last_sample` | asses, 0 fails (one-core RTL); 8 hours, 1,252,406 passes, 0 fails (512-word des |
| `docs/submission_details.md:29` | 0 | not generated: no ledger entry |  | e-core RTL); 8 hours, 1,252,406 passes, 0 fails (512-word design); FPGA |
| `docs/submission_details.md:29` | 512 | not generated: no ledger entry |  | L); 8 hours, 1,252,406 passes, 0 fails (512-word design); FPGA emulation  |
| `docs/submission_details.md:29` | 3 | not generated: no ledger entry |  | ): the SRAM self test and the bring-up, 3 of 3 rounds ([evidence] (../ev |
| `docs/submission_details.md:29` | 3 | not generated: no ledger entry |  | e SRAM self test and the bring-up, 3 of 3 rounds ([evidence] (../evidenc |
| `docs/submission_details.md:29` | 55 | not generated: no ledger entry |  | s, its hardware units found no error in 55 settings of eleven protocols  |
| `docs/submission_details.md:29` | 8.3 | not generated: no ledger entry |  | ary.md)), and a repeat of that list for 8.3 hours had errors in 5 of 385  |
| `docs/submission_details.md:29` | 5 | not generated: no ledger entry |  | f that list for 8.3 hours had errors in 5 of 385 rows ([evidence] (../ev |
| `docs/submission_details.md:29` | 385 | not generated: no ledger entry |  | t list for 8.3 hours had errors in 5 of 385 rows ([evidence] (../evidence/ |
| `docs/submission_details.md:29` | 8 | not generated: no ledger entry |  | d CAN as registered, and its registered 8-hour soak failed after 31 min |
| `docs/submission_details.md:29` | 31 | marked | `sub_soak_fail_min` | its registered 8-hour soak failed after 31 minutes; the 8-hour run of th |
| `docs/submission_details.md:29` | 8 | not generated: no ledger entry |  | -hour soak failed after 31 minutes; the 8-hour run of the bit of `333ed |
| `docs/submission_details.md:29` | 1 | not generated: no ledger entry |  | our run of the bit of `333edc3a` failed 1 of 10,240 rounds, in a check' |
| `docs/submission_details.md:29` | 10,240 | not generated: no ledger entry |  | un of the bit of `333edc3a` failed 1 of 10,240 rounds, in a check's capture  |
| `docs/submission_details.md:29` | 15 | not generated: no ledger entry |  | he shift unit (bit `cc9fbbae`: bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRA |
| `docs/submission_details.md:29` | 0 | not generated: no ledger entry |  | unit (bit `cc9fbbae`: bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRAM self t |
| `docs/submission_details.md:29` | 1 | not generated: no ledger entry |  | t `cc9fbbae`: bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRAM self test 10 o |
| `docs/submission_details.md:29` | 10 | not generated: no ledger entry |  | ASS, 0 FAIL, 1 SKIP, the SRAM self test 10 of 10) and, of `333edc3a`, th |
| `docs/submission_details.md:29` | 10 | not generated: no ledger entry |  |  FAIL, 1 SKIP, the SRAM self test 10 of 10) and, of `333edc3a`, the shif |
| `docs/submission_details.md:29` | 12.5 | marked | `int8_su_spi_board_mhz` |  against an STM32G474: as SPI master at 12.5 MHz, mode 3 (bit `f6e7c3de`;  |
| `docs/submission_details.md:29` | 3 | not generated: no ledger entry |  | 32G474: as SPI master at 12.5 MHz, mode 3 (bit `f6e7c3de`; also for 24  |
| `docs/submission_details.md:29` | 24 | not generated: no ledger entry |  | 5 MHz, mode 3 (bit `f6e7c3de`; also for 24 hours with the G474 as a slav |
| `docs/submission_details.md:29` | 12 | not generated: no ledger entry |  | s with the G474 as a slave without NSS, 12 of 1,589,702 transfers wrong, |
| `docs/submission_details.md:29` | 1,589,702 | not generated: no ledger entry |  |  the G474 as a slave without NSS, 12 of 1,589,702 transfers wrong, and in a sep |
| `docs/submission_details.md:29` | 124 | not generated: no ledger entry |  | arate run with the G474's hardware NSS, 124 of 124 right), and as SPI dev |
| `docs/submission_details.md:29` | 124 | not generated: no ledger entry |  | un with the G474's hardware NSS, 124 of 124 right), and as SPI device at  |
| `docs/submission_details.md:29` | 9 | not generated: no ledger entry |  | 124 of 124 right), and as SPI device at 9 MHz (bit `0eeefc8d`); with bi |
| `docs/submission_details.md:29` | 250 | not generated: no ledger entry |  |  a PC's USB host, CAN with the KD240 at 250 and 500 kbit/s, SWD reading a |
| `docs/submission_details.md:29` | 500 | not generated: no ledger entry |  | USB host, CAN with the KD240 at 250 and 500 kbit/s, SWD reading an STM32G |
| `docs/submission_details.md:31` | 10,000 | ledger mention (derived) | `ka_trials` | -stamped before the first sealed trial: 10,000 trials, each with a random bi |
| `docs/submission_details.md:31` | 9,388 | ledger mention (derived) | `ka_true_fit` | ed by SHA-256 before the chip's search; 9,388 of 9,388 true seals within 2. |
| `docs/submission_details.md:31` | 9,388 | not generated: no ledger entry |  | -256 before the chip's search; 9,388 of 9,388 true seals within 2.5 clocks  |
| `docs/submission_details.md:31` | 2.5 | not generated: no ledger entry |  | earch; 9,388 of 9,388 true seals within 2.5 clocks (50 ns), 612 of 612 fa |
| `docs/submission_details.md:31` | 50 | not generated: no ledger entry |  |  of 9,388 true seals within 2.5 clocks (50 ns), 612 of 612 false seals n |
| `docs/submission_details.md:31` | 612 | ledger mention (derived) | `ka_false_noticed` | 8 true seals within 2.5 clocks (50 ns), 612 of 612 false seals noticed; s |
| `docs/submission_details.md:31` | 612 | not generated: no ledger entry |  | seals within 2.5 clocks (50 ns), 612 of 612 false seals noticed; slopes 1 |
| `docs/submission_details.md:31` | 1.00032 | not generated: no ledger entry |  |  612 of 612 false seals noticed; slopes 1.00032 and 0.99863 over all trials a |
| `docs/submission_details.md:31` | 0.99863 | not generated: no ledger entry |  | false seals noticed; slopes 1.00032 and 0.99863 over all trials against the s |
| `docs/submission_details.md:31` | 64 | not generated: no ledger entry |  | o delay constants fixed beforehand from 64 open settings, so it shows th |
| `docs/submission_details.md:31` | 28 | not generated: no ledger entry |  |  the absolute delay; read instants from 28 ns before to 69 ns after the  |
| `docs/submission_details.md:31` | 69 | not generated: no ledger entry |  | lay; read instants from 28 ns before to 69 ns after the host's SCK risin |
| `docs/submission_details.md:31` | 5,000 | ledger mention (derived) | `ka_zone_trials` | ge excluded. A second registered run of 5,000 trials hid settings only ther |
| `docs/submission_details.md:31` | 4,657 | ledger mention (derived) | `ka_zone_true_fit` | f 5,000 trials hid settings only there: 4,657 of 4,657 true seals within th |
| `docs/submission_details.md:31` | 4,657 | not generated: no ledger entry |  | rials hid settings only there: 4,657 of 4,657 true seals within the limits  |
| `docs/submission_details.md:31` | 2.5 | not generated: no ledger entry |  | true seals within the limits (early end 2.5 clocks, late end up to 4.5 cl |
| `docs/submission_details.md:31` | 4.5 | not generated: no ledger entry |  | s (early end 2.5 clocks, late end up to 4.5 clocks late), 343 of 343 fals |
| `docs/submission_details.md:31` | 343 | ledger mention (derived) | `ka_zone_false_noticed` | locks, late end up to 4.5 clocks late), 343 of 343 false seals noticed ([ |
| `docs/submission_details.md:31` | 343 | not generated: no ledger entry |  | late end up to 4.5 clocks late), 343 of 343 false seals noticed ([evidenc |
| `docs/submission_details.md:37` | 50 | not generated: no ledger entry |  | IHP sg13cmos5l, Tiny Tapeout 8x4 tiles, 50 MHz; two barrel cores of two  |
| `docs/submission_details.md:37` | 40 | ledger mention (derived) | `tick_ns` | o harts, one instruction per hart every 40 ns; five SRAM macros / / Firm |
| `docs/submission_details.md:38` | 183 | marked | `fw_files` | / Firmware / 183 files (UART, SPI, I2C, JTAG,  |
| `docs/submission_details.md:39` | 239 | marked | `sub_reg_runs` | 16b21`, commit `e2efae78`, 2026-12-25): 239 runs, 1473 tests, 1435 pass,  |
| `docs/submission_details.md:39` | 1473 | marked | `sub_reg_tests` | mmit `e2efae78`, 2026-12-25): 239 runs, 1473 tests, 1435 pass, none fail,  |
| `docs/submission_details.md:39` | 1435 | marked | `sub_reg_pass` | 78`, 2026-12-25): 239 runs, 1473 tests, 1435 pass, none fail, 38 skipped ( |
| `docs/submission_details.md:39` | 38 | marked | `sub_reg_skip` | runs, 1473 tests, 1435 pass, none fail, 38 skipped ([evidence] (../eviden |
| `docs/submission_details.md:39` | 208 | not generated: no ledger entry |  | ff_first_attempts)); the run before it, 208 runs on `1eecfff2`: [evidence |
| `docs/submission_details.md:39` | 151 | marked | `int8_reg2_runs` | _r3_8c316b21_20261224)); on `333edc3a`: 151 runs, 864 tests, 846 pass, no |
| `docs/submission_details.md:39` | 864 | marked | `int8_reg2_tests` | 21_20261224)); on `333edc3a`: 151 runs, 864 tests, 846 pass, none fail, 1 |
| `docs/submission_details.md:39` | 846 | marked | `int8_reg2_pass` | )); on `333edc3a`: 151 runs, 864 tests, 846 pass, none fail, 18 skipped ( |
| `docs/submission_details.md:39` | 18 | marked | `int8_reg2_skip` | 1 runs, 864 tests, 846 pass, none fail, 18 skipped (6 need a netlist wit |
| `docs/submission_details.md:39` | 6 | not generated: no ledger entry |  | tests, 846 pass, none fail, 18 skipped (6 need a netlist with SDF, 12 a |
| `docs/submission_details.md:39` | 12 | not generated: no ledger entry |  |  18 skipped (6 need a netlist with SDF, 12 are the halves of the two `te |
| `docs/submission_details.md:39` | 130 | marked | `regi5d_modules` | _8135119)); the last with none skipped: 130 modules, 715 tests, on the RT |
| `docs/submission_details.md:39` | 715 | marked | `regi5d_tests` | he last with none skipped: 130 modules, 715 tests, on the RTL with the de |
| `docs/submission_details.md:39` | 44 | not generated: no ledger entry |  | tests, on the RTL with the delay lines (44 taps) / / Latest passing layo |
| `docs/submission_details.md:40` | 51475500121 | ledger mention (derived) | `ci_v4_run_id` | ublic copy of the submitted source (run 51475500121, with the `src/`, `macro/` an |
| `docs/submission_details.md:40` | 10 | ledger mention (derived) | `ci_v4_precheck` |  built the GDS and passed the precheck (10 of 10) and the gate-level tes |
| `docs/submission_details.md:40` | 10 | not generated: no ledger entry |  |  the GDS and passed the precheck (10 of 10) and the gate-level test (19  |
| `docs/submission_details.md:40` | 19 | ledger mention (derived) | `ci_v4_gl_pass` | eck (10 of 10) and the gate-level test (19 of 19); its placed and routed |
| `docs/submission_details.md:40` | 19 | not generated: no ledger entry |  | 0 of 10) and the gate-level test (19 of 19); its placed and routed netli |
| `docs/submission_details.md:40` | 3.1 | not generated: no ledger entry |  |  OAS and SPEF are not: it ran LibreLane 3.1.0, the local run 3.1.0rc1, an |
| `docs/submission_details.md:40` | 3.1 | not generated: no ledger entry |  | : it ran LibreLane 3.1.0, the local run 3.1.0rc1, and the same netlist wa |
| `docs/submission_details.md:40` | 46 | ledger mention (derived) | `ci_v4_metrics_diff` | he same netlist was routed differently (46 of 260 metrics differ besides |
| `docs/submission_details.md:40` | 260 | ledger mention (derived) | `ci_v4_metrics` | e netlist was routed differently (46 of 260 metrics differ besides the 10 |
| `docs/submission_details.md:40` | 10 | ledger mention (derived) | `ci_v4_metrics_time` | y (46 of 260 metrics differ besides the 10 run times, no violation count |
| `docs/submission_details.md:40` | 1.634 | ledger mention (derived) | `ci_v4_setup_ws_ns` | lation count differs; setup worst slack 1.634 ns against 1.674 ns locally,  |
| `docs/submission_details.md:40` | 1.674 | ledger mention (derived) | `fin_setup_ws_ns` | ers; setup worst slack 1.634 ns against 1.674 ns locally, slow corner); its |
| `docs/submission_details.md:40` | 51045212783 | ledger mention (derived) | `ci_v2_run_id` | S action on a GitHub-hosted runner, run 51045212783 of the public copy, was of v2 |
| `docs/submission_details.md:40` | 263 | ledger mention (derived) | `ci_v2_metrics` |  SPEF apart from their time stamps, all 263 metrics but the 10 run times; |
| `docs/submission_details.md:40` | 10 | ledger mention (derived) | `ci_v2_metrics_time` | ir time stamps, all 263 metrics but the 10 run times; its `gds`, `preche |
| `docs/submission_details.md:40` | 10 | ledger mention (derived) | `ci_v2_precheck` | he 10 run times; its `gds`, `precheck` (10 of 10) and `gl_test` (19 of 1 |
| `docs/submission_details.md:40` | 10 | not generated: no ledger entry |  | run times; its `gds`, `precheck` (10 of 10) and `gl_test` (19 of 19) job |
| `docs/submission_details.md:40` | 19 | not generated: no ledger entry |  | `, `precheck` (10 of 10) and `gl_test` (19 of 19) jobs passed and its `v |
| `docs/submission_details.md:40` | 19 | not generated: no ledger entry |  | echeck` (10 of 10) and `gl_test` (19 of 19) jobs passed and its `viewer` |
| `docs/submission_details.md:40` | 44564070634 | marked | `int8_off_run_id` | TIMING_DRIVEN`): the official flow, run 44564070634 (GDS, precheck 10 of 10, gate |
| `docs/submission_details.md:40` | 10 | marked | `int8_off_precheck` | al flow, run 44564070634 (GDS, precheck 10 of 10, gate-level test 19 of  |
| `docs/submission_details.md:40` | 10 | not generated: no ledger entry |  | w, run 44564070634 (GDS, precheck 10 of 10, gate-level test 19 of 19; th |
| `docs/submission_details.md:40` | 19 | marked | `int8_off_gl_pass` | GDS, precheck 10 of 10, gate-level test 19 of 19; the viewer job fails o |
| `docs/submission_details.md:40` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19; the viewer job fails on the  |
| `docs/submission_details.md:40` | 2.020 | marked | `int8_tdr_setup_ns` | ository), and locally setup worst slack 2.020 ns (slow), hold 0.037 ns (fas |
| `docs/submission_details.md:40` | 0.037 | marked | `int8_tdr_hold_ns` | setup worst slack 2.020 ns (slow), hold 0.037 ns (fast), gate-level `test.p |
| `docs/submission_details.md:40` | 19 | not generated: no ledger entry |  | d 0.037 ns (fast), gate-level `test.py` 19/19 also with the SDF of three |
| `docs/submission_details.md:40` | 6 | marked | `int8_hard_gate_pass` |  of three corners, `tools/hard_gate.py` 6 of 9. Before that, run H5: se |
| `docs/submission_details.md:40` | 9 | marked | `int8_hard_gate_items` | hree corners, `tools/hard_gate.py` 6 of 9. Before that, run H5: setup 0 |
| `docs/submission_details.md:40` | 0.287 | marked | `h5_setup_ws_ns` | .py` 6 of 9. Before that, run H5: setup 0.287 ns, hold 0.080 ns, one SRAM d |
| `docs/submission_details.md:40` | 0.080 | marked | `h5_hold_ws_ns` | fore that, run H5: setup 0.287 ns, hold 0.080 ns, one SRAM data input over  |
| `docs/submission_details.md:48` | 50 | ledger mention (derived) | `clock_mhz` | IHP sg13cmos5l, Tiny Tapeout 8x4 tiles, 50 MHz / [`info.yaml`] (../info.y |
| `docs/submission_details.md:49` | 4 | not generated: no ledger entry |  | / Harts / 4, in 2 cores; one instruction  |
| `docs/submission_details.md:49` | 2 | not generated: no ledger entry |  | / Harts / 4, in 2 cores; one instruction per ha |
| `docs/submission_details.md:49` | 40 | ledger mention (derived) | `tick_ns` | 2 cores; one instruction per hart every 40 ns / [`src/pe_core.v`] (../src |
| `docs/submission_details.md:50` | 5 | not generated: no ledger entry |  | / Memories / 5 SRAM macros: a 1024 x 16 prog |
| `docs/submission_details.md:50` | 1024 | not generated: no ledger entry |  | / Memories / 5 SRAM macros: a 1024 x 16 program memory and a 1 K |
| `docs/submission_details.md:50` | 16 | not generated: no ledger entry |  | / Memories / 5 SRAM macros: a 1024 x 16 program memory and a 1 KB sha |
| `docs/submission_details.md:50` | 1 | not generated: no ledger entry |  | acros: a 1024 x 16 program memory and a 1 KB shared SRAM per core, a 51 |
| `docs/submission_details.md:50` | 512 | not generated: no ledger entry |  | mory and a 1 KB shared SRAM per core, a 512-entry capture memory / [`src/ |
| `docs/submission_details.md:51` | 0 | not generated: no ledger entry |  | / Protocol Block / in core 0: general line logic that firm |
| `docs/submission_details.md:51` | 1 | not generated: no ledger entry |  | hat firmware sets up per protocol; core 1 has a smaller copy without li |
| `docs/submission_details.md:52` | 183 | marked | `fw_files` | / Firmware / 183 files, assembled by `tools/pe |
| `docs/submission_details.md:53` | 239 | marked | `sub_reg_runs` | / RTL tests / 239 runs, 1473 tests, none fail,  |
| `docs/submission_details.md:53` | 1473 | marked | `sub_reg_tests` | / RTL tests / 239 runs, 1473 tests, none fail, 38 skipped  |
| `docs/submission_details.md:53` | 38 | marked | `sub_reg_skip` | ests / 239 runs, 1473 tests, none fail, 38 skipped / [evidence] (../evide |
| `docs/submission_details.md:53` | 1 | not generated: no ledger entry |  | empts)); registered verdict: PASS under 1, 2', 3 and 4 by judge (b) of  |
| `docs/submission_details.md:53` | 2 | not generated: no ledger entry |  | ts)); registered verdict: PASS under 1, 2', 3 and 4 by judge (b) of add |
| `docs/submission_details.md:53` | 3 | not generated: no ledger entry |  | ; registered verdict: PASS under 1, 2', 3 and 4 by judge (b) of addendu |
| `docs/submission_details.md:53` | 4 | not generated: no ledger entry |  | stered verdict: PASS under 1, 2', 3 and 4 by judge (b) of addendum ADD1 |
| `docs/submission_details.md:53` | 238 | not generated: no ledger entry |  | nter of the result files ALL EQUAL; the 238 runs of the `test_all` plan a |
| `docs/submission_details.md:53` | 51777783606 | not generated: no ledger entry |  | , every test with the same result: [run 51777783606] (../evidence/ci_test_all_5177 |
| `docs/submission_details.md:53` | 208 | not generated: no ledger entry |  | ); the runs before it on the same RTL: [208 runs] (../evidence/regression_ |
| `docs/submission_details.md:53` | 189 | not generated: no ledger entry |  | n_r3_8c316b21_20261224) on `1eecfff2`, [189 runs] (../evidence/regression_ |
| `docs/submission_details.md:54` | 77 | marked | `sub_formal_mutants` |  / on the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in  |
| `docs/submission_details.md:54` | 77 | marked | `sub_formal_planted` | the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in the sc |
| `docs/submission_details.md:54` | 44 | marked | `sub_formal_coreiso_clocks` | ation, is bounded: no counterexample in 44 clocks; its run stopped befor |
| `docs/submission_details.md:54` | 13 | not generated: no ledger entry |  | rate run. Hart isolation within a core (13 of 13 planted bugs) and the l |
| `docs/submission_details.md:54` | 13 | not generated: no ledger entry |  | un. Hart isolation within a core (13 of 13 planted bugs) and the launche |
| `docs/submission_details.md:54` | 20 | not generated: no ledger entry |  | formal_iso_pel_v4_20261224)). The other 20 scripts of `formal/` were run |
| `docs/submission_details.md:54` | 17 | not generated: no ledger entry |  | der one registration and its additions: 17 pass as whole scripts; su, su |
| `docs/submission_details.md:55` | 3.1 | not generated: no ledger entry |  | fferently from the local run (LibreLane 3.1.0 against 3.1.0rc1); its `vie |
| `docs/submission_details.md:55` | 3.1 | not generated: no ledger entry |  |  the local run (LibreLane 3.1.0 against 3.1.0rc1); its `viewer` job faile |
| `docs/submission_details.md:55` | 3.1 | not generated: no ledger entry |  | 4_51475500121)). v4, locally (LibreLane 3.1.0rc1 and the PDK of the offic |
| `docs/submission_details.md:55` | 19 | not generated: no ledger entry |  | _20261223)), the gate-level test passes 19 of 19, timing is met in three |
| `docs/submission_details.md:55` | 19 | not generated: no ledger entry |  | 223)), the gate-level test passes 19 of 19, timing is met in three corne |
| `docs/submission_details.md:55` | 1.0 | not generated: no ledger entry |  |  the USB fine-edge test exceeds its own 1.0 ns bound (1.220 ns, [the last |
| `docs/submission_details.md:55` | 1.220 | not generated: no ledger entry |  | edge test exceeds its own 1.0 ns bound (1.220 ns, [the last verification of |
| `docs/submission_details.md:55` | 51045212783 | not generated: no ledger entry |  | -of-v4-16-items)). v2: the official run 51045212783 made the same layout as its l |
| `docs/submission_details.md:56` | 72 | not generated: no ledger entry |  |  against its built-in I2C controller at 72 SCL rates (`I2C_WINDOW_JUDGE  |
| `docs/submission_details.md:56` | 72 | not generated: no ledger entry |  | gainst an STM32G474's I2C controller at 72 settings (bit `c16c4d8b`, `I2 |
| `docs/submission_details.md:56` | 55 | not generated: no ledger entry |  | st the hardware units of the STM32G474, 55 settings without an error and |
| `docs/submission_details.md:56` | 22 | not generated: no ledger entry |  | 2G474, 55 settings without an error and 22 controls (bit `c16c4d8b`, `UN |
| `docs/submission_details.md:56` | 8.3 | not generated: no ledger entry |  | ry.md)), and the same list ten times in 8.3 hours (`SOAK_JUDGE FAIL`, fiv |
| `docs/submission_details.md:56` | 550 | not generated: no ledger entry |  |  hours (`SOAK_JUDGE FAIL`, five rows of 550, [evidence] (../evidence/board |
| `docs/submission_details.md:56` | 14 | not generated: no ledger entry |  | TM32G474 and only received by the chip, 14 settings without an error and |
| `docs/submission_details.md:56` | 7 | not generated: no ledger entry |  |  chip, 14 settings without an error and 7 controls (bit `c16c4d8b`, `UN |
| `docs/submission_details.md:56` | 72 | not generated: no ledger entry |  | at device's built-in CAN controller, at 72 settings (`CAN_SP_JUDGE PASS` |
| `docs/submission_details.md:56` | 40 | not generated: no ledger entry |  | 261225)), and exchanged frames with it, 40 of 40 at 125 and at 250 kbit/ |
| `docs/submission_details.md:56` | 40 | not generated: no ledger entry |  | )), and exchanged frames with it, 40 of 40 at 125 and at 250 kbit/s ([ev |
| `docs/submission_details.md:56` | 125 | not generated: no ledger entry |  | d exchanged frames with it, 40 of 40 at 125 and at 250 kbit/s ([evidence] |
| `docs/submission_details.md:56` | 250 | not generated: no ledger entry |  |  frames with it, 40 of 40 at 125 and at 250 kbit/s ([evidence] (../evidenc |
| `docs/submission_details.md:56` | 100 | not generated: no ledger entry |  | 02B EEPROM firmware read and written at 100 and at 400 kHz, 256 of 256 by |
| `docs/submission_details.md:56` | 400 | not generated: no ledger entry |  | firmware read and written at 100 and at 400 kHz, 256 of 256 bytes right e |
| `docs/submission_details.md:56` | 256 | not generated: no ledger entry |  | read and written at 100 and at 400 kHz, 256 of 256 bytes right each time  |
| `docs/submission_details.md:56` | 256 | not generated: no ledger entry |  | d written at 100 and at 400 kHz, 256 of 256 bytes right each time ([evide |
| `docs/submission_details.md:56` | 2 | not generated: no ledger entry |  | ead8296`): the new-function rows passed 2 of 2 runs after a first attem |
| `docs/submission_details.md:56` | 2 | not generated: no ledger entry |  | 96`): the new-function rows passed 2 of 2 runs after a first attempt fa |
| `docs/submission_details.md:56` | 132 | not generated: no ledger entry |  | tempt failed on its expected values; of 132 v2 replay rows, 131 PASS and  |
| `docs/submission_details.md:56` | 131 | not generated: no ledger entry |  | expected values; of 132 v2 replay rows, 131 PASS and the last passed when |
| `docs/submission_details.md:56` | 52 | not generated: no ledger entry |  | ast passed when run again; eight hours, 52 cycles, `SOAK_END PASS`, two  |
| `docs/submission_details.md:56` | 8 | not generated: no ledger entry |  | oard_v4_8ead8296_20261223/summary.md), [8 hours v4] (../evidence/board_s |
| `docs/submission_details.md:56` | 134 | not generated: no ledger entry |  | 2 (bits `b9921653`, `278a2d1c`): of the 134 replay rows that passed on v1 |
| `docs/submission_details.md:56` | 130 | not generated: no ledger entry |  |  the 134 replay rows that passed on v1, 130 PASS at the first judgement;  |
| `docs/submission_details.md:56` | 55 | not generated: no ledger entry |  | SS at the first judgement; eight hours, 55 cycles; these runs against th |
| `docs/submission_details.md:56` | 28 | marked | `sub_caninj_steps` | AN controller, also with errors put in (28 steps), as registered, and SW |
| `docs/submission_details.md:56` | 8 | not generated: no ledger entry |  | ed on the FPGA's own capture (ILA); its 8-hour run failed after 31 minu |
| `docs/submission_details.md:56` | 31 | marked | `sub_soak_fail_min` | ture (ILA); its 8-hour run failed after 31 minutes on one SWD read of an |
| `docs/submission_details.md:56` | 60 | marked | `sub_rep_diff_pct` | TM32F446; repeated, those reads fail in 60 % of runs with the previous b |
| `docs/submission_details.md:56` | 8 | not generated: no ledger entry |  | /evidence/board_v2_b9921653_20261222), [8 hours v2] (../evidence/board_s |
| `docs/submission_details.md:57` | 12.5 | marked | `int8_su_spi_board_mhz` | edc3a`) the shift unit as SPI master at 12.5 MHz against an STM32G474, and |
| `docs/submission_details.md:57` | 9 | not generated: no ledger entry |  | inst an STM32G474, and as SPI device at 9 MHz; a PC's USB host, the KD2 |
| `docs/submission_details.md:57` | 250 | not generated: no ledger entry |  | USB host, the KD240's CAN controller at 250 and 500 kbit/s, an STM32G474  |
| `docs/submission_details.md:57` | 500 | not generated: no ledger entry |  | , the KD240's CAN controller at 250 and 500 kbit/s, an STM32G474 over SWD |
| `docs/submission_details.md:57` | 100 | not generated: no ledger entry |  | RT, WS2812, DShot600), every capture of 100 repetitions equal to the time |
| `docs/submission_details.md:57` | 0 | not generated: no ledger entry |  |  the chip's general SPI master in modes 0 to 3 and LSB first / [evidenc |
| `docs/submission_details.md:57` | 3 | not generated: no ledger entry |  | chip's general SPI master in modes 0 to 3 and LSB first / [evidence] (.. |
| `docs/submission_details.md:58` | 16 | not generated: no ledger entry |  | / Last checks of v4 / the 16 checks v2 had passed, run aga |
| `docs/revisions.md:127` | 151 | marked | `int8_reg2_runs` | es (one copy of `8135119`, 2026-11-22): 151 runs, 864 tests, 846 pass, no |
| `docs/revisions.md:127` | 864 | marked | `int8_reg2_tests` | py of `8135119`, 2026-11-22): 151 runs, 864 tests, 846 pass, none fail, 1 |
| `docs/revisions.md:127` | 846 | marked | `int8_reg2_pass` | 119`, 2026-11-22): 151 runs, 864 tests, 846 pass, none fail, 18 skipped ( |
| `docs/revisions.md:127` | 18 | marked | `int8_reg2_skip` | 1 runs, 864 tests, 846 pass, none fail, 18 skipped (6 need a netlist wit |
| `docs/revisions.md:127` | 6 | not generated: no ledger entry |  | tests, 846 pass, none fail, 18 skipped (6 need a netlist with SDF, 12 a |
| `docs/revisions.md:127` | 12 | not generated: no ledger entry |  |  18 skipped (6 need a netlist with SDF, 12 are the halves of the two `te |
| `docs/revisions.md:127` | 23 | not generated: no ledger entry |  | bist` model runs), the shift unit's own 23 tests (`test_su`, `test_su_ch |
| `docs/revisions.md:127` | 146 | ledger mention (derived) | `int8_reg_runs` | in flow settings of `src/config.json`): 146 runs, 840 tests, 824 pass, no |
| `docs/revisions.md:127` | 840 | ledger mention (derived) | `int8_reg_tests` | ttings of `src/config.json`): 146 runs, 840 tests, 824 pass, none fail, 1 |
| `docs/revisions.md:127` | 824 | not generated: no ledger entry |  | src/config.json`): 146 runs, 840 tests, 824 pass, none fail, 16 skipped ( |
| `docs/revisions.md:127` | 16 | not generated: no ledger entry |  | 6 runs, 840 tests, 824 pass, none fail, 16 skipped ([evidence] (../eviden |
| `docs/revisions.md:127` | 143 | not generated: no ledger entry |  | and host files are those of that tree): 143 runs (142 modules; `test_mbis |
| `docs/revisions.md:127` | 142 | ledger mention (derived) | `regc74b_modules` | iles are those of that tree): 143 runs (142 modules; `test_mbist` runs tw |
| `docs/revisions.md:127` | 815 | ledger mention (derived) | `regc74b_tests` | (142 modules; `test_mbist` runs twice), 815 tests, 799 pass, none fail, 1 |
| `docs/revisions.md:127` | 799 | ledger mention (derived) | `regc74b_pass` | s; `test_mbist` runs twice), 815 tests, 799 pass, none fail, 16 skipped ( |
| `docs/revisions.md:127` | 16 | ledger mention (derived) | `regc74b_skip` | twice), 815 tests, 799 pass, none fail, 16 skipped (6 need a netlist wit |
| `docs/revisions.md:127` | 6 | not generated: no ledger entry |  | tests, 799 pass, none fail, 16 skipped (6 need a netlist with SDF; 10 a |
| `docs/revisions.md:127` | 10 | not generated: no ledger entry |  |  16 skipped (6 need a netlist with SDF; 10 are the halves of the two `te |
| `docs/revisions.md:127` | 141 | not generated: no ledger entry |  | module of the tree of `1ace5f4` passes: 141 runs (140 modules; `test_mbis |
| `docs/revisions.md:127` | 140 | ledger mention (derived) | `regarea_modules` | the tree of `1ace5f4` passes: 141 runs (140 modules; `test_mbist` runs tw |
| `docs/revisions.md:127` | 804 | ledger mention (derived) | `regarea_tests` | (140 modules; `test_mbist` runs twice), 804 tests, 789 pass, none fail, 1 |
| `docs/revisions.md:127` | 789 | ledger mention (derived) | `regarea_pass` | s; `test_mbist` runs twice), 804 tests, 789 pass, none fail, 15 skipped ( |
| `docs/revisions.md:127` | 15 | ledger mention (derived) | `regarea_skip` | twice), 804 tests, 789 pass, none fail, 15 skipped ([evidence] (../eviden |
| `docs/revisions.md:127` | 43 | ledger mention (derived) | `regareach_tests` | it pass again on the tree of `ab7b7a0`: 43 tests, 41 pass, none fail, 2  |
| `docs/revisions.md:127` | 41 | ledger mention (derived) | `regareach_pass` | ain on the tree of `ab7b7a0`: 43 tests, 41 pass, none fail, 2 skipped, a |
| `docs/revisions.md:127` | 2 | not generated: no ledger entry |  | ab7b7a0`: 43 tests, 41 pass, none fail, 2 skipped, and the three CAN co |
| `docs/revisions.md:127` | 19 | not generated: no ledger entry |  | and the three CAN control scripts catch 19 of 19 ([evidence] (../evidence |
| `docs/revisions.md:127` | 19 | not generated: no ledger entry |  | e three CAN control scripts catch 19 of 19 ([evidence] (../evidence/regre |
| `docs/revisions.md:127` | 1 | not generated: no ledger entry |  | usb_fs_unit`, added after both, passes (1 of 1).<br>Its changed modules |
| `docs/revisions.md:127` | 1 | not generated: no ledger entry |  | s_unit`, added after both, passes (1 of 1).<br>Its changed modules' con |
| `docs/revisions.md:127` | 141 | ledger mention (derived) | `regd66_runs` | d66, the RTL before the area reduction: 141 runs (140 modules; `test_mbis |
| `docs/revisions.md:127` | 140 | ledger mention (derived) | `regd66_modules` | TL before the area reduction: 141 runs (140 modules; `test_mbist` runs tw |
| `docs/revisions.md:127` | 804 | ledger mention (derived) | `regd66_tests` | bist` runs twice, once per SRAM model), 804 tests, 789 pass, none fail, 1 |
| `docs/revisions.md:127` | 789 | ledger mention (derived) | `regd66_pass` | twice, once per SRAM model), 804 tests, 789 pass, none fail, 15 skipped ( |
| `docs/revisions.md:127` | 15 | ledger mention (derived) | `regd66_skip` | model), 804 tests, 789 pass, none fail, 15 skipped (5 need a netlist wit |
| `docs/revisions.md:127` | 5 | not generated: no ledger entry |  | tests, 789 pass, none fail, 15 skipped (5 need a netlist with SDF; 10 a |
| `docs/revisions.md:127` | 10 | not generated: no ledger entry |  |  15 skipped (5 need a netlist with SDF; 10 are the halves of the two `te |
| `docs/revisions.md:127` | 130 | ledger mention (derived) | `regi5d_modules` | ../evidence/regression_d66_4c72459))<br>130 modules, 715 tests, all pass, |
| `docs/revisions.md:127` | 715 | ledger mention (derived) | `regi5d_tests` | egression_d66_4c72459))<br>130 modules, 715 tests, all pass, on the RTL w |
| `docs/revisions.md:127` | 44 | not generated: no ledger entry |  |  pass, on the RTL with the delay lines (44 taps) ### Formal **`333edc3 |
| `docs/revisions.md:131` | 13 | marked | `int6_iso_caught` |  USB line unit and the shift unit, with 13, 36, 13 and 9 planted bugs ca |
| `docs/revisions.md:131` | 36 | marked | `int6_por_caught` |  line unit and the shift unit, with 13, 36, 13 and 9 planted bugs caught |
| `docs/revisions.md:131` | 13 | marked | `int6_usb_caught` | e unit and the shift unit, with 13, 36, 13 and 9 planted bugs caught; th |
| `docs/revisions.md:131` | 9 | marked | `int8_su_caught` | and the shift unit, with 13, 36, 13 and 9 planted bugs caught; the laun |
| `docs/revisions.md:131` | 43 | marked | `int8_coreiso_clocks` | unit).<br>Bounded only: core isolation (43 clocks from reset) and the sh |
| `docs/revisions.md:131` | 9 | not generated: no ledger entry |  |  core isolation check run deeper with a 9-hour limit stopped with no co |
| `docs/revisions.md:131` | 46 | marked | `int8_coreiso_deep_clocks` | limit stopped with no counterexample at 46 clocks from reset (frame 44 a |
| `docs/revisions.md:131` | 44 | not generated: no ledger entry |  | rexample at 46 clocks from reset (frame 44 alone took 22,176 s); that ru |
| `docs/revisions.md:131` | 22,176 | ledger mention (derived) | `int8_coreiso_deep_frame44_s` |  clocks from reset (frame 44 alone took 22,176 s); that run has no reachabil |
| `docs/revisions.md:131` | 169 | marked | `int8_formal_planted_caught` | ts-on-the-src-of-this-tree)).<br>Of the 169 planted bugs the fifteen scri |
| `docs/revisions.md:131` | 153 | marked | `reset_traced_total` | planted bugs the fifteen scripts catch, 153 have a trace from reset; the  |
| `docs/revisions.md:131` | 16 | marked | `reset_retrace_none` |  153 have a trace from reset; the other 16 fail in the induction step on |
| `docs/revisions.md:135` | 44564070634 | marked | `int8_off_run_id` | l Tiny Tapeout flow: GitHub Actions run 44564070634 on branch `ci/int8-su-tdr` (` |
| `docs/revisions.md:135` | 10 | marked | `int8_off_precheck` | u-tdr` (`f9e3f8a`): GDS built, precheck 10 of 10 (the KLayout SG13CMOS5L |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  |  (`f9e3f8a`): GDS built, precheck 10 of 10 (the KLayout SG13CMOS5L DRC a |
| `docs/revisions.md:135` | 19 | marked | `int8_off_gl_pass` | CMOS5L DRC among them), gate-level test 19 of 19 ([evidence] (../evidence |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  |  DRC among them), gate-level test 19 of 19 ([evidence] (../evidence/offic |
| `docs/revisions.md:135` | 2.020 | marked | `int8_tdr_setup_ns` | d violation in the three corners (setup 2.020 ns slow, hold 0.037 ns fast)  |
| `docs/revisions.md:135` | 0.037 | marked | `int8_tdr_hold_ns` | hree corners (setup 2.020 ns slow, hold 0.037 ns fast) and passes the gate- |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | ns fast) and passes the gate-level test 19 of 19 and the local precheck  |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | t) and passes the gate-level test 19 of 19 and the local precheck 10 of  |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | el test 19 of 19 and the local precheck 10 of 10; its netlist (MD5 `6110 |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | t 19 of 19 and the local precheck 10 of 10; its netlist (MD5 `6110106c`) |
| `docs/revisions.md:135` | 0.10 | not generated: no ledger entry |  |  the XSim timing check of hold with the 0.10 ns margin and the gate-level  |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | evel tests with the SDF of each corner (19 of 19, fine USB edges include |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | ests with the SDF of each corner (19 of 19, fine USB edges included) ([e |
| `docs/revisions.md:135` | 6 | marked | `int8_hard_gate_pass` | the project's own stricter gate, passes 6 of its 9 items; the three it  |
| `docs/revisions.md:135` | 9 | marked | `int8_hard_gate_items` | ct's own stricter gate, passes 6 of its 9 items; the three it fails are |
| `docs/revisions.md:135` | 0.716 | not generated: no ledger entry |  | r, `A_BIST_DIN[7]` of the capture SRAM (0.716 ns) and of core 1's program S |
| `docs/revisions.md:135` | 1 | not generated: no ledger entry |  | the capture SRAM (0.716 ns) and of core 1's program SRAM (0.597 ns) aga |
| `docs/revisions.md:135` | 0.597 | not generated: no ledger entry |  | 0.716 ns) and of core 1's program SRAM (0.597 ns) against 0.595 ns; the mac |
| `docs/revisions.md:135` | 0.595 | not generated: no ledger entry |  | ore 1's program SRAM (0.597 ns) against 0.595 ns; the macro reads these pin |
| `docs/revisions.md:135` | 1 | not generated: no ledger entry |  | s `A_BIST_DIN` only when `A_BIST_EN` is 1 (`DIN_MUX = (A_BIST_EN==1'b1) |
| `docs/revisions.md:135` | 79 | not generated: no ledger entry |  | T_EN==1'b1) ? A_BIST_DIN : A_DIN`, line 79 of `macro/RM_IHPSG13_1P_1024x |
| `docs/revisions.md:135` | 0 | not generated: no ledger entry |  | avioral_bm_bist.v`), and `A_BIST_EN` is 0 from reset (`src/pe_mbist.v`) |
| `docs/revisions.md:135` | 1 | not generated: no ledger entry |  |  is 0 from reset (`src/pe_mbist.v`) and 1 only during a self test the h |
| `docs/revisions.md:135` | 7.3 | ledger mention (derived) | `hg_bist_din7_setup_prog1_ns` | write through them has a setup slack of 7.3 and 7.5 ns in the slow corner |
| `docs/revisions.md:135` | 7.5 | ledger mention (derived) | `hg_bist_din7_setup_capmem_ns` | rough them has a setup slack of 7.3 and 7.5 ns in the slow corner (`u_pro |
| `docs/revisions.md:135` | 0.716 | not generated: no ledger entry |  | t)), far more than the extra delay of a 0.716 ns slew. The slew is outside  |
| `docs/revisions.md:135` | 0.595 | not generated: no ledger entry |  | e range the macro is characterized for (0.595 ns), so its delay there is ex |
| `docs/revisions.md:135` | 7 | not generated: no ledger entry |  | e remaining risk is a wrong FAIL of bit 7 in a self test of `u_capmem`  |
| `docs/revisions.md:135` | 61.16 | not generated: no ledger entry |  | ormal operation.<br>Item 6 is Metal3 at 61.16 % and 60.13 % after two repai |
| `docs/revisions.md:135` | 60.13 | not generated: no ledger entry |  | ion.<br>Item 6 is Metal3 at 61.16 % and 60.13 % after two repair steps, abo |
| `docs/revisions.md:135` | 60 | not generated: no ledger entry |  | .13 % after two repair steps, above the 60 % the project set for itself  |
| `docs/revisions.md:135` | 1 | not generated: no ledger entry |  |  set for itself on 2026-11-14 (overflow 1 in one step, 0 in the last).< |
| `docs/revisions.md:135` | 0 | not generated: no ledger entry |  |  on 2026-11-14 (overflow 1 in one step, 0 in the last).<br>Item 6 is an |
| `docs/revisions.md:135` | 0 | ledger mention (derived) | `hg_tdr_route_drc_errors` | bal routing: detailed routing ends with 0 DRC errors and LVS with 0 err |
| `docs/revisions.md:135` | 0 | ledger mention (derived) | `hg_tdr_lvs_errors` | ing ends with 0 DRC errors and LVS with 0 errors ([final metrics] (../ev |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | txt)), and the official precheck passes 10 of 10 (the KLayout DRC among  |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  |  and the official precheck passes 10 of 10 (the KLayout DRC among them); |
| `docs/revisions.md:135` | 10 | ledger mention (derived) | `hg_kr0_route_drc_errors` | e slew and failed detailed routing with 10 DRC errors ([metrics] (../evid |
| `docs/revisions.md:135` | 0.004 | not generated: no ledger entry |  | carus could not place one wire delay of 0.004 ns, from a buffer to the outp |
| `docs/revisions.md:135` | 44417614871 | not generated: no ledger entry |  | l Tiny Tapeout flow, GitHub Actions run 44417614871 on branch `ci/area-decl` (`d2 |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | -action@ttihp27a`): GDS built, precheck 10 of 10 (the KLayout SG13CMOS5L |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | n@ttihp27a`): GDS built, precheck 10 of 10 (the KLayout SG13CMOS5L DRC a |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | CMOS5L DRC among them), gate-level test 19 of 19 ([evidence] (../evidence |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  |  DRC among them), gate-level test 19 of 19 ([evidence] (../evidence/offic |
| `docs/revisions.md:135` | 9 | not generated: no ledger entry |  | n local run passes `tools/hard_gate.py` 9 of 9, the gate-level test 19  |
| `docs/revisions.md:135` | 9 | not generated: no ledger entry |  | al run passes `tools/hard_gate.py` 9 of 9, the gate-level test 19 of 19 |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | rd_gate.py` 9 of 9, the gate-level test 19 of 19 and the local precheck  |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | e.py` 9 of 9, the gate-level test 19 of 19 and the local precheck 10 of  |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | el test 19 of 19 and the local precheck 10 of 10 ([evidence] (../evidence |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | t 19 of 19 and the local precheck 10 of 10 ([evidence] (../evidence/physi |
| `docs/revisions.md:135` | 284 | not generated: no ledger entry |  | ction, `2ad37f2`: the RTL of `a4861cf` (284 fewer flip-flops than F5t-d66 |
| `docs/revisions.md:135` | 3,480 | not generated: no ledger entry |  | cf` (284 fewer flip-flops than F5t-d66, 3,480; buffered SRAM control and ad |
| `docs/revisions.md:135` | 13 | not generated: no ledger entry |  | ance that uses their nets, which Icarus 13, the version of the official  |
| `docs/revisions.md:135` | 17,491 | not generated: no ledger entry |  | the same (yosys equivalence of the two, 17,491 of 17,491 `$equiv` proved; th |
| `docs/revisions.md:135` | 17,491 | not generated: no ledger entry |  | yosys equivalence of the two, 17,491 of 17,491 `$equiv` proved; the synthesi |
| `docs/revisions.md:135` | 3.1 | not generated: no ledger entry |  | ore that change.<br>Its local LibreLane 3.1.0.dev4 run of 2026-11-18 pass |
| `docs/revisions.md:135` | 2.018 | not generated: no ledger entry |  | .py`: no setup or hold violation (setup 2.018 ns slow, hold 0.047 ns fast), |
| `docs/revisions.md:135` | 0.047 | not generated: no ledger entry |  | ld violation (setup 2.018 ns slow, hold 0.047 ns fast), no max slew or capa |
| `docs/revisions.md:135` | 51.26 | not generated: no ledger entry |  | global routing without overflow (Metal3 51.26 %); standard cells 456,835 um |
| `docs/revisions.md:135` | 456,835 | not generated: no ledger entry |  | erflow (Metal3 51.26 %); standard cells 456,835 um2, 9.0 % less than F5t-d66  |
| `docs/revisions.md:135` | 9.0 | not generated: no ledger entry |  | 3 51.26 %); standard cells 456,835 um2, 9.0 % less than F5t-d66 (502,079) |
| `docs/revisions.md:135` | 502,079 | not generated: no ledger entry |  | s 456,835 um2, 9.0 % less than F5t-d66 (502,079), utilization 62.3 %; gate-le |
| `docs/revisions.md:135` | 62.3 | not generated: no ledger entry |  | ess than F5t-d66 (502,079), utilization 62.3 %; gate-level test 19 of 19.< |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | 9), utilization 62.3 %; gate-level test 19 of 19.<br>Its netlist (MD5 `a |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | ilization 62.3 %; gate-level test 19 of 19.<br>Its netlist (MD5 `a816f7a |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | h the SDF of each of the three corners (19 of 19, fine USB edges include |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | SDF of each of the three corners (19 of 19, fine USB edges included) and |
| `docs/revisions.md:135` | 0.10 | not generated: no ledger entry |  |  the XSim timing check of hold with the 0.10 ns margin of signoff (no viol |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | f (no violation) (local, 2026-11-18 and 19).<br>`2ad37f2`, superseded by |
| `docs/revisions.md:135` | 44310801964 | not generated: no ledger entry |  | ny Tapeout flow too: GitHub Actions run 44310801964 on branch `ci/area-2ad37f2` ( |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | 7a`) built the GDS, passed the precheck 10 of 10 (the KLayout SG13CMOS5L |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | uilt the GDS, passed the precheck 10 of 10 (the KLayout SG13CMOS5L DRC a |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | 2_44310801964)) and the gate-level test 19 of 19; `541256c` is an earlie |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | 0801964)) and the gate-level test 19 of 19; `541256c` is an earlier comm |
| `docs/revisions.md:135` | 1.0 | not generated: no ledger entry |  | ` gave some SRAM macros their read data 1.0 ns after the clock, the simul |
| `docs/revisions.md:135` | 2.3 | not generated: no ledger entry |  | default, instead of the SDF delay (fast 2.3, typ 3.8, slow 6.3 ns): the s |
| `docs/revisions.md:135` | 3.8 | not generated: no ledger entry |  | instead of the SDF delay (fast 2.3, typ 3.8, slow 6.3 ns): the self test  |
| `docs/revisions.md:135` | 6.3 | not generated: no ledger entry |  |  the SDF delay (fast 2.3, typ 3.8, slow 6.3 ns): the self test put the SR |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  |  `2ad37f2` passes again: `test/test.py` 19 of 19 and the fine USB edges  |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | 7f2` passes again: `test/test.py` 19 of 19 and the fine USB edges in eac |
| `docs/revisions.md:135` | 5 | not generated: no ledger entry |  |  in each corner, and `test/test_sdf.py` 5 of 5, its SRAM read delays wi |
| `docs/revisions.md:135` | 5 | not generated: no ledger entry |  | ach corner, and `test/test_sdf.py` 5 of 5, its SRAM read delays within  |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | py` 5 of 5, its SRAM read delays within 10 ps of the SDF ([revisions.md] |
| `docs/revisions.md:135` | 44219377734 | not generated: no ledger entry |  | l Tiny Tapeout flow: GitHub Actions run 44219377734 on branch `ci/f5t-d66` (`834e |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | 7a`) built the GDS, passed the precheck 10 of 10 (the KLayout SG13CMOS5L |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | uilt the GDS, passed the precheck 10 of 10 (the KLayout SG13CMOS5L DRC a |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | DRC among them) and the gate-level test 19 of 19.<br>The local LibreLane |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | ong them) and the gate-level test 19 of 19.<br>The local LibreLane 3.1.0 |
| `docs/revisions.md:135` | 3.1 | not generated: no ledger entry |  | l test 19 of 19.<br>The local LibreLane 3.1.0.dev4 run of the same commit |
| `docs/revisions.md:135` | 1.330 | not generated: no ledger entry |  | tup or hold violation in signoff (setup 1.330 ns slow, hold 0.046 ns fast), |
| `docs/revisions.md:135` | 0.046 | not generated: no ledger entry |  | n in signoff (setup 1.330 ns slow, hold 0.046 ns fast), LVS without a diffe |
| `docs/revisions.md:135` | 59.5 | not generated: no ledger entry |  | global routing without overflow (Metal3 59.5 %); the project's own stricte |
| `docs/revisions.md:135` | 0.149 | not generated: no ledger entry |  |  in the slow and typical corners (worst 0.149 ns over the limit).<br>Its ne |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | h the SDF of each of the three corners (19 of 19, fine USB edges include |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | SDF of each of the three corners (19 of 19, fine USB edges included) and |
| `docs/revisions.md:135` | 0.10 | not generated: no ledger entry |  |  the XSim timing check of hold with the 0.10 ns margin of signoff (no viol |
| `docs/revisions.md:135` | 0.867 | not generated: no ledger entry |  | e violation in the three corners (setup 0.867 ns slow, hold 0.074 ns fast), |
| `docs/revisions.md:135` | 0.074 | not generated: no ledger entry |  | hree corners (setup 0.867 ns slow, hold 0.074 ns fast), utilization 65.9 %, |
| `docs/revisions.md:135` | 65.9 | not generated: no ledger entry |  |  slow, hold 0.074 ns fast), utilization 65.9 %, gate-level 19 of 19, Tiny  |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | s fast), utilization 65.9 %, gate-level 19 of 19, Tiny Tapeout precheck  |
| `docs/revisions.md:135` | 19 | not generated: no ledger entry |  | ), utilization 65.9 %, gate-level 19 of 19, Tiny Tapeout precheck 10 of  |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | e-level 19 of 19, Tiny Tapeout precheck 10 of 10 (local, dev4 PDK 89d42e |
| `docs/revisions.md:135` | 10 | not generated: no ledger entry |  | l 19 of 19, Tiny Tapeout precheck 10 of 10 (local, dev4 PDK 89d42ee6, yo |
| `docs/revisions.md:135` | 0.63 | not generated: no ledger entry |  | (local, dev4 PDK 89d42ee6, yowasp-yosys 0.63, KLayout 0.30.8: no SG13CMOS5 |
| `docs/revisions.md:135` | 0.30 | not generated: no ledger entry |  | DK 89d42ee6, yowasp-yosys 0.63, KLayout 0.30.8: no SG13CMOS5L DRC item); ` |
| `docs/revisions.md:135` | 6 | not generated: no ledger entry |  | item); `tools/hard_gate.py` fails it on 6 GRT-0273 warnings and a globa |
| `docs/revisions.md:135` | 23 | not generated: no ledger entry |  | rnings and a global routing overflow of 23<br>Run H5 (46 taps, fine USB  |
| `docs/revisions.md:135` | 46 | not generated: no ledger entry |  | lobal routing overflow of 23<br>Run H5 (46 taps, fine USB edges): preche |
| `docs/revisions.md:135` | 0.287 | ledger mention (derived) | `h5_setup_ws_ns` | fine USB edges): precheck passed, setup 0.287 ns, hold 0.080 ns, netlist pr |
| `docs/revisions.md:135` | 0.080 | ledger mention (derived) | `h5_hold_ws_ns` | : precheck passed, setup 0.287 ns, hold 0.080 ns, netlist proved equivalent |
| `docs/revisions.md:139` | 15 | not generated: no ledger entry |  | dc3a` also by the shift unit): bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRA |
| `docs/revisions.md:139` | 0 | not generated: no ledger entry |  | o by the shift unit): bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRAM self t |
| `docs/revisions.md:139` | 1 | not generated: no ledger entry |  |  shift unit): bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRAM self test 10 o |
| `docs/revisions.md:139` | 10 | not generated: no ledger entry |  | ASS, 0 FAIL, 1 SKIP, the SRAM self test 10 of 10, and USB, CAN, 10BASE-T |
| `docs/revisions.md:139` | 10 | not generated: no ledger entry |  |  FAIL, 1 SKIP, the SRAM self test 10 of 10, and USB, CAN, 10BASE-T trans |
| `docs/revisions.md:139` | 12.5 | not generated: no ledger entry |  | c3de`): the shift unit as SPI master at 12.5 MHz, mode 3, against an STM32 |
| `docs/revisions.md:139` | 3 | not generated: no ledger entry |  | ft unit as SPI master at 12.5 MHz, mode 3, against an STM32G474, MOSI 3 |
| `docs/revisions.md:139` | 30 | not generated: no ledger entry |  | MHz, mode 3, against an STM32G474, MOSI 30 of 30 transfers of 32 bytes a |
| `docs/revisions.md:139` | 30 | not generated: no ledger entry |  | ode 3, against an STM32G474, MOSI 30 of 30 transfers of 32 bytes and MIS |
| `docs/revisions.md:139` | 32 | not generated: no ledger entry |  | n STM32G474, MOSI 30 of 30 transfers of 32 bytes and MISO 10 of 10 at sa |
| `docs/revisions.md:139` | 10 | not generated: no ledger entry |  | 30 of 30 transfers of 32 bytes and MISO 10 of 10 at sample delays 1 and  |
| `docs/revisions.md:139` | 10 | not generated: no ledger entry |  | 30 transfers of 32 bytes and MISO 10 of 10 at sample delays 1 and 2, the |
| `docs/revisions.md:139` | 1 | not generated: no ledger entry |  | ytes and MISO 10 of 10 at sample delays 1 and 2, then for 24 hours with |
| `docs/revisions.md:139` | 2 | not generated: no ledger entry |  | nd MISO 10 of 10 at sample delays 1 and 2, then for 24 hours with the G |
| `docs/revisions.md:139` | 24 | not generated: no ledger entry |  | f 10 at sample delays 1 and 2, then for 24 hours with the G474 as a slav |
| `docs/revisions.md:139` | 20 | not generated: no ledger entry |  | e chip's CS as the G474's hardware NSS (20 of 20 with CS, `ff` 10 of 10  |
| `docs/revisions.md:139` | 20 | not generated: no ledger entry |  | 's CS as the G474's hardware NSS (20 of 20 with CS, `ff` 10 of 10 withou |
| `docs/revisions.md:139` | 10 | not generated: no ledger entry |  | 's hardware NSS (20 of 20 with CS, `ff` 10 of 10 without), and as SPI de |
| `docs/revisions.md:139` | 10 | not generated: no ledger entry |  | dware NSS (20 of 20 with CS, `ff` 10 of 10 without), and as SPI device a |
| `docs/revisions.md:139` | 9 | not generated: no ledger entry |  | 10 of 10 without), and as SPI device at 9 MHz (260 of 260 with the G474 |
| `docs/revisions.md:139` | 260 | marked | `su_spi_device_med_9mhz_right` | 0 without), and as SPI device at 9 MHz (260 of 260 with the G474's pins a |
| `docs/revisions.md:139` | 260 | not generated: no ledger entry |  | ut), and as SPI device at 9 MHz (260 of 260 with the G474's pins at mediu |
| `docs/revisions.md:139` | 250 | not generated: no ledger entry |  | `usb_dev.pe`) and CAN with the KD240 at 250 and 500 kbit/s, the chip's 4  |
| `docs/revisions.md:139` | 500 | not generated: no ledger entry |  | .pe`) and CAN with the KD240 at 250 and 500 kbit/s, the chip's 4 frames a |
| `docs/revisions.md:139` | 4 | marked | `sub_can500_kd_rx` | KD240 at 250 and 500 kbit/s, the chip's 4 frames acked and received, th |
| `docs/revisions.md:139` | 3 | marked | `sub_can500_chip_rx` |  frames acked and received, the KD240's 3 of 3 received, no error; SWD, |
| `docs/revisions.md:139` | 3 | not generated: no ledger entry |  | es acked and received, the KD240's 3 of 3 received, no error; SWD, the  |
| `docs/revisions.md:139` | 20 | marked | `sub_swd_dpidr_pass` |  reading an STM32G474 (DPIDR 0x2BA01477 20 of 20, CPUID and DBGMCU_IDCOD |
| `docs/revisions.md:139` | 20 | not generated: no ledger entry |  | ng an STM32G474 (DPIDR 0x2BA01477 20 of 20, CPUID and DBGMCU_IDCODE thro |
| `docs/revisions.md:139` | 20 | marked | `sub_eth_run2_captured` | 10BASE-T transmit to a PC network card (20 of 20 frames captured with th |
| `docs/revisions.md:139` | 20 | not generated: no ledger entry |  | -T transmit to a PC network card (20 of 20 frames captured with the link |
| `docs/revisions.md:139` | 19 | not generated: no ledger entry |  | WD against real devices (2026-11-18 and 19).<br>One-core RTL: self test, |
| `docs/revisions.md:139` | 279 | marked | `board_int3_pass` | 18 and 19).<br>One-core RTL: self test, 279 passes, 0 fails; older RTL: 8 |
| `docs/revisions.md:139` | 0 | not generated: no ledger entry |  | br>One-core RTL: self test, 279 passes, 0 fails; older RTL: 8 hours, 1, |
| `docs/revisions.md:139` | 8 | not generated: no ledger entry |  | f test, 279 passes, 0 fails; older RTL: 8 hours, 1,252,406 passes, 0 fa |
| `docs/revisions.md:139` | 1,252,406 | marked | `soak_1110e_pass_last_sample` | 79 passes, 0 fails; older RTL: 8 hours, 1,252,406 passes, 0 fails, and the laun |
| `docs/revisions.md:139` | 0 | not generated: no ledger entry |  | ; older RTL: 8 hours, 1,252,406 passes, 0 fails, and the launcher sweep |
| `docs/revisions.md:149` | 11.0 | not generated: no ledger entry |  | hanged since `f08b33c`), Icarus Verilog 11.0, cocotb 2.0.1. Every cocotb t |
| `docs/revisions.md:149` | 2.0 | not generated: no ledger entry |  | `f08b33c`), Icarus Verilog 11.0, cocotb 2.0.1. Every cocotb test below pa |
| `docs/revisions.md:149` | 15 | not generated: no ledger entry |  | that one test on a shared machine (load 15 to 25); decoding all cases, t |
| `docs/revisions.md:149` | 25 | not generated: no ledger entry |  | ne test on a shared machine (load 15 to 25); decoding all cases, the boa |
| `docs/revisions.md:149` | 16 | not generated: no ledger entry |  | he board captures and the controls took 16 s more. / Case / cocotb test |
| `docs/revisions.md:153` | 9 | not generated: no ledger entry |  | uart` with the format of each segment / 9 formats (8N1 500 k, 8E1, 8O2, |
| `docs/revisions.md:153` | 500 | not generated: no ledger entry |  | format of each segment / 9 formats (8N1 500 k, 8E1, 8O2, 7E1, 7O2, 6N2, 6 |
| `docs/revisions.md:153` | 83.3 | not generated: no ledger entry |  |  8E1, 8O2, 7E1, 7O2, 6N2, 6E1, 5O1, 5N2 83.3 k): 36 bytes the chip sent on |
| `docs/revisions.md:153` | 36 | not generated: no ledger entry |  | , 7E1, 7O2, 6N2, 6E1, 5O1, 5N2 83.3 k): 36 bytes the chip sent on P0, 27 |
| `docs/revisions.md:153` | 27 | not generated: no ledger entry |  |  83.3 k): 36 bytes the chip sent on P0, 27 bytes the model sent on P1 ag |
| `docs/revisions.md:153` | 63 | not generated: no ledger entry |  | against the chip's own receive report / 63 of 63 bytes / 24 / / SPI / `t |
| `docs/revisions.md:153` | 63 | not generated: no ledger entry |  | t the chip's own receive report / 63 of 63 bytes / 24 / / SPI / `test.te |
| `docs/revisions.md:153` | 24 | not generated: no ledger entry |  | s own receive report / 63 of 63 bytes / 24 / / SPI / `test.test_spi_mast |
| `docs/revisions.md:154` | 0 | not generated: no ledger entry |  | I / `test.test_spi_master` / `spi` mode 0 / MOSI from the chip, MISO fr |
| `docs/revisions.md:154` | 6 | not generated: no ledger entry |  | SI from the chip, MISO from the model / 6 of 6 bytes / 4 / / I2C / `tes |
| `docs/revisions.md:154` | 6 | not generated: no ledger entry |  | om the chip, MISO from the model / 6 of 6 bytes / 4 / / I2C / `test_i2c |
| `docs/revisions.md:154` | 4 | not generated: no ledger entry |  | p, MISO from the model / 6 of 6 bytes / 4 / / I2C / `test_i2c_master_de |
| `docs/revisions.md:155` | 13 | not generated: no ledger entry |  |  / `i2c` / START, repeated START, STOP, 13 address and data bytes with t |
| `docs/revisions.md:155` | 20 | not generated: no ledger entry |  | ss and data bytes with their ACK/NACK / 20 of 20 tokens / 17 / / CAN / ` |
| `docs/revisions.md:155` | 20 | not generated: no ledger entry |  |  data bytes with their ACK/NACK / 20 of 20 tokens / 17 / / CAN / `test_c |
| `docs/revisions.md:155` | 17 | not generated: no ledger entry |  | with their ACK/NACK / 20 of 20 tokens / 17 / / CAN / `test_can_tx` / `ca |
| `docs/revisions.md:156` | 125 | not generated: no ledger entry |  | / CAN / `test_can_tx` / `can`, 125 kbit/s, 75 % / 6 frames: iden |
| `docs/revisions.md:156` | 75 | not generated: no ledger entry |  | AN / `test_can_tx` / `can`, 125 kbit/s, 75 % / 6 frames: identifier, DLC |
| `docs/revisions.md:156` | 6 | not generated: no ledger entry |  | est_can_tx` / `can`, 125 kbit/s, 75 % / 6 frames: identifier, DLC, 31 d |
| `docs/revisions.md:156` | 31 | not generated: no ledger entry |  | it/s, 75 % / 6 frames: identifier, DLC, 31 data bytes, CRC field, ACK sl |
| `docs/revisions.md:156` | 6 | not generated: no ledger entry |  | ot (one frame without ACK on purpose) / 6 of 6 frames / 30 / / USB low  |
| `docs/revisions.md:156` | 6 | not generated: no ledger entry |  | ne frame without ACK on purpose) / 6 of 6 frames / 30 / / USB low speed |
| `docs/revisions.md:156` | 30 | not generated: no ledger entry |  | thout ACK on purpose) / 6 of 6 frames / 30 / / USB low speed / `test_usb |
| `docs/revisions.md:157` | 5 | not generated: no ledger entry |  | _tx` / `usb_signalling`, `usb_packet` / 5 packets (SETUP, ACK, DATA1, t |
| `docs/revisions.md:157` | 33 | not generated: no ledger entry |  | e bytes with CRC5/CRC16, no CRC error / 33 of 33 bytes / 9 / / PS/2 / `t |
| `docs/revisions.md:157` | 33 | not generated: no ledger entry |  | s with CRC5/CRC16, no CRC error / 33 of 33 bytes / 9 / / PS/2 / `test_ps |
| `docs/revisions.md:157` | 9 | not generated: no ledger entry |  | /CRC16, no CRC error / 33 of 33 bytes / 9 / / PS/2 / `test_ps2_device_k |
| `docs/revisions.md:158` | 15 | not generated: no ledger entry |  | rd to host: BAT, make and break codes / 15 of 15 bytes with one CLK puls |
| `docs/revisions.md:158` | 15 | not generated: no ledger entry |  | host: BAT, make and break codes / 15 of 15 bytes with one CLK pulse adde |
| `docs/revisions.md:158` | 12 | not generated: no ledger entry |  | h one CLK pulse added after each frame (12 decoded, 1 right, as recorded |
| `docs/revisions.md:158` | 1 | not generated: no ledger entry |  | lse added after each frame (12 decoded, 1 right, as recorded; see below |
| `docs/revisions.md:158` | 111 | not generated: no ledger entry |  | ded, 1 right, as recorded; see below) / 111 / / Modbus RTU / `test_modbus |
| `docs/revisions.md:159` | 3 | not generated: no ledger entry |  | _modbus_19200` / `uart` 8E1, `modbus` / 3 requests from the model (24 b |
| `docs/revisions.md:159` | 24 | not generated: no ledger entry |  | , `modbus` / 3 requests from the model (24 bytes) and 2 responses from t |
| `docs/revisions.md:159` | 2 | not generated: no ledger entry |  |  requests from the model (24 bytes) and 2 responses from the chip (17 b |
| `docs/revisions.md:159` | 17 | not generated: no ledger entry |  | 4 bytes) and 2 responses from the chip (17 bytes); the third request is  |
| `docs/revisions.md:159` | 41 | not generated: no ledger entry |  | est is dropped by the chip on purpose / 41 of 41 bytes / 287 / / SWD / ` |
| `docs/revisions.md:159` | 41 | not generated: no ledger entry |  |  dropped by the chip on purpose / 41 of 41 bytes / 287 / / SWD / `test_s |
| `docs/revisions.md:159` | 287 | not generated: no ledger entry |  |  the chip on purpose / 41 of 41 bytes / 287 / / SWD / `test_swd.test_swd_ |
| `docs/revisions.md:160` | 6 | not generated: no ledger entry |  | PIDR read: ACK OK, value `0x0bb11477` / 6 of 6 items / 6 / / JTAG / `te |
| `docs/revisions.md:160` | 6 | not generated: no ledger entry |  | read: ACK OK, value `0x0bb11477` / 6 of 6 items / 6 / / JTAG / `test_jt |
| `docs/revisions.md:160` | 6 | not generated: no ledger entry |  | OK, value `0x0bb11477` / 6 of 6 items / 6 / / JTAG / `test_jtag_single_ |
| `docs/revisions.md:161` | 36 | not generated: no ledger entry |  | TAG / `test_jtag_single_tap` / `jtag` / 36 IR and DR scans, every TDI an |
| `docs/revisions.md:161` | 3,242 | not generated: no ledger entry |  | t from the test's seed and TAP rules) / 3,242 of 3,242 bits / 47 / / SPI fl |
| `docs/revisions.md:161` | 3,242 | not generated: no ledger entry |  | e test's seed and TAP rules) / 3,242 of 3,242 bits / 47 / / SPI flash (W25Q |
| `docs/revisions.md:161` | 47 | not generated: no ledger entry |  |  and TAP rules) / 3,242 of 3,242 bits / 47 / / SPI flash (W25Q) / `test_ |
| `docs/revisions.md:162` | 7 | not generated: no ledger entry |  | est_w25q_linux_order` / `spi` per CS# / 7 command frames: command byte  |
| `docs/revisions.md:162` | 131 | not generated: no ledger entry |  |  7 command frames: command byte and the 131 data bytes read back (ID, 0Bh |
| `docs/revisions.md:162` | 21 | not generated: no ledger entry |  | ytes read back (ID, 0Bh and 03h reads); 21 status polls shown / 138 of 1 |
| `docs/revisions.md:162` | 138 | not generated: no ledger entry |  | and 03h reads); 21 status polls shown / 138 of 138 bytes / 38 / / MDIO /  |
| `docs/revisions.md:162` | 138 | not generated: no ledger entry |  |  reads); 21 status polls shown / 138 of 138 bytes / 38 / / MDIO / `test_m |
| `docs/revisions.md:162` | 38 | not generated: no ledger entry |  | status polls shown / 138 of 138 bytes / 38 / / MDIO / `test_mdio.test_md |
| `docs/revisions.md:163` | 34 | not generated: no ledger entry |  | sta` / `mdio` (FST dump, exact times) / 34 Clause 22 frames: PHY, regist |
| `docs/revisions.md:163` | 22 | not generated: no ledger entry |  | io` (FST dump, exact times) / 34 Clause 22 frames: PHY, register, read o |
| `docs/revisions.md:163` | 16 | not generated: no ledger entry |  | 2 frames: PHY, register, read or write, 16-bit data (absent PHYs read FF |
| `docs/revisions.md:163` | 34 | not generated: no ledger entry |  | , 16-bit data (absent PHYs read FFFF) / 34 of 34 frames / 39 / / DMX512  |
| `docs/revisions.md:163` | 34 | not generated: no ledger entry |  | it data (absent PHYs read FFFF) / 34 of 34 frames / 39 / / DMX512 / `tes |
| `docs/revisions.md:163` | 39 | not generated: no ledger entry |  | ent PHYs read FFFF) / 34 of 34 frames / 39 / / DMX512 / `test_dmx_contro |
| `docs/revisions.md:164` | 250 | not generated: no ledger entry |  | timing` / `dmx512` (break, MAB), `uart` 250 kbit/s 8N2 (slots) / 3 packet |
| `docs/revisions.md:164` | 3 | not generated: no ledger entry |  | , MAB), `uart` 250 kbit/s 8N2 (slots) / 3 packets: start code and 8 slo |
| `docs/revisions.md:164` | 8 | not generated: no ledger entry |  | 8N2 (slots) / 3 packets: start code and 8 slots; 4 breaks of 176 us and |
| `docs/revisions.md:164` | 4 | not generated: no ledger entry |  | s) / 3 packets: start code and 8 slots; 4 breaks of 176 us and marks af |
| `docs/revisions.md:164` | 176 | not generated: no ledger entry |  | ts: start code and 8 slots; 4 breaks of 176 us and marks after break of 1 |
| `docs/revisions.md:164` | 16 | not generated: no ledger entry |  | eaks of 176 us and marks after break of 16 us / 27 of 27 bytes, 4 of 4 t |
| `docs/revisions.md:164` | 27 | not generated: no ledger entry |  | 176 us and marks after break of 16 us / 27 of 27 bytes, 4 of 4 times / 3 |
| `docs/revisions.md:164` | 27 | not generated: no ledger entry |  |  and marks after break of 16 us / 27 of 27 bytes, 4 of 4 times / 38 / /  |
| `docs/revisions.md:164` | 4 | not generated: no ledger entry |  |  after break of 16 us / 27 of 27 bytes, 4 of 4 times / 38 / / MIDI / `t |
| `docs/revisions.md:164` | 4 | not generated: no ledger entry |  | r break of 16 us / 27 of 27 bytes, 4 of 4 times / 38 / / MIDI / `test_m |
| `docs/revisions.md:164` | 38 | not generated: no ledger entry |  |  16 us / 27 of 27 bytes, 4 of 4 times / 38 / / MIDI / `test_midi_tx` / ` |
| `docs/revisions.md:165` | 31,250 | not generated: no ledger entry |  | / MIDI / `test_midi_tx` / `uart` 31,250 bit/s, `midi` / 66 bytes with |
| `docs/revisions.md:165` | 66 | not generated: no ledger entry |  | idi_tx` / `uart` 31,250 bit/s, `midi` / 66 bytes with running status, Sy |
| `docs/revisions.md:165` | 6 | not generated: no ledger entry |  | 66 bytes with running status, SysEx and 6 real-time bytes inside messag |
| `docs/revisions.md:165` | 23 | not generated: no ledger entry |  |  and 6 real-time bytes inside messages; 23 messages / 66 of 66 bytes, 23 |
| `docs/revisions.md:165` | 66 | not generated: no ledger entry |  | me bytes inside messages; 23 messages / 66 of 66 bytes, 23 messages and  |
| `docs/revisions.md:165` | 66 | not generated: no ledger entry |  | es inside messages; 23 messages / 66 of 66 bytes, 23 messages and 6 real |
| `docs/revisions.md:165` | 23 | not generated: no ledger entry |  | messages; 23 messages / 66 of 66 bytes, 23 messages and 6 real-time byte |
| `docs/revisions.md:165` | 6 | not generated: no ledger entry |  | sages / 66 of 66 bytes, 23 messages and 6 real-time bytes / 227 / / RC- |
| `docs/revisions.md:165` | 227 | not generated: no ledger entry |  | es, 23 messages and 6 real-time bytes / 227 / / RC-5 / `test_ir.test_rc5_ |
| `docs/revisions.md:166` | 3 | not generated: no ledger entry |  | _tx` / `ir_rc5` extended, envelope P1 / 3 frames (toggle, address, comm |
| `docs/revisions.md:166` | 53 | not generated: no ledger entry |  | P1 / 3 frames (toggle, address, command 53, then RC-5X command 100 twice |
| `docs/revisions.md:166` | 100 | not generated: no ledger entry |  | address, command 53, then RC-5X command 100 twice) / 3 of 3 frames, each  |
| `docs/revisions.md:166` | 3 | not generated: no ledger entry |  | and 53, then RC-5X command 100 twice) / 3 of 3 frames, each in its own  |
| `docs/revisions.md:166` | 3 | not generated: no ledger entry |  | 3, then RC-5X command 100 twice) / 3 of 3 frames, each in its own windo |
| `docs/revisions.md:166` | 2 | not generated: no ledger entry |  |  3 of 3 frames, each in its own window (2 of 3 from the whole line; see |
| `docs/revisions.md:166` | 3 | not generated: no ledger entry |  |  3 frames, each in its own window (2 of 3 from the whole line; see belo |
| `docs/revisions.md:166` | 525 | not generated: no ledger entry |  |  of 3 from the whole line; see below) / 525 / / 1-Wire / `test_ow_rom_and |
| `docs/revisions.md:167` | 1 | not generated: no ledger entry |  | / 1-Wire / `test_ow_rom_and_scrat |
| `docs/revisions.md:167` | 5 | not generated: no ledger entry |  | _rom_and_scratchpad` / `onewire_link` / 5 resets with presence, then 47 |
| `docs/revisions.md:167` | 47 | not generated: no ledger entry |  | re_link` / 5 resets with presence, then 47 bytes: Read ROM, scratchpad r |
| `docs/revisions.md:167` | 47 | not generated: no ledger entry |  | lipped on purpose by the device model / 47 of 47 bytes, 5 of 5 presence  |
| `docs/revisions.md:167` | 47 | not generated: no ledger entry |  |  on purpose by the device model / 47 of 47 bytes, 5 of 5 presence / 219  |
| `docs/revisions.md:167` | 5 | not generated: no ledger entry |  | e by the device model / 47 of 47 bytes, 5 of 5 presence / 219 / / Wiega |
| `docs/revisions.md:167` | 5 | not generated: no ledger entry |  | the device model / 47 of 47 bytes, 5 of 5 presence / 219 / / Wiegand /  |
| `docs/revisions.md:167` | 219 | not generated: no ledger entry |  | del / 47 of 47 bytes, 5 of 5 presence / 219 / / Wiegand / `test_wiegand.t |
| `docs/revisions.md:168` | 26 | not generated: no ledger entry |  | egand_reader_default` / `wiegand` / one 26-bit message (facility 123, ca |
| `docs/revisions.md:168` | 123 | not generated: no ledger entry |  | wiegand` / one 26-bit message (facility 123, card 45678) / 26 of 26 bits  |
| `docs/revisions.md:168` | 45678 | not generated: no ledger entry |  |  one 26-bit message (facility 123, card 45678) / 26 of 26 bits / 345 / / NE |
| `docs/revisions.md:168` | 26 | not generated: no ledger entry |  | it message (facility 123, card 45678) / 26 of 26 bits / 345 / / NEC infr |
| `docs/revisions.md:168` | 26 | not generated: no ledger entry |  | sage (facility 123, card 45678) / 26 of 26 bits / 345 / / NEC infrared / |
| `docs/revisions.md:168` | 345 | not generated: no ledger entry |  | lity 123, card 45678) / 26 of 26 bits / 345 / / NEC infrared / `test_ir.t |
| `docs/revisions.md:169` | 4 | not generated: no ledger entry |  | hip (its report), and one repeat code / 4 of 4 bytes, 1 of 1 repeat / 4 |
| `docs/revisions.md:169` | 4 | not generated: no ledger entry |  | its report), and one repeat code / 4 of 4 bytes, 1 of 1 repeat / 433 /  |
| `docs/revisions.md:169` | 1 | not generated: no ledger entry |  | t), and one repeat code / 4 of 4 bytes, 1 of 1 repeat / 433 / / I2C EEP |
| `docs/revisions.md:169` | 1 | not generated: no ledger entry |  | nd one repeat code / 4 of 4 bytes, 1 of 1 repeat / 433 / / I2C EEPROM / |
| `docs/revisions.md:169` | 433 | not generated: no ledger entry |  | at code / 4 of 4 bytes, 1 of 1 repeat / 433 / / I2C EEPROM / `test_eeprom |
| `docs/revisions.md:170` | 68 | not generated: no ledger entry |  | 24 sequence against the chip's 24LC02B: 68 tokens of the acknowledged tr |
| `docs/revisions.md:170` | 8 | not generated: no ledger entry |  | kens of the acknowledged transfers, and 8 control bytes not acknowledge |
| `docs/revisions.md:170` | 68 | not generated: no ledger entry |  | les (as many as the test's retry log) / 68 of 68 tokens, 8 of 8 / 110 /  |
| `docs/revisions.md:170` | 68 | not generated: no ledger entry |  | s many as the test's retry log) / 68 of 68 tokens, 8 of 8 / 110 / / LIN  |
| `docs/revisions.md:170` | 8 | not generated: no ledger entry |  | he test's retry log) / 68 of 68 tokens, 8 of 8 / 110 / / LIN / `test_li |
| `docs/revisions.md:170` | 8 | not generated: no ledger entry |  | st's retry log) / 68 of 68 tokens, 8 of 8 / 110 / / LIN / `test_lin_loo |
| `docs/revisions.md:170` | 110 | not generated: no ledger entry |  |  retry log) / 68 of 68 tokens, 8 of 8 / 110 / / LIN / `test_lin_loopback` |
| `docs/revisions.md:171` | 19,200 | not generated: no ledger entry |  | / LIN / `test_lin_loopback` / `uart` 19,200 bit/s, `lin` / 8 frames on on |
| `docs/revisions.md:171` | 8 | not generated: no ledger entry |  | oopback` / `uart` 19,200 bit/s, `lin` / 8 frames on one wire (sync, PID |
| `docs/revisions.md:171` | 54 | not generated: no ledger entry |  | ame with a wrong checksum on purpose) / 54 of 54 bytes / 183 / / HDMI-CE |
| `docs/revisions.md:171` | 54 | not generated: no ledger entry |  | th a wrong checksum on purpose) / 54 of 54 bytes / 183 / / HDMI-CEC / `t |
| `docs/revisions.md:171` | 183 | not generated: no ledger entry |  | checksum on purpose) / 54 of 54 bytes / 183 / / HDMI-CEC / `test_cec.test |
| `docs/revisions.md:172` | 40 | not generated: no ledger entry |  | ec` / the chip's Give Physical Address (40 83) to the TV model and the T |
| `docs/revisions.md:172` | 83 | not generated: no ledger entry |  |  / the chip's Give Physical Address (40 83) to the TV model and the TV's |
| `docs/revisions.md:172` | 04 | not generated: no ledger entry |  |  TV model and the TV's polling message (04) to the chip, with EOM and AC |
| `docs/revisions.md:172` | 3 | not generated: no ledger entry |  |  chip, with EOM and ACK of each block / 3 of 3 blocks (the dump is held |
| `docs/revisions.md:172` | 3 | not generated: no ledger entry |  | , with EOM and ACK of each block / 3 of 3 blocks (the dump is held idle |
| `docs/revisions.md:172` | 5 | not generated: no ledger entry |  |  / 3 of 3 blocks (the dump is held idle 5 ms past the end of the test;  |
| `docs/revisions.md:172` | 468 | not generated: no ledger entry |  |  past the end of the test; see below) / 468 / / DALI / `test_dali_realtim |
| `docs/revisions.md:173` | 3 | not generated: no ledger entry |  |  DALI / `test_dali_realtime` / `dali` / 3 forward frames from the maste |
| `docs/revisions.md:173` | 345 | not generated: no ledger entry |  | st with every half bit jittered between 345 and 485 us) and the chip gear |
| `docs/revisions.md:173` | 485 | not generated: no ledger entry |  | every half bit jittered between 345 and 485 us) and the chip gear's 2 bac |
| `docs/revisions.md:173` | 2 | not generated: no ledger entry |  | een 345 and 485 us) and the chip gear's 2 backward frames (level 0x80,  |
| `docs/revisions.md:173` | 3 | not generated: no ledger entry |  | ward frames (level 0x80, status 0x24) / 3 of 3 forward, 2 of 2 backward |
| `docs/revisions.md:173` | 3 | not generated: no ledger entry |  | frames (level 0x80, status 0x24) / 3 of 3 forward, 2 of 2 backward / 46 |
| `docs/revisions.md:173` | 2 | not generated: no ledger entry |  | el 0x80, status 0x24) / 3 of 3 forward, 2 of 2 backward / 466 / / WS281 |
| `docs/revisions.md:173` | 2 | not generated: no ledger entry |  | 80, status 0x24) / 3 of 3 forward, 2 of 2 backward / 466 / / WS2812B /  |
| `docs/revisions.md:173` | 466 | not generated: no ledger entry |  | 24) / 3 of 3 forward, 2 of 2 backward / 466 / / WS2812B / `test_ws2812_fr |
| `docs/revisions.md:174` | 3 | not generated: no ledger entry |  | est_ws2812_frames` / `rgb_led_ws281x` / 3 frames of 4 LEDs / no: the de |
| `docs/revisions.md:174` | 4 | not generated: no ledger entry |  | rames` / `rgb_led_ws281x` / 3 frames of 4 LEDs / no: the decoder's 50 % |
| `docs/revisions.md:174` | 50 | not generated: no ledger entry |  |  3 frames of 4 LEDs / no: the decoder's 50 % duty rule (see below) / 20  |
| `docs/revisions.md:174` | 20 | not generated: no ledger entry |  |  decoder's 50 % duty rule (see below) / 20 / 21 of the 22 protocols agr |
| `docs/revisions.md:176` | 21 | not generated: no ledger entry |  | 21 of the 22 protocols agree byt |
| `docs/revisions.md:176` | 22 | not generated: no ledger entry |  | 21 of the 22 protocols agree byte by byte. |
| `docs/revisions.md:180` | 2 | not generated: no ledger entry |  | `fpga/gen_script.py` sections 2 to 4 on the ZCU104 (UART 500  |
| `docs/revisions.md:180` | 4 | not generated: no ledger entry |  | `fpga/gen_script.py` sections 2 to 4 on the ZCU104 (UART 500 kbit/ |
| `docs/revisions.md:180` | 500 | not generated: no ledger entry |  | py` sections 2 to 4 on the ZCU104 (UART 500 kbit/s on P0/P1, SPI mode 0 o |
| `docs/revisions.md:180` | 0 | not generated: no ledger entry |  | 104 (UART 500 kbit/s on P0/P1, SPI mode 0 on P2 to P5, I2C about 100 kH |
| `docs/revisions.md:180` | 100 | not generated: no ledger entry |  | 0/P1, SPI mode 0 on P2 to P5, I2C about 100 kHz on P6/P7): / Capture / U |
| `docs/revisions.md:184` | 512 | not generated: no ledger entry |  | / bit 1110e (512-word design), `evidence/board |
| `docs/revisions.md:184` | 00 | not generated: no ledger entry |  | , `evidence/board_1110e_selftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 /  |
| `docs/revisions.md:184` | 01 | not generated: no ledger entry |  | idence/board_1110e_selftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 / S 42W |
| `docs/revisions.md:184` | 12 | not generated: no ledger entry |  | e/board_1110e_selftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A |
| `docs/revisions.md:184` | 70 | not generated: no ledger entry |  | d_1110e_selftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A+A C3+ |
| `docs/revisions.md:184` | 01 | not generated: no ledger entry |  | ftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of  |
| `docs/revisions.md:184` | 5 | not generated: no ledger entry |  | E 70 / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of 5 / / bit of `int1` of 202 |
| `docs/revisions.md:184` | 5 | not generated: no ledger entry |  | / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of 5 / / bit of `int1` of 2026-11- |
| `docs/revisions.md:185` | 41 | not generated: no ledger entry |  | dence/receipts/sigrok_20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / |
| `docs/revisions.md:185` | 00 | not generated: no ledger entry |  | receipts/sigrok_20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED |
| `docs/revisions.md:185` | 42 | not generated: no ledger entry |  | pts/sigrok_20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / |
| `docs/revisions.md:185` | 01 | not generated: no ledger entry |  | grok_20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / S 42W |
| `docs/revisions.md:185` | 12 | not generated: no ledger entry |  | 20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A |
| `docs/revisions.md:185` | 70 | not generated: no ledger entry |  | 11.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A+A C3+ |
| `docs/revisions.md:185` | 01 | not generated: no ledger entry |  |  41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of  |
| `docs/revisions.md:185` | 5 | not generated: no ledger entry |  | E 70 / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of 5 / ### Controls of 2026- |
| `docs/revisions.md:185` | 5 | not generated: no ledger entry |  | / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of 5 / ### Controls of 2026-11-11 |
| `docs/revisions.md:198` | 5 | not generated: no ledger entry |  | 5 of 5 broken waveforms are fla |
| `docs/revisions.md:198` | 5 | not generated: no ledger entry |  | 5 of 5 broken waveforms are flagged, |
