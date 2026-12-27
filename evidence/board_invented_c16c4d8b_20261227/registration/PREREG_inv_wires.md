# Registration: invented protocols over wires

Written 2026-12-27 10:05 (KST), before the run. A time stamp (`PREREG_inv_wires.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

A public random number put together twelve protocols that did not exist when the circuit was fixed. For each of them one author wrote the text, and another author wrote the program of the chip from the text alone. All of that ran in simulation. Do 8 of them also work over wires, with a partner on the other side whose program was written by a third author who has read the text of the protocol, and not the program of the chip?

| Protocol | Wires | What it is | Who starts an exchange | The chip's program | Right exchanges | Exchanges, about half with a fault | Controls |
|---|---|---|---|---|---|---|---|
| inv_w1 | 1 | one open-drain wire, 26 us a bit; two senders may start together | the chip | 307 words | 300 | 200 | 3 |
| Slowtail (inv_w2) | 2 | one wire each way, 800 ns a bit; a time stamp in each frame | the partner | 323 words | 300 | 200 | 3 |
| inv_cd | 2 | a clock and one data wire for both directions, 400 kHz; a scrambled payload | the chip | 191 words | 300 | 200 | 2 |
| inv_od | 2 | open-drain clock and data, 400 kHz; a faulty frame on command | the partner | 306 words | 300 | 200 | 3 |
| Longburst (inv_cb) | 2 | bursts of a 36 kHz carrier, one wire each way; a time stamp in each frame | the partner | 333 words | 300 | 200 | 2 |
| inv_dp | 2 | two wires with opposite levels, 26 us a bit; an urgent byte inside a running frame | the partner | 423 words | 300 | 200 | 2 |
| inv_ds | 4 | data and strobe, a pair each way, 1.6 us a bit; an answer inside a time window | the chip | 242 words | 300 | 200 | 3 |
| inv_fd | 4 | a clock, a select and a data wire each way, 625 kHz; addresses and groups | the partner | 219 words | 300 | 200 | 2 |

Four of the twelve protocols need five wires or more, or three that the chip drives. This bench has four, and the chip can drive two of them.

**The chip** is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, joined to the partner by wires on a breadboard. It runs the programs that were judged in the simulation. Nothing in them was changed for this test, with one exception: in `inv_fd` the numbers of two pins differ (`chip/fd_wires.pe`), because the bench has its wires in another order. The frozen tests of `inv_fd` were run again with the same change of pins in their bench; the paragraph on the measurements before says how they ended. The computer behind the chip is a small program on the processor of the FPGA board (`board/pump.c`). It gives the chip the bytes of the list and writes down every byte that comes back.

**The partner** is an STM32G474 microcontroller. Its pins on the two wires with a resistor have their internal pull-ups on, so that these wires rise faster. Three authors wrote its programs (`g474/inv_<id>.c`), the lists of exchanges (`lists/<id>.py`) and the judges (`judge/<id>.py`). They had the text of the protocol with its example, and the description of the wires and tools. They did not have the chip's program, its notes or its tests. All authors are AI agents, each in a session of its own.

**Right exchanges** cover what the text allows: lengths, kinds, values, and the partner's own times spread over the range that the text gives it. **Faults** are mistakes of the partner or of the computer for which the text says how the chip must react. In a **control** the chip runs a copy of its program with one planted mistake, and the judge has to notice it. The partner's authors were not told what these mistakes are. With the first lists, five of these mistakes would not have shown, or only rarely. The authors were told the numbers of the five and nothing else, and made their lists more varied.

There are 24 planted mistakes for these protocols, and 4 of them are not used:

- `cd_bug1_status_order` could be used, but the partner's author saw this name in a list of runs at 04:14, after the list and the judge had been written.
- `cb_bug2_waits_for_computer` shows only while the computer does not take its reports, and the program on the FPGA board always takes them at once.
- `dp_hold` shows only when a command of the computer is complete within one moment of 13 us at the end of a frame, and the computer does not see the wires, so it cannot aim.
- `fd_bug_not_busy` shows only when a command of the computer is complete within the 0.1 ms of a request, and again the computer cannot aim.

A second microcontroller board (an STM32F446) is still wired to the same four lines. It can pull a line low by itself, when nobody drives the fourth line and noise on that line works as its debug clock. So the runner puts its debug port to sleep before the first row, before the first row of the protocols that use the fourth line, and after each of their rows. In all other rows the partner's program holds the fourth line low from its start. The runner checks both and stops if a check fails.

## The run

`PLAN=plan_main.tsv INV_GO=1 bash run_inv.sh`, once: 36 rows, 20 of them controls. The seeds of the right and the faulty rows come from a hash, so nobody picks them. A control has a fixed list: one with which the judge noticed the mistake in the simulation, because not every list holds an exchange in which it shows. Before the first row the runner measures how long the two wires with a resistor need to rise when they are let go (`g474/rise.c`); these numbers have no verdict. If a tool fails (the cable, the debugger, the board's network), the whole run is started again once, and both attempts are kept and told. A wrong exchange is not a tool failure: it stays a failure and is told as one, protocol by protocol.

## The rules

`judge_inv.py` gives the verdict of each row, each protocol and the whole run:

```
Rules
1. Each row of the plan has a folder run_main/<row> with the lists that the row used, the log of the microcontroller, the log of the computer behind
   the chip and the lines of the board script. The judge of the protocol, judge/<id>.py, sees truth.json and the two logs, nothing else.
2. A row is complete when the microcontroller wrote its last line "end <n>", the computer's program ended because the row was over (end=file) with
   exit code 0, no error in its script and no impossible status byte, and its log is not empty. In a control the script may have errors: they are
   commands that the chip did not take, and a chip with a planted mistake may do that (inv_dp number 3 does, in the simulation as well).
3. A row "good" or "faults" passes when it is complete, the judge says PASS for all n exchanges (exchanges = right = n, outside = 0), and the late
   flags of both cores of the chip are 0 at the end.
4. A control (its name begins with ctl_) runs a version of the chip's program with one planted mistake. It passes when the row is complete and the
   judge says FAIL. A row that is not complete is not a control that noticed something: it fails.
5. A protocol counts as shown only if all of its rows pass. The whole run is PASS only if every row passes. A row without its files fails.
```

Each protocol has the judge that its partner's author wrote. The authors agreed on one rule for all of them: an exchange is right when the partner got exactly what the text says, bit for bit, the computer got exactly the reports that the text says, and every time of the chip that the text limits lies in its limits, as far as the microcontroller can measure it. Where a text can be read in more than one way, `notes/<id>.md` says how the author read it.

### The judge of inv_w1, `judge/w1.py`

```
python3 -I judge/w1.py <truth.json> <partner log> <computer log>

An exchange is right when every start of the node came and ended as the text says, the partner read exactly the characters of the
text, every time of the node lies in its limits, nobody drove W where it must be quiet, and the computer got exactly the reports
of the text.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 0.1 us) after it, so a time between two edges that somebody drives
is wrong by at most 0.1 us in each direction (LOOK). W is let go, not driven high, and is seen high 0.1 to 0.2 us later; where such
a rise is one of the two edges, 0.15 us are allowed in that direction (RISE).

