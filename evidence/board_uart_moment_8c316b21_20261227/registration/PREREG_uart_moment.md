# Registration: when does a UART receiver read a bit?

Written 2026-12-27 10:07 (KST), before the run. A time stamp (`PREREG_uart_moment.md.ots`) proves that this text and the files of the table at the end existed before it.

Parts registered here: g474, conv

## The question

A UART receiver gets no clock from the sender. It takes the falling edge of the start bit and then looks at the line by its own clock. When does it read each bit, and how often does it look? The chip finds out from outside, with one low pulse:

- The chip sends a low pulse of length L. The receiver takes the falling edge as a start bit. Every data bit that it reads inside the pulse is a zero. So the character is FF, FE, FC, F8 and so on down to 00. Something behind the receiver sends the character back.
- The chip changes L by 20 ns at a time (one step). The length at which one more zero comes back is the time from the start edge to the read of that bit. The chip does this for each of the eight data bits.
- A receiver that looks N times in a bit notices the start edge up to 1/N bit late. So there is no sharp length but a zone. In it the answer is sometimes the one and sometimes the other. The zone is 1/N bit wide, so its width tells N.
- The eight zones lie on a straight line. Its slope is the bit time of the receiver, in clocks of the chip.

Another entry finds the sample point of a UART device in simulation, by changing its own bit rate. Here one low pulse gives all eight reads and the number of looks in a bit, on hardware.

## Who is tested

**Part `g474`: the USART of an STM32G474 microcontroller, over the wires of a breadboard.** ST's manual RM0440 says when it looks. So this part checks the method: the chip must find what the manual says.

**Part `conv`: channel D of an FT4232H, a finished USB serial converter on the FPGA board.** Its data sheet names only "a x16 or a x10 clock" for the baud rates. It does not say when the part reads a bit, and we found it nowhere else. On the PC a small program sends every character back. We predict no place of the read here that could pass or fail. What the chip finds is reported with its uncertainty, or as "no answer".

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. One of its four small processors sends the pulses, another one counts the answers (`chip/uart_moment.pe`).

## What the manual says about the microcontroller

RM0440 Rev 9, 40.5.6 with figures 570 and 571 and table 373: the receiver looks at the line 16 times in a bit, or 8 times with the bit OVER8. Look 1 is the one that sees the start edge, so it comes 0 to 1 look after the edge. With 16 looks a bit is what two of the looks 8, 9 and 10 say; with 8 looks, two of 4, 5 and 6. With the bit ONEBIT it is one look in the middle. Our pulse has only one rising edge, so two of three looks always say the same as the middle one. The middle look (9 of 16, or 5 of 8) comes exactly half a bit after look 1.

So data bit j is read j + 1.5 bits after look 1. The zone of bit j goes from j + 1.5 bits to j + 1.5 + 1/16 bits after the start edge, or to j + 1.5 + 1/8 bits with 8 looks. We wrote this down before the first program and the first run. In steps, for the exact 144 MHz of the microcontroller and 50 MHz of the chip:

| Setting | Baud | Looks | A bit is | Bit time | Zone of bit 0 | Zone of bit 7 | Width |
|---|---:|---:|---|---:|---:|---:|---:|
| `57600_x16` | 57,600 | 16 | two of three looks | 868.056 | 1302.1 to 1356.3 | 7378.5 to 7432.7 | 54.25 |
| `115200_x16` | 115,200 | 16 | two of three looks | 434.028 | 651.0 to 678.2 | 3689.2 to 3716.4 | 27.13 |
| `115200_x16_one` | 115,200 | 16 | one look | 434.028 | 651.0 to 678.2 | 3689.2 to 3716.4 | 27.13 |
| `115200_x8` | 115,200 | 8 | two of three looks | 434.028 | 651.0 to 705.3 | 3689.2 to 3743.5 | 54.25 |
| `230400_x16` | 230,400 | 16 | two of three looks | 217.014 | 325.5 to 339.1 | 1844.6 to 1858.2 | 13.56 |
| `460800_x16` | 461,538 | 16 | two of three looks | 108.333 | 162.5 to 169.3 | 920.8 to 927.6 | 6.77 |
| `921600_x16` | 923,077 | 16 | two of three looks | 54.167 | 81.2 to 84.6 | 460.4 to 463.8 | 3.39 |
| `921600_x8` | 923,077 | 8 | two of three looks | 54.167 | 81.2 to 88.0 | 460.4 to 467.2 | 6.77 |
| `ctl_slow_2pct` | 112,941 | 16 | two of three looks | 442.708 | 664.1 to 691.7 | 3763.0 to 3790.7 | 27.67 |

