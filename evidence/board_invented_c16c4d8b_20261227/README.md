# board_invented_c16c4d8b_20261227

**All eight protocols passed.** 4,000 of 4,000 exchanges came out right. 1,686,233 times of the chip were checked, and none was outside its limits. The judges noticed 20 of 20 planted mistakes. The chip was the submitted design in an FPGA, not silicon.

**The question.** A public random number put together twelve protocols that did not exist when the circuit was fixed. One author wrote each text, another one wrote the chip's program from the text alone, and all of that ran only in simulation. Do these programs also work over wires, against a partner whose program a third author wrote from the same text?

**What counts.** A protocol passes only if every exchange is right, no checked time is outside its limits, and each planted mistake is noticed. The rows, their amounts and these rules were [registered](registration/PREREG_inv_wires.md) before the run. The common judge says `INV_JUDGE PASS`; the verdict of the run is **PASS**.

## What was counted

The partner is an STM32G474 microcontroller. It sent, received and timed every exchange, and wrote down what it saw.

| Protocol | Wires | What it is | Words of the chip's program | Exchanges without a fault, right | Faults handled | Exchanges right in the list with faults | Times of the chip checked | Outside | Controls noticed | Result |
|---|---|---|---|---|---|---|---|---|---|---|
| inv_w1 | 1 | one open-drain wire, 26 us a bit; two senders may start together | 307 | 300 of 300 | 100 of 100 | 200 of 200 | 37,416 | 0 | 3 of 3 | passed |
| Slowtail (`inv_w2`) | 2 | one wire each way, 800 ns a bit; a time stamp in each frame | 323 | 300 of 300 | 134 of 134 | 200 of 200 | 54,048 | 0 | 3 of 3 | passed |
| inv_cd | 2 | a clock and one data wire for both directions, 400 kHz; a scrambled payload | 191 | 300 of 300 | 100 of 100 | 200 of 200 | 610,143 | 0 | 2 of 2 | passed |
| inv_od | 2 | open-drain clock and data, 400 kHz; a faulty frame on command | 306 | 300 of 300 | 152 of 152 | 200 of 200 | 109,731 | 0 | 3 of 3 | passed |
| Longburst (`inv_cb`) | 2 | bursts of a 36 kHz carrier, one wire each way; a time stamp in each frame | 333 | 300 of 300 | 100 of 100 | 200 of 200 | 766,824 | 0 | 2 of 2 | passed |
| inv_dp | 2 | two wires with opposite levels, 26 us a bit; an urgent byte inside a running frame | 423 | 300 of 300 | 132 of 132 | 200 of 200 | 40,940 | 0 | 2 of 2 | passed |
| inv_ds | 4 | data and strobe, a pair each way, 1.6 us a bit; an answer inside a time window | 242 | 300 of 300 | 110 of 110 | 200 of 200 | 62,316 | 0 | 3 of 3 | passed |
| inv_fd | 4 | a clock, a select and a data wire each way, 625 kHz; addresses and groups | 219 | 300 of 300 | 100 of 100 | 200 of 200 | 4,815 | 0 | 2 of 2 | passed |

A fault is a mistake of the partner or of the computer for which the text says how the chip must react. In the lists with faults 928 of the 1,600 exchanges have one. A time is checked when the text limits it and the microcontroller can see it.

Four of the twelve protocols need five wires or more, or three that the chip drives. This bench has four, and the chip can drive two of them.

## The controls

In a control the chip runs a copy of its program with one planted mistake. 20 of the 24 planted mistakes for these protocols were used. The [registration](registration/PREREG_inv_wires.md) names the others and says why they were not.

