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
| ledger mention (derived) | 66 |
| marked | 62 |
| not generated: ledger `in_repo` | 2 |
| not generated: no ledger entry | 862 |

| Where | Number | State | Ledger entry | Context |
|---|---|---|---|---|
| `README.md:8` | 50 | not generated: no ledger entry |  | The circuit runs in an FPGA at 50 MHz. **[The whole story in t |
| `README.md:14` | 31 | not generated: no ledger entry |  | at the competition names, the chip runs 31 others. \ Each time the circu |
| `README.md:16` | 14 | not generated: no ledger entry |  | Then a public random number picked 14 protocols from our list. \ It |
| `README.md:17` | 17 | not generated: no ledger entry |  | It also picked the features of 17 new ones that did not exist b |
| `README.md:18` | 31 | not generated: no ledger entry |  | All 31 pass their tests in simulatio |
| `README.md:22` | 9 | not generated: no ledger entry |  | / **The 9 that the competition names**  |
| `README.md:22` | 9 | not generated: no ledger entry |  | he 9 that the competition names** / all 9 / [all 9] (#the-nine-protocols |
| `README.md:22` | 9 | not generated: no ledger entry |  |  the competition names** / all 9 / [all 9] (#the-nine-protocols-that-the |
| `README.md:23` | 14 | ledger mention (derived) | `heldout_drawn_r3_r4` | / **14 from our list of 28,** such a |
| `README.md:23` | 28 | marked | `heldout_candidates` | / **14 from our list of 28,** such as the PlayStation co |
| `README.md:23` | 14 | not generated: no ledger entry |  | ller ([all] (docs/flexibility.md)) / all 14 / [5] (evidence/board_g474_lot |
| `README.md:23` | 5 | not generated: no ledger entry |  | [all] (docs/flexibility.md)) / all 14 / [5] (evidence/board_g474_lottery_ |
| `README.md:24` | 12 | not generated: no ledger entry |  | / **12 that did not exist,** each ma |
| `README.md:24` | 12 | not generated: no ledger entry |  | lve] (heldout/invented/README.md)) / all 12 / [8] (docs/board/README.md#pr |
| `README.md:24` | 8 | not generated: no ledger entry |  | eldout/invented/README.md)) / all 12 / [8] (docs/board/README.md#protoco |
| `README.md:25` | 5 | not generated: no ledger entry |  | / **5 that did not exist and are fa |
| `README.md:25` | 120 | not generated: no ledger entry |  | nd are faster,** with bits or clocks of 120 to 340 ns ([all five] (heldout |
| `README.md:25` | 340 | not generated: no ledger entry |  | faster,** with bits or clocks of 120 to 340 ns ([all five] (heldout/invent |
| `README.md:25` | 5 | not generated: no ledger entry |  | heldout/invented_fast/README.md)) / all 5 / no; [the inputs of their te |
| `README.md:27` | 23 | not generated: no ledger entry |  | The submitted circuit was fixed before 23 of the 31 were drawn. \ The f |
| `README.md:27` | 31 | not generated: no ledger entry |  | tted circuit was fixed before 23 of the 31 were drawn. \ The first eight |
| `README.md:39` | 1 | not generated: no ledger entry |  | ![Four steps. 1, listen: the device sends eig |
| `README.md:39` | 2 | not generated: no ledger entry |  | essages, and the chip records the wire. 2, learn: a program finds the r |
| `README.md:39` | 3 | not generated: no ledger entry |  | me of one bit and the check at the end. 3, speak: the chip sends eight  |
| `README.md:39` | 4 | not generated: no ledger entry |  | essages, and the device reads them all. 4, understand: the chip reads a |
| `README.md:42` | 1,000 | not generated: no ledger entry |  | A public random number drew 1,000 protocols from that list afte |
| `README.md:43` | 997 | not generated: no ledger entry |  | This worked for **997 of 1,000** in simulation, and |
| `README.md:43` | 1,000 | not generated: no ledger entry |  | This worked for **997 of 1,000** in simulation, and for **99 |
| `README.md:43` | 997 | not generated: no ledger entry |  | 997 of 1,000** in simulation, and for **997 of 1,000** on real wires, aga |
| `README.md:43` | 1,000 | not generated: no ledger entry |  | 1,000** in simulation, and for **997 of 1,000** on real wires, against a mi |
| `README.md:43` | 119 | not generated: no ledger entry |  | real wires, against a microcontroller ([119 of them only to understand] (e |
| `README.md:44` | 3 | not generated: no ledger entry |  | For the others it answered "not sure" (3 in simulation and 3 on the wi |
| `README.md:44` | 3 | not generated: no ledger entry |  | nswered "not sure" (3 in simulation and 3 on the wires); it was never w |
| `README.md:57` | 9,388 | not generated: no ledger entry |  | **In 9,388 trials with a host that kept  |
| `README.md:57` | 6 | ledger mention (derived) | `ka_read_mean_ns` | ept its moment secret, the answers were 6 ns off on average;** when the |
| `README.md:57` | 26 | not generated: no ledger entry |  | ise of the clock, as most SPI hosts do, 26 ns. \ Two fixed delays, measu |
| `README.md:63` | 1 | not generated: no ledger entry |  | d two harts. Four helpers have numbers. 1: a Protocol Block in each cor |
| `README.md:63` | 1 | not generated: no ledger entry |  | col Block in each core, the one in core 1 a smaller copy. 2: the edge l |
| `README.md:63` | 2 | not generated: no ledger entry |  | core, the one in core 1 a smaller copy. 2: the edge launcher and 4: the |
| `README.md:63` | 4 | not generated: no ledger entry |  |  smaller copy. 2: the edge launcher and 4: the capture memory, both at  |
| `README.md:63` | 3 | not generated: no ledger entry |  |  capture memory, both at the pin logic. 3: the delay lines between the  |
| `README.md:63` | 1 | not generated: no ledger entry |  | y lines shift an edge in steps of about 1 ns, and the capture memory wr |
| `README.md:65` | 50 | ledger mention (derived) | `clock_mhz` | IHP sg13cmos5l, 8x4 tiles, 50 MHz; 1.72 mm by 0.71 mm, 81 % |
| `README.md:65` | 1.72 | not generated: no ledger entry |  | IHP sg13cmos5l, 8x4 tiles, 50 MHz; 1.72 mm by 0.71 mm, 81 % filled; e |
| `README.md:65` | 0.71 | not generated: no ledger entry |  | 13cmos5l, 8x4 tiles, 50 MHz; 1.72 mm by 0.71 mm, 81 % filled; each core ha |
| `README.md:65` | 81 | not generated: no ledger entry |  |  8x4 tiles, 50 MHz; 1.72 mm by 0.71 mm, 81 % filled; each core has room  |
| `README.md:65` | 1,024 | not generated: no ledger entry |  | mm, 81 % filled; each core has room for 1,024 instructions and 1 KB of data |
| `README.md:65` | 1 | not generated: no ledger entry |  | ore has room for 1,024 instructions and 1 KB of data ([full description |
| `README.md:67` | 40 | not generated: no ledger entry |  | Each hart runs one instruction every 40 ns, whatever the others do. \ |
| `README.md:70` | 1 | not generated: no ledger entry |  | 1. The **Protocol Blocks** move |
| `README.md:71` | 2 | not generated: no ledger entry |  | 2. The **edge launcher** change |
| `README.md:72` | 3 | not generated: no ledger entry |  | 3. The **delay lines** move a c |
| `README.md:72` | 1 | not generated: no ledger entry |  | lines** move a change in steps of about 1 ns (in simulation). 4. The ** |
| `README.md:73` | 4 | not generated: no ledger entry |  | 4. The **capture memory** recor |
| `README.md:73` | 512 | not generated: no ledger entry |  | 4. The **capture memory** records 512 pin changes with their times. |
| `README.md:75` | 32 | not generated: no ledger entry |  |  add, and its four state machines share 32 instructions. ## What the se |
| `README.md:92` | 1.70 | not generated: no ledger entry |  | pjfind_c16c4d8b_20261227/summary.md) at 1.70 MHz, starts / 0 of 100 right  |
| `README.md:92` | 0 | ledger mention (derived) | `dap_jfind_before` | 61227/summary.md) at 1.70 MHz, starts / 0 of 100 right / 50 of 50 right |
| `README.md:92` | 100 | not generated: no ledger entry |  | /summary.md) at 1.70 MHz, starts / 0 of 100 right / 50 of 50 right / 100  |
| `README.md:92` | 50 | not generated: no ledger entry |  |  at 1.70 MHz, starts / 0 of 100 right / 50 of 50 right / 100 of 100 righ |
| `README.md:92` | 50 | not generated: no ledger entry |  | 70 MHz, starts / 0 of 100 right / 50 of 50 right / 100 of 100 right / /  |
| `README.md:92` | 100 | ledger mention (derived) | `dap_jfind_after` | rts / 0 of 100 right / 50 of 50 right / 100 of 100 right / / SPI host tha |
| `README.md:92` | 100 | not generated: no ledger entry |  |  of 100 right / 50 of 50 right / 100 of 100 right / / SPI host that reads |
| `README.md:93` | 1.125 | not generated: no ledger entry |  | I host that reads when the clock rises, 1.125 to 5.5 MHz / [at 3.0 and 4.5  |
| `README.md:93` | 5.5 | not generated: no ledger entry |  | at reads when the clock rises, 1.125 to 5.5 MHz / [at 3.0 and 4.5 MHz] (ev |
| `README.md:93` | 3.0 | not generated: no ledger entry |  | the clock rises, 1.125 to 5.5 MHz / [at 3.0 and 4.5 MHz] (evidence/board_s |
| `README.md:93` | 4.5 | not generated: no ledger entry |  | k rises, 1.125 to 5.5 MHz / [at 3.0 and 4.5 MHz] (evidence/board_selftune_ |
| `README.md:93` | 12,000 | not generated: no ledger entry |  | 6c4d8b_20261226/README.md) none right / 12,000 of 12,000 right / [612,000 of |
| `README.md:93` | 12,000 | not generated: no ledger entry |  | 61226/README.md) none right / 12,000 of 12,000 right / [612,000 of 612,000 r |
| `README.md:93` | 612,000 | not generated: no ledger entry |  |  none right / 12,000 of 12,000 right / [612,000 of 612,000 right] (evidence/bo |
| `README.md:93` | 612,000 | not generated: no ledger entry |  |  / 12,000 of 12,000 right / [612,000 of 612,000 right] (evidence/board_spi_pha |
| `README.md:94` | 1.125 | not generated: no ledger entry |  | / SPI host that reads half a bit later, 1.125 to 5.5 MHz / not run / 0 of 1 |
| `README.md:94` | 5.5 | not generated: no ledger entry |  | t that reads half a bit later, 1.125 to 5.5 MHz / not run / 0 of 12,000 r |
| `README.md:94` | 0 | not generated: no ledger entry |  | bit later, 1.125 to 5.5 MHz / not run / 0 of 12,000 right / 612,000 of  |
| `README.md:94` | 12,000 | not generated: no ledger entry |  | ater, 1.125 to 5.5 MHz / not run / 0 of 12,000 right / 612,000 of 612,000 ri |
| `README.md:94` | 612,000 | not generated: no ledger entry |  | 5.5 MHz / not run / 0 of 12,000 right / 612,000 of 612,000 right / If you kn |
| `README.md:94` | 612,000 | not generated: no ledger entry |  | ot run / 0 of 12,000 right / 612,000 of 612,000 right / If you know the host |
| `README.md:99` | 0.6 | not generated: no ledger entry |  | A longer program can do the same: at 0.6 to 1.1 MHz each of the two wa |
| `README.md:99` | 1.1 | not generated: no ledger entry |  | nger program can do the same: at 0.6 to 1.1 MHz each of the two was right |
| `README.md:99` | 5,000 | not generated: no ledger entry |  | each of the two was right in all of its 5,000 hidden settings. \ The launch |
| `README.md:100` | 751 | not generated: no ledger entry |  | The launcher shrinks it from 751 words on two harts to 274 wor |
| `README.md:100` | 274 | not generated: no ledger entry |  | rinks it from 751 words on two harts to 274 words on one ([comparison] (do |
| `README.md:102` | 5.5 | not generated: no ledger entry |  | e chip was right as an SPI device up to 5.5 MHz, the fastest clock that w |
| `README.md:102` | 2.25 | not generated: no ledger entry |  | a clock edge made their first errors at 2.25, 4.5 and 5.0 MHz ([table] (doc |
| `README.md:102` | 4.5 | not generated: no ledger entry |  | k edge made their first errors at 2.25, 4.5 and 5.0 MHz ([table] (docs/wri |
| `README.md:102` | 5.0 | not generated: no ledger entry |  | ade their first errors at 2.25, 4.5 and 5.0 MHz ([table] (docs/writeup.md# |
| `README.md:104` | 4.5 | not generated: no ledger entry |  |  recordings of the same SPI transfer at 4.5 MHz, a few clocks each. Left, |
| `README.md:104` | 120 | not generated: no ledger entry |  | e the search: the chip changes its data 120 ns after the clock falls, jus |
| `README.md:104` | 60 | not generated: no ledger entry |  | r the search: the chip changes its data 60 ns before the clock falls, lo |
| `README.md:106` | 4.5 | not generated: no ledger entry |  | SPI at 4.5 MHz, recorded in Vivado: befo |
| `README.md:106` | 60 | not generated: no ledger entry |  | the host has read, and after the search 60 ns *before* the clock falls.  |
| `README.md:107` | 20 | not generated: no ledger entry |  | the pins; the logic analyzer shows MISO 20 ns later. <a href="https://t |
| `README.md:120` | 10,000 | ledger mention (derived) | `ka_trials` | / 10,000 trials over real wires, the r |
| `README.md:120` | 5,000 | ledger mention (derived) | `ka_zone_trials` | ad not close to the rise of the clock / 5,000 more, the read close to the r |
| `README.md:122` | 6 | not generated: no ledger entry |  | / 6 ns off on average, 29 ns at w |
| `README.md:122` | 29 | ledger mention (derived) | `ka_read_worst_ns` | / 6 ns off on average, 29 ns at worst / 26 ns off on av |
| `README.md:122` | 26 | not generated: no ledger entry |  | / 6 ns off on average, 29 ns at worst / 26 ns off on average, 85 ns at w |
| `README.md:122` | 85 | ledger mention (derived) | `ka_zone_late_worst_ns` |  29 ns at worst / 26 ns off on average, 85 ns at worst / In 612 of the  |
| `README.md:124` | 612 | not generated: no ledger entry |  | In 612 of the 10,000 the hash was fa |
| `README.md:124` | 10,000 | not generated: no ledger entry |  | In 612 of the 10,000 the hash was false on purpose |
| `README.md:124` | 612 | not generated: no ledger entry |  |  the hash was false on purpose, and all 612 were noticed; the other 9,388 |
| `README.md:124` | 9,388 | not generated: no ledger entry |  | se, and all 612 were noticed; the other 9,388 give the 6 ns. \ Two fixed de |
| `README.md:124` | 6 | not generated: no ledger entry |  |  were noticed; the other 9,388 give the 6 ns. \ Two fixed delays, of wi |
| `README.md:125` | 64 | not generated: no ledger entry |  | btracted; they were measured before, in 64 open trials. ## A protocol i |
| `README.md:147` | 0 | not generated: no ledger entry |  | it, shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX ma |
| `README.md:147` | 0 | not generated: no ledger entry |  | , shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX make |
| `README.md:147` | 0 | not generated: no ledger entry |  | shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes  |
| `README.md:147` | 1 | not generated: no ledger entry |  | out.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes th |
| `README.md:147` | 0 | not generated: no ledger entry |  | t.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the  |
| `README.md:147` | 0 | not generated: no ledger entry |  | lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the st |
| `README.md:147` | 1 | not generated: no ledger entry |  | b makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop |
| `README.md:147` | 0 | not generated: no ledger entry |  | makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop b |
| `README.md:147` | 2 | not generated: no ledger entry |  |  TX makes the stop bit. Every bit lasts 2 microseconds, the time that t |
| `README.md:151` | 16 | not generated: no ledger entry |  | The assembler turns each line into one 16-bit word, and the host writes |
| `README.md:154` | 0100 | not generated: no ledger entry |  | ine add r0, r4 becomes the word 0x4101: 0100 means ALU, 000 is r0, 100 is  |
| `README.md:154` | 000 | not generated: no ledger entry |  | ecomes the word 0x4101: 0100 means ALU, 000 is r0, 100 is r4, 001 means a |
| `README.md:154` | 100 | not generated: no ledger entry |  | word 0x4101: 0100 means ALU, 000 is r0, 100 is r4, 001 means add. The hos |
| `README.md:154` | 001 | not generated: no ledger entry |  | : 0100 means ALU, 000 is r0, 100 is r4, 001 means add. The host writes th |
| `README.md:154` | 6 | not generated: no ledger entry |  | dd. The host writes the word to address 6 of the program memory. When a |
| `README.md:154` | 100 | not generated: no ledger entry |  | mory. When a hart runs it, the ALU adds 100 and 200: r0 = 44 and C = 1, w |
| `README.md:154` | 200 | not generated: no ledger entry |  | en a hart runs it, the ALU adds 100 and 200: r0 = 44 and C = 1, which is  |
| `README.md:154` | 44 | not generated: no ledger entry |  | runs it, the ALU adds 100 and 200: r0 = 44 and C = 1, which is 300.] (doc |
| `README.md:154` | 1 | not generated: no ledger entry |  | e ALU adds 100 and 200: r0 = 44 and C = 1, which is 300.] (docs/fig/word |
| `README.md:154` | 300 | not generated: no ledger entry |  | 00 and 200: r0 = 44 and C = 1, which is 300.] (docs/fig/word_fields.png)  |
| `README.md:156` | 23 | not generated: no ledger entry |  | The whole UART takes 23 instructions, a USB device 65 |
| `README.md:156` | 657 | not generated: no ledger entry |  | ART takes 23 instructions, a USB device 657, and [a small web server] (doc |
| `README.md:156` | 886 | not generated: no ledger entry |  | /board/README.md#a-web-page-for-chrome) 886. ## Three devices in one chi |
| `README.md:164` | 1 | not generated: no ledger entry |  | ![Three scenes. 1, before: the chip is a thermo |
| `README.md:164` | 2 | not generated: no ledger entry |  | rmometer, a port expander and a memory. 2, the change, 1.7 ms: the ther |
| `README.md:164` | 1.7 | not generated: no ledger entry |  | t expander and a memory. 2, the change, 1.7 ms: the thermometer stays, an |
| `README.md:164` | 3 | not generated: no ledger entry |  | s loaded in the place of the other two. 3, after: the chip is a thermom |
| `README.md:164` | 23.5 | not generated: no ledger entry |  | C bus asks for the temperature and gets 23.5 degrees.] (examples/three_devi |
| `README.md:166` | 31 | not generated: no ledger entry |  | In simulation we made this change 31 times, and all 365 temperatur |
| `README.md:166` | 365 | not generated: no ledger entry |  | n we made this change 31 times, and all 365 temperature reads were right. |
| `README.md:167` | 22 | not generated: no ledger entry |  | With a reset of the chip instead, 22 of 23 were lost or wrong. \ T |
| `README.md:167` | 23 | not generated: no ledger entry |  | With a reset of the chip instead, 22 of 23 were lost or wrong. \ The chi |
| `README.md:172` | 31 | not generated: no ledger entry |  | Of the 31 protocols that a public rando |
| `README.md:172` | 17 | not generated: no ledger entry |  | cols that a public random number chose, 17 had not existed before. \ For |
| `README.md:173` | 17 | not generated: no ledger entry |  | For these 17 the public random number drew |
| `README.md:173` | 10 | not generated: no ledger entry |  |  agents made the rest in this way, with 10 to 94 minutes of programming  |
| `README.md:173` | 94 | not generated: no ledger entry |  | s made the rest in this way, with 10 to 94 minutes of programming for ea |
| `README.md:175` | 1 | not generated: no ledger entry |  | ight. The circuit is frozen before step 1. 1: a public random number dr |
| `README.md:175` | 1 | not generated: no ledger entry |  | t. The circuit is frozen before step 1. 1: a public random number draws |
| `README.md:175` | 2 | not generated: no ledger entry |  | speed, codes, checks and special rules. 2: AI agent A writes the protoc |
| `README.md:175` | 3 | not generated: no ledger entry |  |  sees one page of limits, not the chip. 3: AI agent B writes the tests; |
| `README.md:175` | 4 | not generated: no ledger entry |  |  test bench. Then the tests are frozen. 4: AI agent C writes the progra |
| `README.md:175` | 5 | not generated: no ledger entry |  | tocol, the tests and the chip's manual. 5: all tests run again on the f |
| `README.md:177` | 4,000 | ledger mention (derived) | `inv_wires_exchanges` | te its side from the text alone, and in 4,000 exchanges the chip always did |
| `README.md:180` | 3.0 | not generated: no ledger entry |  |  carries the time since the last reset, 3.0 seconds, and a check.] (docs/b |
| `README.md:182` | 0 | not generated: no ledger entry |  | n, in your browser.** You make up how a 0 and a 1 look on one wire, and |
| `README.md:182` | 1 | not generated: no ledger entry |  | ur browser.** You make up how a 0 and a 1 look on one wire, and the chi |
| `README.md:188` | 30 | not generated: no ledger entry |  | _protocol/README.md), [an example, with 30 minutes of programming] (evide |
| `README.md:189` | 99 | marked | `docs_protocol_pages` | See also our [99 protocol pages] (docs/protocol |
| `README.md:197` | 3.125 | not generated: no ledger entry |  | ] (docs/uart.md) / sender and receiver / 3.125 Mbaud / 18,400,000 characters |
| `README.md:197` | 18,400,000 | not generated: no ledger entry |  | ) / sender and receiver / 3.125 Mbaud / 18,400,000 characters, up to 3.125 Mbaud |
| `README.md:197` | 3.125 | not generated: no ledger entry |  | 25 Mbaud / 18,400,000 characters, up to 3.125 Mbaud, none wrong / / [SPI] (d |
| `README.md:198` | 25 | not generated: no ledger entry |  | ocs/spi.md) / host or device / [as host 25 MHz] (docs/pblock.md#protocols |
| `README.md:198` | 5.9 | not generated: no ledger entry |  | ock.md#protocols-and-speeds), as device 5.9 MHz / as device: 40,000 trans |
| `README.md:198` | 40,000 | not generated: no ledger entry |  | speeds), as device 5.9 MHz / as device: 40,000 transfers at 1.125 MHz, none  |
| `README.md:198` | 1.125 | not generated: no ledger entry |  | .9 MHz / as device: 40,000 transfers at 1.125 MHz, none wrong; up to 5.5 MH |
| `README.md:198` | 5.5 | not generated: no ledger entry |  | ansfers at 1.125 MHz, none wrong; up to 5.5 MHz with the edge launcher /  |
| `README.md:199` | 1 | not generated: no ledger entry |  | cs/i2c.md) / host, device or listener / 1 MHz, with clock stretching /  |
| `README.md:199` | 7,000 | not generated: no ledger entry |  | stener / 1 MHz, with clock stretching / 7,000 messages, up to 417 kHz, none |
| `README.md:199` | 417 | not generated: no ledger entry |  | lock stretching / 7,000 messages, up to 417 kHz, none wrong / / [CAN 2.0] |
| `README.md:200` | 2.0 | not generated: no ledger entry |  | / [CAN 2.0] (docs/can.md) / a full node / |
| `README.md:200` | 500 | not generated: no ledger entry |  |  [CAN 2.0] (docs/can.md) / a full node / 500 kbit/s / 35,100 frames, up to |
| `README.md:200` | 35,100 | not generated: no ledger entry |  | cs/can.md) / a full node / 500 kbit/s / 35,100 frames, up to 500 kbit/s, non |
| `README.md:200` | 500 | not generated: no ledger entry |  | ode / 500 kbit/s / 35,100 frames, up to 500 kbit/s, none wrong / / [PS/2] |
| `README.md:201` | 16.7 | not generated: no ledger entry |  |  [PS/2] (docs/ps2.md) / host or device / 16.7 kHz, the limit of the standar |
| `README.md:201` | 6,000 | not generated: no ledger entry |  | , the limit of the standard / keyboard: 6,000 key codes, none wrong / / [SW |
| `README.md:202` | 1.2 | not generated: no ledger entry |  | docs/swd.md) / host or device / [device 1.2 MHz] (docs/swd.md#measured-spe |
| `README.md:202` | 100,005 | ledger mention (derived) | `dap_swd_transfers` | ocs/swd.md#measured-speed) / as device: 100,005 transfers, up to 0.96 MHz, no |
| `README.md:202` | 0.96 | ledger mention (derived) | `dap_swd_top_mhz` | ) / as device: 100,005 transfers, up to 0.96 MHz, none wrong / / [JTAG] (do |
| `README.md:203` | 3.125 | not generated: no ledger entry |  | ] (docs/jtag.md) / host or device / host 3.125 MHz / as device: 60,056 scans |
| `README.md:203` | 60,056 | ledger mention (derived) | `dap_jtag_scans` | or device / host 3.125 MHz / as device: 60,056 scans, up to 1.14 MHz, none w |
| `README.md:203` | 1.14 | ledger mention (derived) | `dap_jtag_top_mhz` | 25 MHz / as device: 60,056 scans, up to 1.14 MHz, none wrong / / [USB] (doc |
| `README.md:204` | 12 | not generated: no ledger entry |  | / [USB] (docs/usb_fs.md) / device / 12 Mbit/s / [a PC found it in 3  |
| `README.md:204` | 3 | not generated: no ledger entry |  |  device / 12 Mbit/s / [a PC found it in 3 of 3 runs] (evidence/board_usb |
| `README.md:204` | 3 | not generated: no ledger entry |  | ce / 12 Mbit/s / [a PC found it in 3 of 3 runs] (evidence/board_usb_kd24 |
| `README.md:204` | 12 | not generated: no ledger entry |  | _kd240_f5010159_20261228/summary.md) at 12 Mbit/s and read 6,003 reports |
| `README.md:204` | 6,003 | not generated: no ledger entry |  | 61228/summary.md) at 12 Mbit/s and read 6,003 reports, none lost / / [Ether |
| `README.md:205` | 10 | not generated: no ledger entry |  | ethernet_pb.md) / sender and receiver / 10 Mbit/s / [a PC's own TCP/IP] ( |
| `README.md:205` | 1,000 | not generated: no ledger entry |  | d240_tcp_8d3493e8_20261228/summary.md): 1,000 of 1,000 pings answered, 300  |
| `README.md:205` | 1,000 | not generated: no ledger entry |  | 8d3493e8_20261228/summary.md): 1,000 of 1,000 pings answered, 300 of 300 TC |
| `README.md:205` | 300 | not generated: no ledger entry |  | ary.md): 1,000 of 1,000 pings answered, 300 of 300 TCP connections right  |
| `README.md:205` | 300 | not generated: no ledger entry |  | : 1,000 of 1,000 pings answered, 300 of 300 TCP connections right / The  |
| `README.md:215` | 65,536 | not generated: no ledger entry |  | / What is proved? / Each of the 65,536 instruction words does what t |
| `README.md:216` | 1,650 | marked | `mut5v4_valid` | ? / We changed the circuit at random in 1,650 ways, one at a time.<br>The t |
| `README.md:216` | 1,563 | not generated: no ledger entry |  | ays, one at a time.<br>The tests caught 1,563; 79 change nothing, and 8 are |
| `README.md:216` | 79 | not generated: no ledger entry |  | e at a time.<br>The tests caught 1,563; 79 change nothing, and 8 are ope |
| `README.md:216` | 8 | marked | `mut5v4_open` | ts caught 1,563; 79 change nothing, and 8 are open ([record] (docs/mutat |
| `README.md:216` | 477 | marked | `sub_controls_caught` | ifth-campaign-v4-src-8c316b21)).<br>All 477 mistakes that we planted ours |
| `README.md:217` | 1,473 | marked | `sub_reg_tests` | / Do the tests pass? / 1,473 tests in 239 simulation runs: |
| `README.md:217` | 239 | marked | `sub_reg_runs` | / Do the tests pass? / 1,473 tests in 239 simulation runs: none fails,  |
| `README.md:217` | 38 | marked | `sub_reg_skip` | sts in 239 simulation runs: none fails, 38 are skipped, with reasons ([e |
| `README.md:217` | 238 | not generated: no ledger entry |  | ence/regression_r6_8c316b21_20261225), [238 of the runs again on GitHub] ( |
| `README.md:218` | 48 | not generated: no ledger entry |  | / Do others understand the chip? / 48 of the 60 wire decoders of [s |
| `README.md:218` | 60 | not generated: no ledger entry |  | others understand the chip? / 48 of the 60 wire decoders of [sigrok] (htt |
| `README.md:218` | 60 | not generated: no ledger entry |  | alyzers, read what the chip sends ([all 60] (heldout/sigrok_list/README.m |
| `README.md:219` | 255 | not generated: no ledger entry |  | emote controls and other devices.<br>Of 255 such recordings the simulated |
| `README.md:219` | 248 | not generated: no ledger entry |  | uch recordings the simulated chip reads 248 exactly as sigrok does ([how, |
| `README.md:220` | 340 | not generated: no ledger entry |  | e circuit work in hardware? / We played 340 simulated tests into an FPGA. |
| `README.md:220` | 335 | not generated: no ledger entry |  | ed 340 simulated tests into an FPGA.<br>335 gave the right outputs; in th |
| `README.md:221` | 81 | ledger mention (derived) | `fin_utilization_pct` | / Does it fit? / Yes: 81 % of the area is filled, and  |
| `README.md:221` | 50 | not generated: no ledger entry |  | area is filled, and the timing holds at 50 MHz ([layout] (docs/overview.m |
| `README.md:227` | 48 | ledger mention (derived) | `demo_protocols` | protocol-emulator/demo/draw.html), [see 48 protocols] (https://taehyun991 |
| `README.md:231` | 45,300 | not generated: no ledger entry |  | un the chip's Verilog, the last one its 45,300 cells. \ Here one stored bit  |
| `README.md:232` | 0 | not generated: no ledger entry |  | Here one stored bit is held at 0, and the terminal reads "Hall |
| `README.md:261` | 50 | not generated: no ledger entry |  | In the FPGA it meets 50 MHz with 4.0 ns to spare. <i |
| `README.md:261` | 4.0 | not generated: no ledger entry |  | In the FPGA it meets 50 MHz with 4.0 ns to spare. <img src="docs/ |
| `README.md:265` | 100 | not generated: no ledger entry |  | r at work: at first the program answers 100 ns after the clock edge. \ Af |
| `README.md:266` | 35 | not generated: no ledger entry |  | After 35 clocks the launcher has learn |
| `README.md:266` | 20 | not generated: no ledger entry |  |  at the edge itself, and answers within 20 ns. ![Two enlarged parts of  |
| `README.md:268` | 100 | not generated: no ledger entry |  | MISO). Left, at first: the data changes 100 ns after the falling clock ed |
| `README.md:268` | 35 | not generated: no ledger entry |  | er the falling clock edge. Right, after 35 clocks: it changes 20 ns afte |
| `README.md:268` | 20 | not generated: no ledger entry |  | dge. Right, after 35 clocks: it changes 20 ns after it.] (docs/board/viva |
| `README.md:273` | 1 | not generated: no ledger entry |  | d width="50%" valign="top"><b>UART</b>, 1 Mbaud: the chip sends each by |
| `README.md:273` | 417 | not generated: no ledger entry |  | td width="50%" valign="top"><b>I2C</b>, 417 kHz: the microcontroller read |
| `README.md:274` | 65 | not generated: no ledger entry |  | >SD card</b>: the driver asks for block 65, and the chip answers: <code> |
| `README.md:274` | 500 | not generated: no ledger entry |  | td width="50%" valign="top"><b>CAN</b>, 500 kbit/s: the chip acknowledges |
| `README.md:275` | 538 | not generated: no ledger entry |  | td width="50%" valign="top"><b>SWD</b>, 538 kHz: ARM's probe program asks |
| `README.md:275` | 1.1 | not generated: no ledger entry |  | d width="50%" valign="top"><b>JTAG</b>, 1.1 MHz: the same question over J |
| `README.md:281` | 10 | not generated: no ledger entry |  | dth="50%" valign="top"><b>Ethernet</b>, 10 Mbit/s: the PC pings, and the |
| `README.md:289` | 220 | not generated: no ledger entry |  | 5-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, t |
| `README.md:289` | 220 | not generated: no ledger entry |  | 55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind  |
| `README.md:289` | 1.5 | not generated: no ledger entry |  | und, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up."> / <img src="d |
| `README.md:301` | 2.0 | not generated: no ledger entry |  | Apache License 2.0 ([`LICENSE`] (LICENSE)). \ [Th |
| `docs/overview.md:111` | 239 | not generated: no ledger entry |  | on 0x10) every run of this tree passes: 239 runs, 1,473 tests, 1,435 pass |
| `docs/overview.md:111` | 1,473 | not generated: no ledger entry |  | very run of this tree passes: 239 runs, 1,473 tests, 1,435 pass, none fail, |
| `docs/overview.md:111` | 1,435 | not generated: no ledger entry |  | his tree passes: 239 runs, 1,473 tests, 1,435 pass, none fail, 38 skipped,  |
| `docs/overview.md:111` | 38 | not generated: no ledger entry |  | ns, 1,473 tests, 1,435 pass, none fail, 38 skipped, on commit `e2efae78` |
| `docs/overview.md:111` | 73 | not generated: no ledger entry |  |  skipped, on commit `e2efae78`, and the 73 frozen tests of the second dr |
| `docs/overview.md:111` | 4 | not generated: no ledger entry |  |  frozen tests of the second draw (round 4 in the records) in its six mo |
| `docs/overview.md:111` | 73 | not generated: no ledger entry |  | x modules, run again by the blind rule (73 pass) ([evidence] (../evidence |
| `docs/overview.md:111` | 238 | not generated: no ledger entry |  | e/regression_r6_8c316b21_20261225); the 238 runs of the `test_all` plan a |
| `docs/overview.md:112` | 77 | marked | `sub_formal_mutants` |  / on the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in  |
| `docs/overview.md:112` | 77 | marked | `sub_formal_planted` | the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in the sc |
| `docs/overview.md:112` | 24 | not generated: no ledger entry |  | ts; on the whole chip it is checked for 24 half-clock steps from reset.< |
| `docs/overview.md:112` | 7 | marked | `sub_formal_scripts_pass` |  for 24 half-clock steps from reset.<br>7 of the eight end in PASS.<br> |
| `docs/overview.md:112` | 44 | marked | `sub_formal_coreiso_clocks` | ation, is bounded: no counterexample in 44 clocks and its reachability c |
| `docs/overview.md:112` | 38 | not generated: no ledger entry |  | s reachability control PASS (a trace of 38 clocks); its six planted bugs |
| `docs/overview.md:112` | 6 | marked | `sub_formal_coreiso_caught` | ted bugs were caught in a separate run, 6 of 6 ([evidence] (../evidence/ |
| `docs/overview.md:112` | 6 | not generated: no ledger entry |  | ugs were caught in a separate run, 6 of 6 ([evidence] (../evidence/forma |
| `docs/overview.md:112` | 13 | not generated: no ledger entry |  | 223)).<br>Hart isolation within a core (13 of 13 planted bugs) and the l |
| `docs/overview.md:112` | 13 | not generated: no ledger entry |  | <br>Hart isolation within a core (13 of 13 planted bugs) and the launche |
| `docs/overview.md:112` | 20 | not generated: no ledger entry |  | rence_8c316b21_20261225)).<br>The other 20 scripts of `formal/` were run |
| `docs/overview.md:112` | 17 | not generated: no ledger entry |  | der one registration and its additions: 17 pass as whole scripts; su, su |
| `docs/overview.md:113` | 51475500121 | not generated: no ledger entry |  | e precheck and the gate-level test (run 51475500121 with LibreLane 3.1.0; the sam |
| `docs/overview.md:113` | 3.1 | not generated: no ledger entry |  | el test (run 51475500121 with LibreLane 3.1.0; the same netlist routed di |
| `docs/overview.md:113` | 3.1 | not generated: no ledger entry |  | ssion_20261226)).<br>Locally (LibreLane 3.1.0rc1, the PDK of the official |
| `docs/overview.md:114` | 9,388 | not generated: no ledger entry |  | ost hiding its timing under a seal, all 9,388 true seals fit within 50 ns a |
| `docs/overview.md:114` | 50 | not generated: no ledger entry |  | a seal, all 9,388 true seals fit within 50 ns and all 612 false ones wer |
| `docs/overview.md:114` | 612 | not generated: no ledger entry |  | 388 true seals fit within 50 ns and all 612 false ones were noticed ([evi |
| `docs/overview.md:114` | 4,657 | not generated: no ledger entry |  | d run near the rise of the host's clock 4,657 of 4,657 and 343 of 343, with |
| `docs/overview.md:114` | 4,657 | not generated: no ledger entry |  | r the rise of the host's clock 4,657 of 4,657 and 343 of 343, with a wider  |
| `docs/overview.md:114` | 343 | not generated: no ledger entry |  |  of the host's clock 4,657 of 4,657 and 343 of 343, with a wider limit fo |
| `docs/overview.md:114` | 343 | not generated: no ledger entry |  |  host's clock 4,657 of 4,657 and 343 of 343, with a wider limit for the l |
| `docs/overview.md:114` | 47,522 | not generated: no ledger entry |  | _20261225/summary.md)).<br>Eight hours, 47,522 searches, none wrong ([eviden |
| `docs/overview.md:114` | 751 | not generated: no ledger entry |  | he launcher gave the same answers, with 751 words instead of 274 ([eviden |
| `docs/overview.md:114` | 274 | not generated: no ledger entry |  | same answers, with 751 words instead of 274 ([evidence] (../evidence/board |
| `docs/overview.md:114` | 72 | not generated: no ledger entry |  | d_ps_spi_v2_27f8cb46_20261225)), I2C at 72 SCL rates ([evidence] (../evid |
| `docs/overview.md:114` | 72 | not generated: no ledger entry |  | gainst an STM32G474's I2C controller at 72 settings, [evidence] (../evide |
| `docs/overview.md:114` | 72 | not generated: no ledger entry |  |  from the acknowledge bit alone, CAN at 72 settings: the read point, the |
| `docs/overview.md:115` | 55 | not generated: no ledger entry |  | C, acknowledge and edges by themselves: 55 settings at the registered sp |
| `docs/overview.md:115` | 22 | not generated: no ledger entry |  | ngs at the registered speeds, no error; 22 controls, each noticed, one o |
| `docs/overview.md:115` | 14 | not generated: no ledger entry |  | audio unit of the same microcontroller: 14 settings, no error; 7 control |
| `docs/overview.md:115` | 7 | not generated: no ledger entry |  | microcontroller: 14 settings, no error; 7 controls, each noticed ([evid |
| `docs/overview.md:116` | 40 | not generated: no ledger entry |  |  same built-in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/ |
| `docs/overview.md:116` | 40 | not generated: no ledger entry |  | built-in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([ev |
| `docs/overview.md:116` | 125 | not generated: no ledger entry |  | in controllers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([evidence] |
| `docs/overview.md:116` | 250 | not generated: no ledger entry |  | ers: CAN frames, 40 of 40 at 125 and at 250 kbit/s ([evidence] (../evidenc |
| `docs/overview.md:116` | 100 | not generated: no ledger entry |  | M firmware read and written over I2C at 100 and at 400 kHz, 256 of 256 by |
| `docs/overview.md:116` | 400 | not generated: no ledger entry |  | read and written over I2C at 100 and at 400 kHz, 256 of 256 bytes right e |
| `docs/overview.md:116` | 256 | not generated: no ledger entry |  | written over I2C at 100 and at 400 kHz, 256 of 256 bytes right each time  |
| `docs/overview.md:116` | 256 | not generated: no ledger entry |  |  over I2C at 100 and at 400 kHz, 256 of 256 bytes right each time ([evide |
| `docs/overview.md:116` | 132 | not generated: no ledger entry |  | the chip (a replay, bit `8ead8296`): of 132 rows (130 different ones) 131 |
| `docs/overview.md:116` | 130 | not generated: no ledger entry |  | a replay, bit `8ead8296`): of 132 rows (130 different ones) 131 PASS in o |
| `docs/overview.md:116` | 131 | not generated: no ledger entry |  | 296`): of 132 rows (130 different ones) 131 PASS in one run, and the last |
| `docs/overview.md:116` | 2 | not generated: no ledger entry |  | he rows for its newest functions passed 2 of 2 runs ([evidence] (../evid |
| `docs/overview.md:116` | 2 | not generated: no ledger entry |  | ws for its newest functions passed 2 of 2 runs ([evidence] (../evidence/ |
| `docs/overview.md:116` | 52 | not generated: no ledger entry |  | 296_20261223/summary.md)); eight hours, 52 cycles, `SOAK_END PASS` ([evi |
| `docs/overview.md:116` | 3 | not generated: no ledger entry |  | test and the bring-up (bit `27f8cb46`): 3 of 3 rounds ([evidence] (../ev |
| `docs/overview.md:116` | 3 | not generated: no ledger entry |  | and the bring-up (bit `27f8cb46`): 3 of 3 rounds ([evidence] (../evidenc |
| `docs/overview.md:116` | 3 | not generated: no ledger entry |  | t `f5010159`): the PC found the chip in 3 of 3 runs and read 2,001 repo |
| `docs/overview.md:116` | 3 | not generated: no ledger entry |  | 010159`): the PC found the chip in 3 of 3 runs and read 2,001 reports i |
| `docs/overview.md:116` | 2,001 | not generated: no ledger entry |  |  found the chip in 3 of 3 runs and read 2,001 reports in each, none lost ([ |
| `docs/overview.md:116` | 1,000 | not generated: no ledger entry |  | PC, on the same board (bit `8d3493e8`): 1,000 of 1,000 pings and 200 of 200 |
| `docs/overview.md:116` | 1,000 | not generated: no ledger entry |  | e same board (bit `8d3493e8`): 1,000 of 1,000 pings and 200 of 200 UDP pack |
| `docs/overview.md:116` | 200 | not generated: no ledger entry |  | t `8d3493e8`): 1,000 of 1,000 pings and 200 of 200 UDP packets answered,  |
| `docs/overview.md:116` | 200 | not generated: no ledger entry |  | 93e8`): 1,000 of 1,000 pings and 200 of 200 UDP packets answered, 300 of  |
| `docs/overview.md:116` | 300 | not generated: no ledger entry |  | gs and 200 of 200 UDP packets answered, 300 of 300 TCP connections right  |
| `docs/overview.md:116` | 300 | not generated: no ledger entry |  | 200 of 200 UDP packets answered, 300 of 300 TCP connections right ([evide |
| `docs/overview.md:121` | 50 | not generated: no ledger entry |  | IHP sg13cmos5l, Tiny Tapeout 8x4 tiles, 50 MHz / / Execution / 4 harts i |
| `docs/overview.md:122` | 4 | not generated: no ledger entry |  | / Execution / 4 harts in 2 cores, one instruc |
| `docs/overview.md:122` | 2 | not generated: no ledger entry |  | / Execution / 4 harts in 2 cores, one instruction per ha |
| `docs/overview.md:122` | 40 | not generated: no ledger entry |  | 2 cores, one instruction per hart every 40 ns (one *tick* = 2 clocks) /  |
| `docs/overview.md:122` | 2 | not generated: no ledger entry |  | tion per hart every 40 ns (one *tick* = 2 clocks) / / Memories (5 SRAM  |
| `docs/overview.md:123` | 5 | not generated: no ledger entry |  | / Memories (5 SRAM macros) / per core: prog |
| `docs/overview.md:123` | 1024 | ledger mention (derived) | `prog_words_i5b` | ies (5 SRAM macros) / per core: program 1024 x 16 bit and a shared SRAM of |
| `docs/overview.md:123` | 16 | not generated: no ledger entry |  | SRAM macros) / per core: program 1024 x 16 bit and a shared SRAM of 1 KB |
| `docs/overview.md:123` | 1 | not generated: no ledger entry |  | gram 1024 x 16 bit and a shared SRAM of 1 KB (128 bytes of it the data  |
| `docs/overview.md:123` | 128 | not generated: ledger `in_repo` | `data_memory_bytes` | 024 x 16 bit and a shared SRAM of 1 KB (128 bytes of it the data memory); |
| `docs/overview.md:123` | 512 | ledger mention (derived) | `capture_deep_entries` | the data memory); one capture memory of 512 entries; core 0's shared SRAM |
| `docs/overview.md:123` | 0 | not generated: no ledger entry |  | one capture memory of 512 entries; core 0's shared SRAM also holds the  |
| `docs/overview.md:123` | 128 | not generated: ledger `in_repo` | `frame_buffer_bytes` | es; core 0's shared SRAM also holds the 128-byte frame buffer / / Firmwar |
| `docs/overview.md:124` | 183 | marked | `fw_files` | / Firmware / 183 files: 169 hand-written, 14 g |
| `docs/overview.md:124` | 169 | marked | `fw_hand_written` | / Firmware / 183 files: 169 hand-written, 14 generated fr |
| `docs/overview.md:124` | 14 | marked | `fw_generated` | Firmware / 183 files: 169 hand-written, 14 generated from tables; the la |
| `docs/overview.md:124` | 833 | marked | `fw_largest_words` | generated from tables; the largest uses 833 words (a small web server for |
| `docs/overview.md:124` | 886 | not generated: no ledger entry |  | r a board run, outside this folder, has 886) / / Fastest in firmware / Wi |
| `docs/overview.md:125` | 3.125 | not generated: no ledger entry |  | the Protocol Block, in simulation: UART 3.125 Mbaud full duplex (on the FPG |
| `docs/overview.md:125` | 3.125 | not generated: no ledger entry |  | (on the FPGA board as well), SPI master 3.125 MHz, I2C target 1 MHz (with c |
| `docs/overview.md:125` | 1 | not generated: no ledger entry |  | well), SPI master 3.125 MHz, I2C target 1 MHz (with clock stretching) / |
| `docs/submission.md:9` | 183 | marked | `fw_files` |  competition names, and many more, from 183 firmware files. - **It runs p |
| `docs/submission.md:10` | 31 | not generated: no ledger entry |  | was frozen, public random numbers chose 31, and 17 of them were made up  |
| `docs/submission.md:10` | 17 | not generated: no ledger entry |  | en, public random numbers chose 31, and 17 of them were made up for this |
| `docs/submission.md:11` | 31 | not generated: no ledger entry |  |  All 31 run in simulation with new pr |
| `docs/submission.md:11` | 13 | not generated: no ledger entry |  |  simulation with new programs only, and 13 also ran over real wires ([cl |
| `docs/submission.md:13` | 40 | not generated: no ledger entry |  |  Each runs one instruction every 40 ns; one instruction can drive |
| `docs/submission.md:17` | 20 | not generated: no ledger entry |  | re or after the clock edge, in steps of 20 ns. \ So it finds the earli |
| `docs/submission.md:26` | 1 | not generated: no ledger entry |  | ### 1. From a device's place the ch |
| `docs/submission.md:36` | 10,000 | not generated: no ledger entry |  | troller with our firmware, over wires / 10,000 trials with hidden timing / B |
| `docs/submission.md:36` | 9388 | marked | `ka_true_fit` | printed a SHA-256 hash of it.<br>In all 9388 trials with a true hash, both |
| `docs/submission.md:36` | 50 | not generated: no ledger entry |  | with a true hash, both ends were within 50 ns of the place that the hidd |
| `docs/submission.md:36` | 612 | marked | `ka_false_noticed` | ce that the hidden numbers give.<br>All 612 hashes of false numbers were  |
| `docs/submission.md:37` | 5,000 | not generated: no ledger entry |  | ame, reads near the rise of the clock / 5,000 trials with hidden timing / A |
| `docs/submission.md:37` | 4,657 | not generated: no ledger entry |  | / 5,000 trials with hidden timing / All 4,657 trials with true numbers fitt |
| `docs/submission.md:37` | 50 | not generated: no ledger entry |  | ue numbers fitted: the early end within 50 ns, the late end within 90 ns |
| `docs/submission.md:37` | 90 | not generated: no ledger entry |  | y end within 50 ns, the late end within 90 ns.<br>All 343 false ones wer |
| `docs/submission.md:37` | 343 | not generated: no ledger entry |  | 0 ns, the late end within 90 ns.<br>All 343 false ones were noticed ([evi |
| `docs/submission.md:38` | 2 | not generated: no ledger entry |  | / **SPI**, the Zynq's controller / 2 clock speeds / Both ends with |
| `docs/submission.md:38` | 20 | not generated: no ledger entry |  | ler / 2 clock speeds / Both ends within 20 ns of the host's own sweep ([ |
| `docs/submission.md:39` | 3 | not generated: no ledger entry |  | 474, its driver unchanged, over wires / 3 clock speeds: 0.664, 1.328 an |
| `docs/submission.md:39` | 0.664 | not generated: no ledger entry |  | unchanged, over wires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The dr |
| `docs/submission.md:39` | 1.328 | not generated: no ledger entry |  | ed, over wires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The driver re |
| `docs/submission.md:39` | 2.656 | not generated: no ledger entry |  | ires / 3 clock speeds: 0.664, 1.328 and 2.656 MHz / The driver reads a bloc |
| `docs/submission.md:39` | 20 | not generated: no ledger entry |  | e the chip found both ends, each within 20 ns of the end that our own ho |
| `docs/submission.md:40` | 21 | not generated: no ledger entry |  | d OpenOCD, both unchanged, over wires / 21 of 21 searches at two clocks: |
| `docs/submission.md:40` | 21 | not generated: no ledger entry |  | OCD, both unchanged, over wires / 21 of 21 searches at two clocks: 1.14  |
| `docs/submission.md:40` | 1.14 | not generated: no ledger entry |  | ires / 21 of 21 searches at two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MH |
| `docs/submission.md:40` | 1.70 | not generated: no ledger entry |  | 21 searches at two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MHz our ordinar |
| `docs/submission.md:40` | 1.70 | not generated: no ledger entry |  |  two clocks: 1.14 MHz and 1.70 MHz / At 1.70 MHz our ordinary program is t |
| `docs/submission.md:40` | 0 | ledger mention (derived) | `dap_jfind_before` | nary program is too late for the probe: 0 of 100 starts of OpenOCD were |
| `docs/submission.md:40` | 100 | not generated: no ledger entry |  | program is too late for the probe: 0 of 100 starts of OpenOCD were right. |
| `docs/submission.md:40` | 40 | not generated: no ledger entry |  |  right.<br>The chip then moved its data 40 ns earlier at each start.<br> |
| `docs/submission.md:40` | 100 | ledger mention (derived) | `dap_jfind_after` | his alone the chip found both ends, and 100 of 100 starts were right ([ev |
| `docs/submission.md:40` | 100 | not generated: no ledger entry |  | ne the chip found both ends, and 100 of 100 starts were right ([evidence] |
| `docs/submission.md:41` | 300 | ledger mention (derived) | `dap_find_searches` | d OpenOCD, both unchanged, over wires / 300 searches at 3 clock speeds: 0 |
| `docs/submission.md:41` | 3 | not generated: no ledger entry |  | unchanged, over wires / 300 searches at 3 clock speeds: 0.28, 0.53 and  |
| `docs/submission.md:41` | 0.28 | not generated: no ledger entry |  | wires / 300 searches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD  |
| `docs/submission.md:41` | 0.53 | not generated: no ledger entry |  | / 300 searches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD asks a |
| `docs/submission.md:41` | 0.82 | not generated: no ledger entry |  | rches at 3 clock speeds: 0.28, 0.53 and 0.82 MHz / OpenOCD asks again afte |
| `docs/submission.md:41` | 59 | ledger mention (derived) | `dap_find_worst_ns` |  alone the chip found both ends, within 59 ns of the two moments at whic |
| `docs/submission.md:42` | 7,200 | not generated: no ledger entry |  | / **I2C**, the Zynq's controller / 7,200 searches at 72 clock speeds,  |
| `docs/submission.md:42` | 72 | not generated: no ledger entry |  | e Zynq's controller / 7,200 searches at 72 clock speeds, 101 to 379 kHz  |
| `docs/submission.md:42` | 101 | not generated: no ledger entry |  | er / 7,200 searches at 72 clock speeds, 101 to 379 kHz / The early end, w |
| `docs/submission.md:42` | 379 | not generated: no ledger entry |  | 200 searches at 72 clock speeds, 101 to 379 kHz / The early end, which te |
| `docs/submission.md:42` | 20 | not generated: no ledger entry |  | ch tells the moment of the read, within 20 ns of the host's own sweep ea |
| `docs/submission.md:43` | 2,880 | not generated: no ledger entry |  | ontroller of an STM32G474, over wires / 2,880 searches at 72 settings, 115  |
| `docs/submission.md:43` | 72 | not generated: no ledger entry |  | M32G474, over wires / 2,880 searches at 72 settings, 115 to 355 kHz / Bo |
| `docs/submission.md:43` | 115 | not generated: no ledger entry |  |  wires / 2,880 searches at 72 settings, 115 to 355 kHz / Both ends within |
| `docs/submission.md:43` | 355 | not generated: no ledger entry |  | / 2,880 searches at 72 settings, 115 to 355 kHz / Both ends within 40 ns  |
| `docs/submission.md:43` | 40 | not generated: no ledger entry |  | ings, 115 to 355 kHz / Both ends within 40 ns of the host's own sweep, w |
| `docs/submission.md:44` | 7,200 | not generated: no ledger entry |  | troller, with no program on that side / 7,200 searches at 72 settings, 103  |
| `docs/submission.md:44` | 72 | not generated: no ledger entry |  | rogram on that side / 7,200 searches at 72 settings, 103 to 335 kbit/s / |
| `docs/submission.md:44` | 103 | not generated: no ledger entry |  | t side / 7,200 searches at 72 settings, 103 to 335 kbit/s / The same idea |
| `docs/submission.md:44` | 335 | not generated: no ledger entry |  | / 7,200 searches at 72 settings, 103 to 335 kbit/s / The same idea with a |
| `docs/submission.md:44` | 56 | not generated: no ledger entry |  |  it found the moment of the read within 56 ns of the one set in the cont |
| `docs/submission.md:45` | 320 | not generated: no ledger entry |  | H converter that is on the FPGA board / 320 reads at 8 settings; the conv |
| `docs/submission.md:45` | 8 | not generated: no ledger entry |  | hat is on the FPGA board / 320 reads at 8 settings; the converter in a  |
| `docs/submission.md:45` | 20 | not generated: no ledger entry |  |  One low pulse, made longer in steps of 20 ns, shows each read: the retu |
| `docs/submission.md:45` | 0 | not generated: no ledger entry |  | ws each read: the returned byte gains a 0 bit.<br>Both ends of all 320  |
| `docs/submission.md:45` | 320 | not generated: no ledger entry |  | byte gains a 0 bit.<br>Both ends of all 320 reads were within 40 ns of th |
| `docs/submission.md:45` | 40 | not generated: no ledger entry |  | >Both ends of all 320 reads were within 40 ns of the place that the manu |
| `docs/submission.md:45` | 40 | not generated: no ledger entry |  | he manual gives.<br>The converter reads 40 % into the bit; its data shee |
| `docs/submission.md:48` | 5.5 | not generated: no ledger entry |  | ver the same wires this was right up to 5.5 MHz. \ A program that waits |
| `docs/submission.md:49` | 1.125 | not generated: no ledger entry |  | aits for the clock edge was right up to 1.125 MHz, one that answers half a  |
| `docs/submission.md:49` | 3 | not generated: no ledger entry |  | one that answers half a bit early up to 3 MHz, and a Protocol Block, us |
| `docs/submission.md:49` | 4.5 | not generated: no ledger entry |  | rotocol Block, used the same way, up to 4.5 MHz ([evidence] (../evidence/b |
| `docs/submission.md:53` | 127 | not generated: no ledger entry |  |  the chip can move its reply by at most 127 steps (2.54 us). \ The late |
| `docs/submission.md:53` | 2.54 | not generated: no ledger entry |  | an move its reply by at most 127 steps (2.54 us). \ The late end lies be |
| `docs/submission.md:58` | 2 | not generated: no ledger entry |  | ### 2. A new protocol is a new prog |
| `docs/submission.md:60` | 14 | marked | `heldout_drawn_r3_r4` | w protocols. The first two draws picked 14 from our own list; the third  |
| `docs/submission.md:65` | 14 | not generated: no ledger entry |  | - Five of the 14 also ran over real wires, aga |
| `docs/submission.md:66` | 60 | not generated: no ledger entry |  | - From a list that is not ours, the 60 decoders of sigrok that read  |
| `docs/submission.md:66` | 48 | not generated: no ledger entry |  | ers of sigrok that read wires directly, 48 read what the chip sends ([th |
| `docs/submission.md:66` | 60 | not generated: no ledger entry |  | ctly, 48 read what the chip sends ([the 60 decoders] (../heldout/sigrok_l |
| `docs/submission.md:67` | 255 | not generated: no ledger entry |  | lso reads signals that are not ours: of 255 recordings of sensors, memori |
| `docs/submission.md:67` | 248 | not generated: no ledger entry |  |  other people, the simulated chip reads 248 exactly as sigrok does ([exam |
| `docs/submission.md:68` | 48 | not generated: no ledger entry |  | - Seven of these 48 do not run at the protocol's  |
| `docs/submission.md:69` | 12 | not generated: no ledger entry |  | ote them down: with firmware alone, all 12 pass all their tests, and eig |
| `docs/submission.md:70` | 120 | not generated: no ledger entry |  | ive faster ones, with bits or clocks of 120 to 340 ns, came from a later  |
| `docs/submission.md:70` | 340 | not generated: no ledger entry |  | ter ones, with bits or clocks of 120 to 340 ns, came from a later draw of |
| `docs/submission.md:72` | 14 | not generated: no ledger entry |  |  The tests noticed 14 of 15 mistakes planted in the |
| `docs/submission.md:72` | 15 | not generated: no ledger entry |  |  The tests noticed 14 of 15 mistakes planted in the progr |
| `docs/submission.md:73` | 1,000 | not generated: no ledger entry |  |  listening. A public random number drew 1,000 from a page of rules that we  |
| `docs/submission.md:75` | 997 | not generated: no ledger entry |  | en spoke and understood new messages of 997 of the 1,000 in simulation, a |
| `docs/submission.md:75` | 1,000 | not generated: no ledger entry |  | d understood new messages of 997 of the 1,000 in simulation, and of 997 on  |
| `docs/submission.md:75` | 997 | not generated: no ledger entry |  |  997 of the 1,000 in simulation, and of 997 on real wires, 119 of these o |
| `docs/submission.md:75` | 119 | not generated: no ledger entry |  | n simulation, and of 997 on real wires, 119 of these only to understand ( |
| `docs/submission.md:82` | 3 | not generated: no ledger entry |  | ### 3. A pin changes in exactly the |
| `docs/submission.md:89` | 4 | not generated: no ledger entry |  | ### 4. No hart can change another o |
| `docs/submission.md:93` | 137 | marked | `sb_settings` |  In 137 settings of the host no edge  |
| `docs/submission.md:95` | 63 | marked | `nonint_controls` | - To test the proof, 63 errors were planted, one at a |
| `docs/submission.md:96` | 44 | not generated: no ledger entry |  |  In 44 the circuit was changed. \  |
| `docs/submission.md:97` | 19 | not generated: no ledger entry |  |  In the other 19 the circuit stayed as it was, |
| `docs/submission.md:98` | 63 | not generated: no ledger entry |  |  It found all 63 ([record] (../evidence/noninte |
| `docs/submission.md:100` | 5 | not generated: no ledger entry |  | ### 5. Delay lines give steps of ab |
| `docs/submission.md:104` | 6 | not generated: no ledger entry |  | ### 6. The layout passes the Tiny T |
| `docs/submission.md:106` | 10 | not generated: no ledger entry |  |  is entered: every job passed, precheck 10 of 10, gate-level test 19 of  |
| `docs/submission.md:106` | 10 | not generated: no ledger entry |  | tered: every job passed, precheck 10 of 10, gate-level test 19 of 19 ([r |
| `docs/submission.md:106` | 19 | not generated: no ledger entry |  | sed, precheck 10 of 10, gate-level test 19 of 19 ([runs] (../evidence/off |
| `docs/submission.md:106` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19 ([runs] (../evidence/official_ |
| `docs/submission.md:110` | 7 | not generated: no ledger entry |  | ### 7. The hardened netlist behaves |
| `docs/submission.md:113` | 15 | not generated: no ledger entry |  | - To test it, 15 errors were planted. \ The  |
| `docs/submission.md:114` | 12 | not generated: no ledger entry |  |  The proof found 12 in its time limit, and a repl |
| `docs/submission.md:114` | 3 | not generated: no ledger entry |  | play of recorded inputs shows the other 3 ([record] (../evidence/gl_equi |
| `docs/submission.md:116` | 8 | not generated: no ledger entry |  | ### 8. The design runs on an FPGA a |
| `docs/submission.md:116` | 50 | not generated: no ledger entry |  | ### 8. The design runs on an FPGA at 50 MHz - The inputs of 340 simu |
| `docs/submission.md:118` | 340 | not generated: no ledger entry |  | - The inputs of 340 simulated tests were played i |
| `docs/submission.md:118` | 130 | not generated: no ledger entry |  | ulated tests were played into the FPGA: 130, 50, 121 and 39, as follows.  |
| `docs/submission.md:118` | 50 | not generated: no ledger entry |  | d tests were played into the FPGA: 130, 50, 121 and 39, as follows. - Fi |
| `docs/submission.md:118` | 121 | not generated: no ledger entry |  | sts were played into the FPGA: 130, 50, 121 and 39, as follows. - First 1 |
| `docs/submission.md:118` | 39 | not generated: no ledger entry |  |  played into the FPGA: 130, 50, 121 and 39, as follows. - First 130 test |
| `docs/submission.md:119` | 130 | not generated: no ledger entry |  | - First 130 tests. \ For 94 of them an  |
| `docs/submission.md:120` | 94 | not generated: no ledger entry |  |  For 94 of them an outside decoder re |
| `docs/submission.md:121` | 36 | not generated: no ledger entry |  |  For the other 36, no edge of the outputs was m |
| `docs/submission.md:122` | 50 | not generated: no ledger entry |  | - Of 50 more tests, 45 gave the simul |
| `docs/submission.md:122` | 45 | not generated: no ledger entry |  | - Of 50 more tests, 45 gave the simulated outputs in |
| `docs/submission.md:123` | 5 | not generated: no ledger entry |  |  In the other 5 both sides drive one pin at o |
| `docs/submission.md:123` | 35 | not generated: no ledger entry |  | t once, which this replay cannot show ([35 tests] (../evidence/board_rest |
| `docs/submission.md:123` | 10 | not generated: no ledger entry |  | rd_rest2_8ead8296_20261225/README.md), [10 more] (../evidence/board_rest3 |
| `docs/submission.md:124` | 130 | not generated: no ledger entry |  | - Of the 130 tests of the 12 protocols tha |
| `docs/submission.md:124` | 12 | not generated: no ledger entry |  | - Of the 130 tests of the 12 protocols that did not exist, |
| `docs/submission.md:124` | 121 | ledger mention (derived) | `invented_board_same` | of the 12 protocols that did not exist, 121 gave the simulated outputs in |
| `docs/submission.md:125` | 9 | not generated: no ledger entry |  |  The other 9, of `inv_cb`, `inv_dp`, `inv_ |
| `docs/submission.md:126` | 46 | not generated: no ledger entry |  | - Of the 46 tests of the five faster ones |
| `docs/submission.md:126` | 39 | ledger mention (derived) | `invented_fast_board_same` | f the 46 tests of the five faster ones, 39 gave the simulated outputs in |
| `docs/submission.md:129` | 55 | not generated: no ledger entry |  |  In 55 settings the units found no e |
| `docs/submission.md:130` | 22 | not generated: no ledger entry |  |  In 22 more runs something was wrong |
| `docs/submission.md:131` | 12 | not generated: no ledger entry |  | - A PC met it too. Over USB at 12 Mbit/s it found the chip in 3 |
| `docs/submission.md:131` | 3 | not generated: no ledger entry |  | r USB at 12 Mbit/s it found the chip in 3 of 3 runs and read 6,003 repo |
| `docs/submission.md:131` | 3 | not generated: no ledger entry |  |  at 12 Mbit/s it found the chip in 3 of 3 runs and read 6,003 reports,  |
| `docs/submission.md:131` | 6,003 | not generated: no ledger entry |  |  found the chip in 3 of 3 runs and read 6,003 reports, none lost ([evidence |
| `docs/submission.md:132` | 1,000 | not generated: no ledger entry |  | ver an Ethernet cable the chip answered 1,000 of 1,000 pings, and 300 of 30 |
| `docs/submission.md:132` | 1,000 | not generated: no ledger entry |  | hernet cable the chip answered 1,000 of 1,000 pings, and 300 of 300 TCP con |
| `docs/submission.md:132` | 300 | not generated: no ledger entry |  | chip answered 1,000 of 1,000 pings, and 300 of 300 TCP connections were r |
| `docs/submission.md:132` | 300 | not generated: no ledger entry |  | swered 1,000 of 1,000 pings, and 300 of 300 TCP connections were right ([ |
| `docs/submission.md:133` | 5,636,096 | not generated: no ledger entry |  | : a USB serial converter, through which 5,636,096 bytes went with none wrong, a |
| `docs/submission.md:134` | 8 | not generated: no ledger entry |  | - In an 8-hour run the FPGA passed 52 r |
| `docs/submission.md:134` | 52 | not generated: no ledger entry |  | - In an 8-hour run the FPGA passed 52 rounds of its board tests, wi |
| `docs/submission.md:137` | 14 | not generated: no ledger entry |  |  In 14 settings nothing was wrong: a |
| `docs/submission.md:137` | 20,000 | not generated: no ledger entry |  |  In 14 settings nothing was wrong: all 20,000 SWO packets arrived right, an |
| `docs/submission.md:137` | 694,690 | not generated: no ledger entry |  |  packets arrived right, and none of the 694,690 I2S frames checked was wrong. |
| `docs/submission.md:138` | 7 | not generated: no ledger entry |  |  In 7 more runs something was wrong |
| `docs/submission.md:140` | 9 | not generated: no ledger entry |  | ### 9. Each instruction does what t |
| `docs/submission.md:142` | 65,536 | not generated: no ledger entry |  | - Proved for each of the 65,536 instruction words, on both ha |
| `docs/submission.md:145` | 1 | not generated: no ledger entry |  | ese units then do is outside it; claims 1, 2, 3 and 8 test them. - To t |
| `docs/submission.md:145` | 2 | not generated: no ledger entry |  |  units then do is outside it; claims 1, 2, 3 and 8 test them. - To test |
| `docs/submission.md:145` | 3 | not generated: no ledger entry |  | its then do is outside it; claims 1, 2, 3 and 8 test them. - To test th |
| `docs/submission.md:146` | 195 | not generated: no ledger entry |  | - To test the proof, 195 circuits were changed, one ch |
| `docs/submission.md:146` | 190 | not generated: no ledger entry |  | one change at a time; the proof noticed 190; 5 change nothing that a prog |
| `docs/submission.md:146` | 5 | not generated: no ledger entry |  | hange at a time; the proof noticed 190; 5 change nothing that a program |
| `docs/submission.md:147` | 34 | not generated: no ledger entry |  | - The author had to choose in 34 places that the manual left o |
| `docs/submission.md:153` | 10,000 | not generated: no ledger entry |  |  and the first command below counts the 10,000 trials of claim 1 again. \ It |
| `docs/submission.md:166` | 477 | marked | `sub_controls_caught` | he tests notice a mistake?** We planted 477 errors, one at a time, in cop |
| `docs/submission.md:167` | 477 | not generated: no ledger entry |  | he test that has to find it, and in all 477 cases it did ([evidence] (../e |
| `docs/submission_details.md:17` | 50 | not generated: no ledger entry |  | ormal, every input), **board** (FPGA at 50 MHz), **gate level** (simulat |
| `docs/submission_details.md:21` | 14 | not generated: no ledger entry |  | col is a new program, not new hardware: 14 protocols, drawn by lot from  |
| `docs/submission_details.md:21` | 28 | not generated: no ledger entry |  | cols, drawn by lot from our own list of 28 candidates after the RTL was  |
| `docs/submission_details.md:21` | 8 | not generated: no ledger entry |  | 28 candidates after the RTL was frozen (8 at first, later 6 of the 20 t |
| `docs/submission_details.md:21` | 6 | not generated: no ledger entry |  | r the RTL was frozen (8 at first, later 6 of the 20 that were left), we |
| `docs/submission_details.md:21` | 20 | ledger mention (derived) | `heldout_candidates_r4` |  was frozen (8 at first, later 6 of the 20 that were left), were all wri |
| `docs/submission_details.md:21` | 60 | not generated: no ledger entry |  | anged-after-results-were-seen)). Of the 60 wire-level decoders of sigrok |
| `docs/submission_details.md:21` | 48 | not generated: no ledger entry |  | ers of sigrok, a list that is not ours, 48 read what the chip sends ([al |
| `docs/submission_details.md:21` | 60 | not generated: no ledger entry |  | ours, 48 read what the chip sends ([all 60] (../heldout/sigrok_list/READM |
| `docs/submission_details.md:21` | 12 | not generated: no ledger entry |  | ote them down: with firmware alone, all 12 pass all their tests ([all tw |
| `docs/submission_details.md:21` | 110 | not generated: no ledger entry |  | invented/README.md)). Before the draws, 110 firmware files were added wit |
| `docs/submission_details.md:21` | 110 | not generated: no ledger entry |  | .v` unchanged / RTL simulation; for the 110 files, history / the tests: t |
| `docs/submission_details.md:21` | 110 | not generated: no ledger entry |  | de with the two versions before it; the 110 files: an earlier version / [ |
| `docs/submission_details.md:22` | 1,064 | not generated: no ledger entry |  |  check the edges against the clock, and 1,064 of the 1,364 test declaration |
| `docs/submission_details.md:22` | 1,364 | not generated: no ledger entry |  | ges against the clock, and 1,064 of the 1,364 test declarations (`@cocotb.t |
| `docs/submission_details.md:22` | 1,473 | not generated: no ledger entry |  | nd (a count of declarations, not of the 1,473 tests of the regression) ([th |
| `docs/submission_details.md:22` | 19 | not generated: no ledger entry |  | ines / `cd test && make -B` (`test.py`, 19 tests); [overview, why the ti |
| `docs/submission_details.md:23` | 63 | marked | `nonint_controls` | t a depth bound in all four directions, 63 of 63 controls caught ([evide |
| `docs/submission_details.md:23` | 63 | not generated: no ledger entry |  | pth bound in all four directions, 63 of 63 controls caught ([evidence] (. |
| `docs/submission_details.md:23` | 13 | not generated: no ledger entry |  | o harts of one core by a second method, 13 of 13 planted bugs caught ([e |
| `docs/submission_details.md:23` | 13 | not generated: no ledger entry |  | s of one core by a second method, 13 of 13 planted bugs caught ([evidenc |
| `docs/submission_details.md:23` | 35 | not generated: no ledger entry |  | )), and the power-on proof of the chip, 35 of 35 ([evidence] (../evidence |
| `docs/submission_details.md:23` | 35 | not generated: no ledger entry |  | d the power-on proof of the chip, 35 of 35 ([evidence] (../evidence/forma |
| `docs/submission_details.md:24` | 100 | not generated: no ledger entry |  | . I2C against that device's controller, 100 searches at each of 72 SCL ra |
| `docs/submission_details.md:24` | 72 | not generated: no ledger entry |  | e's controller, 100 searches at each of 72 SCL rates from 101 to 379 kHz |
| `docs/submission_details.md:24` | 101 | not generated: no ledger entry |  | 0 searches at each of 72 SCL rates from 101 to 379 kHz: every end within  |
| `docs/submission_details.md:24` | 379 | not generated: no ledger entry |  | hes at each of 72 SCL rates from 101 to 379 kHz: every end within one clo |
| `docs/submission_details.md:24` | 72 | not generated: no ledger entry |  | nst the I2C controller of an STM32G474, 72 settings from 115 to 355 kHz: |
| `docs/submission_details.md:24` | 115 | not generated: no ledger entry |  | oller of an STM32G474, 72 settings from 115 to 355 kHz: within one clock  |
| `docs/submission_details.md:24` | 355 | not generated: no ledger entry |  | f an STM32G474, 72 settings from 115 to 355 kHz: within one clock in 2,86 |
| `docs/submission_details.md:24` | 2,863 | not generated: no ledger entry |  | rom 115 to 355 kHz: within one clock in 2,863 of 2,880 searches and within  |
| `docs/submission_details.md:24` | 2,880 | not generated: no ledger entry |  | o 355 kHz: within one clock in 2,863 of 2,880 searches and within two in th |
| `docs/submission_details.md:24` | 17 | not generated: no ledger entry |  | 80 searches and within two in the other 17 ([evidence] (../evidence/board |
| `docs/submission_details.md:24` | 72 | not generated: no ledger entry |  | n controller reads the acknowledge bit, 72 settings from 103 to 335 kbit |
| `docs/submission_details.md:24` | 103 | not generated: no ledger entry |  | s the acknowledge bit, 72 settings from 103 to 335 kbit/s, every answer w |
| `docs/submission_details.md:24` | 335 | not generated: no ledger entry |  | cknowledge bit, 72 settings from 103 to 335 kbit/s, every answer within 5 |
| `docs/submission_details.md:24` | 56 | not generated: no ledger entry |  |  103 to 335 kbit/s, every answer within 56 ns of the value from the cont |
| `docs/submission_details.md:25` | 0.51 | ledger mention (derived) | `fin_sdf_tap_fast_min_ns` | test_dly` pass in each corner, a tap is 0.51 to 1.25 ns over three corners |
| `docs/submission_details.md:25` | 1.25 | ledger mention (derived) | `fin_sdf_tap_slow_max_ns` | ` pass in each corner, a tap is 0.51 to 1.25 ns over three corners (mean p |
| `docs/submission_details.md:26` | 0.400 | not generated: no ledger entry |  | f_pb`): largest error between two edges 0.400 ns (fast), 0.584 ns (typical) |
| `docs/submission_details.md:26` | 0.584 | not generated: no ledger entry |  | rror between two edges 0.400 ns (fast), 0.584 ns (typical) and 1.220 ns (sl |
| `docs/submission_details.md:26` | 1.220 | not generated: no ledger entry |  | 0.400 ns (fast), 0.584 ns (typical) and 1.220 ns (slow; paired 1.040 ns), i |
| `docs/submission_details.md:26` | 1.040 | not generated: no ledger entry |  | ns (typical) and 1.220 ns (slow; paired 1.040 ns), inside TDJ1 3.5 ns and T |
| `docs/submission_details.md:26` | 3.5 | not generated: no ledger entry |  | ns (slow; paired 1.040 ns), inside TDJ1 3.5 ns and TDJ2 4 ns in all three |
| `docs/submission_details.md:26` | 4 | not generated: no ledger entry |  |  1.040 ns), inside TDJ1 3.5 ns and TDJ2 4 ns in all three corners; the  |
| `docs/submission_details.md:26` | 1.0 | not generated: no ledger entry |  | rners; the test's own, tighter bound is 1.0 ns, and in the slow corner on |
| `docs/submission_details.md:26` | 1.17 | not generated: no ledger entry |  | w corner one tap of the output lines is 1.17 to 1.29 ns ([evidence] (../evi |
| `docs/submission_details.md:26` | 1.29 | not generated: no ledger entry |  |  one tap of the output lines is 1.17 to 1.29 ns ([evidence] (../evidence/sd |
| `docs/submission_details.md:27` | 51475500121 | not generated: no ledger entry |  | e RTL in `src/`: the official flow (run 51475500121: precheck 10 of 10, gate-leve |
| `docs/submission_details.md:27` | 10 | not generated: no ledger entry |  | fficial flow (run 51475500121: precheck 10 of 10, gate-level test 19 of  |
| `docs/submission_details.md:27` | 10 | not generated: no ledger entry |  | l flow (run 51475500121: precheck 10 of 10, gate-level test 19 of 19, se |
| `docs/submission_details.md:27` | 19 | not generated: no ledger entry |  | 121: precheck 10 of 10, gate-level test 19 of 19, setup 1.634 ns slow, h |
| `docs/submission_details.md:27` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19, setup 1.634 ns slow, hold 0. |
| `docs/submission_details.md:27` | 1.634 | not generated: no ledger entry |  |  of 10, gate-level test 19 of 19, setup 1.634 ns slow, hold 0.078 ns fast,  |
| `docs/submission_details.md:27` | 0.078 | not generated: no ledger entry |  | est 19 of 19, setup 1.634 ns slow, hold 0.078 ns fast, [evidence] (../eviden |
| `docs/submission_details.md:27` | 1.674 | ledger mention (derived) | `fin_setup_ws_ns` | )), and locally its final layout (setup 1.674 ns slow, hold 0.079 ns fast,  |
| `docs/submission_details.md:27` | 0.079 | ledger mention (derived) | `fin_hold_ws_ns` | final layout (setup 1.674 ns slow, hold 0.079 ns fast, no timing violation, |
| `docs/submission_details.md:29` | 50 | not generated: no ledger entry |  | / 9 / The design runs on an FPGA at 50 MHz / board: the SRAM self te |
| `docs/submission_details.md:29` | 3 | not generated: no ledger entry |  | d: the SRAM self test and the bring-up, 3 of 3 rounds ([evidence] (../ev |
| `docs/submission_details.md:29` | 3 | not generated: no ledger entry |  | e SRAM self test and the bring-up, 3 of 3 rounds ([evidence] (../evidenc |
| `docs/submission_details.md:29` | 55 | not generated: no ledger entry |  | s, its hardware units found no error in 55 settings of eleven protocols  |
| `docs/submission_details.md:29` | 550 | not generated: no ledger entry |  | n eight-hour run of that list no row of 550 had an error ([evidence] (../e |
| `docs/submission_details.md:29` | 545 | not generated: no ledger entry |  | t two later measures on the test bench, 545 of 550); a PC found it as a U |
| `docs/submission_details.md:29` | 550 | not generated: no ledger entry |  | ater measures on the test bench, 545 of 550); a PC found it as a USB devi |
| `docs/submission_details.md:29` | 3 | not generated: no ledger entry |  |  550); a PC found it as a USB device in 3 of 3 runs ([evidence] (../evid |
| `docs/submission_details.md:29` | 3 | not generated: no ledger entry |  | ; a PC found it as a USB device in 3 of 3 runs ([evidence] (../evidence/ |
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
| `docs/submission_details.md:39` | 239 | marked | `sub_reg_runs` | / Last full regression / 239 runs, 1473 tests, 1435 pass,  |
| `docs/submission_details.md:39` | 1473 | marked | `sub_reg_tests` | / Last full regression / 239 runs, 1473 tests, 1435 pass, none fail,  |
| `docs/submission_details.md:39` | 1435 | marked | `sub_reg_pass` | full regression / 239 runs, 1473 tests, 1435 pass, none fail, 38 skipped,  |
| `docs/submission_details.md:39` | 38 | marked | `sub_reg_skip` | runs, 1473 tests, 1435 pass, none fail, 38 skipped, on the RTL in `src/` |
| `docs/submission_details.md:40` | 51475500121 | not generated: no ledger entry |  | 26)). The run described in the pages is 51475500121: precheck 10 of 10, gate-leve |
| `docs/submission_details.md:40` | 10 | not generated: no ledger entry |  | d in the pages is 51475500121: precheck 10 of 10, gate-level test 19 of  |
| `docs/submission_details.md:40` | 10 | not generated: no ledger entry |  | he pages is 51475500121: precheck 10 of 10, gate-level test 19 of 19, se |
| `docs/submission_details.md:40` | 19 | not generated: no ledger entry |  | 121: precheck 10 of 10, gate-level test 19 of 19, setup worst slack 1.63 |
| `docs/submission_details.md:40` | 19 | not generated: no ledger entry |  | recheck 10 of 10, gate-level test 19 of 19, setup worst slack 1.634 ns.  |
| `docs/submission_details.md:40` | 1.634 | not generated: no ledger entry |  | -level test 19 of 19, setup worst slack 1.634 ns. Its placed and routed net |
| `docs/submission_details.md:40` | 3.1 | not generated: no ledger entry |  | tlist was routed differently (LibreLane 3.1.0 against 3.1.0rc1; 46 of 260 |
| `docs/submission_details.md:40` | 3.1 | not generated: no ledger entry |  | ed differently (LibreLane 3.1.0 against 3.1.0rc1; 46 of 260 metrics diffe |
| `docs/submission_details.md:40` | 46 | not generated: no ledger entry |  | ntly (LibreLane 3.1.0 against 3.1.0rc1; 46 of 260 metrics differ besides |
| `docs/submission_details.md:40` | 260 | ledger mention (derived) | `ci_v4_metrics` | LibreLane 3.1.0 against 3.1.0rc1; 46 of 260 metrics differ besides the 10 |
| `docs/submission_details.md:40` | 10 | ledger mention (derived) | `ci_v4_metrics_time` | 1; 46 of 260 metrics differ besides the 10 run times, no violation count |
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
| `docs/submission_details.md:53` | 1 | not generated: no ledger entry |  | efae78`; registered verdict: PASS under 1, 2', 3 and 4 by judge (b) of  |
| `docs/submission_details.md:53` | 2 | not generated: no ledger entry |  | e78`; registered verdict: PASS under 1, 2', 3 and 4 by judge (b) of add |
| `docs/submission_details.md:53` | 3 | not generated: no ledger entry |  | ; registered verdict: PASS under 1, 2', 3 and 4 by judge (b) of addendu |
| `docs/submission_details.md:53` | 4 | not generated: no ledger entry |  | stered verdict: PASS under 1, 2', 3 and 4 by judge (b) of addendum ADD1 |
| `docs/submission_details.md:53` | 238 | not generated: no ledger entry |  | nter of the result files ALL EQUAL; the 238 runs of the `test_all` plan a |
| `docs/submission_details.md:53` | 51777783606 | not generated: no ledger entry |  | , every test with the same result: [run 51777783606] (../evidence/ci_test_all_5177 |
| `docs/submission_details.md:54` | 77 | marked | `sub_formal_mutants` |  / on the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in  |
| `docs/submission_details.md:54` | 77 | marked | `sub_formal_planted` | the RTL in `src/`, eight scripts, 77 of 77 planted bugs caught in the sc |
| `docs/submission_details.md:54` | 44 | marked | `sub_formal_coreiso_clocks` | ation, is bounded: no counterexample in 44 clocks; its six planted bugs  |
| `docs/submission_details.md:54` | 13 | not generated: no ledger entry |  | rate run. Hart isolation within a core (13 of 13 planted bugs) and the l |
| `docs/submission_details.md:54` | 13 | not generated: no ledger entry |  | un. Hart isolation within a core (13 of 13 planted bugs) and the launche |
| `docs/submission_details.md:54` | 20 | not generated: no ledger entry |  | formal_iso_pel_v4_20261224)). The other 20 scripts of `formal/` were run |
| `docs/submission_details.md:54` | 17 | not generated: no ledger entry |  | der one registration and its additions: 17 pass as whole scripts; su, su |
| `docs/submission_details.md:55` | 3.1 | not generated: no ledger entry |  | ci_v4_51475500121)). Locally (LibreLane 3.1.0rc1 and the PDK of the offic |
| `docs/submission_details.md:55` | 19 | not generated: no ledger entry |  | _20261223)), the gate-level test passes 19 of 19 and timing is met in th |
| `docs/submission_details.md:55` | 19 | not generated: no ledger entry |  | 223)), the gate-level test passes 19 of 19 and timing is met in three co |
| `docs/submission_details.md:56` | 72 | not generated: no ledger entry |  |  against its built-in I2C controller at 72 SCL rates (`I2C_WINDOW_JUDGE  |
| `docs/submission_details.md:56` | 72 | not generated: no ledger entry |  | gainst an STM32G474's I2C controller at 72 settings (bit `c16c4d8b`, `I2 |
| `docs/submission_details.md:56` | 55 | not generated: no ledger entry |  | st the hardware units of the STM32G474, 55 settings without an error and |
| `docs/submission_details.md:56` | 22 | not generated: no ledger entry |  | 2G474, 55 settings without an error and 22 controls (bit `c16c4d8b`, one |
| `docs/submission_details.md:56` | 8.7 | not generated: no ledger entry |  | ry.md)), and the same list ten times in 8.7 hours, 550 rows without an er |
| `docs/submission_details.md:56` | 550 | not generated: no ledger entry |  | d the same list ten times in 8.7 hours, 550 rows without an error (`SOAK_ |
| `docs/submission_details.md:56` | 545 | not generated: no ledger entry |  | 474_soak_c16c4d8b_20261226/summary.md): 545 of 550); SWO and I2S sent by  |
| `docs/submission_details.md:56` | 550 | not generated: no ledger entry |  | k_c16c4d8b_20261226/summary.md): 545 of 550); SWO and I2S sent by the tra |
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
| `docs/submission_details.md:56` | 2 | not generated: no ledger entry |  | ead8296`): the new-function rows passed 2 of 2 runs ([what changed] (ver |
| `docs/submission_details.md:56` | 2 | not generated: no ledger entry |  | 96`): the new-function rows passed 2 of 2 runs ([what changed] (verifica |
| `docs/submission_details.md:56` | 132 | not generated: no ledger entry |  | -changed-after-results-were-seen)); all 132 replay rows pass, one of them |
| `docs/submission_details.md:56` | 52 | not generated: no ledger entry |  |  them in a run of its own; eight hours, 52 cycles, `SOAK_END PASS`, no e |
| `docs/submission_details.md:56` | 8 | not generated: no ledger entry |  | oard_v4_8ead8296_20261223/summary.md), [8 hours] (../evidence/board_soak |
| `docs/submission_details.md:57` | 16 | not generated: no ledger entry |  | / Last checks / the 16 checks that the version befor |
| `docs/revisions.md:122` | 151 | marked | `int8_reg2_runs` | es (one copy of `8135119`, 2026-11-22): 151 runs, 864 tests, 846 pass, no |
| `docs/revisions.md:122` | 864 | marked | `int8_reg2_tests` | py of `8135119`, 2026-11-22): 151 runs, 864 tests, 846 pass, none fail, 1 |
| `docs/revisions.md:122` | 846 | marked | `int8_reg2_pass` | 119`, 2026-11-22): 151 runs, 864 tests, 846 pass, none fail, 18 skipped ( |
| `docs/revisions.md:122` | 18 | marked | `int8_reg2_skip` | 1 runs, 864 tests, 846 pass, none fail, 18 skipped (6 need a netlist wit |
| `docs/revisions.md:122` | 6 | not generated: no ledger entry |  | tests, 846 pass, none fail, 18 skipped (6 need a netlist with SDF, 12 a |
| `docs/revisions.md:122` | 12 | not generated: no ledger entry |  |  18 skipped (6 need a netlist with SDF, 12 are the halves of the two `te |
| `docs/revisions.md:122` | 23 | not generated: no ledger entry |  | bist` model runs), the shift unit's own 23 tests (`test_su`, `test_su_ch |
| `docs/revisions.md:122` | 146 | ledger mention (derived) | `int8_reg_runs` | in flow settings of `src/config.json`): 146 runs, 840 tests, 824 pass, no |
| `docs/revisions.md:122` | 840 | ledger mention (derived) | `int8_reg_tests` | ttings of `src/config.json`): 146 runs, 840 tests, 824 pass, none fail, 1 |
| `docs/revisions.md:122` | 824 | not generated: no ledger entry |  | src/config.json`): 146 runs, 840 tests, 824 pass, none fail, 16 skipped ( |
| `docs/revisions.md:122` | 16 | not generated: no ledger entry |  | 6 runs, 840 tests, 824 pass, none fail, 16 skipped ([evidence] (../eviden |
| `docs/revisions.md:122` | 143 | not generated: no ledger entry |  | and host files are those of that tree): 143 runs (142 modules; `test_mbis |
| `docs/revisions.md:122` | 142 | ledger mention (derived) | `regc74b_modules` | iles are those of that tree): 143 runs (142 modules; `test_mbist` runs tw |
| `docs/revisions.md:122` | 815 | ledger mention (derived) | `regc74b_tests` | (142 modules; `test_mbist` runs twice), 815 tests, 799 pass, none fail, 1 |
| `docs/revisions.md:122` | 799 | ledger mention (derived) | `regc74b_pass` | s; `test_mbist` runs twice), 815 tests, 799 pass, none fail, 16 skipped ( |
| `docs/revisions.md:122` | 16 | ledger mention (derived) | `regc74b_skip` | twice), 815 tests, 799 pass, none fail, 16 skipped (6 need a netlist wit |
| `docs/revisions.md:122` | 6 | not generated: no ledger entry |  | tests, 799 pass, none fail, 16 skipped (6 need a netlist with SDF; 10 a |
| `docs/revisions.md:122` | 10 | not generated: no ledger entry |  |  16 skipped (6 need a netlist with SDF; 10 are the halves of the two `te |
| `docs/revisions.md:122` | 141 | not generated: no ledger entry |  | module of the tree of `1ace5f4` passes: 141 runs (140 modules; `test_mbis |
| `docs/revisions.md:122` | 140 | ledger mention (derived) | `regarea_modules` | the tree of `1ace5f4` passes: 141 runs (140 modules; `test_mbist` runs tw |
| `docs/revisions.md:122` | 804 | ledger mention (derived) | `regarea_tests` | (140 modules; `test_mbist` runs twice), 804 tests, 789 pass, none fail, 1 |
| `docs/revisions.md:122` | 789 | ledger mention (derived) | `regarea_pass` | s; `test_mbist` runs twice), 804 tests, 789 pass, none fail, 15 skipped ( |
| `docs/revisions.md:122` | 15 | ledger mention (derived) | `regarea_skip` | twice), 804 tests, 789 pass, none fail, 15 skipped ([evidence] (../eviden |
| `docs/revisions.md:122` | 43 | ledger mention (derived) | `regareach_tests` | it pass again on the tree of `ab7b7a0`: 43 tests, 41 pass, none fail, 2  |
| `docs/revisions.md:122` | 41 | ledger mention (derived) | `regareach_pass` | ain on the tree of `ab7b7a0`: 43 tests, 41 pass, none fail, 2 skipped, a |
| `docs/revisions.md:122` | 2 | not generated: no ledger entry |  | ab7b7a0`: 43 tests, 41 pass, none fail, 2 skipped, and the three CAN co |
| `docs/revisions.md:122` | 19 | not generated: no ledger entry |  | and the three CAN control scripts catch 19 of 19 ([evidence] (../evidence |
| `docs/revisions.md:122` | 19 | not generated: no ledger entry |  | e three CAN control scripts catch 19 of 19 ([evidence] (../evidence/regre |
| `docs/revisions.md:122` | 1 | not generated: no ledger entry |  | usb_fs_unit`, added after both, passes (1 of 1).<br>Its changed modules |
| `docs/revisions.md:122` | 1 | not generated: no ledger entry |  | s_unit`, added after both, passes (1 of 1).<br>Its changed modules' con |
| `docs/revisions.md:122` | 141 | ledger mention (derived) | `regd66_runs` | d66, the RTL before the area reduction: 141 runs (140 modules; `test_mbis |
| `docs/revisions.md:122` | 140 | ledger mention (derived) | `regd66_modules` | TL before the area reduction: 141 runs (140 modules; `test_mbist` runs tw |
| `docs/revisions.md:122` | 804 | ledger mention (derived) | `regd66_tests` | bist` runs twice, once per SRAM model), 804 tests, 789 pass, none fail, 1 |
| `docs/revisions.md:122` | 789 | ledger mention (derived) | `regd66_pass` | twice, once per SRAM model), 804 tests, 789 pass, none fail, 15 skipped ( |
| `docs/revisions.md:122` | 15 | ledger mention (derived) | `regd66_skip` | model), 804 tests, 789 pass, none fail, 15 skipped (5 need a netlist wit |
| `docs/revisions.md:122` | 5 | not generated: no ledger entry |  | tests, 789 pass, none fail, 15 skipped (5 need a netlist with SDF; 10 a |
| `docs/revisions.md:122` | 10 | not generated: no ledger entry |  |  15 skipped (5 need a netlist with SDF; 10 are the halves of the two `te |
| `docs/revisions.md:122` | 130 | ledger mention (derived) | `regi5d_modules` | ../evidence/regression_d66_4c72459))<br>130 modules, 715 tests, all pass, |
| `docs/revisions.md:122` | 715 | ledger mention (derived) | `regi5d_tests` | egression_d66_4c72459))<br>130 modules, 715 tests, all pass, on the RTL w |
| `docs/revisions.md:122` | 44 | not generated: no ledger entry |  |  pass, on the RTL with the delay lines (44 taps) ### Formal **`333edc3 |
| `docs/revisions.md:126` | 13 | marked | `int6_iso_caught` |  USB line unit and the shift unit, with 13, 36, 13 and 9 planted bugs ca |
| `docs/revisions.md:126` | 36 | marked | `int6_por_caught` |  line unit and the shift unit, with 13, 36, 13 and 9 planted bugs caught |
| `docs/revisions.md:126` | 13 | marked | `int6_usb_caught` | e unit and the shift unit, with 13, 36, 13 and 9 planted bugs caught; th |
| `docs/revisions.md:126` | 9 | marked | `int8_su_caught` | and the shift unit, with 13, 36, 13 and 9 planted bugs caught; the laun |
| `docs/revisions.md:126` | 43 | marked | `int8_coreiso_clocks` | unit).<br>Bounded only: core isolation (43 clocks from reset) and the sh |
| `docs/revisions.md:126` | 9 | not generated: no ledger entry |  |  core isolation check run deeper with a 9-hour limit stopped with no co |
| `docs/revisions.md:126` | 46 | marked | `int8_coreiso_deep_clocks` | limit stopped with no counterexample at 46 clocks from reset (frame 44 a |
| `docs/revisions.md:126` | 44 | not generated: no ledger entry |  | rexample at 46 clocks from reset (frame 44 alone took 22,176 s); that ru |
| `docs/revisions.md:126` | 22,176 | ledger mention (derived) | `int8_coreiso_deep_frame44_s` |  clocks from reset (frame 44 alone took 22,176 s); that run has no reachabil |
| `docs/revisions.md:126` | 169 | marked | `int8_formal_planted_caught` | ts-on-the-src-of-this-tree)).<br>Of the 169 planted bugs the fifteen scri |
| `docs/revisions.md:126` | 153 | marked | `reset_traced_total` | planted bugs the fifteen scripts catch, 153 have a trace from reset; the  |
| `docs/revisions.md:126` | 16 | marked | `reset_retrace_none` |  153 have a trace from reset; the other 16 fail in the induction step on |
| `docs/revisions.md:130` | 44564070634 | marked | `int8_off_run_id` | l Tiny Tapeout flow: GitHub Actions run 44564070634 on branch `ci/int8-su-tdr` (` |
| `docs/revisions.md:130` | 10 | marked | `int8_off_precheck` | u-tdr` (`f9e3f8a`): GDS built, precheck 10 of 10 (the KLayout SG13CMOS5L |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  |  (`f9e3f8a`): GDS built, precheck 10 of 10 (the KLayout SG13CMOS5L DRC a |
| `docs/revisions.md:130` | 19 | marked | `int8_off_gl_pass` | CMOS5L DRC among them), gate-level test 19 of 19 ([evidence] (../evidence |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  |  DRC among them), gate-level test 19 of 19 ([evidence] (../evidence/offic |
| `docs/revisions.md:130` | 2.020 | marked | `int8_tdr_setup_ns` | d violation in the three corners (setup 2.020 ns slow, hold 0.037 ns fast)  |
| `docs/revisions.md:130` | 0.037 | marked | `int8_tdr_hold_ns` | hree corners (setup 2.020 ns slow, hold 0.037 ns fast) and passes the gate- |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | ns fast) and passes the gate-level test 19 of 19 and the local precheck  |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | t) and passes the gate-level test 19 of 19 and the local precheck 10 of  |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | el test 19 of 19 and the local precheck 10 of 10; its netlist (MD5 `6110 |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | t 19 of 19 and the local precheck 10 of 10; its netlist (MD5 `6110106c`) |
| `docs/revisions.md:130` | 0.10 | not generated: no ledger entry |  |  the XSim timing check of hold with the 0.10 ns margin and the gate-level  |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | evel tests with the SDF of each corner (19 of 19, fine USB edges include |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | ests with the SDF of each corner (19 of 19, fine USB edges included) ([e |
| `docs/revisions.md:130` | 0.716 | not generated: no ledger entry |  | r, `A_BIST_DIN[7]` of the capture SRAM (0.716 ns) and of core 1's program S |
| `docs/revisions.md:130` | 1 | not generated: no ledger entry |  | the capture SRAM (0.716 ns) and of core 1's program SRAM (0.597 ns) aga |
| `docs/revisions.md:130` | 0.597 | not generated: no ledger entry |  | 0.716 ns) and of core 1's program SRAM (0.597 ns) against 0.595 ns; the mac |
| `docs/revisions.md:130` | 0.595 | not generated: no ledger entry |  | ore 1's program SRAM (0.597 ns) against 0.595 ns; the macro reads these pin |
| `docs/revisions.md:130` | 1 | not generated: no ledger entry |  | s `A_BIST_DIN` only when `A_BIST_EN` is 1 (`DIN_MUX = (A_BIST_EN==1'b1) |
| `docs/revisions.md:130` | 79 | not generated: no ledger entry |  | T_EN==1'b1) ? A_BIST_DIN : A_DIN`, line 79 of `macro/RM_IHPSG13_1P_1024x |
| `docs/revisions.md:130` | 0 | not generated: no ledger entry |  | avioral_bm_bist.v`), and `A_BIST_EN` is 0 from reset (`src/pe_mbist.v`) |
| `docs/revisions.md:130` | 1 | not generated: no ledger entry |  |  is 0 from reset (`src/pe_mbist.v`) and 1 only during a self test the h |
| `docs/revisions.md:130` | 7.3 | ledger mention (derived) | `hg_bist_din7_setup_prog1_ns` | write through them has a setup slack of 7.3 and 7.5 ns in the slow corner |
| `docs/revisions.md:130` | 7.5 | ledger mention (derived) | `hg_bist_din7_setup_capmem_ns` | rough them has a setup slack of 7.3 and 7.5 ns in the slow corner (`u_pro |
| `docs/revisions.md:130` | 0.716 | not generated: no ledger entry |  | t)), far more than the extra delay of a 0.716 ns slew. The slew is outside  |
| `docs/revisions.md:130` | 0.595 | not generated: no ledger entry |  | e range the macro is characterized for (0.595 ns), so its delay there is ex |
| `docs/revisions.md:130` | 7 | not generated: no ledger entry |  | e remaining risk is a wrong FAIL of bit 7 in a self test of `u_capmem`  |
| `docs/revisions.md:130` | 61.16 | not generated: no ledger entry |  | ormal operation.<br>Item 6 is Metal3 at 61.16 % and 60.13 % after two repai |
| `docs/revisions.md:130` | 60.13 | not generated: no ledger entry |  | ion.<br>Item 6 is Metal3 at 61.16 % and 60.13 % after two repair steps, abo |
| `docs/revisions.md:130` | 60 | not generated: no ledger entry |  | .13 % after two repair steps, above the 60 % the project set for itself  |
| `docs/revisions.md:130` | 1 | not generated: no ledger entry |  |  set for itself on 2026-11-14 (overflow 1 in one step, 0 in the last).< |
| `docs/revisions.md:130` | 0 | not generated: no ledger entry |  |  on 2026-11-14 (overflow 1 in one step, 0 in the last).<br>Item 6 is an |
| `docs/revisions.md:130` | 0 | ledger mention (derived) | `hg_tdr_route_drc_errors` | bal routing: detailed routing ends with 0 DRC errors and LVS with 0 err |
| `docs/revisions.md:130` | 0 | ledger mention (derived) | `hg_tdr_lvs_errors` | ing ends with 0 DRC errors and LVS with 0 errors ([final metrics] (../ev |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | txt)), and the official precheck passes 10 of 10 (the KLayout DRC among  |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  |  and the official precheck passes 10 of 10 (the KLayout DRC among them); |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | VERFLOW 0`) removes the slew and leaves 10 DRC errors in detailed routin |
| `docs/revisions.md:130` | 0.004 | not generated: no ledger entry |  | carus could not place one wire delay of 0.004 ns, from a buffer to the outp |
| `docs/revisions.md:130` | 44417614871 | not generated: no ledger entry |  | l Tiny Tapeout flow, GitHub Actions run 44417614871 on branch `ci/area-decl` (`d2 |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | -action@ttihp27a`): GDS built, precheck 10 of 10 (the KLayout SG13CMOS5L |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | n@ttihp27a`): GDS built, precheck 10 of 10 (the KLayout SG13CMOS5L DRC a |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | CMOS5L DRC among them), gate-level test 19 of 19 ([evidence] (../evidence |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  |  DRC among them), gate-level test 19 of 19 ([evidence] (../evidence/offic |
| `docs/revisions.md:130` | 9 | not generated: no ledger entry |  | n local run passes `tools/hard_gate.py` 9 of 9, the gate-level test 19  |
| `docs/revisions.md:130` | 9 | not generated: no ledger entry |  | al run passes `tools/hard_gate.py` 9 of 9, the gate-level test 19 of 19 |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | rd_gate.py` 9 of 9, the gate-level test 19 of 19 and the local precheck  |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | e.py` 9 of 9, the gate-level test 19 of 19 and the local precheck 10 of  |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | el test 19 of 19 and the local precheck 10 of 10 ([evidence] (../evidence |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | t 19 of 19 and the local precheck 10 of 10 ([evidence] (../evidence/physi |
| `docs/revisions.md:130` | 284 | not generated: no ledger entry |  | ction, `2ad37f2`: the RTL of `a4861cf` (284 fewer flip-flops than F5t-d66 |
| `docs/revisions.md:130` | 3,480 | not generated: no ledger entry |  | cf` (284 fewer flip-flops than F5t-d66, 3,480; buffered SRAM control and ad |
| `docs/revisions.md:130` | 13 | not generated: no ledger entry |  | ance that uses their nets, which Icarus 13, the version of the official  |
| `docs/revisions.md:130` | 17,491 | not generated: no ledger entry |  | the same (yosys equivalence of the two, 17,491 of 17,491 `$equiv` proved; th |
| `docs/revisions.md:130` | 17,491 | not generated: no ledger entry |  | yosys equivalence of the two, 17,491 of 17,491 `$equiv` proved; the synthesi |
| `docs/revisions.md:130` | 3.1 | not generated: no ledger entry |  | ore that change.<br>Its local LibreLane 3.1.0.dev4 run of 2026-11-18 pass |
| `docs/revisions.md:130` | 2.018 | not generated: no ledger entry |  | .py`: no setup or hold violation (setup 2.018 ns slow, hold 0.047 ns fast), |
| `docs/revisions.md:130` | 0.047 | not generated: no ledger entry |  | ld violation (setup 2.018 ns slow, hold 0.047 ns fast), no max slew or capa |
| `docs/revisions.md:130` | 51.26 | not generated: no ledger entry |  | global routing without overflow (Metal3 51.26 %); standard cells 456,835 um |
| `docs/revisions.md:130` | 456,835 | not generated: no ledger entry |  | erflow (Metal3 51.26 %); standard cells 456,835 um2, 9.0 % less than F5t-d66  |
| `docs/revisions.md:130` | 9.0 | not generated: no ledger entry |  | 3 51.26 %); standard cells 456,835 um2, 9.0 % less than F5t-d66 (502,079) |
| `docs/revisions.md:130` | 502,079 | not generated: no ledger entry |  | s 456,835 um2, 9.0 % less than F5t-d66 (502,079), utilization 62.3 %; gate-le |
| `docs/revisions.md:130` | 62.3 | not generated: no ledger entry |  | ess than F5t-d66 (502,079), utilization 62.3 %; gate-level test 19 of 19.< |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | 9), utilization 62.3 %; gate-level test 19 of 19.<br>Its netlist (MD5 `a |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | ilization 62.3 %; gate-level test 19 of 19.<br>Its netlist (MD5 `a816f7a |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | h the SDF of each of the three corners (19 of 19, fine USB edges include |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | SDF of each of the three corners (19 of 19, fine USB edges included) and |
| `docs/revisions.md:130` | 0.10 | not generated: no ledger entry |  |  the XSim timing check of hold with the 0.10 ns margin of signoff (no viol |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | f (no violation) (local, 2026-11-18 and 19).<br>`2ad37f2`, superseded by |
| `docs/revisions.md:130` | 44310801964 | not generated: no ledger entry |  | ny Tapeout flow too: GitHub Actions run 44310801964 on branch `ci/area-2ad37f2` ( |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | 7a`) built the GDS, passed the precheck 10 of 10 (the KLayout SG13CMOS5L |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | uilt the GDS, passed the precheck 10 of 10 (the KLayout SG13CMOS5L DRC a |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | 2_44310801964)) and the gate-level test 19 of 19; `541256c` is an earlie |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | 0801964)) and the gate-level test 19 of 19; `541256c` is an earlier comm |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | netlist `2ad37f2` passes `test/test.py` 19 of 19 and the fine USB edges  |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | t `2ad37f2` passes `test/test.py` 19 of 19 and the fine USB edges in eac |
| `docs/revisions.md:130` | 5 | not generated: no ledger entry |  |  in each corner, and `test/test_sdf.py` 5 of 5, its SRAM read delays wi |
| `docs/revisions.md:130` | 5 | not generated: no ledger entry |  | ach corner, and `test/test_sdf.py` 5 of 5, its SRAM read delays within  |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | py` 5 of 5, its SRAM read delays within 10 ps of the SDF. The SDF runs o |
| `docs/revisions.md:130` | 1.0 | not generated: no ledger entry |  | 6 give some SRAM macros their read data 1.0 ns after the clock, the simul |
| `docs/revisions.md:130` | 2.3 | not generated: no ledger entry |  | default, instead of the SDF delay (fast 2.3, typ 3.8, slow 6.3 ns), so th |
| `docs/revisions.md:130` | 3.8 | not generated: no ledger entry |  | instead of the SDF delay (fast 2.3, typ 3.8, slow 6.3 ns), so they are op |
| `docs/revisions.md:130` | 6.3 | not generated: no ledger entry |  |  the SDF delay (fast 2.3, typ 3.8, slow 6.3 ns), so they are optimistic o |
| `docs/revisions.md:130` | 44219377734 | not generated: no ledger entry |  | l Tiny Tapeout flow: GitHub Actions run 44219377734 on branch `ci/f5t-d66` (`834e |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | 7a`) built the GDS, passed the precheck 10 of 10 (the KLayout SG13CMOS5L |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | uilt the GDS, passed the precheck 10 of 10 (the KLayout SG13CMOS5L DRC a |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | DRC among them) and the gate-level test 19 of 19.<br>The local LibreLane |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | ong them) and the gate-level test 19 of 19.<br>The local LibreLane 3.1.0 |
| `docs/revisions.md:130` | 3.1 | not generated: no ledger entry |  | l test 19 of 19.<br>The local LibreLane 3.1.0.dev4 run of the same commit |
| `docs/revisions.md:130` | 1.330 | not generated: no ledger entry |  | tup or hold violation in signoff (setup 1.330 ns slow, hold 0.046 ns fast), |
| `docs/revisions.md:130` | 0.046 | not generated: no ledger entry |  | n in signoff (setup 1.330 ns slow, hold 0.046 ns fast), LVS without a diffe |
| `docs/revisions.md:130` | 59.5 | not generated: no ledger entry |  | global routing without overflow (Metal3 59.5 %); six SRAM input pins are o |
| `docs/revisions.md:130` | 0.149 | not generated: no ledger entry |  |  in the slow and typical corners (worst 0.149 ns).<br>Its netlist is proved |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | h the SDF of each of the three corners (19 of 19, fine USB edges include |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | SDF of each of the three corners (19 of 19, fine USB edges included) and |
| `docs/revisions.md:130` | 0.10 | not generated: no ledger entry |  |  the XSim timing check of hold with the 0.10 ns margin of signoff (no viol |
| `docs/revisions.md:130` | 0.867 | not generated: no ledger entry |  | e violation in the three corners (setup 0.867 ns slow, hold 0.074 ns fast), |
| `docs/revisions.md:130` | 0.074 | not generated: no ledger entry |  | hree corners (setup 0.867 ns slow, hold 0.074 ns fast), utilization 65.9 %, |
| `docs/revisions.md:130` | 65.9 | not generated: no ledger entry |  |  slow, hold 0.074 ns fast), utilization 65.9 %, gate-level 19 of 19, Tiny  |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | s fast), utilization 65.9 %, gate-level 19 of 19, Tiny Tapeout precheck  |
| `docs/revisions.md:130` | 19 | not generated: no ledger entry |  | ), utilization 65.9 %, gate-level 19 of 19, Tiny Tapeout precheck 10 of  |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | e-level 19 of 19, Tiny Tapeout precheck 10 of 10 (local, dev4 PDK 89d42e |
| `docs/revisions.md:130` | 10 | not generated: no ledger entry |  | l 19 of 19, Tiny Tapeout precheck 10 of 10 (local, dev4 PDK 89d42ee6, yo |
| `docs/revisions.md:130` | 0.63 | not generated: no ledger entry |  | (local, dev4 PDK 89d42ee6, yowasp-yosys 0.63, KLayout 0.30.8: no SG13CMOS5 |
| `docs/revisions.md:130` | 0.30 | not generated: no ledger entry |  | DK 89d42ee6, yowasp-yosys 0.63, KLayout 0.30.8: no SG13CMOS5L DRC item); 6 |
| `docs/revisions.md:130` | 6 | not generated: no ledger entry |  | Layout 0.30.8: no SG13CMOS5L DRC item); 6 GRT-0273 warnings and a globa |
| `docs/revisions.md:130` | 23 | not generated: no ledger entry |  | rnings and a global routing overflow of 23<br>Run H5 (46 taps, fine USB  |
| `docs/revisions.md:130` | 46 | not generated: no ledger entry |  | lobal routing overflow of 23<br>Run H5 (46 taps, fine USB edges): preche |
| `docs/revisions.md:130` | 0.287 | ledger mention (derived) | `h5_setup_ws_ns` | fine USB edges): precheck passed, setup 0.287 ns, hold 0.080 ns, netlist pr |
| `docs/revisions.md:130` | 0.080 | ledger mention (derived) | `h5_hold_ws_ns` | : precheck passed, setup 0.287 ns, hold 0.080 ns, netlist proved equivalent |
| `docs/revisions.md:134` | 15 | not generated: no ledger entry |  | dc3a` also by the shift unit): bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRA |
| `docs/revisions.md:134` | 0 | not generated: no ledger entry |  | o by the shift unit): bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRAM self t |
| `docs/revisions.md:134` | 1 | not generated: no ledger entry |  |  shift unit): bring-up 15 PASS, 0 FAIL, 1 SKIP, the SRAM self test 10 o |
| `docs/revisions.md:134` | 10 | not generated: no ledger entry |  | ASS, 0 FAIL, 1 SKIP, the SRAM self test 10 of 10, and USB, CAN, 10BASE-T |
| `docs/revisions.md:134` | 10 | not generated: no ledger entry |  |  FAIL, 1 SKIP, the SRAM self test 10 of 10, and USB, CAN, 10BASE-T trans |
| `docs/revisions.md:134` | 12.5 | not generated: no ledger entry |  | c3de`): the shift unit as SPI master at 12.5 MHz, mode 3, against an STM32 |
| `docs/revisions.md:134` | 3 | not generated: no ledger entry |  | ft unit as SPI master at 12.5 MHz, mode 3, against an STM32G474, MOSI 3 |
| `docs/revisions.md:134` | 30 | not generated: no ledger entry |  | MHz, mode 3, against an STM32G474, MOSI 30 of 30 transfers of 32 bytes a |
| `docs/revisions.md:134` | 30 | not generated: no ledger entry |  | ode 3, against an STM32G474, MOSI 30 of 30 transfers of 32 bytes and MIS |
| `docs/revisions.md:134` | 32 | not generated: no ledger entry |  | n STM32G474, MOSI 30 of 30 transfers of 32 bytes and MISO 10 of 10 at sa |
| `docs/revisions.md:134` | 10 | not generated: no ledger entry |  | 30 of 30 transfers of 32 bytes and MISO 10 of 10 at sample delays 1 and  |
| `docs/revisions.md:134` | 10 | not generated: no ledger entry |  | 30 transfers of 32 bytes and MISO 10 of 10 at sample delays 1 and 2, the |
| `docs/revisions.md:134` | 1 | not generated: no ledger entry |  | ytes and MISO 10 of 10 at sample delays 1 and 2, then for 24 hours with |
| `docs/revisions.md:134` | 2 | not generated: no ledger entry |  | nd MISO 10 of 10 at sample delays 1 and 2, then for 24 hours with the G |
| `docs/revisions.md:134` | 24 | not generated: no ledger entry |  | f 10 at sample delays 1 and 2, then for 24 hours with the G474 as a slav |
| `docs/revisions.md:134` | 20 | not generated: no ledger entry |  | e chip's CS as the G474's hardware NSS (20 of 20 with CS, `ff` 10 of 10  |
| `docs/revisions.md:134` | 20 | not generated: no ledger entry |  | 's CS as the G474's hardware NSS (20 of 20 with CS, `ff` 10 of 10 withou |
| `docs/revisions.md:134` | 10 | not generated: no ledger entry |  | 's hardware NSS (20 of 20 with CS, `ff` 10 of 10 without), and as SPI de |
| `docs/revisions.md:134` | 10 | not generated: no ledger entry |  | dware NSS (20 of 20 with CS, `ff` 10 of 10 without), and as SPI device a |
| `docs/revisions.md:134` | 9 | not generated: no ledger entry |  | 10 of 10 without), and as SPI device at 9 MHz (260 of 260 with the G474 |
| `docs/revisions.md:134` | 260 | marked | `su_spi_device_med_9mhz_right` | 0 without), and as SPI device at 9 MHz (260 of 260 with the G474's pins a |
| `docs/revisions.md:134` | 260 | not generated: no ledger entry |  | ut), and as SPI device at 9 MHz (260 of 260 with the G474's pins at mediu |
| `docs/revisions.md:134` | 250 | not generated: no ledger entry |  | `usb_dev.pe`) and CAN with the KD240 at 250 and 500 kbit/s, the chip's 4  |
| `docs/revisions.md:134` | 500 | not generated: no ledger entry |  | .pe`) and CAN with the KD240 at 250 and 500 kbit/s, the chip's 4 frames a |
| `docs/revisions.md:134` | 4 | marked | `sub_can500_kd_rx` | KD240 at 250 and 500 kbit/s, the chip's 4 frames acked and received, th |
| `docs/revisions.md:134` | 3 | marked | `sub_can500_chip_rx` |  frames acked and received, the KD240's 3 of 3 received, no error; SWD, |
| `docs/revisions.md:134` | 3 | not generated: no ledger entry |  | es acked and received, the KD240's 3 of 3 received, no error; SWD, the  |
| `docs/revisions.md:134` | 20 | marked | `sub_swd_dpidr_pass` |  reading an STM32G474 (DPIDR 0x2BA01477 20 of 20, CPUID and DBGMCU_IDCOD |
| `docs/revisions.md:134` | 20 | not generated: no ledger entry |  | ng an STM32G474 (DPIDR 0x2BA01477 20 of 20, CPUID and DBGMCU_IDCODE thro |
| `docs/revisions.md:134` | 20 | marked | `sub_eth_run2_captured` | 10BASE-T transmit to a PC network card (20 of 20 frames captured with th |
| `docs/revisions.md:134` | 20 | not generated: no ledger entry |  | -T transmit to a PC network card (20 of 20 frames captured with the link |
| `docs/revisions.md:134` | 19 | not generated: no ledger entry |  | WD against real devices (2026-11-18 and 19).<br>One-core RTL: self test, |
| `docs/revisions.md:134` | 279 | marked | `board_int3_pass` | 18 and 19).<br>One-core RTL: self test, 279 passes, 0 fails; older RTL: 8 |
| `docs/revisions.md:134` | 0 | not generated: no ledger entry |  | br>One-core RTL: self test, 279 passes, 0 fails; older RTL: 8 hours, 1, |
| `docs/revisions.md:134` | 8 | not generated: no ledger entry |  | f test, 279 passes, 0 fails; older RTL: 8 hours, 1,252,406 passes, 0 fa |
| `docs/revisions.md:134` | 1,252,406 | marked | `soak_1110e_pass_last_sample` | 79 passes, 0 fails; older RTL: 8 hours, 1,252,406 passes, 0 fails, and the laun |
| `docs/revisions.md:134` | 0 | not generated: no ledger entry |  | ; older RTL: 8 hours, 1,252,406 passes, 0 fails, and the launcher sweep |
| `docs/revisions.md:144` | 11.0 | not generated: no ledger entry |  | hanged since `f08b33c`), Icarus Verilog 11.0, cocotb 2.0.1. Every cocotb t |
| `docs/revisions.md:144` | 2.0 | not generated: no ledger entry |  | `f08b33c`), Icarus Verilog 11.0, cocotb 2.0.1. Every cocotb test below pa |
| `docs/revisions.md:144` | 15 | not generated: no ledger entry |  | that one test on a shared machine (load 15 to 25); decoding all cases, t |
| `docs/revisions.md:144` | 25 | not generated: no ledger entry |  | ne test on a shared machine (load 15 to 25); decoding all cases, the boa |
| `docs/revisions.md:144` | 16 | not generated: no ledger entry |  | he board captures and the controls took 16 s more. / Case / cocotb test |
| `docs/revisions.md:148` | 9 | not generated: no ledger entry |  | uart` with the format of each segment / 9 formats (8N1 500 k, 8E1, 8O2, |
| `docs/revisions.md:148` | 500 | not generated: no ledger entry |  | format of each segment / 9 formats (8N1 500 k, 8E1, 8O2, 7E1, 7O2, 6N2, 6 |
| `docs/revisions.md:148` | 83.3 | not generated: no ledger entry |  |  8E1, 8O2, 7E1, 7O2, 6N2, 6E1, 5O1, 5N2 83.3 k): 36 bytes the chip sent on |
| `docs/revisions.md:148` | 36 | not generated: no ledger entry |  | , 7E1, 7O2, 6N2, 6E1, 5O1, 5N2 83.3 k): 36 bytes the chip sent on P0, 27 |
| `docs/revisions.md:148` | 27 | not generated: no ledger entry |  |  83.3 k): 36 bytes the chip sent on P0, 27 bytes the model sent on P1 ag |
| `docs/revisions.md:148` | 63 | not generated: no ledger entry |  | against the chip's own receive report / 63 of 63 bytes / 24 / / SPI / `t |
| `docs/revisions.md:148` | 63 | not generated: no ledger entry |  | t the chip's own receive report / 63 of 63 bytes / 24 / / SPI / `test.te |
| `docs/revisions.md:148` | 24 | not generated: no ledger entry |  | s own receive report / 63 of 63 bytes / 24 / / SPI / `test.test_spi_mast |
| `docs/revisions.md:149` | 0 | not generated: no ledger entry |  | I / `test.test_spi_master` / `spi` mode 0 / MOSI from the chip, MISO fr |
| `docs/revisions.md:149` | 6 | not generated: no ledger entry |  | SI from the chip, MISO from the model / 6 of 6 bytes / 4 / / I2C / `tes |
| `docs/revisions.md:149` | 6 | not generated: no ledger entry |  | om the chip, MISO from the model / 6 of 6 bytes / 4 / / I2C / `test_i2c |
| `docs/revisions.md:149` | 4 | not generated: no ledger entry |  | p, MISO from the model / 6 of 6 bytes / 4 / / I2C / `test_i2c_master_de |
| `docs/revisions.md:150` | 13 | not generated: no ledger entry |  |  / `i2c` / START, repeated START, STOP, 13 address and data bytes with t |
| `docs/revisions.md:150` | 20 | not generated: no ledger entry |  | ss and data bytes with their ACK/NACK / 20 of 20 tokens / 17 / / CAN / ` |
| `docs/revisions.md:150` | 20 | not generated: no ledger entry |  |  data bytes with their ACK/NACK / 20 of 20 tokens / 17 / / CAN / `test_c |
| `docs/revisions.md:150` | 17 | not generated: no ledger entry |  | with their ACK/NACK / 20 of 20 tokens / 17 / / CAN / `test_can_tx` / `ca |
| `docs/revisions.md:151` | 125 | not generated: no ledger entry |  | / CAN / `test_can_tx` / `can`, 125 kbit/s, 75 % / 6 frames: iden |
| `docs/revisions.md:151` | 75 | not generated: no ledger entry |  | AN / `test_can_tx` / `can`, 125 kbit/s, 75 % / 6 frames: identifier, DLC |
| `docs/revisions.md:151` | 6 | not generated: no ledger entry |  | est_can_tx` / `can`, 125 kbit/s, 75 % / 6 frames: identifier, DLC, 31 d |
| `docs/revisions.md:151` | 31 | not generated: no ledger entry |  | it/s, 75 % / 6 frames: identifier, DLC, 31 data bytes, CRC field, ACK sl |
| `docs/revisions.md:151` | 6 | not generated: no ledger entry |  | ot (one frame without ACK on purpose) / 6 of 6 frames / 30 / / USB low  |
| `docs/revisions.md:151` | 6 | not generated: no ledger entry |  | ne frame without ACK on purpose) / 6 of 6 frames / 30 / / USB low speed |
| `docs/revisions.md:151` | 30 | not generated: no ledger entry |  | thout ACK on purpose) / 6 of 6 frames / 30 / / USB low speed / `test_usb |
| `docs/revisions.md:152` | 5 | not generated: no ledger entry |  | _tx` / `usb_signalling`, `usb_packet` / 5 packets (SETUP, ACK, DATA1, t |
| `docs/revisions.md:152` | 33 | not generated: no ledger entry |  | e bytes with CRC5/CRC16, no CRC error / 33 of 33 bytes / 9 / / PS/2 / `t |
| `docs/revisions.md:152` | 33 | not generated: no ledger entry |  | s with CRC5/CRC16, no CRC error / 33 of 33 bytes / 9 / / PS/2 / `test_ps |
| `docs/revisions.md:152` | 9 | not generated: no ledger entry |  | /CRC16, no CRC error / 33 of 33 bytes / 9 / / PS/2 / `test_ps2_device_k |
| `docs/revisions.md:153` | 15 | not generated: no ledger entry |  | rd to host: BAT, make and break codes / 15 of 15 bytes with one CLK puls |
| `docs/revisions.md:153` | 15 | not generated: no ledger entry |  | host: BAT, make and break codes / 15 of 15 bytes with one CLK pulse adde |
| `docs/revisions.md:153` | 12 | not generated: no ledger entry |  | h one CLK pulse added after each frame (12 decoded, 1 right, as recorded |
| `docs/revisions.md:153` | 1 | not generated: no ledger entry |  | lse added after each frame (12 decoded, 1 right, as recorded; see below |
| `docs/revisions.md:153` | 111 | not generated: no ledger entry |  | ded, 1 right, as recorded; see below) / 111 / / Modbus RTU / `test_modbus |
| `docs/revisions.md:154` | 3 | not generated: no ledger entry |  | _modbus_19200` / `uart` 8E1, `modbus` / 3 requests from the model (24 b |
| `docs/revisions.md:154` | 24 | not generated: no ledger entry |  | , `modbus` / 3 requests from the model (24 bytes) and 2 responses from t |
| `docs/revisions.md:154` | 2 | not generated: no ledger entry |  |  requests from the model (24 bytes) and 2 responses from the chip (17 b |
| `docs/revisions.md:154` | 17 | not generated: no ledger entry |  | 4 bytes) and 2 responses from the chip (17 bytes); the third request is  |
| `docs/revisions.md:154` | 41 | not generated: no ledger entry |  | est is dropped by the chip on purpose / 41 of 41 bytes / 287 / / SWD / ` |
| `docs/revisions.md:154` | 41 | not generated: no ledger entry |  |  dropped by the chip on purpose / 41 of 41 bytes / 287 / / SWD / `test_s |
| `docs/revisions.md:154` | 287 | not generated: no ledger entry |  |  the chip on purpose / 41 of 41 bytes / 287 / / SWD / `test_swd.test_swd_ |
| `docs/revisions.md:155` | 6 | not generated: no ledger entry |  | PIDR read: ACK OK, value `0x0bb11477` / 6 of 6 items / 6 / / JTAG / `te |
| `docs/revisions.md:155` | 6 | not generated: no ledger entry |  | read: ACK OK, value `0x0bb11477` / 6 of 6 items / 6 / / JTAG / `test_jt |
| `docs/revisions.md:155` | 6 | not generated: no ledger entry |  | OK, value `0x0bb11477` / 6 of 6 items / 6 / / JTAG / `test_jtag_single_ |
| `docs/revisions.md:156` | 36 | not generated: no ledger entry |  | TAG / `test_jtag_single_tap` / `jtag` / 36 IR and DR scans, every TDI an |
| `docs/revisions.md:156` | 3,242 | not generated: no ledger entry |  | t from the test's seed and TAP rules) / 3,242 of 3,242 bits / 47 / / SPI fl |
| `docs/revisions.md:156` | 3,242 | not generated: no ledger entry |  | e test's seed and TAP rules) / 3,242 of 3,242 bits / 47 / / SPI flash (W25Q |
| `docs/revisions.md:156` | 47 | not generated: no ledger entry |  |  and TAP rules) / 3,242 of 3,242 bits / 47 / / SPI flash (W25Q) / `test_ |
| `docs/revisions.md:157` | 7 | not generated: no ledger entry |  | est_w25q_linux_order` / `spi` per CS# / 7 command frames: command byte  |
| `docs/revisions.md:157` | 131 | not generated: no ledger entry |  |  7 command frames: command byte and the 131 data bytes read back (ID, 0Bh |
| `docs/revisions.md:157` | 21 | not generated: no ledger entry |  | ytes read back (ID, 0Bh and 03h reads); 21 status polls shown / 138 of 1 |
| `docs/revisions.md:157` | 138 | not generated: no ledger entry |  | and 03h reads); 21 status polls shown / 138 of 138 bytes / 38 / / MDIO /  |
| `docs/revisions.md:157` | 138 | not generated: no ledger entry |  |  reads); 21 status polls shown / 138 of 138 bytes / 38 / / MDIO / `test_m |
| `docs/revisions.md:157` | 38 | not generated: no ledger entry |  | status polls shown / 138 of 138 bytes / 38 / / MDIO / `test_mdio.test_md |
| `docs/revisions.md:158` | 34 | not generated: no ledger entry |  | sta` / `mdio` (FST dump, exact times) / 34 Clause 22 frames: PHY, regist |
| `docs/revisions.md:158` | 22 | not generated: no ledger entry |  | io` (FST dump, exact times) / 34 Clause 22 frames: PHY, register, read o |
| `docs/revisions.md:158` | 16 | not generated: no ledger entry |  | 2 frames: PHY, register, read or write, 16-bit data (absent PHYs read FF |
| `docs/revisions.md:158` | 34 | not generated: no ledger entry |  | , 16-bit data (absent PHYs read FFFF) / 34 of 34 frames / 39 / / DMX512  |
| `docs/revisions.md:158` | 34 | not generated: no ledger entry |  | it data (absent PHYs read FFFF) / 34 of 34 frames / 39 / / DMX512 / `tes |
| `docs/revisions.md:158` | 39 | not generated: no ledger entry |  | ent PHYs read FFFF) / 34 of 34 frames / 39 / / DMX512 / `test_dmx_contro |
| `docs/revisions.md:159` | 250 | not generated: no ledger entry |  | timing` / `dmx512` (break, MAB), `uart` 250 kbit/s 8N2 (slots) / 3 packet |
| `docs/revisions.md:159` | 3 | not generated: no ledger entry |  | , MAB), `uart` 250 kbit/s 8N2 (slots) / 3 packets: start code and 8 slo |
| `docs/revisions.md:159` | 8 | not generated: no ledger entry |  | 8N2 (slots) / 3 packets: start code and 8 slots; 4 breaks of 176 us and |
| `docs/revisions.md:159` | 4 | not generated: no ledger entry |  | s) / 3 packets: start code and 8 slots; 4 breaks of 176 us and marks af |
| `docs/revisions.md:159` | 176 | not generated: no ledger entry |  | ts: start code and 8 slots; 4 breaks of 176 us and marks after break of 1 |
| `docs/revisions.md:159` | 16 | not generated: no ledger entry |  | eaks of 176 us and marks after break of 16 us / 27 of 27 bytes, 4 of 4 t |
| `docs/revisions.md:159` | 27 | not generated: no ledger entry |  | 176 us and marks after break of 16 us / 27 of 27 bytes, 4 of 4 times / 3 |
| `docs/revisions.md:159` | 27 | not generated: no ledger entry |  |  and marks after break of 16 us / 27 of 27 bytes, 4 of 4 times / 38 / /  |
| `docs/revisions.md:159` | 4 | not generated: no ledger entry |  |  after break of 16 us / 27 of 27 bytes, 4 of 4 times / 38 / / MIDI / `t |
| `docs/revisions.md:159` | 4 | not generated: no ledger entry |  | r break of 16 us / 27 of 27 bytes, 4 of 4 times / 38 / / MIDI / `test_m |
| `docs/revisions.md:159` | 38 | not generated: no ledger entry |  |  16 us / 27 of 27 bytes, 4 of 4 times / 38 / / MIDI / `test_midi_tx` / ` |
| `docs/revisions.md:160` | 31,250 | not generated: no ledger entry |  | / MIDI / `test_midi_tx` / `uart` 31,250 bit/s, `midi` / 66 bytes with |
| `docs/revisions.md:160` | 66 | not generated: no ledger entry |  | idi_tx` / `uart` 31,250 bit/s, `midi` / 66 bytes with running status, Sy |
| `docs/revisions.md:160` | 6 | not generated: no ledger entry |  | 66 bytes with running status, SysEx and 6 real-time bytes inside messag |
| `docs/revisions.md:160` | 23 | not generated: no ledger entry |  |  and 6 real-time bytes inside messages; 23 messages / 66 of 66 bytes, 23 |
| `docs/revisions.md:160` | 66 | not generated: no ledger entry |  | me bytes inside messages; 23 messages / 66 of 66 bytes, 23 messages and  |
| `docs/revisions.md:160` | 66 | not generated: no ledger entry |  | es inside messages; 23 messages / 66 of 66 bytes, 23 messages and 6 real |
| `docs/revisions.md:160` | 23 | not generated: no ledger entry |  | messages; 23 messages / 66 of 66 bytes, 23 messages and 6 real-time byte |
| `docs/revisions.md:160` | 6 | not generated: no ledger entry |  | sages / 66 of 66 bytes, 23 messages and 6 real-time bytes / 227 / / RC- |
| `docs/revisions.md:160` | 227 | not generated: no ledger entry |  | es, 23 messages and 6 real-time bytes / 227 / / RC-5 / `test_ir.test_rc5_ |
| `docs/revisions.md:161` | 3 | not generated: no ledger entry |  | _tx` / `ir_rc5` extended, envelope P1 / 3 frames (toggle, address, comm |
| `docs/revisions.md:161` | 53 | not generated: no ledger entry |  | P1 / 3 frames (toggle, address, command 53, then RC-5X command 100 twice |
| `docs/revisions.md:161` | 100 | not generated: no ledger entry |  | address, command 53, then RC-5X command 100 twice) / 3 of 3 frames, each  |
| `docs/revisions.md:161` | 3 | not generated: no ledger entry |  | and 53, then RC-5X command 100 twice) / 3 of 3 frames, each in its own  |
| `docs/revisions.md:161` | 3 | not generated: no ledger entry |  | 3, then RC-5X command 100 twice) / 3 of 3 frames, each in its own windo |
| `docs/revisions.md:161` | 2 | not generated: no ledger entry |  |  3 of 3 frames, each in its own window (2 of 3 from the whole line; see |
| `docs/revisions.md:161` | 3 | not generated: no ledger entry |  |  3 frames, each in its own window (2 of 3 from the whole line; see belo |
| `docs/revisions.md:161` | 525 | not generated: no ledger entry |  |  of 3 from the whole line; see below) / 525 / / 1-Wire / `test_ow_rom_and |
| `docs/revisions.md:162` | 1 | not generated: no ledger entry |  | / 1-Wire / `test_ow_rom_and_scrat |
| `docs/revisions.md:162` | 5 | not generated: no ledger entry |  | _rom_and_scratchpad` / `onewire_link` / 5 resets with presence, then 47 |
| `docs/revisions.md:162` | 47 | not generated: no ledger entry |  | re_link` / 5 resets with presence, then 47 bytes: Read ROM, scratchpad r |
| `docs/revisions.md:162` | 47 | not generated: no ledger entry |  | lipped on purpose by the device model / 47 of 47 bytes, 5 of 5 presence  |
| `docs/revisions.md:162` | 47 | not generated: no ledger entry |  |  on purpose by the device model / 47 of 47 bytes, 5 of 5 presence / 219  |
| `docs/revisions.md:162` | 5 | not generated: no ledger entry |  | e by the device model / 47 of 47 bytes, 5 of 5 presence / 219 / / Wiega |
| `docs/revisions.md:162` | 5 | not generated: no ledger entry |  | the device model / 47 of 47 bytes, 5 of 5 presence / 219 / / Wiegand /  |
| `docs/revisions.md:162` | 219 | not generated: no ledger entry |  | del / 47 of 47 bytes, 5 of 5 presence / 219 / / Wiegand / `test_wiegand.t |
| `docs/revisions.md:163` | 26 | not generated: no ledger entry |  | egand_reader_default` / `wiegand` / one 26-bit message (facility 123, ca |
| `docs/revisions.md:163` | 123 | not generated: no ledger entry |  | wiegand` / one 26-bit message (facility 123, card 45678) / 26 of 26 bits  |
| `docs/revisions.md:163` | 45678 | not generated: no ledger entry |  |  one 26-bit message (facility 123, card 45678) / 26 of 26 bits / 345 / / NE |
| `docs/revisions.md:163` | 26 | not generated: no ledger entry |  | it message (facility 123, card 45678) / 26 of 26 bits / 345 / / NEC infr |
| `docs/revisions.md:163` | 26 | not generated: no ledger entry |  | sage (facility 123, card 45678) / 26 of 26 bits / 345 / / NEC infrared / |
| `docs/revisions.md:163` | 345 | not generated: no ledger entry |  | lity 123, card 45678) / 26 of 26 bits / 345 / / NEC infrared / `test_ir.t |
| `docs/revisions.md:164` | 4 | not generated: no ledger entry |  | hip (its report), and one repeat code / 4 of 4 bytes, 1 of 1 repeat / 4 |
| `docs/revisions.md:164` | 4 | not generated: no ledger entry |  | its report), and one repeat code / 4 of 4 bytes, 1 of 1 repeat / 433 /  |
| `docs/revisions.md:164` | 1 | not generated: no ledger entry |  | t), and one repeat code / 4 of 4 bytes, 1 of 1 repeat / 433 / / I2C EEP |
| `docs/revisions.md:164` | 1 | not generated: no ledger entry |  | nd one repeat code / 4 of 4 bytes, 1 of 1 repeat / 433 / / I2C EEPROM / |
| `docs/revisions.md:164` | 433 | not generated: no ledger entry |  | at code / 4 of 4 bytes, 1 of 1 repeat / 433 / / I2C EEPROM / `test_eeprom |
| `docs/revisions.md:165` | 68 | not generated: no ledger entry |  | 24 sequence against the chip's 24LC02B: 68 tokens of the acknowledged tr |
| `docs/revisions.md:165` | 8 | not generated: no ledger entry |  | kens of the acknowledged transfers, and 8 control bytes not acknowledge |
| `docs/revisions.md:165` | 68 | not generated: no ledger entry |  | les (as many as the test's retry log) / 68 of 68 tokens, 8 of 8 / 110 /  |
| `docs/revisions.md:165` | 68 | not generated: no ledger entry |  | s many as the test's retry log) / 68 of 68 tokens, 8 of 8 / 110 / / LIN  |
| `docs/revisions.md:165` | 8 | not generated: no ledger entry |  | he test's retry log) / 68 of 68 tokens, 8 of 8 / 110 / / LIN / `test_li |
| `docs/revisions.md:165` | 8 | not generated: no ledger entry |  | st's retry log) / 68 of 68 tokens, 8 of 8 / 110 / / LIN / `test_lin_loo |
| `docs/revisions.md:165` | 110 | not generated: no ledger entry |  |  retry log) / 68 of 68 tokens, 8 of 8 / 110 / / LIN / `test_lin_loopback` |
| `docs/revisions.md:166` | 19,200 | not generated: no ledger entry |  | / LIN / `test_lin_loopback` / `uart` 19,200 bit/s, `lin` / 8 frames on on |
| `docs/revisions.md:166` | 8 | not generated: no ledger entry |  | oopback` / `uart` 19,200 bit/s, `lin` / 8 frames on one wire (sync, PID |
| `docs/revisions.md:166` | 54 | not generated: no ledger entry |  | ame with a wrong checksum on purpose) / 54 of 54 bytes / 183 / / HDMI-CE |
| `docs/revisions.md:166` | 54 | not generated: no ledger entry |  | th a wrong checksum on purpose) / 54 of 54 bytes / 183 / / HDMI-CEC / `t |
| `docs/revisions.md:166` | 183 | not generated: no ledger entry |  | checksum on purpose) / 54 of 54 bytes / 183 / / HDMI-CEC / `test_cec.test |
| `docs/revisions.md:167` | 40 | not generated: no ledger entry |  | ec` / the chip's Give Physical Address (40 83) to the TV model and the T |
| `docs/revisions.md:167` | 83 | not generated: no ledger entry |  |  / the chip's Give Physical Address (40 83) to the TV model and the TV's |
| `docs/revisions.md:167` | 04 | not generated: no ledger entry |  |  TV model and the TV's polling message (04) to the chip, with EOM and AC |
| `docs/revisions.md:167` | 3 | not generated: no ledger entry |  |  chip, with EOM and ACK of each block / 3 of 3 blocks (the dump is held |
| `docs/revisions.md:167` | 3 | not generated: no ledger entry |  | , with EOM and ACK of each block / 3 of 3 blocks (the dump is held idle |
| `docs/revisions.md:167` | 5 | not generated: no ledger entry |  |  / 3 of 3 blocks (the dump is held idle 5 ms past the end of the test;  |
| `docs/revisions.md:167` | 468 | not generated: no ledger entry |  |  past the end of the test; see below) / 468 / / DALI / `test_dali_realtim |
| `docs/revisions.md:168` | 3 | not generated: no ledger entry |  |  DALI / `test_dali_realtime` / `dali` / 3 forward frames from the maste |
| `docs/revisions.md:168` | 345 | not generated: no ledger entry |  | st with every half bit jittered between 345 and 485 us) and the chip gear |
| `docs/revisions.md:168` | 485 | not generated: no ledger entry |  | every half bit jittered between 345 and 485 us) and the chip gear's 2 bac |
| `docs/revisions.md:168` | 2 | not generated: no ledger entry |  | een 345 and 485 us) and the chip gear's 2 backward frames (level 0x80,  |
| `docs/revisions.md:168` | 3 | not generated: no ledger entry |  | ward frames (level 0x80, status 0x24) / 3 of 3 forward, 2 of 2 backward |
| `docs/revisions.md:168` | 3 | not generated: no ledger entry |  | frames (level 0x80, status 0x24) / 3 of 3 forward, 2 of 2 backward / 46 |
| `docs/revisions.md:168` | 2 | not generated: no ledger entry |  | el 0x80, status 0x24) / 3 of 3 forward, 2 of 2 backward / 466 / / WS281 |
| `docs/revisions.md:168` | 2 | not generated: no ledger entry |  | 80, status 0x24) / 3 of 3 forward, 2 of 2 backward / 466 / / WS2812B /  |
| `docs/revisions.md:168` | 466 | not generated: no ledger entry |  | 24) / 3 of 3 forward, 2 of 2 backward / 466 / / WS2812B / `test_ws2812_fr |
| `docs/revisions.md:169` | 3 | not generated: no ledger entry |  | est_ws2812_frames` / `rgb_led_ws281x` / 3 frames of 4 LEDs / no: the de |
| `docs/revisions.md:169` | 4 | not generated: no ledger entry |  | rames` / `rgb_led_ws281x` / 3 frames of 4 LEDs / no: the decoder's 50 % |
| `docs/revisions.md:169` | 50 | not generated: no ledger entry |  |  3 frames of 4 LEDs / no: the decoder's 50 % duty rule (see below) / 20  |
| `docs/revisions.md:169` | 20 | not generated: no ledger entry |  |  decoder's 50 % duty rule (see below) / 20 / 21 of the 22 protocols agr |
| `docs/revisions.md:171` | 21 | not generated: no ledger entry |  | 21 of the 22 protocols agree byt |
| `docs/revisions.md:171` | 22 | not generated: no ledger entry |  | 21 of the 22 protocols agree byte by byte. |
| `docs/revisions.md:175` | 2 | not generated: no ledger entry |  | `fpga/gen_script.py` sections 2 to 4 on the ZCU104 (UART 500  |
| `docs/revisions.md:175` | 4 | not generated: no ledger entry |  | `fpga/gen_script.py` sections 2 to 4 on the ZCU104 (UART 500 kbit/ |
| `docs/revisions.md:175` | 500 | not generated: no ledger entry |  | py` sections 2 to 4 on the ZCU104 (UART 500 kbit/s on P0/P1, SPI mode 0 o |
| `docs/revisions.md:175` | 0 | not generated: no ledger entry |  | 104 (UART 500 kbit/s on P0/P1, SPI mode 0 on P2 to P5, I2C about 100 kH |
| `docs/revisions.md:175` | 100 | not generated: no ledger entry |  | 0/P1, SPI mode 0 on P2 to P5, I2C about 100 kHz on P6/P7): / Capture / U |
| `docs/revisions.md:179` | 512 | not generated: no ledger entry |  | / bit 1110e (512-word design), `evidence/board |
| `docs/revisions.md:179` | 00 | not generated: no ledger entry |  | , `evidence/board_1110e_selftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 /  |
| `docs/revisions.md:179` | 01 | not generated: no ledger entry |  | idence/board_1110e_selftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 / S 42W |
| `docs/revisions.md:179` | 12 | not generated: no ledger entry |  | e/board_1110e_selftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A |
| `docs/revisions.md:179` | 70 | not generated: no ledger entry |  | d_1110e_selftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A+A C3+ |
| `docs/revisions.md:179` | 01 | not generated: no ledger entry |  | ftest/ila` / 00 / 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of  |
| `docs/revisions.md:179` | 5 | not generated: no ledger entry |  | E 70 / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of 5 / / bit of `int1` of 202 |
| `docs/revisions.md:179` | 5 | not generated: no ledger entry |  | / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of 5 / / bit of `int1` of 2026-11- |
| `docs/revisions.md:180` | 41 | not generated: no ledger entry |  | dence/receipts/sigrok_20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / |
| `docs/revisions.md:180` | 00 | not generated: no ledger entry |  | receipts/sigrok_20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED |
| `docs/revisions.md:180` | 42 | not generated: no ledger entry |  | pts/sigrok_20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / |
| `docs/revisions.md:180` | 01 | not generated: no ledger entry |  | grok_20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / S 42W |
| `docs/revisions.md:180` | 12 | not generated: no ledger entry |  | 20261111.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A |
| `docs/revisions.md:180` | 70 | not generated: no ledger entry |  | 11.json`) / 41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A+A C3+ |
| `docs/revisions.md:180` | 01 | not generated: no ledger entry |  |  41 7E 00 / 42 7F 01 / 12 FE 70 / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of  |
| `docs/revisions.md:180` | 5 | not generated: no ledger entry |  | E 70 / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of 5 / ### Controls of 2026- |
| `docs/revisions.md:180` | 5 | not generated: no ledger entry |  | / A5 ED 01 / S 42W+A 5A+A C3+A P / 5 of 5 / ### Controls of 2026-11-11 |
| `docs/revisions.md:193` | 5 | not generated: no ledger entry |  | 5 of 5 broken waveforms are fla |
| `docs/revisions.md:193` | 5 | not generated: no ledger entry |  | 5 of 5 broken waveforms are flagged, |