`ctl_slow_2pct` is a control. The receiver's bit is 2 % longer than the chip is told; the table shows where the zones really are.

**A correction that is measured, not fitted.** On this bench a rising edge reaches the microcontroller later than a falling one: an earlier run showed 28 to 49 ns. A pulse is then longer at the pin than the chip sent it, and all eight zones come too early by this time. So a timer of the microcontroller measures pulses of three lengths on the same pin, before and after the other runs. The judge moves the zones of the table by what this timer says, and takes the ratio of the two clocks from it. Nothing is fitted to the zones.

**Why a tolerance of 2 steps.** With a model of the receiver, all 1,440 ends of 90 runs lay at the true end of the zone or 1 step inside it (`sim/results/tolerance.txt`). A length 1 step inside the zone gives the rare answer so seldom that it can be missed. One more step is for the bench. There the receiver looks only at the beats of its own clock, and the rising edge jitters: in the earlier run 60,000 pulses of one length spread over 3 periods of 144 MHz, which fits a standard deviation of 0.2 to 0.4 periods. With both in the model and 0.4 periods, all 1,440 ends lay within 1 step of the true end. With 1.4 periods none was more than 2 steps off, with 2.8 periods 139 of them were. Of 20 whole simulated runs of the microcontroller's plan, all passed with 0.4 and with 1.0 periods, 19 with 1.4 and none with 2.0. So the limit holds up to a jitter of about 1 period, and not much further. At 921,600 baud 2 steps are 3.7 % of a bit, at 57,600 baud 0.23 %.

## What we expect of the converter

These are expectations, not rules. The Linux driver sets the bit time in steps of 1/96 us and has the comment "hi-speed baud rate is 10-bit sampling instead of 16-bit". So 10 looks in a bit are the first candidate and 16 the second. The deciding look should lie near the middle of the bit. In steps, without a late edge:

| Speed | Set by the driver | Bit time T | Zone of bit 0 from, if look 6 of 10 decides | Look 5 of 10 | Look 9 of 16 |
|---|---:|---:|---:|---:|---:|
| 57,600 | 57,588 | 868.229 | 1302.3, 86.82 wide | 1215.5, 86.82 wide | 1302.3, 54.26 wide |
| 115,200 | 115,246 | 433.854 | 650.8, 43.39 wide | 607.4, 43.39 wide | 650.8, 27.12 wide |
| 230,400 | 230,216 | 217.188 | 325.8, 21.72 wide | 304.1, 21.72 wide | 325.8, 13.57 wide |
| 460,800 | 461,538 | 108.333 | 162.5, 10.83 wide | 151.7, 10.83 wide | 162.5, 6.77 wide |
| 921,600 | 923,077 | 54.167 | 81.2, 5.42 wide | 75.8, 5.42 wide | 81.2, 3.39 wide |
| 2,000,000 | 2,000,000 | 25.000 | 37.5, 2.50 wide | 35.0, 2.50 wide | 37.5, 1.56 wide |
| 3,000,000 | 3,000,000 | 16.667 | 25.0, 1.67 wide | 23.3, 1.67 wide | 25.0, 1.04 wide |
| 112,941 (control: the chip is told 115,200) | 112,941 | 442.708 | 664.1, 44.27 wide | 619.8, 44.27 wide | 664.1, 27.67 wide |

