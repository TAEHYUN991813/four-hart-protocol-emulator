<!-- inv_cd 파트너의 메모: 규격서에서 고른 해석, 일부러 넣는 실수, 허용 폭, 실행 기록 -->
# cd: notes of the partner's author

Written from `specs/cd/spec.md` and `specs/cd/example.py` alone. Files: `g474/inv_cd.c`, `lists/cd.py`, `judge/cd.py`.
The meaning of the `x` and `r` lines is told at the top of `g474/inv_cd.c`.

## 1. Readings of the text

| No. | Text | Question | Reading |
|---|---|---|---|
| 1 | section 3, "A frame ends when the wires have been idle for 10 us after the last rise" | From where do the 10 us count when DATA is still low at the last rise? | "Idle" means both high (section 1), so they count from the moment at which both wires are high. That is R + 10.6 us at the latest, before the earliest ready. |
| 2 | section 5, "accepts 2.4 to 2.6 us and rejects 2.0 us or less, or 3.0 us or more" | What about 2.0 to 2.4 and 2.6 to 3.0 us? | Open. The partner's limits are 2.2 and 2.8 us. The node never comes near them. |
| 3 | section 6, "at the latest 10 us after the last rise" | When does the partner see that the node has stopped early? | It keeps the next bit on DATA until 2.5 to 9.6 us after the last rise (chosen for each exchange), then lets go. |
| 4 | section 6, "The node uses LEN even if its parity bit is wrong" | LEN from 0 to 64 that is not the number of bytes which the partner has? | The node clocks 1 + 9 x (LEN + 3) pulses. Behind the partner's last bit DATA is let go, so the node reads ones there. The report follows from section 7. |
| 5 | section 6, "A later ready is ignored; no clock" | Where may a late ready lie? | From R + 120.5 us to R + 190 us (until 05:00: from 122 us). 100 to 120 us are untested by the text. The partner lets go 50 to 60 us after it, as without a clock. |
| 6 | section 8 | Is a faulty request on command (02) a mistake? | No. The computer asks for it, the partner sees the fault and gives no ready, the report is 07. Both sides are right, so these exchanges are in the list `good`. |
| 7 | section 9, "at the latest 500 us after the last of these" | Can the microcontroller measure it? | Only for a command that waited at the node, and only roughly: it does not see when the report before it reached the computer. By section 10 that is at most 300 us after S (02 to 06), 400 us after R (01, 07), 300 us after the ready (08), 5300 us after S (00 with its data), and 300 us more for each bad command between them. A start later than 500 us after both this time and the free line is counted (`late_starts=<late>/<waiting>`). The computer is held for a few ms now and then, so the judge calls late starts wrong only when they are more than four and more than a quarter of all waiting ones, or when all starts after the same report (three at least) are late. |
| 8 | section 6, bit times 300 to 700 ns | How exact can the partner be? | The rise is noted 0 to 14 ticks late, `wait_to` returns 3 to 14 ticks late, `wires_set` works 4 to 10 ticks after the call. The list says the earliest time (300 to 480 ns); up to 215 ns come on top. So the times on the wire fill 300 to 700 ns. |
| 9 | section 6, "The node looks at DATA once between S + 5 us and S + 9.5 us. Low means missing end" | What if the partner breaks its own rule, but DATA is right when the node looks? | Then the answer is good. The list has answers with DATA low until S + 4.6 us and with DATA low from S + 9.9 us on (kind `loose`): report 00. DATA low from S + 4.7 to 9.8 us is the shortest low that must give 06 (kind `end`). |
| 10 | section 9, "both wires have been high for 50 us unbroken" | How short may a break be? | The text gives no limit. The list has lows of DATA of 2 to 10 us in the pause that end at S + 199 us or earlier (kind `loose`): the next request must come 50 us or more after such a low. |

## 2. The lists

Every range of the text is used with both of its ends in turn, and so are the first values outside. (Until 05:00 the ends came by chance.)

`good`: four of five exchanges are command 01 with a ready and a right answer, one of five is command 02 (fault 01, 02, 03 in turn) without a
ready. LEN, in both directions: of six values one is 0, one 64, one 1 or 63, the others take every value in turn. Every SEED 0 to 127 comes in turn, 0
and 127 more often. The partner's times are spread over the whole range, both ends in turn: ready 15 to 99.7 us, bits as above, letting go without a
clock 50 to 59.7 us, letting go after an early stop 2.5 to 9.6 us.
The computer sends one command at a time, up to four ahead, or one command in two parts with a pause between them.

`faults`: about half of the exchanges are right ones as above. The others, each at least five times when n is 100 or more. With n = 200 every sort
(number in brackets) comes at least once:

| Kind | What is wrong | Report by the text |
|---|---|---|
| no ready | the partner never gives a ready to a good request | 01 |
| late ready (4) | ready at R + 120.5 to 190 us; one of four after a faulty request | 01, or 07; no clock |
| length (8) | LEN 65, 128, 192, 255 or any above 64; most of them also with a wrong parity bit, CHK or HDR | 02 after 28 pulses |
| parity (10) | one wrong parity bit (HDR, LEN, first or last byte of the payload, CHK, any) or two at once; some also with a wrong CHK or HDR | 03 |
| check (6) | wrong CHK (01, 80, FF, one bit or any xored to it) with the parity bit that fits; some also with HDR bit 7 = 0 or a missing end | 04 |
| other length (4) | LEN one too small, one too big or any other from 0 to 64 | 03 or 04, see reading 4 |
| header (2) | HDR bit 7 is 0; some also with a missing end | 05 |
| end (4) | DATA stays low until 10 us to 1.5 ms after the last rise, or is low from S + 4.7 to 9.8 us | 06; the next request waits for the free line |
| ready for a fault (3) | a ready 15 to 99.7 us after a faulty request | 08, no clock |
| bad byte (4) | the computer sends a first byte 00, 03, FF or any other | 09, nothing on the wires |
| bad field (12) | the computer sends a wrong SEED (128, 255), LEN (65, 255, then with all LEN bytes) or FAULT (0, 4, 255, any) | 09, nothing on the wires |
| loose (4) | readings 9 and 10: right for the node, but outside the partner's own rules | 00 |

`faulty=<a>/<b>` in the line of the judge: b counts the exchanges of these twelve kinds, a those that were right in everything. A faulty request that the
computer orders (`fault 01` to `fault 03`) is not counted: the partner and the computer make no mistake there.

## 3. What the judge checks

The request bit for bit (bytes, parity bits, number of pulses, number and direction of the changes of DATA), what the partner found wrong with it,
the number of answer pulses, DATA at each fall and rise of the answer (the node must not pull it), no change of a wire between the request and the ready
and in the pause, and the report of every command in order.

Times of the node, in us. LOOK = 0.10: a change is noted 0 to 14 ticks (0 to 0.1 us) late, so the time between two edges is wrong by at most
0.1 us in each direction. RISE = 0.15: DATA is let go, not driven high, and is seen high 0.1 to 0.2 us later (0.15 is the most that INTERFACE.md
allows). A node that is right but at the very edge of its tolerance for letting DATA go could be called outside because of this; then look at
`set_1` and `release` in the line of the judge.

| Name | Limits of the text | Widening |
|---|---|---|
| low | 1.15 to 1.35 | LOOK |
| period (fall to fall) | 2.4 to 2.6 | LOOK |
| low, period in fault 03 (first pulse) | 2.4 to 2.6, 3.65 to 3.85 | LOOK |
| low in fault 02 (last pulse) | 39 to 41 | LOOK |
| set 0, set 1 (DATA low, DATA let go before the fall) | 0.525 to 0.725 | LOOK, below RISE for set 1 |
| release (after R) | 0.525 to 0.725 | LOOK, above RISE (since 07:15 the partner notes this rise more closely than the others, see the end of section 4) |
| turn (our ready to the first answer fall) | 5 to 20 | LOOK |
| after rise, after high (pause before a request) | 200 or more, 50 or more | LOOK, RISE |

Not checked, because the microcontroller cannot see it: R1 (power-up comes before the first look), R2 as such (whether a high DATA is driven), the
times of the reports, and the latest start of a request whose command did not wait. For the others see reading 7.

## 4. Runs

All in the co-simulation (`sim/run.sh`), the chip with its real program. First the runs with the files as they were first written:

| Started (27 Dec) | Command | Result | Folder in `sim/runs/` |
|---|---|---|---|
| 04:11:43, **my first complete run** | cd good a1 20 | PASS, 20 of 20 right, 27116 times checked, 0 outside. Nothing had to be changed. | cd_good_a1_20_1227_041143 |
| 04:16:25, first run of the fault list | cd faults a1 20 | PASS, 20 of 20 right, 21890 times checked, 0 outside. Nothing had to be changed. | cd_faults_a1_20_1227_041624 |
| 04:18:38 | cd good b2 300 | PASS, 300 of 300 right, 388712 times checked, 0 outside | cd_good_b2_300_1227_041838 |
| 04:28:02 | cd faults c3 200 | PASS, 200 of 200 right, faulty 100/100, 220957 times checked, 0 outside | cd_faults_c3_200_1227_042802 |
| 04:34:20 | cd faults d4 100, planted mistake 1 | FAIL as wanted: 1 exchange wrong (LEN above 64 and a wrong parity bit: report 03, not 02) | cd_faults_d4_100_1_* |
| after it | cd faults d4 100, planted mistake 2 | FAIL as wanted: requests start 45 us after both wires are high, not 50 (`after high`) | cd_faults_d4_100_2_* |
| after it | cd faults d4 100, planted mistake 3 | FAIL as wanted: 1 exchange wrong (an answer with LEN = 64 is refused with report 02) | cd_faults_d4_100_3_* |

