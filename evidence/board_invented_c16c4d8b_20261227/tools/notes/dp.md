<!-- inv_dp 상대편 노트: 줄 형식, 잘못의 목록, 규격에서 고른 해석, 실행 기록 -->
# dp: notes of the partner author

Written from `specs/dp/spec.md` and `specs/dp/example.py` alone. Numbers in brackets are sections of the text.

## Files

- `g474/inv_dp.c`: the partner. A = W0, B = W1, both push-pull, let go only for the node's frame.
- `lists/dp.py`: the lists. Random numbers come from SHA-256 of the seed.
- `judge/dp.py`: the judge.

## The line for one exchange

`x <pause us> <T> <gap> <mark> <mode> <jitter> <space> <rel> <back> <fail> <seed> <head> <cx> <fault> <a> <b> <chain> <payload> <urgents>`

| Field | Meaning |
|---|---|
| pause | from driving level 1 again (for the first one from `go`) to the low gap, 200 us or more (the program adds 8 ticks) |
| T, gap, mark | bit time, low gap and mark in ticks of 1/144 us: T = 22.1 to 29.9 us, gap = 1.9 to 2.1 T, mark = T +- 1 us, each 8 ticks inside its range because `play` may be 4 ticks off at both ends |
| mode, jitter | how each change is moved off its place (4): 0 not, 1 random, 2 always late, 3 always early, 4 to either end, 5 the preamble late and the characters early (so the T that the node measures is too long for them), 6 the opposite of 5; 136 ticks at most |
| space | time between characters: 0 = 14 T, 1 = random, 2 = 17 T, 3 = 14 T with some random ones |
| rel, back | ticks: release after E; level 1 again after the end of the node's frame |
| fail | ticks: level 1 again after E if no answer came |
| head, cx | 12 header bits; cx is XORed into the check |
| fault, a, b | what goes wrong and where: 1 stops before character a, 2 character a comes b ticks late, 3 bit (b mod 16) of character a has a wrong level (b div 16: 0 the other one, 1 both high, 2 both low, 3 a start bit of 6 us), 4 character a has the value b, 5 edge a of the preamble comes b ticks after the one before, 6 all edges are b ticks apart, 7 stops after edge a, 8 stops inside character a at bit b, 9 edge a comes b ticks after the one before and the later ones are in their places, 10 both wires are low for b ticks at rest, 200 us before the low gap |
| chain | not 0: the low gap of the next line begins inside this frame, at bit (chain mod 16) of character (chain div 16 - 1), or in the mark or preamble if chain is below 16 |
| payload, urgents | bytes; pairs of a payload index and the urgent byte in front of it |

`r <k> <flags> <start> <gap> <mark> <dmin> <dmax> <smin> <smax> <rel> <fights> <strays> <act> <characters>`

Times are ticks. `start` = low gap of the node after E. `dmin`, `dmax` = change of the node against its place on the 26 us grid (+2000). `smin`, `smax` = from start edge to start edge. `rel` = release of the node after its own E (+2000). `fights` = the wires were not what the partner drove. `strays` = changes while both sides had let go. `act` = longest time from the stop bit of an urgent character to its use. Flags: 1 good, 2 a wrong character, 4 wrong shape before the header, 8 no next start edge, 16 not released, 32 two changes in one bit, 64 broken off by the next line, 128 an answer came, 512 the partner itself was late (less than 45 ticks were left when it called `play`; the judge says so).

## Mistakes in the list `faults`

Half of the exchanges are wrong. The ten kinds come equally often (at least five times each with n = 100), and each goes through its forms in turn. Where the text gives a limit, the first value that is wrong for certain comes in turn with others farther away.

| Name | What the partner does | Code |
|---|---|---|
| check | one bit of the check, a random check, an urgent character before the check, N one too small | 01 |
| stop | no more characters, or broken off inside a character | 02 (03 or 01 if that is what the node sees) |
| wait | the next character comes 19 T and 3 us after the previous one, or later | 02 |
| gap | a low gap after a character, inside a character, inside the check and in its stop bit up to 0.3 T, in the mark or the preamble; the next frame begins with it | 02 (05) |
| look | both wires high or both low for one bit, or a start bit that is over after 6 us | 03 |
| stopbit | a stop bit 0 | 03 |
| value | bits 11..8 neither 0000 nor 1111 (mostly one bit away from them), or two urgent characters in a row | 03 |
| header | types 0, 3 to 31, N = 65 to 127, ASK with N = 1 to 64, an urgent character in place of the header | 04 |
| preamble | edge 0 130 us after the gap or later, one interval of 18 us or less or 35 us or more, M of 145 us or 224 us with each interval in its limits, stops in the preamble | 05 |
| atonce | a wrong check, value, header or stop bit, and the next low gap right at the end of that character (6) | 01, 03, 04 |