A frame that waits for the free wire has to start 1500 to 1600 us after the last rise (section 8), if the computer has given its
command and has taken the report before. "An absent computer may thus delay the start": the computer is held for a few ms now and
then, and nobody sees that on the wire. So a later start is counted (late_starts), and it is wrong only when more than four and more
than a quarter of the waiting frames are late, or when all frames after the same report are late, three at least.
```

### The judge of Slowtail (inv_w2), `judge/w2.py`

```
python3 -I judge/w2.py <truth.json> <partner log> <computer log>

Numbers in brackets are sections of specs/w2/spec.md. notes/w2.md says why the limits are widened.
```

From `notes/w2.md`, "Widening of the limits in the judge":

- Changes of the answer: 60 ns plus 14 ticks (97 ns), because `record` notes a change 0 to 14 ticks late.
- Start of the answer: 8 us minus 4 ticks, 20 us plus 18 ticks (125 ns), because the end of the request is known to 4 ticks and the look can be 14 ticks late.

### The judge of inv_cd, `judge/cd.py`

```
python3 -I judge/cd.py <truth.json> <partner log> <computer log>

An exchange is right when the partner read exactly the request of the text, the node clocked exactly the answer pulses of the text,
every time of the node lies in its limits and the computer got exactly the report of the text.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 0.1 us) after it, so a time between two edges that somebody drives
is wrong by at most 0.1 us in each direction (LOOK). A wire that is let go rises through a resistor and is seen high 0.1 to 0.2 us
later; where such a rise is one of the two edges, 0.15 us are allowed in that direction (RISE).