| Planted mistake | What the program does wrong | The judge |
|---|---|---|
| `w1_bug_65` | lets a payload of 65 bytes pass when the last one is written as a single byte | noticed |
| `w1_bug_gap` | gives up 351 us after the last start edge, not 402 | noticed |
| `w1_bug_start` | clears the wrong flag, so the wire counts as free for ever | noticed |
| `w2_check_in_load` | writes the check of an answer without data into the bytes of the next answer | noticed |
| `w2_late_sample` | looks at the bits of the header too late, at 720 to 760 ns of 800 | noticed |
| `w2_zero_at_end` | counts the time from the end of the last exchange, not from its start | noticed |
| `cd_bug2_free_44us` | takes 44 us of a high data wire for a free line | noticed |
| `cd_bug3_len_64` | refuses an answer with 64 bytes, which is allowed | noticed |
| `od_bug_65_bytes` | lets a payload of 65 bytes pass | noticed |
| `od_bug_check_ff` | sends FF where the check is 00 | noticed |
| `od_bug_late_abort` | gives up a held bit after 125 us, not after 110 | noticed |
| `cb_bug1_answer_stays` | keeps an answer that was sent, and sends it again | noticed |
| `cb_bug3_one_byte_more` | lets a request of 65 bytes pass | noticed |
| `dp_gap_core1` | takes 29 us with both wires low for the gap that needs 35 | noticed |
| `dp_store` | does not empty the store after an answer was sent | noticed |
| `ds_bug_gap` | waits 4.4 us without a change before it says that the answer has ended | noticed |
| `ds_bug_len` | takes a length of 65 as allowed | noticed |
| `ds_bug_return` | leaves its strobe high after a request that ends high | noticed |
| `fd_bug_65th_clock` | pulls its data wire low at the 65th clock and does not let it go | noticed |
| `fd_bug_drop_early` | throws an answer away after 999 us, 1 us too early | noticed |

The judges' own lines are in [run/judge.txt](run/judge.txt). After a wrong exchange the computer's script can be one step ahead of the chip, and the exchanges behind it then count as wrong too. So the number of wrong exchanges is not the number of mistakes.

## What ran on the board before

These runs came before the registration, and no number of theirs is used for a claim. The recording was made for pictures of the signals inside the FPGA. It had the files of the first run and is no test. The third run had only the three protocols that had still failed.

| Folder in `development/` | Began | What | Rows as they must be | Right exchanges: list without faults and list with faults | Times of the chip checked | Outside |
|---|---|---|---|---|---|---|
| `inv_wires_dev_c16c4d8b_20261227_0831` | 08:31 | development run 1 | 29 of 36 | w1 20 and 20, w2 20 and 20, cd 3 and 8, od 20 and 13, cb 20 and 20, dp 20 and 20, ds 20 and 18, fd 0 and 4; of 20 and 20 | 160,047 | 61 |
| `inv_wires_ila_c16c4d8b_20261227_0844` | 08:44 | recording | 1 of 5 | w2 20, cd 4, od 19, fd 0, ds 19; of 20 | 37,649 | 33 |
| `inv_wires_dev_c16c4d8b_20261227_0901` | 09:01 | development run 2 | 32 of 36 | w1 20 and 20, w2 20 and 20, cd 20 and 20, od 13 and 20, cb 20 and 20, dp 20 and 20, ds 20 and 19, fd 0 and 4; of 20 and 20 | 148,938 | 11 |
| `inv_wires_dev_c16c4d8b_20261227_0952` | 09:52 | development run 3 | 14 of 14 | od 100 and 100, ds 100 and 100, fd 100 and 100; of 100 and 100 | 66,885 | 0 |

As far as the causes are known, the partner's program was late in the first two runs, and not the chip. Its code ran from slow memory, and the calls for the wires took longer than the author of the bench had counted. Linux also held the program that plays the computer for up to 15.1 ms. After these runs four things were changed:

- The partner's code runs from fast memory. In `inv_od`, `inv_ds` and `inv_fd` it is compiled without calls for the wires. `inv_od` also notes the rise of its clock wire more exactly, and the clock of `inv_fd` follows fixed times.
- The program that plays the computer gets real-time priority.
- The lists of `inv_w2`, `inv_dp` and `inv_cb` wait longer.
- A control may have errors in the computer's script, because a chip with a planted mistake may refuse a command.

The texts, the chip's programs and the eight judges with their limits stayed as they were. The [registration](registration/PREREG_inv_wires.md) tells all of this in full, under "What was measured before".

## The first runs in the simulation

Before the board, each partner's program ran with the chip's RTL in a co-simulation. This is what the first complete runs showed:

- inv_w1: passed, 20 of 20 good and 20 of 20 with faults; nothing was changed because of them
- Slowtail (`inv_w2`): passed, 20 of 20 good and 20 of 20 with faults; nothing was changed because of them; later, after the first run on the board, the waits in the partner's list were made longer, because Linux had held the computer's program longer than the list allowed; the chip's program was not changed
- inv_cd: passed, 20 of 20 good and 20 of 20 with faults; nothing was changed because of them; later, before any run on the board, the partner's program was changed at one place, because a slow rise of the wire used up the judge's allowance there in the simulation; the chip's program was not
- inv_od: passed, 20 of 20 good and 20 of 20 with faults; nothing was changed because of them; later, after the first runs on the board, the partner's program was changed, because its calls for the wires took longer than the simulation had counted; the chip's program was not
- Longburst (`inv_cb`): passed, 20 of 20 good and 20 of 20 with faults; nothing was changed because of them; later, after the first run on the board, the waits in the partner's list were made longer, because Linux had held the computer's program longer than the list allowed; the chip's program was not changed
- inv_dp: good 18 of 20, with faults 20 of 20: the partner's list gave the chip its next bytes while the text still lets it put them into the answer that has just begun; list, program and judge of the partner were changed, the chip's program was not; later, after the first run on the board, the waits in the partner's list were made longer, because Linux had held the computer's program longer than the list allowed; the chip's program was not changed
- inv_ds: good 19 of 20, with faults 20 of 20: every request and report was right, and the judge's own test of the partner's timing called one exchange wrong; judge and program of the partner were changed, the chip's program was not; later, after the first runs on the board, the partner's program was changed, because its calls for the wires took longer than the simulation had counted; the chip's program was not
- inv_fd: passed, 20 of 20 good and 20 of 20 with faults; nothing was changed because of them; later, after the first runs on the board, the partner's program was changed, because its calls for the wires took longer than the simulation had counted; the chip's program was not

## More lists in the simulation

14 more lists ran only in the simulation, with the registered files. 3,499 of 3,500 exchanges came out right; the judge marked 1 of 200 wrong in `w1_faults` with seed e201. None ran for `inv_cb`: one list of that protocol takes 30 to 50 minutes of computing.

**A mistake in the partner's program of inv_w1, found after the registered run.** It is behind the wrong exchange in the list with seed e201; the chip was right. In this kind of exchange the partner sends the chip's own header, but with a low stop bit. At the stop bit only the partner pulls the wire, because the chip rightly sends a 1. The partner's program still waits there for the chip to pull. When that does not happen, it writes down that the chip was late. [The recorded wires](simulation/w1_stop_bit.txt) show who pulled at which bit.

This can only mark a right chip as wrong. The registered list with faults has one exchange of this kind, and so has the list of the three controls. Both headers end in 0, so the wire does not fall at the stop bit, and nothing was counted wrongly. By calculation, 7 to 10 of 100 such lists would meet the mistake. The program is a registered file and was not changed.

## What this run does not show

