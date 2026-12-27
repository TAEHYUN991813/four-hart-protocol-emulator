# Numbers of the first screen and how each is checked

Written by `python3 tools/readme_numbers.py inventory`; `check` fails when this page is not what the tool writes now. Do not edit by hand.

The swept regions: all of `README.md` and `docs/tour.md`, the first two tables of `docs/overview.md` (results and the chip at a glance), all of `docs/submission.md` and `docs/submission_details.md` from *Claims and evidence* to its end of *What is not shown*. Left out: numbers in code and code blocks, link targets, dates, and section, claim, item and row numbers.

States:

- **marked**: in a `<!-- num:ID -->` marker; `tools/readme_numbers.py` computes it from the raw file of ledger entry ID and checks or rewrites it.
- **ledger mention (derived)**: not marked, but a mention of a ledger entry with a recipe on a raw file of the repository; `tools/ledger_check.py check` compares it.
- **not generated: ledger `outside`**: the raw log is not in the repository.
- **not generated: ledger `in_repo` / `document_only`**: a file of the repository states it, or only prose does; no recipe.
- **not generated: no ledger entry**: mostly design constants (clock, tiles, widths), counts read from the text of a claim (for example `4 of 4 frames`), versions and run numbers of older layouts; nothing checks these against a raw file.

| State | Numbers |
|---|---|
| ledger mention (derived) | 116 |
| marked | 132 |
| not generated: ledger `in_repo` | 2 |
| not generated: no ledger entry | 1277 |