Two more kinds are no mistakes for the node: it must take them, although no right partner sends them ("Values inside the limits above are right", 6). They come in the right half, 7 and 5 times with n = 100:

| Name | What the partner does |
|---|---|
| limits | edge 0 100 us after the gap; one interval of 20 us or 33 us, edge 1 to 7 or the header's start edge; M of 150 us or 217 us |
| pulse | both wires low for up to 30 us at rest, 200 us before the low gap: no low gap |

Besides, wrong bytes of the computer (error 06): an unknown first byte, `L` with n = 0, `L` with n above 64, three wrong ones in a row. The field `faulty` counts the exchanges with a mistake of the partner or with such bytes before them.

Right exchanges come in blocks with their commands: WRITE; ASK without an answer; an answer that is sent once; an answer that stays while a WRITE comes; one to four urgent bytes; a second `L` that must wait for `S`; an urgent byte that waits through ACK and NONE; an `L` while a WRITE runs; an `L` that races with an ASK; an urgent byte that comes after the ASK. Of every 24 right frames 16 have their times at the ends of the ranges: T of 22.1 or 29.9 us, changes 1 us off to one side in the preamble and to the other in the characters (both ways), 14 T or 17 T between characters, low gap of 1.9 T or 2.1 T, in all 16 combinations. Release, level 1 again and the pause go through their ends in turn, and so do the lengths 0, 1, 63 and 64.

## Readings of the text that I had to choose

1. (4) "so up to 3 us early": the node's low gap may begin at E + 197 us.
2. (6) "start bit not 0": the partner makes it with a low pulse of 6 us, which is over before the earliest look at 0.3 T. Both wires high in place of a start bit give no start edge, so that is a missing end and not tested as 03.
3. (6) A character with a wrong stop bit may or may not give its `W`, `D` or `U`. If its value is wrong as well, the text gives no order for two faults at one look: either code is taken.
4. (4, 6) A frame that is broken off inside a character: the level stays, and what the node then sees at its looks decides. This gives 02, 03 or 01.
5. (6) A low gap in the mark or the preamble: 02 or 05.
6. (6, 7) An `L` that races with an ASK: every order of `K`, `A` and `S` is taken that fits the frames that came.
7. (5) An urgent byte that is given after `A`: any allowed place in this DATA frame, or the first place of the next one.
8. (6) "Both low for 30 us or less is no low gap": both wires are taken low for one whole bit of up to 29.9 us. If that bit is the stop bit, the next character comes one T later, because A must rise before it can fall again.
9. (7) The times of reports towards the computer are not judged: the computer looks every 20 us and can be held for milliseconds.
10. (4) "The same holds after a frame the partner broke off, E being its last change": level 1 comes again 1000 to 2000 us after that change, and the wires are not released before the 14 T of the broken character are over.
11. (6) "An answer whose `L` was allowed and complete 200 us or more before E must be used; a later one may be": an `L` that is given right after the report `A` may still go into this answer. The lists therefore wait 2 ms after an ASK that must be answered with NONE.

## Widening of the limits in the judge

- 14 ticks (97 ns) on every time that is read, because a change is noted 0 to 14 ticks late.
- 8 more ticks (56 ns) on the time after E, because my own changes are up to 8 ticks off their place.
- Release of the node: 21 ticks (146 ns) on the upper limit instead, because a released wire needs 0.1 to 0.2 us to be high.

## Coding checked against the examples

The program was run on a bench of my own with the commands of the examples of the text. All four frames were equal to the text bit for bit (81, 39, 39 and 95 bits), and so were the reports.

## First complete run with the chip's program

27 Dec 04:51 to 04:53, seed 5d01, with the first version of my files (this paragraph was written at 27 Dec 05:11, when the second version was already in place; copies of the first are in the run folders):

