# board_g474_lottery_c16c4d8b_20261226

**The question.** A public lottery picked protocols from our list after the circuit was fixed, and they were written as firmware only. Until now they had run in simulation, against models that we wrote. Here five of them talked over real wires with an STM32G474 microcontroller. On the microcontroller's side, the part that checks the protocol is not ours: a hardware unit of the microcontroller, or other people's public code, unchanged.

**The answer.** All five passed: the chip spoke M-Bus, SeaTalk 1, DS1302, HDQ and the PlayStation pad over wires with a microcontroller, and on its side the work was done by hardware units or public code that we did not write. PS/2 is counted apart: it was not drawn, it is one of the nine protocols that the competition names, and it passed.

**Result: `UNITS_JUDGE PASS`**: 31 of the 31 rows passed (19 measured rows, 12 controls). The chip is the submitted design in an FPGA, not silicon.

## The five from the lottery

| Protocol | Drawn in | The chip was | What is not ours on the other side | What was counted | Rows passed | Verdict |
|---|---|---|---|---|---|---|
| M-Bus | second draw | a meter (M-Bus slave), `mbus.pe` unchanged | **libmbus**, public code, unchanged (`94352715`, BSD-3-Clause), makes every request and parses every answer; the **USART1** unit checks parity, framing and noise in hardware | 600 of 600 requests made by libmbus answered as the rules want, in 60 rounds; 240 answers with the meter's data, each parsed by libmbus | 6 of 6 | **all rows passed** |
| SeaTalk 1 | first draw | a talker and a listener on one wire, `seatalk1.pe` unchanged | the **USART1** unit of the microcontroller in its single-wire mode with 9-bit characters: the command bit, framing and noise are its own | chip to G474: 400 of 400 datagrams right; G474 to chip: 200 of 200 reported right by the chip | 6 of 6 | **all rows passed** |
| DS1302 | second draw | the clock chip, `ds1302.pe` with its pin numbers changed | **arduino-ds1302**, public code, unchanged (`5650f7d1`, BSD-2-Clause), compiled for the microcontroller; we gave it only its four pin functions | 6,000 rounds of driver calls: the time right 6,000 times, the RAM right 6,000 times; the clock checked in 2 rows | 3 of 3 | **all rows passed** |
| HDQ | second draw | a battery gauge (HDQ device), `hdq_device.pe` unchanged | **hdq.py** of hdq_python, public code, unchanged (`5db24ab6`, MIT), run on the PC; the **USART1** unit in its single-wire mode is its serial port | 1,280 of 1,280 register pairs printed by hdq.py as the seed has them; 22 of 22 runs of hdq.py ended without an error | 4 of 4 | **all rows passed** |
| PlayStation pad | first draw | the pad, `psx_pad.pe` with its pin numbers changed | the **SPI1** unit of the microcontroller as the console: its shift register sends and reads every byte (clock idle high, data on the second edge, LSB first, 281 kHz) | 36,000 of 36,000 pad accesses answered right, 0 wrong; 4,000 of 4,000 memory-card accesses left unanswered, as a pad must | 3 of 3 | **all rows passed** |

## PS/2, one of the nine that the competition names

| The chip was | What is not ours on the other side | What was counted | Rows passed | Verdict |
|---|---|---|---|---|
| a keyboard (PS/2 device), `ps2_device.pe` unchanged | the **TIM3** timer unit captures each falling edge of the clock, and the **DMA** reads or writes the data line at that moment; the program that checks the frames is ours | keyboard to G474: 6,000 of 6,000 scan-code frames right; G474 to keyboard: 2,000 of 2,000 commands acknowledged, 2,000 answered right; 1,100 of 1,100 frames stopped by the G474 and sent again right | 9 of 9 | **all rows passed** |

## The controls

Something is wrong on purpose: a planted error in the chip's program, or the two sides set differently. The control passes if the error shows.

| Protocol | Wrong on purpose | The judge's count | |
|---|---|---|---|
| PS/2 | a chip program that sends even parity | G474: frames 500, right 0, wrong 500 (first 0), cut 0, start 0 parity 500 stop 0 errors, clock period 79 to 80 us, pause between frames >= 141 us | noticed |
| PS/2 | a chip program that never acknowledges a command | G474: commands 200, acknowledged 0, answered right 0, wrong 200 (first 0), no clock 0, answer frame errors 0 0 | noticed |
| M-Bus | a chip program whose answers have an L field one short | 10 rounds: as wanted nke=10 ud2_fcb1=0 ud2_fcb0=0 ud2_fe=0 ud2_after=0 nke_other=10 ud2_other=10 ctl_cs=10 ctl_par=10 sndud=10 | noticed |
| M-Bus | a chip program that does not check the parity of what it receives | 10 rounds: as wanted nke=10 ud2_fcb1=10 ud2_fcb0=10 ud2_fe=10 ud2_after=10 nke_other=10 ud2_other=10 ctl_cs=10 ctl_par=0 sndud=10 | noticed |
| M-Bus | the G474 at half the chip's bit rate | 5 rounds: as wanted nke=0 ud2_fcb1=0 ud2_fcb0=0 ud2_fe=0 ud2_after=0 nke_other=5 ud2_other=5 ctl_cs=5 ctl_par=5 sndud=5 | noticed |
| SeaTalk 1 | a chip program that sets the command bit on every character | G474: datagrams 0, right 0, wrong 0 (first -1), characters 1019 (command 1019), cut 1018, stray 0, fe 0 ne 0 ore 0, mark before a datagram >= 0.0 bits, inside < | noticed |
| SeaTalk 1 | a chip program that takes the received bits MSB first | G474: sent 100 datagrams, 1006 characters, echo wrong 0, fe 0 ne 0 ore 0 | noticed |
| SeaTalk 1 | the G474 at twice the chip's bit rate | G474: datagrams 42, right 0, wrong 42 (first 0), characters 1413 (command 681), cut 638, stray 61, fe 752 ne 0 ore 0, mark before a datagram >= 0.9 bits, inside | noticed |
| DS1302 | a chip program that does not obey write protect | G474 (driver): 500 rounds, time right 500 wrong 0, RAM right 500 (wrong bytes 0), single wrong 0, control register wrong 0 0, writes under protect taken 500; la | noticed |
| HDQ | a chip program that sends a 1 as 75 us low | hdq.py runs ended 3 of 3, demo printed value: 0x0000, register pairs as the seed 0 of 128 (128 expected), flags fe 0 ne 795 ore 0 | noticed |
| HDQ | the G474 at 38,400 instead of 57,600 bit/s | hdq.py runs ended 0 of 3, demo printed nothing, register pairs as the seed 0 of 0 (128 expected), flags fe 0 ne 0 ore 0 | noticed |
| PlayStation pad | a chip program that sends its answer bits MSB first | G474: accesses 500 (pad 450, card 50), pad answers right 0, wrong 450, card accesses silent 50 | noticed |