A request whose command waited has to start at the latest 500 us after the line is free and the report before it has reached the
computer (section 9). The computer is held for a few ms now and then, and nobody sees that on the wires. So a later start is counted
(late_starts), and it is wrong only when more than four and more than a quarter of the waiting requests are late, or when all requests
after the same report are late, three at least.
```

### The judge of inv_od, `judge/od.py`

```
python3 -I judge/od.py <truth.json> <partner log> <computer log>

Numbers in brackets are sections of specs/od/spec.md. notes/od.md says why the limits are widened.
```

From `notes/od.md`, "Widening of the limits in the judge":

- 14 ticks (97 ns) on every time that is read, because a change is noted 0 to 14 ticks late; 18 ticks for the rise after a hold.
- 0.2 us where a limit ends with a wire that is let go: it needs 0.1 to 0.2 us to be high, and the text says "at once".
- Times after the partner's own last rise: 4 more ticks, and 0.1 us because the partner counts with a rise time of 0.1 us.

### The judge of Longburst (inv_cb), `judge/cb.py`

```
python3 -I judge/cb.py <truth.json> <partner log> <computer log>

An exchange is one request with the commands before it. It is right when the replies to the commands and the reports of the request
are exactly those of the text, the answer frame has exactly the bursts of the text (or there is none), its time count is right, every
time of the node lies in its limits, and ANS is quiet everywhere else.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 0.1 us) after it, so a time between two edges that somebody drives
is wrong by at most 0.1 us in each direction (LOOK). ANS is let go, not driven high, and is seen high 0.1 to 0.2 us later; where such
a rise is one of the two edges, 0.15 us are allowed in that direction (RISE).
```

### The judge of inv_dp, `judge/dp.py`

```
python3 -I judge/dp.py <truth.json> <partner log> <computer log>

Numbers in brackets are sections of specs/dp/spec.md. notes/dp.md says why the limits are widened.
```

From `notes/dp.md`, "Widening of the limits in the judge":

- 14 ticks (97 ns) on every time that is read, because a change is noted 0 to 14 ticks late.
- 8 more ticks (56 ns) on the time after E, because my own changes are up to 8 ticks off their place.
- Release of the node: 21 ticks (146 ns) on the upper limit instead, because a released wire needs 0.1 to 0.2 us to be high.

### The judge of inv_ds, `judge/ds.py`

```
python3 -I judge/ds.py <truth.json> <partner log> <computer log>

An exchange is right when the request came bit for bit as the text says, the computer got exactly the report that the text says, and
every time of the node that can be seen lies in its limits. The partner's own answer must also be the one of the list.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 97 ns) after it happened. A difference of two noted times is
therefore wrong by up to 97 ns, and the two clocks may differ by 100 parts in a million (20 ns over a frame): WIDE = 0.12 us.
```

### The judge of inv_fd, `judge/fd.py`

```
python3 -I judge/fd.py <truth.json> <partner log> <computer log>