- `dp_good_5d01_20_1227_045116`: FAIL, 18 of 20 right. 2320 times of the node checked, none outside: low gap 295.42 to 302.93 us after E, changes -0.07 to +0.08 us, 363.94 to 364.08 us from start to start, release 52.05 to 52.16 us after E.
- `dp_faults_5d01_20_1227_045218`: PASS, 20 of 20 right, all ten wrong frames with the right code, 1388 times checked, 10 answers.

The two wrong exchanges, 8 and 9: exchange 8 was an ASK that had to be answered with NONE. My list let the computer give the `L` and `U` of exchange 9 at once after the report `A`. The node put both into the answer that was just beginning. The text allows that: "An answer whose `L` was allowed and complete 200 us or more before E must be used; a later one may be" (6), and an urgent byte goes into the next frame that has room for it (5). So **my list was wrong and the chip was right**. Now the computer waits 2 ms after an ASK that is answered with NONE before it gives the next commands.

## Last runs

With the files as they are now (the list of 08:22:33, see the next section):

- `dp_good_2e6b_300_1227_075709`, seed 2e6b: PASS, 300 of 300 right, 33438 times of the node checked, none outside. Low gap 295.31 to 303.04 us after E, changes -0.07 to 0.08 us off their places, 363.94 to 364.09 us from start to start, release 52.05 to 52.19 us after E. This run had the list of 07:56:56. It counts for the list of 08:22:33 too, because both write the same bytes for the kind `good`: what the file now in place writes was compared with `partner.txt`, `computer.txt` and `truth.json` of the run (`cmp`), and the two versions were compared for 39 more seeds with n = 300.
- `dp_good_2e6b_300_1227_075710`, the same list and seed with a rise of 130 ns on W0 and 180 ns on W1 (ended 08:26:36): PASS, 300 of 300 right, 33438 times checked, none outside. Low gap 295.31 to 303.01 us after E, release 52.12 to 52.27 us after E, the rest as above. This is the rise time of the run that had failed with the list before.
- `dp_faults_f417_200_1227_082246`, seed f417: PASS, 200 of 200 right, all 127 exchanges with a mistake as the text says, 8954 times checked.
- The two planted mistakes, seed daa02adc and 200 exchanges each, were both noticed: number 1 in `dp_faults_daa02adc_200_1_1227_082246` (FAIL, 100 of 200 right) and number 3 in `dp_faults_daa02adc_200_3_1227_082246` (FAIL, 52 of 200 right). The same list with the right program passes: `dp_faults_daa02adc_200_1227_083127`, 200 of 200 right, all 130 with a mistake as the text says.
- The same three had been run before the file went in, from a copy of this folder with the same harness, program and judge (ended 08:16:56, 08:13:59 and 08:22:32). `partner.log`, `computer.log` and `judge.txt` are the same in both, byte for byte.

With the list that was in place from 04:59 to 07:56 (program and judge as now), all from before the next section:

- `dp_good_2e6b_300_1227_060758`, seed 2e6b: PASS, 300 of 300 right, 33438 times of the node checked, none outside. Low gap 295.33 to 303.01 us after E, changes -0.07 to 0.08 us off their places, 363.94 to 364.09 us from start to start, release 52.05 to 52.19 us after E.
- `dp_faults_f417_200_1227_054617`, seed f417: PASS, 200 of 200 right, all 127 exchanges with a mistake as the text says, 8954 times checked.
- `dp_good_5d03_20_1227_053942` and `dp_faults_5d03_20_1227_054329`, seed 5d03: PASS, 20 of 20 each (13 with a mistake). For the first of them the record of the wires (`WAVES=1`) was read by a separate script that uses nothing of the partner: every change of both sides was inside the limits of (4). The nearest to a limit were the partner's own changes, 0.987 us off their places, and its low gap of 2.1 T.

Before that, with the second version of the files (from 27 Dec 04:59 to 05:24), all PASS: seed 5d02 with 20 and 20 (`dp_good_5d02_20_1227_045952`, `dp_faults_5d02_20_1227_050056`), `dp_good_c7e1_300_1227_050159` with 300 of 300 (32542 times) and `dp_faults_3ab9_200_1227_051646` with 200 of 200 (all 129 with a mistake). Then the partner got a look at its own lateness (flag 512). On my own bench it showed at once that in five of 200 exchanges of a list `faults` the partner had made one change 1.3 to 5 us too late: twice the low gap that cuts off the frame before, three times a change after a wrong stop bit. The chip had passed the run 3ab9 with such a list all the same. Two things were changed: a frame that the next low gap cuts off now ends 4 us before that gap and not 2, and the character after a wrong stop bit comes one T later. `dp_faults_44d0_200_1_1227_052348` was stopped by me after a few seconds and has no result.