## What was not tested

- No meter, boat instrument, clock chip, battery, console or keyboard of a maker took part. The other side was one microcontroller, joined by wires on a breadboard, at 3.3 V; M-Bus, SeaTalk 1 and PS/2 use other levels on their real cables.
- The program on the microcontroller is ours: it starts the units, feeds the public code and counts. The judgment of the protocol is the units' and the public code's.
- PS/2: only the chip as keyboard. The chip as host (`ps2_host.pe`) did not run. The rows where the G474 stops a frame have no second count.
- PlayStation pad: the acknowledge line (/ACK) is not connected, because the board has four wires; the console here does not wait for it.
- SeaTalk 1: one talker at a time. A collision of two talkers was not made on the wire; it is tested only in simulation.
- M-Bus, DS1302 and HDQ: the chip played the device only.
- An FPGA is not the chip.

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/PREREG_lottery_g474.md) before the run. Its time stamp was made at 23:33:21 on 2026-12-26; the bit was loaded at 23:35 and the judge spoke at 23:45 (KST). Run once.
- The seeds come from a hash ([tools/make_plan_main.py](tools/make_plan_main.py)), so nobody picked them.
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The chip's programs are `firmware/mbus.pe`, `firmware/seatalk1.pe`, `firmware/hdq_device.pe` and `firmware/ps2_device.pe` unchanged, and `firmware/ds1302.pe` and `firmware/psx_pad.pe` with their pin numbers changed ([ds1302_g474.pe](tools/ds1302_g474.pe), [psx_pad_g474.pe](tools/psx_pad_g474.pe)); a control with a planted error runs a copy with one changed line (the other `.pe` files in the tools folder).
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)).
- A second set of scripts, which share no code with the judge, counts the data again and rules on the data only. It says the same as the judge for 26 of the 26 rows it rules on; it does not rule on 5 rows (ctl_ps2_par, ctl_ps2_noack, ps2_inh_k5, ps2_inh_k1, ps2_inh_k10), because their error or their count is not in the data it reads ([`recount/compare.txt`](recount/compare.txt)).
- The public code is not in this folder: [third_party.md](third_party.md) says where to get it, at which commit, and the SHA-256 of each file used.

## What was measured before

- The whole plan ran once for practice on 2026-12-26 from 23:00 to 23:14 (KST), with other seeds (`g474_lottery_dev_c16c4d8b_20261226_2300`). 29 of the 31 rows were as the rules want. The two HDQ rows were not: 160 of 640 register pairs came back as the seed.
- The mistake was in our script that loads the chip on the board. It wrote the 128 registers of the battery gauge one after the other from address 0x00. The host link of the chip has bytes 0 to 31 of that memory at 0x00 and bytes 32 to 127 at 0xA0, so only the first 32 registers had the values of the seed.
- `board/hdq_board.py` was corrected. The programs of the chip and of the microcontroller, the plan, the judge and the rules were not changed. The four HDQ rows ran again from 23:24 to 23:30 (`g474_lottery_dev_c16c4d8b_20261226_2324`), and all four were as the rules want.
- One rule had been changed before any run on the board: the noise flag of the HDQ rows is counted but not ruled, for the reason that the rule gives.
- The seeds of the registered run are new. The text that they come from is the SHA-256 of the result lines of the two practice runs, one file after the other (f38cea27...).

The development runs are kept beside the run. No number of theirs is used for a claim.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: 64 of 64 files of its table are the ones that ran |
| `run/` | the run: the lines of the G474 and the PC tools (`run_main/`), of the board (`03_logs/`), the judge |
| `development/` | what was measured before the registration; not used for any claim |
| `rerun/`, `recount/` | the registered judge run again on this copy; the second count and its comparison with the judge |
| `tools/` | the registered files of our own, the programs of both sides and the scripts behind this folder |
| `third_party.md` | the public code: where it comes from, not copied |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_units.py tools/plan_main.tsv run` and `python3 tools/recount_lottery.py tools/plan_main.tsv run`. The bit is not copied (`bitstream.sha256`).