An exchange is one transfer with what follows from it, or one mistake of the computer. It is right when ND was at the right level at every
CK fall and changed between the clocks only when the text says so, every such time lies in its limits, and the computer got exactly the
reports that the text says.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 97 ns) after it happened, never before, and its SEL edge comes 0 to 4 ticks
(28 ns) after the time that it counts from. So a noted time is up to 0.125 us too large: the upper limits are widened by WIDE = 0.13 us, the
lower ones by 0.03 us for rounding. The two clocks may differ by 100 parts in a million. ND goes high through a resistor: 0.1 to 0.2 us more
for each change from low to high.
```

## What was measured before

- First development run, 27 December, 08:31 to 08:42 (`inv_wires_dev_c16c4d8b_20261227_0831`): 36 rows, 29 of them as they must be. Each list of right exchanges and each list with faults had 20 exchanges. w1, w2 and cb were right in every row. dp had 20 of 20 and 20 of 20 right, and one of its two controls did not pass. The other four, right exchanges first, then the list with faults: cd 3 of 20 and 8 of 20, od 20 of 20 and 13 of 20, ds 20 of 20 and 18 of 20, fd 0 of 20 and 4 of 20. All their controls were marked as noticed, but in these four that shows nothing, because the right program had failed as well. 160,047 times of the chip were checked in the rows with the right program, and 61 were outside their limits, all of them in cd.
- Recording, 08:44 to 08:50 (`inv_wires_ila_c16c4d8b_20261227_0844`): five rows of 20 right exchanges, made for pictures of the signals inside the FPGA. It had the same files as the first run and is no test. Its logs were read with the judges all the same: w2 20 of 20, od 19, ds 19, cd 4, fd 0.
- Second development run, 09:01 to 09:11 (`inv_wires_dev_c16c4d8b_20261227_0901`), the same 36 rows with other seeds: 32 of them as they must be. w1, w2, cd, cb and dp were right in every row, 20 of 20 and 20 of 20, and all their controls were noticed. Not as they must be, right exchanges first, then the list with faults: od 13 of 20 and 20 of 20, ds 20 of 20 and 19 of 20, fd 0 of 20 and 4 of 20. 148,938 times of the chip were checked, and 11 were outside, all of them in od.
- Third development run, 09:52 to 09:57 (`inv_wires_dev_c16c4d8b_20261227_0952`), only od, ds and fd, with 100 exchanges in each of the six lists: all 14 rows as they must be. od, ds and fd had 100 of 100 and 100 of 100 right, all eight controls were noticed, and none of 66,885 times was outside. The programs, lists and judges of the other five are byte for byte those of the second run; they were not run on the board again.
- First cause: the partner's code ran from the flash memory of the microcontroller, which needs four wait states at 144 MHz. The simulation had counted none. So the partner looked and acted too late, in cd, od, ds and fd. Since 08:58 the code runs from the CCM SRAM of the microcontroller, without wait states (`g474/g474_flash.ld`, `g474/startup.c`). cd was right after that; nothing else had changed for it.
- Second cause: Linux on the FPGA board could hold the program that plays the computer (`board/pump.c`). The longest hold in the first run was 15.1 ms, and the lists were made for 5 ms. The program had asked for real-time priority, but the kernel refused it to the process group of our login. Since 08:58 the program first moves itself into the root group. It then had the priority in all 50 rows of the second and third run, and the longest hold was 0.64 ms and 0.22 ms. No wrong exchange of the first run was traced to a hold.
- Third cause: the calls of `wires.h` take more clocks than the partner's authors had been told. The harness author had counted them from the assembly and was wrong: `wait_change`, for example, returns 21 to 32 ticks of 1/144 us after a change, not 9 to 19. ds therefore prepared a change only 38 ticks ahead, and it needs 45. fd was 13 ticks ahead instead of 45, and its clock was high or low for 116 to 137 ticks, where its judge wants 106 to 124. od noted the rise of CLK after its own hold about 11 ticks late, so the high time after it looked like 1.06 us, where the judge wants 1.065 us or more. In the simulation the failure of od comes out only if the FPGA also sees this slow rise earlier than the microcontroller does. That is likely, because its threshold is lower, but it was not measured.
- What was changed for the third cause, in place since 09:49: in od, ds and fd the calls are compiled into the program instead of being called. od notes the rise after its own hold to 2 ticks (`wires_free_rise`). The clock of fd follows fixed times; its author wrote that. The harness author did the rest. Unlike the three authors, the harness author has the chip's programs at hand, because the images are built from them. In od and ds only two things changed: how the calls are compiled, and the moment at which od notes that rise.
- Since 09:28 the simulation runs the machine code of the partner's image itself, with clocks for each instruction that were fitted to the measured calls. With the programs of the second run it shows the failures of ds and fd as the board did: 19 of 20, and 0 and 4 of 20. The 14 rows of the third run were simulated too, and in every row the number of right exchanges is the same as on the board. Longer lists with the present files: cd, od, ds and fd 300 of 300 right exchanges each, cd and fd 200 of 200 of the list with faults. For w1, w2, cb and dp the long lists were simulated only with the old time model and, for w2, cb and dp, with the shorter waits: 300 of 300 and 200 of 200 each.
- Not changed since before the first run on the board: the texts of the protocols, the programs of the chip, and the eight judges with all their limits (`judge/<id>.py`).
- Changed in `judge_inv.py`, at 08:58: a control row may have errors in the computer's script, that is, commands that the chip did not take. The first run had marked `ctl_dp_store` as failed for this reason alone, although the judge of dp had noticed the mistake (52 of 200 exchanges right). A chip with a planted mistake may refuse commands. For rows with the right program such an error is still a failure.
- Changed in three lists, at 08:58 and 08:59, so that a hold of the computer of up to 18 ms does no harm: `lists/w2.py` leaves 22 ms instead of 9 before a request that needs a load. `lists/dp.py` leaves 19 ms instead of 6 behind two answers that are given at once. `lists/cb.py` leaves 26 to 33 ms instead of 13 to 20 before a command, and at least 18 ms more when more than four bytes wait. The list of fd was not changed. In the simulation with the old time model and with holds of 14 to 15 ms put at chosen places, fd lost 39 of 100 right exchanges and 30 of 100 of the list with faults, and the other seven lost none. The board has not shown such holds since the program has its priority.
- Changed before the first run on the board, at 07:56 and 08:22: `lists/dp.py`. In one kind of exchange the computer gives two answers at once, and the rest of the second one waits with the computer. The partner then sometimes asked again less than 5 ms later. In one run of the simulation the computer was held just then, and 296 of 300 exchanges came out right. The list had asked too early. Since then it waits after such a pair.
- Changed before the first run on the board, at 07:15: the partner's program of cd. The wire W1 rises slowly, and the partner noted the rise of DATA after a request up to 0.1 us late. In the simulation with a rise of 180 ns this made 2 of 300 right exchanges look wrong. The program now looks more often at this one moment.
- The wires, measured with `g474/rise.c` before the second and third run: W0 is high 97 ns after the partner lets it go, W1 after 146 ns. The partner's pins on both have their internal pull-ups on. The program prints the numbers of the simulation beside its own. Those are still the old ones, in this run too, because we did not want to put a program into the run that the board has not seen. They have no part in a verdict.
- Known and left: in the simulation of 300 right exchanges of fd our partner was once outside the text. In exchange 33 PD went high 2,007 ns after the rise of SEL, and 2,000 are allowed. The judge does not look at this change.
- Known: the clock of cd in the recording of 08:44, sampled every 20 ns inside the FPGA. All 130 periods in it are 2,480 ns from fall to fall, and each low time is 1,240 or 1,260 ns. The text wants 2,500 and 1,250 ns, each within 100. The judge had read 2,174 to 2,736 ns and 1,049 to 1,479 ns from the partner's log of that row. That was the partner's late looks.
- Known and left: the judge of ds takes the time of a command from the log of the computer. If the program there is held for more than about 0.16 ms between giving the last byte of a command to the chip and noting the time, a right request can look too late. The longest right start in the development runs was 842 us, and the judge allows 1,010. In the recording of 08:44, without the priority, this happened once (1,062 us). Holds of up to 0.24 ms were seen in rows of ds since then, but not at this place. If it happens in the run, the row stays a FAIL.
- Four of the 24 planted mistakes are not used; the list is above. Three of them cannot show on this bench. `cb_bug2_waits_for_computer` needs a computer that leaves its reports in the chip, and ours takes them at once. `dp_hold` and `fd_bug_not_busy` need a command that is complete within a moment of 13 us and of 0.1 ms, and our computer does not see the wires, so it cannot aim. The fourth, `cd_bug1_status_order`, could show. It is left out because the partner's author had seen its name.
- The copy of `inv_fd` with the two other pin numbers (`chip/fd_wires.pe`, SHA-256 a221fe98): the frozen tests of the protocol, with the same change of pins in their bench (`chip/fd_proof/test_inv_fd.diff`), ended with PASS, 14 of 14. As a check of that bench, the frozen program with its old pin numbers (0df2c0ad) was run in it with 2 of the tests: 2 of 2 failed, as they must.
- A first text was stamped at 10:04:32 on 27 December and replaced before the run (`superseded/PREREG_inv_wires.md`). Three notes of the authors still named the old waits (w2, dp, cb), and one sentence said that the measuring program had been corrected, which it was not. The rows, lists, programs, limits and rules are the same.

The development runs are kept beside the run. No number of theirs is used for a claim.

## What it cannot show

- An FPGA is not the chip. The microcontroller and the wires are one example each, with 3.3 V levels.
- Two authors can misread the same sentence in the same way. Then the chip and the partner agree, and the text is still not followed.
- The partner sees a change on a wire up to 0.1 us after it happened. A time of the chip that is wrong by less than that is not noticed. The program on the FPGA board that plays the computer can be held for a moment now and then, and the wires do not show that. So a single late report, or a single start that waited for that program, is only counted; in inv_w1, inv_cd, inv_od, inv_ds and inv_fd many late ones are a mistake of the chip, and in the other three they are not judged.
- The lists hold only mistakes that this partner and this computer can make.

## The files

The plan: row, id, key in images_inv.json, kind, seed, n, seconds   (seeds from SHA-256 of "756e904e4bef049258fc4dff1693c5f761896b7192a2b4e38475f3c611145903 <row>", controls with fixed lists)

| File | SHA-256 |
|---|---|
| plan_main.tsv | `8f768afaa4cab8addee45f4ebb0706d11f2335b0dabc276b9236ffba6bd1fb3d` |
| run_inv.sh | `0365e9084c3a564679cfe228a758dbb2f038dfba6aeb01be9ce7243654ef3a89` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| judge_inv.py | `d99a3c8856862c36478101867ad01bf0794e50fad749fccaa2cecfd5148064f6` |
| make_plans.py | `295e529e0dce55409ef3e14f82900ef5973b2f0f81a3794321b0b6d9f66a63c1` |
| chip/images_inv.json | `3950efa2efa7a9117ef8d41fef3753d0e4dbf47d9bd76ac12f7a67eb62881f0c` |
| board/build.sh | `6501d6bd5b661a88b45c4520421ab064a154df63141445823cf7bd2aca9e9dc4` |
| board/build/pump | `38f1e41105d2353603ab4aaea24ccc2ffc99b64e668b813f23eb676a03e7327d` |
| board/inv_board.py | `07b89a48faaeef01b6c5b16d696c3da8a33d1d3e385be389ad7648cc773c14dd` |
| board/pump.c | `82f1eda4d81104ddfb8935618e4ddef19d64be87022762c1e5c9562e3aefee3e` |
| board/pump_core.h | `3bee7b835cf2cb8b8f536814f721d00e837f17fd5cb48bc041269d8ad13b9ad0` |
| chip/fd_wires.pe | `a221fe984d7d483fe2b03174c2a607342ac04db3345fdbf9e1a954d252e07ad2` |
| chip/fd_wires_bug_65th_clock.pe | `90d712d939e15137c5257905c896dcb03832eb423c86309e31a878e61e108af4` |
| chip/fd_wires_bug_drop_early.pe | `094a0fee946d00761cc452698048b4306f1ebed57a19ea53675cf011a1ae96ab` |
| chip/fd_wires_bug_not_busy.pe | `de0b3567efcd91b3296484f5fc932aa8e533d2a2437c871b089a69dbddc43195` |
| chip/make_images.py | `d49b7ce44bac3e46a7c6c53689734c046083908d4111d3e58d16afdfaf97b7bf` |
| g474/build.sh | `3e222dd461f23f13529a2666b55f38a6c4e50b89d8afbb274a76437da05ef9b0` |
| g474/build/g474_uart_scope3_unit_flash.bin | `cfd1f8c298e74bcb6aee80288dd8299d247bf073d0f0306e59ee19bf0f32eb2c` |
| g474/build/rise_flash.bin | `d89863b3288633057dee75b9b169a03fc1312e6bb46184b7fee0536efbff5d95` |
| g474/console.h | `ad865c40629250d2fbaa1f1f77fffce5a2449a8eedfe05e0189754079003077c` |
| g474/console_g474.h | `dace53e108aebc4060134a3a93da7ac6f3203aadc85db3dd8cc98e702ea8bb08` |
| g474/console_text.h | `822fbbbeeccf63c4398bf4f2f59aabd8ddc9a90167b0b6fc42e34ff5f7b7e473` |
| g474/g474_flash.ld | `24093e56a82ca679d9864f63005f5ebd30004e80b5e21bbe1ec845a838790dbe` |
| g474/rise.c | `eb0956eb0bc13c7db2b333e89ca1304144cb8ddff88486ffc02d69279c24d8a8` |
| g474/startup.c | `ea0e16e2a5e2227377d7d5051780ac8064a04dc06b71138d36da0ad82957fbba` |
| g474/wires.h | `7a6cfa2418c2ab8d26fcac96b90cdcd4f9a3876c3ad76e0b532d5da7ad38ab3c` |
| g474/wires_g474.h | `a8e0b755126676908f35d6af85a97dc6c2ac29278d000bd63e7e9e8e82df3f19` |
| pc/bench.py | `6962f5700e18f58c2a25a3ad3377faafb680e65a27144a6d85430c43baf3f1d3` |
| pc/inv_pc.py | `693e610dee5ebba9955240d1f84f91694a65d6602b6960016a813f811b8be2f6` |
| g474/inv_w1.c | `ac83fff8332120bbd383e4f385c9eacedc300edb8be370c67b0fa3b6e402ad72` |
| g474/build/inv_w1_flash.bin | `2b986b233b084b6616ee3f0301cebe974fe773cb53dc492b16b7305c72e1f2f9` |
| lists/w1.py | `19053627dead6809588f107d30edf12702b3451e828ffc944253ee612f7c5064` |
| judge/w1.py | `3737c47322be5fb5029a4d3810608edecace85ffc96ee8c66c116dae47a9420c` |
| notes/w1.md | `b836958a9715dc51fa17764682a02d33d0be646f9e940112801be19b2bb1c069` |
| g474/inv_w2.c | `95632dc68ecf3f282e0985f39ef4fec7bf5fff2e2e1dc02b0320719c9f02e816` |
| g474/build/inv_w2_flash.bin | `c208b6d01710159cd81ff462708aacad6e6dd8c9b1513b2d6ffc5fed60f886b5` |
| lists/w2.py | `d66fbe4833b41a10f19861aee11e3351f9659c0aa449dd8af412b183f13efd36` |
| judge/w2.py | `bd6cb1f891355e315d91293e3b71d1da35a49582f0a9d03556813d9a3e2a33a7` |
| notes/w2.md | `7a8c54eac6814b91ed800c64d9d8ae8cfc2087c738d6c6ca9bd289694b77f504` |
| g474/inv_cd.c | `23443c6db569ed29a8e58cfab689d139e67868019283c4c81e8a4377d323d8f6` |
| g474/build/inv_cd_flash.bin | `81c918c3aea0f06b07ce5804623015a2a13cf8c037152e98151368500c6d0e52` |
| lists/cd.py | `47b32c3251e26d09a6a9d49113cf7cec52502cf252863d5a0028df7071cb1ea0` |
| judge/cd.py | `7a2a451747e28441f747701087a727bc3b57885346c661d7db886c9b3ed728d1` |
| notes/cd.md | `c4cd6b2931ecf40f6c27303e1c4c03eccfb3caf109a99f417f3cedfc56fb3c20` |
| g474/inv_od.c | `b3b99067f4ed20856735cdc8a61c87a83403f391458fcc3b022f3f33ddbd704f` |
| g474/build/inv_od_flash.bin | `fef2cb2269c111d50ba9873d96d9e99c6c16f81cb4db3123f5a036f6b31a3f68` |
| lists/od.py | `31ea8c0ed06e49a71f51b999099b4a9a9dacf2e15819f050b7da4000cb088357` |
| judge/od.py | `7c8ba6410f3496d4cab45f9401d185e869be975f7c68a4bdfa227d4711e113d6` |
| notes/od.md | `d2b50358ed54e780697e7d796e2fdb740c414c4733ea40966ab23d6aba165153` |
| g474/inv_cb.c | `feceec6c3f2e28c59ec216ebda7fe34ff4f378d02b1c9ffb646ebe9d99407ea2` |
| g474/build/inv_cb_flash.bin | `d694a29daba68b2bbea11763513e265d7abc147866800db146e7b38cab8a7d26` |
| lists/cb.py | `624226079d06c6511fc08b13b1cbce06f13da9be62e82c1559379b4a7fe035df` |
| judge/cb.py | `90a01b5e03623dc5d857703429297db1940decb2740196afebc7289fc52fbc32` |
| notes/cb.md | `494784071cb0644dc50281784286700de45edb59d7426d92161f8ff18275954b` |
| g474/inv_dp.c | `b120e41cdb1685ed09689907001ef19a07d3f6a629fc4ada21f9f27557ca2c59` |
| g474/build/inv_dp_flash.bin | `581c606ce89ffd5421f0788d6f328630806aa0528205c4c776cc926f32840a7d` |
| lists/dp.py | `e207ef3878b1f6b8be89ff893e1e94d18d01a259e199dab5e4b6f9b954084101` |
| judge/dp.py | `5dd487e81e3c29ed514d6d09d7f252312ce65642833043c088c4b44e67887799` |
| notes/dp.md | `0111a91cd01058988ee2e3d543eaea449073802fefe9dab9d046e90b4d8835e7` |
| g474/inv_ds.c | `18783a87bd88d366e54f7ade4d6035defb8a9f8d0f2ac51e0176daca349b6b85` |
| g474/build/inv_ds_flash.bin | `9f5dbb83bbe32e59ec120d2bc753a59fc967b686d7233e93efbcb76928af4cc5` |
| lists/ds.py | `9c76932d1f24e75de24a8302d3a7f377b67b029e278f9ffe24410b3613c6a3fd` |
| judge/ds.py | `24272a8fa66523745b46e249a042f270d247f7b5086f3dd82c59aea002b07c8f` |
| notes/ds.md | `81f9c84997467b1d2127a1e48e98b6e0dcab987725a151335425c6812c7359cd` |
| g474/inv_fd.c | `12471cae768ec9a1185913f55d26abdd3760fe16fcb0c51787db385b04d99539` |
| g474/build/inv_fd_flash.bin | `c4157c1048d5c8dca0af2ff08b91876a32b810f73810ba1d36e1a4d006b82e93` |
| lists/fd.py | `b527d05578c32d0e854e5196bdbd61bcd15d71d33457eb3fef0b175e9da72640` |
| judge/fd.py | `93ad99bbfcd2ee8a96a2022decf4d72f081ad55b44989708e5bbc1e1cecb223c` |
| notes/fd.md | `eb253eb8a5fdf58308335291dead51bcb39c9ca0ddde80a43bfd19bce60b403c` |