| Where | Number | State | Ledger entry | Context |
|---|---|---|---|---|
| `README.md:8` | 31 | not generated: no ledger entry |  | e protocols that the competition names, 31 others were drawn with a publ |
| `README.md:8` | 31 | not generated: no ledger entry |  | umber after the circuit was frozen. All 31 pass their tests in simulatio |
| `README.md:14` | 1 | not generated: no ledger entry |  | he host's clock, each changing from bit 1 to bit 2 at another moment. T |
| `README.md:14` | 2 | not generated: no ledger entry |  |  clock, each changing from bit 1 to bit 2 at another moment. The time f |
| `README.md:14` | 1 | not generated: no ledger entry |  | t. The time from the host's read of bit 1, the early end, to its read o |
| `README.md:14` | 2 | not generated: no ledger entry |  | it 1, the early end, to its read of bit 2, the late end, is shaded and  |
| `README.md:18` | 9,388 | not generated: no ledger entry |  | In 9,388 trials with a host that kept  |
| `README.md:18` | 6 | ledger mention (derived) | `ka_read_mean_ns` | ept its moment secret, the answers were 6 ns off on average. That is th |
| `README.md:18` | 26 | not generated: no ledger entry |  | the clock, as most SPI hosts do, it was 26 ns. Two fixed delays, measure |
| `README.md:20` | 31 | not generated: no ledger entry |  | t was not run with this version. Of the 31 others, 17 had not existed be |
| `README.md:20` | 17 | not generated: no ledger entry |  | un with this version. Of the 31 others, 17 had not existed before; 14 ca |
| `README.md:20` | 14 | not generated: no ledger entry |  | e 31 others, 17 had not existed before; 14 came from a list that we had  |
| `README.md:20` | 13 | not generated: no ledger entry |  | m a list that we had written ourselves. 13 of the 31 also ran over real  |
| `README.md:20` | 31 | not generated: no ledger entry |  | hat we had written ourselves. 13 of the 31 also ran over real wires. ## |
| `README.md:26` | 12,000 | not generated: no ledger entry |  | er clock edge, the same setting got all 12,000 reads wrong. The program that |
| `README.md:26` | 1,236,000 | not generated: no ledger entry |  | program that searches first got none of 1,236,000 wrong ([run] (evidence/board_s |
| `README.md:30` | 48 | not generated: no ledger entry |  | the line early enough?** The chip tries 48 moments: first in steps of 80 |
| `README.md:30` | 80 | not generated: no ledger entry |  | hip tries 48 moments: first in steps of 80 ns, then in steps of 20 ns ar |
| `README.md:30` | 20 | not generated: no ledger entry |  | rst in steps of 80 ns, then in steps of 20 ns around the two ends of the |
| `README.md:30` | 5.5 | not generated: no ledger entry |  | e chip was right as an SPI device up to 5.5 MHz, the fastest clock that w |
| `README.md:30` | 2.25 | not generated: no ledger entry |  | s without it made their first errors at 2.25, 4.5 and 5.0 MHz ([table] (doc |
| `README.md:30` | 4.5 | not generated: no ledger entry |  | out it made their first errors at 2.25, 4.5 and 5.0 MHz ([table] (docs/wri |
| `README.md:30` | 5.0 | not generated: no ledger entry |  | ade their first errors at 2.25, 4.5 and 5.0 MHz ([table] (docs/writeup.md# |
| `README.md:32` | 4.5 | not generated: no ledger entry |  |  recordings of the same SPI transfer at 4.5 MHz, a few clocks each. Left, |
| `README.md:32` | 120 | not generated: no ledger entry |  | e the search: the chip changes its data 120 ns after the clock falls, jus |
| `README.md:32` | 60 | not generated: no ledger entry |  | r the search: the chip changes its data 60 ns before the clock falls, lo |
| `README.md:34` | 4.5 | not generated: no ledger entry |  | ecorded in Vivado, with an SPI clock of 4.5 MHz (SCK). Before the search  |
| `README.md:34` | 60 | not generated: no ledger entry |  | d. After the search it changes the line 60 ns *before* the clock falls.  |
| `README.md:42` | 64 | not generated: no ledger entry |  | aken off; they were measured before, in 64 trials with known numbers: / |
| `README.md:44` | 10,000 | ledger mention (derived) | `ka_trials` | / 10,000 trials over real wires / 5,00 |
| `README.md:44` | 5,000 | ledger mention (derived) | `ka_zone_trials` | / 10,000 trials over real wires / 5,000 more, with the read close to  |
| `README.md:46` | 6 | not generated: no ledger entry |  | / 6 ns off on average, 29 ns at w |
| `README.md:46` | 29 | ledger mention (derived) | `ka_read_worst_ns` | / 6 ns off on average, 29 ns at worst / 26 ns off on av |
| `README.md:46` | 26 | not generated: no ledger entry |  | / 6 ns off on average, 29 ns at worst / 26 ns off on average, 85 ns at w |
| `README.md:46` | 85 | ledger mention (derived) | `ka_zone_late_worst_ns` |  29 ns at worst / 26 ns off on average, 85 ns at worst / In 612 of the  |
| `README.md:48` | 612 | not generated: no ledger entry |  | In 612 of the first the hash was fal |
| `README.md:48` | 612 | not generated: no ledger entry |  |  the hash was false on purpose, and all 612 were noticed. Both runs used  |
| `README.md:48` | 0.6 | not generated: no ledger entry |  | ier version of the search, at clocks of 0.6 to 1.1 MHz. It also works wi |
| `README.md:48` | 1.1 | not generated: no ledger entry |  | sion of the search, at clocks of 0.6 to 1.1 MHz. It also works with host |
| `README.md:50` | 1.70 | not generated: no ledger entry |  | em, and ARM's debug probe. Over JTAG at 1.70 MHz, our ordinary program got |
| `README.md:50` | 0 | ledger mention (derived) | `dap_jfind_before` | G at 1.70 MHz, our ordinary program got 0 of 100 starts of OpenOCD righ |
| `README.md:50` | 100 | not generated: no ledger entry |  | 1.70 MHz, our ordinary program got 0 of 100 starts of OpenOCD right on th |
| `README.md:50` | 100 | ledger mention (derived) | `dap_jfind_after` | rts of OpenOCD right on this board, and 100 of 100 after a search; a fixe |
| `README.md:50` | 100 | not generated: no ledger entry |  | OpenOCD right on this board, and 100 of 100 after a search; a fixed earli |
| `README.md:54` | 40 | not generated: no ledger entry |  | t pins, each hart one instruction every 40 ns, whatever the others do. T |
| `README.md:71` | 0 | not generated: no ledger entry |  | it, shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX ma |
| `README.md:71` | 0 | not generated: no ledger entry |  | , shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX make |
| `README.md:71` | 0 | not generated: no ledger entry |  | shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes  |
| `README.md:71` | 1 | not generated: no ledger entry |  | out.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes th |
| `README.md:71` | 0 | not generated: no ledger entry |  | t.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the  |
| `README.md:71` | 0 | not generated: no ledger entry |  | lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the st |
| `README.md:71` | 1 | not generated: no ledger entry |  | b makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop |
| `README.md:71` | 0 | not generated: no ledger entry |  | makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop b |
| `README.md:71` | 2 | not generated: no ledger entry |  |  TX makes the stop bit. Every bit lasts 2 microseconds, the time that t |
| `README.md:75` | 46 | not generated: no ledger entry |  | ing, line code and check sum. They hold 46 % of the chip's flip-flops. E |
| `README.md:75` | 1,024 | not generated: no ledger entry |  | ops. Each of the two cores has room for 1,024 instructions: the UART takes  |
| `README.md:75` | 23 | not generated: no ledger entry |  |  for 1,024 instructions: the UART takes 23, a USB device 657, and our la |
| `README.md:75` | 657 | not generated: no ledger entry |  | ctions: the UART takes 23, a USB device 657, and our largest program 833. |
| `README.md:75` | 833 | not generated: no ledger entry |  | USB device 657, and our largest program 833. ## Can it run a protocol th |
| `README.md:79` | 14 | not generated: no ledger entry |  | Every one that was drawn so far. But 14 of the 31 came from a list of |
| `README.md:79` | 31 | not generated: no ledger entry |  | ne that was drawn so far. But 14 of the 31 came from a list of ours that |
| `README.md:83` | 14 | ledger mention (derived) | `heldout_drawn_r3_r4` | / **14 from our list of 28,** among  |
| `README.md:83` | 28 | marked | `heldout_candidates` | / **14 from our list of 28,** among them a pager code, t |
| `README.md:83` | 14 | not generated: no ledger entry |  | rnet ([all] (docs/flexibility.md)) / all 14 / [5] (evidence/board_g474_lot |
| `README.md:83` | 5 | not generated: no ledger entry |  | [all] (docs/flexibility.md)) / all 14 / [5] (evidence/board_g474_lottery_ |
| `README.md:84` | 12 | not generated: no ledger entry |  | / **12 that did not exist,** each wi |
| `README.md:84` | 12 | not generated: no ledger entry |  | dout/invented/example/README.md)) / all 12 / [8] (docs/board/README.md#pr |
| `README.md:84` | 8 | not generated: no ledger entry |  | nvented/example/README.md)) / all 12 / [8] (docs/board/README.md#protoco |
| `README.md:85` | 5 | not generated: no ledger entry |  | / **5 that did not exist and are fa |
| `README.md:85` | 120 | not generated: no ledger entry |  | nd are faster,** with bits or clocks of 120 to 340 ns ([all five] (heldout |
| `README.md:85` | 340 | not generated: no ledger entry |  | faster,** with bits or clocks of 120 to 340 ns ([all five] (heldout/invent |
| `README.md:85` | 5 | not generated: no ledger entry |  | heldout/invented_fast/README.md)) / all 5 / none: we tried 3, and on ou |
| `README.md:85` | 3 | not generated: no ledger entry |  | st/README.md)) / all 5 / none: we tried 3, and on our bench the chip's  |
| `README.md:87` | 14 | not generated: no ledger entry |  | Of the 14, seven failed at first: four  |
| `README.md:87` | 14 | not generated: no ledger entry |  | ns; no drawn program uses them, and all 14 pass again on the submitted c |
| `README.md:87` | 17 | not generated: no ledger entry |  | ain on the submitted circuit. The other 17 did not exist: the number dre |
| `README.md:87` | 10 | not generated: no ledger entry |  | d AI agents made them in this way, with 10 to 94 minutes of programming  |
| `README.md:87` | 94 | not generated: no ledger entry |  | gents made them in this way, with 10 to 94 minutes of programming for ea |
| `README.md:89` | 1 | not generated: no ledger entry |  | ight. The circuit is frozen before step 1. 1: a public random number dr |
| `README.md:89` | 1 | not generated: no ledger entry |  | t. The circuit is frozen before step 1. 1: a public random number draws |
| `README.md:89` | 2 | not generated: no ledger entry |  | speed, codes, checks and special rules. 2: AI agent A writes the protoc |
| `README.md:89` | 3 | not generated: no ledger entry |  |  sees one page of limits, not the chip. 3: AI agent B writes the tests; |
| `README.md:89` | 4 | not generated: no ledger entry |  |  test bench. Then the tests are frozen. 4: AI agent C writes the progra |
| `README.md:89` | 5 | not generated: no ledger entry |  | tocol, the tests and the chip's manual. 5: all tests run again on the f |
| `README.md:91` | 17 | not generated: no ledger entry |  | **Eight of the 17 met a partner over wires.** O |
| `README.md:91` | 4,000 | ledger mention (derived) | `inv_wires_exchanges` | controller, from the text alone, and in 4,000 exchanges the chip always did |
| `README.md:93` | 3.0 | not generated: no ledger entry |  |  carries the time since the last reset, 3.0 seconds, and a check.] (docs/b |
| `README.md:97` | 30 | not generated: no ledger entry |  |  four wires each way and no clock, took 30 minutes and passes all ten te |
| `README.md:97` | 99 | marked | `docs_protocol_pages` | 1_20261227/README.md)). Or look at our [99 protocol pages] (docs/protocol |
| `README.md:99` | 12 | not generated: no ledger entry |  | **What this does not show.** The 12 are slow: two changes are at  |
| `README.md:99` | 200 | not generated: no ledger entry |  | e 12 are slow: two changes are at least 200 ns apart. Three of their prog |
| `README.md:99` | 5.9 | not generated: no ledger entry |  |  the chip follows an SPI clock of up to 5.9 MHz and sends one of up to 25 |
| `README.md:99` | 25 | not generated: no ledger entry |  | of up to 5.9 MHz and sends one of up to 25 MHz ([limits] (docs/overview.m |
| `README.md:107` | 3.125 | not generated: no ledger entry |  | ] (docs/uart.md) / sender and receiver / 3.125 Mbaud / 18,400,000 characters |
| `README.md:107` | 18,400,000 | not generated: no ledger entry |  | ) / sender and receiver / 3.125 Mbaud / 18,400,000 characters, up to 3.125 Mbaud |
| `README.md:107` | 3.125 | not generated: no ledger entry |  | 25 Mbaud / 18,400,000 characters, up to 3.125 Mbaud, none wrong / / [SPI] (d |
| `README.md:108` | 25 | not generated: no ledger entry |  | docs/spi.md) / host or device / as host 25 MHz, as device 5.9 MHz / as d |
| `README.md:108` | 5.9 | not generated: no ledger entry |  | t or device / as host 25 MHz, as device 5.9 MHz / as device: 40,000 trans |
| `README.md:108` | 40,000 | not generated: no ledger entry |  |  25 MHz, as device 5.9 MHz / as device: 40,000 transfers at 1.125 MHz, none  |
| `README.md:108` | 1.125 | not generated: no ledger entry |  | .9 MHz / as device: 40,000 transfers at 1.125 MHz, none wrong; up to 5.5 MH |
| `README.md:108` | 5.5 | not generated: no ledger entry |  | ansfers at 1.125 MHz, none wrong; up to 5.5 MHz with the edge launcher /  |
| `README.md:109` | 1 | not generated: no ledger entry |  | cs/i2c.md) / host, device or listener / 1 MHz, with clock stretching /  |
| `README.md:109` | 7,000 | not generated: no ledger entry |  | stener / 1 MHz, with clock stretching / 7,000 messages, up to 417 kHz, none |
| `README.md:109` | 417 | not generated: no ledger entry |  | lock stretching / 7,000 messages, up to 417 kHz, none wrong / / [CAN 2.0] |
| `README.md:110` | 2.0 | not generated: no ledger entry |  | / [CAN 2.0] (docs/can.md) / a full node / |
| `README.md:110` | 500 | not generated: no ledger entry |  |  [CAN 2.0] (docs/can.md) / a full node / 500 kbit/s / 35,100 frames, up to |
| `README.md:110` | 35,100 | not generated: no ledger entry |  | cs/can.md) / a full node / 500 kbit/s / 35,100 frames, up to 500 kbit/s, non |
| `README.md:110` | 500 | not generated: no ledger entry |  | ode / 500 kbit/s / 35,100 frames, up to 500 kbit/s, none wrong / / [PS/2] |
| `README.md:111` | 16.7 | not generated: no ledger entry |  |  [PS/2] (docs/ps2.md) / host or device / 16.7 kHz, the limit of the standar |
| `README.md:111` | 6,000 | not generated: no ledger entry |  | , the limit of the standard / keyboard: 6,000 key codes, none wrong / / [SW |
| `README.md:112` | 1.2 | not generated: no ledger entry |  | (docs/swd.md) / host or device / device 1.2 MHz / as device: 100,005 tran |
| `README.md:112` | 100,005 | ledger mention (derived) | `dap_swd_transfers` | or device / device 1.2 MHz / as device: 100,005 transfers, up to 0.96 MHz, no |
| `README.md:112` | 0.96 | ledger mention (derived) | `dap_swd_top_mhz` | z / as device: 100,005 transfers, up to 0.96 MHz, none wrong. As host: onl |
| `README.md:113` | 3.125 | not generated: no ledger entry |  | ] (docs/jtag.md) / host or device / host 3.125 MHz / as device: 60,056 scans |
| `README.md:113` | 60,056 | ledger mention (derived) | `dap_jtag_scans` | or device / host 3.125 MHz / as device: 60,056 scans, up to 1.14 MHz, none w |
| `README.md:113` | 1.14 | ledger mention (derived) | `dap_jtag_top_mhz` | 25 MHz / as device: 60,056 scans, up to 1.14 MHz, none wrong. As host: onl |
| `README.md:114` | 12 | not generated: no ledger entry |  | / [USB] (docs/usb_fs.md) / device / 12 Mbit/s / **failed** on our da |
| `README.md:114` | 12 | not generated: no ledger entry |  |  An earlier version worked with a PC at 12 Mbit/s / / [Ethernet, 10BASE- |
| `README.md:115` | 10 | not generated: no ledger entry |  | ethernet_pb.md) / sender and receiver / 10 Mbit/s / not run. An earlier  |
| `README.md:115` | 50 | not generated: no ledger entry |  | on, which had an Ethernet circuit, sent 50 of 50 frames to a PC / The p |
| `README.md:115` | 50 | not generated: no ledger entry |  | ich had an Ethernet circuit, sent 50 of 50 frames to a PC / The partner |
| `README.md:117` | 550 | not generated: no ledger entry |  | n of eight hours had errors in [five of 550 tests] (#not-done-and-what-fai |
| `README.md:117` | 14 | not generated: no ledger entry |  | d). With this partner the chip also ran 14 known protocols that are not  |
| `README.md:121` | 1 | not generated: no ledger entry |  | d two harts. Four helpers have numbers. 1: a Protocol Block in each cor |
| `README.md:121` | 1 | not generated: no ledger entry |  | col Block in each core, the one in core 1 a smaller copy. 2: the edge l |
| `README.md:121` | 2 | not generated: no ledger entry |  | core, the one in core 1 a smaller copy. 2: the edge launcher and 4: the |
| `README.md:121` | 4 | not generated: no ledger entry |  |  smaller copy. 2: the edge launcher and 4: the capture memory, both at  |
| `README.md:121` | 3 | not generated: no ledger entry |  |  capture memory, both at the pin logic. 3: the delay lines between the  |
| `README.md:123` | 1 | not generated: no ledger entry |  | , which move a change in steps of about 1 ns, and the capture memory, w |
| `README.md:123` | 512 | not generated: no ledger entry |  | , and the capture memory, which records 512 pin changes with their times. |
| `README.md:123` | 20 | not generated: no ledger entry |  |  device; its answer was the same within 20 ns ([record] (evidence/board_s |
| `README.md:125` | 1,024 | not generated: no ledger entry |  | nd each has a CRC unit; each core holds 1,024 instructions, where the four  |
| `README.md:125` | 32 | not generated: no ledger entry |  | our state machines of a PIO block share 32. And the launcher can change  |
| `README.md:129` | 50 | ledger mention (derived) | `clock_mhz` | inal layout: IHP sg13cmos5l, 8x4 tiles, 50 MHz ([full description] (docs/ |
| `README.md:135` | 65,536 | not generated: no ledger entry |  | / What is proved? / Each of the 65,536 instruction words does what t |
| `README.md:136` | 1,650 | marked | `mut5v4_valid` | ? / We changed the circuit at random in 1,650 ways, one at a time. The test |
| `README.md:136` | 1,563 | not generated: no ledger entry |  | 0 ways, one at a time. The tests caught 1,563, 200 of them only after we ha |
| `README.md:136` | 200 | ledger mention (derived) | `mut5v4_later_caught` |  one at a time. The tests caught 1,563, 200 of them only after we had add |
| `README.md:136` | 79 | not generated: no ledger entry |  |  of them only after we had added tests; 79 change nothing, and 8 are ope |
| `README.md:136` | 8 | marked | `mut5v4_open` | had added tests; 79 change nothing, and 8 are open ([record] (docs/mutat |
| `README.md:136` | 477 | marked | `sub_controls_caught` | d#fifth-campaign-v4-src-8c316b21)). All 477 mistakes that we planted ours |
| `README.md:137` | 1,473 | marked | `sub_reg_tests` | / Do the tests pass? / 1,473 tests in 239 simulation runs: |
| `README.md:137` | 239 | marked | `sub_reg_runs` | / Do the tests pass? / 1,473 tests in 239 simulation runs: none fails,  |
| `README.md:137` | 38 | marked | `sub_reg_skip` | sts in 239 simulation runs: none fails, 38 are skipped for stated reason |
| `README.md:137` | 238 | not generated: no ledger entry |  | ence/regression_r6_8c316b21_20261225), [238 of the runs again on GitHub] ( |
| `README.md:138` | 48 | not generated: no ledger entry |  | / Do others understand the chip? / 48 of the 60 wire decoders of [s |
| `README.md:138` | 60 | not generated: no ledger entry |  | others understand the chip? / 48 of the 60 wire decoders of [sigrok] (htt |
| `README.md:138` | 60 | not generated: no ledger entry |  | ols do not run at their own speed ([all 60] (heldout/sigrok_list/README.m |
| `README.md:139` | 340 | not generated: no ledger entry |  | e circuit work in hardware? / We played 340 simulated tests into an FPGA. |
| `README.md:139` | 335 | not generated: no ledger entry |  | layed 340 simulated tests into an FPGA. 335 gave the right outputs, some  |
| `README.md:140` | 81 | ledger mention (derived) | `fin_utilization_pct` | / Does it fit? / Yes: 81 % of the area is filled, and  |
| `README.md:140` | 50 | not generated: no ledger entry |  | area is filled, and the timing holds at 50 MHz ([layout] (docs/overview.m |
| `README.md:149` | 550 | not generated: no ledger entry |  | - **Five of 550.** In eight hours, five of 55 |
| `README.md:149` | 550 | not generated: no ledger entry |  | *Five of 550.** In eight hours, five of 550 test runs had lost or wrong U |
| `README.md:149` | 550 | not generated: no ledger entry |  | he likely causes corrected, had none in 550, which can also be chance. Ou |
| `README.md:154` | 48 | ledger mention (derived) | `demo_protocols` | ol-emulator/demo/program.html), or [see 48 protocols] (https://taehyun991 |
| `README.md:175` | 10,000 | not generated: no ledger entry |  | (docs/claims.md); one of them opens the 10,000 secrets and counts the trials |
| `README.md:179` | 50 | not generated: no ledger entry |  | A, shows the submitted version here, at 50 MHz and in the colors of the  |
| `README.md:183` | 100 | not generated: no ledger entry |  | am waits for the clock edge and answers 100 ns after it. After 35 clocks  |
| `README.md:183` | 35 | not generated: no ledger entry |  | edge and answers 100 ns after it. After 35 clocks the launcher has learn |
| `README.md:183` | 20 | not generated: no ledger entry |  | itself, and now the answer comes within 20 ns. ![The Vivado window with |
| `README.md:185` | 40 | not generated: no ledger entry |  | with a recording of one SPI transfer of 40 clocks: chip select, clock an |
| `README.md:185` | 100 | not generated: no ledger entry |  | the first, the data of the chip changes 100 ns after the falling clock ed |
| `README.md:185` | 20 | not generated: no ledger entry |  | In the second, near the end, it changes 20 ns after it.] (docs/board/viva |
| `README.md:190` | 1 | not generated: no ledger entry |  | d width="50%" valign="top"><b>UART</b>, 1 Mbaud: the chip sends each by |
| `README.md:190` | 417 | not generated: no ledger entry |  | td width="50%" valign="top"><b>I2C</b>, 417 kHz: the microcontroller read |
| `README.md:191` | 65 | not generated: no ledger entry |  | >SD card</b>: the driver asks for block 65, and the chip answers: <code> |
| `README.md:191` | 500 | not generated: no ledger entry |  | td width="50%" valign="top"><b>CAN</b>, 500 kbit/s: the chip acknowledges |
| `README.md:192` | 538 | not generated: no ledger entry |  | td width="50%" valign="top"><b>SWD</b>, 538 kHz: ARM's probe program asks |
| `README.md:192` | 1.1 | not generated: no ledger entry |  | d width="50%" valign="top"><b>JTAG</b>, 1.1 MHz: the same question over J |
| `README.md:212` | 2.0 | not generated: no ledger entry |  | Apache License 2.0 ([`LICENSE`] (LICENSE)). [Thir |
| `docs/tour.md:8` | 48 | ledger mention (derived) | `demo_protocols` | -emulator/demo/program.html)** / **[See 48 protocols] (https://taehyun991 |
| `docs/tour.md:10` | 40 | not generated: no ledger entry |  |  threads), set or read eight pins every 40 ns. A protocol is a program t |
| `docs/tour.md:11` | 14 | ledger mention (derived) | `heldout_drawn_r3_r4` | USB and 10BASE-T Ethernet. It also runs 14 that a public lottery picked  |
| `docs/tour.md:11` | 17 | not generated: no ledger entry |  | ttery picked from our own list, and all 17 that were made up only after  |
| `docs/tour.md:11` | 14 | not generated: no ledger entry |  | -it-was-not-designed-for)). Five of the 14 also ran over wires against a |
| `docs/tour.md:12` | 5.5 | not generated: no ledger entry |  | ght at every clock that we tried, up to 5.5 MHz. Of three programs that d |
| `docs/tour.md:12` | 4.5 | not generated: no ledger entry |  | measure first, the best was right up to 4.5 MHz ([more] (#what-the-found-m |
| `docs/tour.md:13` | 10,000 | ledger mention (derived) | `ka_trials` | - **Shown on an FPGA board.** In 10,000 trials on SPI a microcontroll |
| `docs/tour.md:13` | 6 | ledger mention (derived) | `ka_read_mean_ns` | ed record. The chip's answer was off by 6 ns on average and 29 ns at wo |
| `docs/tour.md:13` | 29 | ledger mention (derived) | `ka_read_worst_ns` | s answer was off by 6 ns on average and 29 ns at worst, after 64 trials  |
| `docs/tour.md:13` | 64 | not generated: no ledger entry |  | ns on average and 29 ns at worst, after 64 trials with known timing had  |
| `docs/tour.md:13` | 26 | not generated: no ledger entry |  | inary SPI hosts do; there it was off by 26 ns on average ([how] (#the-hos |
| `docs/tour.md:14` | 550 | not generated: no ledger entry |  | them ran again for eight hours, five of 550 test runs had errors ([real d |
| `docs/tour.md:16` | 1 | not generated: no ledger entry |  | hree numbered steps from left to right. 1: a PC or a microcontroller lo |
| `docs/tour.md:16` | 2 | not generated: no ledger entry |  | PI into the program memory of the chip. 2: four harts, tiny CPUs, run i |
| `docs/tour.md:16` | 40 | not generated: no ledger entry |  | PUs, run it and set or read eight pins, 40 ns per instruction. 3: the ot |
| `docs/tour.md:16` | 3 | not generated: no ledger entry |  | read eight pins, 40 ns per instruction. 3: the other device on those pi |
| `docs/tour.md:24` | 12 | not generated: no ledger entry |  | ** it chose features from our table for 12 protocols that did not exist. |
| `docs/tour.md:24` | 12 | not generated: no ledger entry |  | ed; this is the submitted version / all 12 pass every test that was fixe |
| `docs/tour.md:24` | 27 | not generated: no ledger entry |  | e each firmware from the text alone, in 27 to 94 minutes ([all twelve] (. |
| `docs/tour.md:24` | 94 | not generated: no ledger entry |  |  firmware from the text alone, in 27 to 94 minutes ([all twelve] (../held |
| `docs/tour.md:25` | 5 | not generated: no ledger entry |  | / **The same, faster:** 5 more protocols, one for each  |
| `docs/tour.md:25` | 120 | not generated: no ledger entry |  | t/features.tsv), with bits or clocks of 120 to 340 ns. The random value c |
| `docs/tour.md:25` | 340 | not generated: no ledger entry |  | res.tsv), with bits or clocks of 120 to 340 ns. The random value chose th |
| `docs/tour.md:25` | 10 | not generated: no ledger entry |  | e each firmware from the text alone, in 10 to 46 minutes ([the five] (../ |
| `docs/tour.md:25` | 46 | not generated: no ledger entry |  |  firmware from the text alone, in 10 to 46 minutes ([the five] (../heldou |
| `docs/tour.md:26` | 8 | not generated: no ledger entry |  | / **A public lottery:** 8 of the 28 on our list, among  |
| `docs/tour.md:26` | 28 | marked | `heldout_candidates` | / **A public lottery:** 8 of the 28 on our list, among them pager |
| `docs/tour.md:26` | 8 | not generated: no ledger entry |  | tion controller / before the draw / all 8. Five failed at first: three  |
| `docs/tour.md:27` | 6 | not generated: no ledger entry |  | / **The same lottery, later:** 6 of the 20 that were left, amo |
| `docs/tour.md:27` | 20 | ledger mention (derived) | `heldout_candidates_r4` | / **The same lottery, later:** 6 of the 20 that were left, among them M- |
| `docs/tour.md:27` | 6 | not generated: no ledger entry |  |  Amiga keyboard / before the draw / all 6. Two failed at first, from er |
| `docs/tour.md:28` | 60 | not generated: no ledger entry |  | rogram for logic analyzers. We took all 60 of its decoders that read wir |
| `docs/tour.md:28` | 28 | not generated: no ledger entry |  | its decoders that read wires directly / 28 of the 48 programs are older  |
| `docs/tour.md:28` | 48 | not generated: no ledger entry |  | rs that read wires directly / 28 of the 48 programs are older than the f |
| `docs/tour.md:28` | 20 | not generated: no ledger entry |  | grams are older than the final circuit, 20 are newer / 48 of the 60 read |
| `docs/tour.md:28` | 48 | not generated: no ledger entry |  |  than the final circuit, 20 are newer / 48 of the 60 read what the chip  |
| `docs/tour.md:28` | 60 | not generated: no ledger entry |  | final circuit, 20 are newer / 48 of the 60 read what the chip sends, sev |
| `docs/tour.md:28` | 60 | not generated: no ledger entry |  | m not at the protocol's own speed ([all 60] (../heldout/sigrok_list/READM |
| `docs/tour.md:30` | 2.5 | not generated: no ledger entry |  | spec.md)). One bit is one pulse of CLK, 2.5 us long, and the other side r |
| `docs/tour.md:30` | 191 | not generated: no ledger entry |  | ollows every byte. Another agent wrote [191 instructions] (../heldout/inve |
| `docs/tour.md:30` | 14 | not generated: no ledger entry |  | inv_cd.pe) from the text alone, and all 14 tests passed at the first ful |
| `docs/tour.md:34` | 14 | not generated: no ledger entry |  | The 14 programs of the lottery have  |
| `docs/tour.md:34` | 81 | not generated: no ledger entry |  | The 14 programs of the lottery have 81 to 695 instructions. What was |
| `docs/tour.md:34` | 695 | not generated: no ledger entry |  | e 14 programs of the lottery have 81 to 695 instructions. What was drawn, |
| `docs/tour.md:36` | 14 | not generated: no ledger entry |  | **Over real wires.** Five of the 14 also ran against an STM32G474 |
| `docs/tour.md:36` | 1 | not generated: no ledger entry |  | , unchanged, on the other side; SeaTalk 1 and the PlayStation pad with  |
| `docs/tour.md:38` | 5 | not generated: no ledger entry |  | her nine ran in simulation only. Of the 5, 39 of 46 tests were also pla |
| `docs/tour.md:38` | 39 | not generated: no ledger entry |  |  nine ran in simulation only. Of the 5, 39 of 46 tests were also played  |
| `docs/tour.md:38` | 46 | not generated: no ledger entry |  | ran in simulation only. Of the 5, 39 of 46 tests were also played into t |
| `docs/tour.md:38` | 39 | not generated: no ledger entry |  | played into the circuit in an FPGA. All 39 gave the outputs of their sim |
| `docs/tour.md:38` | 5 | not generated: no ledger entry |  | . Over real wires we tried three of the 5: the chip read the other side |
| `docs/tour.md:38` | 12 | not generated: no ledger entry |  | v_c16c4d8b_20261227/README.md)). Of the 12, eight also met a microcontro |
| `docs/tour.md:38` | 4,000 | not generated: no ledger entry |  | so met a microcontroller on real wires: 4,000 of 4,000 exchanges were right |
| `docs/tour.md:38` | 4,000 | not generated: no ledger entry |  | microcontroller on real wires: 4,000 of 4,000 exchanges were right ([how] (b |
| `docs/tour.md:38` | 121 | not generated: no ledger entry |  | not-exist-on-real-wires)). On the FPGA, 121 of the 130 tests of the 12 ga |
| `docs/tour.md:38` | 130 | not generated: no ledger entry |  | n-real-wires)). On the FPGA, 121 of the 130 tests of the 12 gave the outp |
| `docs/tour.md:38` | 12 | not generated: no ledger entry |  | n the FPGA, 121 of the 130 tests of the 12 gave the outputs of their sim |
| `docs/tour.md:38` | 9 | not generated: no ledger entry |  | utputs of their simulation in two runs; 9 tests of `inv_cb`, `inv_dp`,  |
| `docs/tour.md:38` | 14 | not generated: no ledger entry |  | 6_20261227/README.md)). Thirteen of the 14 need only the harts, so they  |
| `docs/tour.md:38` | 640 | not generated: no ledger entry |  | ut everything with a pulse shorter than 640 ns. We had written it four we |
| `docs/tour.md:38` | 5 | not generated: no ledger entry |  | d, so the design work could see it. The 5 faster made-up protocols, wit |
| `docs/tour.md:38` | 120 | not generated: no ledger entry |  | de-up protocols, with bits or clocks of 120 to 340 ns, use only speeds an |
| `docs/tour.md:38` | 340 | not generated: no ledger entry |  | rotocols, with bits or clocks of 120 to 340 ns, use only speeds and codes |
| `docs/tour.md:38` | 14 | not generated: no ledger entry |  | s] (revisions.md#the-steps); none of the 14 uses them, and the submitted  |
| `docs/tour.md:40` | 99 | marked | `docs_protocol_pages` |  other protocols of the repository have 99 pages, from SpaceWire to Mors |
| `docs/tour.md:43` | 50 | not generated: no ledger entry |  | nnot run.** Nothing faster than its own 50 MHz clock, so no high-speed U |
| `docs/tour.md:43` | 3 | not generated: no ledger entry |  | t Ethernet. A program alone sends about 3 Mbit/s; faster buses need the |
| `docs/tour.md:51` | 3.125 | not generated: no ledger entry |  | art.md) / sender and receiver at once / 3.125 Mbaud / **submitted version:* |
| `docs/tour.md:51` | 18,400,000 | not generated: no ledger entry |  |  / 3.125 Mbaud / **submitted version:** 18,400,000 characters with an STM32G474, |
| `docs/tour.md:51` | 3.125 | not generated: no ledger entry |  | 000 characters with an STM32G474, up to 3.125 Mbaud, none wrong / / [SPI] (s |
| `docs/tour.md:52` | 25 | not generated: no ledger entry |  |  or device, all four modes / controller 25 MHz, device 2.27 MHz, or 5.9  |
| `docs/tour.md:52` | 2.27 | not generated: no ledger entry |  |  four modes / controller 25 MHz, device 2.27 MHz, or 5.9 MHz after the sea |
| `docs/tour.md:52` | 5.9 | not generated: no ledger entry |  |  controller 25 MHz, device 2.27 MHz, or 5.9 MHz after the search / **subm |
| `docs/tour.md:52` | 40,000 | not generated: no ledger entry |  | rch / **submitted version:** as device, 40,000 transfers with the SPI unit o |
| `docs/tour.md:52` | 1.125 | not generated: no ledger entry |  | rs with the SPI unit of an STM32G474 at 1.125 MHz, none wrong, and right up |
| `docs/tour.md:52` | 5.5 | not generated: no ledger entry |  |  1.125 MHz, none wrong, and right up to 5.5 MHz when it measured the unit |
| `docs/tour.md:52` | 12.5 | not generated: no ledger entry |  | irst; earlier version: as controller at 12.5 MHz / / [I2C] (i2c.md) / contr |
| `docs/tour.md:53` | 556 | not generated: no ledger entry |  | controller, target or listener / target 556 kHz, or 1 MHz if it may hold  |
| `docs/tour.md:53` | 1 | not generated: no ledger entry |  | target or listener / target 556 kHz, or 1 MHz if it may hold the clock  |
| `docs/tour.md:53` | 7,000 | not generated: no ledger entry |  | hold the clock / **submitted version:** 7,000 messages with an STM32G474, u |
| `docs/tour.md:53` | 417 | not generated: no ledger entry |  | 7,000 messages with an STM32G474, up to 417 kHz, none wrong / / [CAN 2.0] |
| `docs/tour.md:54` | 2.0 | not generated: no ledger entry |  | / [CAN 2.0] (can.md) / a full node / 500  |
| `docs/tour.md:54` | 500 | not generated: no ledger entry |  | / [CAN 2.0] (can.md) / a full node / 500 kbit/s / **submitted version: |
| `docs/tour.md:54` | 35,100 | not generated: no ledger entry |  | e / 500 kbit/s / **submitted version:** 35,100 frames with an STM32G474, up  |
| `docs/tour.md:54` | 500 | not generated: no ledger entry |  |  35,100 frames with an STM32G474, up to 500 kbit/s, none wrong / / [USB] ( |
| `docs/tour.md:55` | 12 | not generated: no ledger entry |  | md) / device, low speed or full speed / 12 Mbit/s / earlier versions: a  |
| `docs/tour.md:56` | 10 | not generated: no ledger entry |  | / sender and receiver; answers a ping / 10 Mbit/s / an earlier version,  |
| `docs/tour.md:56` | 50 | not generated: no ledger entry |  | it that has been removed: sending only, 50 of 50 frames reached a PC / / |
| `docs/tour.md:56` | 50 | not generated: no ledger entry |  | t has been removed: sending only, 50 of 50 frames reached a PC / / [SWD] |
| `docs/tour.md:57` | 1.2 | not generated: no ledger entry |  | [SWD] (swd.md) / host or target / target 1.2 MHz / **submitted version:**  |
| `docs/tour.md:57` | 100,005 | not generated: no ledger entry |  | MHz / **submitted version:** as target, 100,005 transfers with ARM's probe co |
| `docs/tour.md:58` | 3.125 | not generated: no ledger entry |  | [JTAG] (jtag.md) / host or target / host 3.125 MHz, target 2.44 MHz / **subm |
| `docs/tour.md:58` | 2.44 | not generated: no ledger entry |  | host or target / host 3.125 MHz, target 2.44 MHz / **submitted version:**  |
| `docs/tour.md:58` | 60,056 | not generated: no ledger entry |  | MHz / **submitted version:** as target, 60,056 scans with the same probe, no |
| `docs/tour.md:59` | 10 | not generated: no ledger entry |  | / [PS/2] (ps2.md) / host or device / 10 to 16.7 kHz, the range of the |
| `docs/tour.md:59` | 16.7 | not generated: no ledger entry |  | [PS/2] (ps2.md) / host or device / 10 to 16.7 kHz, the range of the standar |
| `docs/tour.md:59` | 6,000 | not generated: no ledger entry |  | d / **submitted version:** as keyboard, 6,000 scan codes to an STM32G474 an |
| `docs/tour.md:59` | 2,000 | not generated: no ledger entry |  | d, 6,000 scan codes to an STM32G474 and 2,000 commands from it, none wrong; |
| `docs/tour.md:67` | 1 | not generated: no ledger entry |  | he host's clock, each changing from bit 1 to bit 2 at another moment. T |
| `docs/tour.md:67` | 2 | not generated: no ledger entry |  |  clock, each changing from bit 1 to bit 2 at another moment. The time f |
| `docs/tour.md:67` | 1 | not generated: no ledger entry |  | t. The time from the host's read of bit 1, the early end, to its read o |
| `docs/tour.md:67` | 2 | not generated: no ledger entry |  | it 1, the early end, to its read of bit 2, the late end, is shaded and  |
| `docs/tour.md:69` | 20 | not generated: no ledger entry |  | earlier or later each time, in steps of 20 ns, one clock of the chip. A  |
| `docs/tour.md:75` | 10,000 | not generated: no ledger entry |  | ![Left: 10,000 trials on the FPGA board, the |
| `docs/tour.md:75` | 10,000 | ledger mention (derived) | `ka_trials` | nswer minus secret. In the first run of 10,000 trials 99.8 % of the answers  |
| `docs/tour.md:75` | 99.8 | not generated: no ledger entry |  | cret. In the first run of 10,000 trials 99.8 % of the answers are within 2 |
| `docs/tour.md:75` | 20 | not generated: no ledger entry |  | trials 99.8 % of the answers are within 20 ns, one step of the chip. In  |
| `docs/tour.md:75` | 5,000 | ledger mention (derived) | `ka_zone_trials` |  step of the chip. In the second run of 5,000 trials, close to the rise of  |
| `docs/tour.md:75` | 99.4 | not generated: no ledger entry |  | k and with the length of the bit known, 99.4 % are.] (fig/fig_known_answer. |
| `docs/tour.md:79` | 10,000 | ledger mention (derived) | `ka_trials` | - **10,000 trials, 50 ms each.** The ans |
| `docs/tour.md:79` | 50 | not generated: no ledger entry |  | - **10,000 trials, 50 ms each.** The answer for the |
| `docs/tour.md:79` | 6 | ledger mention (derived) | `ka_read_mean_ns` | r for the moment of the read was off by 6 ns on average and 29 ns at wo |
| `docs/tour.md:79` | 29 | ledger mention (derived) | `ka_read_worst_ns` | the read was off by 6 ns on average and 29 ns at worst. The wires and th |
| `docs/tour.md:79` | 12 | not generated: no ledger entry |  | s and the pins add two constant delays, 12 ns at the early end and 119 n |
| `docs/tour.md:79` | 119 | not generated: no ledger entry |  | tant delays, 12 ns at the early end and 119 ns at the late end, which 64  |
| `docs/tour.md:79` | 64 | not generated: no ledger entry |  | y end and 119 ns at the late end, which 64 trials with known timing gave |
| `docs/tour.md:80` | 612 | ledger mention (derived) | `ka_false_noticed` | - **False seals.** In 612 of these trials the host seal |
| `docs/tour.md:80` | 612 | ledger mention (derived) | `ka_false_noticed` | st sealed false numbers on purpose. All 612 were noticed, and no other tr |
| `docs/tour.md:81` | 5,000 | ledger mention (derived) | `ka_zone_trials` | - **5,000 more trials with the read clo |
| `docs/tour.md:81` | 85 | ledger mention (derived) | `ka_zone_late_worst_ns` | reads. Here the late end is found up to 85 ns too late, so the chip's an |
| `docs/tour.md:81` | 26 | not generated: no ledger entry |  | oo late, so the chip's answer is off by 26 ns on average. With the true  |
| `docs/tour.md:81` | 6 | ledger mention (derived) | `ka_zone_early_mean_ns` | , the early end alone is enough: off by 6 ns on average and 31 ns at wo |
| `docs/tour.md:81` | 31 | ledger mention (derived) | `ka_zone_early_worst_ns` | e is enough: off by 6 ns on average and 31 ns at worst. In all 15,000 t |
| `docs/tour.md:83` | 15,000 | ledger mention (derived) | `ka_maps_equal` | In all 15,000 trials the chip's list of the |
| `docs/tour.md:87` | 48 | not generated: no ledger entry |  | p moves the change of its reply through 48 positions; the page marks eac |
| `docs/tour.md:87` | 5 | not generated: no ledger entry |  |  appear beside the secret numbers, each 5 ns off.] (demo/search.gif) ## |
| `docs/tour.md:93` | 20 | not generated: no ledger entry |  | - **SPI.** Both ends were within 20 ns of those that the host fou |
| `docs/tour.md:94` | 7,200 | not generated: no ledger entry |  | - **I2C.** In 7,200 searches at 72 speeds the ear |
| `docs/tour.md:94` | 72 | not generated: no ledger entry |  | - **I2C.** In 7,200 searches at 72 speeds the early end, which t |
| `docs/tour.md:94` | 20 | not generated: no ledger entry |  | h tells when the host reads, was within 20 ns of the host's own each tim |
| `docs/tour.md:95` | 40 | not generated: no ledger entry |  | chip makes this bit shorter in steps of 40 ns. In 7,200 searches at 72 s |
| `docs/tour.md:95` | 7,200 | not generated: no ledger entry |  |  this bit shorter in steps of 40 ns. In 7,200 searches at 72 settings it fo |
| `docs/tour.md:95` | 72 | not generated: no ledger entry |  | in steps of 40 ns. In 7,200 searches at 72 settings it found the moment  |
| `docs/tour.md:95` | 56 | not generated: no ledger entry |  |  it found the moment of the read within 56 ns of the one set in the cont |
| `docs/tour.md:97` | 72 | not generated: no ledger entry |  | ed, and the frame is sent again. Right: 72 settings of the controller; t |
| `docs/tour.md:97` | 1.6 | not generated: no ledger entry |  | nst the one set in the controller, from 1.6 to 8 microseconds, all on the |
| `docs/tour.md:97` | 8 | not generated: no ledger entry |  |  one set in the controller, from 1.6 to 8 microseconds, all on the line |
| `docs/tour.md:99` | 40 | not generated: no ledger entry |  | nds how early a change may come, within 40 ns in 2,880 searches, and not |
| `docs/tour.md:99` | 2,880 | not generated: no ledger entry |  | arly a change may come, within 40 ns in 2,880 searches, and not the moment  |
| `docs/tour.md:107` | 2,000 | not generated: no ledger entry |  |  wrote random bytes and read them back, 2,000 times at each clock. The tabl |
| `docs/tour.md:111` | 1.125 | not generated: no ledger entry |  | / 1.125 MHz / 0 / 2,000 / 0 / 2,000 / |
| `docs/tour.md:111` | 0 | not generated: no ledger entry |  | / 1.125 MHz / 0 / 2,000 / 0 / 2,000 / 0 / 2,0 |
| `docs/tour.md:111` | 2,000 | not generated: no ledger entry |  | / 1.125 MHz / 0 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 2 |
| `docs/tour.md:111` | 0 | not generated: no ledger entry |  | / 1.125 MHz / 0 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 2.25  |
| `docs/tour.md:111` | 2,000 | not generated: no ledger entry |  | / 1.125 MHz / 0 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 2.25 MHz / 45 |
| `docs/tour.md:111` | 0 | not generated: no ledger entry |  | / 1.125 MHz / 0 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 2.25 MHz / 459 /  |
| `docs/tour.md:111` | 2,000 | not generated: no ledger entry |  | 1.125 MHz / 0 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 2.25 MHz / 459 / 2,000 /  |
| `docs/tour.md:112` | 2.25 | not generated: no ledger entry |  | / 2.25 MHz / 459 / 2,000 / 0 / 2,000 |
| `docs/tour.md:112` | 459 | not generated: no ledger entry |  | / 2.25 MHz / 459 / 2,000 / 0 / 2,000 / 0 / 2,0 |
| `docs/tour.md:112` | 2,000 | not generated: no ledger entry |  | / 2.25 MHz / 459 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 3 |
| `docs/tour.md:112` | 0 | not generated: no ledger entry |  | / 2.25 MHz / 459 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 3.0 M |
| `docs/tour.md:112` | 2,000 | not generated: no ledger entry |  | / 2.25 MHz / 459 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 3.0 MHz / 2,0 |
| `docs/tour.md:112` | 0 | not generated: no ledger entry |  | / 2.25 MHz / 459 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 3.0 MHz / 2,000 / |
| `docs/tour.md:112` | 2,000 | not generated: no ledger entry |  | .25 MHz / 459 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 3.0 MHz / 2,000 / 2,000 / |
| `docs/tour.md:113` | 3.0 | not generated: no ledger entry |  | / 3.0 MHz / 2,000 / 2,000 / 0 / 2,0 |
| `docs/tour.md:113` | 2,000 | not generated: no ledger entry |  | / 3.0 MHz / 2,000 / 2,000 / 0 / 2,000 / 0 / 2,0 |
| `docs/tour.md:113` | 2,000 | not generated: no ledger entry |  | / 3.0 MHz / 2,000 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 4 |
| `docs/tour.md:113` | 0 | not generated: no ledger entry |  | / 3.0 MHz / 2,000 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 4.5 M |
| `docs/tour.md:113` | 2,000 | not generated: no ledger entry |  | / 3.0 MHz / 2,000 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 4.5 MHz / 2,0 |
| `docs/tour.md:113` | 0 | not generated: no ledger entry |  | / 3.0 MHz / 2,000 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 4.5 MHz / 2,000 / |
| `docs/tour.md:113` | 2,000 | not generated: no ledger entry |  | 0 MHz / 2,000 / 2,000 / 0 / 2,000 / 0 / 2,000 / / 4.5 MHz / 2,000 / 2,000 / |
| `docs/tour.md:114` | 4.5 | not generated: no ledger entry |  | / 4.5 MHz / 2,000 / 2,000 / 52 / 2, |
| `docs/tour.md:114` | 2,000 | not generated: no ledger entry |  | / 4.5 MHz / 2,000 / 2,000 / 52 / 2,000 / 0 / 2, |
| `docs/tour.md:114` | 2,000 | not generated: no ledger entry |  | / 4.5 MHz / 2,000 / 2,000 / 52 / 2,000 / 0 / 2,000 / /  |
| `docs/tour.md:114` | 52 | not generated: no ledger entry |  | / 4.5 MHz / 2,000 / 2,000 / 52 / 2,000 / 0 / 2,000 / / 5.0 M |
| `docs/tour.md:114` | 2,000 | not generated: no ledger entry |  | / 4.5 MHz / 2,000 / 2,000 / 52 / 2,000 / 0 / 2,000 / / 5.0 MHz / not |
| `docs/tour.md:114` | 0 | not generated: no ledger entry |  |  4.5 MHz / 2,000 / 2,000 / 52 / 2,000 / 0 / 2,000 / / 5.0 MHz / not run |
| `docs/tour.md:114` | 2,000 | not generated: no ledger entry |  |  MHz / 2,000 / 2,000 / 52 / 2,000 / 0 / 2,000 / / 5.0 MHz / not run / not r |
| `docs/tour.md:115` | 5.0 | not generated: no ledger entry |  | / 5.0 MHz / not run / not run / 0 / |
| `docs/tour.md:115` | 0 | not generated: no ledger entry |  | / 5.0 MHz / not run / not run / 0 / 2,000 / / 5.5 MHz / not run |
| `docs/tour.md:115` | 2,000 | not generated: no ledger entry |  | / 5.0 MHz / not run / not run / 0 / 2,000 / / 5.5 MHz / not run / not r |
| `docs/tour.md:116` | 5.5 | not generated: no ledger entry |  | / 5.5 MHz / not run / not run / 0 / |
| `docs/tour.md:116` | 0 | not generated: no ledger entry |  | / 5.5 MHz / not run / not run / 0 / 2,000 / The shifter of the |
| `docs/tour.md:116` | 2,000 | not generated: no ledger entry |  | / 5.5 MHz / not run / not run / 0 / 2,000 / The shifter of the chip, w |
| `docs/tour.md:118` | 4.5 | not generated: no ledger entry |  | so answers at the rise, was right up to 4.5 MHz ([evidence] (../evidence/b |
| `docs/tour.md:122` | 1.125 | not generated: no ledger entry |  | * The microcontroller's own SPI unit at 1.125 MHz reads data wrong that rea |
| `docs/tour.md:122` | 420 | not generated: no ledger entry |  | ta wrong that reach it later than about 420 ns after the fall of its cloc |
| `docs/tour.md:124` | 0.664 | not generated: no ledger entry |  |  the chip found when the host reads, at 0.664, 1.328 and 2.656 MHz. Each en |
| `docs/tour.md:124` | 1.328 | not generated: no ledger entry |  | ip found when the host reads, at 0.664, 1.328 and 2.656 MHz. Each end was w |
| `docs/tour.md:124` | 2.656 | not generated: no ledger entry |  | hen the host reads, at 0.664, 1.328 and 2.656 MHz. Each end was within 20 n |
| `docs/tour.md:124` | 20 | not generated: no ledger entry |  | .328 and 2.656 MHz. Each end was within 20 ns of the one that our own ho |
| `docs/tour.md:125` | 1.70 | not generated: no ledger entry |  | chip had searched.** At a JTAG clock of 1.70 MHz our ordinary program answ |
| `docs/tour.md:125` | 0 | ledger mention (derived) | `dap_jfind_before` |  too late for ARM's probe firmware, and 0 of 100 starts of OpenOCD were |
| `docs/tour.md:125` | 100 | not generated: no ledger entry |  | late for ARM's probe firmware, and 0 of 100 starts of OpenOCD were right. |
| `docs/tour.md:125` | 100 | ledger mention (derived) | `dap_jfind_after` |  found when the probe reads. After that 100 of 100 starts were right, wit |
| `docs/tour.md:125` | 100 | not generated: no ledger entry |  | when the probe reads. After that 100 of 100 starts were right, with nothi |
| `docs/tour.md:126` | 300 | not generated: no ledger entry |  | the chip found when the probe reads, in 300 searches at 3 clock speeds, w |
| `docs/tour.md:126` | 3 | not generated: no ledger entry |  | hen the probe reads, in 300 searches at 3 clock speeds, within 59 ns of |
| `docs/tour.md:126` | 59 | not generated: no ledger entry |  |  300 searches at 3 clock speeds, within 59 ns of what the probe's own ti |
| `docs/tour.md:127` | 5.5 | not generated: no ledger entry |  | t every host clock that we tried, up to 5.5 MHz. The program of the seale |
| `docs/tour.md:127` | 1.125 | not generated: no ledger entry |  |  the sealed trials is older and slower: 1.125 MHz on the board, 3.5 MHz in  |
| `docs/tour.md:127` | 3.5 | not generated: no ledger entry |  | der and slower: 1.125 MHz on the board, 3.5 MHz in simulation with a long |
| `docs/tour.md:128` | 28 | not generated: no ledger entry |  | as to run evenly.** With each bit up to 28 ns longer or shorter, 6 of 12 |
| `docs/tour.md:128` | 6 | not generated: no ledger entry |  | each bit up to 28 ns longer or shorter, 6 of 12 searches in simulation  |
| `docs/tour.md:128` | 12 | not generated: no ledger entry |  | bit up to 28 ns longer or shorter, 6 of 12 searches in simulation were m |
| `docs/tour.md:133` | 40 | not generated: no ledger entry |  | tions, or do what one instruction every 40 ns cannot: / Helper / What i |
| `docs/tour.md:137` | 12 | not generated: no ledger entry |  | gram sets. In simulation it runs USB at 12 Mbit/s, 10BASE-T Ethernet, an |
| `docs/tour.md:137` | 25 | not generated: no ledger entry |  | SE-T Ethernet, and SPI as controller at 25 MHz; a hart alone reaches 3.1 |
| `docs/tour.md:137` | 3.125 | not generated: no ledger entry |  | troller at 25 MHz; a hart alone reaches 3.125 MHz / / Edge launcher / predi |
| `docs/tour.md:138` | 20 | not generated: no ledger entry |  | n, and changes a pin a chosen number of 20 ns steps before or after it ( |
| `docs/tour.md:138` | 274 | not generated: no ledger entry |  | -other-side)). With it the search takes 274 instructions on one hart; wit |
| `docs/tour.md:138` | 751 | not generated: no ledger entry |  | 4 instructions on one hart; without it, 751 on two. / / Delay lines / mov |
| `docs/tour.md:139` | 1 | not generated: no ledger entry |  | e on four of the pins in steps of about 1 ns instead of 20 ns, to place |
| `docs/tour.md:139` | 20 | not generated: no ledger entry |  |  pins in steps of about 1 ns instead of 20 ns, to place data against a c |
| `docs/tour.md:140` | 512 | not generated: no ledger entry |  | / Capture memory / records up to 512 changes of the pins and the t |
| `docs/tour.md:144` | 40 | not generated: no ledger entry |  | ime.** Each hart has its own turn every 40 ns, so a program keeps its ti |
| `docs/tour.md:146` | 61 | not generated: no ledger entry |  | he pins during one reply of the search, 61 microseconds, simulated. Hart |
| `docs/tour.md:146` | 0 | not generated: no ledger entry |  | earch, 61 microseconds, simulated. Hart 0 plays an SPI device on P0 to  |
| `docs/tour.md:146` | 1 | not generated: no ledger entry |  |  P3 and searches. At the same time hart 1 sends on a UART line, hart 2  |
| `docs/tour.md:146` | 2 | not generated: no ledger entry |  |  time hart 1 sends on a UART line, hart 2 runs an I2C controller, and h |
| `docs/tour.md:146` | 3 | not generated: no ledger entry |  | hart 2 runs an I2C controller, and hart 3 sends a DShot600 frame. Every |
| `docs/tour.md:146` | 0 | not generated: no ledger entry |  | and every reply edge on P1 as when hart 0 runs alone.] (fig/wave_search_ |
| `docs/tour.md:148` | 137 | marked | `sb_settings` | In simulation, with 137 different settings of the hos |
| `docs/tour.md:148` | 40 | not generated: no ledger entry |  | harts have together, where one may wait 40 ns for the other. **A progra |
| `docs/tour.md:167` | 2 | not generated: no ledger entry |  | st first, and a stop bit. One bit lasts 2 microseconds.] (fig/wave_uart. |
| `docs/tour.md:169` | 16 | not generated: no ledger entry |  |  recorded on the FPGA. Each line is one 16-bit instruction of 40 ns, unl |
| `docs/tour.md:169` | 40 | not generated: no ledger entry |  |  Each line is one 16-bit instruction of 40 ns, unless it waits ([all ins |
| `docs/tour.md:173` | 1 | not generated: no ledger entry |  | s and a Protocol Block, the one of core 1 smaller; two 4-byte queues jo |
| `docs/tour.md:173` | 4 | not generated: no ledger entry |  | l Block, the one of core 1 smaller; two 4-byte queues join the cores. I |
| `docs/tour.md:177` | 1.72 | not generated: no ledger entry |  | ![The final layout, 1.72 mm by 0.71 mm: five memories  |
| `docs/tour.md:177` | 0.71 | not generated: no ledger entry |  | ![The final layout, 1.72 mm by 0.71 mm: five memories along the l |
| `docs/tour.md:179` | 50 | ledger mention (derived) | `clock_mhz` | Process IHP sg13cmos5l, 8x4 tiles, 50 MHz, top module `tt_um_taehyu |
| `docs/tour.md:187` | 239 | marked | `sub_reg_runs` | / Does it pass its tests? / 239 simulation runs with 1473 tes |
| `docs/tour.md:187` | 1473 | marked | `sub_reg_tests` | s its tests? / 239 simulation runs with 1473 tests: none fail, 38 are skip |
| `docs/tour.md:187` | 38 | marked | `sub_reg_skip` | lation runs with 1473 tests: none fail, 38 are skipped for stated reason |
| `docs/tour.md:188` | 477 | marked | `sub_controls_caught` | ld the tests notice a mistake? / We put 477 errors from our own list, one |
| `docs/tour.md:188` | 30 | not generated: no ledger entry |  |  we had to choose before the first run: 30 of 46 were found, and further |
| `docs/tour.md:188` | 46 | not generated: no ledger entry |  | d to choose before the first run: 30 of 46 were found, and further tests |
| `docs/tour.md:188` | 16 | not generated: no ledger entry |  | ound, and further tests found the other 16. We also changed the circuit  |
| `docs/tour.md:188` | 1650 | marked | `mut5v4_valid` | e also changed the circuit at random in 1650 ways, one at a time: the test |
| `docs/tour.md:188` | 1363 | marked | `mut5v4_killed` | 0 ways, one at a time: the tests caught 1363, further tests caught 200 of  |
| `docs/tour.md:188` | 200 | marked | `mut5v4_later_caught` | tests caught 1363, further tests caught 200 of the others, 75 are proven  |
| `docs/tour.md:188` | 75 | marked | `mut5v4_same_all` | further tests caught 200 of the others, 75 are proven to change nothing, |
| `docs/tour.md:188` | 4 | marked | `mut5v4_unused` | s, 75 are proven to change nothing, and 4 are in a module that the chip |
| `docs/tour.md:188` | 8 | marked | `mut5v4_open` | le that the chip does not use. The last 8 change a detail that no docum |
| `docs/tour.md:189` | 180 | not generated: no ledger entry |  | oes it run in hardware? / The inputs of 180 simulated tests were played i |
| `docs/tour.md:189` | 175 | not generated: no ledger entry |  |  played into the circuit in an FPGA. In 175 the outputs were right. The o |
| `docs/tour.md:189` | 5 | not generated: no ledger entry |  | n 175 the outputs were right. The other 5 count as failed: both sides d |
| `docs/tour.md:189` | 121 | not generated: no ledger entry |  | replay cannot show. Later the inputs of 121 tests of the 12 protocols tha |
| `docs/tour.md:189` | 12 | not generated: no ledger entry |  | w. Later the inputs of 121 tests of the 12 protocols that did not exist  |
| `docs/tour.md:189` | 121 | ledger mention (derived) | `invented_board_same` |  not exist were played the same way: in 121 the outputs were right in two |
| `docs/tour.md:189` | 9 | not generated: no ledger entry |  | 121 the outputs were right in two runs; 9 tests of `inv_cb`, `inv_dp`,  |
| `docs/tour.md:189` | 5 | not generated: no ledger entry |  | s are too long for the replayer. Of the 5 faster ones 39 tests were pla |
| `docs/tour.md:189` | 39 | not generated: no ledger entry |  |  for the replayer. Of the 5 faster ones 39 tests were played, and all 39 |
| `docs/tour.md:189` | 39 | not generated: no ledger entry |  | ster ones 39 tests were played, and all 39 were right in two runs, after |
| `docs/tour.md:189` | 7 | not generated: no ledger entry |  | run that failed by errors of our tools; 7 cannot be played / [130] (../e |
| `docs/tour.md:189` | 130 | not generated: no ledger entry |  | ors of our tools; 7 cannot be played / [130] (../evidence/board_v4_8ead829 |
| `docs/tour.md:189` | 50 | not generated: no ledger entry |  | oard_v4_8ead8296_20261223/summary.md), [50] (../evidence/board_rest1_8ead |
| `docs/tour.md:189` | 12 | not generated: no ledger entry |  | rd_rest3_8ead8296_20261226/README.md), [12 invented] (../evidence/board_i |
| `docs/tour.md:189` | 5 | not generated: no ledger entry |  | invented_8ead8296_20261227/README.md), [5 faster and `inv_w2`] (../evide |
| `docs/tour.md:190` | 65,536 | not generated: no ledger entry |  | ? / With Yosys, Z3 and ABC: each of the 65,536 instruction words does what t |
| `docs/tour.md:190` | 155 | not generated: no ledger entry |  | inal layout behaves like the source. Of 155 errors planted for the other  |
| `docs/tour.md:190` | 152 | not generated: no ledger entry |  |  planted for the other proofs they find 152; the other 3 were [not decide |
| `docs/tour.md:190` | 3 | not generated: no ledger entry |  | e other proofs they find 152; the other 3 were [not decided in the time |
| `docs/tour.md:191` | 50 | not generated: no ledger entry |  | oes it fit? / 8x4 Tiny Tapeout tiles at 50 MHz, 81 % of the area filled. |
| `docs/tour.md:191` | 81 | ledger mention (derived) | `fin_utilization_pct` | it? / 8x4 Tiny Tapeout tiles at 50 MHz, 81 % of the area filled. Timing  |
| `docs/tour.md:191` | 1.63 | not generated: no ledger entry |  | out each time. The smallest margins are 1.63 ns for setup and 0.078 ns for |
| `docs/tour.md:191` | 0.078 | not generated: no ledger entry |  | llest margins are 1.63 ns for setup and 0.078 ns for hold / [official] (../e |
| `docs/tour.md:192` | 298 | marked | `ots_proofs` | e plans written before the runs? / Yes. 298 files, among them the plans,  |
| `docs/tour.md:200` | 55 | not generated: no ledger entry |  | In 55 settings of eleven protocols  |
| `docs/tour.md:200` | 22 | not generated: no ledger entry |  | d no error, and all data were right. In 22 more runs something was wrong |
| `docs/tour.md:202` | 8.3 | not generated: no ledger entry |  | he same list then ran ten more times in 8.3 hours, each time with new dat |
| `docs/tour.md:202` | 550 | not generated: no ledger entry |  |  8.3 hours, each time with new data. Of 550 test runs five failed ([what  |
| `docs/tour.md:204` | 500 | not generated: no ledger entry |  | controller also sent SWO trace at up to 500 kbit/s and I2S audio with a b |
| `docs/tour.md:204` | 2 | not generated: no ledger entry |  | and I2S audio with a bit clock of up to 2 MHz, and the chip only receiv |
| `docs/tour.md:204` | 14 | not generated: no ledger entry |  | o 2 MHz, and the chip only received. In 14 settings nothing was wrong (2 |
| `docs/tour.md:204` | 20,000 | not generated: no ledger entry |  | ived. In 14 settings nothing was wrong (20,000 SWO packets, 694,690 I2S fram |
| `docs/tour.md:204` | 694,690 | not generated: no ledger entry |  |  nothing was wrong (20,000 SWO packets, 694,690 I2S frames), and in 7 more ru |
| `docs/tour.md:204` | 7 | not generated: no ledger entry |  | WO packets, 694,690 I2S frames), and in 7 more runs something was wrong |
| `docs/tour.md:213` | 20 | not generated: no ledger entry |  |  or releases goes back after one clock (20 ns), if the same hart also wr |
| `docs/tour.md:213` | 40 | not generated: no ledger entry |  | as lifted the select line for less than 40 ns. No program here is affect |
| `docs/tour.md:215` | 8 | not generated: no ledger entry |  | - **Long runs of earlier versions.** An 8-hour run stopped after 31 min |
| `docs/tour.md:215` | 31 | marked | `sub_soak_fail_min` | versions.** An 8-hour run stopped after 31 minutes at a read of an STM32 |
| `docs/tour.md:215` | 24 | not generated: no ledger entry |  | read of an STM32F446 over SWD, and in a 24-hour SPI run 12 of 1,589,702  |
| `docs/tour.md:215` | 12 | not generated: no ledger entry |  | F446 over SWD, and in a 24-hour SPI run 12 of 1,589,702 transfers were w |
| `docs/tour.md:215` | 1,589,702 | not generated: no ledger entry |  | ver SWD, and in a 24-hour SPI run 12 of 1,589,702 transfers were wrong, all wit |
| `docs/tour.md:215` | 190 | not generated: no ledger entry |  | 89,702 transfers were wrong, all within 190 seconds ([counts] (../evidence |
| `docs/tour.md:215` | 8 | not generated: no ledger entry |  | hown)). The submitted version passed an 8-hour run of six tests in a lo |
| `docs/tour.md:215` | 8 | not generated: no ledger entry |  | rd_soak_v4_8h_20261223/README.md)), and 8 hours of repeated searches ag |
| `docs/tour.md:216` | 8 | not generated: no ledger entry |  | - **The 8-hour run against the microcon |
| `docs/tour.md:216` | 550 | not generated: no ledger entry |  | ainst the microcontroller failed.** All 550 test runs had to be right, an |
| `docs/tour.md:216` | 550 | not generated: no ledger entry |  |  likely causes removed, passed: none of 550 test runs had an error ([reco |
| `docs/tour.md:217` | 39 | not generated: no ledger entry |  | e faster made-up protocols failed.** Of 39 tests 37 gave the outputs of  |
| `docs/tour.md:217` | 37 | not generated: no ledger entry |  | made-up protocols failed.** Of 39 tests 37 gave the outputs of their sim |
| `docs/tour.md:217` | 8 | not generated: no ledger entry |  | s of their simulation, two did not, and 8 of 39 input controls missed t |
| `docs/tour.md:217` | 39 | not generated: no ledger entry |  | their simulation, two did not, and 8 of 39 input controls missed their p |
| `docs/tour.md:217` | 39 | not generated: no ledger entry |  | ADME.md)). With the tools corrected all 39 passed, in two runs ([second  |
| `docs/tour.md:218` | 15 | not generated: no ledger entry |  | he layout missed its goal.** We planted 15 errors to test it. The proof  |
| `docs/tour.md:218` | 12 | not generated: no ledger entry |  | d 15 errors to test it. The proof found 12 in its time limit, two short  |
| `docs/tour.md:219` | 77 | not generated: no ledger entry |  | *A rule of ours was wrong.** One of the 77 rows of the run against the S |
| `docs/tour.md:220` | 1.125 | not generated: no ledger entry |  | over our wires than in simulation.** At 1.125 MHz all was right. At 2.25 MH |
| `docs/tour.md:220` | 2.25 | not generated: no ledger entry |  | ation.** At 1.125 MHz all was right. At 2.25 MHz the answers of the progra |
| `docs/tour.md:220` | 4.5 | not generated: no ledger entry |  | Block was still right there, but not at 4.5 MHz ([wires] (board/README.md# |
| `docs/tour.md:220` | 5.5 | not generated: no ledger entry |  | ght at every clock that we tried, up to 5.5 MHz ([table] (#what-the-found- |
| `docs/tour.md:222` | 47,400 | not generated: no ledger entry |  | after a failed run.** The chip answered 47,400 page requests of curl, and Ch |
| `docs/overview.md:98` | 239 | not generated: no ledger entry |  | ` of v4) every run of this tree passes: 239 runs, 1,473 tests, 1,435 pass |
| `docs/overview.md:98` | 1,473 | not generated: no ledger entry |  | very run of this tree passes: 239 runs, 1,473 tests, 1,435 pass, none fail, |
| `docs/overview.md:98` | 1,435 | not generated: no ledger entry |  | his tree passes: 239 runs, 1,473 tests, 1,435 pass, none fail, 38 skipped,  |
| `docs/overview.md:98` | 38 | not generated: no ledger entry |  | ns, 1,473 tests, 1,435 pass, none fail, 38 skipped, on commit `e2efae78` |
| `docs/overview.md:98` | 73 | not generated: no ledger entry |  |  skipped, on commit `e2efae78`, and the 73 frozen tests of the fourth bl |
| `docs/overview.md:98` | 73 | not generated: no ledger entry |  | x modules, run again by the blind rule (73 pass) ([evidence] (../evidence |
| `docs/overview.md:98` | 238 | not generated: no ledger entry |  | _20261225/cut_off_first_attempts)); the 238 runs of the `test_all` plan a |
| `docs/overview.md:98` | 208 | not generated: no ledger entry |  | dence/ci_test_all_51777783606); earlier 208 runs on `1eecfff2`, [record] ( |
| `docs/overview.md:98` | 189 | not generated: no ledger entry |  | dence/regression_r3_8c316b21_20261224); 189 runs, [record] (../evidence/re |
| `docs/overview.md:98` | 1,182 | not generated: no ledger entry |  | /evidence/regression_src_8c316b21); v2: 1,182 tests, [record] (../evidence/r |
| `docs/overview.md:99` | 77 | marked | `sub_formal_mutants` |  / on the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in  |
| `docs/overview.md:99` | 77 | marked | `sub_formal_planted` | the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in the sc |
| `docs/overview.md:99` | 24 | not generated: no ledger entry |  | ts; on the whole chip it is checked for 24 half-clock steps from reset.  |
| `docs/overview.md:99` | 7 | marked | `sub_formal_scripts_pass` | ked for 24 half-clock steps from reset. 7 of the eight end in PASS. The |
| `docs/overview.md:99` | 44 | marked | `sub_formal_coreiso_clocks` | ation, is bounded: no counterexample in 44 clocks and its reachability c |
| `docs/overview.md:99` | 38 | not generated: no ledger entry |  | s reachability control PASS (a trace of 38 clocks); its run stopped befo |
| `docs/overview.md:99` | 6 | marked | `sub_formal_coreiso_caught` | ted bugs were caught in a separate run, 6 of 6 ([evidence] (../evidence/ |
| `docs/overview.md:99` | 6 | not generated: no ledger entry |  | ugs were caught in a separate run, 6 of 6 ([evidence] (../evidence/forma |
| `docs/overview.md:99` | 13 | not generated: no ledger entry |  | 261223)). Hart isolation within a core (13 of 13 planted bugs) and the l |
| `docs/overview.md:99` | 13 | not generated: no ledger entry |  | )). Hart isolation within a core (13 of 13 planted bugs) and the launche |
| `docs/overview.md:99` | 20 | not generated: no ledger entry |  | rference_8c316b21_20261225)). The other 20 scripts of `formal/` were run |
| `docs/overview.md:99` | 17 | not generated: no ledger entry |  | der one registration and its additions: 17 pass as whole scripts; su, su |
| `docs/overview.md:100` | 51475500121 | not generated: no ledger entry |  | e precheck and the gate-level test (run 51475500121 with LibreLane 3.1.0; the sam |
| `docs/overview.md:100` | 3.1 | not generated: no ledger entry |  | el test (run 51475500121 with LibreLane 3.1.0; the same netlist routed di |
| `docs/overview.md:100` | 3.1 | not generated: no ledger entry |  | ssion_20261226)).<br>Locally (LibreLane 3.1.0rc1, the PDK of the official |
| `docs/overview.md:101` | 9,388 | not generated: no ledger entry |  | ost hiding its timing under a seal, all 9,388 true seals fit within 50 ns a |
| `docs/overview.md:101` | 50 | not generated: no ledger entry |  | a seal, all 9,388 true seals fit within 50 ns and all 612 false ones wer |
| `docs/overview.md:101` | 612 | not generated: no ledger entry |  | 388 true seals fit within 50 ns and all 612 false ones were noticed ([evi |
| `docs/overview.md:101` | 4,657 | not generated: no ledger entry |  | d run near the rise of the host's clock 4,657 of 4,657 and 343 of 343, with |
| `docs/overview.md:101` | 4,657 | not generated: no ledger entry |  | r the rise of the host's clock 4,657 of 4,657 and 343 of 343, with a wider  |
| `docs/overview.md:101` | 343 | not generated: no ledger entry |  |  of the host's clock 4,657 of 4,657 and 343 of 343, with a wider limit fo |
| `docs/overview.md:101` | 343 | not generated: no ledger entry |  |  host's clock 4,657 of 4,657 and 343 of 343, with a wider limit for the l |
| `docs/overview.md:101` | 47,522 | not generated: no ledger entry |  | d8b_20261225/summary.md)). Eight hours, 47,522 searches, none wrong ([eviden |
| `docs/overview.md:101` | 751 | not generated: no ledger entry |  | he launcher gave the same answers, with 751 words instead of 274 ([eviden |
| `docs/overview.md:101` | 274 | not generated: no ledger entry |  | same answers, with 751 words instead of 274 ([evidence] (../evidence/board |
| `docs/overview.md:101` | 72 | not generated: no ledger entry |  | d_ps_spi_v2_27f8cb46_20261225)), I2C at 72 SCL rates ([evidence] (../evid |
| `docs/overview.md:101` | 72 | not generated: no ledger entry |  | gainst an STM32G474's I2C controller at 72 settings, [evidence] (../evide |
| `docs/overview.md:101` | 72 | not generated: no ledger entry |  |  from the acknowledge bit alone, CAN at 72 settings: the read point, the |
| `docs/overview.md:102` | 55 | not generated: no ledger entry |  | C, acknowledge and edges by themselves: 55 settings, no error; 22 contro |
| `docs/overview.md:102` | 22 | not generated: no ledger entry |  | s by themselves: 55 settings, no error; 22 controls, each noticed; the r |
| `docs/overview.md:102` | 8.3 | not generated: no ledger entry |  | -ours)). The same list ran ten times in 8.3 hours, and five of 550 rows h |
| `docs/overview.md:102` | 550 | not generated: no ledger entry |  | ran ten times in 8.3 hours, and five of 550 rows had errors ([evidence] (. |
| `docs/overview.md:102` | 14 | not generated: no ledger entry |  | audio unit of the same microcontroller: 14 settings, no error; 7 control |
| `docs/overview.md:102` | 7 | not generated: no ledger entry |  | microcontroller: 14 settings, no error; 7 controls, each noticed; not t |
| `docs/overview.md:102` | 500 | not generated: no ledger entry |  | ; not tested: SWO in Manchester code at 500 kbit/s, SWO in NRZ at 1 Mbit/ |
| `docs/overview.md:102` | 1 | not generated: no ledger entry |  | ester code at 500 kbit/s, SWO in NRZ at 1 Mbit/s and the chip's own tra |
| `docs/overview.md:103` | 40 | not generated: no ledger entry |  |  same built-in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/ |
| `docs/overview.md:103` | 40 | not generated: no ledger entry |  | built-in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([ev |
| `docs/overview.md:103` | 125 | not generated: no ledger entry |  | in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([evidence] |
| `docs/overview.md:103` | 250 | not generated: no ledger entry |  | ers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([evidence] (../evidenc |
| `docs/overview.md:103` | 100 | not generated: no ledger entry |  | M firmware read and written over I2C at 100 and at 400 kHz, 256 of 256 by |
| `docs/overview.md:103` | 400 | not generated: no ledger entry |  | read and written over I2C at 100 and at 400 kHz, 256 of 256 bytes right e |
| `docs/overview.md:103` | 256 | not generated: no ledger entry |  | written over I2C at 100 and at 400 kHz, 256 of 256 bytes right each time  |
| `docs/overview.md:103` | 256 | not generated: no ledger entry |  |  over I2C at 100 and at 400 kHz, 256 of 256 bytes right each time ([evide |
| `docs/overview.md:103` | 132 | not generated: no ledger entry |  | the chip (a replay, bit `8ead8296`): of 132 rows (130 different ones) 131 |
| `docs/overview.md:103` | 130 | not generated: no ledger entry |  | a replay, bit `8ead8296`): of 132 rows (130 different ones) 131 PASS, and |
| `docs/overview.md:103` | 131 | not generated: no ledger entry |  | 296`): of 132 rows (130 different ones) 131 PASS, and the last passed whe |
| `docs/overview.md:103` | 2 | not generated: no ledger entry |  | rows for the functions new in v4 passed 2 of 2 runs after a first attem |
| `docs/overview.md:103` | 2 | not generated: no ledger entry |  | for the functions new in v4 passed 2 of 2 runs after a first attempt fa |
| `docs/overview.md:103` | 52 | not generated: no ledger entry |  | 296_20261223/summary.md)); eight hours, 52 cycles, `SOAK_END PASS`, two  |
| `docs/overview.md:103` | 3 | not generated: no ledger entry |  | test and the bring-up (bit `27f8cb46`): 3 of 3 rounds ([evidence] (../ev |
| `docs/overview.md:103` | 3 | not generated: no ledger entry |  | and the bring-up (bit `27f8cb46`): 3 of 3 rounds ([evidence] (../evidenc |
| `docs/overview.md:103` | 20 | not generated: no ledger entry |  |  in the damaged part of the FPGA, rises 20 to 40 ns late ([evidence] (../ |
| `docs/overview.md:103` | 40 | not generated: no ledger entry |  | e damaged part of the FPGA, rises 20 to 40 ns late ([evidence] (../eviden |
| `docs/overview.md:103` | 1.4 | not generated: no ledger entry |  | ry.md)), but both raise a line to about 1.4 V only, and a pull-up has to  |
| `docs/overview.md:104` | 134 | not generated: no ledger entry |  | 2 (bits `b9921653`, `278a2d1c`): of the 134 replay rows that passed on v1 |
| `docs/overview.md:104` | 130 | not generated: no ledger entry |  |  the 134 replay rows that passed on v1, 130 PASS at the first judgement;  |
| `docs/overview.md:104` | 55 | not generated: no ledger entry |  | SS at the first judgement; eight hours, 55 cycles; these runs against th |
| `docs/overview.md:104` | 0 | not generated: no ledger entry |  | AN controller, also with errors put in (0 of 28 steps differ), as regis |
| `docs/overview.md:104` | 28 | not generated: no ledger entry |  | ntroller, also with errors put in (0 of 28 steps differ), as registered, |
| `docs/overview.md:104` | 8 | not generated: no ledger entry |  | ed on the FPGA's own capture (ILA). Its 8-hour run failed after 31 minu |
| `docs/overview.md:104` | 31 | not generated: no ledger entry |  | ture (ILA). Its 8-hour run failed after 31 minutes on one SWD read of an |
| `docs/overview.md:104` | 60 | not generated: no ledger entry |  | 32F446; repeated, those reads differ in 60 % of runs with the previous b |
| `docs/overview.md:111` | 50 | not generated: no ledger entry |  | IHP sg13cmos5l, Tiny Tapeout 8x4 tiles, 50 MHz / / Execution / 4 harts i |
| `docs/overview.md:112` | 4 | not generated: no ledger entry |  | / Execution / 4 harts in 2 cores, one instruc |
| `docs/overview.md:112` | 2 | not generated: no ledger entry |  | / Execution / 4 harts in 2 cores, one instruction per ha |
| `docs/overview.md:112` | 40 | not generated: no ledger entry |  | 2 cores, one instruction per hart every 40 ns (one *tick* = 2 clocks) /  |
| `docs/overview.md:112` | 2 | not generated: no ledger entry |  | tion per hart every 40 ns (one *tick* = 2 clocks) / / Memories (5 SRAM  |
| `docs/overview.md:113` | 5 | not generated: no ledger entry |  | / Memories (5 SRAM macros) / per core: prog |
| `docs/overview.md:113` | 1024 | ledger mention (derived) | `prog_words_i5b` | ies (5 SRAM macros) / per core: program 1024 x 16 bit and a shared SRAM of |
| `docs/overview.md:113` | 16 | not generated: no ledger entry |  | SRAM macros) / per core: program 1024 x 16 bit and a shared SRAM of 1 KB |
| `docs/overview.md:113` | 1 | not generated: no ledger entry |  | gram 1024 x 16 bit and a shared SRAM of 1 KB (128 bytes of it the data  |
| `docs/overview.md:113` | 128 | not generated: ledger `in_repo` | `data_memory_bytes` | 024 x 16 bit and a shared SRAM of 1 KB (128 bytes of it the data memory); |
| `docs/overview.md:113` | 512 | ledger mention (derived) | `capture_deep_entries` | the data memory); one capture memory of 512 entries; core 0's shared SRAM |
| `docs/overview.md:113` | 0 | not generated: no ledger entry |  | one capture memory of 512 entries; core 0's shared SRAM also holds the  |
| `docs/overview.md:113` | 128 | not generated: ledger `in_repo` | `frame_buffer_bytes` | es; core 0's shared SRAM also holds the 128-byte frame buffer / / Firmwar |
| `docs/overview.md:114` | 183 | marked | `fw_files` | / Firmware / 183 files: 169 hand-written, 14 g |
| `docs/overview.md:114` | 169 | marked | `fw_hand_written` | / Firmware / 183 files: 169 hand-written, 14 generated fr |
| `docs/overview.md:114` | 14 | marked | `fw_generated` | Firmware / 183 files: 169 hand-written, 14 generated from tables; the la |
| `docs/overview.md:114` | 833 | marked | `fw_largest_words` | generated from tables; the largest uses 833 words / / Fastest in firmware |
| `docs/overview.md:115` | 3.125 | not generated: no ledger entry |  | / Fastest in firmware / UART 3.125 Mbaud full duplex, SPI master |
| `docs/overview.md:115` | 3.125 | not generated: no ledger entry |  | ART 3.125 Mbaud full duplex, SPI master 3.125 MHz, I2C target 1 MHz (with c |
| `docs/overview.md:115` | 1 | not generated: no ledger entry |  | uplex, SPI master 3.125 MHz, I2C target 1 MHz (with clock stretching) / |
| `docs/submission.md:7` | 183 | marked | `fw_files` | , I2C, CAN, USB, SWD and many more from 183 firmware files. - **Four smal |
| `docs/submission.md:8` | 40 | not generated: no ledger entry |  |  cores. Each runs one instruction every 40 ns; one instruction can drive |
| `docs/submission.md:10` | 20 | not generated: no ledger entry |  | re or after the clock edge, in steps of 20 ns. So it finds the earliest  |
| `docs/submission.md:17` | 1 | not generated: no ledger entry |  | ### 1. From a device's place the ch |
| `docs/submission.md:23` | 10,000 | not generated: no ledger entry |  | troller with our firmware, over wires / 10,000 trials with hidden timing / B |
| `docs/submission.md:23` | 9388 | marked | `ka_true_fit` | nd printed a SHA-256 hash of it. In all 9388 trials with a true hash, both |
| `docs/submission.md:23` | 50 | not generated: no ledger entry |  | with a true hash, both ends were within 50 ns of the place that the hidd |
| `docs/submission.md:23` | 612 | marked | `ka_false_noticed` | place that the hidden numbers give. All 612 hashes of false numbers were  |
| `docs/submission.md:24` | 5,000 | not generated: no ledger entry |  | ame, reads near the rise of the clock / 5,000 trials with hidden timing / A |
| `docs/submission.md:24` | 4,657 | not generated: no ledger entry |  | / 5,000 trials with hidden timing / All 4,657 trials with true numbers fitt |
| `docs/submission.md:24` | 50 | not generated: no ledger entry |  | ue numbers fitted: the early end within 50 ns, the late end within 90 ns |
| `docs/submission.md:24` | 90 | not generated: no ledger entry |  | y end within 50 ns, the late end within 90 ns. All 343 false ones were n |
| `docs/submission.md:24` | 343 | not generated: no ledger entry |  | n 50 ns, the late end within 90 ns. All 343 false ones were noticed ([evi |
| `docs/submission.md:25` | 2 | not generated: no ledger entry |  | / **SPI**, the Zynq's controller / 2 clock speeds / Both ends with |
| `docs/submission.md:25` | 20 | not generated: no ledger entry |  | ler / 2 clock speeds / Both ends within 20 ns of the host's own sweep ([ |
| `docs/submission.md:26` | 3 | not generated: no ledger entry |  | 474, its driver unchanged, over wires / 3 clock speeds: 0.664, 1.328 an |
| `docs/submission.md:26` | 0.664 | not generated: no ledger entry |  | unchanged, over wires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The dr |
| `docs/submission.md:26` | 1.328 | not generated: no ledger entry |  | ed, over wires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The driver re |
| `docs/submission.md:26` | 2.656 | not generated: no ledger entry |  | ires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The driver reads a bloc |
| `docs/submission.md:26` | 20 | not generated: no ledger entry |  | e the chip found both ends, each within 20 ns of the end that our own ho |
| `docs/submission.md:27` | 21 | not generated: no ledger entry |  | d OpenOCD, both unchanged, over wires / 21 of 21 searches at two clocks: |
| `docs/submission.md:27` | 21 | not generated: no ledger entry |  | OCD, both unchanged, over wires / 21 of 21 searches at two clocks: 1.14  |
| `docs/submission.md:27` | 1.14 | not generated: no ledger entry |  | ires / 21 of 21 searches at two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MH |
| `docs/submission.md:27` | 1.70 | not generated: no ledger entry |  | 21 searches at two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MHz our ordinar |
| `docs/submission.md:27` | 1.70 | not generated: no ledger entry |  |  two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MHz our ordinary program is t |
| `docs/submission.md:27` | 0 | ledger mention (derived) | `dap_jfind_before` | nary program is too late for the probe: 0 of 100 starts of OpenOCD were |
| `docs/submission.md:27` | 100 | not generated: no ledger entry |  | program is too late for the probe: 0 of 100 starts of OpenOCD were right. |
| `docs/submission.md:27` | 40 | not generated: no ledger entry |  | ere right. The chip then moved its data 40 ns earlier at each start. Ope |
| `docs/submission.md:27` | 100 | ledger mention (derived) | `dap_jfind_after` | his alone the chip found both ends, and 100 of 100 starts were right ([ev |
| `docs/submission.md:27` | 100 | not generated: no ledger entry |  | ne the chip found both ends, and 100 of 100 starts were right ([evidence] |
| `docs/submission.md:28` | 300 | ledger mention (derived) | `dap_find_searches` | d OpenOCD, both unchanged, over wires / 300 searches at 3 clock speeds: 0 |
| `docs/submission.md:28` | 3 | not generated: no ledger entry |  | unchanged, over wires / 300 searches at 3 clock speeds: 0.28, 0.53 and  |
| `docs/submission.md:28` | 0.28 | not generated: no ledger entry |  | wires / 300 searches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD  |
| `docs/submission.md:28` | 0.53 | not generated: no ledger entry |  | / 300 searches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD asks a |
| `docs/submission.md:28` | 0.82 | not generated: no ledger entry |  | rches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD asks again afte |
| `docs/submission.md:28` | 59 | ledger mention (derived) | `dap_find_worst_ns` |  alone the chip found both ends, within 59 ns of the two moments at whic |
| `docs/submission.md:29` | 7,200 | not generated: no ledger entry |  | / **I2C**, the Zynq's controller / 7,200 searches at 72 clock speeds,  |
| `docs/submission.md:29` | 72 | not generated: no ledger entry |  | e Zynq's controller / 7,200 searches at 72 clock speeds, 101 to 379 kHz  |
| `docs/submission.md:29` | 101 | not generated: no ledger entry |  | er / 7,200 searches at 72 clock speeds, 101 to 379 kHz / The early end, w |
| `docs/submission.md:29` | 379 | not generated: no ledger entry |  | 200 searches at 72 clock speeds, 101 to 379 kHz / The early end, which te |
| `docs/submission.md:29` | 20 | not generated: no ledger entry |  | ch tells the moment of the read, within 20 ns of the host's own sweep ea |
| `docs/submission.md:30` | 2,880 | not generated: no ledger entry |  | ontroller of an STM32G474, over wires / 2,880 searches at 72 settings, 115  |
| `docs/submission.md:30` | 72 | not generated: no ledger entry |  | M32G474, over wires / 2,880 searches at 72 settings, 115 to 355 kHz / Bo |
| `docs/submission.md:30` | 115 | not generated: no ledger entry |  |  wires / 2,880 searches at 72 settings, 115 to 355 kHz / Both ends within |
| `docs/submission.md:30` | 355 | not generated: no ledger entry |  | / 2,880 searches at 72 settings, 115 to 355 kHz / Both ends within 40 ns  |
| `docs/submission.md:30` | 40 | not generated: no ledger entry |  | ings, 115 to 355 kHz / Both ends within 40 ns of the host's own sweep, w |
| `docs/submission.md:31` | 7,200 | not generated: no ledger entry |  | troller, with no program on that side / 7,200 searches at 72 settings, 103  |
| `docs/submission.md:31` | 72 | not generated: no ledger entry |  | rogram on that side / 7,200 searches at 72 settings, 103 to 335 kbit/s / |
| `docs/submission.md:31` | 103 | not generated: no ledger entry |  | t side / 7,200 searches at 72 settings, 103 to 335 kbit/s / The same idea |
| `docs/submission.md:31` | 335 | not generated: no ledger entry |  | / 7,200 searches at 72 settings, 103 to 335 kbit/s / The same idea with a |
| `docs/submission.md:31` | 56 | not generated: no ledger entry |  |  it found the moment of the read within 56 ns of the one set in the cont |
| `docs/submission.md:32` | 320 | not generated: no ledger entry |  | H converter that is on the FPGA board / 320 reads at 8 settings; the conv |
| `docs/submission.md:32` | 8 | not generated: no ledger entry |  | hat is on the FPGA board / 320 reads at 8 settings; the converter in a  |
| `docs/submission.md:32` | 20 | not generated: no ledger entry |  |  One low pulse, made longer in steps of 20 ns, shows each read: the retu |
| `docs/submission.md:32` | 0 | not generated: no ledger entry |  | ws each read: the returned byte gains a 0 bit. Both ends of all 320 rea |
| `docs/submission.md:32` | 320 | not generated: no ledger entry |  | ed byte gains a 0 bit. Both ends of all 320 reads were within 40 ns of th |
| `docs/submission.md:32` | 40 | not generated: no ledger entry |  |  Both ends of all 320 reads were within 40 ns of the place that the manu |
| `docs/submission.md:32` | 40 | not generated: no ledger entry |  | t the manual gives. The converter reads 40 % into the bit; its data shee |
| `docs/submission.md:34` | 5.5 | not generated: no ledger entry |  | ver the same wires this was right up to 5.5 MHz. A program that waits for |
| `docs/submission.md:34` | 1.125 | not generated: no ledger entry |  | aits for the clock edge was right up to 1.125 MHz, one that answers half a  |
| `docs/submission.md:34` | 3 | not generated: no ledger entry |  | one that answers half a bit early up to 3 MHz, and the chip's shifter,  |
| `docs/submission.md:34` | 4.5 | not generated: no ledger entry |  | hip's shifter, used the same way, up to 4.5 MHz ([evidence] (../evidence/b |
| `docs/submission.md:36` | 127 | not generated: no ledger entry |  |  the chip can move its reply by at most 127 steps (2.54 us). The late end |
| `docs/submission.md:36` | 2.54 | not generated: no ledger entry |  | an move its reply by at most 127 steps (2.54 us). The late end lies beyond |
| `docs/submission.md:38` | 3 | not generated: no ledger entry |  | ot-pass)); a third version passed, with 3 of 253 blocks refused instead |
| `docs/submission.md:38` | 253 | not generated: no ledger entry |  | ss)); a third version passed, with 3 of 253 blocks refused instead of 214 |
| `docs/submission.md:38` | 214 | not generated: no ledger entry |  | with 3 of 253 blocks refused instead of 214 ([evidence] (../evidence/board |
| `docs/submission.md:40` | 2 | not generated: no ledger entry |  | ### 2. A new protocol is a new prog |
| `docs/submission.md:42` | 14 | marked | `heldout_drawn_r3_r4` | nd then a draw by lot picked protocols, 14 in all. All were written in f |
| `docs/submission.md:44` | 14 | not generated: no ledger entry |  | - Five of the 14 also ran over real wires, aga |
| `docs/submission.md:45` | 14 | not generated: no ledger entry |  | - Seven of the 14 failed at first: three throug |
| `docs/submission.md:46` | 60 | not generated: no ledger entry |  | - From a list that is not ours, the 60 decoders of sigrok that read  |
| `docs/submission.md:46` | 48 | not generated: no ledger entry |  | ers of sigrok that read wires directly, 48 read what the chip sends ([th |
| `docs/submission.md:46` | 60 | not generated: no ledger entry |  | ctly, 48 read what the chip sends ([the 60 decoders] (../heldout/sigrok_l |
| `docs/submission.md:47` | 48 | not generated: no ledger entry |  | - Seven of these 48 do not run at the protocol's  |
| `docs/submission.md:48` | 12 | not generated: no ledger entry |  | ote them down: with firmware alone, all 12 pass all their tests, and eig |
| `docs/submission.md:49` | 120 | not generated: no ledger entry |  | ive faster ones, with bits or clocks of 120 to 340 ns, came from a later  |
| `docs/submission.md:49` | 340 | not generated: no ledger entry |  | ter ones, with bits or clocks of 120 to 340 ns, came from a later draw of |
| `docs/submission.md:49` | 14 | not generated: no ledger entry |  |  up a Protocol Block. The tests noticed 14 of 15 mistakes planted in the |
| `docs/submission.md:49` | 15 | not generated: no ledger entry |  | Protocol Block. The tests noticed 14 of 15 mistakes planted in the progr |
| `docs/submission.md:51` | 17 | not generated: no ledger entry |  | - Nine of the 17 programs, those that did not  |
| `docs/submission.md:51` | 8 | not generated: no ledger entry |  | rote from the text and the bench alone: 8 of the nine programs pass all |
| `docs/submission.md:51` | 89 | not generated: no ledger entry |  | ams pass all of their second tests, and 89 of 90 tests pass; corrected a |
| `docs/submission.md:51` | 90 | not generated: no ledger entry |  | ss all of their second tests, and 89 of 90 tests pass; corrected after a |
| `docs/submission.md:51` | 12 | not generated: no ledger entry |  |  again, the tests of `inv_q1` all pass (12 of 12); the tests noticed 23  |
| `docs/submission.md:51` | 12 | not generated: no ledger entry |  | , the tests of `inv_q1` all pass (12 of 12); the tests noticed 23 of the |
| `docs/submission.md:51` | 23 | not generated: no ledger entry |  |  all pass (12 of 12); the tests noticed 23 of the 27 planted mistakes of |
| `docs/submission.md:51` | 27 | not generated: no ledger entry |  | (12 of 12); the tests noticed 23 of the 27 planted mistakes of the first |
| `docs/submission.md:51` | 2 | not generated: no ledger entry |  | the corrected tests of `inv_q1` noticed 2 of 3 ([evidence] (../evidence/ |
| `docs/submission.md:51` | 3 | not generated: no ledger entry |  | orrected tests of `inv_q1` noticed 2 of 3 ([evidence] (../evidence/secon |
| `docs/submission.md:56` | 3 | not generated: no ledger entry |  | ### 3. An edge lands where the firm |
| `docs/submission.md:61` | 4 | not generated: no ledger entry |  | ### 4. No hart can change another o |
| `docs/submission.md:64` | 137 | marked | `sb_settings` | I2C and DShot600 on the other three. In 137 settings of the host no edge  |
| `docs/submission.md:65` | 63 | marked | `nonint_controls` | - To test the proof, 63 errors were planted, one at a |
| `docs/submission.md:65` | 44 | not generated: no ledger entry |  |  errors were planted, one at a time. In 44 the circuit was changed. In t |
| `docs/submission.md:65` | 19 | not generated: no ledger entry |  | 4 the circuit was changed. In the other 19 the circuit stayed as it was, |
| `docs/submission.md:65` | 63 | not generated: no ledger entry |  | d to notice it. In the end it found all 63. Its first run had found 51 o |
| `docs/submission.md:65` | 51 | not generated: no ledger entry |  | t found all 63. Its first run had found 51 of 57; it then got a better s |
| `docs/submission.md:65` | 57 | not generated: no ledger entry |  | d all 63. Its first run had found 51 of 57; it then got a better start f |
| `docs/submission.md:67` | 5 | not generated: no ledger entry |  | ### 5. Delay lines give steps of ab |
| `docs/submission.md:71` | 6 | not generated: no ledger entry |  | ### 6. The layout passes the Tiny T |
| `docs/submission.md:73` | 10 | not generated: no ledger entry |  |  is entered: every job passed, precheck 10 of 10, gate-level test 19 of  |
| `docs/submission.md:73` | 10 | not generated: no ledger entry |  | tered: every job passed, precheck 10 of 10, gate-level test 19 of 19 ([r |
| `docs/submission.md:73` | 19 | not generated: no ledger entry |  | sed, precheck 10 of 10, gate-level test 19 of 19 ([runs] (../evidence/off |
| `docs/submission.md:73` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19 ([runs] (../evidence/official_ |
| `docs/submission.md:76` | 7 | not generated: no ledger entry |  | ### 7. The hardened netlist behaves |
| `docs/submission.md:79` | 15 | not generated: no ledger entry |  | - To test it, 15 errors were planted. The proo |
| `docs/submission.md:79` | 12 | not generated: no ledger entry |  | 15 errors were planted. The proof found 12 of 15 in its time limit, two  |
| `docs/submission.md:79` | 15 | not generated: no ledger entry |  | ors were planted. The proof found 12 of 15 in its time limit, two short  |
| `docs/submission.md:79` | 3 | not generated: no ledger entry |  | puts, added afterwards, shows the other 3 ([record] (../evidence/gl_equi |
| `docs/submission.md:81` | 8 | not generated: no ledger entry |  | ### 8. The design runs on an FPGA a |
| `docs/submission.md:81` | 50 | not generated: no ledger entry |  | ### 8. The design runs on an FPGA at 50 MHz - The inputs of 130 simu |
| `docs/submission.md:83` | 130 | not generated: no ledger entry |  | - The inputs of 130 simulated tests were played i |
| `docs/submission.md:83` | 94 | not generated: no ledger entry |  | ed tests were played into the FPGA. For 94 of them an outside decoder re |
| `docs/submission.md:83` | 36 | not generated: no ledger entry |  | ts what the test expects. For the other 36, no edge of the outputs was m |
| `docs/submission.md:84` | 50 | not generated: no ledger entry |  | - Of 50 more tests, 45 gave the simul |
| `docs/submission.md:84` | 45 | not generated: no ledger entry |  | - Of 50 more tests, 45 gave the simulated outputs in |
| `docs/submission.md:84` | 5 | not generated: no ledger entry |  | imulated outputs in two runs. The other 5 count as failed: there both s |
| `docs/submission.md:85` | 130 | not generated: no ledger entry |  | - Of the 130 tests of the 12 protocols tha |
| `docs/submission.md:85` | 12 | not generated: no ledger entry |  | - Of the 130 tests of the 12 protocols that did not exist, |
| `docs/submission.md:85` | 121 | ledger mention (derived) | `invented_board_same` | of the 12 protocols that did not exist, 121 gave the simulated outputs in |
| `docs/submission.md:85` | 9 | not generated: no ledger entry |  | imulated outputs in two runs. The other 9, of `inv_cb`, `inv_dp`, `inv_ |
| `docs/submission.md:86` | 46 | not generated: no ledger entry |  | - Of the 46 tests of the five faster ones |
| `docs/submission.md:86` | 39 | ledger mention (derived) | `invented_fast_board_same` | f the 46 tests of the five faster ones, 39 gave the simulated outputs in |
| `docs/submission.md:86` | 37 | not generated: no ledger entry |  | 20261227/README.md)). In an earlier run 37 of these 39 had, and two had  |
| `docs/submission.md:86` | 39 | not generated: no ledger entry |  | DME.md)). In an earlier run 37 of these 39 had, and two had failed by an |
| `docs/submission.md:87` | 55 | not generated: no ledger entry |  | acknowledge and edges by themselves. In 55 settings the units found no e |
| `docs/submission.md:87` | 22 | not generated: no ledger entry |  | 5 settings the units found no error. In 22 more runs something was wrong |
| `docs/submission.md:87` | 22 | not generated: no ledger entry |  | same, because our rule for one of these 22 was wrong ([why] (../evidence/ |
| `docs/submission.md:88` | 5,636,096 | not generated: no ledger entry |  | : a USB serial converter, through which 5,636,096 bytes went with none wrong, a |
| `docs/submission.md:89` | 8 | not generated: no ledger entry |  | - In an 8-hour run the FPGA passed 52 r |
| `docs/submission.md:89` | 52 | not generated: no ledger entry |  | - In an 8-hour run the FPGA passed 52 rounds of its board tests, wi |
| `docs/submission.md:90` | 8.3 | not generated: no ledger entry |  | list against the STM32G474 then ran for 8.3 hours: ten rounds with new da |
| `docs/submission.md:90` | 550 | not generated: no ledger entry |  | rs: ten rounds with new data each time, 550 rows. Five of them had errors |
| `docs/submission.md:91` | 14 | not generated: no ledger entry |  | nit sent I2S, and the chip received. In 14 settings nothing was wrong: a |
| `docs/submission.md:91` | 20,000 | not generated: no ledger entry |  | . In 14 settings nothing was wrong: all 20,000 SWO packets arrived right, an |
| `docs/submission.md:91` | 694,690 | not generated: no ledger entry |  |  packets arrived right, and none of the 694,690 I2S frames checked was wrong. |
| `docs/submission.md:91` | 7 | not generated: no ledger entry |  | 94,690 I2S frames checked was wrong. In 7 more runs something was wrong |
| `docs/submission.md:91` | 500 | not generated: no ledger entry |  | . Not tested: SWO in Manchester code at 500 kbit/s, SWO in NRZ at 1 Mbit/ |
| `docs/submission.md:91` | 1 | not generated: no ledger entry |  | ester code at 500 kbit/s, SWO in NRZ at 1 Mbit/s and the chip's own SWO |
| `docs/submission.md:93` | 9 | not generated: no ledger entry |  | ### 9. Each instruction does what t |
| `docs/submission.md:95` | 65,536 | not generated: no ledger entry |  | - Proved for each of the 65,536 instruction words, on both ha |
| `docs/submission.md:96` | 1 | not generated: no ledger entry |  | ese units then do is outside it; claims 1, 2, 3 and 8 test them. - To t |
| `docs/submission.md:96` | 2 | not generated: no ledger entry |  |  units then do is outside it; claims 1, 2, 3 and 8 test them. - To test |
| `docs/submission.md:96` | 3 | not generated: no ledger entry |  | its then do is outside it; claims 1, 2, 3 and 8 test them. - To test th |
| `docs/submission.md:97` | 195 | not generated: no ledger entry |  | - To test the proof, 195 circuits were changed, one ch |
| `docs/submission.md:97` | 190 | not generated: no ledger entry |  | one change at a time; the proof noticed 190; 5 change nothing that a prog |
| `docs/submission.md:97` | 5 | not generated: no ledger entry |  | hange at a time; the proof noticed 190; 5 change nothing that a program |
| `docs/submission.md:98` | 34 | not generated: no ledger entry |  | - The author had to choose in 34 places that the manual left o |
| `docs/submission.md:102` | 10,000 | not generated: no ledger entry |  |  and the first command below counts the 10,000 trials of claim 1 again. It o |
| `docs/submission.md:113` | 477 | marked | `sub_controls_caught` | he tests notice a mistake?** We planted 477 errors, one at a time, in cop |
| `docs/submission.md:113` | 477 | not generated: no ledger entry |  | he test that has to find it, and in all 477 cases it did ([evidence] (../e |
| `docs/submission.md:118` | 20 | not generated: no ledger entry |  | en-drain launch undoes the launch after 20 ns, a short pin conflict duri |
| `docs/submission.md:118` | 40 | not generated: no ledger entry |  | , and after a select pulse of less than 40 ns the Protocol Block as a de |
| `docs/submission.md:119` | 1 | not generated: no ledger entry |  | ent only clock and data there, at up to 1 MHz. The three pins of our FP |
| `docs/submission.md:119` | 1.4 | not generated: no ledger entry |  |  that we measured raise a line to about 1.4 V only, and only two lines ha |
| `docs/submission.md:121` | 20 | not generated: no ledger entry |  | e of the two USB pins of the FPGA rises 20 to 40 ns late, where a bit la |
| `docs/submission.md:121` | 40 | not generated: no ledger entry |  | he two USB pins of the FPGA rises 20 to 40 ns late, where a bit lasts 83 |
| `docs/submission.md:121` | 83 | not generated: no ledger entry |  | ses 20 to 40 ns late, where a bit lasts 83 ns. - Our FPGA was damaged  |
| `docs/submission.md:122` | 1.4 | not generated: no ledger entry |  | , measured since, raise a line to about 1.4 V only; a pull-up resistor ha |
| `docs/submission.md:123` | 3 | not generated: no ledger entry |  | fore the damage, the same wiring passed 3 of 3 ([record] (../evidence/bo |
| `docs/submission.md:123` | 3 | not generated: no ledger entry |  | the damage, the same wiring passed 3 of 3 ([record] (../evidence/board_u |
| `docs/submission.md:124` | 8 | not generated: no ledger entry |  | - **Three 8-hour board runs failed.** The |
| `docs/submission.md:124` | 31 | marked | `sub_soak_fail_min` | istered run of the v1 RTL stopped after 31 minutes on one SWD read; the  |
| `docs/submission.md:124` | 8 | not generated: no ledger entry |  | e SWD read; the cause is not known. The 8-hour self test of the bit of  |
| `docs/submission.md:124` | 10,240 | not generated: no ledger entry |  | e bit of `333edc3a` failed one round of 10,240 and was not repeated ([both] ( |
| `docs/submission.md:124` | 550 | not generated: no ledger entry |  | submitted RTL and an STM32G474, five of 550 rows had errors; the likely c |
| `docs/submission.md:124` | 550 | not generated: no ledger entry |  | ely causes removed, passed with none of 550 rows wrong ([record] (../evide |
| `docs/submission.md:124` | 8 | not generated: no ledger entry |  | ove the cause. The submitted RTL passed 8 hours with no outside device  |
| `docs/submission.md:124` | 8 | not generated: no ledger entry |  | s with no outside device connected, and 8 hours of repeated searches ag |
| `docs/submission.md:125` | 24 | not generated: no ledger entry |  | - **A 24-hour SPI run of an earlier ve |
| `docs/submission.md:125` | 12 | not generated: no ledger entry |  | -hour SPI run of an earlier version had 12 wrong transfers.** The shift  |
| `docs/submission.md:125` | 1,589,690 | not generated: no ledger entry |  |  first form of the Protocol Block, read 1,589,690 of 1,589,702 transfers from a |
| `docs/submission.md:125` | 1,589,702 | not generated: no ledger entry |  | f the Protocol Block, read 1,589,690 of 1,589,702 transfers from an STM32G474 r |
| `docs/submission.md:125` | 12.5 | not generated: no ledger entry |  | 02 transfers from an STM32G474 right at 12.5 MHz. The 12 wrong ones all fa |
| `docs/submission.md:125` | 12 | not generated: no ledger entry |  | rom an STM32G474 right at 12.5 MHz. The 12 wrong ones all fall within 19 |
| `docs/submission.md:125` | 190 | not generated: no ledger entry |  |  MHz. The 12 wrong ones all fall within 190 s, and the cause is not found |
| `docs/submission.md:126` | 28 | not generated: no ledger entry |  | with each bit of the host's clock up to 28 ns longer or shorter, the pro |
| `docs/submission.md:126` | 6 | not generated: no ledger entry |  |  had both ends within two steps in only 6 of 12 searches; the program w |
| `docs/submission.md:126` | 12 | not generated: no ledger entry |  | both ends within two steps in only 6 of 12 searches; the program without |
| `docs/submission.md:126` | 12 | not generated: no ledger entry |  | s; the program without the launcher had 12 of 12. A clock that stops for |
| `docs/submission.md:126` | 12 | not generated: no ledger entry |  |  program without the launcher had 12 of 12. A clock that stops for long  |
| `docs/submission.md:129` | 90.5 | marked | `cov_line_pct` |  run of its own**, with Verilator: line 90.5 %, toggle 78.8 % of the RTL i |
| `docs/submission.md:129` | 78.8 | marked | `cov_toggle_pct` | **, with Verilator: line 90.5 %, toggle 78.8 % of the RTL in `src/`. FSM c |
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
| `docs/submission_details.md:63` | 6 | not generated: no ledger entry |  | e project's own `tools/hard_gate.py`** (6 of 9) while it passes the off |
| `docs/submission_details.md:63` | 9 | not generated: no ledger entry |  | ject's own `tools/hard_gate.py`** (6 of 9) while it passes the official |
| `docs/submission_details.md:63` | 44564070634 | not generated: no ledger entry |  |  while it passes the official flow (run 44564070634: GDS, precheck 10 of 10, gate |
| `docs/submission_details.md:63` | 10 | not generated: no ledger entry |  | al flow (run 44564070634: GDS, precheck 10 of 10, gate-level test 19 of  |
| `docs/submission_details.md:63` | 10 | not generated: no ledger entry |  | w (run 44564070634: GDS, precheck 10 of 10, gate-level test 19 of 19): t |
| `docs/submission_details.md:63` | 19 | not generated: no ledger entry |  | GDS, precheck 10 of 10, gate-level test 19 of 19): the slow corner's max |
| `docs/submission_details.md:63` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19): the slow corner's max slew  |
| `docs/submission_details.md:63` | 0.716 | not generated: no ledger entry |  | ST_DIN[7]` of `u_capmem` and `u_prog1`, 0.716 and 0.597 ns against 0.595 ns |
| `docs/submission_details.md:63` | 0.597 | not generated: no ledger entry |  |  of `u_capmem` and `u_prog1`, 0.716 and 0.597 ns against 0.595 ns), and one |
| `docs/submission_details.md:63` | 0.595 | not generated: no ledger entry |  | d `u_prog1`, 0.716 and 0.597 ns against 0.595 ns), and one overflow in the  |
| `docs/submission_details.md:63` | 41 | not generated: no ledger entry |  | eps (item 6 fails on any overflow; step 41, Metal3 61.16 %; after the se |
| `docs/submission_details.md:63` | 61.16 | not generated: no ledger entry |  |  fails on any overflow; step 41, Metal3 61.16 %; after the second step the  |
| `docs/submission_details.md:63` | 0 | not generated: no ledger entry |  | ; after the second step the overflow is 0 and Metal3 60.13 %). Metal3 a |
| `docs/submission_details.md:63` | 60.13 | not generated: no ledger entry |  | econd step the overflow is 0 and Metal3 60.13 %). Metal3 above the project' |
| `docs/submission_details.md:63` | 60 | not generated: no ledger entry |  | 0.13 %). Metal3 above the project's own 60 % is, since 2026-11-25, a war |
| `docs/submission_details.md:63` | 62.56 | not generated: no ledger entry |  | age and overflow did not move together (62.56 % with overflow 0 in a probe  |
| `docs/submission_details.md:63` | 0 | not generated: no ledger entry |  | ot move together (62.56 % with overflow 0 in a probe run, 66.34 % with  |
| `docs/submission_details.md:63` | 66.34 | not generated: no ledger entry |  | 62.56 % with overflow 0 in a probe run, 66.34 % with 315 on `e675104c`); se |
| `docs/submission_details.md:63` | 315 | not generated: no ledger entry |  | overflow 0 in a probe run, 66.34 % with 315 on `e675104c`); setup and hol |
| `docs/submission_details.md:63` | 1 | not generated: no ledger entry |  | s `A_BIST_DIN` only when `A_BIST_EN` is 1 (`DIN_MUX = (A_BIST_EN==1'b1) |
| `docs/submission_details.md:63` | 79 | not generated: no ledger entry |  | T_EN==1'b1) ? A_BIST_DIN : A_DIN`, line 79 of `macro/RM_IHPSG13_1P_1024x |
| `docs/submission_details.md:63` | 0 | not generated: no ledger entry |  | avioral_bm_bist.v`), and `A_BIST_EN` is 0 from reset (`src/pe_mbist.v`) |
| `docs/submission_details.md:63` | 1 | not generated: no ledger entry |  |  is 0 from reset (`src/pe_mbist.v`) and 1 only during a self test the h |
| `docs/submission_details.md:63` | 7.3 | ledger mention (derived) | `hg_bist_din7_setup_prog1_ns` | write through them has a setup slack of 7.3 and 7.5 ns in the slow corner |
| `docs/submission_details.md:63` | 7.5 | ledger mention (derived) | `hg_bist_din7_setup_capmem_ns` | rough them has a setup slack of 7.3 and 7.5 ns in the slow corner (`u_pro |
| `docs/submission_details.md:63` | 0.716 | not generated: no ledger entry |  | t)), far more than the extra delay of a 0.716 ns slew. The slew is outside  |
| `docs/submission_details.md:63` | 0.595 | not generated: no ledger entry |  | e range the macro is characterized for (0.595 ns), so its delay there is ex |
| `docs/submission_details.md:63` | 7 | not generated: no ledger entry |  | e remaining risk is a wrong FAIL of bit 7 in a self test of `u_capmem`  |
| `docs/submission_details.md:63` | 0 | ledger mention (derived) | `hg_tdr_route_drc_errors` | bal routing: detailed routing ends with 0 DRC errors and LVS with 0 err |
| `docs/submission_details.md:63` | 0 | ledger mention (derived) | `hg_tdr_lvs_errors` | ing ends with 0 DRC errors and LVS with 0 errors ([final metrics] (../ev |
| `docs/submission_details.md:63` | 10 | not generated: no ledger entry |  | txt)), and the official precheck passes 10 of 10 (the KLayout DRC among  |
| `docs/submission_details.md:63` | 10 | not generated: no ledger entry |  |  and the official precheck passes 10 of 10 (the KLayout DRC among them); |
| `docs/submission_details.md:63` | 10 | ledger mention (derived) | `hg_kr0_route_drc_errors` | e slew and failed detailed routing with 10 DRC errors ([metrics] (../evid |
| `docs/submission_details.md:64` | 44417614871 | not generated: no ledger entry |  |  shift unit (branch `ci/area-decl`, run 44417614871): GDS built, precheck 10 of 1 |
| `docs/submission_details.md:64` | 10 | not generated: no ledger entry |  | , run 44417614871): GDS built, precheck 10 of 10, gate-level test 19 of  |
| `docs/submission_details.md:64` | 10 | not generated: no ledger entry |  | 44417614871): GDS built, precheck 10 of 10, gate-level test 19 of 19; th |
| `docs/submission_details.md:64` | 19 | not generated: no ledger entry |  | ilt, precheck 10 of 10, gate-level test 19 of 19; the viewer job failed  |
| `docs/submission_details.md:64` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19; the viewer job failed on the |
| `docs/submission_details.md:64` | 9 | not generated: no ledger entry |  | n local run passes `tools/hard_gate.py` 9 of 9, the gate-level test 19  |
| `docs/submission_details.md:64` | 9 | not generated: no ledger entry |  | al run passes `tools/hard_gate.py` 9 of 9, the gate-level test 19 of 19 |
| `docs/submission_details.md:64` | 19 | not generated: no ledger entry |  | rd_gate.py` 9 of 9, the gate-level test 19 of 19 and the local precheck  |
| `docs/submission_details.md:64` | 19 | not generated: no ledger entry |  | e.py` 9 of 9, the gate-level test 19 of 19 and the local precheck 10 of  |
| `docs/submission_details.md:64` | 10 | not generated: no ledger entry |  | el test 19 of 19 and the local precheck 10 of 10 ([evidence] (../evidence |
| `docs/submission_details.md:64` | 10 | not generated: no ledger entry |  | t 19 of 19 and the local precheck 10 of 10 ([evidence] (../evidence/physi |
| `docs/submission_details.md:64` | 44310801964 | not generated: no ledger entry |  | `2ad37f2` passed the official flow (run 44310801964: GDS, precheck 10 of 10, gate |
| `docs/submission_details.md:64` | 10 | not generated: no ledger entry |  | al flow (run 44310801964: GDS, precheck 10 of 10, gate-level test 19 of  |
| `docs/submission_details.md:64` | 10 | not generated: no ledger entry |  | w (run 44310801964: GDS, precheck 10 of 10, gate-level test 19 of 19; on |
| `docs/submission_details.md:64` | 19 | not generated: no ledger entry |  | GDS, precheck 10 of 10, gate-level test 19 of 19; only the viewer job fa |
| `docs/submission_details.md:64` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19; only the viewer job failed,  |
| `docs/submission_details.md:65` | 8 | not generated: no ledger entry |  | - **The registered 8-hour soak of the v1 RTL's FPG |
| `docs/submission_details.md:65` | 31 | marked | `sub_soak_fail_min` | he v1 RTL's FPGA emulation failed after 31 minutes.** Bit `45bdd3f5` pas |
| `docs/submission_details.md:65` | 12 | not generated: no ledger entry |  | utes.** Bit `45bdd3f5` passed its first 12-minute cycle; in the second,  |
| `docs/submission_details.md:65` | 60 | marked | `sub_rep_diff_pct` | n the same bench, those reads differ in 60 % of runs with this bit and w |
| `docs/submission_details.md:65` | 8 | not generated: no ledger entry |  | ench cause is not found, and no passing 8-hour run with these peers exi |
| `docs/submission_details.md:65` | 55 | not generated: no ledger entry |  | d3f5_20261208)). The v2 eight-hour run (55 cycles, all PASS) has no SWD, |
| `docs/submission_details.md:65` | 8 | not generated: no ledger entry |  | Ethernet peer and does not replace it ([8 hours v2] (../evidence/board_s |
| `docs/submission_details.md:66` | 8 | not generated: no ledger entry |  | - **The 8-hour board self test of the b |
| `docs/submission_details.md:66` | 8 | not generated: no ledger entry |  | he SRAM self test once; run in turn for 8 hours it passed 10,239 of 10, |
| `docs/submission_details.md:66` | 10,239 | not generated: no ledger entry |  | once; run in turn for 8 hours it passed 10,239 of 10,240 rounds; the failed  |
| `docs/submission_details.md:66` | 10,240 | not generated: no ledger entry |  | in turn for 8 hours it passed 10,239 of 10,240 rounds; the failed round was  |
| `docs/submission_details.md:66` | 32 | not generated: no ledger entry |  | ose spi check missed the CS rise in its 32-entry capture while the host  |
| `docs/submission_details.md:66` | 50,000 | not generated: no ledger entry |  | the host was late. The check, run alone 50,000 times on the board, failed 4  |
| `docs/submission_details.md:66` | 4 | not generated: no ledger entry |  | alone 50,000 times on the board, failed 4 times with that capture and 0 |
| `docs/submission_details.md:66` | 0 | not generated: no ledger entry |  | d, failed 4 times with that capture and 0 times with the 512-entry deep |
| `docs/submission_details.md:66` | 512 | not generated: no ledger entry |  |  with that capture and 0 times with the 512-entry deep capture (`cd0aef6` |
| `docs/submission_details.md:66` | 8 | not generated: no ledger entry |  |  not shown to be the chip's; no passing 8-hour run exists for this RTL. |
| `docs/submission_details.md:67` | 8 | not generated: no ledger entry |  | - **The 8-hour run against an STM32G474 |
| `docs/submission_details.md:67` | 55 | not generated: no ledger entry |  | e rows.** Bit `c16c4d8b`, ten rounds of 55 rows and 22 controls in 8.3 h |
| `docs/submission_details.md:67` | 22 | not generated: no ledger entry |  | t `c16c4d8b`, ten rounds of 55 rows and 22 controls in 8.3 hours. In `sp |
| `docs/submission_details.md:67` | 8.3 | not generated: no ledger entry |  | en rounds of 55 rows and 22 controls in 8.3 hours. In `spic_m0_1042`, `sp |
| `docs/submission_details.md:68` | 26 | not generated: no ledger entry |  | the target sends was not seen in any of 26 and 26 cases: on the next add |
| `docs/submission_details.md:68` | 26 | not generated: no ledger entry |  | get sends was not seen in any of 26 and 26 cases: on the next address th |
| `docs/submission_details.md:68` | 1 | not generated: no ledger entry |  | led SDA low while the controller sent a 1, and for an address that is n |
| `docs/submission_details.md:69` | 20 | not generated: no ledger entry |  |  but the D- pin of this FPGA board rose 20 to 40 ns late; the settings o |
| `docs/submission_details.md:69` | 40 | not generated: no ledger entry |  | he D- pin of this FPGA board rose 20 to 40 ns late; the settings of that |
| `docs/submission_details.md:69` | 1.4 | not generated: no ledger entry |  |  and a third pin, raise a line to about 1.4 V only and need a pull-up res |
| `docs/submission_details.md:69` | 9 | not generated: no ledger entry |  | aster (bit `f6e7c3de`) and as device at 9 MHz (bit `0eeefc8d`; 18 MHz d |
| `docs/submission_details.md:69` | 18 | not generated: no ledger entry |  | and as device at 9 MHz (bit `0eeefc8d`; 18 MHz does not work), and with  |
| `docs/submission_details.md:69` | 250 | not generated: no ledger entry |  | USB host, the KD240's CAN controller at 250 and 500 kbit/s, an STM32G474  |
| `docs/submission_details.md:69` | 500 | not generated: no ledger entry |  | , the KD240's CAN controller at 250 and 500 kbit/s, an STM32G474 over SWD |
| `docs/submission_details.md:69` | 0 | not generated: no ledger entry |  |  reading the chip's SPI master in modes 0 to 3 and LSB first ([evidence |
| `docs/submission_details.md:69` | 3 | not generated: no ledger entry |  | ing the chip's SPI master in modes 0 to 3 and LSB first ([evidence] (../ |
| `docs/submission_details.md:70` | 8 | not generated: no ledger entry |  | md#first-draw-round-3-in-the-records)): 8 picks on the v1 RTL, all writ |
| `docs/submission_details.md:70` | 3 | not generated: no ledger entry |  | l written in firmware only and passing, 3 of them only after test model |
| `docs/submission_details.md:70` | 6 | not generated: no ledger entry |  | nd draw, the fourth blind round, picked 6 protocols, and all 6 pass by  |
| `docs/submission_details.md:70` | 6 | not generated: no ledger entry |  | lind round, picked 6 protocols, and all 6 pass by their final runs (73  |
| `docs/submission_details.md:70` | 73 | not generated: no ledger entry |  | ls, and all 6 pass by their final runs (73 of 73 frozen tests, on the v2 |
| `docs/submission_details.md:70` | 73 | not generated: no ledger entry |  | d all 6 pass by their final runs (73 of 73 frozen tests, on the v2 RTL); |
| `docs/submission_details.md:70` | 16 | not generated: no ledger entry |  | (73 of 73 frozen tests, on the v2 RTL); 16 of its 46 planted-bug copies  |
| `docs/submission_details.md:70` | 46 | not generated: no ledger entry |  | frozen tests, on the v2 RTL); 16 of its 46 planted-bug copies were caugh |
| `docs/submission_details.md:70` | 14 | not generated: no ledger entry |  |  of an independent decoder. Five of the 14 (SeaTalk 1, the PlayStation p |
| `docs/submission_details.md:70` | 1 | not generated: no ledger entry |  | endent decoder. Five of the 14 (SeaTalk 1, the PlayStation pad, M-Bus,  |
| `docs/submission_details.md:70` | 60 | not generated: no ledger entry |  | he list of both draws is ours. sigrok's 60 wire-level decoders are not:  |
| `docs/submission_details.md:70` | 48 | not generated: no ledger entry |  | igrok's 60 wire-level decoders are not: 48 of them read what the chip se |
| `docs/submission_details.md:70` | 60 | not generated: no ledger entry |  | n and one with its time shortened ([all 60] (../heldout/sigrok_list/READM |
| `docs/submission_details.md:70` | 12 | not generated: no ledger entry |  | ote them down: with firmware alone, all 12 pass all their tests ([all tw |
| `docs/submission_details.md:70` | 121 | not generated: no ledger entry |  | y of the circuit, with recorded inputs, 121 of the 130 tests gave the out |
| `docs/submission_details.md:70` | 130 | not generated: no ledger entry |  | rcuit, with recorded inputs, 121 of the 130 tests gave the outputs of the |
| `docs/submission_details.md:70` | 9 | not generated: no ledger entry |  | s gave the outputs of their simulation (9 tests of `inv_cb`, `inv_dp`,  |
| `docs/submission_details.md:71` | 44219377734 | not generated: no ledger entry |  | w ran on the two-core RTL: F5t-d66 (run 44219377734), `2ad37f2` (run 44310801964) |
| `docs/submission_details.md:71` | 44310801964 | not generated: no ledger entry |  | t-d66 (run 44219377734), `2ad37f2` (run 44310801964), `c74b3267` (run 44417614871 |
| `docs/submission_details.md:71` | 44417614871 | not generated: no ledger entry |  | 7f2` (run 44310801964), `c74b3267` (run 44417614871) and `333edc3a` (run 44564070 |
| `docs/submission_details.md:71` | 44564070634 | not generated: no ledger entry |  | ` (run 44417614871) and `333edc3a` (run 44564070634), each with the `gds`, `prech |
| `docs/submission_details.md:72` | 90.5 | marked | `cov_line_pct` | n the Icarus regression of record: line 90.5 %, toggle 78.8 % of the RTL i |
| `docs/submission_details.md:72` | 78.8 | marked | `cov_toggle_pct` | gression of record: line 90.5 %, toggle 78.8 % of the RTL in `src/` (`8c31 |
| `docs/submission_details.md:72` | 213 | marked | `cov_runs` |  of the RTL in `src/` (`8c316b21`) over 213 runs ([verification.md] (verif |
| `docs/submission_details.md:72` | 1,652 | ledger mention (derived) | `mut5v4_scored` | `, measured on `042dc351`), a sample of 1,652 mutants, gives adjusted 83.4  |
| `docs/submission_details.md:72` | 83.4 | marked | `mut5v4_adjusted_now_pct` | sample of 1,652 mutants, gives adjusted 83.4 %, raw 82.6 %, lower bounds,  |
| `docs/submission_details.md:72` | 82.6 | marked | `mut5v4_raw_pct` | 652 mutants, gives adjusted 83.4 %, raw 82.6 %, lower bounds, 252 survivor |
| `docs/submission_details.md:72` | 252 | marked | `mut5v4_undecided` | usted 83.4 %, raw 82.6 %, lower bounds, 252 survivors undecided ([mutatio |
| `docs/submission_details.md:72` | 200 | not generated: no ledger entry |  | )); after that run further tests caught 200 of the 287 that it did not ca |
| `docs/submission_details.md:72` | 287 | not generated: no ledger entry |  | hat run further tests caught 200 of the 287 that it did not catch, 75 are |
| `docs/submission_details.md:72` | 75 | not generated: no ledger entry |  | t 200 of the 287 that it did not catch, 75 are proven equivalent and 4 a |
| `docs/submission_details.md:72` | 4 | not generated: no ledger entry |  | not catch, 75 are proven equivalent and 4 are in a module that the chip |
| `docs/submission_details.md:72` | 8 | not generated: no ledger entry |  | in a module that the chip does not use; 8 are open, because no document |
| `docs/submission_details.md:72` | 78.8 | marked | `mut6_adjusted_pct` |  (before the shift unit) gives adjusted 78.8 % and raw 78.0 %, lower bound |
| `docs/submission_details.md:72` | 78.0 | marked | `mut6_raw_pct` | ift unit) gives adjusted 78.8 % and raw 78.0 %, lower bounds with 150 surv |
| `docs/submission_details.md:72` | 150 | ledger mention (derived) | `mut6_undecided` | 8.8 % and raw 78.0 %, lower bounds with 150 survivors undecided and 41 pa |
| `docs/submission_details.md:72` | 41 | ledger mention (derived) | `mut6_missed_cases` | bounds with 150 survivors undecided and 41 passing cases missing from th |
| `docs/submission_details.md:72` | 39.9 | ledger mention (derived) | `mut6_shm_adjusted_pct` | issing from the case list, and `pe_shm` 39.9 % as first counted ([mutation |
| `docs/submission_details.md:72` | 88.9 | marked | `mut6r_adjusted_pct` | ea-reduced-rtl-c74b3267)), and adjusted 88.9 %, raw 88.0 %, 97 undecided c |
| `docs/submission_details.md:72` | 88.0 | marked | `mut6r_raw_pct` | tl-c74b3267)), and adjusted 88.9 %, raw 88.0 %, 97 undecided counted again |
| `docs/submission_details.md:72` | 97 | ledger mention (derived) | `mut6r_undecided` | 267)), and adjusted 88.9 %, raw 88.0 %, 97 undecided counted again with  |
| `docs/submission_details.md:72` | 41 | not generated: no ledger entry |  | ounted again with the gap tests and the 41 cases ([recount] (mutation.md# |
| `docs/submission_details.md:72` | 93.9 | marked | `mut6su_adjusted_pct` | shift unit on `333edc3a` gives adjusted 93.9 %, raw 91.2 %, lower bounds,  |
| `docs/submission_details.md:72` | 91.2 | marked | `mut6su_raw_pct` | n `333edc3a` gives adjusted 93.9 %, raw 91.2 %, lower bounds, 88 survivors |
| `docs/submission_details.md:72` | 88 | marked | `mut6su_undecided` | usted 93.9 %, raw 91.2 %, lower bounds, 88 survivors undecided ([mutatio |
| `docs/submission_details.md:72` | 100 | marked | `k2v2_reps_equal` | time-stamped prediction to the clock in 100 of 100 repetitions after the  |
| `docs/submission_details.md:72` | 100 | not generated: no ledger entry |  | amped prediction to the clock in 100 of 100 repetitions after the start p |
| `docs/submission_details.md:73` | 60 | not generated: no ledger entry |  | sers (Jane Street) had the demo board's 60 MHz clock measured (50 % duty |
| `docs/submission_details.md:73` | 50 | not generated: no ledger entry |  | the demo board's 60 MHz clock measured (50 % duty, jitter below what cou |
| `docs/submission_details.md:73` | 20 | not generated: no ledger entry |  |  `333edc3a` since 2026-11-23, its first 20 words; [evidence/usb_fw_fine_ |
| `docs/submission_details.md:73` | 0.354 | not generated: no ledger entry |  | evidence/usb_fw_fine_20261123) measures 0.354 to 0.439 ns paired with that  |
| `docs/submission_details.md:73` | 0.439 | not generated: no ledger entry |  | usb_fw_fine_20261123) measures 0.354 to 0.439 ns paired with that firmware  |
| `docs/submission_details.md:73` | 1.13 | not generated: no ledger entry |  | ee corners) the clock grid adds at most 1.13 ns (SDF, slow corner, [usb_fs |
| `docs/submission_details.md:73` | 9 | not generated: no ledger entry |  | ver's paired-transition tolerance TJR2 (9 ns) holds up to about 3.9 ns  |
| `docs/submission_details.md:73` | 3.9 | not generated: no ledger entry |  | tolerance TJR2 (9 ns) holds up to about 3.9 ns of multiplexer and pad jit |
| `docs/submission_details.md:73` | 50 | not generated: no ledger entry |  |  multiplexer and pad jitter per edge at 50 % duty, and the source limit  |
| `docs/submission_details.md:73` | 4 | not generated: no ledger entry |  | t 50 % duty, and the source limit TDJ2 (4 ns) up to about 1.4 ns; with  |
| `docs/submission_details.md:73` | 1.4 | not generated: no ledger entry |  | he source limit TDJ2 (4 ns) up to about 1.4 ns; with them off the grid ad |
| `docs/submission_details.md:73` | 6.67 | not generated: no ledger entry |  | out 1.4 ns; with them off the grid adds 6.67 ns and TJR2 holds only up to  |
| `docs/submission_details.md:73` | 1.2 | not generated: no ledger entry |  | 6.67 ns and TJR2 holds only up to about 1.2 ns; the USB runs on the FPGA  |
| `docs/submission_details.md:73` | 92 | not generated: no ledger entry |  | the board crystal, measured by them at +92 ppm on one board against the  |
| `docs/submission_details.md:73` | 100 | not generated: no ledger entry |  | em at +92 ppm on one board against the ±100 ppm limit; a claim of conform |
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