- Bit j lies j bit times later. The bit time in the table is the one that the driver sets. The two crystals may differ by some 100 ppm; that is far less than the judge's limit.
- We have not measured the edges on this line. A late rising edge moves all zones to smaller lengths by a fixed time; we expect 0 to 3 steps. The place of the read is a share of the bit and grows with the bit time. So the seven speeds separate the two. A fixed delay inside the converter that only the start edge has would look the same as a late edge.
- At 2,000,000 and 3,000,000 baud a zone is only 1 to 3 steps wide. One speed alone cannot tell 10 looks from 16 there. The slow speeds tell it.

**What counts as "no answer".** The rules below name the conditions for each of the four answers (place, late edge, number of looks, which look). In short: too few good speeds, speeds that do not lie on one line, or a number of looks that is not close to one whole number. "No answer" is a result and is told as one. It does not make the run fail, and no limit is changed after the run.

**Changed before the registration** (2026-12-27 08:35 KST, no value from the board was known). The number of looks counts when it lies within 0.25 of a whole number and its 95 % interval stays below 0.5 to each side. Before, the interval had to hold exactly one whole number. A perfect receiver with 10 looks then got no answer in 5 of 40 simulated runs without jitter and in 1 of 40 with 3 ns of jitter. The judge prints the number and its interval in every case, so a reader can apply the old rule.

## The run

- `UM_GO=1 bash run_um_g474.sh`, once: 51 rows. Eight settings and the control, 5 rounds of them, and 6 rows for the timer. About 4 minutes of measuring.
- `UM_GO=1 bash run_um_conv.sh`, once: 40 rows. Seven speeds and the control, 5 rounds of them. About 5 minutes of measuring.

One row is one search for all eight zones. For each bit the program halves the interval until it is inside the zone. Then it goes down and up in steps of 20 ns, until 3 lengths in a row gave only one answer. Each length gets 100 pulses, and up to 600 while all answers are alike. From one start edge to the next it takes 11 bit times plus a random part, so that the looks of the receiver meet the pulses in every phase. The random numbers start from a hash of the row's name, so nobody picks them. A burst of 100 pulses with a missing or an extra answer is thrown away, counted, and sent again.