## Change of the list on 27 Dec, 07:56 to 08:22

**What was seen.** `dp_good_2e6b_300_1227_072251` (rise 130 and 180 ns, not started by me, ended 07:50:56): FAIL, 296 of 300 right; 34, 35, 38 and 39 were wrong. In the block "a second `L` that must wait for `S`" the computer gives two answers at once. The node takes the second one only after the first is sent; the bytes that do not fit into the node's input wait at the computer until then. My next ASK came 919 us after the exchange before it. The simulation holds the computer for 1 to 5 ms now and then, and it did so just there: in `computer.log` the last byte of the second answer goes in 96 us after the report `A` of the next ASK has been read (953125 and 953029 us). The node answered NONE, my judge wanted DATA because my list said so, and 38 and 39 are the consequence. The text says: "An answer whose `L` was allowed and complete 200 us or more before E must be used; a later one may be" (6). So **my list was wrong and the chip was right**. The judge did what the text and the list say and was not changed.

**What was changed**, in `lists/dp.py` only. The program and the judge are still those of 27 Dec 05:24:10.

| In place | md5 of the file | Change |
|---|---|---|
| 04:59 to 07:56 | 00a43a840430d7be2195a419124d03a9 | the list of all earlier runs from seed 5d02 on |
| 07:56:56 | 18190ce0b5c2d142912d25e56f489a47 | the ASK that takes the second answer waits 6 ms or more: the longest hold of 5 ms, and 1 ms for the bytes |
| 08:22:33 | c6fbdf05a2e0144e680f984a85257c57 | whatever comes directly behind the ASK that sends the first answer waits 6 ms or more. In a list `faults` this can be a wrong frame; its error report could come before the second `K` |

Only pauses became longer (`max()`). No random number was added or left out, and `truth.json` is the same in every list that I compared. **No run on the board had taken place** when these files went in (word of the director, who alone runs the board).

**How the hole was found and closed on my own bench.** The computer of the bench was made worse than the one in the co-simulation: the node's input has room for 8 bytes, the rest of a command that must wait stays at the computer, and the computer is held for 1 to 5 ms about every 20 ms. Ten seeds with good 300 and faults 200 each, 5000 exchanges:

| List | Wrong exchanges |
|---|---|
| before 07:56 | 207 |
| 07:56:56 | 2, one place in a list `faults` where a wrong frame comes directly behind the pair |
| 08:22:33 | 0, and 0 of 5000 with ten other seeds |

With room for 6 bytes: 2 and 0 for the last two. With room for a single byte the last list still gives 9 of 5000, all in frames with three or more urgent bytes, because then each urgent byte waits at the computer until the one before it is sent. The chip has more room: in `dp_good_2e6b_300_1227_060758` all 8 bytes of four urgent bytes went in within 30 us, while the text lets only one of them wait in the node (7). So this was left as it is.

The same bench was then used on the lists of my two other protocols, which were not changed: with room for 8 bytes and holds about every 20 ms w2 gave 0 of 10000 wrong and od 0 of 5000. In a first try one exchange of w2 was wrong; that was my model of the node, which did not look at the wire while it took bytes, and it was corrected. With room for a single byte this computer needs 20 us for each byte, and then the judge of od finds the median time of report and release too long (limit 800 us) in 7 of 20 runs. In the runs with the chip's program that time is 50 to 57 us.

## What only the board can show

- The real shape of the edges, how fast a released wire rises with its resistor, and how both wires behave while both sides have let go.
- The exact cost of my own code from the flash. It matters at the `atonce` low gaps and for the look in the middle of each bit.
- The real pump: the lists leave 20 ms before an exchange that needs a load. Behind two answers that are given at once they leave 19 ms. It was 6 ms until the first development run on the board, in which the computer was held for up to 15.1 ms (`HELD` is 18 ms now and was 5; changed by the harness author at the director's wish, in place since 08:58 on 27 December). If the computer on the board is held for longer than 18 ms just there, NONE can come in place of DATA again, and `computer.log` then shows the last byte of the pair after the next report `A`.