Then the list, the partner program and the judge were extended: the exact ends of the ranges in turn, every sort of mistake certain within
200 exchanges (section 2), the latest start of a request (section 3). No run had failed. In a model of the node of my own, written from the
text as well, 21 mistakes can be switched on, one at a time; `good 5 100` or `faults 5 100` with these files shows each of them. The runs of
the co-simulation with these files:

| Started (27 Dec) | Command | Result | Folder in `sim/runs/` |
|---|---|---|---|
| 05:23:42 | cd faults c3 200 | PASS, 200 of 200 right, faulty 100/100, 217361 times checked, 0 outside, 4 of 87 waiting starts late (reading 7) | cd_faults_c3_200_1227_052342 |
| 05:39:40 (`sim/run_lm.sh`) | cd good b2 300 | PASS, 300 of 300 right, 387030 times checked, 0 outside, 0 of 158 waiting starts late | cd_good_b2_300_1227_053940 |
| 06:31:45 (`RISE=130,180`, `sim/run_lm.sh`) | cd faults c5 50 | PASS, 50 of 50 right, faulty 25/25, 56210 times checked, 0 outside, 1 of 26 waiting starts late | cd_faults_c5_50_1227_063145 |

The last run has the slowest slopes that the director named from an old recording: W0 rises in 100 to 130 ns, W1 in 140 to 180 ns, there
without the pull-ups inside the microcontroller, which are on now. Two times depend on the slope of W1:

| Time | Limit of the judge | Extreme value at 100 ns | At 180 ns, 50 exchanges | Room by calculation |
|---|---|---|---|---|
| `release`, largest | 126 ticks (0.875 us) | 116 (good b2 300, 150 samples) | 126 (22 samples) | up to about 165 ns |
| `set_1`, smallest | 54 ticks (0.375 us) | 67 (good b2 300) | 56 | up to about 190 ns |

So a W1 that rises in 170 ns or more can bring some exchanges "outside" although the node is right. That would be the slope, not the node.
(This table is for the file until 07:15; the numbers for the present one are at the end.)

**Change at 07:15, after the files were final.** Asked for by the director, who changes nothing in the judge: `g474/inv_cd.c` looks for the rise
of DATA after R more often (`look_close`). No run had failed, but in a run of his with W1 rising in 160 ns the largest `release` was exactly at
the limit (126 ticks), and up to 14 ticks of that are the partner's own lateness (`wait_change`: one look in 11 ticks). Now 16 looks follow
one another without a branch between them, and each notes the clock just before it looks. Only the rise after the last pulse by LEN is looked
at in this way; the reading of the text, the list, the judge and all other times are as before. In the same 300 exchanges the largest
`release` fell from 116 to 110 ticks and the smallest from 99 to 89; `set_0`, `set_1` and the period kept their ends to the tick. Counted in
the ARM code, not measured: the looks are 8 to 13 ticks apart on the real part. **All this was seen in the simulation only; there is no result
from the board yet.** The old file is the copy in cd_good_b2_300_1227_053940. The runs with the new file:

| Started (27 Dec) | Command | Result | `release`, largest | `set_1`, smallest | Folder in `sim/runs/` |
|---|---|---|---|---|---|
| 07:15:53 | cd good a1 20 | PASS, 20 of 20 right, 0 outside | 106 | 67 | cd_good_a1_20_1227_071553 |
| 07:17:23 | cd faults a1 20 | PASS, 20 of 20 right, faulty 10/10, 0 outside | 105 | 67 | cd_faults_a1_20_1227_071723 |
| 07:20:39 | cd good b2 300 | PASS, 300 of 300 right, 387030 times checked, 0 outside | 110 | 67 | cd_good_b2_300_1227_072039 |
| 07:22:35 | cd faults c3 200 | PASS, 200 of 200 right, faulty 100/100, 217361 times checked, 0 outside | 109 | 67 | cd_faults_c3_200_1227_072235 |
| 07:23:53 | cd good b2 300, `RISE=130,180` | PASS, 300 of 300 right, 387030 times checked, 0 outside | 121 | 56 | cd_good_b2_300_1227_072353 |
| 07:19:19 | cd good a1 20, `RISE=130,200`, only to see the room | **FAIL**, 13 of 20 right, 7 times outside, all of them `set_1` | 122 (14 samples) | 53 | cd_good_a1_20_1227_071919 |

The limits are 126 ticks for `release` and 54 for `set_1`. So with W1 rising in 200 ns a right node is outside at `set_1`; by calculation
it holds up to about 190 ns, with the old file as well as with the new one. `release` now has room up to about 210 ns. A run of 300 at 200 ns
(cd_good_b2_300_1227_071553) was stopped at 07:21 without a result, because the 20 had already shown it.