If a tool fails (the cable, the debugger, the board's network, the USB port), the whole part is started again once, and both attempts are kept and told. A wrong zone is not a tool failure. It stays a failure and is told as one.

## The rules

`judge/judge_um.py` gives the verdict from the raw counts:

```
usage: judge_um.py g474 <evidence folder>      last line UM_JUDGE g474 PASS | FAIL | INCOMPLETE
       judge_um.py conv <evidence folder>      last line UM_JUDGE conv PASS | FAIL | INCOMPLETE
       judge_um.py selftest                    the judge must refuse every planted fault
It reads plan.tsv, run_main/<row>.board.txt (every record of the chip) and run_main/<row>.partner.txt (what the receiver's side counted).

A step is 20 ns, one clock of the chip. A pulse of S steps was still read with j zeros every time, one of E steps with j + 1 zeros every time.

Rules for every run, both receivers:
  complete   the chip ended by itself, every record is there, every burst adds up, no late flag, no refused memory access; the chip's own S and E are
             those that its raw counts give (judge/um_rec.py check); the settings in the chip are those of the plan
  return     no character was lost or changed on the way back: the receiver's side counted as many as the chip

Rules for the microcontroller:
  timer      its timer saw every pulse of the six "width" runs, and the six mean widths lie on a straight line to 0.5 periods of 144 MHz.
             The line gives a = periods in one step and late = how many steps longer a pulse is at the pin than the chip sent it
  zones      bit time T = divisor / a. Zone of bit j: from (j + 1.5) T - late to (j + 1.5 + 1/16) T - late, with OVER8 = 1 to (j + 1.5 + 1/8) T - late.
             S is at most TOL = 2 steps from the last whole step before the zone, E at most 2 from the first whole step after it. All 16 of each run
  noise      with ONEBIT = 1 the noise flag was never set, with ONEBIT = 0 it was
  control    ctl_slow_2pct: the receiver's bit is 2 % longer than the chip is told. All 16 ends must be more than 2 steps from the zones of the told
             bit time, at most 2 from those of the real one, and the measured bit time must be 2.00 % longer than the told one, to 0.05 %

Rules for the converter (nothing is predicted about when it looks):
  line       the middles of the eight zones lie on a straight line to 2 steps
  bit time   the slope is the bit time that the driver sets, to 0.1 % and 0.15 steps
  repeats    the first zone starts at the same place in every round, to 2 steps
  control    ctl_slow_2pct: the slope is 2.04 % longer than the bit time that the chip is told, to 0.1 %
Answers for the converter: reported, they do not change the verdict. Only good runs count, and a speed counts when at most one of its rounds is not good.
T is the bit time in steps. The uncertainties are 95 % intervals: the larger one of the spread between the rounds and the misfit of the speeds.
  place, late edge   start of the zone of bit 0 = (1 + p) T - late, one line through all speeds. p is where in a bit the earliest read lies; late is how
                     much longer a low pulse is at the converter than the chip sent it. No answer: fewer than five speeds count, or the slowest of them
                     is less than eight times slower than the fastest, or a speed lies more than 1 step from the line
  looks              width of a zone = T / N + rest, one line through all speeds. No answer: a speed lies more than half a step from the
                     line, or N is more than 0.25 from a whole number, or its interval reaches 0.5 or more to one side, or the width does not grow
                     with the bit (less than T / 40; then the receiver starts its clock anew with every start edge). N and its interval are printed in
                     every case; only for a width that does not grow the judge prints the slope instead
  which look         p N + 1, counted from the look that sees the start edge as look 1. No answer: no N, or more than 0.25 from a whole number

PASS: every row of the plan is there and every rule holds. INCOMPLETE: a row is missing or was cut off, and nothing else is wrong.
```

## What was measured before

- Before any run on the board the chip's program ran in simulation: the submitted RTL against models of a receiver with 16, 8 and 10 looks in a bit, each with a clock of its own (up to 2 % off) and a random phase. In all 18 runs the found zones were right to 1 step. The three planted mistakes were noticed: a receiver that looks 1/16 bit later, one that loses characters, and one whose clock is 2 % off (`sim/results/sim_um.txt`).
- Both runners ran from start to end against a simulation of the bench, with a short plan (`sim/dry/`, results in `sim/results/`). The microcontroller's real program ran in it, on a model of the registers that it uses. One mistake was found there and repaired before the first run on the board: the program did not answer when it was asked for its counts.
- The development run of 2026-12-27, 09:59 to 10:03 (folder um_g474_dev_c16c4d8b_20261227_0959, 10 rows: one run of three of the settings, the control with a clock 2 % off, and the timed pulses twice) ended with PASS. The start of the first zone lay at 0.494 to 0.499 bit (the manual says 0.500), the looks were 1/15.9, 1/14.8 and 1/7.6 bit apart (1/16, 1/16 and 1/8), and all 48 ends of the zones lay at the expected step or one step before it. The control was noticed: a bit longer by 1.995 % was measured. 1,600 pulses of one length differed by 2 or 3 clocks of the microcontroller's timer (6.9 ns each). A pulse is 33.4 ns longer at the pin than the chip sent it, because the line rises more slowly than it falls. No character was thrown away. Nothing was changed after this run.
- The development run of 2026-12-27, 10:04 to 10:07 (folder um_conv_dev_ec9efff6_20261227_1004, one run at each of 115,200, 921,600 and 3,000,000 baud) ended with PASS and already gave most of the answer. The converter looks 10 times in a bit (the zones say 9.98, between 9.83 and 10.13), and the zone of bit 0 begins 1.3997 bits after the start edge (plus or minus 0.0023), so 0.40 bit into the bit. That fits look 5 of 10 in the table above. A late edge does not show (0.01 steps, plus or minus 0.58). For the place, the late edge and the deciding look the judge gave no answer, because its rules ask for more speeds. So the registered run is not blind: it repeats this with seven speeds, five rounds and the control. No character was thrown away. Nothing was changed after this run.

## What it cannot show

- An FPGA is not the chip.
- One microcontroller, one converter and one set of wires.
- One pulse has one rising edge. So a receiver that takes two of three looks cannot be told from one that takes only the middle look. On the microcontroller its noise flag shows the difference.
- The method sees the first moment at which a longer pulse changes the answer. It does not see looks that change nothing.
- The late edge of the converter takes up a part of the jitter of the edges, and its interval does not show this. In a model with 3 ns of jitter it came out 1 ns too long, with 7 ns of jitter 7.5 ns. The place of the read moved by less than 0.001 bit.

## The files

The names are relative to the folder of the runners. `outside/` stands for files that lie elsewhere: the bits of the FPGA and the host library that runs on the board.

| File | SHA-256 |
|---|---|
| run_um_g474.sh | `4b0a204838302112ede1a138b13354213ad455f0972e0067a86935b2dd15fd38` |
| chip/uart_moment.pe | `c8a6c25781242845681cf0005d7a8e4c384472f4dd6c8db5e9f1e30c8a4571a9` |
| chip/image.json | `b6ff108e8425d94e8038477280b97ba6f0e33c3219bb555c6926765cec716ba1` |
| chip/make_image.py | `09fea535f7cf74b2dfd3652efa1fc4ab9a2db80698b277babc75cfd152b7083e` |
| board/um_board.py | `46dd99d0e987f5f2ab10a224084c6441aaf33df1b51abe193902970483ec68a3` |
| pc/files_um.sh | `be06b2eb3a93cbfa6dd52ab6ff4b363b27b3706e449710f6559bd2d0cba0ae34` |
| pc/um_set.py | `b6546bd7c422479d015f974f610bf284e7015881b0e97fd6b017afe1dac17200` |
| pc/um_plan.py | `2341f5d559c0b95d534961cd99adbc5680933c0d89b5efaa121fcf309a892456` |
| judge/judge_um.py | `3028433e55eb96d4019d9c17e51e7e47eb49dfe99ae887f2a4d4508ff4bae0b3` |
| judge/um_rec.py | `422d3782501148f817c5b300678d5665d2445dd5dbe6949e5f76da0927d73462` |
| judge/um_model.py | `c30329cf224c47c5538d58e6a324178717f19abdea0a01917a43321b7d1adc53` |
| judge/tolerance.py | `fd8a2255b19379c165781e38b8062ae8ab812d3356d4f2b8f0d7545add2b5616` |
| sim/build.sh | `c13d6ce5d8cf1482b035207cd603f01d5d52c372a6607bf53084a71380776384` |
| sim/check_results.sh | `3959c1d2ecc8241840bc6b738eb55861897fbabc8dd75ac283e3a4d79416f1d6` |
| sim/sim_um.py | `4d195c44858d15a1fdc64505abfd2ab5d28f978f1d7b955e3f46882590e884b3` |
| sim/um_vl.cpp | `3a53382f17739681ed8947b0b7e60fd3cc8d45b98e1b062221aa47641846ed57` |
| sim/results/sim_um.txt | `b70b055d262454fbbb4064543cb1efd3430d4b6295bf2458a84f1022a37255f3` |
| sim/results/tolerance.txt | `0b53a4888b49326ed8e61d2af504ac1e677a2a477cc74295fbafd3ab5b9c479e` |
| sim/dry/build_dry.sh | `dc03e871d71d3b567a276482aaaef27e4be01d4769eab18bc136f789b93523e0` |
| sim/dry/dry_run.sh | `13493b251db94f939c2f6c5f1c18861737f2b8cff9b47d8a3fd4584ae11b5022` |
| sim/dry/drycli.py | `1498a374431e700ab0d3e9a5414e6fcc8198b15b650ffc9db810a42462523504` |
| sim/dry/drypy.py | `3521752a93dbd9fcf0ba1c3fa09def2c7d327d96a17398a67d9c460265156476` |
| sim/dry/g474_model.h | `584d0c3b0fbe535f11c30e8cec85d8f1da216271909a3360408c5c8d2864c0f7` |
| sim/dry/stubs.v | `b44fa060e0a2e64500b0cc39d8637c9e3be0b266378cab57ed8d4b4ea1c35916` |
| sim/dry/tb_bench.v | `cc5992ff3794094c8906b945f644646f10bd6df7034ba8847acd068daf5558d8` |
| sim/dry/tb_uart.v | `5d24c7ab703204e5c5356c3b31c07fb4e19d48f98866774d8b46a9728a3f5735` |
| sim/dry/um_dry.cpp | `cc26c380db7807d96a22b4e80aa690777d8f59fa057cc0ceff9c476d10ba1365` |
| pc/um_g474.py | `23ea38ae8e6ae6b23af0346d1e549edbc1ab98f46e53e2358182723b1688b656` |
| pc/bench.py | `3a343e5ad310bcb7a44ec044f979e09170b749eee0e7923d8628e02fc33e4888` |
| g474/build.sh | `3e8457c78b517f7918651e217a410e98bf3b27a26b3c44ce2bbb776c81f40d60` |
| g474/build/g474_uart_scope3_unit_flash.bin | `cfd1f8c298e74bcb6aee80288dd8299d247bf073d0f0306e59ee19bf0f32eb2c` |
| g474/build/uart_echo_moment_flash.bin | `4e872e374bae11f079c2657a61e8f7d8b0f70fb906516bb5fb8c7d95d25b1558` |
| g474/console.h | `ad865c40629250d2fbaa1f1f77fffce5a2449a8eedfe05e0189754079003077c` |
| g474/console_g474.h | `dace53e108aebc4060134a3a93da7ac6f3203aadc85db3dd8cc98e702ea8bb08` |
| g474/console_text.h | `822fbbbeeccf63c4398bf4f2f59aabd8ddc9a90167b0b6fc42e34ff5f7b7e473` |
| g474/g474_flash.ld | `f3add80388dde681152e3ef0d55770e5d57a65c49e8ebf226e940f5d238a14db` |
| g474/startup.c | `fe663c2aa128d3d8a0e1b6121cd0e263aa97455ec10f3102f0bd38992d56371f` |
| g474/uart_echo_moment.c | `20a5f55f80b0125171c938f664aacb076a98cdcb1717d8660d4d6f52386a07c3` |
| sim/results/dry_g474.txt | `6735407da9e704dc480a6214e83c67415762ee2c0276daf65fe8d15614e0bc19` |
| outside/zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| outside/pe_demo.py | `0f16590ad40bc2bdd51c8f9696d89e78059fb3145dfddb1f89014a94bc3bd0d0` |
| outside/__init__.py | `db00983d6643dffe273d4aa852d7b8a8492947d551f2205003aea5d33fc55f5c` |
| outside/bringup.py | `39f04cfb47018a24f272887cfd24d1ba6ac7917fcab87081733ceafaa5409934` |
| outside/chip.py | `f67f002faa05746eaef89ddfe80560928ff36c75cf46571d1d591be25d65c614` |
| outside/images.py | `7409bcccdb7f21c254058e8280f0acaca38b56fa2777f92092c975a3195fea05` |
| outside/pins.py | `ead6fba53400b40f21876fe4f536f637be78fb4a9011ee6b25a27bf7a93d0059` |
| outside/pins_mock.py | `57fe6539e8dde13a9154c4836c08d313f1b658d35acb2af1375dfe3f39763cc8` |
| outside/pins_stm32.py | `7485b9f3f99000a50f44fa4953d6e2042ca8a2a398d8e137cf2b750468fc2de8` |
| outside/pins_ttboard.py | `fe17699126ab1516f7e16bb0fb131baac49ff451e5d8262b2d331282f43a1985` |
| run_um_conv.sh | `a0e86739533e8fd423510bbd926b44513ef11f608c497414a622bd39f620f228` |
| pc/um_echo.py | `3fcc653cda2ae002244b65ca0f21e203de41c2a61985787b2c5df912a8c496f0` |
| pc/test/t_echo.py | `46303ac4c49e74f0632353dc07b8cb9a0614852e6135d214cd299896157b727c` |
| sim/results/dry_conv.txt | `a25a8115887c56b40a06343856c871a1b0b736c7ad3c6ca7148469503fd16ff3` |
| outside/zcu104_demo_p1_strip.bit | `f9d4a6f1aa953e01f41edf4ee2ff085b4accaed35cac0f4ce36313cf9c1038a5` |