- An FPGA is not the chip. The microcontroller and the wires are one example each, with 3.3 V levels, at one room temperature.
- Two authors can misread the same sentence in the same way. Then the chip and the partner agree, and the text is still not followed.
- The partner sees a change on a wire up to 0.1 us after it happened. A time of the chip that is wrong by less than that is not noticed. The program on the FPGA board that plays the computer can be held for a moment now and then, and the wires do not show that. In this run the longest time between two of its looks at the chip was 1.65 ms (row `ds_faults`, `longest_pause_us` in `board.txt`); the lists are made for up to 18 ms. It had real-time priority in 36 of 36 rows. So a single late report, or a single start that waited for that program, is only counted; in inv_w1, inv_cd, inv_od, inv_ds and inv_fd many late ones are a mistake of the chip, and in the other three they are not judged.
- The lists hold only mistakes that this partner and this computer can make.

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/PREREG_inv_wires.md) before the run. Its time stamp was made at 10:05:53 on 2026-12-27; the bit was loaded at 10:09 and the judge spoke at 10:21 (KST). Run once.
- A [first text](registration/superseded/PREREG_inv_wires.md) was stamped at 10:04:32 and replaced before the run, because three notes of the authors still named old waits and one sentence was wrong. Of the 69 files in its table, 3 differ from the final one: `notes/w2.md`, `notes/cb.md` and `notes/dp.md`. The rows, the rules, the programs, the lists and the judges are the same.
- The three authors of the partner's programs, lists and judges had the texts, the examples and [a description of the wires and tools](tools/INTERFACE.md) (here in its last version), and not the chip's programs, their notes or their tests ([what they opened](authors.md), read from the records of their sessions). The author of the bench has the chip's programs at hand. After the first runs on the board this author changed the waits in the lists of `inv_w2`, `inv_dp` and `inv_cb`, and in the partner's programs of `inv_od` and `inv_ds` only how the calls are compiled and when `inv_od` notes one rise. All authors are AI agents, each in a session of its own. What they found unclear in the texts is in [their notes](tools/notes/).
- The seeds of the right and the faulty rows come from a hash ([`make_plans.py`](tools/make_plans.py)), so nobody picked them. Each control has a fixed list with which the judge had noticed the mistake in the simulation.
- The chip's programs are the judged ones, unchanged, except that in `inv_fd` the numbers of two pins differ ([proof](tools/chip/fd_proof/)). The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz.
- The microcontroller's pins on the two wires with a resistor had their internal pull-ups on. Before the first row each of these wires was let go 2,000 times: W0 was read low up to 97 ns after that and high from 97 ns on; W1 was read low up to 146 ns after that and high from 146 ns on. These numbers have no verdict. The same program timed the partner's own calls (the lines `SPEED`). The numbers after `simulation=` in these lines are old ones; what the present simulation gives is in [simulation/rise.txt](simulation/rise.txt).
- All 36 lists of this run also ran in the simulation, with the same image of the partner. In 33 of them the number of right exchanges is the same ([table](simulation/board_against_simulation.tsv)). Three are different, all of them controls; the planted mistake was noticed in both places:
  - `ctl_w1_bug_start`: 2 on the board, 1 in the simulation. With this mistake the chip starts as soon as it has its command and does not wait until the wire has been free for 1,500 us. The simulated computer is a little faster than the real one, so in exchange 1 the chip starts after 1,498 us there, which is too early, and after 1,658 us on the board, which is allowed. All later exchanges are wrong in both.
  - `ctl_w2_zero_at_end`: 68 on the board, 66 in the simulation. In this control the chip's time stamps are wrong, and four exchanges lie so close to the judge's limit that one count of 100 us decides. The board itself gave 70 in the second development run, with the same list.
  - `ctl_dp_gap_core1`: 103 on the board, 100 in the simulation. The chip gave the same 1,899 reports in both, but six of them at another place in the order, because the simulated computer does not keep the pace of the real one ([three paces compared](simulation/computer_pace.txt)). After an exchange that the planted mistake spoils, the judge depends on this order.
- 42 lists of the development runs ran in the simulation too, each with the image that the board had. In 38 of them the number is the same; it differs in `ctl_w1_bug_start` of `inv_wires_dev_c16c4d8b_20261227_0901` (2 on the board, 1 in the simulation), `ctl_w2_zero_at_end` of `inv_wires_dev_c16c4d8b_20261227_0901` (70 on the board, 66 in the simulation), `od_good` of `inv_wires_dev_c16c4d8b_20261227_0901` (13 on the board, 20 in the simulation, 14 there if the FPGA sees W0 rise after 20 ns and not after 50) and `ctl_dp_gap_core1` of `inv_wires_dev_c16c4d8b_20261227_0901` (103 on the board, 100 in the simulation).
- The judges run again on this copy print the same lines as in the run ([`rerun/`](rerun/judge.txt)).

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `check.txt`: 69 of 69 files of its table are the ones that ran |
| `run/` | the run: for each row the lists, what the partner and the computer wrote (`run_main/`), the board's logs (`03_logs/`), the judges' lines |
| `development/` | what ran on the board before the registration: results and logs, and the SHA-256 of the files used |
| `simulation/` | the co-simulation: the list of its runs, trials included (`RUNS.txt`), the logs of some of them and what they are for (`runs.tsv`), and the bench |
| `tools/` | the partner's programs (`g474/`), the lists, the judges, the program beside the chip (`board/`), the runner, the chip's programs (`chip/`) |
| `authors.md` | what the authors of the partner opened, read from the records of their sessions |
| `picture/` | one exchange from the recording of 08:44, shown in [the page on the board runs](../../docs/board/README.md), and the program that reads it |
| `facts.json` | the numbers of the table |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_inv.py tools/plan_main.tsv run`. The bit is not copied (`bitstream.sha256`), nor is the compiled program beside the chip (`tools/board/build/pump.sha256`; `tools/board/build.sh` makes it from `pump.c`).
